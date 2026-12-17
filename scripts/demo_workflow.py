import time
from uuid import uuid4

from knowledgehub.workflows.graph import get_workflow
from knowledgehub.workflows.state import create_initial_state


def run_assessment(
    claim_id: str,
    user_id: str,
    role: str,
) -> tuple[dict, list[dict]]:
    thread_id = str(uuid4())

    state = create_initial_state(
    claim_id=claim_id,
    user_id=user_id,
    role=role,
    thread_id=thread_id,
)


    config = {
        "configurable": {
            "thread_id": str(uuid4()),
        },
        "recursion_limit": 15,
    }

    trace = []

    with get_workflow() as workflow:
        previous_time = time.perf_counter()

        for update in workflow.stream(
            state,
            config=config,
            stream_mode="updates",
        ):
            current_time = time.perf_counter()

            for node_name, output in update.items():
                trace.append({
                    "node": node_name,
                    "duration_ms": round(
                        (current_time - previous_time) * 1000,
                        2,
                    ),
                 #   "status": output.get("status", "completed"),
                 "status": output.get("status", "completed") if isinstance(output, dict) else "pending_review",
                })

            previous_time = current_time

        final_state = workflow.get_state(config).values

    return final_state, trace


def main():
    for claim_id in ["CLM-1004", "CLM-9999"]:
        state, trace = run_assessment(
            claim_id=claim_id,
            user_id="local_officer",
            role="claims_officer",
        )

        print(f"\nClaim: {claim_id}")
        print("Status:", state["status"])
        print("Report:", state["preliminary_report"])
        print("Trace:", trace)


if __name__ == "__main__":
    main()