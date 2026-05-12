import asyncio
import os
import uuid
from typing import List, Optional, Dict, Any
from dotenv import load_dotenv
load_dotenv()
from fastapi import FastAPI, WebSocket, WebSocketDisconnect, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from pydantic_settings import BaseSettings
import structlog

from ..graph.state import AgentState, AgentConfig, Citation, StepLog
from ..graph.builder import build_research_graph, generate_graph_diagram
from ..memory.short_term import ShortTermMemory
from ..memory.long_term import LongTermMemory


structlog.configure(
    processors=[
        structlog.processors.TimeStamper(fmt="iso"),
        structlog.processors.JSONRenderer()
    ]
)
logger = structlog.get_logger()


class Settings(BaseSettings):
    allow_origins: List[str] = Field(default_factory=lambda: ["http://localhost:8501"])
    redis_url: str = "redis://localhost:6379"
    chroma_path: str = "./data/chroma"

    class Config:
        extra = "ignore"


class TaskRequest(BaseModel):
    task: str
    config_override: Optional[Dict[str, Any]] = None


class TaskCreated(BaseModel):
    task_id: str
    status: str


class TaskStatus(BaseModel):
    task_id: str
    status: str
    steps_taken: int
    current_agent: Optional[str]
    final_report: Optional[str]
    citations: Optional[List[Citation]]
    error: Optional[str]


class ReportResponse(BaseModel):
    markdown: str
    citations: List[Citation]


settings = Settings()
app = FastAPI(title="AgentKit Research API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allow_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

config = AgentConfig()
short_term_memory = ShortTermMemory(redis_url=settings.redis_url)
long_term_memory = LongTermMemory(chroma_path=settings.chroma_path)
_running_tasks: set[asyncio.Task] = set()


async def run_agent_task(task_id: str, initial_state: AgentState):
    try:
        logger.info("Starting agent task", task_id=task_id)
        
        graph = build_research_graph(
            config,
            short_term_memory=short_term_memory,
            long_term_memory=long_term_memory
        )
        
        async for event in graph.astream(initial_state):
            latest_state = None
            for key, value in event.items():
                if key in ["supervisor", "researcher", "analyst", "writer", "finalize"]:
                    latest_state = value
            
            if latest_state:
                short_term_memory.save_state(task_id, latest_state)
                
                if "execution_log" in latest_state and latest_state["execution_log"]:
                    short_term_memory.save_step_logs(
                        task_id,
                        [latest_state["execution_log"][-1]]
                    )
        
        final_state = short_term_memory.load_state(task_id)
        if final_state:
            final_state["completed"] = True
            short_term_memory.save_state(task_id, final_state)
        
        logger.info("Agent task completed successfully", task_id=task_id)
    except Exception as e:
        logger.error("Agent task failed", task_id=task_id, error=str(e))
        failed_state = short_term_memory.load_state(task_id)
        if failed_state:
            failed_state["completed"] = True
            failed_state["errors"] = failed_state.get("errors", []) + [str(e)]
            short_term_memory.save_state(task_id, failed_state)


@app.post("/tasks", response_model=TaskCreated)
async def create_task(request: TaskRequest):
    task_id = str(uuid.uuid4())
    
    initial_state: AgentState = {
        "task": request.task,
        "task_id": task_id,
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
    
    short_term_memory.save_state(task_id, initial_state)
    
    task = asyncio.create_task(run_agent_task(task_id, initial_state))
    _running_tasks.add(task)
    task.add_done_callback(_running_tasks.discard)
    
    logger.info("Created new task", task_id=task_id, task=request.task)
    
    return TaskCreated(task_id=task_id, status="started")


@app.get("/tasks/{task_id}", response_model=TaskStatus)
async def get_task_status(task_id: str):
    state = short_term_memory.load_state(task_id)
    if not state:
        raise HTTPException(status_code=404, detail="Task not found")
    
    status = "running"
    if state.get("completed"):
        if state.get("errors"):
            status = "failed"
        else:
            status = "completed"
    
    current_agent = None
    if state.get("execution_log") and len(state["execution_log"]) > 0:
        current_agent = state["execution_log"][-1]["agent"]
    
    return TaskStatus(
        task_id=task_id,
        status=status,
        steps_taken=state.get("steps_taken", 0),
        current_agent=current_agent,
        final_report=state.get("final_report") if state.get("final_report") else None,
        citations=state.get("citations") if state.get("citations") else None,
        error=state.get("errors", [])[-1] if state.get("errors") else None
    )


@app.websocket("/tasks/{task_id}/stream")
async def websocket_stream(websocket: WebSocket, task_id: str):
    await websocket.accept()
    log_index = 0
    
    try:
        while True:
            state = short_term_memory.load_state(task_id)
            if not state:
                await websocket.send_json({"type": "error", "message": "Task not found"})
                break
            
            logs = short_term_memory.get_step_logs(task_id, log_index)
            for log in logs:
                await websocket.send_json({
                    "agent": log.agent,
                    "action": log.action,
                    "summary": log.summary
                })
                log_index += 1
            
            if state.get("completed"):
                final_report = state.get("final_report", "")
                await websocket.send_json({
                    "type": "complete",
                    "report": final_report
                })
                break
            
            await asyncio.sleep(0.5)
    except WebSocketDisconnect:
        logger.info("WebSocket disconnected", task_id=task_id)
    except Exception as e:
        logger.error("WebSocket error", task_id=task_id, error=str(e))


@app.get("/tasks/{task_id}/report", response_model=ReportResponse)
async def get_task_report(task_id: str):
    state = short_term_memory.load_state(task_id)
    if not state:
        raise HTTPException(status_code=404, detail="Task not found")
    if not state.get("final_report"):
        raise HTTPException(status_code=400, detail="Task not yet completed")
    
    return ReportResponse(
        markdown=state["final_report"],
        citations=state.get("citations", [])
    )


@app.get("/tasks")
async def list_tasks():
    return short_term_memory.list_tasks()


@app.get("/tasks/{task_id}/logs")
async def get_task_logs(task_id: str, start: int = 0):
    state = short_term_memory.load_state(task_id)
    if not state:
        raise HTTPException(status_code=404, detail="Task not found")
    logs = short_term_memory.get_step_logs(task_id, start)
    return [log.model_dump(mode="json") for log in logs]


@app.get("/health")
async def health_check():
    return {"status": "healthy"}


@app.get("/graph-diagram")
async def get_graph_diagram():
    try:
        mermaid = generate_graph_diagram(config, short_term_memory, long_term_memory)
        return {"mermaid": mermaid}
    except Exception as e:
        logger.error("Failed to generate graph diagram", error=str(e))
        raise HTTPException(status_code=500, detail=str(e))
