"""Export the compiled LangGraph claim workflows as Mermaid, SVG, and PNG.

Run from the repository root with PYTHONPATH=src;.
"""

from pathlib import Path
from textwrap import wrap

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch
from matplotlib.path import Path as PlotPath

from knowledgehub.workflows.graph import build_graph


OUTPUT = Path(__file__).resolve().parents[1] / "artifacts" / "workflows"
POSITIONS = {
    "__start__": (0, 0),
    "load_claim": (1.5, 0),
    "check_policy": (3, 0),
    "retrieve_evidence": (4.5, 0),
    "calculate_estimate": (6, 0),
    "prepare_assessment": (7.5, 0),
    "policy_specialist": (9.2, 1.2),
    "evidence_specialist": (9.2, -1.2),
    "assessment_coordinator": (11, 0),
    "create_review_request": (12.7, 0),
    "await_human_review": (14.4, 0),
    "apply_review_decision": (16.1, 0),
}


def render(graph, title, target):
    nodes = list(graph.nodes)
    end_x = 17.8 if "create_review_request" in nodes else 12.7
    positions = {**POSITIONS, "__end__": (end_x, 0)}
    width = 23 if end_x > 15 else 18
    fig, ax = plt.subplots(figsize=(width, 7.5), dpi=160)
    fig.patch.set_facecolor("#f4f9fc")
    ax.set_facecolor("#f4f9fc")

    for index, edge in enumerate(graph.edges):
        source, destination = edge.source, edge.target
        start, end = positions[source], positions[destination]
        if edge.conditional and destination == "__end__":
            lane = -2.1 - (index % 4) * 0.10
            path = PlotPath(
                [(start[0], start[1] - 0.25), (start[0], lane),
                 (end[0], lane), (end[0], end[1] - 0.25)],
                [PlotPath.MOVETO, PlotPath.LINETO, PlotPath.LINETO, PlotPath.LINETO],
            )
            arrow = FancyArrowPatch(path=path, arrowstyle="-|>", mutation_scale=10,
                                    linewidth=0.9, linestyle="--", color="#c47479",
                                    alpha=0.45)
        elif source == destination:
            arrow = FancyArrowPatch((start[0] - 0.20, start[1] + 0.29),
                                    (start[0] + 0.20, start[1] + 0.29),
                                    connectionstyle="arc3,rad=-1.6", arrowstyle="-|>",
                                    mutation_scale=10, linewidth=1.0,
                                    color="#b4833b", alpha=0.65)
        else:
            conditional = bool(edge.conditional)
            arrow = FancyArrowPatch(
                start, end, connectionstyle=f"arc3,rad={0.12 if conditional else 0}",
                arrowstyle="-|>", mutation_scale=12,
                linewidth=1.25 if conditional else 1.8,
                linestyle="--" if conditional else "-",
                color="#b4833b" if conditional else "#397bb6",
                alpha=0.6 if conditional else 0.9, shrinkA=28, shrinkB=28,
            )
        ax.add_patch(arrow)

    for name in nodes:
        x, y = positions[name]
        if name in {"__start__", "__end__"}:
            color, label = "#dce8f0", "START" if name == "__start__" else "END"
        elif name in {"policy_specialist", "evidence_specialist", "assessment_coordinator"}:
            color, label = "#d7f0e8", name.replace("_", " ").title()
        elif name == "await_human_review":
            color, label = "#ffebc8", "Await Human Review"
        else:
            color, label = "#dcecff", name.replace("_", " ").title()
        ax.add_patch(FancyBboxPatch((x - 0.67, y - 0.28), 1.34, 0.56,
                                    boxstyle="round,pad=0.04,rounding_size=0.14",
                                    linewidth=1, edgecolor="#6988a4", facecolor=color,
                                    zorder=3))
        ax.text(x, y, "\n".join(wrap(label, 17)), ha="center", va="center",
                fontsize=8.7, weight="bold", color="#1a3e5b", zorder=4)

    ax.plot([], [], color="#397bb6", linewidth=1.8, label="Direct transition")
    ax.plot([], [], color="#b4833b", linestyle="--", linewidth=1.2,
            label="Conditional transition")
    ax.plot([], [], color="#c47479", linestyle="--", linewidth=1,
            label="Error path to END")
    ax.legend(loc="upper left", frameon=False, ncol=3, fontsize=9)
    ax.set_xlim(-0.9, end_x + 1)
    ax.set_ylim(-2.8, 2.4)
    ax.set_title(title, fontsize=16, weight="bold", color="#163c5a", pad=20)
    ax.axis("off")
    fig.savefig(target.with_suffix(".svg"), bbox_inches="tight", facecolor=fig.get_facecolor())
    fig.savefig(target.with_suffix(".png"), bbox_inches="tight", facecolor=fig.get_facecolor())
    plt.close(fig)


def main():
    OUTPUT.mkdir(parents=True, exist_ok=True)
    for include_review, stem, title in (
        (False, "preliminary_assessment", "Preliminary Claim Assessment"),
        (True, "submit_for_review", "Submit for Human Review"),
    ):
        compiled = build_graph(include_review=include_review).compile()
        graph = compiled.get_graph()
        (OUTPUT / f"{stem}.mmd").write_text(graph.draw_mermaid(), encoding="utf-8")
        render(graph, title, OUTPUT / stem)
        print(f"{stem}: {len(graph.nodes)} nodes, {len(graph.edges)} edges")
    print(f"Charts written to {OUTPUT}")


if __name__ == "__main__":
    main()
