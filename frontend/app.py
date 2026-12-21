import os
import json
import sqlite3
import time
from html import escape
from pathlib import Path

import requests
import streamlit as st
from dotenv import load_dotenv
from claim_selector import filter_claim_choices, read_claim_choices

load_dotenv()

API_URL = os.getenv("API_BASE_URL", "http://127.0.0.1:8000")

st.set_page_config(
    page_title="KnowledgeHub",
    page_icon="📋",
    layout="wide",
)


st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=DM+Sans:wght@400;500;600;700&family=Outfit:wght@500;600;700;800&display=swap');
.stApp { background: linear-gradient(130deg, #f1faff 0%, #fff9ef 54%, #f6f3ff 100%); color: #183153; font-family: 'DM Sans', sans-serif; }
.block-container { max-width: 1320px; padding-top: 2rem; padding-bottom: 4rem; }
[data-testid="stSidebar"] { background: linear-gradient(180deg, #e8f6ff, #fff0df); border-right: 1px solid #d7e8f4; }
[data-testid="stSidebar"] * { color: #183153; }
h1, h2, h3 { font-family: 'Outfit', sans-serif; color: #183153; }
.hero { padding: 2rem 2.3rem; border-radius: 24px; background: linear-gradient(110deg, #2877c5, #52b7bb 58%, #ffbd74); color: white; margin-bottom: 1.5rem; box-shadow: 0 15px 35px rgba(50,115,165,.17); }
.hero h1 { color: white; margin: .2rem 0; }
.hero p, .hero small { color: #f7fcff; margin: 0; }
.eyebrow { font-size: .78rem; letter-spacing: .16em; text-transform: uppercase; font-weight: 700; }
.tab-description { color: #60718b; font-size: 1.04rem; margin-top: -.3rem; margin-bottom: 1.4rem; }
div[data-testid="stVerticalBlockBorderWrapper"] > div { border-color: #dbe8f5; border-radius: 18px; background: rgba(255,255,255,.84); }
div.stButton > button, div.stFormSubmitButton > button { border-radius: 11px; }
div.stButton > button { white-space: nowrap; font-size: .9rem; }
div.stButton > button[kind="primary"], div.stFormSubmitButton > button[kind="primary"] { background: #257bca; border: 0; color: white; font-weight: 700; }
button[data-baseweb="tab"] { font-weight: 700; padding: .65rem 1rem; }
div[data-testid="stMetric"] { background: #eef9ff; border: 1px solid #d7eefa; border-radius: 14px; padding: .65rem 1rem; }
.assessment-table { width: 100%; border-collapse: separate; border-spacing: 0; overflow: hidden; border: 1px solid #cfe2ef; border-radius: 16px; color: #183153; background: #f8fcff; }
.assessment-table th, .assessment-table td { padding: .8rem 1rem; text-align: left; vertical-align: top; border-bottom: 1px solid #dceaf3; }
.assessment-table tr:last-child td { border-bottom: 0; }
.assessment-table .assessment-section th { background: linear-gradient(100deg, #d9f1fb, #eaf5ff 55%, #fff1db); color: #174c77; font-family: 'Outfit', sans-serif; font-size: 1.04rem; }
.assessment-table .assessment-label { width: 30%; min-width: 170px; background: #eef8ff; font-weight: 700; }
.assessment-table .assessment-value { background: #fffdf8; overflow-wrap: anywhere; white-space: normal; }
.assessment-table .assessment-total .assessment-label, .assessment-table .assessment-total .assessment-value { background: #e4f6f0; color: #136551; font-weight: 800; font-size: 1.1rem; }
.assessment-empty { color: #71859b; }
.assessment-chip { display: inline-block; margin: .12rem .35rem .12rem 0; padding: .2rem .55rem; border-radius: 8px; background: #e4f2ff; }
.assessment-table .tone-green .assessment-label, .assessment-table .tone-green .assessment-value { background: #e2f5ec; color: #176747; }
.assessment-table .tone-yellow .assessment-label, .assessment-table .tone-yellow .assessment-value { background: #fff2ce; color: #805c17; }
.assessment-table .tone-pink .assessment-label, .assessment-table .tone-pink .assessment-value { background: #fbe8f2; color: #8b3967; }
.assessment-table .tone-red .assessment-label, .assessment-table .tone-red .assessment-value { background: #fde8e5; color: #a43d3d; }
.assessment-table .tone-blue .assessment-label, .assessment-table .tone-blue .assessment-value { background: #e4f2ff; color: #285b90; }
.claim-status-card { border-radius: 14px; padding: .85rem 1rem; margin: .6rem 0; border: 1px solid transparent; font-weight: 700; }
.claim-status-card small { display: block; margin-bottom: .2rem; font-size: .78rem; font-weight: 600; opacity: .82; }
.claim-status-card.tone-green { background: #e2f5ec; color: #176747; border-color: #b9e4d0; }
.claim-status-card.tone-yellow { background: #fff2ce; color: #805c17; border-color: #f1dda7; }
.claim-status-card.tone-pink { background: #fbe8f2; color: #8b3967; border-color: #edc7dc; }
.claim-status-card.tone-red { background: #fde8e5; color: #a43d3d; border-color: #f0c4c0; }
.claim-status-card.tone-blue { background: #e4f2ff; color: #285b90; border-color: #c5def5; }
</style>
""", unsafe_allow_html=True)


def tab_intro(title, description):
    st.header(title)
    st.markdown(f'<p class="tab-description">{description}</p>', unsafe_allow_html=True)


def set_claim_filter(filter_key: str, value: str):
    st.session_state[filter_key] = value


def show_claim_table(claims: list[dict]):
    with st.container(border=True):
        st.subheader("Claims database")
        st.caption("All claim fields are shown below. Scroll horizontally to see every column.")
        if not claims:
            st.info("No claims to display for the selected filter.")
            return
        rows = []
        for claim in claims:
            rows.append({
                **claim,
                "evidence_present": ", ".join(claim["evidence_present"]),
                "evidence_missing": ", ".join(claim["evidence_missing"]),
                "reviewed": "Reviewed" if claim["reviewed"] else "Left to review",
                "review_status": claim["review_status"] or "No review",
            })
        st.dataframe(rows, use_container_width=True, hide_index=True, height=340)


def assessment_value(value):
    if value is None or value == "" or value == []:
        return '<span class="assessment-empty">Not available</span>'
    if isinstance(value, bool):
        return "Yes" if value else "No"
    if isinstance(value, list):
        return "".join(
            f'<span class="assessment-chip">{escape(str(item))}</span>'
            for item in value
        )
    if isinstance(value, dict):
        return escape(json.dumps(value, ensure_ascii=False))
    return escape(str(value))


def display_recommendation(value):
    if value in {"approved", "ready_for_human_review"}:
        return "Approved (Ready for human review)"
    return value


def status_tone(value, decision=None):
    if decision == "override":
        return "pink"
    if decision == "reject" or value in {"rejected", "reject", "not_covered", "error"}:
        return "red"
    if value in {"approved", "ready_for_human_review", "approved_for_next_step", "approve"}:
        return "green"
    if value in {"needs_information", "request_more_information"}:
        return "blue"
    if value in {"pending_review", "pending", "registered", "needs_review"}:
        return "yellow"
    if value in {"override", "overridden"}:
        return "pink"
    return "blue"


def status_label(value, decision=None):
    if decision == "override":
        return "Overridden"
    labels = {
        "pending_review": "Pending review",
        "approved_for_next_step": "Approved",
        "needs_information": "Needs information",
        "needs_review": "Needs review",
        "request_more_information": "More information requested",
        "review_submitted": "Review submitted",
    }
    return labels.get(value, str(value).replace("_", " ").title()) if value else "No review"


def claim_status_card(status, decision=None, sanctioned_amount=None, title="Claim status"):
    tone = status_tone(status, decision)
    label = status_label(status, decision)
    amount = (
        f"<br>Sanctioned amount: ₹{sanctioned_amount:,.2f}"
        if tone == "green" and sanctioned_amount is not None else ""
    )
    return (
        f'<div class="claim-status-card tone-{tone}"><small>{escape(title)}:</small>'
        f'<div>{escape(label)}</div>{amount}</div>'
    )


def decision_option_label(value):
    labels = {
        "approve": "🟢 Approve",
        "request_more_information": "🔵 Request more information",
        "override": "🩷 Override",
        "reject": "🔴 Reject",
    }
    return labels[value]


def assessment_result_table(claim: dict, response: dict) -> str:
    """Build one readable table from the fetched claim and agent report."""
    report = response.get("report") or response
    estimate = report.get("estimate") or response.get("estimate") or {}
    policy_finding = report.get("policy_finding") or {}
    evidence_finding = report.get("evidence_finding") or {}
    currency = estimate.get("currency", "INR")
    rows = []

    def section(title):
        rows.append(
            f'<tr class="assessment-section"><th colspan="2">{escape(title)}</th></tr>'
        )

    def field(label, value, total=False, tone=None):
        classes = ["assessment-total"] if total else []
        if tone:
            classes.append(f"tone-{tone}")
        row_class = f' class="{" ".join(classes)}"' if classes else ""
        rows.append(
            f'<tr{row_class}><th class="assessment-label">{escape(label)}</th>'
            f'<td class="assessment-value">{assessment_value(value)}</td></tr>'
        )

    def amount(value):
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            symbol = "₹" if currency == "INR" else f"{currency} "
            return f"{symbol}{value:,.2f}"
        return value

    section("Claim record")
    for key, value in claim.items():
        label = key.replace("_", " ").title().replace(" Id", " ID")
        if key in {"estimated_damage_amount", "sanctioned_amount"} and value is not None:
            field(label, amount(value), tone="green")
        elif key == "evidence_missing":
            field(label, value, tone="red")
        elif key in {"claim_status", "review_status"}:
            decision = claim.get("review_decision") if key == "review_status" else None
            field(label, status_label(value, decision), tone=status_tone(value, decision))
        elif key == "review_decision" and value:
            field(label, status_label(value), tone=status_tone(value))
        else:
            field(label, value)

    section("Agent assessment")
    field("Summary", report.get("summary"))
    policy_status = report.get("policy_status", response.get("policy_status"))
    field("Policy status", "Active on incident date" if policy_status is True
          else "Inactive on incident date" if policy_status is False else policy_status)
    field("Coverage result", report.get("coverage_result", response.get("coverage_result")))
    field("Missing information", report.get("missing_information", response.get("missing_information")))
    field("Uncertainty", report.get("uncertainty"))
    field("Explanation", policy_finding.get("explanation"))
    recommendation = report.get("recommendation", response.get("recommendation"))
    status = response.get("status")
    field("Recommendation", display_recommendation(recommendation), tone=status_tone(recommendation))
    field("Status", display_recommendation(status), tone=status_tone(status))

    section("Estimate cost calculation")
    field("Damage type", estimate.get("damage_type"))
    field("Vehicle type", estimate.get("vehicle_type"))
    field("Severity", estimate.get("severity"))
    for item, cost in (estimate.get("line_items") or {}).items():
        field(f"Part: {item.replace('_', ' ').title()}", amount(cost))
    field("Parts total", amount(estimate.get("parts_total")))
    field("Labour hours", estimate.get("labour_hours"))
    field("Labour rate per hour", amount(estimate.get("labour_rate")))
    field("Labour total", amount(estimate.get("labour_total")))
    field("Severity multiplier", estimate.get("severity_multiplier"))
    if all(isinstance(estimate.get(key), (int, float)) for key in
           ("parts_total", "labour_total", "severity_multiplier")):
        subtotal = (estimate["parts_total"] + estimate["labour_total"]) * estimate["severity_multiplier"]
        field("Subtotal (parts + labour) × severity", amount(subtotal))
    field("Tax", amount(estimate.get("tax")))
    field("Estimated total", amount(estimate.get("total")), total=True)
    field("Calculation assumptions", estimate.get("assumptions"))

    section("Policy finding")
    for key in ("applicable_clauses", "exclusions", "conflicts", "citations"):
        field(key.replace("_", " ").title(), policy_finding.get(key))

    section("Evidence finding")
    for key in ("required_evidence", "present_evidence", "missing_evidence", "next_step", "citations"):
        field(key.replace("_", " ").title(), evidence_finding.get(key))

    return '<table class="assessment-table"><tbody>' + "".join(rows) + "</tbody></table>"


def claim_picker(panel_key: str):
    """Show claim filters and a colour-coded dropdown for one panel."""
    try:
        claims = read_claim_choices()
    except (FileNotFoundError, sqlite3.Error) as error:
        st.error(f"Could not load claims: {error}")
        return None, []

    filter_key = f"{panel_key}_filter"
    st.session_state.setdefault(filter_key, "All claims")
    reviewed_count = sum(claim["reviewed"] for claim in claims)
    left_count = sum(not claim["reviewed"] and claim["review_status"] != "pending_review" for claim in claims)
    pending_count = sum(claim["review_status"] == "pending_review" for claim in claims)
    st.caption(f"{reviewed_count} reviewed · {pending_count} pending · {left_count} left to review")
    filters = (
        ("All claims", "All claims"),
        ("Left to review", "Left to review"),
        ("Already reviewed", "Already reviewed"),
    )
    st.caption("Filter claims")
    columns = st.columns([1, 1.3, 1.7])
    for column, (label, value) in zip(columns, filters):
        with column:
            st.button(
                label, key=f"{panel_key}_{value}",
                type="primary" if st.session_state[filter_key] == value else "secondary",
                use_container_width=True, on_click=set_claim_filter,
                args=(filter_key, value),
            )

    active_filter = st.session_state[filter_key]
    visible = filter_claim_choices(claims, active_filter)
    if not visible:
        st.info("No claims match this filter.")
        return None, []

    by_id = {claim["claim_id"]: claim for claim in visible}
    selected_key = f"{panel_key}_claim_id"
    if st.session_state.get(selected_key) not in by_id:
        st.session_state[selected_key] = visible[0]["claim_id"]

    claim_id = st.selectbox(
        "Claim ID", list(by_id), key=selected_key,
        format_func=lambda value: (
            f"{'🟢' if by_id[value]['reviewed'] else '🔴'} {value}"
            f" · {by_id[value]['damage_type'].replace('_', ' ').title()}"
        ),
    )
    claim = by_id[claim_id]
    if claim["reviewed"]:
        st.success(f"Reviewed · {claim['review_status'].replace('_', ' ').title()}")
    elif claim["review_status"] == "pending_review":
        st.error("Left to review · Submitted and awaiting a reviewer")
    else:
        st.error("Left to review · No completed review")
    return claim_id, visible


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
        response = error.response
        try:
            detail = response.json().get("detail", response.text)
        except ValueError:
            detail = response.text
        st.error(f"{method} {endpoint} failed ({response.status_code}): {detail}")

    except requests.exceptions.RequestException as error:
        st.error(f"Connection error: {error}")

    return None


def api_stream(endpoint, payload=None, show_tokens=False):
    """Consume server-sent events and update the page as work progresses."""
    stage = st.empty()
    draft = st.empty() if show_tokens else None
    text_so_far = ""
    result = None
    router_trace = []
    try:
        with requests.post(
            f"{API_URL}{endpoint}", json=payload,
            auth=(st.session_state["username"], st.session_state["password"]),
            timeout=(10, 240 if endpoint == "/knowledge/query/stream" else 60), stream=True,
        ) as response:
            response.raise_for_status()
            event_name = None
            for line in response.iter_lines(decode_unicode=True):
                if not line:
                    event_name = None
                elif line.startswith("event: "):
                    event_name = line[7:]
                elif line.startswith("data: "):
                    data = json.loads(line[6:])
                    if event_name == "status":
                        stage.info(data["message"] + "…")
                    elif event_name == "router":
                        router_trace.append(data["message"])
                        stage.info(data["message"])
                    elif event_name == "token" and draft is not None:
                        text_so_far += data["text"]
                        draft.markdown(text_so_far + " ▌")
                        time.sleep(0.025)
                    elif event_name == "result":
                        result = data
                    elif event_name == "error":
                        st.error(data.get("message", "The request could not be completed."))
    except requests.exceptions.HTTPError as error:
        st.error(f"{endpoint} failed ({error.response.status_code}): {error.response.text}")
    except requests.exceptions.RequestException as error:
        st.error(f"Connection error: {error}")
    finally:
        stage.empty()
        if draft is not None:
            draft.empty()
    if result is not None and router_trace:
        result["router_trace"] = router_trace
    return result


def login():
    st.markdown('<div class="hero"><small class="eyebrow">KnowledgeHub · Claims workspace</small><h1>Welcome back</h1><p>Sign in to submit, assess, or review claims.</p></div>', unsafe_allow_html=True)
    left, right = st.columns([1, 1], gap="large")
    with right:
        with st.container(border=True):
            st.subheader("Your workspace")
            st.write("**Claims officers** can search guidance, assess claims, and submit them for review.")
            st.write("**Claims reviewers** can decide pending reviews and inspect case history.")
            st.write("**Users** can submit a new claim.")

    with left:
        sign_in_tab, register_tab = st.tabs(["Sign in", "Register"])
        with sign_in_tab:
            with st.form("login_form", border=True):
                st.subheader("Sign in")
                selected_role = st.selectbox(
                    "Workspace", ["user", "claims_officer", "claims_reviewer"],
                    format_func=lambda role: {
                        "user": "User · Submit a claim",
                        "claims_officer": "Claims officer",
                        "claims_reviewer": "Claims reviewer",
                    }[role],
                )
                username = st.text_input("Username", key="login_username")
                password = st.text_input("Password", type="password", key="login_password")
                submitted = st.form_submit_button(
                    "Open workspace", type="primary", use_container_width=True,
                )
        with register_tab:
            with st.form("register_form", border=True):
                st.subheader("Create a user account")
                st.caption("Registration creates a claim submission account.")
                new_username = st.text_input("Username", key="register_username")
                new_password = st.text_input("Password", type="password", key="register_password")
                confirm_password = st.text_input("Confirm password", type="password")
                register_submitted = st.form_submit_button(
                    "Register", type="primary", use_container_width=True,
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

            if user["role"] != selected_role:
                st.error("These credentials belong to a different workspace.")
                return

            st.session_state["authenticated"] = True
            st.session_state["username"] = username
            st.session_state["password"] = password
            st.session_state["role"] = user["role"]

            st.rerun()

        except requests.exceptions.RequestException:
            st.error("Login failed. Check your credentials or API.")

    if register_submitted:
        if new_password != confirm_password:
            st.error("Passwords do not match.")
            return
        try:
            response = requests.post(
                f"{API_URL}/auth/register",
                json={"username": new_username.strip(), "password": new_password},
                timeout=10,
            )
            response.raise_for_status()
            st.session_state["authenticated"] = True
            st.session_state["username"] = new_username.strip()
            st.session_state["password"] = new_password
            st.session_state["role"] = "user"
            st.rerun()
        except requests.exceptions.HTTPError as error:
            st.error(error.response.json().get("detail", "Registration failed."))
        except requests.exceptions.RequestException as error:
            st.error(f"Registration could not connect to the API: {error}")


def logout():
    if st.sidebar.button("Logout"):
        st.session_state.clear()
        st.rerun()


def show_answer(result):
    if result is None:
        return

    st.subheader("Answer")
    st.write(result["answer"])

    if result.get("router_trace"):
        with st.expander("Routing and summarization"):
            for step in result["router_trace"]:
                st.write(step)

    if result.get("abstained"):
        st.warning("The system could not provide a grounded answer.")

    citations = result.get("citations", [])

    if citations:
        st.write("**Citations and confidence**")
        confidence = result.get("citation_confidence", {})
        for citation in citations:
            score = confidence.get(citation)
            st.write(f"{citation} · {score:.0%}" if score is not None else citation)

    with st.expander("Retrieved Evidence"):
        for chunk in result.get("retrieved_chunks", []):
            st.markdown(f"**{chunk['chunk_id']}**")
            st.write(chunk["text"])


def knowledge_assistant():
    tab_intro("Knowledge Assistant", "Ask about policies and procedures, then inspect the evidence behind each answer.")
    search, tips = st.columns([1.7, 1], gap="large")
    with search:
        with st.container(border=True):
            with st.form("knowledge_question_form"):
                question = st.text_area(
                    "Your question", height=130,
                    placeholder="What photos are needed for accident damage?",
                )
                source_types = st.multiselect(
                    "Document types", ["policy", "sop", "historical_claim"],
                )
                ask_col, clear_col = st.columns([2, 1])
                with ask_col:
                    ask = st.form_submit_button(
                        "Find answer", type="primary", use_container_width=True,
                    )
                with clear_col:
                    clear = st.form_submit_button(
                        "Clear output", use_container_width=True,
                    )
    with tips:
        with st.container(border=True):
            st.subheader("Search tips")
            st.write("Choose a document type to narrow results. Leave it empty to search all available sources.")
            st.write("Ask a follow-up question to keep the context of your previous question.")

    output_area = st.empty()

    if clear:
        st.session_state["knowledge_result"] = None

    if ask:
        st.session_state["knowledge_result"] = None
        if not question.strip():
            st.warning("Enter a question.")
            return

        payload = {
            "question": question,
            "source_types": source_types or None,
            "top_k": 5,
            "session_id": st.session_state["username"],
        }

        with output_area.container():
            result = api_stream("/knowledge/query/stream", payload, show_tokens=True)
        st.session_state["knowledge_result"] = result
        output_area.empty()

    if st.session_state.get("knowledge_result") is not None:
        with output_area.container():
            show_answer(st.session_state["knowledge_result"])


def preliminary_assessment():
    tab_intro("Claim Assessment", "Check coverage, missing evidence, and an indicative repair estimate for a claim.")
    form_col, result_col = st.columns([1.25, 1.75], gap="large")
    with form_col:
        with st.container(border=True):
            claim_id, displayed_claims = claim_picker("assessment")
            assess = st.button("Assess Claim", type="primary", use_container_width=True)
    with result_col:
        show_claim_table(displayed_claims)

    if assess:
        st.session_state.pop("assessment_result", None)
        if not claim_id:
            st.warning("Select a claim.")
            return

        claim_record = next(
            (claim for claim in displayed_claims if claim["claim_id"] == claim_id),
            None,
        )
        result = api_stream(f"/claims/{claim_id}/preliminary-assessment/stream")

        if result and claim_record:
            st.session_state["assessment_result"] = {
                "claim": claim_record,
                "response": result,
            }

    assessment = st.session_state.get("assessment_result")
    if assessment:
        claim_record = assessment["claim"]
        result = assessment["response"]
        with st.container(border=True):
            st.subheader("Assessment Result")
            st.markdown(
                assessment_result_table(claim_record, result),
                unsafe_allow_html=True,
            )
            with st.expander("Execution Trace"):
                st.json(result.get("trace", []))


def submit_claim():
    tab_intro("Submit for Review", "Send a claim assessment to the reviewer queue for a human decision.")
    form_col, result_col = st.columns([1.25, 1.75], gap="large")
    with form_col:
        with st.container(border=True):
            claim_id, displayed_claims = claim_picker("submit")
            submit = st.button("Submit for Review", type="primary", use_container_width=True)
    with result_col:
        show_claim_table(displayed_claims)

    if submit:
        st.session_state.pop("submit_notice", None)
        if not claim_id:
            st.warning("Select a claim.")
            return

        result = api_stream(f"/claims/{claim_id}/submit-for-review/stream")

        if result:
            if result.get("status") == "error":
                st.error(result.get("errors", []))
                return
            st.session_state["submit_notice"] = result
            st.rerun()

    notice = st.session_state.get("submit_notice")
    if notice:
        with result_col:
            with st.container(border=True):
                st.success("Review request created.")
                st.write("**Review ID:**", notice["review_id"])
                st.write("**AI Recommendation:**", display_recommendation(notice["ai_recommendation"]))
                st.write("**Status:**", notice["status"])

def my_claims_panel():
    tab_intro("My Claims", "Track submitted reviews, reviewer remarks, and approved amounts.")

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
            st.markdown(
                claim_status_card(
                    review["status"], review.get("reviewer_decision"),
                    review.get("sanctioned_amount"),
                ),
                unsafe_allow_html=True,
            )
            col1, col2 = st.columns(2)
            with col1:
                st.write("**AI Recommendation:**", display_recommendation(review["ai_recommendation"]))
                st.write(
                    "**Reviewer Decision:**",
                    status_label(review["reviewer_decision"])
                    if review.get("reviewer_decision") else "Pending",
                )
            with col2:
                st.write(
                    "**Reviewer Remarks:**",
                    review.get("reviewer_remarks") or "No remarks",
                )
            st.caption(f"Submitted: {review['created_at']}")


def officer_panel():
    st.markdown(
        f'<div class="hero"><small class="eyebrow">Claims officer workspace</small>'
        f'<h1>Hello, {escape(st.session_state["username"])}</h1>'
        '<p>Find guidance, assess claims, and send decisions forward.</p></div>',
        unsafe_allow_html=True,
    )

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


def refresh_pending_reviews():
    st.session_state.pop("review_decision_notice", None)
    st.session_state.pop("selected_pending_review", None)


def review_decision_panel():
    tab_intro("Pending Reviews", "Review recommendations and record an approval, override, rejection, or information request.")
    st.button("Refresh Pending Reviews", on_click=refresh_pending_reviews)
    notice = st.session_state.pop("review_decision_notice", None)

    reviews = api_request("GET", "/reviews/pending")

    if reviews is None:
        return

    if not reviews:
        st.info("No pending reviews.")
        if notice:
            show_review_notice(notice)
        return

    options = {
        f"{r['claim_id']} | {r['review_id']}": r
        for r in reviews
    }

    selected = st.selectbox("Select review", list(options), key="selected_pending_review")
    review = options[selected]

    with st.container(border=True):
        st.subheader(review["claim_id"])
        st.write("**AI Recommendation:**", display_recommendation(review["ai_recommendation"]))
        st.write("**Rationale:**", review["rationale"])
        st.caption(f"Review ID · {review['review_id']}")

    st.markdown("#### Record a decision")

    decision = st.selectbox(
        "Reviewer Decision",
        ["approve", "request_more_information", "override", "reject"],
        format_func=decision_option_label,
        key="reviewer_decision_choice",
    )
    st.markdown(
        claim_status_card(decision, title="Selected decision"),
        unsafe_allow_html=True,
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
                "approved",
            ],
            format_func=display_recommendation,
        )

    if decision == "request_more_information":
        items = st.text_area("Missing items (one per line)")

        missing_items = [
            item.strip()
            for item in items.splitlines()
            if item.strip()
        ]

    if st.button("Submit Decision", key="submit_review_decision"):
        if decision == "reject" and not reason.strip():
            st.warning("A rejection reason is required.")
            return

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
            st.session_state["review_decision_notice"] = result
            st.rerun()

    if notice:
        show_review_notice(notice)


def show_review_notice(result):
    st.success("Review decision recorded.")
    st.markdown(
        claim_status_card(
            result["final_status"], result["human_decision"]["decision"],
            result.get("sanctioned_amount"), title="Final status",
        ),
        unsafe_allow_html=True,
    )


def audit_panel():
    tab_intro("Case Audit", "See every review decision and status change recorded for a claim.")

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
                    display_recommendation(review["ai_recommendation"]),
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
    st.markdown(
        f'<div class="hero"><small class="eyebrow">Claims reviewer workspace</small>'
        f'<h1>Hello, {escape(st.session_state["username"])}</h1>'
        '<p>Review recommendations and keep a clear decision history.</p></div>',
        unsafe_allow_html=True,
    )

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


def user_panel():
    st.markdown(
        f'<div class="hero"><small class="eyebrow">Claim submission</small>'
        f'<h1>Hello, {escape(st.session_state["username"])}</h1>'
        '<p>Enter your claim details and supporting evidence.</p></div>',
        unsafe_allow_html=True,
    )
    st.header("Add a claim")
    rate_card_path = Path(__file__).resolve().parents[1] / "data" / "synthetic_db" / "rate_card.json"
    rate_card = json.loads(rate_card_path.read_text(encoding="utf-8"))
    evidence_options = (
        "incident_description", "front_photo", "close_up_damage_photos",
        "policy_schedule", "vehicle_registration", "inspection_findings",
    )
    with st.form("new_claim_form", border=True):
        policy_number = st.text_input("Policy number", placeholder="POLICY-5001")
        incident_date = st.date_input("Incident date")
        claim_status = st.selectbox("Claim status", (
            "registered", "under_review", "pending_documents", "pending_review", "escalated", "closed",
        ), format_func=lambda value: value.replace("_", " ").title())
        vehicle_type = st.selectbox("Vehicle type", list(rate_card["labour_rate_per_hour"]))
        damage_type = st.selectbox("Damage type", list(rate_card["damage_types"]),
                                   format_func=lambda value: value.replace("_", " ").title())
        severity = st.selectbox("Severity", list(rate_card["severity_multiplier"]),
                                format_func=str.title)
        description = st.text_area("Description")
        estimated_amount = st.number_input("Estimated damage amount (INR)", min_value=0.0, step=500.0)
        assigned_team = st.selectbox("Assigned team", (
            "motor_assessment", "claims_operations", "claims_review",
        ), format_func=lambda value: value.replace("_", " ").title())
        evidence_present = st.multiselect(
            "Evidence present", evidence_options,
            format_func=lambda value: value.replace("_", " ").title(),
        )
        st.caption("Missing evidence is calculated from the six evidence choices.")
        submitted = st.form_submit_button("Add Claim", type="primary", use_container_width=True)

    if submitted:
        result = api_request("POST", "/claims", {
            "policy_number": policy_number.strip(),
            "incident_date": incident_date.isoformat(),
            "claim_status": claim_status,
            "vehicle_type": vehicle_type,
            "damage_type": damage_type,
            "severity": severity,
            "reported_description": description.strip(),
            "estimated_damage_amount": estimated_amount,
            "assigned_team": assigned_team,
            "evidence_present": evidence_present,
        })
        if result:
            st.success(f"Claim {result['claim_id']} added.")
            st.write("**Evidence missing:**", result["evidence_missing"] or "None")


def main():
    if not st.session_state.get("authenticated"):
        login()
        return

    role = st.session_state["role"]

    st.sidebar.title("☀️ KnowledgeHub")
    st.sidebar.caption("Claims workspace")
    st.sidebar.divider()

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

    elif role == "user":
        user_panel()

    else:
        st.error("Unauthorized role.")


if __name__ == "__main__":
    main()
