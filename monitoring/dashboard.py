"""Local production metrics dashboard, refreshed from metadata-only logs."""

import sys
from pathlib import Path

import pandas as pd
import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from monitoring.collector import SNAPSHOT, write_snapshot


st.set_page_config(page_title="KnowledgeHub Monitoring", page_icon="📊", layout="wide")
st.title("KnowledgeHub Monitoring")
st.caption("Local metrics from component logs. No prompts, answers, or claim content are collected.")
hours = st.selectbox("Time window", [1, 6, 24, 72], index=2, format_func=lambda value: f"Last {value} hours")


@st.fragment(run_every="15s")
def dashboard():
    snapshot = write_snapshot(hours)
    st.caption(f"Updated {snapshot['generated_at']} · Temporary snapshot: {SNAPSHOT}")
    api_tab, model_tab, rag_tab, safety_tab = st.tabs(
        ["API", "Models and routing", "RAG", "Agents and safety"]
    )

    with api_tab:
        api = snapshot["api"]
        columns = st.columns(5)
        for column, label, value in zip(columns,
                                        ["Requests", "Errors", "Error rate", "P95 latency", "P99 latency"],
                                        [api["requests"], api["errors"], f"{api['error_rate_pct']}%",
                                         f"{api['p95_ms']} ms", f"{api['p99_ms']} ms"]):
            column.metric(label, value)
        if api["timeline"]:
            frame = pd.DataFrame(api["timeline"])
            frame["time"] = pd.to_datetime(frame["time"])
            st.line_chart(frame.set_index("time")[["requests", "errors"]])
        else:
            st.info("No API requests in this window.")

    with model_tab:
        llm, router = snapshot["llm"], snapshot["router"]
        columns = st.columns(5)
        columns[0].metric("LLM calls", llm["completed"])
        columns[1].metric("LLM errors", llm["errors"])
        columns[2].metric("LLM P95", f"{llm['p95_ms']} ms")
        columns[3].metric("Total tokens", llm["input_tokens"] + llm["output_tokens"])
        columns[4].metric("Success rate", f"{llm['success_rate_pct']}%")
        st.caption(f"Input tokens: {llm['input_tokens']} · Output tokens: {llm['output_tokens']} · "
                   f"P95 first token: {llm['ttft_p95_ms']} ms · "
                   f"Output rate: {llm['output_tokens_per_second']} tokens/s")
        columns = st.columns(4)
        columns[0].metric("Oversized prompts", router["oversized_prompts"])
        columns[1].metric("Gemma passes", router["slm_passes"])
        columns[2].metric("Gemma errors", router["slm_errors"])
        columns[3].metric("Local trims", router["local_trims"])
        st.caption(f"Gemma output tokens: {router['gemma_output_tokens']}")
        reliability = snapshot["reliability"]
        st.caption(f"Retries: {reliability['retries']} · Fallbacks: {reliability['fallbacks']} · "
                   f"Timeouts: {reliability['timeouts']} · Circuits opened: {reliability['circuits_opened']}")

    with rag_tab:
        rag = snapshot["rag"]
        columns = st.columns(4)
        columns[0].metric("Answers", rag["answers"])
        columns[1].metric("Abstentions", rag["abstentions"])
        columns[2].metric("Retrieval hit rate", f"{rag['retrieval_hit_rate_pct']}%")
        columns[3].metric("Retrieval P95", f"{rag['retrieval_p95_ms']} ms")
        st.caption(f"Retrieval calls: {rag['retrievals']}")

    with safety_tab:
        st.subheader("Agent executions")
        st.dataframe(snapshot["agents"], use_container_width=True, hide_index=True)
        tool = snapshot["tools"]
        st.caption(f"Tool calls: {tool['calls']} · Tool errors: {tool['errors']}")
        st.subheader("Guardrail events")
        if snapshot["guardrails"]:
            st.bar_chart(pd.Series(snapshot["guardrails"], name="Events"))
        else:
            st.info("No guardrail events in this window.")
        st.subheader("Errors by type")
        st.dataframe(snapshot["errors"], use_container_width=True, hide_index=True)


dashboard()
