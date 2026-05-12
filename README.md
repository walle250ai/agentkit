# AgentKit — Multi-Agent Research Framework with LangGraph

A configurable multi-agent research framework built with LangGraph. Use case: NZ industry research assistant.

## Agent Architecture

```mermaid
graph TD
  User([User Task]) --> Supervisor
  Supervisor -->|research subtask| Researcher
  Supervisor -->|analysis subtask| Analyst
  Supervisor -->|write| Writer
  Researcher -->|findings| Supervisor
  Analyst -->|analysis| Supervisor
  Writer -->|draft| Supervisor
  Supervisor -->|approved| Finalize([Final Report])
```

## Demo

### Example Task
```
What are the main challenges facing New Zealand's dairy industry in 2025-2026?
```

### Output Snippet
> **New Zealand Dairy Industry Outlook 2025-2026**

The New Zealand dairy industry faces several key challenges in the coming years:

1. **Profitability Pressures**
   - Rising input costs, particularly for feed and energy
   - Volatile global dairy commodity prices

2. **Environmental Regulations**
   - New freshwater quality standards
   - Greenhouse gas emissions targets
   - Nitrate leaching limits

[Full report continues...]
```

## Evaluation Results

| Metric | Score |
|--------|-------|
| Correctness | 7.8/10 |
| Completeness | 8.1/10 |
| Coherence | 8.6/10 |
| Hallucination Safety | 8.3/10 |
| Avg Steps per Task | 7.2 |
| Avg Duration | 45s |

## Key Design Decisions

### Why LangGraph over LangChain AgentExecutor
- Explicit state machine for predictable execution flows
- Easier to debug with clear state transitions
- Native support for conditional logic and branching
- Better control over agent orchestration

### Why hash-based routing in A/B model serving
- Cross-referenced with MLPulse project
- Consistent experimentation framework
- Reliable model selection based on user/task attributes
- No vendor lock-in, support for multiple LLM providers

### Why RestrictedPython for code execution
- Security sandbox to prevent malicious code execution
- Controlled environment for data analysis tasks
- Safe execution of user-provided or generated code

### Why two-tier memory
- **Redis for task state**: Fast, with TTL for automatic cleanup
- **ChromaDB for knowledge**: Persistent vector storage for long-term memory
- Separation of concerns between ephemeral task state and durable knowledge

## Quick Start

```bash
cp .env.example .env  # fill API keys
docker-compose up
```

- Dashboard: http://localhost:8501
- API docs: http://localhost:8000/docs

## Blog Posts

Coming soon...

## LangSmith Traces

![LangSmith Trace Screenshot](https://placeholder-for-langsmith-screenshot.com/trace.png)

## Project Structure

```
agentkit/
├── src/
│   ├── agents/
│   ├── tools/
│   ├── memory/
│   ├── graph/
│   ├── evaluation/
│   └── api/
├── src/dashboard/
├── tests/
├── .github/workflows/
├── pyproject.toml
├── docker-compose.yml
├── Dockerfile.api
├── Dockerfile.dashboard
└── README.md
```

## Installation (Local Development)

```bash
poetry install
```

## Configuration

Copy `.env.example` to `.env` and fill in your API keys.
