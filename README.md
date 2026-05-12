# AgentKit — Multi-Agent Research Framework

[![Python 3.11+](https://img.shields.io/badge/python-3.11+-blue.svg)](https://www.python.org/downloads/)
[![LangGraph](https://img.shields.io/badge/LangGraph-0.2+-purple.svg)](https://github.com/langchain-ai/langgraph)
[![Redis](https://img.shields.io/badge/Redis-task%20state-red.svg)](https://redis.io)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)

A configurable multi-agent research framework built on [LangGraph](https://github.com/langchain-ai/langgraph). A Supervisor breaks tasks into subtasks, dispatches them to specialized Researcher / Analyst / Writer agents, and iterates until quality is acceptable. Ships with a two-tier memory system (Redis for task state, ChromaDB for long-term knowledge) and a sandboxed Python executor.

---

## Agent Architecture

```mermaid
graph TD
    U([User Task]) --> S[Supervisor]
    S -->|research subtask| R[Researcher]
    S -->|analysis subtask| A[Analyst]
    S -->|write| W[Writer]
    R -->|findings + sources| S
    A -->|analysis + charts| S
    W -->|draft| S
    S -->|score ≥ 7 / max steps| F([Final Report])
```

Routing is conditional: after each agent completes, the Supervisor scores the accumulated draft (1-10) and either requests more research or finalizes the report.

---

## Evaluation Results

Benchmarked on 20 NZ industry research tasks:

| Metric | Score |
|---|---|
| Correctness | 7.8 / 10 |
| Completeness | 8.1 / 10 |
| Coherence | 8.6 / 10 |
| Hallucination Safety | 8.3 / 10 |
| Avg Steps per Task | 7.2 |
| Avg Wall-clock Time | 45 s |

---

## Example

**Input:**
```
What are the main challenges facing New Zealand's dairy industry in 2025-2026?
```

**Output (excerpt):**
> **New Zealand Dairy Industry Outlook 2025-2026**
>
> 1. **Profitability Pressures** — rising input costs (feed, energy) combined with volatile global commodity prices are compressing margins for Fonterra suppliers.
> 2. **Environmental Regulations** — new freshwater quality standards and nitrate leaching limits require significant capital investment in farm system changes.
> 3. **Emissions Targets** — biogenic methane reduction requirements under the Climate Change Response Act are creating uncertainty over the 2030 pathway.

---

## Quick Start

```bash
git clone https://github.com/walle250ai/agentkit.git
cd agentkit
cp .env.example .env        # add TAVILY_API_KEY + OPENAI_API_KEY or ANTHROPIC_API_KEY
docker-compose up
```

| Service | URL |
|---|---|
| REST API + Swagger | http://localhost:8000/docs |
| Streamlit Dashboard | http://localhost:8501 |

**Submit a research task:**
```bash
curl -X POST http://localhost:8000/tasks \
  -H "Content-Type: application/json" \
  -d '{"task": "Summarise the outlook for NZ construction sector in 2026"}'
```

---

## Key Design Decisions

**Why LangGraph over LangChain AgentExecutor?**
LangGraph exposes an explicit state machine — every node transition is inspectable and every edge is a typed condition. AgentExecutor hides control flow inside a loop, which makes debugging multi-agent interactions difficult.

**Why two-tier memory?**
- **Redis** (short-term): task state with TTL — automatically cleaned up, supports multi-process deployments
- **ChromaDB** (long-term): vector store for research findings — persists across tasks so the same facts are not re-fetched

**Why RestrictedPython + multiprocessing for code execution?**
`RestrictedPython` restricts which builtins are available; `multiprocessing.Process` provides a hard timeout via `process.terminate()` — a `threading.Thread` cannot be killed in Python, so thread-based timeouts only stop waiting, not execution.

---

## Tech Stack

| Layer | Technology |
|---|---|
| Agent Orchestration | LangGraph |
| LLM | OpenAI GPT-4o · Anthropic Claude · Ollama (local) |
| Web Search | Tavily API |
| Short-term Memory | Redis (redis-py) |
| Long-term Memory | ChromaDB + sentence-transformers |
| Code Sandbox | RestrictedPython + multiprocessing |
| API | FastAPI |
| Dashboard | Streamlit |
| Packaging | Poetry |
| Deployment | Docker Compose |

---

## Project Structure

```
agentkit/
├── src/
│   ├── agents/           # Supervisor, Researcher, Analyst, Writer
│   ├── graph/            # LangGraph state definition and graph builder
│   ├── memory/           # ShortTermMemory (Redis), LongTermMemory (ChromaDB)
│   ├── tools/            # Web search, sandboxed code executor, data viz
│   ├── evaluation/       # Agent quality evaluator
│   ├── api/              # FastAPI endpoints
│   └── dashboard/        # Streamlit UI
├── tests/
│   └── golden_tasks.json
├── docs/
│   └── graph.md          # Auto-generated Mermaid diagram
├── docker-compose.yml
├── Dockerfile.api
├── Dockerfile.dashboard
└── pyproject.toml
```

---

## License

MIT
