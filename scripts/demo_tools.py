import logging

from knowledgehub.agents.tool_calling import review_claim


def main():
    logging.basicConfig(
        level=logging.INFO,
        format="%(levelname)s: %(message)s",
    )

    questions = [
        (
            "Review claim CLM-1004. What is its current status "
            "and does the policy appear to cover the reported "
            "front-bumper damage on the incident date?"
        ),
        (
            "For claim CLM-1004, also provide an indicative "
            "repair estimate."
        ),
        "Review claim CLM-9999.",
    ]

    for question in questions:
        print("\n" + "=" * 60)
        print("QUESTION:", question)

        result = review_claim(question)

        print("\nANSWER:")
        print(result["answer"])

        print("\nTOOLS CALLED:")
        for item in result["tool_results"]:
            print(item["tool"])
            print(item["result"])


if __name__ == "__main__":
    main()