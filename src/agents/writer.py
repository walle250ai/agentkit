from datetime import datetime
from langchain_core.prompts import ChatPromptTemplate
from ..graph.state import AgentState, AgentConfig, Citation, StepLog
from ..memory.long_term import LongTermMemory
from .llm_factory import build_llm


class WriterAgent:
    def __init__(self, config: AgentConfig, long_term_memory: LongTermMemory | None = None):
        self.config = config
        self.long_term_memory = long_term_memory
        self.llm = build_llm(config.strong_llm_model)

    def draft(self, state: AgentState) -> AgentState:
        findings = state.get("analyzed_findings", [])

        formatted_findings = []
        for i, finding in enumerate(findings, 1):
            formatted_findings.append(f"Finding {i} ({finding.subtask_id}):\n{finding.content}\nData points: {finding.data_points}")

        draft_prompt = ChatPromptTemplate.from_messages([
            ("system", """You are a professional research analyst. Write a comprehensive report answering the task.
Structure: Executive Summary (2-3 sentences) | Key Findings (bullets) | Detailed Analysis (2-3 paragraphs) | Recommendations | Sources
Use [1], [2] etc. to cite sources. Be specific with data points. Target length: 500-800 words."""),
            ("user", "Task: {task}\n\nFindings:\n{findings}")
        ])

        draft_chain = draft_prompt | self.llm
        draft_result = draft_chain.invoke({
            "task": state["task"],
            "findings": "\n\n".join(formatted_findings)
        })

        state["draft_report"] = draft_result.content

        step_log = StepLog(
            timestamp=datetime.now(),
            agent="writer",
            action="draft",
            summary="Created draft report"
        )
        state["steps_taken"] = state.get("steps_taken", 0) + 1
        state["execution_log"] = state.get("execution_log", []) + [step_log]

        return state

    def finalize(self, state: AgentState) -> AgentState:
        search_results = state.get("search_results", [])
        draft_report = state.get("draft_report", "")

        citations = []
        url_to_num: dict[str, int] = {}
        for i, result in enumerate(search_results, 1):
            if result.url not in url_to_num:
                url_to_num[result.url] = i
                citations.append(Citation(
                    number=i,
                    url=result.url,
                    title=result.title,
                    accessed_at=result.retrieved_at
                ))

        final_report = draft_report
        for citation in citations:
            final_report = final_report.replace(f"[{citation.number}]", f"[{citation.number}]({citation.url})")

        proofread_prompt = ChatPromptTemplate.from_messages([
            ("system", "Review and lightly polish this report for clarity and professionalism. Do not change facts. Output only the polished version."),
            ("user", "{report}")
        ])
        proofread_chain = proofread_prompt | self.llm
        proofread_result = proofread_chain.invoke({"report": final_report})

        state["final_report"] = proofread_result.content
        state["citations"] = citations
        state["completed"] = True

        if self.long_term_memory:
            self.long_term_memory.store_task_summary(
                state["task_id"],
                state["task"],
                state["final_report"]
            )

        step_log = StepLog(
            timestamp=datetime.now(),
            agent="writer",
            action="finalize",
            summary="Finalized report"
        )
        state["execution_log"] = state.get("execution_log", []) + [step_log]

        return state
