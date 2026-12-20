"""Repair pending reviews created with mismatched workflow thread IDs."""

import sqlite3
from datetime import datetime, timezone
from uuid import uuid4

from knowledgehub.config.settings import get_settings
from knowledgehub.services.reviews import get_connection, initialize_review_db
from knowledgehub.workflows.graph import get_workflow


def main() -> None:
    initialize_review_db()
    with get_connection() as connection:
        reviews = connection.execute(
            "SELECT review_id, thread_id FROM reviews WHERE status = 'pending_review'"
        ).fetchall()

    pending = {review["review_id"]: review["thread_id"] for review in reviews}
    checkpoint_path = (
        get_settings().chroma_directory.parent / "checkpoints" / "claims.sqlite"
    )
    with sqlite3.connect(checkpoint_path) as connection:
        threads = [row[0] for row in connection.execute(
            "SELECT DISTINCT thread_id FROM checkpoints"
        )]

    repairs = {}
    with get_workflow(include_review=True) as workflow:
        for thread_id in threads:
            snapshot = workflow.get_state(
                {"configurable": {"thread_id": thread_id}}
            )
            review_id = snapshot.values.get("review_id")
            if review_id in pending and "await_human_review" in snapshot.next:
                repairs[review_id] = thread_id

    updated = 0
    unavailable = pending.keys() - repairs.keys()
    with get_connection() as connection:
        for review_id, thread_id in repairs.items():
            if pending[review_id] != thread_id:
                connection.execute(
                    "UPDATE reviews SET thread_id = ? WHERE review_id = ?",
                    (thread_id, review_id),
                )
                updated += 1
        for review_id in unavailable:
            connection.execute(
                "UPDATE reviews SET status = ? WHERE review_id = ?",
                ("checkpoint_unavailable", review_id),
            )
            connection.execute(
                """INSERT INTO review_audit (
                    audit_id, review_id, reviewer_id, decision, old_status,
                    new_status, reason, timestamp
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    str(uuid4()), review_id, None, "checkpoint_unavailable",
                    "pending_review", "checkpoint_unavailable",
                    "The saved workflow checkpoint could not be found; submit the claim again for review.",
                    datetime.now(timezone.utc).isoformat(),
                ),
            )

    print(f"Repaired {updated} pending reviews")
    print(f"Reviews marked checkpoint_unavailable: {len(unavailable)}")


if __name__ == "__main__":
    main()
