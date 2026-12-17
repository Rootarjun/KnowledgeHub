def main():
    from knowledgehub.tools.claim_tools import (
        get_claim_details,
        lookup_policy_coverage,
        calculate_repair_estimate,
    )
    from knowledgehub.retrieval.hybrid import hybrid_search
    from knowledgehub.agents.policy_specialist import analyze_policy
    from knowledgehub.agents.evidence_specialist import analyze_evidence
    from knowledgehub.agents.assessment_coordinator import coordinate_assessment

    claim = get_claim_details("CLM-1004")["claim"]

    policy = lookup_policy_coverage(
        claim["policy_number"],
        claim["incident_date"],
        claim["damage_type"],
    )

    estimate = calculate_repair_estimate(
        claim["damage_type"],
        claim["vehicle_type"],
        claim["severity"],
    )

    policy_evidence = hybrid_search(
        "Comprehensive motor policy accidental front bumper damage",
        source_types=["policy"],
        role="claims_officer",
        top_k=5,
    )

    sop_evidence = hybrid_search(
        "Accident evidence requirements and surveyor inspection",
        source_types=["sop"],
        role="claims_officer",
        top_k=5,
    )

    policy_finding = analyze_policy(claim, policy, policy_evidence)
    evidence_finding = analyze_evidence(claim, sop_evidence)

    result = coordinate_assessment(
        claim=claim,
        policy_result=policy,
        estimate=estimate,
        policy_finding=policy_finding,
        evidence_finding=evidence_finding,
    )

    print(result)


if __name__ == "__main__":
    main()