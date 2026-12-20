import json
import logging
import time
from functools import lru_cache

from langchain_core.messages import HumanMessage, SystemMessage, ToolMessage
from langchain_core.tools import StructuredTool
from pydantic import ValidationError

from knowledgehub.reliability.models import get_chat_model
from knowledgehub.observability.callbacks import get_callback_handler, emit_event
from knowledgehub.reliability.resilience import run_with_recovery
from knowledgehub.schemas.claims import (
    ClaimDetailsInput,
    PolicyCoverageInput,
    RepairEstimateInput,
)
from knowledgehub.tools.claim_tools import (
    get_claim_details,
    lookup_policy_coverage,
    calculate_repair_estimate,
)


logger = logging.getLogger(__name__)


TOOLS = [
    StructuredTool.from_function(
        func=get_claim_details,
        name="get_claim_details",
        description=(
            "Retrieve authoritative claim details. "
            "Call this whenever a user asks about a claim ID, "
            "claim status, incident, vehicle, or reported damage."
        ),
        args_schema=ClaimDetailsInput,
    ),
    StructuredTool.from_function(
        func=lookup_policy_coverage,
        name="lookup_policy_coverage",
        description=(
            "Check policy coverage using deterministic Python rules. "
            "Call this when the user asks whether reported damage "
            "is covered on an incident date. "
            "Use the policy number and incident date from claim details."
        ),
        args_schema=PolicyCoverageInput,
    ),
    StructuredTool.from_function(
        func=calculate_repair_estimate,
        name="calculate_repair_estimate",
        description=(
            "Calculate an indicative repair estimate using the stored "
            "rate card. Call when the user asks for repair cost estimates. "
            "Use the damage type, vehicle type, and severity from claim details."
        ),
        args_schema=RepairEstimateInput,
    ),
]

TOOL_MAP = {tool.name: tool for tool in TOOLS}


@lru_cache(maxsize=1)
def get_tool_model():
    return get_chat_model().bind_tools(TOOLS)


def execute_tool(name: str, arguments: dict) -> dict:
    start = time.perf_counter()
    status = "success"
    error_code = None

    try:
        tool = TOOL_MAP.get(name)

        if tool is None:
            status = "error"
            error_code = "UNKNOWN_TOOL"
            emit_event("tool_error", name=name, error_type=error_code)
            return {"ok": False, "error_code": error_code}

        if tool.args_schema:
            tool.args_schema.model_validate(arguments)
        result = run_with_recovery(
            lambda: tool.invoke(arguments, config={"callbacks": [get_callback_handler()]}),
            lambda: {"ok": False, "error_code": "TOOL_UNAVAILABLE"},
            name=f"tool:{name}", timeout=8,
        )

        if isinstance(result, dict) and result.get("ok") is False:
            status = "error"
            error_code = result.get("error_code")
            emit_event("tool_result_error", name=name, error_type=error_code)

        return result

    except ValidationError as error:
        status = "error"
        error_code = "INVALID_ARGUMENTS"
        emit_event("tool_error", name=name, error_type=error_code)

        return {
            "ok": False,
            "error_code": error_code,
            "details": error.errors(include_url=False),
        }

    except Exception:
        status = "error"
        error_code = "TOOL_EXECUTION_ERROR"
        emit_event("tool_error", name=name, error_type=error_code)

        return {
            "ok": False,
            "error_code": error_code,
        }

    finally:
        logger.info(
            "tool=%s status=%s duration_ms=%.2f error_code=%s",
            name,
            status,
            (time.perf_counter() - start) * 1000,
            error_code,
        )


def review_claim(question: str) -> dict:
    model = get_tool_model()

    messages = [
        SystemMessage(
            content=(
                "You are a motor insurance claim assessment assistant. "
                "Use the available tools for all claim facts, policy "
                "coverage checks and repair calculations. "
                "Never invent claim details, policy rules or repair prices. "
                "When reviewing a claim, retrieve its details first. "
                "Use those returned details for subsequent tool calls. "
                "Explain the tool results accurately. "
                "Coverage marked needs_review is not an approval. "
                "All assessments are preliminary and require human review. "
                "If a claim is not found, report CLAIM_NOT_FOUND and stop."
            )
        ),
        HumanMessage(content=question),
    ]

    tool_results = []

    for _ in range(6):
        response = model.invoke(messages)
        messages.append(response)

        if not response.tool_calls:
            return {
                "answer": str(response.content),
                "tool_results": tool_results,
            }

        for call in response.tool_calls:
            result = execute_tool(
                name=call["name"],
                arguments=call["args"],
            )

            tool_results.append({
                "tool": call["name"],
                "result": result,
            })

            messages.append(
                ToolMessage(
                    content=json.dumps(result, default=str),
                    tool_call_id=call["id"],
                )
            )

            if result.get("error_code") == "CLAIM_NOT_FOUND":
                return {
                    "answer": (
                        "Claim not found. "
                        "No assessment can be completed."
                    ),
                    "tool_results": tool_results,
                }

    return {
        "answer": "Assessment incomplete: tool-call limit reached.",
        "tool_results": tool_results,
    }
