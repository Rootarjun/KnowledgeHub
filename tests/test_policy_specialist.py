from knowledgehub.tools.claim_tools import (
    get_claim_details,
    lookup_policy_coverage,
)
from knowledgehub.retrieval.hybrid import hybrid_search
from knowledgehub.agents.policy_specialist import analyze_policy

claim = get_claim_details("CLM-1004")["claim"]

policy = lookup_policy_coverage(
    claim["policy_number"],
    claim["incident_date"],
    claim["damage_type"],
)

evidence = hybrid_search(
    question="Comprehensive motor policy front bumper accidental damage",
    source_types=["policy"],
    role="claims_officer",
    top_k=5,
)

finding = analyze_policy(claim, policy, evidence)

print(finding)