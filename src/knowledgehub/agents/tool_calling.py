import json
import logging
import time
from functools import lru_cache

from langchain_core.messages import HumanMessage, SystemMessage, ToolMessage
from langchain_core.tools import StructuredTool
from pydantic import ValidationError

from knowledgehub.reliability.models import get_chat_model
from knowledgehub.prompts.claim_tool_calling import (
    CLAIM_TOOL_SYSTEM_PROMPT,
    CLAIM_DETAILS_TOOL_DESCRIPTION,
    POLICY_COVERAGE_TOOL_DESCRIPTION,
    REPAIR_ESTIMATE_TOOL_DESCRIPTION,
)
from knowledgehub.security.guardrails import REFUSAL, redact_text, sanitize_value, validate_question
from knowledgehub.observability.logging_config import trace_agent, log_event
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

# 1. Overall Summary
# This code implements an LLM-powered insurance claim tool-calling agent using LangChain.

# Unlike your Policy Specialist and Evidence Specialist, which receive predefined inputs, this agent allows the LLM to dynamically decide which tools to call, what arguments to provide, and whether additional tool calls are necessary.

# It combines:
# - LangChain StructuredTool: Converts Python functions into LLM-callable tools.
# - Function calling: Allows the LLM to select tools and generate arguments.
# - Pydantic: Validates tool arguments.
# - Resilience: Handles tool failures with recovery logic and an 8-second timeout.
# - Observability: Tracks tool execution, errors, and latency.
# - Security guardrails: Validates questions, sanitizes results, and redacts final responses.
#- Bounded agent loop: Limits the agent to six model/tool interaction rounds.

TOOLS = [
    StructuredTool.from_function(
        func=get_claim_details,
        name="get_claim_details",
        description=CLAIM_DETAILS_TOOL_DESCRIPTION,
        args_schema=ClaimDetailsInput,
    ),
    StructuredTool.from_function(
        func=lookup_policy_coverage,
        name="lookup_policy_coverage",
        description=POLICY_COVERAGE_TOOL_DESCRIPTION,
        args_schema=PolicyCoverageInput,
    ),
    StructuredTool.from_function(
        func=calculate_repair_estimate,
        name="calculate_repair_estimate",
        description=REPAIR_ESTIMATE_TOOL_DESCRIPTION,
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
        log_event("tools", "tool_call", name=name, status=status,
                  duration_ms=round((time.perf_counter() - start) * 1000, 2),
                  error_type=error_code)
        logger.info(
            "tool=%s status=%s duration_ms=%.2f error_code=%s",
            name,
            status,
            (time.perf_counter() - start) * 1000,
            error_code,
        )


@trace_agent("agent_tool")
def review_claim(question: str) -> dict:
    try:
        question = validate_question(question)
    except ValueError:
        return {"answer": REFUSAL, "tool_results": []}
    model = get_tool_model()

    messages = [
        SystemMessage(content=CLAIM_TOOL_SYSTEM_PROMPT),
        HumanMessage(content=question),
    ]

    tool_results = []

    for _ in range(6):
        response = model.invoke(messages)
        messages.append(response)

        if not response.tool_calls:
            return {
                "answer": redact_text(str(response.content)),
                "tool_results": tool_results,
            }

        for call in response.tool_calls:
            result = execute_tool(
                name=call["name"],
                arguments=call["args"],
            )

            safe_result = sanitize_value(result)
            tool_results.append({
                "tool": call["name"],
                "result": safe_result,
            })

            messages.append(
                ToolMessage(
                    content=json.dumps(safe_result, default=str),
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
