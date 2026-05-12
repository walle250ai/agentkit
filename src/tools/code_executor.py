from __future__ import annotations
import sys
import time
import multiprocessing
import builtins
from pydantic import BaseModel
from RestrictedPython import compile_restricted, safe_globals
from langchain_core.tools import Tool


class CodeResult(BaseModel):
    stdout: str
    return_value: str | None = None
    error: str | None = None
    execution_time_ms: float


def _execute_code_in_process(code: str, context: dict, result_queue: multiprocessing.Queue):
    import io
    import sys

    stdout_capture = io.StringIO()
    old_stdout = sys.stdout
    try:
        sys.stdout = stdout_capture

        b = vars(builtins)
        restricted_globals = safe_globals.copy()
        restricted_globals["__builtins__"] = {
            name: b[name]
            for name in ["print", "len", "range", "str", "int", "float", "bool", "list", "dict", "tuple", "set"]
        }

        allowed_modules = [
            "math", "statistics", "json", "datetime", "re",
            "collections", "itertools", "functools"
        ]
        for module_name in allowed_modules:
            restricted_globals[module_name] = __import__(module_name)

        restricted_globals.update(context)
        restricted_locals = {}

        byte_code = compile_restricted(code, '<string>', 'exec')
        exec(byte_code, restricted_globals, restricted_locals)

        return_value = str(restricted_locals.get("_return_", None)) if "_return_" in restricted_locals else None
        stdout = stdout_capture.getvalue()

        result_queue.put({
            "return_value": return_value,
            "stdout": stdout,
            "error": None
        })
    except Exception as e:
        result_queue.put({
            "return_value": None,
            "stdout": stdout_capture.getvalue(),
            "error": str(e)
        })
    finally:
        sys.stdout = old_stdout


class SafeCodeExecutor:
    def __init__(self, timeout_seconds: int = 10):
        self.timeout_seconds = timeout_seconds

    def execute(self, code: str, context: dict | None = None) -> CodeResult:
        if context is None:
            context = {}
        result_queue = multiprocessing.Queue()
        start_time = time.time()

        process = multiprocessing.Process(
            target=_execute_code_in_process,
            args=(code, context, result_queue)
        )
        process.start()

        process.join(self.timeout_seconds)
        execution_time_ms = (time.time() - start_time) * 1000

        if process.is_alive():
            process.terminate()
            process.join(2)
            if process.is_alive():
                process.kill()
                process.join()
            return CodeResult(
                stdout="",
                return_value=None,
                error=f"Execution timed out after {self.timeout_seconds} seconds",
                execution_time_ms=execution_time_ms
            )

        if not result_queue.empty():
            result = result_queue.get()
        else:
            result = {
                "return_value": None,
                "stdout": "",
                "error": "No result returned from execution"
            }

        return CodeResult(
            stdout=result["stdout"],
            return_value=result["return_value"],
            error=result["error"],
            execution_time_ms=execution_time_ms
        )

    def as_langchain_tool(self) -> Tool:
        return Tool(
            name="safe_code_executor",
            func=self.execute,
            description="""Execute Python code safely in a restricted environment. Args: code (str): Python code to execute. context (dict): Variables to pass to the execution context. Returns CodeResult with stdout, return_value, error, and execution_time_ms. Only allowed modules: math, statistics, json, datetime, re, collections, itertools, functools."""
        )
