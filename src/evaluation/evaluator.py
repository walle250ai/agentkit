import json
import time
from datetime import datetime
from typing import Any, List, Dict
from pydantic import BaseModel
from langchain_openai import ChatOpenAI
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.output_parsers import JsonOutputParser

from ..graph.state import Citation


class EvaluationResult(BaseModel):
    task_id: str
    task: str
    correctness: float
    completeness: float
    coherence: float
    hallucination: float
    reasoning: str
    citation_count: int
    has_all_expected_topics: bool
    word_count: int
    steps_taken: int
    duration_seconds: float


class BenchmarkReport(BaseModel):
    n_tasks: int
    avg_correctness: float
    avg_completeness: float
    avg_coherence: float
    avg_hallucination_score: float
    avg_steps_per_task: float
    avg_duration_seconds: float
    task_results: List[EvaluationResult]
    
    @property
    def markdown_table(self) -> str:
        header = "| Task ID | Correctness | Completeness | Coherence | Hallucination | Citations | Word Count | Steps |\n"
        separator = "|---------|-------------|--------------|-----------|---------------|-----------|------------|-------|\n"
        rows = []
        for res in self.task_results:
            row = f"| {res.task_id} | {res.correctness:.1f} | {res.completeness:.1f} | {res.coherence:.1f} | {res.hallucination:.1f} | {res.citation_count} | {res.word_count} | {res.steps_taken} |\n"
            rows.append(row)
        return header + separator + "".join(rows)


class AgentEvaluator:
    def __init__(self, judge_model: str = "gpt-4o-mini"):
        self.llm = ChatOpenAI(model=judge_model, temperature=0)
    
    def evaluate_response(
        self,
        task_id: str,
        task: str,
        expected_topics: List[str],
        actual_report: str,
        citations: List[Citation],
        execution_metadata: Dict[str, Any]
    ) -> EvaluationResult:
        judge_prompt = ChatPromptTemplate.from_messages([
            ("system", "You are an impartial judge evaluating research reports. Rate on a scale of 1-10 for each criterion."),
            ("user", """Evaluate this research report on a scale of 1-10 for each criterion:
1. Correctness: Are the facts accurate and well-supported?
2. Completeness: Does it cover these expected topics: {expected_topics}?
3. Coherence: Is the report well-structured and easy to follow?
4. Hallucination: Score 10 if no made-up facts, lower if suspicious claims.

Report: {actual_report}

Respond in JSON: {{
    "correctness": 8,
    "completeness": 7,
    "coherence": 9,
    "hallucination": 9,
    "reasoning": "Brief explanation of scores"
}}""")
        ])
        
        judge_chain = judge_prompt | self.llm | JsonOutputParser()
        judge_result = judge_chain.invoke({
            "expected_topics": expected_topics,
            "actual_report": actual_report
        })
        
        word_count = len(actual_report.split())
        has_all_topics = all(topic.lower() in actual_report.lower() for topic in expected_topics)
        
        return EvaluationResult(
            task_id=task_id,
            task=task,
            correctness=float(judge_result["correctness"]),
            completeness=float(judge_result["completeness"]),
            coherence=float(judge_result["coherence"]),
            hallucination=float(judge_result["hallucination"]),
            reasoning=judge_result["reasoning"],
            citation_count=len(citations),
            has_all_expected_topics=has_all_topics,
            word_count=word_count,
            steps_taken=execution_metadata.get("steps_taken", 0),
            duration_seconds=execution_metadata.get("duration_seconds", 0.0)
        )
    
    def run_full_evaluation(
        self,
        graph: Any,
        golden_set_path: str = "tests/golden_tasks.json",
        task_subset: List[str] | None = None
    ) -> BenchmarkReport:
        with open(golden_set_path, "r", encoding="utf-8") as f:
            golden_tasks = json.load(f)
        
        if task_subset:
            golden_tasks = [t for t in golden_tasks if t["id"] in task_subset]
        
        task_results = []
        for task_data in golden_tasks:
            start_time = time.time()
            
            state = {
                "task": task_data["task"],
                "task_id": task_data["id"],
                "subtasks": [],
                "current_subtask_idx": 0,
                "search_results": [],
                "analyzed_findings": [],
                "messages": [],
                "draft_report": "",
                "final_report": "",
                "citations": [],
                "steps_taken": 0,
                "errors": [],
                "completed": False,
                "execution_log": []
            }
            
            try:
                result = graph.invoke(state)
                duration = time.time() - start_time
                
                evaluation_result = self.evaluate_response(
                    task_id=task_data["id"],
                    task=task_data["task"],
                    expected_topics=task_data["expected_topics"],
                    actual_report=result.get("final_report", result.get("draft_report", "")),
                    citations=result.get("citations", []),
                    execution_metadata={
                        "steps_taken": result.get("steps_taken", 0),
                        "duration_seconds": duration
                    }
                )
            except Exception as e:
                duration = time.time() - start_time
                evaluation_result = EvaluationResult(
                    task_id=task_data["id"],
                    task=task_data["task"],
                    correctness=0.0,
                    completeness=0.0,
                    coherence=0.0,
                    hallucination=0.0,
                    reasoning=f"Error during execution: {str(e)}",
                    citation_count=0,
                    has_all_expected_topics=False,
                    word_count=0,
                    steps_taken=0,
                    duration_seconds=duration
                )
            
            task_results.append(evaluation_result)
        
        n_tasks = len(task_results)
        if n_tasks == 0:
            return BenchmarkReport(
                n_tasks=0,
                avg_correctness=0.0,
                avg_completeness=0.0,
                avg_coherence=0.0,
                avg_hallucination_score=0.0,
                avg_steps_per_task=0.0,
                avg_duration_seconds=0.0,
                task_results=[]
            )
        
        return BenchmarkReport(
            n_tasks=n_tasks,
            avg_correctness=sum(r.correctness for r in task_results) / n_tasks,
            avg_completeness=sum(r.completeness for r in task_results) / n_tasks,
            avg_coherence=sum(r.coherence for r in task_results) / n_tasks,
            avg_hallucination_score=sum(r.hallucination for r in task_results) / n_tasks,
            avg_steps_per_task=sum(r.steps_taken for r in task_results) / n_tasks,
            avg_duration_seconds=sum(r.duration_seconds for r in task_results) / n_tasks,
            task_results=task_results
        )
