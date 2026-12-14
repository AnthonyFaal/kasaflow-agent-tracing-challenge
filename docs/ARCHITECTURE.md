# Architecture

KasaFlow is deliberately small: one FastAPI service, one bounded agent loop, four deterministic tools, one model provider. The point is not scale; it is that every decision the agent makes is inspectable.

## Components

```mermaid
flowchart TB
  subgraph Browser
    UI[index.html<br/>chat, tool activity, metrics, lab]
  end
  subgraph FastAPI["FastAPI service (kasaflow/main.py)"]
    H[/GET /api/health/]
    C[/POST /api/chat/]
    RL[Per-IP rate limit]
  end
  subgraph Agent["Agent loop (agent.py)"]
    LOOP[model -> tools -> model ...<br/>max iterations / max tool calls]
    SPANS[Sentry spans]
  end
  subgraph Tools["Tool registry (tools.py)"]
    V[Validate arguments]
    Q[quote_delivery_fee]
    R[assess_delivery_route]
    HR[get_dispatch_hours]
    D[create_delivery_draft]
  end
  subgraph Rules["Business rules (no model involved)"]
    DOM[domain.py<br/>rate card, hours, drafts]
    RT[routes.py<br/>legs, no ETA]
  end
  FL[fault_lab.py<br/>SIMULATED legacy resolver]
  G[(Groq: openai/gpt-oss-20b)]
  S[(Sentry)]

  UI --> C
  UI --> H
  C --> RL --> LOOP
  LOOP <--> G
  LOOP --> V --> Q & R & HR & D
  Q --> DOM
  D --> DOM
  HR --> DOM
  R --> RT
  Q -. "only if lab enabled AND requested" .-> FL
  LOOP --> SPANS --> S
  FastAPI -. "http.server span" .-> S
```

## Request lifecycle

1. **FastAPI** validates the body (message 2-2000 chars, up to 12 history turns of plain user/assistant text), applies the per-IP rate limit, and refuses `fault_injection` unless the lab is enabled.
2. **`run_agent`** normalises the conversation ID (a client-supplied ID must match `[A-Za-z0-9_.:-]{8,100}`, otherwise a fresh UUID is used), sets it on the Sentry scope, sanitises history (tool and system messages from the client are dropped) and opens the `invoke_agent` span.
3. **Model request.** `call_model` opens a `chat` span, calls Groq, records usage/cost/finish reason/response ID, and **closes the span** before returning.
4. **Tools.** For every tool call the model requested, `execute_tool_call` opens an `execute_tool` span; `tools.run_tool` parses and validates the arguments *before* touching business logic, then executes and returns an explicit `ToolRun`.
5. The tool result is appended as a `tool` message carrying the original `tool_call_id`, and the loop returns to step 3 until the model answers in text or a limit is reached.
6. The response contains the answer, metrics, tool events, warnings, the conversation ID and (when sampled) the trace ID.

```mermaid
sequenceDiagram
  participant B as Browser
  participant A as FastAPI /api/chat
  participant L as Agent loop
  participant M as Groq model
  participant T as Tool registry
  participant S as Sentry

  B->>A: message, conversation_id, history
  A->>S: http.server span (FastAPI integration)
  A->>L: run_agent
  L->>S: start invoke_agent
  L->>S: start chat (1)
  L->>M: messages + tool definitions
  M-->>L: tool_call(id=call_1, quote_delivery_fee)
  L->>S: end chat (1) with tokens, cost, ids
  L->>S: start execute_tool quote_delivery_fee
  L->>T: run_tool(name, raw arguments)
  T-->>L: ToolRun(result | explicit error)
  L->>S: end execute_tool (status, args, result)
  L->>S: start chat (2)
  L->>M: messages + tool result (tool_call_id=call_1)
  M-->>L: final text
  L->>S: end chat (2)
  L->>S: end invoke_agent (answer, run totals)
  L-->>A: answer, metrics, tool_events
  A-->>B: JSON
```

## Business-rule boundaries

| The model may | The model may not |
|---|---|
| Decide *which* tool to call and with what arguments | Calculate, infer or recall a fee |
| Phrase the answer in English or Twi | Override a tool result |
| Ask the customer for missing information | State minutes, distances or arrival times |
| Explain limits | Say a delivery is booked, a rider assigned or payment taken |

This is enforced three ways: the system prompt, validated tool schemas, and deterministic tools whose output the model receives as the source of truth. Prompt-injection attempts are covered by evaluation prompts; the *tools* cannot be talked into a different price because they do not read the conversation.

## Conversation handling

The browser keeps a session ID and the last 12 user/assistant turns and sends both with each request (the server is stateless). Tool messages are regenerated per request and never trusted from the client. The same conversation ID is applied to every AI span so Sentry's Conversations view groups the turns, and is removed from the scope when the run ends so it cannot leak into the next request.

## Error handling

| Failure | Behaviour |
|---|---|
| Missing `GROQ_API_KEY` | `ConfigurationError` → HTTP 503 with an actionable message |
| Provider timeout / rate limit / auth / connection / 5xx | `AgentError` → 504 / 503 / 503 / 502 / 502 with a safe message; `chat` and `invoke_agent` spans marked `error` |
| Malformed provider response (no choices/message) | `AgentError(MalformedProviderResponse)` |
| Empty model reply | Safe fallback text, `empty_model_response` warning, span error |
| Invalid-JSON / missing / wrongly-typed tool arguments | Explicit `{"status":"error"}` tool result sent back to the model; span error `InvalidToolArguments` |
| Unknown tool | `UnknownTool` error result listing valid tools |
| Tool raises | `ToolRun` error with the exception class (no message passed to the model); exception sent to Sentry |
| Identical call repeated in one run | Not re-executed; `RepeatedToolCall` error |
| Too many model/tool steps | Loop stops; `step_limit_reached` warning |
| Missing token usage | Usage and cost reported as unavailable, never as zero |
| Unexpected exception | Recorded in Sentry; client gets a generic 500 with no internals |

## Data privacy

Everything attached by hand to a span passes through `privacy.scrub` first; `KASAFLOW_CAPTURE_CONTENT=false` removes prompt, reply and tool I/O attributes entirely while keeping metadata (model, tokens, tool names, timings). See [`PRIVACY_AND_SECURITY.md`](PRIVACY_AND_SECURITY.md).
