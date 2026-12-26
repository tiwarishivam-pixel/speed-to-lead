from __future__ import annotations

from typing import Any

from langgraph.graph import END, START, StateGraph

from .nodes import (
    book_appointment,
    check_availability,
    generate_reply,
    load_context,
    qualify_lead,
    update_lead,
)
from .state import AgentState

_GRAPH = None


def build_graph():
    graph = StateGraph(AgentState)
    graph.add_node("load_context", load_context)
    graph.add_node("qualify_lead", qualify_lead)
    graph.add_node("check_availability", check_availability)
    graph.add_node("book_appointment", book_appointment)
    graph.add_node("update_lead", update_lead)
    graph.add_node("generate_reply", generate_reply)
    graph.add_edge(START, "load_context")
    graph.add_edge("load_context", "qualify_lead")
    graph.add_edge("qualify_lead", "check_availability")
    graph.add_edge("check_availability", "book_appointment")
    graph.add_edge("book_appointment", "update_lead")
    graph.add_edge("update_lead", "generate_reply")
    graph.add_edge("generate_reply", END)
    return graph.compile()


def get_graph():
    global _GRAPH
    if _GRAPH is None:
        _GRAPH = build_graph()
    return _GRAPH


def run_turn(lead_id: int, phone: str, channel: str, user_message: str) -> dict[str, Any]:
    result = get_graph().invoke(
        {
            "lead_id": lead_id,
            "phone": phone,
            "channel": channel,
            "user_message": user_message,
            "trace": [],
        }
    )
    return {
        "reply": result.get("reply") or "",
        "lead": result.get("lead") or {},
        "slots": result.get("slots") or [],
        "booking": result.get("booking"),
        "extracted": result.get("extracted") or {},
        "trace": result.get("trace") or [],
        "mode": result.get("mode") or "demo",
        "cancelled": bool(result.get("cancelled")),
    }
