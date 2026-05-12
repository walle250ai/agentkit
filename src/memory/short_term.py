import json
from datetime import datetime
from typing import Any, Dict, List, Optional
import redis

from ..graph.state import AgentState, StepLog


def serialize(obj: Any) -> Any:
    if isinstance(obj, datetime):
        return {"__type__": "datetime", "value": obj.isoformat()}
    elif hasattr(obj, "model_dump"):
        return {"__type__": obj.__class__.__name__, "value": obj.model_dump()}
    elif isinstance(obj, list):
        return [serialize(item) for item in obj]
    elif isinstance(obj, dict):
        return {key: serialize(value) for key, value in obj.items()}
    else:
        return obj


def deserialize(obj: Any) -> Any:
    if isinstance(obj, dict):
        if "__type__" in obj:
            type_name = obj["__type__"]
            if type_name == "datetime":
                return datetime.fromisoformat(obj["value"])
            elif type_name == "SubTask":
                from ..graph.state import SubTask
                return SubTask(**obj["value"])
            elif type_name == "SearchResult":
                from ..graph.state import SearchResult
                return SearchResult(**obj["value"])
            elif type_name == "Finding":
                from ..graph.state import Finding
                return Finding(**obj["value"])
            elif type_name == "Citation":
                from ..graph.state import Citation
                return Citation(**obj["value"])
            elif type_name == "StepLog":
                from ..graph.state import StepLog
                return StepLog(**obj["value"])
        else:
            return {key: deserialize(value) for key, value in obj.items()}
    elif isinstance(obj, list):
        return [deserialize(item) for item in obj]
    else:
        return obj


class ShortTermMemory:
    def __init__(self, redis_url: str, ttl_seconds: int = 3600):
        self.client = redis.from_url(redis_url)
        self.client.ping()
        self.ttl_seconds = ttl_seconds

    def save_state(self, task_id: str, state: AgentState) -> None:
        key = f"task:{task_id}:state"
        self.client.set(key, json.dumps(serialize(state)))
        self.client.expire(key, self.ttl_seconds)

    def load_state(self, task_id: str) -> AgentState | None:
        key = f"task:{task_id}:state"
        data = self.client.get(key)
        if data is None:
            return None
        return deserialize(json.loads(data))

    def save_step_logs(self, task_id: str, logs: list[StepLog]) -> None:
        key = f"task:{task_id}:logs"
        serialized = [json.dumps(serialize(log)) for log in logs]
        if serialized:
            self.client.rpush(key, *serialized)
            self.client.expire(key, self.ttl_seconds)

    def get_step_logs(self, task_id: str, start: int = 0) -> list[StepLog]:
        key = f"task:{task_id}:logs"
        serialized_logs = self.client.lrange(key, start, -1)
        return [deserialize(json.loads(log)) for log in serialized_logs]

    def list_tasks(self) -> list[str]:
        keys = self.client.keys("task:*:state")
        task_ids = []
        for key in keys:
            if isinstance(key, bytes):
                key = key.decode("utf-8")
            parts = key.split(":")
            if len(parts) == 3:
                task_ids.append(parts[1])
        return task_ids
