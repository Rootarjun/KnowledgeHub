from knowledgehub.tools.claim_tools import (
    get_claim_details,
    lookup_policy_coverage,
    calculate_repair_estimate,
)

print("\nCLAIM DETAILS")
print(get_claim_details("CLM-1004"))

print("\nPOLICY COVERAGE")
print(
    lookup_policy_coverage(
        "POLICY-5004",
        "2026-10-18",
        "front_bumper",
    )
)

print("\nREPAIR ESTIMATE")
print(
    calculate_repair_estimate(
        "front_bumper",
        "hatchback",
        "moderate",
    )
)

print("\nUNKNOWN CLAIM")
print(get_claim_details("CLM-9999"))