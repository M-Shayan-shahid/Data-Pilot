"""
graph.py - LangGraph workflow for Data Pilot.

Flow:
  START -> intake (input guardrail)
        -> supervisor (decides which subagents to use, or blocks off-topic questions)
        -> subagents of the current mode (one or more, run in parallel)
             sales mode:   sales_agent, profit_agent, forecast_agent
             general mode: overview_agent, compare_agent, visual_agent
        -> combine (merges the answers)
        -> finish (saves the turn into memory) -> END

Memory: MemorySaver stores the conversation per thread_id, so follow-up
questions like "what about by profit?" work across turns.
"""
from __future__ import annotations

import logging
from typing import Annotated, TypedDict

from langchain_core.messages import AIMessage, HumanMessage
from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.graph.message import add_messages

import agents as A

log = logging.getLogger(__name__)
RESET = {"__reset__": True}


def add_or_reset(old, new):
    """Reducer: append new items, or start a fresh list when RESET is present."""
    if RESET in new:
        return [x for x in new if x != RESET]
    return (old or []) + new


class State(TypedDict):
    messages: Annotated[list, add_messages]   # conversation memory
    question: str
    route: list                               # subagents chosen by the supervisor
    agents: list                              # subagents actually used (for display)
    outputs: Annotated[list, add_or_reset]    # answers from the subagents
    charts: Annotated[list, add_or_reset]     # chart files created in this turn
    answer: str                               # final answer


def build_graph(df, mode="sales", chart_dir=None):
    llm = A.get_llm()
    names = A.agent_names(mode)

    def intake(state):
        ok, message = A.check_input(state["question"])
        return {
            "outputs": [RESET],
            "charts": [RESET],
            "route": [],
            "agents": [],
            "answer": "" if ok else message,
        }

    def supervisor(state):
        route = A.route_question(state["question"], df, state["messages"], llm, mode)
        if route["off_topic"]:
            return {"answer": A.OFF_TOPIC_MESSAGE, "route": [], "agents": []}
        return {"route": route["agents"], "agents": route["agents"]}

    def make_agent_node(name):
        def node(state):
            result = A.run_subagent(name, df, state["question"], state["messages"], llm, mode, chart_dir)
            return {
                "outputs": [{"agent": name, "text": result["text"]}],
                "charts": result["charts"],
            }
        return node

    def combine(state):
        answer = A.combine_answers(state["question"], state["outputs"], llm)
        return {"answer": answer}

    def finish(state):
        # Save this turn into memory
        return {
            "messages": [
                HumanMessage(content=state["question"]),
                AIMessage(content=state["answer"]),
            ]
        }

    def after_intake(state):
        return "finish" if state["answer"] else "supervisor"

    def after_supervisor(state):
        if state["answer"]:
            return "finish"
        return [f"{name}_agent" for name in state["route"]]

    graph = StateGraph(State)
    graph.add_node("intake", intake)
    graph.add_node("supervisor", supervisor)
    for name in names:
        graph.add_node(f"{name}_agent", make_agent_node(name))
    graph.add_node("combine", combine)
    graph.add_node("finish", finish)

    graph.add_edge(START, "intake")
    graph.add_conditional_edges("intake", after_intake, ["supervisor", "finish"])
    graph.add_conditional_edges(
        "supervisor",
        after_supervisor,
        [f"{name}_agent" for name in names] + ["finish"],
    )
    for name in names:
        graph.add_edge(f"{name}_agent", "combine")
    graph.add_edge("combine", "finish")
    graph.add_edge("finish", END)

    return graph.compile(checkpointer=MemorySaver())


def restore_memory(graph, thread_id, history):
    """
    Load an old conversation back into the graph memory, so the agents remember it.
    history = list of {"role": "user" / "assistant", "content": "..."}
    """
    messages = [
        HumanMessage(content=m["content"]) if m["role"] == "user" else AIMessage(content=m["content"])
        for m in history
    ]
    if messages:
        config = {"configurable": {"thread_id": thread_id}}
        graph.update_state(config, {"messages": messages}, as_node="finish")


def ask(graph, question, thread_id):
    """Run one question through the graph. Same thread_id means shared memory."""
    config = {"configurable": {"thread_id": thread_id}}
    try:
        result = graph.invoke({"question": question}, config)
    except Exception as e:
        log.exception("Analysis failed for question: %s", question)  # full traceback goes to the server log
        return {
            "answer": (
                "Sorry, something went wrong while analysing your data "
                f"({type(e).__name__}: {e}). If this is a rate limit, wait a minute and try again."
            ),
            "charts": [],
            "agents": [],
        }
    return {
        "answer": result["answer"],
        "charts": list(dict.fromkeys(result.get("charts", []))),
        "agents": result.get("agents", []),
    }


# ---------------------------------------------------------------
# SELF TEST: `python graph.py` (sales.csv) or `python graph.py tips.csv`
# ---------------------------------------------------------------
if __name__ == "__main__":
    import sys
    import time

    import pandas as pd

    import tools_general as G

    path = sys.argv[1] if len(sys.argv) > 1 else "sales.csv"
    data_mode, data = G.build_dataset(pd.read_csv(path))
    print(f"File: {path} | mode: {data_mode} | rows: {len(data)}")
    app_graph = build_graph(data, data_mode)

    if data_mode == "sales":
        questions = [
            "What are my top 3 products by revenue?",
            "And what about by profit?",
            "What is my total profit and the profit forecast for the next 7 days?",
            "Show me a pie chart of revenue by product",
            "Who is the president of France?",
            "What is the profit of laptops?",
            "",
        ]
    else:
        questions = [q for _, q in G.suggest_questions(data)] + [
            "And what about the second category column?",
            "Which columns are most correlated, and show a heatmap?",
            "What is the average salary by city?",
            "Who is the president of France?",
            "",
        ]

    for q in questions:
        print("\n" + "=" * 70)
        print("QUESTION:", repr(q))
        out = ask(app_graph, q, thread_id="test-1")
        print("AGENTS USED:", out["agents"])
        print("CHARTS:", out["charts"])
        print("ANSWER:", out["answer"])
        time.sleep(3)  # stay inside the free Groq rate limit