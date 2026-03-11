from __future__ import annotations

import importlib.util
import json
import os
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional


BASE_DIR = Path(__file__).resolve().parents[1]
STACK_DIR = BASE_DIR / "data" / "agent_stack"
TRACE_LOG_FILE = STACK_DIR / "trace_events.jsonl"
RAGAS_SAMPLE_FILE = STACK_DIR / "ragas_samples.jsonl"

AGENT_STACK_MODULES: List[Dict[str, str]] = [
    {"module": "langgraph", "package": "langgraph"},
    {"module": "langfuse", "package": "langfuse"},
    {"module": "ragas", "package": "ragas"},
    {"module": "qdrant_client", "package": "qdrant-client"},
    {"module": "pymilvus", "package": "pymilvus"},
]

_LANGFUSE_CLIENT: Optional[Any] = None
_LANGFUSE_INIT_FAILED = False


def _append_jsonl(path: Path, row: Dict[str, Any]) -> None:
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
    except Exception:
        return


def _is_module_available(name: str) -> bool:
    return importlib.util.find_spec(name) is not None


def _langfuse_configured() -> bool:
    return bool(os.getenv("LANGFUSE_PUBLIC_KEY")) and bool(os.getenv("LANGFUSE_SECRET_KEY"))


def _get_langfuse_client() -> Optional[Any]:
    global _LANGFUSE_CLIENT, _LANGFUSE_INIT_FAILED
    if _LANGFUSE_CLIENT is not None:
        return _LANGFUSE_CLIENT
    if _LANGFUSE_INIT_FAILED:
        return None
    if not _is_module_available("langfuse"):
        _LANGFUSE_INIT_FAILED = True
        return None
    if not _langfuse_configured():
        _LANGFUSE_INIT_FAILED = True
        return None
    try:
        from langfuse import Langfuse  # type: ignore

        _LANGFUSE_CLIENT = Langfuse(
            public_key=os.getenv("LANGFUSE_PUBLIC_KEY"),
            secret_key=os.getenv("LANGFUSE_SECRET_KEY"),
            host=os.getenv("LANGFUSE_HOST", "https://cloud.langfuse.com"),
        )
        return _LANGFUSE_CLIENT
    except Exception:
        _LANGFUSE_INIT_FAILED = True
        return None


def build_agent_graph_meta(intent: str) -> Dict[str, Any]:
    enabled = os.getenv("POLYMATH_LANGGRAPH_ENABLED", "1") == "1"
    available = _is_module_available("langgraph")
    engine = "langgraph" if (enabled and available) else "legacy"
    return {
        "enabled": enabled,
        "available": available,
        "engine": engine,
        "nodes": ["detect_intent", f"intent:{intent}", "compose_response"],
    }


def _probe_qdrant() -> Dict[str, Any]:
    configured_url = os.getenv("QDRANT_URL", "").strip()
    if not configured_url:
        return {"configured": False, "ok": False, "message": "QDRANT_URL not set"}
    if not _is_module_available("qdrant_client"):
        return {"configured": True, "ok": False, "message": "qdrant-client not installed"}
    try:
        from qdrant_client import QdrantClient  # type: ignore

        client = QdrantClient(url=configured_url, timeout=2.0)
        collections = client.get_collections()
        names = [c.name for c in getattr(collections, "collections", [])]
        return {"configured": True, "ok": True, "collections": names[:20]}
    except Exception as e:
        return {"configured": True, "ok": False, "message": str(e)}


def _probe_milvus() -> Dict[str, Any]:
    uri = os.getenv("MILVUS_URI", "").strip()
    if not uri:
        host = os.getenv("MILVUS_HOST", "").strip()
        port = os.getenv("MILVUS_PORT", "").strip()
        if host and port:
            uri = f"http://{host}:{port}"
    if not uri:
        return {"configured": False, "ok": False, "message": "MILVUS_URI not set"}
    if not _is_module_available("pymilvus"):
        return {"configured": True, "ok": False, "message": "pymilvus not installed"}
    alias = "polymath_probe"
    try:
        from pymilvus import connections, utility  # type: ignore

        connections.connect(alias=alias, uri=uri)
        collections = utility.list_collections(using=alias)
        connections.disconnect(alias=alias)
        return {"configured": True, "ok": True, "collections": collections[:20]}
    except Exception as e:
        return {"configured": True, "ok": False, "message": str(e)}


def get_agent_stack_status(include_probes: bool = False) -> Dict[str, Any]:
    modules: List[Dict[str, Any]] = []
    missing: List[str] = []
    for row in AGENT_STACK_MODULES:
        module = row["module"]
        package = row["package"]
        available = _is_module_available(module)
        modules.append({"module": module, "package": package, "installed": available})
        if not available:
            missing.append(package)

    status: Dict[str, Any] = {
        "modules": modules,
        "missing_modules": missing,
        "install_command": (
            "pip install " + " ".join([m["package"] for m in AGENT_STACK_MODULES])
        ),
        "langgraph_enabled": os.getenv("POLYMATH_LANGGRAPH_ENABLED", "1") == "1",
        "ragas_log_enabled": os.getenv("POLYMATH_RAGAS_LOG_ENABLE", "1") == "1",
        "langfuse_configured": _langfuse_configured(),
    }
    if include_probes:
        status["vector_probe"] = {
            "qdrant": _probe_qdrant(),
            "milvus": _probe_milvus(),
        }
    return status


class AgentTraceSession:
    def __init__(self, run_id: str, command: str, mode: str):
        self.run_id = run_id
        self.command = command
        self.mode = mode
        self.created_at = datetime.now().isoformat(timespec="seconds")
        self.events: List[Dict[str, Any]] = []
        self.backend = "jsonl"
        self._langfuse_trace = None

        client = _get_langfuse_client()
        if client is not None:
            try:
                trace_id = f"pm-{run_id}"
                self._langfuse_trace = client.trace(
                    id=trace_id,
                    name="polymath.api_run",
                    input={"command": command, "mode": mode},
                )
                self.backend = "langfuse"
            except Exception:
                self._langfuse_trace = None

    def event(self, name: str, payload: Optional[Dict[str, Any]] = None) -> None:
        row = {
            "ts": datetime.now().isoformat(timespec="seconds"),
            "event": name,
            "payload": payload or {},
        }
        self.events.append(row)
        if self._langfuse_trace is not None:
            try:
                self._langfuse_trace.event(name=name, input=payload or {})
            except Exception:
                pass

    def finish(
        self,
        ok: bool,
        intent: str,
        answer_markdown: str,
        debug: Optional[Dict[str, Any]] = None,
        error: str = "",
    ) -> None:
        output_payload = {
            "ok": ok,
            "intent": intent,
            "answer_preview": (answer_markdown or "")[:1200],
            "error": error,
            "debug": debug or {},
        }

        if self._langfuse_trace is not None:
            try:
                self._langfuse_trace.update(output=output_payload)
            except Exception:
                pass

        _append_jsonl(
            TRACE_LOG_FILE,
            {
                "run_id": self.run_id,
                "created_at": self.created_at,
                "finished_at": datetime.now().isoformat(timespec="seconds"),
                "backend": self.backend,
                "mode": self.mode,
                "ok": ok,
                "intent": intent,
                "error": error,
                "events": self.events,
                "debug": debug or {},
            },
        )


def start_agent_trace(run_id: str, command: str, mode: str) -> AgentTraceSession:
    return AgentTraceSession(run_id=run_id, command=command, mode=mode)


def log_ragas_sample(
    run_id: str,
    question: str,
    answer: str,
    contexts: Optional[List[str]] = None,
    metadata: Optional[Dict[str, Any]] = None,
) -> None:
    if os.getenv("POLYMATH_RAGAS_LOG_ENABLE", "1") != "1":
        return
    row = {
        "id": run_id,
        "ts": datetime.now().isoformat(timespec="seconds"),
        "question": question,
        "answer": answer,
        "contexts": contexts or [],
        "metadata": metadata or {},
    }
    _append_jsonl(RAGAS_SAMPLE_FILE, row)
