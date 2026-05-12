import json
import re
import os
from langchain_openai import ChatOpenAI
from langchain_anthropic import ChatAnthropic
from langchain_ollama import ChatOllama
from langchain_core.output_parsers import BaseOutputParser


class RobustJsonParser(BaseOutputParser):
    """Handles JSON wrapped in markdown code blocks or plain text."""

    def parse(self, text: str) -> dict:
        text = text.strip()
        try:
            return json.loads(text)
        except Exception:
            pass
        match = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, re.DOTALL)
        if match:
            try:
                return json.loads(match.group(1))
            except Exception:
                pass
        match = re.search(r"\{.*\}", text, re.DOTALL)
        if match:
            try:
                return json.loads(match.group(0))
            except Exception:
                pass
        raise ValueError(f"Could not extract JSON from response: {text[:300]}")

    @property
    def _type(self) -> str:
        return "robust_json"


def build_llm(model_name: str):
    if "claude" in model_name:
        return ChatAnthropic(model=model_name)
    ollama_url = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")
    if os.getenv("OLLAMA_BASE_URL"):
        return ChatOllama(model=model_name, base_url=ollama_url)
    if ":" in model_name:
        return ChatOpenAI(model=model_name, base_url=f"{ollama_url}/v1", api_key="ollama")
    return ChatOpenAI(model=model_name)


def build_json_llm(model_name: str):
    """Returns LLM with forced JSON output mode for structured responses."""
    if "claude" in model_name:
        return ChatAnthropic(model=model_name)
    ollama_url = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")
    if os.getenv("OLLAMA_BASE_URL"):
        return ChatOllama(model=model_name, base_url=ollama_url, format="json")
    if ":" in model_name:
        return ChatOpenAI(model=model_name, base_url=f"{ollama_url}/v1", api_key="ollama")
    return ChatOpenAI(model=model_name)
