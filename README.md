# 🍕 Building Better Tools for AI Agents

**Your REST API is an agent's worst nightmare. Let's fix that.**

A live-coded journey from a 12-endpoint API disaster to a single semantic tool call — using [Strands Agents](https://github.com/strands-agents/sdk-python), [MCP](https://modelcontextprotocol.io/), and [AgentCore Gateway](https://docs.aws.amazon.com/bedrock/latest/userguide/agentcore-gateway.html).

> Same question. Same data. Same model. **200x fewer tokens.**

---

## The Problem in 10 Seconds

You ask an agent: *"What's the status of Alice's latest invoice?"*

| | REST API (12 tools) | Outcome-Oriented (5 tools) | Gateway (5 of 16, via search) |
|---|---|---|---|
| API calls | 5 | 1 | 1 |
| Data transferred | ~43,600 chars | ~214 chars | ~214 chars |
| Tokens burned | ~14,500 | ~53 | ~53 |
| Time | ~24s | ~9s | ~11s |

The REST API works fine for frontends. It's a disaster for agents.

---

## What You'll See

### 🔴 Demo 1 — The Disaster
A "perfectly RESTful" accounting API with opaque customer IDs, no cross-resource filters, and 12 granular endpoints. The agent flails through list-all → scan → filter → repeat. Five calls, 43K characters, and a prayer.

### 🟢 Demo 2 — The Fix (Tool Design)
Same data, same model. Five outcome-oriented tools that each complete a full workflow. The agent picks one tool, gets the answer. One call, 214 characters, done.

**The four principles:**
1. **Outcomes, not operations** — one tool = one user story
2. **Flatten your arguments** — enums, defaults, 8 params max
3. **Instructions are context** — descriptions are prompts, errors are guidance
4. **Curate ruthlessly** — under 50 tools per server, split by domain

### 🔵 Demo 3 — MCP Server
Same good tools, now exposed via [FastMCP](https://github.com/modelcontextprotocol/python-sdk). Plug into Claude Code, Cursor, Kiro, or any MCP client.

### � Demo 3b — AgentCore Gateway (All Tools, aNo Search)
Same Gateway as Demo 4, but the agent loads ALL 16 tools via `tools/list` and gets them all in its context. Shows the baseline cost of giving the agent every tool without semantic filtering.

### 🟣 Demo 4 — AgentCore Gateway + Semantic Search
16 tools from across the company (accounting, HR, IT, facilities) behind a single Gateway. The agent doesn't load all 16 — it calls `x_amz_bedrock_agentcore_search` with the user's question, discovers the 5 relevant tools in ~1.6s, then executes. Scales to 500+ tools without drowning the context window.

```
Question → Semantic Search (16 tools) → 5 discovered → 1 tool call → Answer
```

---

## Quick Start

```bash
# Install
uv sync

# Deploy DynamoDB tables + seed data
uv run python backend/deploy_dynamodb.py

# Verify
uv run pytest tests/ -v

# Run the side-by-side comparison (no LLM needed)
uv run python -m demos.comparison
```


### Running the Demos

**Demo 1 — The Disaster** (two terminals):
```bash
# Terminal 1: Start the REST API
uv run uvicorn demos.demo_1_disaster.accounting_api:app --port 8001

# Terminal 2: Run the agent
uv run python -m demos.demo_1_disaster.agent_attempt
```

**Demo 2 — The Fix:**
```bash
uv run python -m demos.demo_2_fix.accounting_tools
```

**Demo 3 — MCP Server:**
```bash
npx @modelcontextprotocol/inspector uv run python demos/demo_3_mcp/server.py
```

**Demo 3b — Gateway (All Tools):**
```bash
# Requires: Gateway deployed (see Demo 4)
uv run python -m demos.demo_3b_gateway.agent_gateway_no_search
```

**Demo 4 — AgentCore Gateway:**
```bash
# One-time: deploy Gateway (~2 min)
uv run python backend/deploy_gateway.py

# Run the agent
uv run python -m demos.demo_4_gateway.agent_gateway
```

---

## Architecture

```
┌─────────────────────────────────────────────────────────┐
│  Demo 1: Agent → 12 REST endpoints → FastAPI → DynamoDB │
│  Result: 5 calls, ~43K chars, ~14.5K tokens             │
└─────────────────────────────────────────────────────────┘

┌─────────────────────────────────────────────────────────┐
│  Demo 2: Agent → 5 outcome tools → DynamoDB             │
│  Result: 1 call, ~214 chars, ~53 tokens                 │
└─────────────────────────────────────────────────────────┘

┌─────────────────────────────────────────────────────────┐
│  Demo 3: Any MCP Client → FastMCP Server → DynamoDB     │
│  Same good tools, standard protocol                     │
└─────────────────────────────────────────────────────────┘

┌─────────────────────────────────────────────────────────┐
│  Demo 3b: Agent → tools/list → Gateway → Lambda        │
│           (16 tools, ALL loaded)  (MCP)    (DynamoDB)   │
│  Baseline: all tools in context, no search              │
└─────────────────────────────────────────────────────────┘

┌─────────────────────────────────────────────────────────┐
│  Demo 4: Agent → Semantic Search → Gateway → Lambda     │
│          (16 tools)   (5 found)     (MCP)    (DynamoDB) │
│  Result: 1 call, ~214 chars, scales to 500+ tools       │
└─────────────────────────────────────────────────────────┘
```

## Prerequisites

- Python 3.12+ and [uv](https://docs.astral.sh/uv/)
- AWS credentials configured (`aws configure`)
- Amazon Bedrock access (Claude Sonnet) in us-east-1

## Teardown

```bash
uv run python backend/teardown_dynamodb.py
uv run python backend/teardown_gateway.py   # if you deployed Demo 4
```

## Tech Stack

[Strands Agents SDK](https://github.com/strands-agents/sdk-python) · [MCP / FastMCP](https://modelcontextprotocol.io/) · [AgentCore Gateway](https://docs.aws.amazon.com/bedrock/latest/userguide/agentcore-gateway.html) · [Amazon Bedrock](https://aws.amazon.com/bedrock/) · [DynamoDB](https://aws.amazon.com/dynamodb/)

## License

MIT
