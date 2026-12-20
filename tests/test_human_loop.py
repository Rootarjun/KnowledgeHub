from knowledgehub.services.reviews import get_review_request
from knowledgehub.workflows.graph import get_workflow

review = get_review_request(
    "397b0ad4-34ff-4092-9ca7-b24b3bfa7f79"
)

with get_workflow(include_review=True) as workflow:
    snapshot = workflow.get_state({
        "configurable": {
            "thread_id": review["thread_id"]
        }
    })

    print("Status:", snapshot.values.get("status"))
    print("Next:", snapshot.next)
