from datetime import datetime
from langchain_core.prompts import ChatPromptTemplate
from ..graph.state import AgentState, AgentConfig, Finding, StepLog, SearchResult
from ..tools.web_search import TavilySearchTool
from ..memory.long_term import LongTermMemory
from .llm_factory import build_llm, build_json_llm, RobustJsonParser


class ResearcherAgent:
    def __init__(self, search_tool: TavilySearchTool, config: AgentConfig, long_term_memory: LongTermMemory | None = None):
        self.search_tool = search_tool
        self.config = config
        self.long_term_memory = long_term_memory
        self.llm = build_llm(config.strong_llm_model)
        self.json_llm = build_json_llm(config.strong_llm_model)

    def _get_queries(self, task: str) -> list[str]:
        query_prompt = ChatPromptTemplate.from_messages([
            ("system", 'Generate 2-3 search queries for this research task. Reply ONLY with JSON: {{"queries": ["query1", "query2", "query3"]}}'),
            ("user", "{task}")
        ])
        try:
            result = (query_prompt | self.json_llm | RobustJsonParser()).invoke({"task": task})
            queries = result.get("queries") or next(iter(result.values()), None)
            if isinstance(queries, list) and queries:
                return queries
        except Exception:
            pass
        return [task]

    def _extract_facts(self, task: str, results_text: str) -> list[str]:
        findings_prompt = ChatPromptTemplate.from_messages([
            ("system", 'Extract 5 key facts from the search results. Reply ONLY with JSON: {{"facts": ["fact1", "fact2", "fact3", "fact4", "fact5"]}}'),
            ("user", "Task: {task}\n\nSearch results:\n{results}")
        ])
        try:
            result = (findings_prompt | self.json_llm | RobustJsonParser()).invoke({"task": task, "results": results_text})
            facts = result.get("facts") or next(iter(result.values()), None)
            if isinstance(facts, list) and facts:
                return facts
        except Exception:
            pass
        return [f"Research completed for: {task}"]

    def research(self, state: AgentState) -> AgentState:
        current_idx = state.get("current_subtask_idx", 0)
        subtasks = state.get("subtasks", [])

        if not subtasks or current_idx >= len(subtasks):
            return state

        current_subtask = subtasks[current_idx]

        if self.long_term_memory:
            self.long_term_memory.recall_relevant(current_subtask.description)

        queries = self._get_queries(current_subtask.description)

        all_results = []
        seen_urls: set[str] = set()
        for query in queries:
            results = self.search_tool.search(query)
            for result in results:
                if result.url not in seen_urls:
                    seen_urls.add(result.url)
                    all_results.append(result)

        results_text = "\n".join([f"- {r.title}: {r.content}" for r in all_results])
        key_facts = self._extract_facts(current_subtask.description, results_text)

        finding = Finding(
            subtask_id=current_subtask.id,
            content=f"Research findings for: {current_subtask.description}",
            data_points=key_facts,
            sources=[r.url for r in all_results]
        )

        if self.long_term_memory:
            self.long_term_memory.store_finding(state["task_id"], finding)

        state["search_results"] = state.get("search_results", []) + all_results
        state["analyzed_findings"] = state.get("analyzed_findings", []) + [finding]

        updated_subtasks = subtasks.copy()
        updated_subtasks[current_idx] = current_subtask.model_copy(update={"status": "completed", "result": str(key_facts)})
        state["subtasks"] = updated_subtasks
        state["current_subtask_idx"] = current_idx + 1

        step_log = StepLog(
            timestamp=datetime.now(),
            agent="researcher",
            action="research",
            summary=f"Completed research for: {current_subtask.description}"
        )
        state["steps_taken"] = state.get("steps_taken", 0) + 1
        state["execution_log"] = state.get("execution_log", []) + [step_log]

        return state
