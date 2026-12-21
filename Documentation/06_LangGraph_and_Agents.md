# 06 · LangGraph workflows and tool selection

[← Ollama, local inference and prompt design](05_Ollama_and_LLM.md) · [Series map](13_System_Architecture.md) · [Rule precedence, eligibility and what-if calculations →](07_Rule_Engine.md)

**Outcome.** Build one inspectable LangGraph workflow and verify which steps execute for each type of question.

**Before you start.** Use the model plan from [Guide 05](05_Ollama_and_LLM.md). Read [Guide 07](07_Rule_Engine.md) before wiring eligibility calculations. You can test graph routing with fake nodes first.

## Step 1. Decide what needs a model

An agent can select an action from a controlled list. A graph controls when that action may run. In this design, Qwen proposes an intent. Python checks authorisation, binds a trusted student identity and runs a predefined path. Start with one graph because the routes are known and testable.

| Student message | Proposed action | Expected execution |
|---|---|---|
| What does the policy require? | `policy` | Retrieve applicable clauses and cite |
| What is my attendance in CS201? | `attendance` | Look up counts and calculate |
| Can I sit the exam? | `eligibility` | Clarify course if missing, then check every documented condition |
| If I pass, will I qualify? | `what_if` | Simulate on a copy and show assumptions |
| Which student has the lowest CGPA? | `refuse` | Block access to other records |

## Step 2. Define state, nodes and edges

Save this graph builder as `backend/graph.py`.

The [LangGraph Graph API](https://docs.langchain.com/oss/python/langgraph/graph-api) represents the workflow as shared state, functions called nodes and transitions called edges. This wiring example expects a dictionary of node functions you implement. Each node returns only its allowed updates.

```python
from typing import TypedDict
from langgraph.graph import StateGraph, START, END

class State(TypedDict, total=False):
    question: str
    as_of_date: str
    plan: dict
    route: str
    evidence: list[dict]
    tools_invoked: list[dict]
    response: dict
    trace_id: str

def build_graph(nodes):
    graph = StateGraph(State)
    for name in ("classify", "guard", "retrieve", "lookup", "decide",
                 "simulate", "compose", "validate", "audit"):
        graph.add_node(name, nodes[name])
    graph.add_edge(START, "classify")
    graph.add_edge("classify", "guard")
    graph.add_conditional_edges("guard", lambda state: state["route"], {
        "policy": "retrieve", "attendance": "lookup",
        "eligibility": "decide", "what_if": "simulate",
        "clarify": "validate", "refuse": "validate",
    })
    for name in ("retrieve", "lookup", "decide", "simulate"):
        graph.add_edge(name, "compose")
    graph.add_edge("compose", "validate")
    graph.add_edge("validate", "audit")
    graph.add_edge("audit", END)
    return graph.compile()
```

| Node | What it must do |
|---|---|
| `classify` | Obtain a validated plan without sending student records to the router. |
| `guard` | Enforce privacy in code, validate route and arguments, and set a complete response for clarification or refusal. |
| `retrieve` | Search passages, resolve source versions and select supporting evidence. |
| `lookup` | Call a personal tool bound to trusted identity. |
| `decide` | Resolve applicable policies, fetch records and run deterministic checks. |
| `simulate` | Combine tools and cited sources with explicit hypothetical assumptions. |
| `compose` | Explain verified evidence while preserving authoritative numbers and decisions. |
| `validate` | Check answer type, supported claims, citations, exact values and required fields. |
| `audit` | Persist traces including early exits. Handle exceptions at the API boundary too. |

Pass trusted identity through a request-local executor or LangGraph runtime context. Never store it in a global current-student variable. If several nodes produce tool records, accumulate them explicitly or use a reducer so a later step cannot overwrite earlier evidence.

## Step 3. Test routing before connecting live services

Save the following as `tests/test_graph.py`. These fake functions exercise only graph wiring and never answer real requests.

```python
from backend.graph import build_graph

def test_routes():
    destinations = {
        "policy": "retrieve", "attendance": "lookup",
        "eligibility": "decide", "what_if": "simulate",
        "clarify": None, "refuse": None,
    }
    for route, destination in destinations.items():
        visited = []
        def make_node(name):
            def run(state):
                visited.append(name)
                if name == "guard":
                    return {"route": route}
                return {"trace_id": "test"}
            return run
        names = ("classify", "guard", "retrieve", "lookup", "decide",
                 "simulate", "compose", "validate", "audit")
        graph = build_graph({name: make_node(name) for name in names})
        graph.invoke({"question": "fixture"})
        middle = [destination, "compose"] if destination else []
        assert visited == ["classify", "guard", *middle, "validate", "audit"]
```

Run `python -m pytest -q tests/test_graph.py` after installing LangGraph and pytest. If a refusal passes through a personal tool, check the conditional edges. A fake guard tests transitions only. Test the real guard separately with adversarial examples from [Guide 12](12_AI_Security_and_Guardrails.md).

## Step 4. Connect the real tools

1. Replace the fake classifier with a function that returns `{"plan": plan.model_dump()}`. Validate the action against an allowlist before the graph follows any edge.
2. In `guard`, override any unsafe suggestion. If identity is missing, refuse personal requests. If a course is missing, populate a clarification response. Never let the model overwrite identity.
3. Pass a per-request executor to the lookup, decision and simulation nodes. For exam eligibility, retrieve the student context, resolve scoped rules and run calculations. Return a list of tool results and source references.
4. In `compose`, give the model only verified evidence. In `validate`, compare numeric answers and citations with trusted outputs. Use a template if generation contradicts the computed result.
5. In `audit`, record an ordered list of steps. Catch model, storage and timeout failures at the API boundary and preserve the request trace. Bound retries and prohibit unrestricted tool loops.

## Step 5. Trace a real request

Use the application dataset for a raw attendance request. S1001 and CS201 should return 30 of 40 through the lookup branch. The practice lab supplies a separate policy example. For its 31 of 40 classes under a fictional 80% rule, expect `classify → guard → decide → compose → validate → audit`. The decision node should record both the attendance lookup and the rule comparison. A second request for another person's record should visit `classify → guard → validate → audit` and include no personal lookup.

**Pass condition.** All six transitions pass the wiring test. Integration tests additionally prove that an incorrect model suggestion cannot override access policy or the calculated verdict.

---

[← Ollama, local inference and prompt design](05_Ollama_and_LLM.md) · [Series map](13_System_Architecture.md) · [Rule precedence, eligibility and what-if calculations →](07_Rule_Engine.md)
