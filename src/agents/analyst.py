from datetime import datetime
from langchain_core.prompts import ChatPromptTemplate
from ..graph.state import AgentState, AgentConfig, Finding, StepLog
from ..tools.code_executor import SafeCodeExecutor
from ..tools.data_viz import DataVizTool
from .llm_factory import build_llm, build_json_llm, RobustJsonParser


class AnalystAgent:
    def __init__(self, code_executor: SafeCodeExecutor, viz_tool: DataVizTool, config: AgentConfig):
        self.code_executor = code_executor
        self.viz_tool = viz_tool
        self.config = config
        self.llm = build_llm(config.strong_llm_model)
        self.json_llm = build_json_llm(config.strong_llm_model)

    def analyze(self, state: AgentState) -> AgentState:
        current_idx = state.get("current_subtask_idx", 0)
        subtasks = state.get("subtasks", [])

        if not subtasks or current_idx >= len(subtasks):
            return state

        current_subtask = subtasks[current_idx]
        findings = state.get("analyzed_findings", [])
        relevant_findings = [f for f in findings if f.subtask_id in current_subtask.depends_on]

        analysis_prompt = ChatPromptTemplate.from_messages([
            ("system", """Based on these research findings, decide whether Python code is needed to compute
statistics or create visualizations. If yes, write the code. If no, provide direct analysis.
Reply in JSON:
{{"needs_code": boolean, "code": "python code string or empty", "direct_analysis": "string"}}
If generating code, assign any result to a variable named _return_."""),
            ("user", "Subtask: {subtask}\n\nFindings:\n{findings}")
        ])
        analysis_chain = analysis_prompt | self.json_llm | RobustJsonParser()
        analysis_result = analysis_chain.invoke({
            "subtask": current_subtask.description,
            "findings": "\n".join([f"- {f.content}: {f.data_points}" for f in relevant_findings])
        })

        code_result = None

        if analysis_result.get("needs_code") and analysis_result.get("code"):
            code_result = self.code_executor.execute(analysis_result["code"])
            if code_result.error:
                analysis_result["direct_analysis"] = analysis_result.get("direct_analysis", "") + f" Code execution error: {code_result.error}"

        synthesis_prompt = ChatPromptTemplate.from_messages([
            ("system", "Write a concise analysis paragraph summarizing the findings and results."),
            ("user", "Subtask: {subtask}\n\nFindings: {findings}\n\nCode result: {code_result}\n\nDirect analysis: {direct_analysis}")
        ])
        synthesis_chain = synthesis_prompt | self.llm
        synthesis_result = synthesis_chain.invoke({
            "subtask": current_subtask.description,
            "findings": "\n".join([f"- {f.content}: {f.data_points}" for f in relevant_findings]),
            "code_result": str(code_result) if code_result else "",
            "direct_analysis": analysis_result["direct_analysis"]
        })

        finding = Finding(
            subtask_id=current_subtask.id,
            content=synthesis_result.content,
            data_points=[str(code_result)] if code_result else [analysis_result["direct_analysis"]],
            sources=[f"analysis:{current_subtask.id}"]
        )

        state["analyzed_findings"] = state.get("analyzed_findings", []) + [finding]

        updated_subtasks = subtasks.copy()
        updated_subtasks[current_idx] = current_subtask.model_copy(
            update={"status": "completed", "result": synthesis_result.content}
        )
        state["subtasks"] = updated_subtasks
        state["current_subtask_idx"] = current_idx + 1

        step_log = StepLog(
            timestamp=datetime.now(),
            agent="analyst",
            action="analyze",
            summary=f"Completed analysis for: {current_subtask.description}"
        )
        state["steps_taken"] = state.get("steps_taken", 0) + 1
        state["execution_log"] = state.get("execution_log", []) + [step_log]

        return state
