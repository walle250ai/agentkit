from datetime import datetime
from langchain_core.prompts import ChatPromptTemplate
from ..graph.state import AgentState, AgentConfig, SubTask, StepLog
from .llm_factory import build_llm, build_json_llm, RobustJsonParser


class SupervisorAgent:
    def __init__(self, config: AgentConfig):
        self.config = config
        self.llm = build_llm(config.strong_llm_model)
        self.json_llm = build_json_llm(config.strong_llm_model)

    def decompose_task(self, state: AgentState) -> AgentState:
        system_prompt = """You are a research supervisor. Break the given research task into 3-6 concrete subtasks.
Each subtask should be assigned to one of:
- 'researcher': for web search and information gathering
- 'analyst': for data analysis, calculations, comparisons
- 'writer': for synthesis and report writing (always last)
Reply ONLY with JSON: {{"subtasks": [{{"id": "t1", "description": "...", "agent_type": "researcher", "depends_on": []}}]}}"""

        prompt = ChatPromptTemplate.from_messages([
            ("system", system_prompt),
            ("user", "{task}")
        ])

        subtasks = []
        try:
            result = (prompt | self.json_llm | RobustJsonParser()).invoke({"task": state["task"]})
            raw = result.get("subtasks") or next(iter(result.values()), [])
            if isinstance(raw, list):
                subtasks = [SubTask(**st) for st in raw]
        except Exception:
            pass

        if not subtasks:
            subtasks = [
                SubTask(id="t1", description=state["task"], agent_type="researcher", depends_on=[]),
                SubTask(id="t2", description=f"Write report on: {state['task']}", agent_type="writer", depends_on=["t1"]),
            ]

        step_log = StepLog(
            timestamp=datetime.now(),
            agent="supervisor",
            action="decompose_task",
            summary=f"Decomposed task into {len(subtasks)} subtasks"
        )

        state["subtasks"] = subtasks
        state["current_subtask_idx"] = 0
        state["steps_taken"] = state.get("steps_taken", 0) + 1
        state["execution_log"] = state.get("execution_log", []) + [step_log]
        state["messages"] = state.get("messages", []) + [
            {"role": "assistant", "content": f"Decomposed into {len(subtasks)} subtasks: {[st.description for st in subtasks]}"}
        ]

        return state

    def review_and_route(self, state: AgentState) -> str:
        if state.get("steps_taken", 0) >= self.config.max_research_steps:
            return "writer"

        subtasks = state.get("subtasks", [])
        if not subtasks:
            return "writer"

        if all(st.status == "completed" for st in subtasks):
            return "writer"

        current_idx = state.get("current_subtask_idx", 0)
        if current_idx >= len(subtasks):
            return "writer"

        current_subtask = subtasks[current_idx]
        if current_subtask.agent_type == "researcher":
            return "researcher"
        elif current_subtask.agent_type == "analyst":
            return "analyst"
        else:
            return "writer"

    def should_continue(self, state: AgentState) -> str:
        system_prompt = """Is this draft complete enough to answer the original task?
Score 1-10. Reply ONLY with JSON: {{"score": 8, "missing_info": "none"}}"""

        prompt = ChatPromptTemplate.from_messages([
            ("system", system_prompt),
            ("user", "Original task: {task}\n\nDraft report: {draft_report}")
        ])

        score = 8
        try:
            result = (prompt | self.json_llm | RobustJsonParser()).invoke({
                "task": state["task"],
                "draft_report": state.get("draft_report", "")
            })
            score = result.get("score") or next(iter(result.values()), 8)
            if not isinstance(score, (int, float)):
                score = 8
        except Exception:
            pass

        steps_taken = state.get("steps_taken", 0)

        step_log = StepLog(
            timestamp=datetime.now(),
            agent="supervisor",
            action="review_draft",
            summary=f"Draft quality score: {score}/10"
        )
        state["execution_log"] = state.get("execution_log", []) + [step_log]

        if score >= 7 or steps_taken >= self.config.max_research_steps:
            return "finalize"
        else:
            return "researcher"
