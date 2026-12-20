from uuid import uuid4

from knowledgehub.workflows.graph import get_workflow
from knowledgehub.workflows.state import create_initial_state
from knowledgehub.services.reviews import (
    get_review_request,
    get_review_audit,
)


def main():
    thread_id = str(uuid4())

    state = create_initial_state(
        claim_id="CLM-1004",
        user_id="local_officer",
        role="claims_officer",
        thread_id=thread_id,
    )

    config = {
        "configurable": {
            "thread_id": thread_id,
        },
        "recursion_limit": 20,
    }

    with get_workflow(include_review=True) as workflow:
        result = workflow.invoke(state, config=config)

        snapshot = workflow.get_state(config)
        saved_state = snapshot.values

    print("\nWORKFLOW STATUS")
    print(saved_state["status"])

    print("\nREVIEW ID")
    print(saved_state["review_id"])

    print("\nINTERRUPT")
    print(result.get("__interrupt__", []))

    print("\nSAVED REVIEW")
    print(get_review_request(saved_state["review_id"]))

    print("\nAUDIT HISTORY")
    for event in get_review_audit(saved_state["review_id"]):
        print(event)


if __name__ == "__main__":
    main()
