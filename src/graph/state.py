from typing import TypedDict, Annotated
from datetime import datetime
from pydantic import BaseModel, model_validator
from pydantic_settings import BaseSettings
from langgraph.graph.message import add_messages


class SubTask(BaseModel):
    id: str
    description: str
    agent_type: str  # "researcher", "analyst", or "writer"
    depends_on: list[str]
    status: str = "pending"  # pending/in_progress/completed/failed
    result: str | None = None


class SearchResult(BaseModel):
    url: str
    title: str
    content: str
    relevance_score: float
    retrieved_at: datetime


class Finding(BaseModel):
    subtask_id: str
    content: str
    data_points: list[str]
    sources: list[str]


class Citation(BaseModel):
    number: int
    url: str
    title: str
    accessed_at: datetime


class StepLog(BaseModel):
    timestamp: datetime
    agent: str
    action: str
    summary: str


class AgentState(TypedDict):
    task: str
    task_id: str
    subtasks: list[SubTask]
    current_subtask_idx: int
    search_results: list[SearchResult]
    analyzed_findings: list[Finding]
    messages: Annotated[list, add_messages]
    draft_report: str
    final_report: str
    citations: list[Citation]
    steps_taken: int
    errors: list[str]
    completed: bool
    execution_log: list[StepLog]


class AgentConfig(BaseSettings):
    llm_model: str
    strong_llm_model: str
    max_research_steps: int = 10
    max_tokens_per_step: int = 2000
    enable_code_execution: bool = True
    enable_long_term_memory: bool = True

    @model_validator(mode="after")
    def validate_models(self):
        if not self.llm_model:
            raise ValueError("LLM_MODEL must be set in .env (e.g. LLM_MODEL=gpt-4o-mini)")
        if not self.strong_llm_model:
            raise ValueError("STRONG_LLM_MODEL must be set in .env (e.g. STRONG_LLM_MODEL=claude-opus-4-7)")
        return self

    class Config:
        env_file = ".env"
        extra = "ignore"
