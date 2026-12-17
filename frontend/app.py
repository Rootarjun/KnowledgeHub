import os

import requests
import streamlit as st
from dotenv import load_dotenv

load_dotenv()

API_URL = os.getenv("API_BASE_URL", "http://127.0.0.1:8000")

st.set_page_config(
    page_title="KnowledgeHub",
    page_icon="📋",
    layout="wide",
)


def api_request(method, endpoint, payload=None):
    try:
        response = requests.request(
            method=method,
            url=f"{API_URL}{endpoint}",
            json=payload,
            auth=(
                st.session_state["username"],
                st.session_state["password"],
            ),
            timeout=120,
        )

        response.raise_for_status()
        return response.json()

    except requests.exceptions.HTTPError as error:
        st.error(f"API error: {error.response.text}")

    except requests.exceptions.RequestException as error:
        st.error(f"Connection error: {error}")

    return None


def login():
    st.title("KnowledgeHub")
    st.subheader("Insurance Claim Assessment System")

    with st.form("login_form"):
        username = st.text_input("Username")
        password = st.text_input("Password", type="password")

        submitted = st.form_submit_button(
            "Login",
            use_container_width=True,
        )

    if submitted:
        try:
            response = requests.get(
                f"{API_URL}/auth/me",
                auth=(username, password),
                timeout=10,
            )

            response.raise_for_status()
            user = response.json()

            st.session_state["authenticated"] = True
            st.session_state["username"] = username
            st.session_state["password"] = password
            st.session_state["role"] = user["role"]

            st.rerun()

        except requests.exceptions.RequestException:
            st.error("Login failed. Check your credentials or API.")


def logout():
    if st.sidebar.button("Logout"):
        st.session_state.clear()
        st.rerun()


def show_answer(result):
    if result is None:
        return

    st.subheader("Answer")
    st.write(result["answer"])

    if result.get("abstained"):
        st.warning("The system could not provide a grounded answer.")

    citations = result.get("citations", [])

    if citations:
        st.write("**Citations:**", ", ".join(citations))

    with st.expander("Retrieved Evidence"):
        for chunk in result.get("retrieved_chunks", []):
            st.markdown(f"**{chunk['chunk_id']}**")
            st.write(chunk["text"])


def knowledge_assistant():
    st.header("Knowledge Assistant")

    question = st.text_area(
        "Ask a question about insurance policies or procedures"
    )

    source_types = st.multiselect(
        "Document types",
        ["policy", "sop", "historical_claim"],
    )

    if st.button("Ask KnowledgeHub"):
        if not question.strip():
            st.warning("Enter a question.")
            return

        payload = {
            "question": question,
            "source_types": source_types or None,
            "top_k": 5,
            "session_id": st.session_state["username"],
        }

        with st.spinner("Searching knowledge base..."):
            result = api_request(
                "POST",
                "/knowledge/query",
                payload,
            )

        show_answer(result)


def preliminary_assessment():
    st.header("Preliminary Claim Assessment")

    claim_id = st.text_input(
        "Claim ID",
        placeholder="CLM-1004",
        key="assessment_claim",
    )

    if st.button("Assess Claim"):
        if not claim_id.strip():
            st.warning("Enter a claim ID.")
            return

        with st.spinner("Running claim assessment..."):
            result = api_request(
                "POST",
                f"/claims/{claim_id}/preliminary-assessment",
            )

        if result:
            st.subheader("Assessment Result")

            st.write("**Claim:**", result["claim_id"])
            st.write("**Status:**", result["status"])
            st.write(
                "**Coverage:**",
                result.get("coverage_result"),
            )

            st.write(
                "**Missing Information:**",
                result.get("missing_information", []),
            )

            estimate = result.get("estimate", {})

            if estimate.get("total") is not None:
                st.metric(
                    "Indicative Repair Estimate",
                    f"₹{estimate['total']:,.2f}",
                )

            with st.expander("Execution Trace"):
                st.json(result.get("trace", []))


def submit_claim():
    st.header("Submit Claim for Human Review")

    claim_id = st.text_input(
        "Claim ID",
        placeholder="CLM-1004",
        key="submit_claim",
    )

    if st.button("Submit for Review"):
        if not claim_id.strip():
            st.warning("Enter a claim ID.")
            return

        with st.spinner("Submitting review request..."):
            result = api_request(
                "POST",
                f"/claims/{claim_id}/submit-for-review",
            )

        if result:
            if result.get("status") == "error":
                st.error(result.get("errors", []))
                return

            st.success("Review request created.")

            st.write("**Review ID:**", result["review_id"])
            st.write(
                "**AI Recommendation:**",
                result["ai_recommendation"],
            )
            st.write("**Status:**", result["status"])

def my_claims_panel():
    st.header("My Claims")

    if st.button("Refresh Claims"):
        st.rerun()

    reviews = api_request("GET", "/claims/my-reviews")

    if reviews is None:
        return

    if not reviews:
        st.info("No submitted claims found.")
        return

    for review in reviews:
        with st.container(border=True):
            st.subheader(review["claim_id"])

            col1, col2 = st.columns(2)

            with col1:
                st.write("**AI Recommendation:**", review["ai_recommendation"])
                st.write("**Current Status:**", review["status"])
                if review["status"]=="approved_for_next_step":
                    st.write(
                        "**Reviewer Decision:**",
                        "Approved by reviewer"
                    )
                elif review["status"]=="pending_review":
                     st.write(
                         "**Reviewer Decision:**",
                                            "Pending"
                                        )


            
            

            with col2:
                st.write(
                    "**Reviewer Remarks:**",
                    review.get("reviewer_remarks") or "No remarks",
                )

                amount = review.get("sanctioned_amount")

                if amount is not None:
                    st.metric("Sanctioned Amount", f"₹{amount:,.2f}")
                else:
                    st.write("**Sanctioned Amount:** Pending")

            st.caption(f"Submitted: {review['created_at']}")
def officer_panel():
    st.title("Claims Officer Panel")

    tab1, tab2, tab3, tab4 = st.tabs([
        "Knowledge Assistant",
        "Claim Assessment",
        "Submit for Review",
        "My Claims",
    ])

    with tab1:
        knowledge_assistant()

    with tab2:
        preliminary_assessment()

    with tab3:
        submit_claim()

    with tab4:
        my_claims_panel()


def review_decision_panel():
    st.header("Pending Reviews")

    reviews = api_request("GET", "/reviews/pending")

    if reviews is None:
        return

    if not reviews:
        st.info("No pending reviews.")
        return

    options = {
        f"{r['claim_id']} | {r['review_id']}": r
        for r in reviews
    }

    selected = st.selectbox("Select review", list(options))
    review = options[selected]

    st.write("**AI Recommendation:**", review["ai_recommendation"])
    st.write("**Rationale:**", review["rationale"])

    decision = st.selectbox(
        "Reviewer Decision",
        ["approve", "override", "request_more_information"],
    )

    reason = st.text_area("Reason")

    new_recommendation = None
    missing_items = []
    sanctioned_amount = None

    if decision == "approve":
        sanctioned_amount = st.number_input(
            "Sanctioned Amount (INR)",
            min_value=0.0,
            value=0.0,
            step=500.0,
        )

    if decision == "override":
        new_recommendation = st.selectbox(
            "New Recommendation",
            [
                "needs_review",
                "needs_information",
                "ready_for_human_review",
            ],
        )

    if decision == "request_more_information":
        items = st.text_area("Missing items (one per line)")

        missing_items = [
            item.strip()
            for item in items.splitlines()
            if item.strip()
        ]

    if st.button("Submit Decision"):
        if decision == "override" and not reason.strip():
            st.warning("An override reason is required.")
            return

        if decision == "request_more_information" and not missing_items:
            st.warning("Enter the missing information.")
            return

        if decision == "approve" and sanctioned_amount <= 0:
            st.warning("Enter a valid sanctioned amount.")
            return

        payload = {
            "decision": decision,
            "reason": reason,
            "new_recommendation": new_recommendation,
            "missing_items": missing_items,
            "sanctioned_amount": sanctioned_amount,
        }

        result = api_request(
            "POST",
            f"/reviews/{review['review_id']}/decision",
            payload,
        )

        if result:
            st.success("Review decision recorded.")

            st.write(
                "**Final Status:**",
                result["final_status"],
            )

            if result.get("sanctioned_amount") is not None:
                st.metric(
                    "Sanctioned Amount",
                    f"₹{result['sanctioned_amount']:,.2f}",
                )
def audit_panel():
    st.header("Case Audit History")

    claim_id = st.text_input(
        "Claim ID",
        placeholder="CLM-1004",
        key="audit_claim",
    )

    if st.button("View Audit"):
        if not claim_id.strip():
            st.warning("Enter a claim ID.")
            return

        result = api_request(
            "GET",
            f"/cases/{claim_id}/audit",
        )

        if result:
            for review in result["reviews"]:
                st.subheader(review["review_id"])

                st.write(
                    "**AI Recommendation:**",
                    review["ai_recommendation"],
                )

                st.write(
                    "**Current Status:**",
                    review["current_status"],
                )

                st.dataframe(
                    review["events"],
                    use_container_width=True,
                )


def reviewer_panel():
    st.title("Claims Reviewer Panel")

    tab1, tab2, tab3 = st.tabs([
        "Pending Reviews",
        "Case Audit",
        "Knowledge Assistant",
    ])

    with tab1:
        review_decision_panel()

    with tab2:
        audit_panel()

    with tab3:
        knowledge_assistant()


def main():
    if not st.session_state.get("authenticated"):
        login()
        return

    role = st.session_state["role"]

    st.sidebar.title("KnowledgeHub")

    st.sidebar.write(
        "**User:**",
        st.session_state["username"],
    )

    st.sidebar.write("**Role:**", role)

    logout()

    if role == "claims_officer":
        officer_panel()

    elif role == "claims_reviewer":
        reviewer_panel()

    else:
        st.error("Unauthorized role.")


if __name__ == "__main__":
    main()