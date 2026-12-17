from datetime import date

from knowledgehub.repositories.claims import (
    get_claims_data,
    get_policies_data,
)
from knowledgehub.schemas.claims import (
    ClaimDetailsInput,
    PolicyCoverageInput,
)
from knowledgehub.repositories.claims import get_coverage_rules, get_rate_card
from knowledgehub.schemas.claims import RepairEstimateInput

def get_claim_details(claim_id: str) -> dict:
    request = ClaimDetailsInput(claim_id=claim_id)

    data = get_claims_data()
    claims = data if isinstance(data, list) else data["claims"]

    for claim in claims:
        if claim["claim_id"] == request.claim_id:
            return {
                "ok": True,
                "claim": claim,
            }

    return {
        "ok": False,
        "error_code": "CLAIM_NOT_FOUND",
    }


def lookup_policy_coverage(
    policy_number: str,
    incident_date: str,
    damage_type: str,
) -> dict:
    request = PolicyCoverageInput(
        policy_number=policy_number,
        incident_date=incident_date,
        damage_type=damage_type,
    )

    policies = get_policies_data()
    policies = policies if isinstance(policies, list) else policies["policies"]

    policy = next(
        (p for p in policies if p["policy_number"] == request.policy_number),
        None,
    )

    if policy is None:
        return {"ok": False, "error_code": "POLICY_NOT_FOUND"}

    incident = request.incident_date
    effective = date.fromisoformat(policy["effective_date"])
    expiry = date.fromisoformat(policy["expiry_date"])
    cancelled = policy.get("cancelled_effective_date")

    rules = {
        rule["rule_id"]: rule
        for rule in get_coverage_rules()["rules"]
    }

    rule_ids = []
    active = effective <= incident <= expiry

    if not active:
        rule_ids.append("PERIOD-001")

    if cancelled and date.fromisoformat(cancelled) <= incident:
        active = False
        rule_ids.append("CANCEL-001")

    damage = request.damage_type.strip().lower()
    policy_type = policy["policy_type"]

    if active:
        if damage in {"wear_and_tear", "engine_failure"}:
            rule_ids.append("WEAR-001")

        elif policy_type == "third_party_only":
            if damage in get_rate_card()["damage_types"]:
                rule_ids.append("TP-OWN-001")

        elif policy_type == "comprehensive":
            if damage == "theft":
                rule_ids.append("THEFT-001")
            elif damage == "fire_damage":
                rule_ids.append("FIRE-001")
            elif damage in {
                "front_bumper",
                "rear_bumper",
                "windscreen",
                "rear_door",
                "side_mirror",
                "front_fender",
            }:
                rule_ids.append("OD-ACC-001")

    if not rule_ids:
        result = "needs_review"
        explanation = "No matching deterministic coverage rule."
    else:
        result = (
            "not_covered"
            if any(rules[r]["result"] == "not_covered" for r in rule_ids)
            else "needs_review"
        )

        explanation = " ".join(
            rules[r]["reason"]
            for r in rule_ids
        )

    return {
        "ok": True,
        "policy_number": policy_number,
        "policy_active_on_date": active,
        "coverage_result": result,
        "applicable_clause_ids": [policy["document_id"]],
        "exclusions_checked": [
            rule for rule in rule_ids
            if rule in {"WEAR-001", "TP-OWN-001"}
        ],
        "rule_ids": rule_ids,
        "explanation": explanation,
    }
def calculate_repair_estimate(
    damage_type: str,
    vehicle_type: str,
    severity: str,
) -> dict:
    request = RepairEstimateInput(
        damage_type=damage_type,
        vehicle_type=vehicle_type,
        severity=severity,
    )

    rate_card = get_rate_card()

    damage_rates = rate_card["damage_types"]
    labour_rates = rate_card["labour_rate_per_hour"]
    multipliers = rate_card["severity_multiplier"]

    if request.damage_type not in damage_rates:
        return {"ok": False, "error_code": "INVALID_DAMAGE_TYPE"}

    vehicle = next(
        (
            name
            for name in labour_rates
            if name.lower() == request.vehicle_type.lower()
        ),
        None,
    )

    if vehicle is None:
        return {"ok": False, "error_code": "INVALID_VEHICLE_TYPE"}

    if request.severity not in multipliers:
        return {"ok": False, "error_code": "INVALID_SEVERITY"}

    damage = damage_rates[request.damage_type]

    parts = damage["parts"]
    parts_total = sum(parts.values())

    labour_hours = damage["labour_hours"]
    labour_rate = labour_rates[vehicle]

    labour_total = labour_hours * labour_rate

    multiplier = multipliers[request.severity]

    subtotal = (parts_total + labour_total) * multiplier

    tax_rate = rate_card.get("tax_rate", 0)
    tax = round(subtotal * tax_rate, 2)

    total = round(subtotal + tax, 2)

    return {
        "ok": True,
        "damage_type": request.damage_type,
        "vehicle_type": vehicle,
        "severity": request.severity,
        "line_items": parts,
        "parts_total": parts_total,
        "labour_hours": labour_hours,
        "labour_rate": labour_rate,
        "labour_total": labour_total,
        "severity_multiplier": multiplier,
        "tax": tax,
        "total": total,
        "currency": rate_card["currency"],
        "assumptions": rate_card["calculation_note"],
    }