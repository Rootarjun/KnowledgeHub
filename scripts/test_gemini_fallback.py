from unittest.mock import patch

from knowledgehub.rag.service import answer_question


def simulate_failure(*args, **kwargs):
    raise TimeoutError("Simulated Gemini timeout")


def main():
    with patch(
        "knowledgehub.rag.service.generate_rag_answer",
        side_effect=simulate_failure,
    ):
        result = answer_question(
            question="What photographs are required for accident damage?",
            source_types=["sop"],
            user_id="local_officer",
            role="claims_officer",
            top_k=5,
        )

    print("Answer:", result["answer"])
    print("Abstained:", result["abstained"])
    print("Retrieved chunks:", len(result["retrieved_chunks"]))
    print("Citations:", result["citations"])


if __name__ == "__main__":
    main()