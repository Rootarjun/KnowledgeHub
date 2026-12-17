from knowledgehub.services.reviews import (
    create_review_request,
    get_review_request,
    get_review_audit,
)


def main():
    review = create_review_request(
        claim_id="CLM-1004",
        thread_id="day37-demo-CLM-1004",
        recommendation="needs_information",
        rationale=(
            "The claim requires follow-up on conditional "
            "evidence before further processing."
        ),
        evidence_references=[
            "POL-001-chunk-0",
            "POL-003-chunk-0",
            "SOP-002-chunk-0",
        ],
    )

    print("\nREVIEW REQUEST")
    print(review)

    print("\nSTORED REVIEW")
    print(get_review_request(review["review_id"]))

    print("\nAUDIT HISTORY")
    for event in get_review_audit(review["review_id"]):
        print(event)


if __name__ == "__main__":
    main()