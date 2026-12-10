"""Optional LangGraph execution; intentionally read-only and safe to run locally."""
from typing import TypedDict, NotRequired
from langgraph.graph import END, START, StateGraph


class State(TypedDict):
    question: str
    mode: str
    ranked: NotRequired[list[dict]]
    result: NotRequired[dict]


def build(search):
    flow = StateGraph(State)
    flow.add_node("retrieve", search.collect)
    flow.add_node("answer", search.answer)
    flow.add_node("handoff", search.handoff)
    flow.add_edge(START, "retrieve")
    flow.add_conditional_edges("retrieve", search.route, {"answer": "answer", "handoff": "handoff"})
    flow.add_edge("answer", END)
    flow.add_edge("handoff", END)
    return flow.compile()
