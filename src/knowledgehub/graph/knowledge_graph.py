import json
from pathlib import Path


GRAPH_PATH = Path(__file__).with_name("relationships.json")


def load_graph() -> dict:
    with GRAPH_PATH.open(encoding="utf-8") as file:
        return json.load(file)


def find_related_entities(entity_name: str) -> list[dict]:
    graph = load_graph()
    related = []

    for relationship in graph["relationships"]:
        if relationship["source"].lower() == entity_name.lower():
            related.append({
                "entity": relationship["target"],
                "relation": relationship["relation"],
            })

        elif relationship["target"].lower() == entity_name.lower():
            related.append({
                "entity": relationship["source"],
                "relation": relationship["relation"],
            })

    return related


def expand_query(question: str) -> str:
    graph = load_graph()

    related_terms = []

    for entity in graph["entities"]:
        entity_name = entity["name"]

        if entity_name.lower() in question.lower():
            neighbours = find_related_entities(entity_name)

            related_terms.extend(
                item["entity"]
                for item in neighbours
            )

    if not related_terms:
        return question

    unique_terms = list(dict.fromkeys(related_terms))

    return question + " " + " ".join(unique_terms)