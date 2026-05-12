import hashlib
import json
from datetime import datetime
import chromadb
from chromadb.utils import embedding_functions

from ..graph.state import Finding


class LongTermMemory:
    def __init__(self, chroma_path: str):
        self.client = chromadb.PersistentClient(path=chroma_path)
        self.embedding_function = embedding_functions.SentenceTransformerEmbeddingFunction(
            model_name="all-MiniLM-L6-v2"
        )
        self.research_collection = self.client.get_or_create_collection(
            name="research_memory",
            embedding_function=self.embedding_function
        )
        self.task_collection = self.client.get_or_create_collection(
            name="task_summaries",
            embedding_function=self.embedding_function
        )

    def store_finding(self, task_id: str, finding: Finding) -> None:
        doc_id = f"{task_id}:{finding.subtask_id}:{hashlib.md5(finding.content.encode()).hexdigest()}"
        self.research_collection.upsert(
            ids=[doc_id],
            documents=[finding.content],
            metadatas=[{
                "task_id": task_id,
                "subtask_id": finding.subtask_id,
                "timestamp": datetime.now().isoformat(),
                "data_points": json.dumps(finding.data_points),
                "sources": json.dumps(finding.sources)
            }]
        )

    def recall_relevant(self, query: str, n_results: int = 5) -> list[Finding]:
        results = self.research_collection.query(
            query_texts=[query],
            n_results=n_results
        )

        findings = []
        if results["documents"] and results["metadatas"]:
            for doc, meta in zip(results["documents"][0], results["metadatas"][0]):
                findings.append(Finding(
                    subtask_id=meta["subtask_id"],
                    content=doc,
                    data_points=json.loads(meta["data_points"]),
                    sources=json.loads(meta["sources"])
                ))
        return findings

    def store_task_summary(self, task_id: str, task: str, final_report: str) -> None:
        task_hash = hashlib.sha256(task.encode()).hexdigest()
        self.task_collection.upsert(
            ids=[task_hash],
            documents=[task],
            metadatas=[{
                "task_id": task_id,
                "final_report": final_report,
                "timestamp": datetime.now().isoformat()
            }]
        )

    def find_similar_task(self, task: str, threshold: float = 0.92) -> str | None:
        results = self.task_collection.query(
            query_texts=[task],
            n_results=1
        )

        if results["distances"] and len(results["distances"][0]) > 0:
            distance = results["distances"][0][0]
            similarity = 1 - distance
            if similarity >= threshold and results["metadatas"]:
                return results["metadatas"][0][0]["final_report"]
        return None
