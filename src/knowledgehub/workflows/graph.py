from contextlib import contextmanager

from langgraph.graph import StateGraph, START, END
from langgraph.checkpoint.sqlite import SqliteSaver

from knowledgehub.config.settings import get_settings
from knowledgehub.observability.callbacks import trace_node
from knowledgehub.workflows.state import ClaimAssessmentState
from knowledgehub.workflows.nodes import (
    load_claim,
    check_policy,
    retrieve_evidence,
    calculate_estimate,
    prepare_assessment,
    route_assessment,
)
from knowledgehub.workflows.nodes import (
    policy_specialist_node,
    evidence_specialist_node,
    assessment_coordinator_node,
    supervisor_router,
)
from knowledgehub.workflows.nodes import (
    create_review_request_node,
    await_human_review,
)

def check_errors(state: ClaimAssessmentState) -> str:
    return "error" if state["errors"] else "continue"


def set_final_status(state: ClaimAssessmentState) -> dict:
    return {"status": route_assessment(state)}
from knowledgehub.workflows.nodes import apply_review_decision


# def build_graph():
#     graph = StateGraph(ClaimAssessmentState)

#     graph.add_node("load_claim", load_claim)
#     graph.add_node("check_policy", check_policy)
#     graph.add_node("retrieve_evidence", retrieve_evidence)
#     graph.add_node("calculate_estimate", calculate_estimate)
#     graph.add_node("prepare_assessment", prepare_assessment)
#     graph.add_node("set_final_status", set_final_status)

#     graph.add_edge(START, "load_claim")

#     graph.add_conditional_edges(
#         "load_claim",
#         check_errors,
#         {
#             "continue": "check_policy",
#             "error": END,
#         },
#     )

#     graph.add_conditional_edges(
#         "check_policy",
#         check_errors,
#         {
#             "continue": "retrieve_evidence",
#             "error": END,
#         },
#     )

#     graph.add_edge("retrieve_evidence", "calculate_estimate")

#     graph.add_conditional_edges(
#         "calculate_estimate",
#         check_errors,
#         {
#             "continue": "prepare_assessment",
#             "error": END,
#         },
#     )

#     graph.add_edge("prepare_assessment", "set_final_status")
#     graph.add_edge("set_final_status", END)

#     return graph
def build_graph(include_review: bool = False):
    graph = StateGraph(ClaimAssessmentState)

    graph.add_node("load_claim", trace_node("load_claim", load_claim))
    graph.add_node("check_policy", trace_node("check_policy", check_policy))
    graph.add_node("retrieve_evidence", trace_node("retrieve_evidence", retrieve_evidence))
    graph.add_node("calculate_estimate", trace_node("calculate_estimate", calculate_estimate))
    graph.add_node("prepare_assessment", trace_node("prepare_assessment", prepare_assessment))

    graph.add_node("policy_specialist", trace_node("policy_specialist", policy_specialist_node))
    graph.add_node("evidence_specialist", trace_node("evidence_specialist", evidence_specialist_node))
    graph.add_node(
        "assessment_coordinator",
        trace_node("assessment_coordinator", assessment_coordinator_node),
    )

    graph.add_edge(START, "load_claim")

    graph.add_conditional_edges(
        "load_claim",
        check_errors,
        {
            "continue": "check_policy",
            "error": END,
        },
    )

    graph.add_conditional_edges(
        "check_policy",
        check_errors,
        {
            "continue": "retrieve_evidence",
            "error": END,
        },
    )

    graph.add_edge("retrieve_evidence", "calculate_estimate")

    graph.add_conditional_edges(
        "calculate_estimate",
        check_errors,
        {
            "continue": "prepare_assessment",
            "error": END,
        },
    )

    graph.add_conditional_edges(
        "prepare_assessment",
        supervisor_router,
        {
            "policy_specialist": "policy_specialist",
            "evidence_specialist": "evidence_specialist",
            "assessment_coordinator": "assessment_coordinator",
            "error": END,
        },
    )

    graph.add_conditional_edges(
        "policy_specialist",
        supervisor_router,
        {
            "policy_specialist": "policy_specialist",
            "evidence_specialist": "evidence_specialist",
            "assessment_coordinator": "assessment_coordinator",
            "error": END,
        },
    )

    graph.add_conditional_edges(
        "evidence_specialist",
        supervisor_router,
        {
            "policy_specialist": "policy_specialist",
            "evidence_specialist": "evidence_specialist",
            "assessment_coordinator": "assessment_coordinator",
            "error": END,
        },
    )

    if not include_review:
        graph.add_edge("assessment_coordinator", END)
        return graph

    graph.add_node(
        "create_review_request",
        trace_node("create_review_request", create_review_request_node),
    )

    graph.add_node(
        "await_human_review",
        trace_node("await_human_review", await_human_review),
    )

    graph.add_edge(
        "assessment_coordinator",
        "create_review_request",
    )

    graph.add_edge(
        "create_review_request",
        "await_human_review",
    )

    graph.add_node(
        "apply_review_decision",
        trace_node("apply_review_decision", apply_review_decision),
    )

    graph.add_edge(
        "await_human_review",
        "apply_review_decision",
    )

    graph.add_edge("apply_review_decision", END)
    return graph

@contextmanager
def get_workflow(include_review: bool = False):
    settings = get_settings()

    checkpoint_dir = settings.chroma_directory.parent / "checkpoints"
    checkpoint_dir.mkdir(parents=True, exist_ok=True)

    checkpoint_path = checkpoint_dir / "claims.sqlite"

    with SqliteSaver.from_conn_string(str(checkpoint_path)) as checkpointer:
        workflow = build_graph(include_review=include_review).compile(checkpointer=checkpointer)
        yield workflow
