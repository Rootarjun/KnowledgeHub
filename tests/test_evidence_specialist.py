from knowledgehub.tools.claim_tools import get_claim_details
from knowledgehub.retrieval.hybrid import hybrid_search
from knowledgehub.agents.evidence_specialist import analyze_evidence

claim = get_claim_details("CLM-1004")["claim"]

sop_evidence = hybrid_search(
    question=(
        "Accident evidence requirements, photographs, "
        "police report and surveyor inspection"
    ),
    source_types=["sop"],
    role="claims_officer",
    top_k=5,
)

finding = analyze_evidence(
    claim=claim,
    evidence=sop_evidence,
)

print(finding)