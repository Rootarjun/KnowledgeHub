import os
from html import escape

import requests
import streamlit as st
from dotenv import load_dotenv


load_dotenv()

API_URL = os.getenv(
    "API_BASE_URL",
    "http://127.0.0.1:8000",
).rstrip("/")


st.set_page_config(
    page_title="KnowledgeHub | Claims Workspace",
    page_icon="📋",
    layout="wide",
    initial_sidebar_state="expanded",
)


CSS = """
<style>
.stApp {
    background: #f5f7fb;
    color: #17243b;
}

.block-container {
    padding-top: 2rem;
    padding-bottom: 3rem;
    max-width: 1250px;
}

[data-testid="stSidebar"] {
    background: #101f3b;
}

[data-testid="stSidebar"] * {
    color: #e9f0ff;
}

[data-testid="stSidebar"] .stButton button {
    background: #263b5f;
    border: 1px solid #405679;
    color: white;
}

[data-testid="stSidebar"] .stButton button:hover {
    background: #34517e;
    color: white;
}

h1, h2, h3 {
    color: #142743;
    letter-spacing: -0.025em;
}

.stButton button[kind="primary"],
.stFormSubmitButton button[kind="primary"] {
    background-color: #2463eb !important;
    border-color: #2463eb !important;
    color: white !important;
    border-radius: 9px;
}

.stButton button[kind="primary"]:hover,
.stFormSubmitButton button[kind="primary"]:hover {
    background-color: #1d4ed8 !important;
    border-color: #1d4ed8 !important;
}

.stButton button,
.stFormSubmitButton button {
    border-radius: 9px;
}

[data-testid="stMetric"] {
    background: white;
    padding: 1rem;
    border: 1px solid #e4eaf3;
    border-radius: 14px;
}

[data-testid="stMetricValue"] {
    font-size: 1.5rem;
    overflow-wrap: anywhere;
}

[data-testid="stVerticalBlockBorderWrapper"] {
    border-radius: 14px;
}

.hero {
    background: linear-gradient(115deg, #142d55, #2357a4);
    color: white;
    border-radius: 18px;
    padding: 27px 30px;
    margin-bottom: 22px;
}

.hero h1 {
    color: white;
    margin: 0 0 6px;
    font-size: 2rem;
}

.hero p {
    margin: 0;
    color: #d7e6ff;
}

.eyebrow {
    font-size: 0.78rem;
    letter-spacing: 0.12em;
    text-transform: uppercase;
    color: #a9c9ff;
    font-weight: 700;
}

.page-intro {
    color: #617089;
    margin: -10px 0 22px;
}

.status-card {
    background: white;
    border: 1px solid #e4eaf3;
    border-radius: 14px;
    padding: 20px;
    min-height: 115px;
}

.status-label {
    color: #64748b;
    font-size: 0.85rem;
    margin-bottom: 12px;
}

.status-value {
    color: #17243b;
    font-size: 1.15rem;
    font-weight: 700;
    overflow-wrap: anywhere;
    word-break: break-word;
}

.status-success {
    color: #15803d;
}

.status-warning {
    color: #b45309;
}

.status-danger {
    color: #dc2626;
}

.status-neutral {
    color: #17243b;
}

.small-muted {
    color: #64748b;
    font-size: 0.87rem;
}
</style>
"""

st.markdown(CSS, unsafe_allow_html=True)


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
            timeout=(10, 120),
        )

        response.raise_for_status()

        if response.status_code == 204:
            return {}

        return response.json()

    except requests.exceptions.Timeout:
        st.error("The request timed out. Please try again.")

    except requests.exceptions.ConnectionError:
        st.error("Unable to connect to KnowledgeHub API.")

    except requests.exceptions.HTTPError as error:
        status = error.response.status_code

        if status == 401:
            st.error("Authentication failed. Please sign in again.")

        elif status == 403:
            st.error("You are not authorized to perform this action.")

        elif status == 404:
            st.error("The requested resource was not found.")

        else:
            st.error(f"API request failed (HTTP {status}).")

    except requests.exceptions.RequestException:
        st.error("An unexpected network error occurred.")

    except ValueError:
        st.error("The API returned an invalid response.")

    return None


def heading(title, description):
    st.title(title)

    st.markdown(
        f'<p class="page-intro">{escape(description)}</p>',
        unsafe_allow_html=True,
    )


def format_label(value):
    if value is None or value == "":
        return "Not available"

    return str(value).replace("_", " ").strip().title()


def status_color(value):
    status = str(value or "").lower()

    if status in (
        "approved",
        "approved_for_next_step",
        "covered",
        "ready_for_human_review",
    ):
        return "status-success"

    if status in (
        "not_covered",
        "rejected",
        "error",
    ):
        return "status-danger"

    if status in (
        "pending_review",
        "needs_review",
        "needs_information",
        "under_review",
    ):
        return "status-warning"

    return "status-neutral"


def status_card(label, value, is_status=True):
    color = status_color(value) if is_status else "status-neutral"

    st.markdown(
        f"""
        <div class="status-card">
            <div class="status-label">
                {escape(str(label))}
            </div>
            <div class="status-value {color}">
                {escape(format_label(value) if is_status else str(value))}
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def display_amount(amount):
    try:
        return f"₹{float(amount):,.2f}"

    except (TypeError, ValueError):
        return "Not available"


def login():
    st.markdown(
        """
        <div class="hero">
            <div class="eyebrow">Secure claims workspace</div>
            <h1>KnowledgeHub</h1>
            <p>Insurance Claim Assessment System</p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    left, center, right = st.columns([1, 1.35, 1])

    with center:
        with st.container(border=True):
            st.subheader("Welcome back")

            st.caption(
                "Sign in using your existing KnowledgeHub credentials."
            )

            with st.form("login_form"):
                username = st.text_input("Username")

                password = st.text_input(
                    "Password",
                    type="password",
                )

                submitted = st.form_submit_button(
                    "Sign in",
                    use_container_width=True,
                    type="primary",
                )

            if submitted:
                if not username.strip() or not password:
                    st.warning("Enter your username and password.")
                    return

                try:
                    with st.spinner("Signing in..."):
                        response = requests.get(
                            f"{API_URL}/auth/me",
                            auth=(username, password),
                            timeout=10,
                        )

                        response.raise_for_status()
                        user = response.json()

                    st.session_state.update(
                        authenticated=True,
                        username=username,
                        password=password,
                        role=user["role"],
                    )

                    st.rerun()

                except (
                    requests.exceptions.RequestException,
                    ValueError,
                    KeyError,
                ):
                    st.error(
                        "Login failed. Check your credentials or API."
                    )


def logout():
    if st.sidebar.button(
        "↪ Log out",
        use_container_width=True,
    ):
        st.session_state.clear()
        st.rerun()


def show_answer(result):
    if result is None:
        return

    with st.container(border=True):
        st.subheader("Answer")

        st.write(
            result.get("answer", "No answer available.")
        )

        if result.get("abstained"):
            st.warning(
                "The system could not provide a grounded answer."
            )

        citations = result.get("citations", [])

        if citations:
            st.caption(
                "Citations: " + ", ".join(map(str, citations))
            )

        with st.expander("Retrieved Evidence"):
            chunks = result.get("retrieved_chunks", [])

            if not chunks:
                st.info("No retrieved evidence available.")

            for chunk in chunks:
                st.markdown(
                    f"**{escape(str(chunk.get('chunk_id', 'Unknown')))}**"
                )

                st.write(chunk.get("text", ""))
                st.divider()


def knowledge_assistant():
    heading(
        "Knowledge Assistant",
        "Ask grounded questions about policies, procedures and historical claims.",
    )

    with st.container(border=True):
        with st.form("knowledge_form"):
            question = st.text_area(
                "Your question",
                placeholder="What documents are required for a motor claim?",
                height=115,
            )

            source_types = st.multiselect(
                "Document types (optional)",
                [
                    "policy",
                    "sop",
                    "historical_claim",
                ],
            )

            submitted = st.form_submit_button(
                "Search Knowledge Base",
                type="primary",
                use_container_width=True,
            )

        if submitted:
            if not question.strip():
                st.warning("Enter a question.")
                return

            payload = {
                "question": question,
                "source_types": source_types or None,
                "top_k": 5,
                "session_id": st.session_state["username"],
            }

            st.session_state.pop("knowledge_result", None)

            with st.spinner("Searching knowledge base..."):
                st.session_state["knowledge_result"] = api_request(
                    "POST",
                    "/knowledge/query",
                    payload,
                )

    result = st.session_state.get("knowledge_result")

    if result is not None:
        show_answer(result)


def preliminary_assessment():
    heading(
        "Preliminary Claim Assessment",
        "Generate a review-ready assessment with supporting evidence.",
    )

    with st.container(border=True):
        st.subheader("Claim Assessment")

        with st.form("assessment_form"):
            claim_id = st.text_input(
                "Claim ID",
                placeholder="CLM-1004",
            )

            submitted = st.form_submit_button(
                "Assess Claim",
                type="primary",
                use_container_width=True,
            )

        if submitted:
            claim_id = claim_id.strip()

            if not claim_id:
                st.warning("Please enter a Claim ID.")
                return

            st.session_state.pop("assessment_result", None)

            with st.spinner("Running claim assessment..."):
                result = api_request(
                    "POST",
                    f"/claims/{claim_id}/preliminary-assessment",
                )

            if result is not None:
                st.session_state["assessment_result"] = result

    result = st.session_state.get("assessment_result")

    if not result:
        return

    st.markdown("## Assessment Result")

    claim_id = result.get("claim_id", "Not available")
    status = result.get("status", "unknown")
    coverage = result.get("coverage_result", "unknown")

    col1, col2, col3 = st.columns(3)

    with col1:
        status_card(
            "Claim ID",
            claim_id,
            is_status=False,
        )

    with col2:
        status_card(
            "Assessment Status",
            status,
        )

    with col3:
        status_card(
            "Policy Coverage",
            coverage,
        )

    st.write("")

    left, right = st.columns([1.5, 1])

    with left:
        with st.container(border=True):
            st.subheader("Missing Information")

            missing = result.get("missing_information")

            if missing is None:
                st.info(
                    "Missing-information details are unavailable."
                )

            elif missing:
                if isinstance(missing, list):
                    for item in missing:
                        st.warning(str(item))
                else:
                    st.warning(str(missing))

            else:
                st.success(
                    "No missing information reported."
                )

    with right:
        with st.container(border=True):
            st.subheader("Repair Estimate")

            estimate = result.get("estimate") or {}

            if isinstance(estimate, dict):
                total = estimate.get("total")
            else:
                total = None

            if total is not None:
                st.metric(
                    "Indicative Repair Cost",
                    display_amount(total),
                )
            else:
                st.info(
                    "Repair estimate not available."
                )

    with st.expander(
        "Execution Trace",
        expanded=False,
    ):
        trace = result.get("trace", [])

        if trace:
            st.json(trace)
        else:
            st.info(
                "No execution trace available."
            )

    st.caption(
        "This assessment is advisory. "
        "Final claim decisions require authorized human review."
    )


def submit_claim():
    heading(
        "Submit for Human Review",
        "Send a claim assessment into the existing reviewer workflow.",
    )

    with st.container(border=True):
        with st.form("submit_form"):
            claim_id = st.text_input(
                "Claim ID",
                placeholder="CLM-1004",
            )

            submitted = st.form_submit_button(
                "Submit for Review",
                type="primary",
                use_container_width=True,
            )

        if submitted:
            if not claim_id.strip():
                st.warning("Enter a Claim ID.")
                return

            with st.spinner("Submitting review request..."):
                result = api_request(
                    "POST",
                    f"/claims/{claim_id.strip()}/submit-for-review",
                )

            if result:
                if result.get("status") == "error":
                    st.error(
                        str(result.get("errors", []))
                    )
                    return

                st.success(
                    "Review request created successfully."
                )

                col1, col2, col3 = st.columns(3)

                with col1:
                    status_card(
                        "Review ID",
                        result.get("review_id", "N/A"),
                        is_status=False,
                    )

                with col2:
                    status_card(
                        "AI Recommendation",
                        result.get("ai_recommendation"),
                    )

                with col3:
                    status_card(
                        "Review Status",
                        result.get("status"),
                    )


def my_claims_panel():
    heading(
        "My Claims",
        "Track your submitted claims and reviewer decisions.",
    )

    if st.button("↻ Refresh Claims"):
        st.rerun()

    reviews = api_request(
        "GET",
        "/claims/my-reviews",
    )

    if reviews is None:
        return

    if not reviews:
        st.info("No submitted claims found.")
        return

    st.metric(
        "Submitted Claims",
        len(reviews),
    )

    for review in reviews:
        with st.container(border=True):
            col1, col2 = st.columns([2, 1])

            with col1:
                st.subheader(
                    review.get("claim_id", "Unknown Claim")
                )

                st.write(
                    "**AI Recommendation:**",
                    format_label(
                        review.get("ai_recommendation")
                    ),
                )

                status = review.get("status", "unknown")

                st.write(
                    "**Current Status:**",
                    format_label(status),
                )

                if status == "approved_for_next_step":
                    st.success(
                        "Reviewer decision: Approved by reviewer"
                    )

                elif status == "pending_review":
                    st.info(
                        "Reviewer decision: Pending"
                    )

                st.caption(
                    f"Submitted: {review.get('created_at', 'N/A')}"
                )

            with col2:
                amount = review.get("sanctioned_amount")

                if amount is not None:
                    st.metric(
                        "Sanctioned Amount",
                        display_amount(amount),
                    )
                else:
                    st.write(
                        "**Sanctioned Amount:** Pending"
                    )

                st.write(
                    "**Reviewer Remarks:**",
                    review.get("reviewer_remarks")
                    or "No remarks",
                )


def review_decision_panel():
    heading(
        "Pending Reviews",
        "Review AI recommendations and record a human decision.",
    )

    reviews = api_request(
        "GET",
        "/reviews/pending",
    )

    if reviews is None:
        return

    if not reviews:
        st.success("No pending reviews.")
        return

    st.metric(
        "Pending Reviews",
        len(reviews),
    )

    options = {
        f"{r['claim_id']} | {r['review_id']}": r
        for r in reviews
    }

    selected = st.selectbox(
        "Select Review",
        list(options),
    )

    review = options[selected]

    with st.container(border=True):
        st.markdown("**AI Recommendation**")

        st.info(
            format_label(
                review.get("ai_recommendation")
            )
        )

        st.markdown("**Rationale**")

        st.write(
            review.get("rationale")
            or "No rationale available."
        )

        with st.form(
            f"decision_form_{review['review_id']}"
        ):
            st.subheader("Reviewer Decision")

            decision = st.selectbox(
                "Decision",
                [
                    "approve",
                    "override",
                    "request_more_information",
                ],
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

            elif decision == "override":
                new_recommendation = st.selectbox(
                    "New Recommendation",
                    [
                        "needs_review",
                        "needs_information",
                        "ready_for_human_review",
                    ],
                )

            else:
                items = st.text_area(
                    "Missing Items (one per line)"
                )

                missing_items = [
                    item.strip()
                    for item in items.splitlines()
                    if item.strip()
                ]

            submitted = st.form_submit_button(
                "Submit Decision",
                type="primary",
                use_container_width=True,
            )

        if submitted:
            if decision == "override" and not reason.strip():
                st.warning(
                    "An override reason is required."
                )
                return

            if (
                decision == "request_more_information"
                and not missing_items
            ):
                st.warning(
                    "Enter the missing information."
                )
                return

            if (
                decision == "approve"
                and sanctioned_amount <= 0
            ):
                st.warning(
                    "Enter a valid sanctioned amount."
                )
                return

            payload = {
                "decision": decision,
                "reason": reason,
                "new_recommendation": new_recommendation,
                "missing_items": missing_items,
                "sanctioned_amount": sanctioned_amount,
            }

            with st.spinner("Recording reviewer decision..."):
                result = api_request(
                    "POST",
                    f"/reviews/{review['review_id']}/decision",
                    payload,
                )

            if result:
                st.success(
                    "Review decision recorded successfully."
                )

                st.write(
                    "**Final Status:**",
                    format_label(
                        result.get("final_status")
                    ),
                )

                if result.get("sanctioned_amount") is not None:
                    st.metric(
                        "Sanctioned Amount",
                        display_amount(
                            result["sanctioned_amount"]
                        ),
                    )


def audit_panel():
    heading(
        "Case Audit History",
        "Inspect the recorded review and decision history for a claim.",
    )

    with st.form("audit_form"):
        claim_id = st.text_input(
            "Claim ID",
            placeholder="CLM-1004",
        )

        submitted = st.form_submit_button(
            "View Audit",
            type="primary",
        )

    if submitted:
        if not claim_id.strip():
            st.warning("Enter a Claim ID.")
            return

        st.session_state.pop("audit_result", None)

        with st.spinner("Loading audit history..."):
            st.session_state["audit_result"] = api_request(
                "GET",
                f"/cases/{claim_id.strip()}/audit",
            )

    result = st.session_state.get("audit_result")

    if result:
        reviews = result.get("reviews", [])

        if not reviews:
            st.info("No audit reviews found.")

        for review in reviews:
            title = (
                f"Review {review.get('review_id', 'N/A')} | "
                f"{format_label(review.get('current_status'))}"
            )

            with st.expander(
                title,
                expanded=True,
            ):
                st.write(
                    "**AI Recommendation:**",
                    format_label(
                        review.get("ai_recommendation")
                    ),
                )

                st.write(
                    "**Current Status:**",
                    format_label(
                        review.get("current_status")
                    ),
                )

                events = review.get("events", [])

                if events:
                    st.dataframe(
                        events,
                        use_container_width=True,
                        hide_index=True,
                    )
                else:
                    st.info(
                        "No audit events available."
                    )


def dashboard(role):
    name = escape(
        st.session_state["username"]
    )

    st.markdown(
        f"""
        <div class="hero">
            <div class="eyebrow">KnowledgeHub Workspace</div>
            <h1>Welcome back, {name}</h1>
            <p>
                AI-assisted motor insurance claims
                • Human-reviewed decisions
            </p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    st.subheader("Your Workspace")

    if role == "claims_officer":
        pages = [
            (
                "Knowledge Assistant",
                "Find grounded answers and citations.",
            ),
            (
                "Claim Assessment",
                "Run a preliminary assessment.",
            ),
            (
                "Submit for Review",
                "Route a claim to a human reviewer.",
            ),
            (
                "My Claims",
                "Track outcomes and remarks.",
            ),
        ]

    else:
        pages = [
            (
                "Pending Reviews",
                "Record review decisions.",
            ),
            (
                "Case Audit",
                "Inspect the decision history.",
            ),
            (
                "Knowledge Assistant",
                "Check policy and SOP evidence.",
            ),
        ]

    cols = st.columns(2)

    for index, (page, description) in enumerate(pages):
        with cols[index % 2]:
            with st.container(border=True):
                st.subheader(page)
                st.write(description)

                if st.button(
                    f"Open {page} →",
                    key=f"home_{page}",
                    use_container_width=True,
                ):
                    st.session_state["page"] = page
                    st.rerun()

    st.caption(
        "All assessments are advisory. "
        "Final claim decisions remain with authorized human reviewers."
    )


PAGES = {
    "Knowledge Assistant": knowledge_assistant,
    "Claim Assessment": preliminary_assessment,
    "Submit for Review": submit_claim,
    "My Claims": my_claims_panel,
    "Pending Reviews": review_decision_panel,
    "Case Audit": audit_panel,
}


def main():
    if not st.session_state.get("authenticated"):
        login()
        return

    role = st.session_state.get("role")

    if role not in (
        "claims_officer",
        "claims_reviewer",
    ):
        st.error("Unauthorized role.")

        if st.button("Log out"):
            st.session_state.clear()
            st.rerun()

        return

    st.sidebar.markdown("## 📋 KnowledgeHub")
    st.sidebar.caption("CLAIMS WORKSPACE")
    st.sidebar.divider()

    st.sidebar.write(
        "**User:**",
        st.session_state["username"],
    )

    st.sidebar.write(
        "**Role:**",
        format_label(role),
    )

    st.sidebar.divider()

    if role == "claims_officer":
        navigation = [
            "Dashboard",
            "Knowledge Assistant",
            "Claim Assessment",
            "Submit for Review",
            "My Claims",
        ]

    else:
        navigation = [
            "Dashboard",
            "Pending Reviews",
            "Case Audit",
            "Knowledge Assistant",
        ]

    if st.session_state.get("page") not in navigation:
        st.session_state["page"] = "Dashboard"

    selected = st.sidebar.radio(
        "Navigation",
        navigation,
        index=navigation.index(
            st.session_state["page"]
        ),
    )

    st.session_state["page"] = selected

    st.sidebar.divider()
    logout()

    if selected == "Dashboard":
        dashboard(role)

    else:
        PAGES[selected]()


if __name__ == "__main__":
    main()