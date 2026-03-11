from __future__ import annotations

import asyncio
import os
import json
import re
import time
import base64
import hashlib
import difflib
import gzip
import glob
import shutil
import subprocess
import tempfile
from functools import lru_cache
from copy import deepcopy
from html import unescape
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Literal, Tuple

import httpx
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from api.agent_stack import (
    build_agent_graph_meta,
    get_agent_stack_status,
    log_ragas_sample,
    start_agent_trace,
)
from polymath.data_quality_gate import (
    dqg_enabled as _dqg_enabled,
    check_news_items as _dqg_check_news_items,
    check_v34_context as _dqg_check_v34_context,
    check_text_context as _dqg_check_text_context,
    summarize_reports as _dqg_summarize_reports,
)
from polymath.ops_monitor import (
    ops_monitor_enabled as _ops_monitor_enabled,
    record_emergence_run as _ops_record_emergence_run,
    record_data_quality as _ops_record_data_quality,
)
from polymath.news_brief_style_gate import enforce_news_brief_style_gate as _enforce_news_brief_style_gate
from polymath.news_brief_quality_model import score_why_alignment as _score_why_alignment
from polymath.news_causal_tools import (
    build_causal_chain as _build_news_causal_chain,
    build_event_graph as _build_news_event_graph,
    evaluate_causal_chain as _evaluate_causal_chain,
)
from polymath.news_brief_contract import enforce_news_brief_contract as _enforce_news_brief_contract
from polymath.news_brief_generalization import (
    compact_causal_for_display as _compact_generalized_causal_for_display,
    FACT_INTERPRETIVE_TOKENS as _FACT_INTERPRETIVE_TOKENS,
    FACT_OPERATOR_TOKENS as _FACT_OPERATOR_TOKENS,
    build_causal_triplet as _build_generalized_causal_triplet,
    build_conclusion_fallback as _build_generalized_conclusion_fallback,
    build_fact_fallback as _build_generalized_fact_fallback,
    classify_event_type as _classify_generalized_event_type,
)


router = APIRouter(prefix="/api", tags=["polymathpro-api"])


# ---------------------------
# ENV
# ---------------------------
def _env_int(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, str(default)))
    except Exception:
        return default


def _env_float(name: str, default: float) -> float:
    try:
        return float(os.getenv(name, str(default)))
    except Exception:
        return float(default)


POLYMATH_LLM_MODE = os.getenv("POLYMATH_LLM_MODE", "single").lower()  # single | hybrid
LMSTUDIO_BASE_URL = os.getenv("LMSTUDIO_BASE_URL", "http://127.0.0.1:1234/v1").rstrip("/")
LMSTUDIO_ADMIN_URL = os.getenv("LMSTUDIO_ADMIN_URL", "http://127.0.0.1:1234").rstrip("/")
POLYMATH_LMSTUDIO_AUTOLOAD = os.getenv("POLYMATH_LMSTUDIO_AUTOLOAD", "0") == "1"

LMSTUDIO_BUILDER_MODEL = os.getenv("LMSTUDIO_BUILDER_MODEL", "qwen/qwen3-30b-a3b-2507")
LMSTUDIO_LEARNER_MODEL = os.getenv("LMSTUDIO_LEARNER_MODEL", LMSTUDIO_BUILDER_MODEL)
LMSTUDIO_AUDITOR_MODEL = os.getenv("LMSTUDIO_AUDITOR_MODEL", LMSTUDIO_BUILDER_MODEL)
LMSTUDIO_REASONER_MODEL = os.getenv("LMSTUDIO_REASONER_MODEL", LMSTUDIO_AUDITOR_MODEL)
LMSTUDIO_VISION_MODEL = os.getenv("LMSTUDIO_VISION_MODEL", "llava-v1.5-7b-llamafile")
POLYMATH_EMERGENCE_ALIGN_BUILDER_TO_REASONER = os.getenv("POLYMATH_EMERGENCE_ALIGN_BUILDER_TO_REASONER", "0") == "1"
POLYMATH_EMERGENCE_ALIGN_LEARNER_TO_REASONER = os.getenv("POLYMATH_EMERGENCE_ALIGN_LEARNER_TO_REASONER", "0") == "1"
POLYMATH_EMERGENCE_AUTO_ALIGN_ROLES = os.getenv("POLYMATH_EMERGENCE_AUTO_ALIGN_ROLES", "1") == "1"
POLYMATH_EMERGENCE_BUILDER_MODEL = (os.getenv("POLYMATH_EMERGENCE_BUILDER_MODEL", "") or "").strip()
POLYMATH_EMERGENCE_LEARNER_MODEL = (os.getenv("POLYMATH_EMERGENCE_LEARNER_MODEL", "") or "").strip()
POLYMATH_MULTI_MODEL_ORCHESTRATION = os.getenv("POLYMATH_MULTI_MODEL_ORCHESTRATION", "1") == "1"
POLYMATH_LEARNER_POLISH_ENABLE = os.getenv("POLYMATH_LEARNER_POLISH_ENABLE", "1") == "1"
POLYMATH_LEARNER_POLISH_TIMEOUT_SEC = max(10, _env_int("POLYMATH_LEARNER_POLISH_TIMEOUT_SEC", 45))
POLYMATH_LEARNER_POLISH_CACHE = os.getenv("POLYMATH_LEARNER_POLISH_CACHE", "1") == "1"
POLYMATH_LEARNER_POLISH_CACHE_TTL_SEC = max(60, _env_int("POLYMATH_LEARNER_POLISH_CACHE_TTL_SEC", 21600))
POLYMATH_LEARNER_POLISH_CACHE_MAX = max(32, _env_int("POLYMATH_LEARNER_POLISH_CACHE_MAX", 256))
POLYMATH_NEWS_LOCALIZE_BATCH_TIMEOUT_SEC = max(10, _env_int("POLYMATH_NEWS_LOCALIZE_BATCH_TIMEOUT_SEC", 45))
POLYMATH_NEWS_LOCALIZE_CARD_TIMEOUT_SEC = max(5, _env_int("POLYMATH_NEWS_LOCALIZE_CARD_TIMEOUT_SEC", 20))
POLYMATH_NEWS_LOCALIZE_CACHE = os.getenv("POLYMATH_NEWS_LOCALIZE_CACHE", "1") == "1"
POLYMATH_NEWS_LOCALIZE_CACHE_TTL_SEC = max(60, _env_int("POLYMATH_NEWS_LOCALIZE_CACHE_TTL_SEC", 21600))
POLYMATH_NEWS_LOCALIZE_CACHE_MAX = max(64, _env_int("POLYMATH_NEWS_LOCALIZE_CACHE_MAX", 512))
POLYMATH_NEWS_CORROBORATE_TIMEOUT_SEC = max(3, _env_int("POLYMATH_NEWS_CORROBORATE_TIMEOUT_SEC", 8))
POLYMATH_NEWS_CORROBORATE_MAX_GROUPS = max(0, _env_int("POLYMATH_NEWS_CORROBORATE_MAX_GROUPS", 6))
POLYMATH_NEWS_CORROBORATE_BUDGET_SEC = max(3, _env_int("POLYMATH_NEWS_CORROBORATE_BUDGET_SEC", 18))
POLYMATH_NEWS_CORROBORATE_CACHE = os.getenv("POLYMATH_NEWS_CORROBORATE_CACHE", "1") == "1"
POLYMATH_NEWS_CORROBORATE_CACHE_TTL_SEC = max(60, _env_int("POLYMATH_NEWS_CORROBORATE_CACHE_TTL_SEC", 21600))
POLYMATH_NEWS_CORROBORATE_CACHE_MAX = max(32, _env_int("POLYMATH_NEWS_CORROBORATE_CACHE_MAX", 256))
POLYMATH_NEWS_BRIEF_RESULT_CACHE = os.getenv("POLYMATH_NEWS_BRIEF_RESULT_CACHE", "1") == "1"
POLYMATH_NEWS_BRIEF_RESULT_CACHE_TTL_SEC = max(30, _env_int("POLYMATH_NEWS_BRIEF_RESULT_CACHE_TTL_SEC", 300))
POLYMATH_NEWS_BRIEF_RESULT_CACHE_MAX = max(8, _env_int("POLYMATH_NEWS_BRIEF_RESULT_CACHE_MAX", 64))
POLYMATH_NEWS_LOCALIZE_TOTAL_BUDGET_SEC = max(8, _env_int("POLYMATH_NEWS_LOCALIZE_TOTAL_BUDGET_SEC", 24))
POLYMATH_NEWS_BRIEF_SOFT_DEADLINE_MS = max(15000, _env_int("POLYMATH_NEWS_BRIEF_SOFT_DEADLINE_MS", 60000))
POLYMATH_NEWS_BRIEF_LOCALIZE_MIN_REMAINING_MS = max(0, _env_int("POLYMATH_NEWS_BRIEF_LOCALIZE_MIN_REMAINING_MS", 12000))
POLYMATH_NEWS_BRIEF_POLISH_MIN_REMAINING_MS = max(0, _env_int("POLYMATH_NEWS_BRIEF_POLISH_MIN_REMAINING_MS", 8000))
POLYMATH_NEWS_BRIEF_AXIS_CAP = max(1, _env_int("POLYMATH_NEWS_BRIEF_AXIS_CAP", 2))
POLYMATH_NEWS_BRIEF_TRACE_ENABLE = os.getenv("POLYMATH_NEWS_BRIEF_TRACE_ENABLE", "1") == "1"
POLYMATH_NEWS_BRIEF_STRICT_BEGINNER_TEMPLATE = os.getenv("POLYMATH_NEWS_BRIEF_STRICT_BEGINNER_TEMPLATE", "1") == "1"
POLYMATH_NEWS_BRIEF_STYLE_GATE_ENABLE = os.getenv("POLYMATH_NEWS_BRIEF_STYLE_GATE_ENABLE", "1") == "1"
POLYMATH_NEWS_BRIEF_STYLE_GATE_REQUIRE_IMPORTANT = os.getenv("POLYMATH_NEWS_BRIEF_STYLE_GATE_REQUIRE_IMPORTANT", "1") == "1"
POLYMATH_NEWS_BRIEF_STYLE_CONTRACT_PATH = (
    os.getenv("POLYMATH_NEWS_BRIEF_STYLE_CONTRACT_PATH", "") or ""
).strip()
POLYMATH_NEWS_BRIEF_CAUSAL_GATE_ENABLE = os.getenv("POLYMATH_NEWS_BRIEF_CAUSAL_GATE_ENABLE", "1") == "1"
POLYMATH_NEWS_BRIEF_CAUSAL_GATE_MIN_SCORE = float(os.getenv("POLYMATH_NEWS_BRIEF_CAUSAL_GATE_MIN_SCORE", "0.46") or 0.46)
POLYMATH_NEWS_BRIEF_CAUSAL_GATE_MODEL_PATH = (
    os.getenv("POLYMATH_NEWS_BRIEF_CAUSAL_GATE_MODEL_PATH", "backend/data/learning/news_brief/model/why_quality_linear.json") or ""
).strip()
POLYMATH_NEWS_BRIEF_CAUSAL_NLI_ENABLE = os.getenv("POLYMATH_NEWS_BRIEF_CAUSAL_NLI_ENABLE", "1") == "1"
POLYMATH_NEWS_BRIEF_CAUSAL_NLI_MIN_SCORE = float(os.getenv("POLYMATH_NEWS_BRIEF_CAUSAL_NLI_MIN_SCORE", "0.16") or 0.16)
POLYMATH_NEWS_BRIEF_CAUSAL_MACRO_OVERREACH_BLOCK = (
    os.getenv("POLYMATH_NEWS_BRIEF_CAUSAL_MACRO_OVERREACH_BLOCK", "1") == "1"
)
POLYMATH_NEWS_BRIEF_CAUSAL_TS_ENABLE = os.getenv("POLYMATH_NEWS_BRIEF_CAUSAL_TS_ENABLE", "0") == "1"
POLYMATH_NEWS_BRIEF_CORE_DOWNGRADE_MAX_SLOT_COVERAGE = max(
    0.0, min(1.0, _env_float("POLYMATH_NEWS_BRIEF_CORE_DOWNGRADE_MAX_SLOT_COVERAGE", 0.50))
)
POLYMATH_NEWS_BRIEF_CORE_DOWNGRADE_SCORE_MARGIN = max(
    0.0, min(0.3, _env_float("POLYMATH_NEWS_BRIEF_CORE_DOWNGRADE_SCORE_MARGIN", 0.00))
)
POLYMATH_NEWS_BRIEF_SHADOW_MODE = os.getenv("POLYMATH_NEWS_BRIEF_SHADOW_MODE", "1") == "1"
POLYMATH_NEWS_BRIEF_HARD_NEGATIVE_LOG = os.getenv("POLYMATH_NEWS_BRIEF_HARD_NEGATIVE_LOG", "1") == "1"
POLYMATH_NEWS_BRIEF_SHADOW_READY_MIN_ITEMS = max(1, _env_int("POLYMATH_NEWS_BRIEF_SHADOW_READY_MIN_ITEMS", 1))
POLYMATH_NEWS_BRIEF_SHADOW_READY_MAX_CAUSAL_MISMATCH = max(
    0.0, min(1.0, _env_float("POLYMATH_NEWS_BRIEF_SHADOW_READY_MAX_CAUSAL_MISMATCH", 0.30))
)
POLYMATH_NEWS_BRIEF_SHADOW_READY_MAX_MACRO_OVERINJECTION = max(
    0.0, min(1.0, _env_float("POLYMATH_NEWS_BRIEF_SHADOW_READY_MAX_MACRO_OVERINJECTION", 0.15))
)
POLYMATH_NEWS_BRIEF_SHADOW_READY_MIN_SLOT_REFERENCE_COVERAGE = max(
    0.0, min(1.0, _env_float("POLYMATH_NEWS_BRIEF_SHADOW_READY_MIN_SLOT_REFERENCE_COVERAGE", 0.65))
)
POLYMATH_NEWS_BRIEF_SHADOW_READY_MAX_ROUTE_LOW_CONFIDENCE = max(
    0.0, min(1.0, _env_float("POLYMATH_NEWS_BRIEF_SHADOW_READY_MAX_ROUTE_LOW_CONFIDENCE", 0.35))
)
POLYMATH_NEWS_BRIEF_SHADOW_AGG_WINDOW = max(4, _env_int("POLYMATH_NEWS_BRIEF_SHADOW_AGG_WINDOW", 24))
POLYMATH_NEWS_BRIEF_SHADOW_AGG_MIN_RUNS = max(3, _env_int("POLYMATH_NEWS_BRIEF_SHADOW_AGG_MIN_RUNS", 8))
POLYMATH_NEWS_BRIEF_SHADOW_CUTOVER_ENABLE = os.getenv("POLYMATH_NEWS_BRIEF_SHADOW_CUTOVER_ENABLE", "1") == "1"
POLYMATH_NEWS_BRIEF_SHADOW_CUTOVER_READY_RATIO = max(
    0.0, min(1.0, _env_float("POLYMATH_NEWS_BRIEF_SHADOW_CUTOVER_READY_RATIO", 0.75))
)
POLYMATH_NEWS_BRIEF_SHADOW_CUTOVER_WARMUP_READY_RATIO = max(
    0.0, min(1.0, _env_float("POLYMATH_NEWS_BRIEF_SHADOW_CUTOVER_WARMUP_READY_RATIO", 0.55))
)
POLYMATH_NEWS_BRIEF_SHADOW_CUTOVER_PROFILE = str(
    os.getenv("POLYMATH_NEWS_BRIEF_SHADOW_CUTOVER_PROFILE", "mild") or "mild"
).strip().lower()
POLYMATH_NEWS_BRIEF_SHADOW_CUTOVER_DELTA_CAUSAL_GATE = max(
    0.0, _env_float("POLYMATH_NEWS_BRIEF_SHADOW_CUTOVER_DELTA_CAUSAL_GATE", 0.05)
)
POLYMATH_NEWS_BRIEF_SHADOW_CUTOVER_DELTA_NLI = max(
    0.0, _env_float("POLYMATH_NEWS_BRIEF_SHADOW_CUTOVER_DELTA_NLI", 0.03)
)
STRICT_MIN_FILL_SEMANTIC_CUTOFF = 0.68
STRICT_MIN_FILL_NOISE_PRIOR_CUTOFF = 0.24
STRICT_MIN_FILL_SLOT_FILL_CUTOFF = 0.78

OLLAMA_BASE_URL = os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434").rstrip("/")
OLLAMA_REASONER_MODEL = os.getenv("OLLAMA_REASONER_MODEL", "deepseek-r1:1.5b")
OLLAMA_AUDITOR_MODEL = os.getenv("OLLAMA_AUDITOR_MODEL", OLLAMA_REASONER_MODEL)

# Provider controls: default to LM Studio (single-model auto load workflow friendly)
POLYMATH_REASONER_PROVIDER = os.getenv("POLYMATH_REASONER_PROVIDER", "lmstudio").lower()
POLYMATH_AUDITOR_PROVIDER = os.getenv("POLYMATH_AUDITOR_PROVIDER", "lmstudio").lower()
POLYMATH_LMSTUDIO_AUTO_START = os.getenv("POLYMATH_LMSTUDIO_AUTO_START", "1") == "1"
POLYMATH_LMSTUDIO_START_TIMEOUT_SEC = _env_int("POLYMATH_LMSTUDIO_START_TIMEOUT_SEC", 45)
LMSTUDIO_EXE = (os.getenv("LMSTUDIO_EXE", "") or "").strip()
LMSTUDIO_LOAD_TIMEOUT_SEC = max(30, _env_int("POLYMATH_LMSTUDIO_LOAD_TIMEOUT_SEC", 180))
LMSTUDIO_CHAT_TIMEOUT_SEC = max(20, _env_int("POLYMATH_LMSTUDIO_CHAT_TIMEOUT_SEC", 75))
LMSTUDIO_BRIDGE_CHAT_TIMEOUT_SEC = max(
    LMSTUDIO_CHAT_TIMEOUT_SEC + 15,
    _env_int("POLYMATH_LMSTUDIO_BRIDGE_CHAT_TIMEOUT_SEC", 95),
)
LMSTUDIO_FALLBACK_CHAT_TIMEOUT_SEC = max(5, _env_int("POLYMATH_LMSTUDIO_FALLBACK_CHAT_TIMEOUT_SEC", 20))
LMSTUDIO_BRIDGE_LOAD_TIMEOUT_SEC = max(
    LMSTUDIO_LOAD_TIMEOUT_SEC + 15,
    _env_int("POLYMATH_LMSTUDIO_BRIDGE_LOAD_TIMEOUT_SEC", 210),
)
LMSTUDIO_UNLOAD_TIMEOUT_SEC = max(10, _env_int("POLYMATH_LMSTUDIO_UNLOAD_TIMEOUT_SEC", 45))
POLYMATH_LMSTUDIO_UNLOAD_ON_SWITCH = os.getenv("POLYMATH_LMSTUDIO_UNLOAD_ON_SWITCH", "1") == "1"
POLYMATH_LMSTUDIO_IDLE_UNLOAD_SEC = max(0, _env_int("POLYMATH_LMSTUDIO_IDLE_UNLOAD_SEC", 0))
POLYMATH_LMSTUDIO_OOM_LOCAL_FALLBACK = os.getenv("POLYMATH_LMSTUDIO_OOM_LOCAL_FALLBACK", "1") == "1"
LMSTUDIO_OOM_FALLBACK_MODEL = (os.getenv("LMSTUDIO_OOM_FALLBACK_MODEL", "") or "").strip()
LMSTUDIO_BUILDER_FALLBACK_MODEL = (os.getenv("LMSTUDIO_BUILDER_FALLBACK_MODEL", "") or "").strip()
LMSTUDIO_LEARNER_FALLBACK_MODEL = (os.getenv("LMSTUDIO_LEARNER_FALLBACK_MODEL", "") or "").strip()
LMSTUDIO_REASONER_FALLBACK_MODEL = (os.getenv("LMSTUDIO_REASONER_FALLBACK_MODEL", "") or "").strip()
LMSTUDIO_AUDITOR_FALLBACK_MODEL = (os.getenv("LMSTUDIO_AUDITOR_FALLBACK_MODEL", "") or "").strip()
LMSTUDIO_VISION_FALLBACK_MODEL = (os.getenv("LMSTUDIO_VISION_FALLBACK_MODEL", "") or "").strip()

# Context/Map-Reduce tunables
MAP_CHUNK_SIZE = _env_int("POLYMATH_MAP_CHUNK_SIZE", 50)
MAP_CHUNK_ITEM_CHARS = _env_int("POLYMATH_MAP_CHUNK_ITEM_CHARS", 300)
MAP_REDUCE_TRIGGER_CHARS = _env_int("POLYMATH_MAP_REDUCE_TRIGGER_CHARS", 30000)
MAP_REDUCE_TARGET_CHARS = _env_int("POLYMATH_MAP_REDUCE_TARGET_CHARS", 12000)
MAP_HARD_TRUNCATE_CHARS = _env_int("POLYMATH_MAP_HARD_TRUNCATE_CHARS", 12000)
REASONER_RETRY_SUMMARY_CHARS = _env_int("POLYMATH_REASONER_RETRY_SUMMARY_CHARS", 8000)
V34_LINKED_TICKER_LIMIT = _env_int("POLYMATH_V34_LINKED_TICKER_LIMIT", 8)
V34_LINKED_QUERY_LIMIT = _env_int("POLYMATH_V34_LINKED_QUERY_LIMIT", 12)
V34_LINKED_PER_QUERY = _env_int("POLYMATH_V34_LINKED_PER_QUERY", 6)
V34_LINKED_NEWS_CAP = _env_int("POLYMATH_V34_LINKED_NEWS_CAP", 60)
V34_LINKED_MAX_MAP_CHUNKS = _env_int("POLYMATH_V34_LINKED_MAX_MAP_CHUNKS", 2)
V34_LINKED_EXTRACTIVE_MAP = os.getenv("POLYMATH_V34_LINKED_EXTRACTIVE_MAP", "1") == "1"
NEWS_STOCK_MAX_MAP_ITEMS = _env_int("POLYMATH_NEWS_STOCK_MAX_MAP_ITEMS", 84)
NEWS_STOCK_EXTRACTIVE_MAP = os.getenv("POLYMATH_NEWS_STOCK_EXTRACTIVE_MAP", "1") == "1"
EMERGENCE_NEWS_QUERY_LIMIT = max(4, _env_int("POLYMATH_EMERGENCE_NEWS_QUERY_LIMIT", 8))
EMERGENCE_NEWS_PER_QUERY = max(3, _env_int("POLYMATH_EMERGENCE_NEWS_PER_QUERY", 6))
EMERGENCE_NEWS_TARGET_ITEMS = max(24, _env_int("POLYMATH_EMERGENCE_NEWS_TARGET_ITEMS", 48))
EMERGENCE_HARVEST_TIMEOUT_MS = max(10000, _env_int("POLYMATH_EMERGENCE_HARVEST_TIMEOUT_MS", 45000))
EMERGENCE_SOFT_DEADLINE_MS = _env_int("POLYMATH_EMERGENCE_SOFT_DEADLINE_MS", 540000)
EMERGENCE_REQUEST_TIMEOUT_MS = max(60000, _env_int("POLYMATH_EMERGENCE_REQUEST_TIMEOUT_MS", 180000))
EMERGENCE_AUDIT_MIN_REMAINING_MS = _env_int("POLYMATH_EMERGENCE_AUDIT_MIN_REMAINING_MS", 70000)
EMERGENCE_SELF_REPAIR_ENABLE = os.getenv("POLYMATH_EMERGENCE_SELF_REPAIR_ENABLE", "1") == "1"
EMERGENCE_SELF_REPAIR_ROUNDS = max(0, min(2, _env_int("POLYMATH_EMERGENCE_SELF_REPAIR_ROUNDS", 1)))
REASONER_RETRY_POLICY_ENABLE = os.getenv("POLYMATH_REASONER_RETRY_POLICY_ENABLE", "1") == "1"
EMERGENCE_SELF_REPAIR_MIN_REMAINING_MS = max(
    8000, _env_int("POLYMATH_EMERGENCE_SELF_REPAIR_MIN_REMAINING_MS", 35000)
)
EMERGENCE_SERIAL_AUDIT_MIN_REMAINING_MS = max(
    EMERGENCE_AUDIT_MIN_REMAINING_MS,
    _env_int("POLYMATH_EMERGENCE_SERIAL_AUDIT_MIN_REMAINING_MS", 120000),
)
EMERGENCE_SERIAL_SELF_REPAIR_MIN_REMAINING_MS = max(
    EMERGENCE_SELF_REPAIR_MIN_REMAINING_MS,
    _env_int("POLYMATH_EMERGENCE_SERIAL_SELF_REPAIR_MIN_REMAINING_MS", 180000),
)
EMERGENCE_LEARNER_POLISH_MIN_REMAINING_MS = max(
    0, _env_int("POLYMATH_EMERGENCE_LEARNER_POLISH_MIN_REMAINING_MS", 90000)
)
EMERGENCE_SELF_REPAIR_AUDIT_MAX_CHARS = max(
    600, _env_int("POLYMATH_EMERGENCE_SELF_REPAIR_AUDIT_MAX_CHARS", 1800)
)
EMERGENCE_SELF_REPAIR_HYPOTHESIS_MAX_CHARS = max(
    1200, _env_int("POLYMATH_EMERGENCE_SELF_REPAIR_HYPOTHESIS_MAX_CHARS", 3200)
)
EMERGENCE_SELF_REPAIR_CARDS_MAX_CHARS = max(
    800, _env_int("POLYMATH_EMERGENCE_SELF_REPAIR_CARDS_MAX_CHARS", 5000)
)
REASONER_MAX_HYPOTHESES = _env_int("POLYMATH_REASONER_MAX_HYPOTHESES", 2)
REASONER_TARGET_OUTPUT_CHARS = _env_int("POLYMATH_REASONER_TARGET_OUTPUT_CHARS", 2200)
REASONER_MAX_OUTPUT_CHARS = _env_int("POLYMATH_REASONER_MAX_OUTPUT_CHARS", 3200)
REASONER_INPUT_CHAR_BUDGET = _env_int("POLYMATH_REASONER_INPUT_CHAR_BUDGET", 6200)
LEARNING_STORAGE_BUDGET_MB = _env_int("POLYMATH_LEARNING_STORAGE_BUDGET_MB", 512)
LEARNING_STORAGE_BUDGET_BYTES = max(50, LEARNING_STORAGE_BUDGET_MB) * 1024 * 1024
LEARNING_DETAILED_RETENTION_DAYS = _env_int("POLYMATH_LEARNING_DETAILED_RETENTION_DAYS", 7)
LEARNING_SUMMARY_RETENTION_DAYS = _env_int("POLYMATH_LEARNING_SUMMARY_RETENTION_DAYS", 90)
LEARNING_CHANGELOG_DEFAULT_LIMIT = _env_int("POLYMATH_LEARNING_CHANGELOG_DEFAULT_LIMIT", 10)
LEARNING_DATA_DIR = Path(__file__).resolve().parents[1] / "data" / "learning"
LEARNING_EVENTS_PATH = LEARNING_DATA_DIR / "events.jsonl"
LEARNING_WARM_SUMMARY_PATH = LEARNING_DATA_DIR / "daily_summary.json"
LEARNING_ARCHIVE_DIR = LEARNING_DATA_DIR / "archive"
NEWS_BRIEF_TRACE_PATH = LEARNING_DATA_DIR / "news_brief_trace.jsonl"
NEWS_BRIEF_TRACE_LATEST_PATH = LEARNING_DATA_DIR / "news_brief_trace_latest.json"
NEWS_BRIEF_HARD_NEGATIVE_PATH = LEARNING_DATA_DIR / "news_brief_hard_negatives.jsonl"
NEWS_BRIEF_SHADOW_METRICS_PATH = LEARNING_DATA_DIR / "news_brief_shadow_metrics.jsonl"
NEWS_BRIEF_SHADOW_REPORT_LATEST_PATH = LEARNING_DATA_DIR / "news_brief_shadow_report_latest.json"
LEARNING_COMPACT_WATERMARK_RATIO = float(os.getenv("POLYMATH_LEARNING_COMPACT_WATERMARK_RATIO", "0.85"))
LEARNING_HARD_WATERMARK_RATIO = float(os.getenv("POLYMATH_LEARNING_HARD_WATERMARK_RATIO", "0.95"))
LEARNING_MIN_KEEP_EVENTS = _env_int("POLYMATH_LEARNING_MIN_KEEP_EVENTS", 400)
DEVASSIST_DATA_DIR = Path(__file__).resolve().parents[1] / "data" / "devassist"
DEVASSIST_HISTORY_PATH = DEVASSIST_DATA_DIR / "history.jsonl"
DEVASSIST_TX_DIR = DEVASSIST_DATA_DIR / "tx"


# ---------------------------
# Schemas
# ---------------------------
class RunReq(BaseModel):
    command: str = Field(..., description="예: '오늘의 창발 투자 실행' 또는 일반 명령")
    pinned: Optional[str] = Field(None, description="Pinned Context 텍스트")
    focus: str = Field("투자/자산", description="작업 포커스")
    context_mode: Optional[Literal["auto", "news_stock", "v34_linked"]] = Field(
        "auto",
        description="창발 컨텍스트 모드(auto|news_stock|v34_linked)",
    )
    mode: Optional[Literal["single", "hybrid"]] = None


class IdeaCard(BaseModel):
    title: str
    thesis: str
    asset_class: str
    tickers: List[str] = []
    horizon: str = "1~12개월"
    triggers: List[str] = []
    risks: List[str] = []
    sizing_hint: str = "예: 총자산 대비 1~5% 범위에서 분할"
    checklist: List[str] = []


class RunResp(BaseModel):
    ok: bool
    status: Literal["pass", "fail"] = "pass"
    intent: Literal["chat", "news", "emergence", "analysis"] = "emergence"
    run_id: str
    routing: Dict[str, Any]
    answer_markdown: str
    idea_cards: List[IdeaCard] = []
    payload: Dict[str, Any] = {}
    debug: Dict[str, Any] = {}
    growth_report: Dict[str, Any] = Field(default_factory=dict)


class LearningReplayReq(BaseModel):
    query: str = Field("", description="비교할 질문(없으면 최근 질문)")


class LearningCompactReq(BaseModel):
    force: bool = False
    preview: bool = False
    keep_recent_events: Optional[int] = None


# ---------------------------
# LM Clients
# ---------------------------
_last_loaded_model: Optional[str] = None
_LMSTUDIO_ROLE_CALL_LOCK = asyncio.Lock()
_LMSTUDIO_LOAD_LOCK = asyncio.Lock()
_RESOURCE_SNAPSHOT_CACHE: Dict[str, Any] = {"ts": 0.0, "data": {}}
_V34_SYMBOL_UNIVERSE_CACHE: Dict[str, Any] = {"loaded": False, "symbols": set()}
_LMSTUDIO_LAST_USED_TS: float = 0.0
_LMSTUDIO_LAST_USED_BY_MODEL: Dict[str, float] = {}


def _local_resource_snapshot(force: bool = False) -> Dict[str, Any]:
    now = time.time()
    cached = _RESOURCE_SNAPSHOT_CACHE.get("data")
    if not force and cached and (now - float(_RESOURCE_SNAPSHOT_CACHE.get("ts") or 0.0)) < 30.0:
        return dict(cached)

    mem_total_gib = 0.0
    try:
        page_size = os.sysconf("SC_PAGE_SIZE")
        phys_pages = os.sysconf("SC_PHYS_PAGES")
        mem_total_gib = round((float(page_size) * float(phys_pages)) / (1024 ** 3), 1)
    except Exception:
        mem_total_gib = 0.0

    gpu_name = ""
    gpu_total_mib = 0
    try:
        probe = subprocess.run(
            [
                "nvidia-smi",
                "--query-gpu=name,memory.total",
                "--format=csv,noheader,nounits",
            ],
            capture_output=True,
            text=True,
            timeout=2,
            check=False,
        )
        first = (probe.stdout or "").strip().splitlines()[:1]
        if first:
            parts = [p.strip() for p in first[0].split(",")]
            if parts:
                gpu_name = parts[0]
            if len(parts) >= 2:
                gpu_total_mib = int(float(parts[1] or 0))
    except Exception:
        gpu_name = ""
        gpu_total_mib = 0

    profile = {
        "cpu_logical": int(os.cpu_count() or 0),
        "ram_total_gib": mem_total_gib,
        "gpu_name": gpu_name,
        "gpu_memory_total_mib": gpu_total_mib,
    }
    _RESOURCE_SNAPSHOT_CACHE["ts"] = now
    _RESOURCE_SNAPSHOT_CACHE["data"] = dict(profile)
    return profile


def _prefer_serial_multimodel() -> bool:
    if not POLYMATH_MULTI_MODEL_ORCHESTRATION:
        return False
    snap = _local_resource_snapshot()
    gpu_total_mib = int(snap.get("gpu_memory_total_mib") or 0)
    ram_total_gib = float(snap.get("ram_total_gib") or 0.0)
    if gpu_total_mib and gpu_total_mib <= 24576:
        return True
    if ram_total_gib and ram_total_gib <= 48.0:
        return True
    return False


def _should_use_role_split(context_mode: Optional[str] = None) -> bool:
    normalized_mode = (context_mode or "").strip().lower()
    emergence_mode = normalized_mode in {"news_stock", "v34_linked"}
    if not emergence_mode:
        return True
    if POLYMATH_MULTI_MODEL_ORCHESTRATION:
        return True
    return not (POLYMATH_EMERGENCE_ALIGN_BUILDER_TO_REASONER or POLYMATH_EMERGENCE_ALIGN_LEARNER_TO_REASONER)


def _should_auto_align_emergence_roles(context_mode: Optional[str] = None) -> bool:
    normalized_mode = (context_mode or "").strip().lower()
    emergence_mode = normalized_mode in {"news_stock", "v34_linked"}
    if not emergence_mode or not POLYMATH_EMERGENCE_AUTO_ALIGN_ROLES:
        return False
    return _prefer_serial_multimodel()


def _lmstudio_executable_candidates() -> List[str]:
    candidates: List[str] = []
    if LMSTUDIO_EXE:
        candidates.append(LMSTUDIO_EXE)
    local_appdata = os.getenv("LOCALAPPDATA", "")
    program_files = os.getenv("ProgramFiles", "")
    program_files_x86 = os.getenv("ProgramFiles(x86)", "")
    candidates.extend(
        [
            os.path.join(local_appdata, "Programs", "LM Studio", "LM Studio.exe"),
            os.path.join(program_files, "LM Studio", "LM Studio.exe"),
            os.path.join(program_files_x86, "LM Studio", "LM Studio.exe"),
        ]
    )
    candidates.extend(
        glob.glob("/mnt/c/Users/*/AppData/Local/Programs/LM Studio/LM Studio.exe")
    )
    candidates.extend(
        [
            "/mnt/c/Program Files/LM Studio/LM Studio.exe",
            "/mnt/c/Program Files (x86)/LM Studio/LM Studio.exe",
        ]
    )
    return [p for p in candidates if p]


def _wsl_to_windows_path(path: str) -> str:
    src = str(path or "").strip()
    if not src:
        return ""
    if src.startswith("/mnt/") and len(src) > 6:
        drive = src[5].upper()
        tail = src[6:].replace("/", "\\")
        return f"{drive}:{tail}"
    return src


def _can_use_windows_lmstudio_bridge() -> bool:
    if os.name == "nt":
        return False
    if not os.getenv("WSL_DISTRO_NAME"):
        return False
    cmd_exe = Path(shutil.which("cmd.exe") or "/mnt/c/Windows/system32/cmd.exe")
    if not cmd_exe.exists():
        return False
    # Permission denied 상태면 브리지 호출 자체를 건너뛴다.
    if not os.access(str(cmd_exe), os.X_OK):
        return False
    # WSL interop가 꺼져 있으면 cmd.exe/curl.exe 실행은 항상 실패한다.
    # (예: Exec format error)
    if not Path("/proc/sys/fs/binfmt_misc/WSLInterop").exists():
        return False
    return True


def _windows_lmstudio_bridge_request(
    method: str,
    url: str,
    *,
    payload: Optional[Dict[str, Any]] = None,
    timeout_sec: int = 120,
) -> Dict[str, Any]:
    if not _can_use_windows_lmstudio_bridge():
        raise RuntimeError("windows_lmstudio_bridge_unavailable")

    win_curl = shutil.which("curl.exe") or "/mnt/c/Windows/System32/curl.exe"
    if not Path(win_curl).exists():
        raise RuntimeError("windows_curl_exe_not_found")

    req_path = None
    resp_path = None
    try:
        bridge_tmp_dir = Path("/mnt/c/Polymath/runtime/lmstudio_bridge")
        bridge_tmp_dir.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8", dir=bridge_tmp_dir) as req_fp:
            req_path = req_fp.name
            if payload is not None:
                json.dump(payload, req_fp, ensure_ascii=False)
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8", dir=bridge_tmp_dir) as resp_fp:
            resp_path = resp_fp.name

        req_win = _wsl_to_windows_path(req_path)
        resp_win = _wsl_to_windows_path(resp_path)
        curl_cmd = [
            win_curl,
            "-sS",
            "-X",
            str(method or "GET").upper(),
            "--max-time",
            str(int(timeout_sec)),
            "-H",
            "Content-Type: application/json; charset=utf-8",
            "-o",
            resp_win,
            "-w",
            "%{http_code}",
            str(url or "").strip(),
        ]
        if payload is not None:
            curl_cmd.extend(["--data-binary", f"@{req_win}"])
        proc = subprocess.run(
            curl_cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            timeout=max(10, int(timeout_sec) + 10),
            check=False,
        )
        body = Path(resp_path).read_text(encoding="utf-8-sig").strip() if Path(resp_path).exists() else ""
        status_txt = str(proc.stdout or "").strip()
        try:
            status_code = int(status_txt[-3:]) if status_txt else 0
        except Exception:
            status_code = 0
        return {
            "ok": proc.returncode == 0 and status_code >= 200 and status_code < 300,
            "status_code": status_code,
            "body": body,
            "error": str(proc.stderr or "").strip(),
        }
    finally:
        for path in (req_path, resp_path):
            try:
                if path:
                    Path(path).unlink(missing_ok=True)
            except Exception:
                pass


def _launch_lmstudio_process() -> bool:
    bridge_ok = _can_use_windows_lmstudio_bridge()
    if os.name != "nt" and not bridge_ok:
        print("[LMStudio] Auto-start skipped: WSL Windows interop unavailable", flush=True)
        return False

    if os.name != "nt":
        cmd_exe_probe = shutil.which("cmd.exe") or "/mnt/c/Windows/system32/cmd.exe"
        try:
            subprocess.run(
                [cmd_exe_probe, "/d", "/c", "echo", "ok"],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=2,
                check=False,
            )
        except Exception as e:
            print(f"[LMStudio] Auto-start skipped: cmd.exe probe failed ({e})", flush=True)
            return False

    for exe in _lmstudio_executable_candidates():
        try:
            if not Path(exe).exists():
                continue
            if os.name == "nt":
                subprocess.Popen([exe], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                print(f"[LMStudio] Auto-start launched: {exe}", flush=True)
                return True
            cmd_exe = shutil.which("cmd.exe") or "/mnt/c/Windows/system32/cmd.exe"
            if not Path(cmd_exe).exists() or not os.access(cmd_exe, os.X_OK):
                continue
            win_exe = _wsl_to_windows_path(exe)
            cmd_line = f'start "" "{win_exe}"'
            subprocess.Popen(
                [cmd_exe, "/d", "/c", cmd_line],
                cwd="/mnt/c",
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            print(f"[LMStudio] Auto-start launched via WSL bridge: {win_exe}", flush=True)
            return True
        except Exception as e:
            print(f"[LMStudio] Auto-start failed for {exe}: {e}", flush=True)
            continue
    print("[LMStudio] Auto-start skipped: executable not found", flush=True)
    return False


async def _lmstudio_quick_ping() -> bool:
    url = f"{LMSTUDIO_BASE_URL}/models"
    try:
        async with httpx.AsyncClient(timeout=2.5) as client:
            r = await client.get(url)
            return r.status_code == 200
    except Exception:
        if not _can_use_windows_lmstudio_bridge():
            return False
        try:
            bridged = _windows_lmstudio_bridge_request("GET", url, timeout_sec=5)
            return int(bridged.get("status_code", 0) or 0) == 200
        except Exception:
            return False


async def _ensure_lmstudio_available() -> bool:
    if await _lmstudio_quick_ping():
        return True
    if not POLYMATH_LMSTUDIO_AUTO_START:
        return False
    if not _launch_lmstudio_process():
        return False
    t0 = time.time()
    while time.time() - t0 < POLYMATH_LMSTUDIO_START_TIMEOUT_SEC:
        if await _lmstudio_quick_ping():
            return True
        await asyncio_sleep(1.0)
    return False


def _is_lmstudio_connection_error(exc: Exception) -> bool:
    s = str(exc).lower()
    needles = [
        "all connection attempts failed",
        "connecterror",
        "connection refused",
        "failed to establish a new connection",
        "name or service not known",
        "cannot connect",
        "timed out",
    ]
    return any(k in s for k in needles)


def _is_lmstudio_resource_error(exc: Exception) -> bool:
    s = str(exc).lower()
    needles = [
        "model_load_failed",
        "insufficient system resources",
        "operation canceled",
        "windows_lmstudio_bridge_load_failed",
        "failed to load llm",
        "failed to load model",
        "out of memory",
        "cuda out of memory",
        "vram",
        "not enough memory",
        "exceeded max memory",
    ]
    return any(k in s for k in needles)


def _mark_lmstudio_model_used(model_id: str) -> None:
    global _LMSTUDIO_LAST_USED_TS
    now = time.time()
    _LMSTUDIO_LAST_USED_TS = now
    if isinstance(model_id, str) and model_id.strip():
        _LMSTUDIO_LAST_USED_BY_MODEL[model_id.strip()] = now


def _lmstudio_idle_elapsed_sec() -> float:
    if _LMSTUDIO_LAST_USED_TS <= 0:
        return float("inf")
    return max(0.0, time.time() - _LMSTUDIO_LAST_USED_TS)


async def _lmstudio_list_loaded_models() -> List[str]:
    # OpenAI-compatible models list (typically loaded model(s))
    url = f"{LMSTUDIO_BASE_URL}/models"
    try:
        async with httpx.AsyncClient(timeout=15) as client:
            r = await client.get(url)
            r.raise_for_status()
            data = r.json()
    except Exception as e:
        if not _is_lmstudio_connection_error(e) and not _can_use_windows_lmstudio_bridge():
            raise
        bridged = _windows_lmstudio_bridge_request("GET", url, timeout_sec=20)
        if not bridged.get("ok"):
            raise RuntimeError(str(bridged.get("error") or "windows_lmstudio_bridge_models_failed"))
        data = json.loads(str(bridged.get("body") or "{}"))
    ids = []
    for item in data.get("data", []) if isinstance(data, dict) else []:
        mid = item.get("id")
        if mid:
            ids.append(mid)
    return ids


async def _lmstudio_load_model(model_id: str) -> Dict[str, Any]:
    """
    LM Studio proprietary endpoint (shown in LM Studio UI):
      POST http://127.0.0.1:1234/api/v1/models/load
    """
    url = f"{LMSTUDIO_ADMIN_URL}/api/v1/models/load"
    payload = {"model": model_id}
    # Load can take time
    try:
        async with httpx.AsyncClient(timeout=float(LMSTUDIO_LOAD_TIMEOUT_SEC)) as client:
            r = await client.post(url, json=payload)
            r.raise_for_status()
            return r.json()
    except Exception as e:
        if not _is_lmstudio_connection_error(e) and not _can_use_windows_lmstudio_bridge():
            raise
        bridged = _windows_lmstudio_bridge_request(
            "POST",
            url,
            payload=payload,
            timeout_sec=LMSTUDIO_BRIDGE_LOAD_TIMEOUT_SEC,
        )
        if not bridged.get("ok"):
            detail = str(bridged.get("body") or bridged.get("error") or "windows_lmstudio_bridge_load_failed")
            raise RuntimeError(detail)
        return json.loads(str(bridged.get("body") or "{}"))


async def _lmstudio_unload_model(model_id: Optional[str] = None, unload_all: bool = False) -> bool:
    url = f"{LMSTUDIO_ADMIN_URL}/api/v1/models/unload"
    payloads: List[Dict[str, Any]] = []
    if unload_all:
        payloads.append({"all": True})
        payloads.append({})
    elif model_id:
        payloads.append({"model": model_id})
        payloads.append({"identifier": model_id})
    else:
        payloads.append({})

    for payload in payloads:
        try:
            async with httpx.AsyncClient(timeout=float(LMSTUDIO_UNLOAD_TIMEOUT_SEC)) as client:
                r = await client.post(url, json=payload)
                if r.status_code >= 200 and r.status_code < 300:
                    return True
        except Exception as e:
            if not _is_lmstudio_connection_error(e) and not _can_use_windows_lmstudio_bridge():
                continue
            try:
                bridged = _windows_lmstudio_bridge_request(
                    "POST",
                    url,
                    payload=payload,
                    timeout_sec=max(LMSTUDIO_UNLOAD_TIMEOUT_SEC + 10, LMSTUDIO_BRIDGE_LOAD_TIMEOUT_SEC),
                )
                if bridged.get("ok"):
                    return True
            except Exception:
                continue
    return False


async def _lmstudio_maybe_unload_before_switch(next_model_id: str) -> None:
    global _last_loaded_model
    prev_model = str(_last_loaded_model or "").strip()
    nxt = str(next_model_id or "").strip()
    if not POLYMATH_LMSTUDIO_UNLOAD_ON_SWITCH:
        return
    if not prev_model or not nxt or prev_model == nxt:
        return
    idle_sec = _lmstudio_idle_elapsed_sec()
    if POLYMATH_LMSTUDIO_IDLE_UNLOAD_SEC > 0 and idle_sec < float(POLYMATH_LMSTUDIO_IDLE_UNLOAD_SEC):
        return
    unloaded = await _lmstudio_unload_model(model_id=prev_model)
    if not unloaded:
        unloaded = await _lmstudio_unload_model(unload_all=True)
    if unloaded:
        _last_loaded_model = None
        print(f"[LMStudio] Unloaded previous model before switch: {prev_model}", flush=True)

async def _lmstudio_ensure_loaded(model_id: str) -> None:
    global _last_loaded_model
    if not POLYMATH_LMSTUDIO_AUTOLOAD:
        return

    async with _LMSTUDIO_LOAD_LOCK:
        if _last_loaded_model == model_id:
            return

        await _lmstudio_maybe_unload_before_switch(model_id)

        # NOTE:
        # LM Studio's `/v1/models` can include downloaded/known models, not just the
        # actively loaded model. Trusting that list caused false "already loaded"
        # decisions and the next chat call failed with `Failed to load model ...`.
        # When the target model changes, force an explicit admin load instead.
        await _lmstudio_load_model(model_id)
        _last_loaded_model = model_id

    # Give LM Studio a short settle window after the load command, especially
    # when bridged from WSL to Windows.
    await asyncio_sleep(1.2)


async def lmstudio_chat(model_id: str, messages: List[Dict[str, str]], temperature: float = 0.2, max_tokens: int = 1200) -> str:
    await _lmstudio_ensure_loaded(model_id)

    url = f"{LMSTUDIO_BASE_URL}/chat/completions"
    payload = {
        "model": model_id,
        "messages": messages,
        # "temperature": 0.7, # DeepSeek R1 often dislikes temp/top_p
        # "max_tokens": -1,   # Let it decide
        "stream": False
    }
    
    # Specific adjustments for DeepSeek/Reasoning models
    if "deepseek" not in model_id.lower() and "r1" not in model_id.lower():
        payload["temperature"] = 0.7
        payload["max_tokens"] = -1
    try:
        async with httpx.AsyncClient(timeout=float(LMSTUDIO_CHAT_TIMEOUT_SEC)) as client:
            r = await client.post(url, json=payload)
            r.raise_for_status()
            data = r.json()
    except Exception as e:
        if not _is_lmstudio_connection_error(e) and not _can_use_windows_lmstudio_bridge():
            raise
        bridged = _windows_lmstudio_bridge_request(
            "POST",
            url,
            payload=payload,
            timeout_sec=LMSTUDIO_BRIDGE_CHAT_TIMEOUT_SEC,
        )
        if not bridged.get("ok"):
            detail = str(bridged.get("body") or bridged.get("error") or "windows_lmstudio_bridge_chat_failed")
            raise RuntimeError(detail)
        data = json.loads(str(bridged.get("body") or "{}"))

    try:
        content = data["choices"][0]["message"]["content"]
        # Ensure safe printing for Windows console
        try:
            print(f"[LMStudio] Response (len={len(content)}): {content[:50]}...", flush=True)
        except Exception:
            pass
        _mark_lmstudio_model_used(model_id)
        return content
    except Exception as e:
        print(f"[LMStudio] Parse Error: {e} | Data: {str(data)[:200]}")
        return json.dumps(data, ensure_ascii=False)[:2000]


async def lmstudio_vision_chat(
    model_id: str,
    system_prompt: str,
    user_text: str,
    image_bytes: bytes,
    *,
    mime: str = "image/png",
    temperature: float = 0.2,
    max_tokens: int = 900,
) -> str:
    await _lmstudio_ensure_loaded(model_id)

    img_b64 = base64.b64encode(image_bytes).decode("ascii")
    payload = {
        "model": model_id,
        "messages": [
            {"role": "system", "content": system_prompt},
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": user_text},
                    {"type": "image_url", "image_url": {"url": f"data:{mime};base64,{img_b64}"}},
                ],
            },
        ],
        "temperature": temperature,
        "max_tokens": max_tokens,
        "stream": False,
    }
    url = f"{LMSTUDIO_BASE_URL}/chat/completions"
    try:
        async with httpx.AsyncClient(timeout=180) as client:
            r = await client.post(url, json=payload)
            r.raise_for_status()
            data = r.json()
    except Exception as e:
        if not _is_lmstudio_connection_error(e) and not _can_use_windows_lmstudio_bridge():
            raise
        bridged = _windows_lmstudio_bridge_request("POST", url, payload=payload, timeout_sec=240)
        if not bridged.get("ok"):
            detail = str(bridged.get("body") or bridged.get("error") or "windows_lmstudio_bridge_vision_failed")
            raise RuntimeError(detail)
        data = json.loads(str(bridged.get("body") or "{}"))

    try:
        content = str(data["choices"][0]["message"]["content"] or "")
        _mark_lmstudio_model_used(model_id)
        return content
    except Exception as e:
        print(f"[LMStudioVision] Parse Error: {e} | Data: {str(data)[:200]}", flush=True)
        return json.dumps(data, ensure_ascii=False)[:2000]


async def ollama_chat(model_id: str, messages: List[Dict[str, str]], temperature: float = 0.2) -> str:
    """
    Ollama: POST /api/chat
    """
    url = f"{OLLAMA_BASE_URL}/api/chat"
    payload = {
        "model": model_id,
        "messages": messages,
        "stream": False,
        "options": {"temperature": temperature},
    }
    async with httpx.AsyncClient(timeout=120) as client:
        r = await client.post(url, json=payload)
        r.raise_for_status()
        data = r.json()

    return (data.get("message") or {}).get("content", "")


async def asyncio_sleep(sec: float) -> None:
    # tiny local helper to avoid importing asyncio in some environments
    await asyncio.sleep(sec)


class _null_async_context:
    async def __aenter__(self) -> None:
        return None

    async def __aexit__(self, exc_type, exc, tb) -> bool:
        return False


# ---------------------------
# Routing
# ---------------------------
def _resolve_lmstudio_oom_fallback_model(role: str, primary_model: str) -> str:
    role_key = str(role or "").strip().lower()
    primary = str(primary_model or "").strip()
    fallback_map = {
        "builder": LMSTUDIO_BUILDER_FALLBACK_MODEL,
        "learner": LMSTUDIO_LEARNER_FALLBACK_MODEL,
        "reasoner": LMSTUDIO_REASONER_FALLBACK_MODEL,
        "auditor": LMSTUDIO_AUDITOR_FALLBACK_MODEL,
        "vision": LMSTUDIO_VISION_FALLBACK_MODEL,
    }
    candidate = str(fallback_map.get(role_key) or LMSTUDIO_OOM_FALLBACK_MODEL or "").strip()
    if not candidate or candidate == primary:
        return ""
    return candidate


def _resolve_role_plan(context_mode: Optional[str] = None) -> Dict[str, Any]:
    normalized_mode = (context_mode or "").strip().lower()
    emergence_mode = normalized_mode in {"news_stock", "v34_linked"}
    builder_model = LMSTUDIO_BUILDER_MODEL
    learner_model = LMSTUDIO_LEARNER_MODEL
    auditor_model = LMSTUDIO_AUDITOR_MODEL
    use_role_split = _should_use_role_split(context_mode=normalized_mode)
    auto_align_roles = _should_auto_align_emergence_roles(context_mode=normalized_mode)
    if emergence_mode and (auto_align_roles or not use_role_split):
        if auto_align_roles or POLYMATH_EMERGENCE_ALIGN_BUILDER_TO_REASONER:
            builder_model = POLYMATH_EMERGENCE_BUILDER_MODEL or LMSTUDIO_REASONER_MODEL
        if auto_align_roles or POLYMATH_EMERGENCE_ALIGN_LEARNER_TO_REASONER:
            learner_model = POLYMATH_EMERGENCE_LEARNER_MODEL or LMSTUDIO_REASONER_MODEL
        if auto_align_roles:
            auditor_model = LMSTUDIO_REASONER_MODEL

    reasoner_provider = "ollama" if POLYMATH_REASONER_PROVIDER == "ollama" else "lmstudio"
    auditor_provider = "ollama" if POLYMATH_AUDITOR_PROVIDER == "ollama" else "lmstudio"
    return {
        "mode": "hybrid" if POLYMATH_LLM_MODE == "hybrid" else "single",
        "builder": {"provider": "lmstudio", "model": builder_model},
        "learner": {"provider": "lmstudio", "model": learner_model},
        "reasoner": {
            "provider": reasoner_provider if POLYMATH_LLM_MODE == "hybrid" else "lmstudio",
            "model": OLLAMA_REASONER_MODEL if POLYMATH_LLM_MODE == "hybrid" and reasoner_provider == "ollama" else LMSTUDIO_REASONER_MODEL,
        },
        "auditor": {
            "provider": auditor_provider if POLYMATH_LLM_MODE == "hybrid" else "lmstudio",
            "model": OLLAMA_AUDITOR_MODEL if POLYMATH_LLM_MODE == "hybrid" and auditor_provider == "ollama" else auditor_model,
        },
        "vision": {"provider": "lmstudio", "model": LMSTUDIO_VISION_MODEL, "autoload": POLYMATH_LMSTUDIO_AUTOLOAD},
        "execution": {
            "orchestration": "serial_role_split" if _prefer_serial_multimodel() else "role_split",
            "role_split": 1 if use_role_split else 0,
            "resource_profile": _local_resource_snapshot(),
            "emergence_auto_align_roles": 1 if auto_align_roles else 0,
            "lmstudio_unload_on_switch": 1 if POLYMATH_LMSTUDIO_UNLOAD_ON_SWITCH else 0,
            "lmstudio_idle_unload_sec": POLYMATH_LMSTUDIO_IDLE_UNLOAD_SEC,
            "lmstudio_oom_local_fallback": 1 if POLYMATH_LMSTUDIO_OOM_LOCAL_FALLBACK else 0,
        },
        "self_repair": {
            "enabled": 1 if EMERGENCE_SELF_REPAIR_ENABLE else 0,
            "rounds": EMERGENCE_SELF_REPAIR_ROUNDS,
            "min_remaining_ms": EMERGENCE_SELF_REPAIR_MIN_REMAINING_MS,
        },
    }


def role_plan(context_mode: Optional[str] = None) -> Dict[str, Any]:
    """
    역할별 어떤 엔진/모델이 쓰이는지 반환 (UI inspector/debug용)
    """
    return _resolve_role_plan(context_mode=context_mode)


async def _lmstudio_chat_with_timeout(
    model_id: str,
    messages: List[Dict[str, str]],
    *,
    temperature: float,
    timeout_sec: int,
) -> str:
    return await asyncio.wait_for(
        lmstudio_chat(model_id, messages, temperature=temperature),
        timeout=float(max(5, int(timeout_sec))),
    )


async def call_role(
    role: str,
    messages: List[Dict[str, str]],
    temperature: float = 0.2,
    context_mode: Optional[str] = None,
) -> str:
    plan = role_plan(context_mode=context_mode)
    r = plan.get(role) or {}
    provider = r.get("provider")
    model = r.get("model")

    # Fail-safe: model_id typo 방지
    if isinstance(model, str) and model.endswith("32b2"):
        model = model[:-1]  # crude fix for common typo

    prov_msg = f"Calling LLM: {role} | {provider} | {model}"
    print(f"[DEBUG] {prov_msg} | input_len={sum(len(m['content']) for m in messages)}", flush=True)
    fallback_builder = _resolve_lmstudio_oom_fallback_model("builder", LMSTUDIO_BUILDER_MODEL) or LMSTUDIO_BUILDER_MODEL

    try:
        if provider == "ollama":
            return await ollama_chat(model, messages, temperature=temperature)
        if provider == "lmstudio":
            lock_ctx = _LMSTUDIO_ROLE_CALL_LOCK if _prefer_serial_multimodel() else _null_async_context()
            async with lock_ctx:
                ready = await _ensure_lmstudio_available()
                if not ready:
                    raise RuntimeError("LM Studio unavailable and auto-start failed")
                return await lmstudio_chat(model, messages, temperature=temperature)
        return await lmstudio_chat(model, messages, temperature=temperature)
    except Exception as e:
        print(f"[ERROR] LLM Call Failed: {prov_msg} :: {e}", flush=True)
        if provider == "lmstudio" and _is_lmstudio_resource_error(e):
            if POLYMATH_LMSTUDIO_OOM_LOCAL_FALLBACK:
                fallback_model = _resolve_lmstudio_oom_fallback_model(role, str(model or ""))
                if fallback_model:
                    try:
                        print(
                            f"[DEBUG] LM Studio OOM/resource fallback to local model: {fallback_model}",
                            flush=True,
                        )
                        lock_ctx = _LMSTUDIO_ROLE_CALL_LOCK if _prefer_serial_multimodel() else _null_async_context()
                        async with lock_ctx:
                            if await _ensure_lmstudio_available():
                                return await _lmstudio_chat_with_timeout(
                                    fallback_model,
                                    messages,
                                    temperature=min(temperature, 0.2),
                                    timeout_sec=LMSTUDIO_FALLBACK_CHAT_TIMEOUT_SEC,
                                )
                    except Exception as e_local:
                        print(f"[ERROR] Local OOM fallback failed: {e_local}", flush=True)
            try:
                print("[DEBUG] LM Studio load/resource failure detected. Falling back to Ollama.", flush=True)
                return await ollama_chat(OLLAMA_REASONER_MODEL, messages, temperature=min(temperature, 0.2))
            except Exception as e_ollama:
                print(f"[ERROR] Ollama fallback failed: {e_ollama}", flush=True)
        if provider == "lmstudio" and _is_lmstudio_connection_error(e):
            try:
                print("[DEBUG] Retrying after LM Studio auto-start check...", flush=True)
                if await _ensure_lmstudio_available():
                    return await _lmstudio_chat_with_timeout(
                        model,
                        messages,
                        temperature=temperature,
                        timeout_sec=LMSTUDIO_FALLBACK_CHAT_TIMEOUT_SEC,
                    )
            except Exception as e_retry:
                print(f"[ERROR] LM Studio retry failed: {e_retry}", flush=True)
        # fallback: builder로 강제
        try:
            print("[DEBUG] Attempting Fallback to Builder...", flush=True)
            if await _ensure_lmstudio_available():
                return await _lmstudio_chat_with_timeout(
                    fallback_builder,
                    messages,
                    temperature=temperature,
                    timeout_sec=LMSTUDIO_FALLBACK_CHAT_TIMEOUT_SEC,
                )
            return await _lmstudio_chat_with_timeout(
                fallback_builder,
                messages,
                temperature=temperature,
                timeout_sec=LMSTUDIO_FALLBACK_CHAT_TIMEOUT_SEC,
            )
        except Exception as e2:
            raise HTTPException(status_code=500, detail=f"LLM call failed: {role} / {provider} / {model} :: {e}")


# ---------------------------
# Core “Emergent Invest” Pipeline (MVP but usable)
# ---------------------------
SYSTEM_BASE = """너는 '뉴스 + 과거사실 + 다학문 렌즈'로 투자 아이디어를 만드는 분석가다.
출력은 과장 없이, 검증 가능한 가정/리스크/트리거를 포함해야 한다.
개별 종목/ETF 티커는 '후보'로만 제시하고, 투자 권유가 아니라 교육/연구 목적임을 명시한다.
"""

def _to_float_or_none(x: Any) -> Optional[float]:
    try:
        if x is None:
            return None
        return float(str(x).replace(",", "").strip())
    except Exception:
        return None


def _is_v34_linked_command(command: str) -> bool:
    raw = (command or "").strip().lower()
    if "v34" in raw:
        return True
    hints = ["상위 종목", "선정 종목", "v34 연동", "v34기준", "v34 기준"]
    return any(h in raw for h in hints)


def _trim_text_block(text: str, max_chars: int) -> str:
    raw = str(text or "").strip()
    if max_chars <= 0 or len(raw) <= max_chars:
        return raw
    clipped = raw[: max(0, max_chars - 20)].rstrip()
    return f"{clipped}\n...(trimmed)..."


def _extract_v34_candidate_rows(snapshot: Dict[str, Any], limit: int = 10) -> List[Dict[str, Any]]:
    if not isinstance(snapshot, dict):
        return []
    raw_rows: List[Dict[str, Any]] = []
    for key in ("candidates", "top_picks", "results"):
        val = snapshot.get(key)
        if isinstance(val, list) and val:
            raw_rows = [r for r in val if isinstance(r, dict)]
            break

    rows: List[Dict[str, Any]] = []
    for i, row in enumerate(raw_rows, start=1):
        ticker = str(row.get("ticker") or row.get("symbol") or "").strip().upper()
        if not ticker:
            continue
        rows.append(
            {
                "ticker": ticker,
                "score": _to_float_or_none(row.get("score")),
                "note": str(row.get("note") or row.get("reason") or "").strip(),
                "order": i,
            }
        )
    if not rows:
        return []

    rows.sort(
        key=lambda x: (
            0 if isinstance(x.get("score"), (int, float)) else 1,
            -(float(x.get("score")) if isinstance(x.get("score"), (int, float)) else -1e9),
            int(x.get("order", 9999)),
        )
    )
    dedup: List[Dict[str, Any]] = []
    seen = set()
    for row in rows:
        tk = row["ticker"]
        if tk in seen:
            continue
        seen.add(tk)
        dedup.append(row)
        if len(dedup) >= limit:
            break
    return dedup


def _load_latest_v34_context(limit: int = 10) -> Dict[str, Any]:
    out: Dict[str, Any] = {
        "source_file": "",
        "source_path": "",
        "records": [],
        "tickers": [],
        "candidates_count": 0,
    }

    snap: Optional[Dict[str, Any]] = None
    vault_obj = None
    try:
        from polymath.vault_db import vault as vault_obj

        snap = vault_obj.get_latest_v34_snapshot()
    except Exception:
        snap = None

    rows = _extract_v34_candidate_rows(snap or {}, limit=limit)
    if not rows:
        try:
            from polymath.research.v34_ingest import maybe_load_v34_from_disk

            run_id = datetime.now().strftime("%Y%m%d")
            disk_snap = maybe_load_v34_from_disk(run_id=run_id)
            if isinstance(disk_snap, dict):
                disk_snap.setdefault("generated_ts", datetime.now().isoformat(timespec="seconds"))
                rows = _extract_v34_candidate_rows(disk_snap, limit=limit)
                snap = disk_snap
                if rows and vault_obj and hasattr(vault_obj, "save_v34_snapshot"):
                    try:
                        vault_obj.save_v34_snapshot(
                            run_id=f"api_v34_{int(time.time())}",
                            snapshot=disk_snap,
                        )
                    except Exception:
                        pass
        except Exception:
            pass

    if isinstance(snap, dict):
        out["source_file"] = str(snap.get("source_file") or "")
        out["source_path"] = str(snap.get("source_path") or "")
        out["candidates_count"] = int(snap.get("candidates_count") or 0)
    out["records"] = rows
    out["tickers"] = [r["ticker"] for r in rows]
    if not out["candidates_count"]:
        out["candidates_count"] = len(out["tickers"])
    return out


def _load_v34_symbol_universe() -> set:
    cached_loaded = bool(_V34_SYMBOL_UNIVERSE_CACHE.get("loaded"))
    if cached_loaded:
        return set(_V34_SYMBOL_UNIVERSE_CACHE.get("symbols") or set())

    symbols: set = set()
    base = Path(__file__).resolve().parents[1] / "polymath"
    for name in ("tickers_kr_v34.csv", "tickers_us_v34.csv"):
        path = base / name
        if not path.exists():
            continue
        try:
            for raw in path.read_text(encoding="utf-8", errors="ignore").splitlines():
                line = str(raw or "").strip()
                if not line or line.startswith("#"):
                    continue
                symbols.add(line.upper())
        except Exception:
            continue

    _V34_SYMBOL_UNIVERSE_CACHE["loaded"] = True
    _V34_SYMBOL_UNIVERSE_CACHE["symbols"] = set(symbols)
    return set(symbols)


def _extract_v34_no_pick_ticker_hints(
    items: List[Dict[str, Any]],
    *,
    focus: str = "",
    limit: int = 4,
) -> Tuple[List[str], List[str]]:
    """
    When v34 has no picks, derive evidence-based ticker hints from today's news.
    - Prefer company-name matches from ticker_map hints
    - Also allow explicit symbol mentions only if they exist in v34 symbol universe
    """
    rows = [it for it in (items or []) if isinstance(it, dict)]
    if not rows or limit <= 0:
        return [], []

    resolver = None
    try:
        from polymath.research.ticker_map import resolve_ticker_candidates as _resolver

        resolver = _resolver
    except Exception:
        resolver = None

    universe = _load_v34_symbol_universe()
    blocked_short_tokens = {
        "AI",
        "ETF",
        "USD",
        "KRW",
        "FED",
        "FOMC",
        "CEO",
        "CPI",
        "PPI",
        "GDP",
        "PCE",
        "KOSPI",
        "KOSDAQ",
        "US",
        "UK",
        "EU",
    }
    stats: Dict[str, Dict[str, Any]] = {}
    max_scan = min(48, len(rows))

    def _register(ticker: str, title: str, idx: int) -> None:
        tk = str(ticker or "").strip().upper()
        if not tk:
            return
        slot = stats.get(tk)
        if slot is None:
            stats[tk] = {"count": 1, "first_idx": idx, "evidence": title[:140]}
            return
        slot["count"] = int(slot.get("count", 0) or 0) + 1
        slot["first_idx"] = min(int(slot.get("first_idx", idx) or idx), idx)
        if not slot.get("evidence") and title:
            slot["evidence"] = title[:140]

    for idx, it in enumerate(rows[:max_scan]):
        title = re.sub(r"\s+", " ", str(it.get("title") or "")).strip()
        body = re.sub(r"\s+", " ", str(it.get("summary") or it.get("content") or "")).strip()
        merged = f"{title}\n{body}\n{focus}".strip()
        if not merged:
            continue

        candidates: List[str] = []
        if resolver is not None:
            try:
                candidates.extend(resolver(merged))
            except Exception:
                pass

        # Explicit KR symbol mentions (e.g., 005930.KS)
        for tk in re.findall(r"\b\d{6}\.(?:KS|KQ)\b", merged.upper()):
            candidates.append(tk)

        # Explicit US symbol-like mentions (3~6 letters), grounded by universe membership.
        for tk in re.findall(r"\b[A-Z]{3,6}\b", merged.upper()):
            if tk in blocked_short_tokens:
                continue
            candidates.append(tk)
        for tk in re.findall(r"\b[A-Z]{1,5}\.[A-Z]\b", merged.upper()):
            candidates.append(tk)

        for tk in candidates:
            up = str(tk or "").strip().upper()
            if not up:
                continue
            if universe and up not in universe:
                continue
            _register(up, title, idx)

    if not stats:
        return [], []

    ranked = sorted(
        stats.items(),
        key=lambda kv: (-int(kv[1].get("count", 0) or 0), int(kv[1].get("first_idx", 9999) or 9999)),
    )
    selected = [tk for tk, _meta in ranked[: max(1, limit)]]
    evidence_lines = []
    for tk in selected:
        ev = str((stats.get(tk) or {}).get("evidence") or "").strip()
        if ev:
            evidence_lines.append(f"{tk}: {ev}")
    return selected, evidence_lines[: max(1, limit)]


def _build_v34_targeted_queries(tickers: List[str], focus: str) -> List[str]:
    queries: List[str] = []
    for tk in (tickers or [])[:8]:
        base = tk.split(".")[0].strip().upper()
        if not base:
            continue
        if tk.endswith(".KS") or tk.endswith(".KQ"):
            queries.extend(
                [
                    f"오늘 {base} 종목 뉴스",
                    f"오늘 {base} 실적 공시",
                ]
            )
        else:
            queries.extend(
                [
                    f"today {base} stock news",
                    f"today {base} earnings guidance",
                ]
            )
    queries.extend(
        [
            f"오늘 {focus} 주요 뉴스",
            "오늘 금리 환율 시장 뉴스",
            "오늘 미국 증시 주요 뉴스",
        ]
    )
    return _dedupe_keep_order(queries)[:24]


def _select_v34_relevant_news(items: List[Dict[str, Any]], tickers: List[str], limit: int) -> List[Dict[str, Any]]:
    """
    Prefer ticker-linked, finance-relevant, and diverse headlines so v34_linked can stay fast
    without dropping the signal quality too aggressively.
    """
    rows = [it for it in (items or []) if isinstance(it, dict)]
    if not rows or limit <= 0:
        return []
    if len(rows) <= limit:
        return rows

    ticker_bases = []
    for tk in tickers or []:
        t = str(tk or "").strip().upper()
        if not t:
            continue
        ticker_bases.append(t)
        base = t.split(".")[0].strip().upper()
        if base and base != t:
            ticker_bases.append(base)
    ticker_bases = _dedupe_keep_order([x for x in ticker_bases if x])
    finance_keywords = [
        "earnings", "guidance", "forecast", "revenue", "margin", "chip", "ai", "datacenter",
        "실적", "가이던스", "수주", "공시", "반도체", "ai", "데이터센터", "금리", "환율",
    ]

    scored: List[Dict[str, Any]] = []
    for idx, it in enumerate(rows):
        title = str(it.get("title") or "")
        body = str(it.get("content") or it.get("summary") or "")
        title_l = title.lower()
        body_l = body.lower()
        score = 0.0

        for tk in ticker_bases[:16]:
            tkl = tk.lower()
            if tkl and tkl in title_l:
                score += 8.0
            if tkl and tkl in body_l:
                score += 3.0

        for kw in finance_keywords:
            kwl = kw.lower()
            if kwl in title_l:
                score += 2.0
            elif kwl in body_l:
                score += 0.8

        if it.get("published"):
            score += 0.5
        if it.get("url"):
            score += 0.3
        if str(it.get("source") or "").strip() in {"google_news_rss", "naver_api", "guardian_api", "public_rss"}:
            score += 0.4

        scored.append({"idx": idx, "score": score, "item": it})

    scored.sort(key=lambda x: (x["score"], -x["idx"]), reverse=True)

    out: List[Dict[str, Any]] = []
    seen_story = set()
    seen_title = set()
    per_ticker_counts: Dict[str, int] = {}
    max_per_ticker = max(2, limit // 8)

    for row in scored:
        it = row["item"]
        title = str(it.get("title") or "").strip()
        if not title:
            continue
        title_key = re.sub(r"\s+", " ", title.lower())
        story_key = _story_key_from_title(title)
        if title_key in seen_title or story_key in seen_story:
            continue

        # Avoid one ticker dominating all slots.
        dominant_ticker = None
        title_l = title.lower()
        for tk in ticker_bases[:16]:
            tkl = tk.lower()
            if tkl and tkl in title_l:
                dominant_ticker = tk
                break
        if dominant_ticker:
            cur = per_ticker_counts.get(dominant_ticker, 0)
            if cur >= max_per_ticker:
                continue
            per_ticker_counts[dominant_ticker] = cur + 1

        seen_title.add(title_key)
        seen_story.add(story_key)
        out.append(it)
        if len(out) >= limit:
            break

    if len(out) < min(limit, len(rows)):
        for it in rows:
            if len(out) >= limit:
                break
            title = str(it.get("title") or "").strip()
            if not title:
                continue
            title_key = re.sub(r"\s+", " ", title.lower())
            if title_key in seen_title:
                continue
            seen_title.add(title_key)
            out.append(it)
    return out[:limit]


def _select_news_stock_relevant_news(items: List[Dict[str, Any]], focus: str, limit: int) -> List[Dict[str, Any]]:
    rows = [it for it in (items or []) if isinstance(it, dict)]
    if not rows or limit <= 0:
        return []
    if len(rows) <= limit:
        return rows

    focus_tokens = [tok.lower() for tok in _story_entity_tokens(focus, limit=4)]
    finance_keywords = [
        "증시", "주가", "금리", "환율", "달러", "유가", "원전", "방산", "반도체", "ai", "실적", "수주",
        "공급망", "관세", "무역", "통상", "인플레", "연준", "fed", "yield", "oil", "earnings",
        "guidance", "semiconductor", "stock", "market", "etf", "nuclear", "defense",
    ]
    noise_keywords = [
        "연예", "드라마", "콘서트", "album", "concert", "폭행", "절도", "도난", "체포",
        "날씨", "폭우", "폭설", "사건", "사고", "검거",
    ]

    scored: List[Dict[str, Any]] = []
    for idx, it in enumerate(rows):
        title = str(it.get("title") or "").strip()
        body = str(it.get("content") or it.get("summary") or "").strip()
        merged = f"{title} {body}".lower()
        title_l = title.lower()
        score = 0.0

        for tok in focus_tokens:
            if tok and tok in title_l:
                score += 2.0
            elif tok and tok in merged:
                score += 0.8
        for kw in finance_keywords:
            if kw in title_l:
                score += 2.4
            elif kw in merged:
                score += 0.9
        for kw in noise_keywords:
            if kw in title_l:
                score -= 4.0
            elif kw in merged:
                score -= 1.5

        if it.get("published"):
            score += 0.5
        if it.get("url"):
            score += 0.2
        if str(it.get("source") or "").strip() in {"google_news_rss", "naver_api", "guardian_api", "public_rss"}:
            score += 0.4

        scored.append({"idx": idx, "score": score, "item": it})

    scored.sort(key=lambda x: (x["score"], -x["idx"]), reverse=True)

    out: List[Dict[str, Any]] = []
    seen_story = set()
    seen_title = set()
    per_source_counts: Dict[str, int] = {}
    max_per_source = max(3, limit // 8)

    for row in scored:
        it = row["item"]
        title = str(it.get("title") or "").strip()
        if not title:
            continue
        title_key = re.sub(r"\s+", " ", title.lower())
        story_key = _story_key_from_title(title)
        if title_key in seen_title or story_key in seen_story:
            continue
        source = str(it.get("source") or "").strip().lower()
        if source:
            cur = per_source_counts.get(source, 0)
            if cur >= max_per_source:
                continue
            per_source_counts[source] = cur + 1
        seen_title.add(title_key)
        seen_story.add(story_key)
        out.append(it)
        if len(out) >= limit:
            break

    if len(out) < min(limit, len(rows)):
        for it in rows:
            if len(out) >= limit:
                break
            title = str(it.get("title") or "").strip()
            if not title:
                continue
            title_key = re.sub(r"\s+", " ", title.lower())
            if title_key in seen_title:
                continue
            seen_title.add(title_key)
            out.append(it)
    return out[:limit]


def _build_v34_extractive_context(items: List[Dict[str, Any]], tickers: List[str], max_lines: int = 24, max_chars: int = 12000) -> str:
    """
    Build a compact, source-preserving context without LLM map-reduce.
    This keeps signal density for the reasoner while avoiding long chunk summarization latency.
    """
    rows = [it for it in (items or []) if isinstance(it, dict)]
    if not rows:
        return ""

    ticker_bases: List[str] = []
    for tk in tickers or []:
        t = str(tk or "").strip().upper()
        if not t:
            continue
        ticker_bases.append(t)
        b = t.split(".")[0].strip().upper()
        if b and b != t:
            ticker_bases.append(b)
    ticker_bases = _dedupe_keep_order(ticker_bases)[:16]

    lines: List[str] = []
    seen_story = set()
    chars = 0

    for it in rows:
        title = re.sub(r"\s+", " ", str(it.get("title") or "")).strip()
        if not title:
            continue
        story_key = _story_key_from_title(title)
        if story_key in seen_story:
            continue
        seen_story.add(story_key)

        body = re.sub(r"\s+", " ", unescape(str(it.get("content") or it.get("summary") or ""))).strip()
        body = re.sub(r"<[^>]+>", " ", body)
        body = re.sub(r"\s+", " ", body).strip()
        published = _parse_published_to_kst_date(str(it.get("published") or "")) or ""
        outlet = (
            str(it.get("publisher") or "").strip()
            or str(it.get("outlet") or "").strip()
            or _extract_outlet_from_title(title)
            or _extract_outlet_from_url(str(it.get("url") or ""))
        )

        text_l = f"{title} {body}".lower()
        mentioned: List[str] = []
        for tk in ticker_bases:
            tkl = tk.lower()
            if tkl and tkl in text_l:
                mentioned.append(tk)
            if len(mentioned) >= 2:
                break
        mention_txt = f" | tickers={','.join(mentioned)}" if mentioned else ""
        snippet = body[:220] if body else ""
        line = f"- {published or 'date?'} | {outlet[:30] or 'unknown'} | {title[:180]}{mention_txt}"
        if snippet:
            line += f" | {snippet}"

        if chars + len(line) + 1 > max_chars and lines:
            break
        lines.append(line)
        chars += len(line) + 1
        if len(lines) >= max_lines:
            break

    return "\n".join(lines)


def _session_news_is_fresh(max_age_minutes: int = 120) -> bool:
    ts_raw = _SESSION_CACHE.get("last_news_ts")
    if not ts_raw:
        return False
    try:
        ts = datetime.fromisoformat(str(ts_raw))
    except Exception:
        return False
    if ts.tzinfo is None:
        now = datetime.now()
    else:
        now = datetime.now(ts.tzinfo)
    return (now - ts).total_seconds() <= max_age_minutes * 60


def _parse_idea_cards_json(raw: str) -> List[Dict[str, Any]]:
    clean_json = re.sub(r"```json|```", "", str(raw or "")).strip()
    start = clean_json.find("[")
    end = clean_json.rfind("]") + 1
    if start < 0 or end <= start:
        return []
    parsed = json.loads(clean_json[start:end])
    if not isinstance(parsed, list):
        return []
    return [card for card in parsed if isinstance(card, dict)]


def _normalize_idea_ticker_entry(value: Any) -> str:
    if isinstance(value, str):
        return str(value).strip()
    if not isinstance(value, dict):
        return str(value).strip()
    symbol = str(value.get("symbol") or "").strip()
    name = str(value.get("name") or "").strip()
    status = str(value.get("status") or "").strip()
    base = ""
    if symbol and name and symbol != name:
        base = f"{symbol} ({name})"
    else:
        base = symbol or name
    if status and base:
        return f"{base} [{status}]"
    return base


def _normalize_idea_ticker_list(values: Any) -> List[str]:
    if not isinstance(values, list):
        return []
    out: List[str] = []
    seen = set()
    for value in values:
        line = _normalize_idea_ticker_entry(value)
        if not line:
            continue
        key = line.lower()
        if key in seen:
            continue
        seen.add(key)
        out.append(line)
    return out


def _normalize_idea_text_entry(value: Any) -> str:
    if isinstance(value, str):
        return str(value).strip()
    if isinstance(value, dict):
        kind = str(
            value.get("type")
            or value.get("label")
            or value.get("kind")
            or value.get("name")
            or value.get("title")
            or ""
        ).strip()
        detail = str(
            value.get("description")
            or value.get("desc")
            or value.get("detail")
            or value.get("reason")
            or value.get("signal")
            or value.get("value")
            or ""
        ).strip()
        if kind and detail and kind != detail:
            return f"{kind}: {detail}"
        return kind or detail
    if isinstance(value, (list, tuple)):
        parts = [_normalize_idea_text_entry(x) for x in value]
        return ", ".join([part for part in parts if part])
    return str(value).strip()


def _normalize_idea_text_list(values: Any) -> List[str]:
    if not isinstance(values, list):
        return []
    out: List[str] = []
    seen = set()
    for value in values:
        line = _normalize_idea_text_entry(value)
        if not line:
            continue
        key = line.lower()
        if key in seen:
            continue
        seen.add(key)
        out.append(line)
    return out


def _sanitize_idea_title(value: Any) -> str:
    text = re.sub(r"\s+", " ", str(value or "")).strip()
    if not text:
        return ""
    text = re.sub(r"^창발적\s*투자\s*가설\s*\d+\s*:\s*", "", text, flags=re.IGNORECASE)
    text = re.sub(r"^[0-9]+\s*[\.\)]\s*", "", text)
    replacements = {
        "상황에서의": "속",
        "사이에서의": "속",
        "구조적 분열 전망": "업종 분화",
        "구조적 분화 전망": "업종 분화",
        "포지션 조정": "대응",
        "동시 압박": "압박",
    }
    for src, dst in replacements.items():
        text = text.replace(src, dst)
    text = re.sub(r"[^\w\s가-힣A-Za-z0-9/&,+\-().:%]", " ", text)
    text = re.sub(r"\s+", " ", text).strip(" -:;/,")
    return text[:42]


def _sanitize_idea_sentence(value: Any, limit: int = 240) -> str:
    text = str(value or "").strip()
    if not text:
        return ""
    text = re.sub(r"[\u0000-\u001f]+", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    text = re.sub(r"(?:\s*[|/]\s*){2,}", " / ", text)
    return text[:limit].strip()


def _idea_text_blob(card: Dict[str, Any]) -> str:
    parts: List[str] = [
        str(card.get("title") or "").strip(),
        str(card.get("thesis") or "").strip(),
    ]
    for key in ("triggers", "risks", "checklist"):
        values = card.get(key)
        if isinstance(values, list):
            parts.extend([str(x or "").strip() for x in values if str(x or "").strip()])
    return " ".join([p for p in parts if p]).strip()


def _idea_sentence_is_generic(text: str) -> bool:
    line = re.sub(r"\s+", " ", str(text or "").strip()).lower()
    if not line:
        return True
    generic_patterns = [
        "추가 확인 필요",
        "후속 확인 필요",
        "시장 반응 확인",
        "뉴스 흐름 확인",
        "변동성 주의",
        "관찰 우선",
        "리서치 우선",
        "분할 접근",
        "보수적 접근",
        "추가 검증 필요",
        "후속 기사 확인",
        "관심 필요",
    ]
    anchor_patterns = [
        "금리", "환율", "유가", "관세", "공급망", "반도체", "ai", "원전", "방산",
        "부동산", "거래량", "실적", "가이던스", "수요", "재고", "달러", "정책",
        "계약", "수주", "미사일", "공시가격", "%", "bp",
    ]
    if any(p in line for p in generic_patterns) and not any(p in line for p in anchor_patterns):
        return True
    if len(line) < 18 and not re.search(r"\d|[A-Z]{2,}", line):
        return True
    return False


def _idea_theme_label(card: Dict[str, Any]) -> str:
    blob = _idea_text_blob(card).lower()
    if any(k in blob for k in ["이란", "중동", "유가", "공습", "미사일", "달러", "제재"]):
        return "중동 리스크"
    if any(k in blob for k in ["관세", "수입", "수출", "통상", "공급망", "trade", "tariff"]):
        return "공급망·관세"
    if any(k in blob for k in ["openai", "오픈ai", "국방부", "ai 정책", "인공지능", "방산 ai"]):
        return "AI 정책"
    if any(k in blob for k in ["반도체", "semiconductor", "chip", "gpu", "hbm", "가이던스", "재고"]):
        return "반도체 업황"
    if any(k in blob for k in ["금리", "채권", "연준", "국채", "환율", "원/달러", "달러"]):
        return "금리·환율"
    if any(k in blob for k in ["부동산", "아파트", "주택", "공시가격", "보유세", "거래량"]):
        return "부동산 정책"
    return "뉴스 연동"


def _idea_anchor_label(card: Dict[str, Any]) -> str:
    tickers = card.get("tickers") if isinstance(card.get("tickers"), list) else []
    for ticker in tickers:
        label = str(ticker or "").strip()
        if label:
            return label
    title = _sanitize_idea_title(card.get("title"))
    if title:
        return title
    return _idea_theme_label(card)


def _idea_title_needs_rewrite(title: str) -> bool:
    line = re.sub(r"\s+", " ", str(title or "").strip())
    if len(line) < 8:
        return True
    lower = line.lower()
    bad_patterns = [
        "창발적 투자 가설",
        "초분산 전략",
        "하이브리드 etf 투자",
        "복구 전 관찰/대응 카드",
        "관찰/대응 카드",
        "시장 대응",
        "포지션 조정",
        "구조적 분열",
        "구조적 분화",
    ]
    return any(p in lower for p in bad_patterns)


def _build_idea_title_fallback(card: Dict[str, Any]) -> str:
    theme = _idea_theme_label(card)
    anchor = _idea_anchor_label(card)
    if anchor and anchor != theme:
        return _sanitize_idea_title(f"{theme} {anchor} 대응")
    if theme != "뉴스 연동":
        return _sanitize_idea_title(f"{theme} 점검 대응")
    return _sanitize_idea_title("뉴스 연동 관찰 아이디어")


def _first_specific_idea_line(values: List[str]) -> str:
    for raw in values:
        line = _sanitize_idea_sentence(raw, limit=160)
        if line and not _idea_sentence_is_generic(line):
            return line
    for raw in values:
        line = _sanitize_idea_sentence(raw, limit=160)
        if line:
            return line
    return ""


def _build_idea_thesis_fallback(card: Dict[str, Any]) -> str:
    anchor = _idea_anchor_label(card)
    theme = _idea_theme_label(card)
    trigger = _first_specific_idea_line(card.get("triggers") if isinstance(card.get("triggers"), list) else [])
    risk = _first_specific_idea_line(card.get("risks") if isinstance(card.get("risks"), list) else [])
    if trigger:
        line = (
            f"{anchor}는 최근 {theme} 뉴스가 실제 가격과 수급 변화로 이어지는지 확인하며 접근할 후보입니다. "
            f"특히 {trigger}가 확인될 때만 실행 강도를 높이는 보수적 접근이 맞습니다."
        )
    elif risk:
        line = (
            f"{anchor}는 최근 {theme} 뉴스와 연결되지만 아직 확정 신호가 약합니다. "
            f"따라서 {risk}가 완화되는지 확인한 뒤 단계적으로 보는 편이 낫습니다."
        )
    else:
        line = (
            f"{anchor}는 최근 {theme} 뉴스가 실제 자산 가격으로 번지는지 확인하는 관찰형 아이디어입니다. "
            "후속 발표와 시장 반응이 같이 확인될 때만 보수적으로 접근하는 편이 맞습니다."
        )
    return _sanitize_idea_sentence(line, limit=320)


def _stabilize_idea_list(values: Any, *, kind: str, anchor: str) -> List[str]:
    items = [_sanitize_idea_sentence(x, limit=140) for x in _normalize_idea_text_list(values)]
    cleaned: List[str] = []
    seen = set()
    for line in items:
        if not line:
            continue
        key = line.lower()
        if key in seen:
            continue
        seen.add(key)
        cleaned.append(line)
    if not cleaned:
        if kind == "triggers":
            cleaned = [f"{anchor} 관련 후속 발표와 거래량 반응 확인"]
        elif kind == "risks":
            cleaned = [f"{anchor} 뉴스가 실제 실적이나 정책 변화로 이어지지 않을 수 있음"]
        else:
            cleaned = [f"{anchor} 핵심 뉴스 정정 여부와 후속 발표 확인"]
    return cleaned[:4]


def _stabilize_idea_cards(idea_cards: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    fixed: List[Dict[str, Any]] = []
    seen = set()
    for raw in idea_cards:
        if not isinstance(raw, dict):
            continue
        card = dict(raw)
        card["title"] = _sanitize_idea_title(card.get("title"))
        card["thesis"] = _sanitize_idea_sentence(card.get("thesis"), limit=320)
        card["tickers"] = _normalize_idea_ticker_list(card.get("tickers", []))
        anchor = _idea_anchor_label(card)
        card["triggers"] = _stabilize_idea_list(card.get("triggers", []), kind="triggers", anchor=anchor)
        card["risks"] = _stabilize_idea_list(card.get("risks", []), kind="risks", anchor=anchor)
        card["checklist"] = _stabilize_idea_list(card.get("checklist", []), kind="checklist", anchor=anchor)
        card["sizing_hint"] = _sanitize_idea_sentence(card.get("sizing_hint"), limit=120) or "보수적으로"
        if _idea_title_needs_rewrite(card["title"]):
            card["title"] = _build_idea_title_fallback(card)
        if _idea_sentence_is_generic(card["thesis"]):
            card["thesis"] = _build_idea_thesis_fallback(card)
        asset_class = str(card.get("asset_class") or "").strip().lower()
        if asset_class in {"stock", "stocks", "equity", "etf", "etfs"} and not card["tickers"]:
            card["asset_class"] = "watchlist"
        key = (
            card.get("title", "").lower(),
            card.get("thesis", "").lower(),
            tuple(x.lower() for x in card.get("tickers", [])),
        )
        if key in seen:
            continue
        seen.add(key)
        if card.get("title") and card.get("thesis"):
            fixed.append(card)
    return fixed


def _extract_markdown_field(block: str, label: str) -> str:
    pattern = rf"-\s*\*\*{re.escape(label)}\*\*\s*:\s*(.+?)(?=\n-\s*\*\*|\n###|\n## |\Z)"
    match = re.search(pattern, block, flags=re.DOTALL)
    if not match:
        return ""
    return re.sub(r"\s+", " ", match.group(1)).strip()


def _split_idea_section_items(block: str, label: str) -> List[str]:
    pattern = rf"-\s*\*\*{re.escape(label)}\*\*\s*:\s*(.*?)(?=\n-\s*\*\*|\n###|\n## |\Z)"
    match = re.search(pattern, block, flags=re.DOTALL)
    if not match:
        return []
    raw = match.group(1)
    lines = []
    for line in raw.splitlines():
        txt = line.strip()
        if not txt:
            continue
        txt = re.sub(r"^[\-\*\u2022]+\s*", "", txt)
        txt = txt.replace("**", "")
        lines.append(re.sub(r"\s+", " ", txt).strip())
    if not lines and raw.strip():
        lines = [re.sub(r"\s+", " ", raw).strip()]
    return [line for line in lines if line]


def _parse_candidate_tickers(text: str) -> List[str]:
    if not text:
        return []
    src = re.sub(r"^종목 후보\s*:\s*", "", text).strip()
    src = src.replace("**", "")
    parts = re.split(r"[,\n]|(?:\s{2,})", src)
    out: List[str] = []
    seen = set()
    for part in parts:
        item = re.sub(r"^[\-\*\u2022]+\s*", "", part).strip()
        if not item:
            continue
        item = re.sub(r"^예:\s*", "", item)
        item = re.sub(r"티커\s*추후\s*공개.*$", "", item).strip()
        if not item:
            continue
        key = item.lower()
        if key in seen:
            continue
        seen.add(key)
        out.append(item[:60])
    return out[:6]


def _idea_cards_from_reasoner_markdown(hypotheses: str) -> List[Dict[str, Any]]:
    text = str(hypotheses or "").strip()
    if not text:
        return []
    blocks = re.split(r"(?=\*\*창발적 투자 가설\s*\d+\s*:|##\s*가설\s*\d+)", text)
    cards: List[Dict[str, Any]] = []
    for block in blocks:
        section = block.strip()
        if not section:
            continue
        heading_match = re.search(r"(?:\*\*창발적 투자 가설\s*\d+\s*:\s*(.+?)\*\*|##\s*가설\s*\d+\s*(.+)?)", section)
        if not heading_match:
            continue
        title = heading_match.group(1) or heading_match.group(2) or ""
        thesis = _extract_markdown_field(section, "Thesis")
        execution_lines = _split_idea_section_items(section, "실행안")
        risk_lines = _split_idea_section_items(section, "리스크")
        alt_lines = _split_idea_section_items(section, "대체 실행안")
        tickers = _parse_candidate_tickers(next((line for line in execution_lines if "종목 후보" in line), ""))
        triggers = [line for line in execution_lines if "트리거" in line][:2]
        invalidators = [line for line in execution_lines if "무효화" in line][:2]
        checklist = invalidators + alt_lines[:2]
        cards.append(
            {
                "title": title,
                "thesis": thesis,
                "asset_class": "stocks" if tickers else "watchlist",
                "tickers": tickers,
                "horizon": "1~3개월",
                "triggers": triggers,
                "risks": risk_lines[:3],
                "sizing_hint": "분할 접근",
                "checklist": checklist[:3],
            }
        )
    return _stabilize_idea_cards(cards)


def _idea_card_has_nested_entries(values: Any) -> bool:
    if not isinstance(values, list):
        return False
    return any(isinstance(value, (dict, list, tuple)) for value in values)


def _audit_demands_self_repair(text: Any) -> bool:
    line = str(text or "").strip().lower()
    if not line:
        return False
    structural_flags = [
        "invalid",
        "json parse",
        "schema",
        "형식 오류",
        "파싱 실패",
        "출력은 list[ideacard] json만",
    ]
    return any(token in line for token in structural_flags)


def _idea_cards_need_self_repair(
    idea_cards: List[Dict[str, Any]],
    audit_text: Any,
    *,
    builder_parse_failed: bool = False,
) -> bool:
    if builder_parse_failed or not idea_cards:
        return True
    if _audit_demands_self_repair(audit_text):
        return True
    for card in idea_cards:
        if not isinstance(card, dict):
            return True
        title = str(card.get("title") or "").strip()
        thesis = str(card.get("thesis") or "").strip()
        asset_class = str(card.get("asset_class") or "").strip().lower()
        tickers = card.get("tickers", [])
        if not title or not thesis:
            return True
        if len(title) > 42:
            return True
        if any(token in title for token in ["상황에서의", "사이에서의", "구조적", "포지션 조정"]):
            return True
        if asset_class in {"stock", "stocks", "equity", "etf", "etfs"} and not tickers:
            return True
        if (
            _idea_card_has_nested_entries(tickers)
            or _idea_card_has_nested_entries(card.get("triggers", []))
            or _idea_card_has_nested_entries(card.get("risks", []))
            or _idea_card_has_nested_entries(card.get("checklist", []))
        ):
            return True
    return False


async def run_emergent_invest(command: str, pinned: str, focus: str, context_mode: str = "auto") -> Dict[str, Any]:
    """
    1) Harvest: 뉴스 수집 (RSS + Search)
    2) Map-Reduce : 뉴스 양이 많으면 분할 요약 (Context Overflow 방지)
    3) Reasoner: 패턴/가설 생성
    4) Builder: 투자 카드(JSON) 구조화
    5) Auditor: 논리/리스크 감리
    """
    pinned = pinned or ""
    requested_mode = (context_mode or "auto").strip().lower()
    if requested_mode not in {"auto", "news_stock", "v34_linked"}:
        requested_mode = "auto"
    mode = requested_mode
    if mode == "auto":
        mode = "v34_linked" if _is_v34_linked_command(command) else "news_stock"
    role_routing = role_plan(context_mode=mode)
    auto_align_roles = bool(((role_routing.get("execution") or {}) if isinstance(role_routing, dict) else {}).get("emergence_auto_align_roles"))
    serial_resource_mode = _prefer_serial_multimodel()

    req_t0 = time.perf_counter()
    stage_timings_ms: Dict[str, int] = {}
    llm_timings_ms: Dict[str, int] = {}
    map_chunk_timings_ms: List[int] = []
    map_reduce_role = "learner"
    map_reduce_strategy = "llm_chunked"
    harvest_news_count = 0
    v34_news_selected_count = 0
    news_stock_selected_count = 0
    dqg_reports: List[Dict[str, Any]] = []

    def _elapsed_ms(t0: float) -> int:
        return int((time.perf_counter() - t0) * 1000)

    def _remaining_budget_ms() -> int:
        return max(0, EMERGENCE_SOFT_DEADLINE_MS - _elapsed_ms(req_t0))

    def _log_stage(name: str, t0: float, **meta: Any) -> None:
        ms = _elapsed_ms(t0)
        stage_timings_ms[name] = ms
        meta_txt = " ".join(f"{k}={v}" for k, v in meta.items() if v is not None)
        print(
            f"[EmergenceTiming] stage={name} ms={ms}"
            + (f" {meta_txt}" if meta_txt else ""),
            flush=True,
        )

    async def _call_invest_role(
        role: str,
        messages: List[Dict[str, str]],
        temperature: float = 0.2,
    ) -> str:
        return await call_role(role, messages, temperature=temperature, context_mode=mode)

    async def _run_harvest_with_timeout(
        harvester: Any,
        *,
        keywords: Optional[List[str]],
    ) -> Tuple[Dict[str, Any], List[Dict[str, Any]]]:
        def _harvest_sync() -> Tuple[Dict[str, Any], List[Dict[str, Any]]]:
            harvest_report = harvester.harvest(keywords=keywords)
            return harvest_report, list(harvester.news or [])

        try:
            return await asyncio.wait_for(
                asyncio.to_thread(_harvest_sync),
                timeout=EMERGENCE_HARVEST_TIMEOUT_MS / 1000.0,
            )
        except asyncio.TimeoutError:
            print(
                f"[MapReduce] Harvest timeout after {EMERGENCE_HARVEST_TIMEOUT_MS}ms"
                f" (mode={mode}, keywords={keywords or []})",
                flush=True,
            )
            return (
                {
                    "ok": False,
                    "count": 0,
                    "sources": "timeout",
                    "error": "harvest_timeout",
                    "harvest_timeout_ms": EMERGENCE_HARVEST_TIMEOUT_MS,
                },
                [],
            )

    # [NEW] 1. Harvest
    # ---------------------------------------------------------
    harvest_t0 = time.perf_counter()
    from tools.news_harvester import NewsHarvester

    report: Dict[str, Any] = {}
    news_items: List[Dict[str, Any]] = []
    news_source_mode = "unknown"
    v34_ctx: Dict[str, Any] = {"records": [], "tickers": [], "source_file": "", "candidates_count": 0}
    target_tickers: List[str] = []
    v34_no_pick_mode = False
    v34_no_pick_ticker_hints: List[str] = []
    v34_no_pick_evidence_titles: List[str] = []

    if mode == "v34_linked":
        v34_ctx = _load_latest_v34_context(limit=max(3, V34_LINKED_TICKER_LIMIT))
        if _dqg_enabled():
            try:
                dqg_reports.append(_dqg_check_v34_context(v34_ctx))
            except Exception as e:
                print(f"[DQG] v34_context check failed: {e}", flush=True)
        target_tickers = v34_ctx.get("tickers", [])
        v34_no_pick_mode = not bool(target_tickers)
        queries = _build_v34_targeted_queries(target_tickers, focus=focus)[: max(4, V34_LINKED_QUERY_LIMIT)]
        harvester = NewsHarvester(
            queries=queries,
            per_query=max(3, V34_LINKED_PER_QUERY),
            use_search_boost=False,
            use_broad_boost=False,
            use_public_rss=True,
        )
        print(
            f"[MapReduce] v34-linked harvest start: tickers={target_tickers[:8]} queries={len(queries)} per_query={max(3, V34_LINKED_PER_QUERY)} source={v34_ctx.get('source_file') or 'N/A'}",
            flush=True,
        )
        report, news_items = await _run_harvest_with_timeout(
            harvester,
            keywords=[focus] + target_tickers[:4],
        )
        news_source_mode = "v34_targeted_harvest"
        if not news_items and _session_news_is_fresh(max_age_minutes=180):
            news_items = list(_SESSION_CACHE.get("last_news_items", []) or [])
            news_source_mode = "session_cache_fallback"
        # v34 연동 모드는 종목 중심으로 제한해 속도/품질 균형 유지
        news_items = news_items[: max(20, V34_LINKED_NEWS_CAP)]
    else:
        news_queries = _compact_news_brief_queries(command, _build_default_news_queries(command))[:EMERGENCE_NEWS_QUERY_LIMIT]
        harvester = NewsHarvester(
            queries=news_queries,
            per_query=EMERGENCE_NEWS_PER_QUERY,
            use_search_boost=False,
            use_broad_boost=False,
            use_public_rss=True,
            target_item_count=EMERGENCE_NEWS_TARGET_ITEMS,
        )
        print(
            f"[MapReduce] Harvesting compact news for '{focus}'..."
            f" queries={len(news_queries)} per_query={EMERGENCE_NEWS_PER_QUERY}"
            f" target={EMERGENCE_NEWS_TARGET_ITEMS}",
            flush=True,
        )
        report, news_items = await _run_harvest_with_timeout(harvester, keywords=None)
        news_source_mode = "broad_harvest"
        if not news_items and _session_news_is_fresh(max_age_minutes=120) and _SESSION_CACHE.get("last_news_items"):
            news_items = list(_SESSION_CACHE.get("last_news_items", []) or [])
            report = {"ok": True, "count": len(news_items), "sources": "session_cache_fallback"}
            news_source_mode = "session_cache_fallback"
            print(f"[MapReduce] Using session news cache fallback: {len(news_items)} items", flush=True)

    total_news = len(news_items)
    harvest_news_count = total_news
    print(f"[MapReduce] Total News Harvested: {total_news} (mode={mode}, source={news_source_mode})", flush=True)
    if _dqg_enabled():
        try:
            dqg_news = _dqg_check_news_items(news_items, scope=f"emergence.news_items.{mode}")
            dqg_reports.append(dqg_news)
            if _ops_monitor_enabled():
                _ops_record_data_quality("emergence_news_harvest", dqg_news, meta={"mode": mode, "source": news_source_mode})
        except Exception as e:
            print(f"[DQG] news_items check failed: {e}", flush=True)
    if news_items:
        _SESSION_CACHE["last_news_items"] = news_items[:200]
        _SESSION_CACHE["last_news_ts"] = datetime.now().isoformat(timespec="seconds")
    _log_stage(
        "harvest",
        harvest_t0,
        mode=mode,
        news_count=total_news,
        source=news_source_mode,
        v34_tickers=len(v34_ctx.get("tickers", [])),
    )

    # [NEW] 2. Map-Reduce (Sequential Chunk Processing)
    # ---------------------------------------------------------
    map_reduce_t0 = time.perf_counter()
    CHUNK_SIZE = max(20, MAP_CHUNK_SIZE // 2) if mode == "v34_linked" else MAP_CHUNK_SIZE
    if mode == "v34_linked":
        max_map_items = max(CHUNK_SIZE, CHUNK_SIZE * max(1, V34_LINKED_MAX_MAP_CHUNKS))
        if total_news > max_map_items:
            before = total_news
            news_items = _select_v34_relevant_news(news_items, target_tickers, limit=max_map_items)
            total_news = len(news_items)
            v34_news_selected_count = total_news
            print(
                f"[MapReduce] v34-linked relevance selection: {before} -> {total_news} items (max_chunks={max(1, V34_LINKED_MAX_MAP_CHUNKS)})",
                flush=True,
            )
        else:
            v34_news_selected_count = total_news
    elif mode == "news_stock":
        max_map_items = max(24, NEWS_STOCK_MAX_MAP_ITEMS)
        if total_news > max_map_items:
            before = total_news
            news_items = _select_news_stock_relevant_news(news_items, focus=focus, limit=max_map_items)
            total_news = len(news_items)
            news_stock_selected_count = total_news
            print(
                f"[MapReduce] news_stock relevance selection: {before} -> {total_news} items",
                flush=True,
            )
        else:
            news_stock_selected_count = total_news
    if v34_no_pick_mode:
        v34_no_pick_ticker_hints, v34_no_pick_evidence_titles = _extract_v34_no_pick_ticker_hints(
            news_items,
            focus=focus,
            limit=4,
        )
    consolidated_context = ""
    if mode == "v34_linked" and V34_LINKED_EXTRACTIVE_MAP:
        map_reduce_strategy = "v34_extractive"
    elif mode == "news_stock" and NEWS_STOCK_EXTRACTIVE_MAP:
        map_reduce_strategy = "news_stock_extractive"

    # 뉴스가 너무 많으면 분할 처리
    if map_reduce_strategy in {"v34_extractive", "news_stock_extractive"}:
        consolidated_context = _build_v34_extractive_context(
            news_items,
            target_tickers if mode == "v34_linked" else [],
            max_lines=max(16, min(28, total_news)),
            max_chars=min(MAP_HARD_TRUNCATE_CHARS, 12000),
        )
        print(
            f"[MapReduce] extractive context built: mode={mode} items={total_news} chars={len(consolidated_context)}",
            flush=True,
        )
    elif total_news > CHUNK_SIZE:
        chunks = [news_items[i:i + CHUNK_SIZE] for i in range(0, total_news, CHUNK_SIZE)]
        print(f"[MapReduce] Split into {len(chunks)} chunks for sequential processing.", flush=True)
        
        summaries = []
        for idx, chunk in enumerate(chunks):
            print(f"[MapReduce] Processing Chunk {idx+1}/{len(chunks)} ({len(chunk)} items)...", flush=True)
            chunk_t0 = time.perf_counter()
            
            # 미니 요약 프롬프트
            chunk_text = "\n".join(
                [
                    f"- {n.get('title','')} ({(n.get('content') or n.get('summary') or '')[:MAP_CHUNK_ITEM_CHARS]}...)"
                    for n in chunk
                ]
            )
            map_prompt = (
                f"다음은 '{focus}' 관련 뉴스 {len(chunk)}개이다. "
                "이 중에서 '미래 투자 기회'나 '시장 변화'와 관련된 핵심 신호(Signal)만 3문장으로 요약해라.\n\n"
                f"{chunk_text}\n\n"
                "요약:"
            )
            
            # Builder 모델(빠름)을 사용하여 요약
            try:
                # 간단한 호출은 call_role 대신 builder 직접 호출 추천 (가볍게)
                llm_t0 = time.perf_counter()
                summ = await _call_invest_role(map_reduce_role, [{"role": "user", "content": map_prompt}], temperature=0.3)
                llm_timings_ms[f"map_chunk_{idx+1}_{map_reduce_role}"] = _elapsed_ms(llm_t0)
                summaries.append(f"[Group {idx+1} Summary]\n{summ}")
            except Exception as e:
                print(f"[MapReduce] Chunk {idx+1} Failed: {e}", flush=True)
            finally:
                map_chunk_timings_ms.append(_elapsed_ms(chunk_t0))
                
        consolidated_context = "\n".join(summaries)
        print(f"[MapReduce] Phase 1 Completed. Length: {len(consolidated_context)} chars", flush=True)

        # [NEW] Phase 2: Adaptive Reduce
        # Strategy: Optimistically try to use the full context associated with the user's hardware.
        # If the model rejects it (400 Bad Request), falling back to high-compression mode.
        
        # Only Pre-emptively reduce if it's large (> 12000 chars) to prevent overflow
        if len(consolidated_context) > MAP_REDUCE_TRIGGER_CHARS:
             print(
                 f"[MapReduce] Context large ({len(consolidated_context)} > {MAP_REDUCE_TRIGGER_CHARS}). Adaptive compression triggered.",
                 flush=True,
             )
             
             reduce_prompt = (
                f"다음은 '{focus}' 관련 뉴스들의 1차 요약본이다 ({len(consolidated_context)}자). "
                f"이를 바탕으로 중복을 제거하고, '투자 관점'에서 가장 중요한 핵심 신호와 흐름을 **{MAP_REDUCE_TARGET_CHARS}자 이내**의 'Executive Brief' 형태로 재작성하라.\n"
                f"{consolidated_context}\n\n"
                f"Executive Brief ({MAP_REDUCE_TARGET_CHARS}자 이내):"
            )
             try:
                llm_t0 = time.perf_counter()
                phase2_summary = await _call_invest_role(map_reduce_role, [{"role": "user", "content": reduce_prompt}], temperature=0.2)
                llm_timings_ms[f"map_reduce_compression_{map_reduce_role}"] = _elapsed_ms(llm_t0)
                consolidated_context = f"[Phase 2 Summary]\n{phase2_summary}"
                print(f"[MapReduce] Compression Complete. New Length: {len(consolidated_context)}", flush=True)
             except Exception as e:
                print(f"[MapReduce] Compression Failed: {e}. Truncating to safe limit.", flush=True)
                consolidated_context = consolidated_context[:MAP_HARD_TRUNCATE_CHARS] + "\n...(Truncated due to overflow)..."

    else:
        # 뉴스 양이 적으면 그냥 다 넣음
        consolidated_context = "\n".join([f"- {n.get('title','')}: {n.get('summary','')}" for n in news_items])
    _log_stage(
        "map_reduce",
        map_reduce_t0,
        chunk_size=CHUNK_SIZE,
        chunk_count=len(map_chunk_timings_ms) if map_chunk_timings_ms else 1,
        context_chars=len(consolidated_context),
        role=map_reduce_role,
        strategy=map_reduce_strategy,
    )
    if _dqg_enabled():
        try:
            dqg_ctx = _dqg_check_text_context(consolidated_context, scope=f"emergence.context.{mode}")
            dqg_reports.append(dqg_ctx)
        except Exception as e:
            print(f"[DQG] context check failed: {e}", flush=True)

    if mode == "v34_linked":
        v34_lines = []
        for i, rec in enumerate(v34_ctx.get("records", []), start=1):
            score = rec.get("score")
            score_txt = f", score={score:.2f}" if isinstance(score, (int, float)) else ""
            note = re.sub(r"\s+", " ", str(rec.get("note") or "")).strip()[:120]
            note_txt = f" | note={note}" if note else ""
            v34_lines.append(f"{i}. {rec.get('ticker', 'N/A')}{score_txt}{note_txt}")
        if not v34_lines:
            v34_lines = ["1. (v34 후보를 찾지 못함: 종목 단정 금지, 보수적 제안 유지)"]
            if v34_no_pick_ticker_hints:
                v34_lines.append(
                    f"2. (뉴스 근거 기반 대체 관찰 후보: {', '.join(v34_no_pick_ticker_hints[:4])})"
                )
        v34_block = (
            "[V34 선정 종목]\n"
            f"- source_file: {v34_ctx.get('source_file') or 'unknown'}\n"
            f"- candidates_count: {v34_ctx.get('candidates_count', 0)}\n"
            + "\n".join(f"- {line}" for line in v34_lines)
        )
        if v34_no_pick_evidence_titles:
            ev_lines = "\n".join(f"  - {line}" for line in v34_no_pick_evidence_titles[:3])
            v34_block += f"\n- no_pick_news_evidence:\n{ev_lines}"
        consolidated_context = (
            f"{v34_block}\n\n[관련 뉴스 요약]\n{consolidated_context}"
            if consolidated_context
            else v34_block
        )

    # [NEW] 3. Reasoner (Main Pipeline)
    # ---------------------------------------------------------
    smart_ctx = _load_smart_lens_context()
    if mode == "v34_linked":
        lens_limit, mem_limit, outcome_limit, anchor_limit = 4, 6, 4, 6
    elif mode == "news_stock":
        lens_limit, mem_limit, outcome_limit, anchor_limit = 4, 5, 4, 6
    else:
        lens_limit, mem_limit, outcome_limit, anchor_limit = 6, 8, 6, 10
    lens_json = json.dumps(smart_ctx.get("lens_snippets", [])[:lens_limit], ensure_ascii=False)
    mem_json = json.dumps(smart_ctx.get("memory_facts", [])[:mem_limit], ensure_ascii=False)
    outcome_json = json.dumps(smart_ctx.get("past_outcomes", [])[:outcome_limit], ensure_ascii=False)
    news_anchor_json = json.dumps(smart_ctx.get("past_news_titles", [])[:anchor_limit], ensure_ascii=False)

    system_prompt = (
        SYSTEM_BASE
        + f"\n\n[Focus Area]: {focus}\n[Pinned Context]: {pinned}\n[Execution Mode]: {mode}"
        + "\n[중요 규칙]"
        + "\n- 스마트렌즈/과거팩트와 현재 뉴스를 연결해 현실적인 실행안을 제시한다."
        + "\n- 주식/ETF 등 투자로 연결 가능하면 우선 제시하고, 불가능하면 비투자 실행안을 구체적으로 제시한다."
        + ("\n- v34_linked 모드에서는 v34 선정 종목을 우선 축으로 사용하고, 후보 외 신규 티커는 근거가 충분할 때만 제한적으로 제시한다." if mode == "v34_linked" else "\n- news_stock 모드에서는 최근 뉴스와 뉴스-종목 연결 흐름을 우선 반영한다.")
        + "\n- 근거가 부족한 주장은 만들지 않는다."
    )
    context_header = "v34 선정 종목 + 관련 뉴스/보고서 요약" if mode == "v34_linked" else "최근 수집된 뉴스/보고서의 핵심 요약"
    def _build_reasoner_user_prompt(
        *,
        context_text: str,
        lens_text: str,
        mem_text: str,
        outcome_text: str,
        anchor_text: str,
    ) -> str:
        return (
        f"명령: {command}\n\n"
        f"다음은 {context_header}이다:\n"
        "--------------------------------------------------\n"
        f"{context_text}\n"
        "--------------------------------------------------\n\n"
        "스마트렌즈 스니펫(학문/프레임):\n"
        f"{lens_text}\n\n"
        "저장된 메모리 팩트:\n"
        f"{mem_text}\n\n"
        "과거 결과/사례:\n"
        f"{outcome_text}\n\n"
        "과거 뉴스 앵커:\n"
        f"{anchor_text}\n\n"
        "위 정보를 바탕으로, 서로 다른 사건들을 연결(Connect the dots)하여\n"
        f"남들이 보지 못한 '창발적 투자 가설' 1~{max(1, REASONER_MAX_HYPOTHESES)}가지를 제시하라.\n"
        f"응답은 군더더기 없이 **핵심만** 작성하고, 전체 길이는 가능하면 {REASONER_TARGET_OUTPUT_CHARS}자 내외 (최대 {REASONER_MAX_OUTPUT_CHARS}자)를 지켜라.\n"
        "각 가설은 반드시 다음을 포함한다:\n"
        "1) 가설(Thesis)\n"
        "2) 과거 유사사례 연결점(없으면 없음 명시)\n"
        "3) 구체 실행(종목/ETF 후보, 진입 트리거, 무효화 조건, 리스크)\n"
        "4) 주식 연결이 약하면 대체 실행안(운영/리서치/리스크관리)\n"
        "근거가 빈약하면 아이디어를 폐기한다고 명시할 것.\n\n"
        "출력 형식(필수, 마크다운):\n"
        "## 가설 1\n"
        "- Thesis:\n"
        "- 연결 근거(현재뉴스+과거사례):\n"
        "- 실행안(종목/ETF·트리거·무효화):\n"
        "- 리스크:\n"
        "- 대체 실행안:\n"
        "- 확신도(High/Med/Low):\n"
        "## 가설 2 (없으면 생략)"
        )

    user_prompt = _build_reasoner_user_prompt(
        context_text=consolidated_context,
        lens_text=lens_json,
        mem_text=mem_json,
        outcome_text=outcome_json,
        anchor_text=news_anchor_json,
    )

    if len(system_prompt) + len(user_prompt) > REASONER_INPUT_CHAR_BUDGET:
        trimmed_context = _trim_text_block(consolidated_context, 3200 if mode == "news_stock" else 3800)
        trimmed_lens = _trim_text_block(lens_json, 600 if mode == "news_stock" else 900)
        trimmed_mem = _trim_text_block(mem_json, 600 if mode == "news_stock" else 900)
        trimmed_outcomes = "[]" if mode == "news_stock" else _trim_text_block(outcome_json, 500)
        trimmed_anchors = "[]" if mode == "news_stock" else _trim_text_block(news_anchor_json, 500)
        user_prompt = _build_reasoner_user_prompt(
            context_text=trimmed_context,
            lens_text=trimmed_lens,
            mem_text=trimmed_mem,
            outcome_text=trimmed_outcomes,
            anchor_text=trimmed_anchors,
        )

    def _fallback_hypotheses_from_context(err: str) -> str:
        top_news = []
        for n in (news_items or [])[:5]:
            if not isinstance(n, dict):
                continue
            title = re.sub(r"\s+", " ", str(n.get("title") or "")).strip()
            if title:
                top_news.append(title[:140])
        top_tickers = [str(x).strip() for x in (v34_ctx.get("tickers", []) or []) if str(x).strip()][:5]
        if not top_tickers and v34_no_pick_mode:
            top_tickers = [str(x).strip() for x in (v34_no_pick_ticker_hints or []) if str(x).strip()][:5]
        mode_line = "v34_linked" if mode == "v34_linked" else "news_stock"
        lines = [
            "## 가설 1",
            "- Thesis: 로컬 LLM(reasoner) 호출 실패로 인해 정교한 연결 추론 대신, 관측된 뉴스/후보 종목 기반의 보수적 대응 가설을 반환한다.",
            f"- 연결 근거(현재뉴스+과거사례): 모드={mode_line}, 최근 수집 뉴스 {total_news}건, 세션/수집 컨텍스트는 확보됨.",
            "- 실행안(종목/ETF·트리거·무효화):",
        ]
        if top_tickers:
            src = "v34 선정" if v34_ctx.get("tickers") else "뉴스 근거"
            lines.append(f"  - 우선 관찰 후보({src}): {', '.join(top_tickers)}")
            lines.append("  - 트리거: 관련 뉴스 후속 확인 + 거래량/추세 확인 후 단계적 검토")
            lines.append("  - 무효화: 뉴스 정정/반박, 변동성 급등, 데이터 품질 경고 증가")
        else:
            lines.append("  - 우선 실행: 신규 진입보다 감시/리서치 우선, 핵심 뉴스 확인 후 재실행")
            lines.append("  - 트리거: 주제별 뉴스 재수집 + reasoner 복구 후 재분석")
            lines.append("  - 무효화: 핵심 뉴스 근거 부족 또는 상충 근거 증가")
        lines.append("- 리스크: 추론 엔진 실패로 관계 해석이 축약되었고 아이디어 품질이 낮아질 수 있음.")
        lines.append("- 대체 실행안: L2 LM Studio 상태 점검/모델 로드 시도 후 동일 명령 재실행.")
        lines.append("- 확신도(High/Med/Low): Low")
        if top_news:
            lines.append("")
            lines.append("### 관측된 핵심 뉴스(참고)")
            for t in top_news[:4]:
                lines.append(f"- {t}")
        if v34_no_pick_evidence_titles:
            lines.append("")
            lines.append("### 종목 연결 근거(요약)")
            for row in v34_no_pick_evidence_titles[:3]:
                lines.append(f"- {row}")
        lines.append("")
        lines.append(f"### 시스템 상태\n- reasoner 오류: {err[:240]}")
        return "\n".join(lines)

    def _fallback_idea_cards_from_context(reason: str) -> List[Dict[str, Any]]:
        top_tickers = [str(x).strip() for x in (v34_ctx.get("tickers", []) or []) if str(x).strip()][:4]
        if not top_tickers and v34_no_pick_mode:
            top_tickers = [str(x).strip() for x in (v34_no_pick_ticker_hints or []) if str(x).strip()][:4]
        top_news = []
        for n in (news_items or [])[:3]:
            if not isinstance(n, dict):
                continue
            title = re.sub(r"\s+", " ", str(n.get("title") or "")).strip()
            if title:
                top_news.append(title[:120])
        thesis_parts = []
        if top_news:
            thesis_parts.append(" | ".join(top_news[:2]))
        if v34_no_pick_evidence_titles:
            thesis_parts.append(" / ".join(v34_no_pick_evidence_titles[:2]))
        thesis_parts.append("로컬 추론 엔진 실패로 보수적 관찰 카드로 대체")
        card = {
            "title": "v34 미선정 대체 관찰 카드" if v34_no_pick_mode else "복구 전 관찰/대응 카드",
            "thesis": ". ".join([p for p in thesis_parts if p])[:500],
            "asset_class": "equity_watch" if top_tickers else "multi_asset",
            "tickers": top_tickers,
            "horizon": "1~7일",
            "triggers": [
                "LM Studio reasoner 복구 후 동일 명령 재실행",
                "핵심 뉴스 후속 기사/수치 확인",
            ],
            "risks": [
                "reasoner 추론 부재로 인과 연결 품질 저하",
                "실행 전 추가 검증 필요",
            ],
            "sizing_hint": "관찰 우선 (신규 진입 보류 또는 소액 테스트)",
            "checklist": [
                "L2 LM Studio 상태 점검",
                "L2 설정 모델 로드 시도",
                f"오류 원인 기록: {reason[:120]}",
            ],
        }
        return [card]

    hypotheses = ""
    reasoner_degraded = False
    reasoner_fallback_mode = ""
    reasoner_error = ""
    reasoner_retry_policy_attempted = 0
    reasoner_retry_policy_succeeded = 0
    reasoner_retry_policy_mode = ""
    reasoner_retry_policy_error = ""
    builder_degraded = False
    builder_error = ""
    builder_fallback_mode = ""
    builder_parse_failed = False
    builder_parse_recovered = False
    self_repair_attempted = 0
    self_repair_applied = 0
    self_repair_rounds_done = 0
    self_repair_error = ""
    self_repair_skipped_reason = ""
    reasoner_t0 = time.perf_counter()
    try:
        # First Attempt: Full Context
        print(f"[Reasoner] Attempting with context length: {len(consolidated_context)} chars...", flush=True)
        llm_t0 = time.perf_counter()
        hypotheses = await _call_invest_role("reasoner", [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt}
        ], temperature=0.7)
        llm_timings_ms["reasoner"] = _elapsed_ms(llm_t0)
    
    except Exception as e:
        err_msg = str(e)
        if "400" in err_msg or "context_length_exceeded" in err_msg.lower() or "too long" in err_msg.lower():
            print(f"[Reasoner] Context Overflow Detected ({len(consolidated_context)} chars). Triggering Fallback Compression...", flush=True)
            
            # Emergency Compression (Phase 2 Reduce logic on-demand)
            reduce_prompt = (
                f"시스템 알림: 입력이 너무 길어 처리에 실패했다. 다음 내용을 {REASONER_RETRY_SUMMARY_CHARS}자 이내로 핵심만 요약하라.\n\n"
                f"{consolidated_context}\n\n"
                "Summary:"
            )
            try:
                llm_t0 = time.perf_counter()
                compressed = await _call_invest_role(map_reduce_role, [{"role": "user", "content": reduce_prompt}], temperature=0.1)
                llm_timings_ms[f"reasoner_retry_compress_{map_reduce_role}"] = _elapsed_ms(llm_t0)
                consolidated_context = f"[Compressed Context]\n{compressed}"
                
                # Update prompts with compressed context
                user_prompt_retry = (
                    f"명령: {command}\n\n"
                    f"다음은 (압축된) 뉴스 요약이다:\n"
                    f"{consolidated_context}\n\n"
                    f"위 정보를 바탕으로 '창발적 투자 가설' 1~{max(1, REASONER_MAX_HYPOTHESES)}가지를 제시하라.\n"
                    f"전체 길이는 가능하면 {REASONER_TARGET_OUTPUT_CHARS}자 내외 (최대 {REASONER_MAX_OUTPUT_CHARS}자)로 유지하라.\n"
                    "각 가설은 Thesis / 연결 근거 / 실행안(종목·트리거·무효화) / 리스크 / 대체 실행안 / 확신도를 포함하라."
                )
                
                print(f"[Reasoner] Retrying with compressed context ({len(consolidated_context)} chars)...", flush=True)
                llm_t0 = time.perf_counter()
                hypotheses = await _call_invest_role("reasoner", [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt_retry}
                ], temperature=0.7)
                llm_timings_ms["reasoner_retry"] = _elapsed_ms(llm_t0)
                
            except Exception as e2:
                 print(f"[Reasoner] Retry Failed: {e2}", flush=True)
                 reasoner_degraded = True
                 reasoner_fallback_mode = "context_overflow_retry_failed"
                 reasoner_error = f"{type(e2).__name__}: {e2}"
                 hypotheses = _fallback_hypotheses_from_context(reasoner_error)
        else:
            # Other errors
            base_err = f"{type(e).__name__}: {e}"
            remaining_ms = _remaining_budget_ms()
            should_retry_once = REASONER_RETRY_POLICY_ENABLE and (remaining_ms >= 20000)
            if should_retry_once:
                reasoner_retry_policy_attempted = 1
                reasoner_retry_policy_mode = "light_retry_truncated_context"
                try:
                    retry_ctx = consolidated_context[: max(2000, min(len(consolidated_context), REASONER_RETRY_SUMMARY_CHARS))]
                    if len(retry_ctx) < len(consolidated_context):
                        retry_ctx += "\n...(retry context truncated)..."
                    user_prompt_light_retry = (
                        f"명령: {command}\n\n"
                        "다음은 요약/컨텍스트(재시도용 경량본)이다:\n"
                        f"{retry_ctx}\n\n"
                        "위 정보를 바탕으로 창발적 투자 가설 1~2개를 간결하게 제시하라.\n"
                        "각 가설은 Thesis / 연결근거 / 실행안(종목·트리거·무효화) / 리스크 / 확신도를 포함하라.\n"
                        "응답은 마크다운으로 출력하라."
                    )
                    print(
                        f"[Reasoner] Retry policy attempt (remaining_ms={remaining_ms}, ctx={len(retry_ctx)}) after error: {base_err}",
                        flush=True,
                    )
                    await asyncio_sleep(0.8)
                    llm_t0 = time.perf_counter()
                    hypotheses = await _call_invest_role(
                        "reasoner",
                        [
                            {"role": "system", "content": system_prompt},
                            {"role": "user", "content": user_prompt_light_retry},
                        ],
                        temperature=0.2,
                    )
                    llm_timings_ms["reasoner_retry_policy"] = _elapsed_ms(llm_t0)
                    reasoner_retry_policy_succeeded = 1
                    print("[Reasoner] Retry policy succeeded.", flush=True)
                except Exception as e_retry_policy:
                    reasoner_retry_policy_error = f"{type(e_retry_policy).__name__}: {e_retry_policy}"
                    print(f"[Reasoner] Retry policy failed: {reasoner_retry_policy_error}", flush=True)
            if not hypotheses:
                reasoner_degraded = True
                reasoner_fallback_mode = "reasoner_llm_fail_partial"
                reasoner_error = base_err if not reasoner_retry_policy_error else f"{base_err} | retry_fail={reasoner_retry_policy_error}"
                print(f"[Reasoner] Degraded fallback activated: {reasoner_error}", flush=True)
                hypotheses = _fallback_hypotheses_from_context(reasoner_error)
    if not str(hypotheses or "").strip():
        reasoner_degraded = True
        reasoner_fallback_mode = reasoner_fallback_mode or "reasoner_empty_output"
        reasoner_error = reasoner_error or "empty_output_without_exception"
        print(f"[Reasoner] Empty output fallback activated: {reasoner_error}", flush=True)
        hypotheses = _fallback_hypotheses_from_context(reasoner_error)
    _log_stage("reasoner", reasoner_t0, context_chars=len(consolidated_context))


    # 4. Builder (JSON Card)
    # ---------------------------------------------------------
    builder_t0 = time.perf_counter()
    auditor_t0 = time.perf_counter()
    post_reasoner_parallel = 0
    card_prompt = (
        "위의 가설을 바탕으로 '구체적인 투자 아이디어 카드'를 JSON 포맷으로 작성하라.\n"
        "형식: List[IdeaCard] (title, thesis, asset_class, tickers, horizon, triggers, risks, sizing_hint, checklist)\n"
        "추가 규칙:\n"
        "1) title은 자연스러운 한국어 한 줄, 14~28자 안팎으로 쓰고, 추상적인 '창발적 투자 가설 1' 같은 접두어를 쓰지 말 것.\n"
        "   '상황에서의', '구조적 분열 전망', '포지션 조정', '초분산 전략', '하이브리드 ETF 투자' 같은 기계적 표현은 금지.\n"
        "2) thesis는 2문장 이내로 쓰되, 첫 문장에 '어떤 뉴스/변수 때문에', 둘째 문장에 '왜 지금/언제 실행 강도가 높아지는지'가 드러나게 쓸 것.\n"
        "3) triggers/risks/checklist는 각각 짧고 구체적인 관찰 문장만 넣고, '후속 확인 필요' 같은 일반론 단독 문장은 금지.\n"
        "4) ticker는 근거가 강한 1~2개만 제시하고, 근거가 약하면 broad ETF 바구니를 만들지 말고 watchlist 성격을 제목과 thesis에 분명히 반영할 것.\n"
        "5) 카드 하나마다 실행 관점이 달라야 하며, 서로 다른 카드가 같은 논리를 반복하지 말 것.\n"
        "6) 출력은 List[IdeaCard] JSON만 출력할 것."
    )

    builder_messages = [
        {"role": "system", "content": system_prompt},
        {"role": "assistant", "content": hypotheses},
        {"role": "user", "content": card_prompt},
    ]
    auditor_messages = [
        {"role": "system", "content": "너는 비판적인 투자 감리자다. 제시된 가설의 논리적 허점을 지적하라."},
        {"role": "user", "content": f"가설: {hypotheses}"},
    ]

    cards_json_str = ""
    audit_skipped = False
    remaining_before_audit_ms = _remaining_budget_ms()
    serial_post_reasoner = _prefer_serial_multimodel()
    audit_min_remaining_ms = EMERGENCE_SERIAL_AUDIT_MIN_REMAINING_MS if serial_post_reasoner else EMERGENCE_AUDIT_MIN_REMAINING_MS
    if remaining_before_audit_ms < max(10000, audit_min_remaining_ms):
        audit_skipped = True
        audit_res = (
            "시간 예산 보호를 위해 감리(Auditor) 단계를 생략했습니다. "
            "핵심 가설/카드는 생성되었으며, 후속 실행에서 감리만 재검토하는 것을 권장합니다."
        )
        _log_stage("auditor", auditor_t0, skipped=1, remaining_ms=remaining_before_audit_ms)

        try:
            llm_t0 = time.perf_counter()
            cards_json_str = await _call_invest_role("builder", builder_messages, temperature=0.1)
            llm_timings_ms["builder_cards"] = _elapsed_ms(llm_t0)
        except Exception as e_builder:
            builder_degraded = True
            builder_fallback_mode = "builder_llm_fail_partial"
            builder_error = f"{type(e_builder).__name__}: {e_builder}"
            print(f"[Builder] Degraded fallback activated: {builder_error}", flush=True)
            cards_json_str = "[]"
            audit_res = (
                str(audit_res)
                + "\n\n[시스템 메모] Builder 단계 LLM 호출 실패로 기본 관찰 카드로 대체합니다."
            )
    elif serial_post_reasoner:
        post_reasoner_parallel = 0
        try:
            llm_t0 = time.perf_counter()
            cards_json_str = await _call_invest_role("builder", builder_messages, temperature=0.1)
            llm_timings_ms["builder_cards"] = _elapsed_ms(llm_t0)
        except Exception as e_builder:
            builder_degraded = True
            builder_fallback_mode = "builder_serial_llm_fail_partial"
            builder_error = f"{type(e_builder).__name__}: {e_builder}"
            print(f"[Builder] Serial degraded fallback activated: {builder_error}", flush=True)
            cards_json_str = "[]"

        try:
            llm_t0 = time.perf_counter()
            audit_res = await _call_invest_role("auditor", auditor_messages, temperature=0.2)
            llm_timings_ms["auditor"] = _elapsed_ms(llm_t0)
            _log_stage("auditor", auditor_t0, remaining_ms=remaining_before_audit_ms, parallel=0)
        except Exception as auditor_res:
            audit_res = (
                "감리(Auditor) 단계에서 오류가 발생해 감리 결과를 축약했습니다. "
                "핵심 가설/카드는 생성되었으며, 후속 실행에서 감리 재실행을 권장합니다."
            )
            _log_stage(
                "auditor",
                auditor_t0,
                fallback=1,
                remaining_ms=remaining_before_audit_ms,
                error=type(auditor_res).__name__,
            )
        if builder_degraded:
            audit_res = (
                str(audit_res)
                + "\n\n[시스템 메모] Builder 단계가 실패하여 기본 관찰 카드로 대체했습니다."
            )
    else:
        post_reasoner_parallel = 1

        async def _timed_role_call(name: str, role: str, messages: List[Dict[str, str]], temperature: float = 0.2):
            t0 = time.perf_counter()
            content = await _call_invest_role(role, messages, temperature=temperature)
            return name, content, _elapsed_ms(t0)

        builder_task = asyncio.create_task(
            _timed_role_call("builder_cards", "builder", builder_messages, temperature=0.1)
        )
        auditor_task = asyncio.create_task(
            _timed_role_call("auditor", "auditor", auditor_messages, temperature=0.2)
        )
        builder_res, auditor_res = await asyncio.gather(builder_task, auditor_task, return_exceptions=True)

        if isinstance(builder_res, Exception):
            builder_degraded = True
            builder_fallback_mode = "builder_parallel_llm_fail_partial"
            builder_error = f"{type(builder_res).__name__}: {builder_res}"
            print(f"[Builder] Parallel degraded fallback activated: {builder_error}", flush=True)
            cards_json_str = "[]"
        else:
            _, cards_json_str, builder_ms = builder_res
            llm_timings_ms["builder_cards"] = int(builder_ms)

        if isinstance(auditor_res, Exception):
            audit_res = (
                "감리(Auditor) 단계에서 오류가 발생해 감리 결과를 축약했습니다. "
                "핵심 가설/카드는 생성되었으며, 후속 실행에서 감리 재실행을 권장합니다."
            )
            _log_stage(
                "auditor",
                auditor_t0,
                fallback=1,
                remaining_ms=remaining_before_audit_ms,
                error=type(auditor_res).__name__,
            )
        else:
            _, audit_res, auditor_ms = auditor_res
            llm_timings_ms["auditor"] = int(auditor_ms)
            _log_stage("auditor", auditor_t0, remaining_ms=remaining_before_audit_ms, parallel=1)
        if builder_degraded:
            audit_res = (
                str(audit_res)
                + "\n\n[시스템 메모] Builder 단계가 실패하여 기본 관찰 카드로 대체했습니다."
            )

    # JSON Parsing Logic (Resilient)
    idea_cards = []
    try:
        idea_cards = _parse_idea_cards_json(cards_json_str)
    except Exception as e:
        print(f"[JSON Parse Error] {e}", flush=True)
        builder_parse_failed = True
    if not idea_cards and str(cards_json_str or "").strip() not in {"", "[]"}:
        builder_parse_failed = True
    idea_cards = _stabilize_idea_cards(idea_cards)

    # 4.5 Self-Repair Loop (Auditor feedback -> Builder rewrite)
    self_repair_t0 = time.perf_counter()
    self_repair_min_remaining_ms = (
        EMERGENCE_SERIAL_SELF_REPAIR_MIN_REMAINING_MS
        if serial_resource_mode
        else EMERGENCE_SELF_REPAIR_MIN_REMAINING_MS
    )
    if not EMERGENCE_SELF_REPAIR_ENABLE or EMERGENCE_SELF_REPAIR_ROUNDS <= 0:
        self_repair_skipped_reason = "disabled"
    elif audit_skipped:
        self_repair_skipped_reason = "audit_skipped"
    elif builder_degraded:
        self_repair_skipped_reason = "builder_degraded"
    elif not _idea_cards_need_self_repair(
        idea_cards,
        audit_res,
        builder_parse_failed=builder_parse_failed,
    ):
        self_repair_skipped_reason = "quality_gate_pass"
    elif _remaining_budget_ms() < self_repair_min_remaining_ms:
        self_repair_skipped_reason = "budget_guard"
    else:
        self_repair_attempted = 1
        repair_audit = str(audit_res or "")
        for round_idx in range(EMERGENCE_SELF_REPAIR_ROUNDS):
            if _remaining_budget_ms() < self_repair_min_remaining_ms:
                self_repair_skipped_reason = "budget_guard_mid_loop"
                break
            round_no = round_idx + 1
            cards_seed = json.dumps(idea_cards, ensure_ascii=False) if idea_cards else str(cards_json_str or "[]")
            repair_messages = [
                {
                    "role": "system",
                    "content": (
                        "너는 투자 아이디어 카드 편집자다. 감리 피드백을 반영해 논리 허점/과장/모호성을 줄이고,"
                        " 실행 조건과 무효화 조건을 더 검증 가능하게 고친다."
                    ),
                },
                {
                    "role": "user",
                    "content": (
                        f"[원본 가설 요약]\n{str(hypotheses or '')[:EMERGENCE_SELF_REPAIR_HYPOTHESIS_MAX_CHARS]}\n\n"
                        f"[감리 피드백]\n{repair_audit[:EMERGENCE_SELF_REPAIR_AUDIT_MAX_CHARS]}\n\n"
                        f"[현재 카드 JSON]\n{cards_seed[:EMERGENCE_SELF_REPAIR_CARDS_MAX_CHARS]}\n\n"
                        "요구사항:\n"
                        "0) title은 18~32자 안팎의 자연스러운 한국어로 다시 쓰고, 기계적 명사형 제목을 금지\n"
                        "1) 논리적 비약/검증 불가 주장 제거\n"
                        "2) thesis에 뉴스 드라이버와 실행 강화 조건이 바로 보이게 수정\n"
                        "3) 트리거/무효화/핵심 리스크를 구체화하고, '추가 확인 필요' 같은 일반론 단독 문장을 제거\n"
                        "4) 근거가 약한 티커는 broad ETF 묶음 대신 watch 성격으로 낮추기\n"
                        "5) 출력은 List[IdeaCard] JSON만 출력\n"
                    ),
                },
            ]
            try:
                llm_t0 = time.perf_counter()
                repaired_json_str = await _call_invest_role("builder", repair_messages, temperature=0.05)
                llm_timings_ms[f"builder_self_repair_{round_no}"] = _elapsed_ms(llm_t0)
                repaired_cards = _parse_idea_cards_json(repaired_json_str)
                if not repaired_cards:
                    raise ValueError("empty_repaired_cards")
                idea_cards = _stabilize_idea_cards(repaired_cards)
                cards_json_str = repaired_json_str
                self_repair_applied = 1
                self_repair_rounds_done = round_no
                if builder_parse_failed:
                    builder_parse_failed = False
                    builder_parse_recovered = True

                # Optional extra audit for next round only
                if round_no < EMERGENCE_SELF_REPAIR_ROUNDS:
                    if _remaining_budget_ms() < self_repair_min_remaining_ms:
                        self_repair_skipped_reason = "budget_guard_mid_loop"
                        break
                    llm_t0 = time.perf_counter()
                    repair_audit = await _call_invest_role(
                        "auditor",
                        [
                            {"role": "system", "content": "너는 비판적인 투자 감리자다. 카드의 취약점만 간결히 지적하라."},
                            {"role": "user", "content": f"카드(JSON): {json.dumps(idea_cards, ensure_ascii=False)[:2200]}"},
                        ],
                        temperature=0.15,
                    )
                    llm_timings_ms[f"auditor_self_repair_{round_no}"] = _elapsed_ms(llm_t0)
            except Exception as e_repair:
                self_repair_error = f"{type(e_repair).__name__}: {e_repair}"
                print(f"[SelfRepair] Round {round_no} failed: {self_repair_error}", flush=True)
                break
    _log_stage(
        "self_repair",
        self_repair_t0,
        attempted=self_repair_attempted,
        applied=self_repair_applied,
        rounds=self_repair_rounds_done,
        skip=self_repair_skipped_reason or None,
    )

    if (builder_degraded or builder_parse_failed) and not idea_cards:
        recovered_cards = _idea_cards_from_reasoner_markdown(hypotheses)
        if recovered_cards:
            idea_cards = recovered_cards
            builder_fallback_mode = builder_fallback_mode or "reasoner_markdown_recovery"
            builder_parse_recovered = True
            builder_parse_failed = False
            builder_degraded = False
        else:
            fb_reason = builder_error or ("JSON Parse Error" if builder_parse_failed else "unknown")
            builder_fallback_mode = builder_fallback_mode or ("builder_json_parse_fallback" if builder_parse_failed else "builder_fallback")
            idea_cards = _fallback_idea_cards_from_context(fb_reason)

    outcome_feedback = _extract_outcome_feedback(smart_ctx.get("past_outcomes", []))
    idea_automl_ctx = {
        "focus": focus,
        "news_count": total_news,
        "lens_count": len(smart_ctx.get("lens_snippets", [])),
        "memory_fact_count": len(smart_ctx.get("memory_facts", [])),
        "outcome_count": len(smart_ctx.get("past_outcomes", [])),
        "outcome_hit_rate": outcome_feedback.get("hit_rate", 0.0),
        "outcome_avg_return": outcome_feedback.get("avg_return", 0.0),
        "outcome_sample_count": outcome_feedback.get("sample_count", 0),
    }
    idea_cards = _apply_automl_idea_ranking(idea_cards, context=idea_automl_ctx)
    v34_no_pick_card_policy = "off"
    if v34_no_pick_mode:
        has_any_ticker = False
        for c in idea_cards:
            if not isinstance(c, dict):
                continue
            if _normalize_idea_ticker_list(c.get("tickers", [])):
                has_any_ticker = True
                break
        if has_any_ticker:
            v34_no_pick_card_policy = "existing_ticker_card"
        elif v34_no_pick_ticker_hints:
            injected = [str(t).strip() for t in v34_no_pick_ticker_hints[:2] if str(t).strip()]
            if idea_cards and isinstance(idea_cards[0], dict):
                c0 = dict(idea_cards[0])
                existing_ticks = _normalize_idea_ticker_list(c0.get("tickers", []))
                c0["tickers"] = _normalize_idea_ticker_list(existing_ticks + injected)
                c0["asset_class"] = "equity_watch"
                c0["title"] = _sanitize_idea_title(c0.get("title")) or "v34 미선정 대체 관찰 카드"
                if "v34 미선정" not in c0["title"]:
                    c0["title"] = f"{c0['title']} (v34 미선정 대체)"
                thesis_addon = (
                    f"v34 후보는 비어 있으나, 금일 뉴스 근거로 {', '.join(c0['tickers'][:2])}를 관찰 후보로 제한 제시."
                )
                c0["thesis"] = _sanitize_idea_sentence(
                    f"{str(c0.get('thesis') or '').strip()} {thesis_addon}".strip(),
                    limit=320,
                )
                c0["triggers"] = _stabilize_idea_list(
                    _normalize_idea_text_list(c0.get("triggers", [])) + ["해당 티커 관련 후속 뉴스와 거래량 동행 확인"],
                    kind="triggers",
                    anchor=_idea_anchor_label(c0),
                )
                c0["checklist"] = _stabilize_idea_list(
                    _normalize_idea_text_list(c0.get("checklist", [])) + ["v34 no-pick 상태 해소 여부 재확인"],
                    kind="checklist",
                    anchor=_idea_anchor_label(c0),
                )
                idea_cards = [c0] + [c for c in idea_cards[1:]]
                v34_no_pick_card_policy = "inject_into_first_card"
            else:
                idea_cards = [
                    {
                        "title": "v34 미선정 대체 관찰 카드",
                        "thesis": (
                            f"v34 후보는 비어 있으나 금일 뉴스 근거 기반으로 {', '.join(injected)}를 관찰 후보로 제시."
                        ),
                        "asset_class": "equity_watch",
                        "tickers": injected,
                        "horizon": "1~7일",
                        "triggers": [
                            "관련 뉴스 후속 보도와 거래량 동행 확인",
                            "장중 변동성 급등 시 관찰 우선 유지",
                        ],
                        "risks": [
                            "뉴스-실적 연결 고리 약화 가능성",
                            "단기 변동성 확대로 신호 왜곡 가능성",
                        ],
                        "sizing_hint": "관찰 우선 (신규 진입 보류 또는 소액 테스트)",
                        "checklist": [
                            "기사 원문 근거 확인",
                            "다음 거래일 수급/거래량 확인",
                            "v34 후보 복구 시 재연결 점검",
                        ],
                    }
                ]
                v34_no_pick_card_policy = "create_news_evidence_card"
            idea_cards = _stabilize_idea_cards(idea_cards)
        else:
            v34_no_pick_card_policy = "no_news_ticker_evidence_watch_only"
    _log_stage("builder", builder_t0, cards=len(idea_cards), parallel=post_reasoner_parallel)

    # 5. Auditor
    # ---------------------------------------------------------
    learner_polish_skipped = False
    learner_polish_reason = ""
    learner_polish_min_remaining_ms = (
        max(EMERGENCE_LEARNER_POLISH_MIN_REMAINING_MS, 120000)
        if auto_align_roles
        else EMERGENCE_LEARNER_POLISH_MIN_REMAINING_MS
    )
    if not POLYMATH_LEARNER_POLISH_ENABLE:
        learner_polish_skipped = True
        learner_polish_reason = "disabled"
        hypotheses_display = hypotheses
        audit_display = str(audit_res or "")
    elif _remaining_budget_ms() < learner_polish_min_remaining_ms:
        learner_polish_skipped = True
        learner_polish_reason = "budget_guard"
        hypotheses_display = hypotheses
        audit_display = str(audit_res or "")
    else:
        hypotheses_display = await _polish_with_learner(
            hypotheses,
            instruction=(
                "투자 가설을 한국어로 더 자연스럽게 다듬되, Thesis/연결 근거/실행안/리스크/대체 실행안 구조는 유지하라. "
                "원인-결과 연결을 더 또렷하게 쓰고 새로운 종목이나 사실을 추가하지 말 것."
            ),
            max_chars=3200,
        )
        audit_display = await _polish_with_learner(
            str(audit_res or ""),
            instruction=(
                "감리 문장을 더 짧고 명확한 한국어로 정리하라. 핵심 취약점과 확인 포인트를 바로 읽히게 쓰고 "
                "새로운 리스크를 추가하지 말 것."
            ),
            max_chars=1800,
        )
    stage_timings_ms["total"] = _elapsed_ms(req_t0)
    print(
        f"[EmergenceTiming] stage=total ms={stage_timings_ms['total']} mode={mode} "
        f"news_count={total_news} chunks={len(map_chunk_timings_ms) if map_chunk_timings_ms else 1}",
        flush=True,
    )

    return {
        "ok": True,
        "hypotheses": hypotheses_display or hypotheses,
        "audit": audit_display or audit_res,
        "idea_cards": idea_cards,
        "harvest_report": report,
        "v34_context": {
            "source_file": v34_ctx.get("source_file", ""),
            "candidates_count": v34_ctx.get("candidates_count", 0),
            "tickers": v34_ctx.get("tickers", [])[:10],
            "no_pick_mode": 1 if v34_no_pick_mode else 0,
            "no_pick_news_tickers": v34_no_pick_ticker_hints[:6],
            "no_pick_news_evidence": v34_no_pick_evidence_titles[:4],
        },
        "smart_lens_context": {
            "lens_count": len(smart_ctx.get("lens_snippets", [])),
            "memory_fact_count": len(smart_ctx.get("memory_facts", [])),
            "outcome_count": len(smart_ctx.get("past_outcomes", [])),
            "past_news_count": len(smart_ctx.get("past_news_titles", [])),
        },
        "routing": role_routing,
        "debug": {
            "context_mode": mode,
            "news_source_mode": news_source_mode,
            "news_count": total_news,
            "news_count_harvested": harvest_news_count,
            "news_count_selected": (
                v34_news_selected_count if mode == "v34_linked"
                else news_stock_selected_count if mode == "news_stock" and news_stock_selected_count
                else total_news
            ),
            "reduced": len(consolidated_context) < len(str(news_items)),
            "stage_timings_ms": stage_timings_ms,
            "llm_timings_ms": llm_timings_ms,
            "map_chunk_timings_ms": map_chunk_timings_ms[:12],
            "map_reduce_role": map_reduce_role,
            "map_reduce_strategy": map_reduce_strategy,
            "reasoner_degraded": 1 if reasoner_degraded else 0,
            "reasoner_fallback_mode": reasoner_fallback_mode,
            "reasoner_error": reasoner_error[:500],
            "reasoner_retry_policy_attempted": reasoner_retry_policy_attempted,
            "reasoner_retry_policy_succeeded": reasoner_retry_policy_succeeded,
            "reasoner_retry_policy_mode": reasoner_retry_policy_mode,
            "reasoner_retry_policy_error": reasoner_retry_policy_error[:500],
            "builder_degraded": 1 if builder_degraded else 0,
            "builder_fallback_mode": builder_fallback_mode,
            "builder_error": builder_error[:500],
            "builder_parse_failed": 1 if builder_parse_failed else 0,
            "builder_parse_recovered": 1 if builder_parse_recovered else 0,
            "post_reasoner_parallel": post_reasoner_parallel,
            "audit_skipped": 1 if audit_skipped else 0,
            "self_repair_attempted": self_repair_attempted,
            "self_repair_applied": self_repair_applied,
            "self_repair_rounds_done": self_repair_rounds_done,
            "self_repair_error": self_repair_error[:500],
            "self_repair_skipped_reason": self_repair_skipped_reason,
            "self_repair_min_remaining_ms": self_repair_min_remaining_ms,
            "learner_polish_skipped": 1 if learner_polish_skipped else 0,
            "learner_polish_reason": learner_polish_reason,
            "learner_polish_min_remaining_ms": learner_polish_min_remaining_ms,
            "emergence_auto_align_roles": 1 if auto_align_roles else 0,
            "remaining_budget_ms_end": _remaining_budget_ms(),
            "data_quality_gate": _dqg_summarize_reports(dqg_reports) if dqg_reports else {"ok": True, "reports": [], "warnings": [], "errors": [], "warning_count": 0, "error_count": 0},
            "automl_idea_enabled": 1 if os.getenv("POLYMATH_AUTOML_IDEA_ENABLE", "0") == "1" else 0,
            "automl_idea_engine": (idea_cards[0].get("rank_engine") if idea_cards and isinstance(idea_cards[0], dict) else "off"),
            "idea_feedback": outcome_feedback,
            "v34_tickers": v34_ctx.get("tickers", [])[:10],
            "v34_no_pick_mode": 1 if v34_no_pick_mode else 0,
            "v34_no_pick_ticker_hints": v34_no_pick_ticker_hints[:6],
            "v34_no_pick_evidence_titles": v34_no_pick_evidence_titles[:4],
            "v34_no_pick_card_policy": v34_no_pick_card_policy,
            "v34_harvest_limits": {
                "ticker_limit": max(3, V34_LINKED_TICKER_LIMIT),
                "query_limit": max(4, V34_LINKED_QUERY_LIMIT),
                "per_query": max(3, V34_LINKED_PER_QUERY),
                "news_cap": max(20, V34_LINKED_NEWS_CAP),
                "max_map_chunks": max(1, V34_LINKED_MAX_MAP_CHUNKS),
                "extractive_map": 1 if V34_LINKED_EXTRACTIVE_MAP else 0,
            } if mode == "v34_linked" else {},
        }
    }


_SESSION_CACHE: Dict[str, Any] = {
    "last_news_items": [],
    "last_news_summary": "",
    "last_news_ts": None,
    "last_emergence_ts": None,
    "last_emergence_mode": None,
    "last_emergence_summary": "",
}

_LEARNER_POLISH_CACHE: Dict[str, Dict[str, Any]] = {}
_NEWS_LOCALIZE_CACHE: Dict[str, Dict[str, Any]] = {}
_NEWS_CORROBORATE_CACHE: Dict[str, Dict[str, Any]] = {}
_NEWS_BRIEF_RESULT_CACHE: Dict[str, Dict[str, Any]] = {}


def _cache_prune(cache: Dict[str, Dict[str, Any]], max_entries: int, ttl_sec: int) -> None:
    if not cache:
        return
    now = time.time()
    stale = [k for k, v in cache.items() if (now - float(v.get("ts") or 0.0)) > float(ttl_sec)]
    for k in stale:
        cache.pop(k, None)
    if len(cache) <= max_entries:
        return
    drop_n = len(cache) - max_entries
    # Remove oldest entries first (dict preserves insertion order).
    for k in list(cache.keys())[:drop_n]:
        cache.pop(k, None)


def _polish_cache_key(instruction: str, clipped_text: str) -> str:
    blob = f"{instruction}\n---\n{clipped_text}"
    return hashlib.sha1(blob.encode("utf-8", errors="ignore")).hexdigest()


def _localize_cache_key(payload: Dict[str, str]) -> str:
    canonical = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha1(canonical.encode("utf-8", errors="ignore")).hexdigest()


def _corroborate_cache_key(headline: str, max_items: int) -> str:
    normalized = _normalize_title_key(headline)
    blob = f"{normalized}|{int(max_items)}"
    return hashlib.sha1(blob.encode("utf-8", errors="ignore")).hexdigest()


def _news_brief_result_cache_key(*, today_kst: str, command: str, focus: str, queries: List[str]) -> str:
    payload = {
        "date": today_kst,
        "command": re.sub(r"\s+", " ", str(command or "").strip().lower()),
        "focus": re.sub(r"\s+", " ", str(focus or "").strip().lower()),
        "queries": [str(q or "").strip().lower() for q in (queries or []) if str(q or "").strip()],
    }
    canonical = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha1(canonical.encode("utf-8", errors="ignore")).hexdigest()


def _news_brief_trace_emit(run_id: str, stage: str, elapsed_ms: int, **meta: Any) -> None:
    if not POLYMATH_NEWS_BRIEF_TRACE_ENABLE:
        return
    try:
        row: Dict[str, Any] = {
            "ts": datetime.now(timezone.utc).isoformat(),
            "run_id": str(run_id),
            "stage": str(stage),
            "elapsed_ms": int(elapsed_ms),
        }
        for key, value in meta.items():
            if value is None:
                continue
            if isinstance(value, (str, int, float, bool)):
                row[str(key)] = value
            elif isinstance(value, (list, dict)):
                row[str(key)] = value
            else:
                row[str(key)] = str(value)
        LEARNING_DATA_DIR.mkdir(parents=True, exist_ok=True)
        with NEWS_BRIEF_TRACE_PATH.open("a", encoding="utf-8") as fp:
            fp.write(json.dumps(row, ensure_ascii=False) + "\n")
        NEWS_BRIEF_TRACE_LATEST_PATH.write_text(
            json.dumps(row, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
    except Exception:
        pass


def _news_brief_log_hard_negative(
    *,
    headline: str,
    axis: str,
    topic: str,
    route: Dict[str, Any],
    reasons: List[str],
    sections: Dict[str, Any],
) -> None:
    if not POLYMATH_NEWS_BRIEF_HARD_NEGATIVE_LOG:
        return
    try:
        row = {
            "ts": datetime.now(timezone.utc).isoformat(),
            "headline": str(headline or "")[:200],
            "axis": str(axis or ""),
            "topic": str(topic or ""),
            "route": route if isinstance(route, dict) else {},
            "reasons": [str(x) for x in (reasons or []) if str(x).strip()][:8],
            "sections": {
                "why_important": str((sections or {}).get("why_important") or "")[:220],
                "market_impact": str((sections or {}).get("market_impact") or "")[:220],
                "checkpoint": str((sections or {}).get("checkpoint") or "")[:220],
                "conclusion": str((sections or {}).get("conclusion") or "")[:220],
            },
        }
        LEARNING_DATA_DIR.mkdir(parents=True, exist_ok=True)
        with NEWS_BRIEF_HARD_NEGATIVE_PATH.open("a", encoding="utf-8") as fp:
            fp.write(json.dumps(row, ensure_ascii=False) + "\n")
    except Exception:
        pass


def _shadow_causal_delta(legacy_sections: Dict[str, Any], new_sections: Dict[str, Any]) -> Dict[str, Any]:
    slots = ["why_important", "market_impact", "checkpoint", "conclusion"]
    changed = 0
    macro_removed = 0
    for slot in slots:
        before = str((legacy_sections or {}).get(slot) or "").strip()
        after = str((new_sections or {}).get(slot) or "").strip()
        if before != after:
            changed += 1
        if any(k in before for k in ["유가", "달러", "원달러", "원/달러"]) and not any(
            k in after for k in ["유가", "달러", "원달러", "원/달러"]
        ):
            macro_removed += 1
    return {
        "slot_changed_count": int(changed),
        "macro_path_removed_count": int(macro_removed),
        "slot_count": int(len(slots)),
    }


def _shadow_cutover_status(*, quality_metrics: Dict[str, Any], item_count: int) -> Dict[str, Any]:
    q = quality_metrics if isinstance(quality_metrics, dict) else {}
    mismatch = float(q.get("causal_gate_low_ratio", 1.0) or 0.0)
    macro_over = float(q.get("causal_macro_overreach_ratio", 1.0) or 0.0)
    slot_cov = float(q.get("causal_slot_reference_coverage", 0.0) or 0.0)
    route_low = float(q.get("route_low_confidence_ratio", 1.0) or 0.0)
    contract_chain_valid = float(q.get("contract_chain_valid_ratio", 1.0) or 0.0)
    contract_typed = float(q.get("contract_typed_sentence_ratio", 1.0) or 0.0)
    contract_low = float(q.get("contract_low_confidence_ratio", 0.0) or 0.0)

    min_contract_chain_valid = 0.60
    min_contract_typed = 0.60
    max_contract_low = 0.55

    failures: List[str] = []
    if int(item_count) < int(POLYMATH_NEWS_BRIEF_SHADOW_READY_MIN_ITEMS):
        failures.append("insufficient_samples")
    if mismatch > float(POLYMATH_NEWS_BRIEF_SHADOW_READY_MAX_CAUSAL_MISMATCH):
        failures.append("causal_mismatch_high")
    if macro_over > float(POLYMATH_NEWS_BRIEF_SHADOW_READY_MAX_MACRO_OVERINJECTION):
        failures.append("macro_overinjection_high")
    if slot_cov < float(POLYMATH_NEWS_BRIEF_SHADOW_READY_MIN_SLOT_REFERENCE_COVERAGE):
        failures.append("slot_reference_low")
    if route_low > float(POLYMATH_NEWS_BRIEF_SHADOW_READY_MAX_ROUTE_LOW_CONFIDENCE):
        failures.append("route_low_confidence_high")
    if contract_chain_valid < min_contract_chain_valid:
        failures.append("contract_chain_valid_low")
    if contract_typed < min_contract_typed:
        failures.append("contract_typed_sentence_low")
    if contract_low > max_contract_low:
        failures.append("contract_low_confidence_high")

    return {
        "ready": 1 if not failures else 0,
        "failures": failures,
    }


def _shadow_window_cutover_status(
    *,
    sample_count: int,
    mismatch_avg: float,
    macro_over_avg: float,
    slot_cov_avg: float,
    route_low_avg: float,
    ready_ratio: float,
    contract_chain_avg: float = 1.0,
    contract_typed_avg: float = 1.0,
    contract_low_avg: float = 0.0,
) -> Dict[str, Any]:
    min_contract_chain_valid = 0.60
    min_contract_typed = 0.60
    max_contract_low = 0.55

    failures: List[str] = []
    if int(sample_count) < int(POLYMATH_NEWS_BRIEF_SHADOW_AGG_MIN_RUNS):
        failures.append("insufficient_window_runs")
    if float(mismatch_avg) > float(POLYMATH_NEWS_BRIEF_SHADOW_READY_MAX_CAUSAL_MISMATCH):
        failures.append("window_causal_mismatch_high")
    if float(macro_over_avg) > float(POLYMATH_NEWS_BRIEF_SHADOW_READY_MAX_MACRO_OVERINJECTION):
        failures.append("window_macro_overinjection_high")
    if float(slot_cov_avg) < float(POLYMATH_NEWS_BRIEF_SHADOW_READY_MIN_SLOT_REFERENCE_COVERAGE):
        failures.append("window_slot_reference_low")
    if float(route_low_avg) > float(POLYMATH_NEWS_BRIEF_SHADOW_READY_MAX_ROUTE_LOW_CONFIDENCE):
        failures.append("window_route_low_confidence_high")
    if float(contract_chain_avg) < min_contract_chain_valid:
        failures.append("window_contract_chain_valid_low")
    if float(contract_typed_avg) < min_contract_typed:
        failures.append("window_contract_typed_sentence_low")
    if float(contract_low_avg) > max_contract_low:
        failures.append("window_contract_low_confidence_high")
    if float(ready_ratio) < float(POLYMATH_NEWS_BRIEF_SHADOW_CUTOVER_READY_RATIO):
        failures.append("window_ready_ratio_low")

    warmup_ok = bool(
        int(sample_count) >= int(POLYMATH_NEWS_BRIEF_SHADOW_AGG_MIN_RUNS)
        and float(ready_ratio) >= float(POLYMATH_NEWS_BRIEF_SHADOW_CUTOVER_WARMUP_READY_RATIO)
        and float(slot_cov_avg) >= float(POLYMATH_NEWS_BRIEF_SHADOW_READY_MIN_SLOT_REFERENCE_COVERAGE)
        and float(mismatch_avg) <= float(POLYMATH_NEWS_BRIEF_SHADOW_READY_MAX_CAUSAL_MISMATCH) * 1.2
        and float(macro_over_avg) <= float(POLYMATH_NEWS_BRIEF_SHADOW_READY_MAX_MACRO_OVERINJECTION) * 1.25
        and float(route_low_avg) <= float(POLYMATH_NEWS_BRIEF_SHADOW_READY_MAX_ROUTE_LOW_CONFIDENCE) * 1.15
        and float(contract_chain_avg) >= min_contract_chain_valid * 0.95
        and float(contract_typed_avg) >= min_contract_typed * 0.95
        and float(contract_low_avg) <= max_contract_low * 1.05
    )

    return {
        "ready": 1 if not failures else 0,
        "warmup_ready": 1 if warmup_ok else 0,
        "failures": failures,
    }


def _news_brief_shadow_aggregate(*, window: int) -> Dict[str, Any]:
    window_n = max(1, int(window or POLYMATH_NEWS_BRIEF_SHADOW_AGG_WINDOW))
    raw_rows = _learning_read_jsonl(NEWS_BRIEF_SHADOW_METRICS_PATH, limit=max(120, window_n * 6))
    rows = [
        r
        for r in raw_rows
        if (
            isinstance(r, dict)
            and int(r.get("cache_hit", 0) or 0) == 0
            and int(r.get("final_cards", 0) or 0) > 0
        )
    ]
    rows = rows[-window_n:]
    sample_count = len(rows)

    def _avg(key: str, *, default_missing: float = 0.0) -> float:
        if not rows:
            return float(default_missing)
        vals: List[float] = []
        for row in rows:
            try:
                raw = row.get(key, default_missing)
                if raw is None:
                    raw = default_missing
                vals.append(float(raw))
            except Exception:
                continue
        if not vals:
            return float(default_missing)
        return float(sum(vals) / max(1, len(vals)))

    ready_ratio = (
        float(sum(int(r.get("shadow_cutover_ready", 0) or 0) for r in rows) / max(1, sample_count))
        if rows
        else 0.0
    )
    mismatch_avg = _avg("causal_mismatch_ratio")
    macro_over_avg = _avg("macro_overinjection_ratio")
    slot_cov_avg = _avg("slot_reference_coverage")
    route_low_avg = _avg("route_low_confidence_ratio")
    contract_chain_avg = _avg("contract_chain_valid_ratio", default_missing=1.0)
    contract_typed_avg = _avg("contract_typed_sentence_ratio", default_missing=1.0)
    contract_low_avg = _avg("contract_low_confidence_ratio", default_missing=0.0)
    downgrade_count_avg = _avg("core_downgraded_to_watch_count", default_missing=0.0)
    anchor_kept_avg = _avg("core_anchor_kept_count", default_missing=0.0)
    downgrade_slot_cutoff_avg = _avg(
        "core_downgrade_slot_cov_cutoff_effective",
        default_missing=float(POLYMATH_NEWS_BRIEF_CORE_DOWNGRADE_MAX_SLOT_COVERAGE),
    )
    downgrade_score_cutoff_avg = _avg(
        "core_downgrade_score_cutoff_effective",
        default_missing=float(POLYMATH_NEWS_BRIEF_CAUSAL_GATE_MIN_SCORE)
        - float(POLYMATH_NEWS_BRIEF_CORE_DOWNGRADE_SCORE_MARGIN),
    )
    downgrade_reason_counts: Dict[str, int] = {}
    downgrade_rate_vals: List[float] = []
    for row in rows:
        try:
            final_cards = max(1, int(row.get("final_cards", 0) or 0))
            downgraded = max(0, int(row.get("core_downgraded_to_watch_count", 0) or 0))
            downgrade_rate_vals.append(float(downgraded / final_cards))
        except Exception:
            continue
        rc = row.get("core_downgrade_reason_counts")
        if isinstance(rc, dict):
            for key, val in rc.items():
                k = str(key or "").strip()
                if not k:
                    continue
                try:
                    downgrade_reason_counts[k] = int(downgrade_reason_counts.get(k, 0) or 0) + int(val or 0)
                except Exception:
                    continue
    downgrade_rate_avg = float(sum(downgrade_rate_vals) / max(1, len(downgrade_rate_vals))) if downgrade_rate_vals else 0.0

    tune_slot_cutoff = float(POLYMATH_NEWS_BRIEF_CORE_DOWNGRADE_MAX_SLOT_COVERAGE)
    tune_score_margin = float(POLYMATH_NEWS_BRIEF_CORE_DOWNGRADE_SCORE_MARGIN)
    tuning_reasons: List[str] = []
    if sample_count >= int(POLYMATH_NEWS_BRIEF_SHADOW_AGG_MIN_RUNS):
        if downgrade_rate_avg > 0.55 and slot_cov_avg >= float(POLYMATH_NEWS_BRIEF_SHADOW_READY_MIN_SLOT_REFERENCE_COVERAGE):
            tune_slot_cutoff = max(0.35, tune_slot_cutoff - 0.05)
            tune_score_margin = min(0.12, tune_score_margin + 0.02)
            tuning_reasons.append("high_downgrade_rate_with_healthy_slot_coverage")
        elif downgrade_rate_avg < 0.15 and slot_cov_avg < float(POLYMATH_NEWS_BRIEF_SHADOW_READY_MIN_SLOT_REFERENCE_COVERAGE):
            tune_slot_cutoff = min(0.75, tune_slot_cutoff + 0.05)
            tune_score_margin = max(0.0, tune_score_margin - 0.01)
            tuning_reasons.append("low_downgrade_rate_with_weak_slot_coverage")

    latest = rows[-1] if rows else {}
    status = _shadow_window_cutover_status(
        sample_count=sample_count,
        mismatch_avg=mismatch_avg,
        macro_over_avg=macro_over_avg,
        slot_cov_avg=slot_cov_avg,
        route_low_avg=route_low_avg,
        ready_ratio=ready_ratio,
        contract_chain_avg=contract_chain_avg,
        contract_typed_avg=contract_typed_avg,
        contract_low_avg=contract_low_avg,
    )
    return {
        "window": int(window_n),
        "sample_count": int(sample_count),
        "ready_ratio": round(float(ready_ratio), 3),
        "means": {
            "causal_mismatch_ratio": round(float(mismatch_avg), 3),
            "macro_overinjection_ratio": round(float(macro_over_avg), 3),
            "slot_reference_coverage": round(float(slot_cov_avg), 3),
            "route_low_confidence_ratio": round(float(route_low_avg), 3),
            "contract_chain_valid_ratio": round(float(contract_chain_avg), 3),
            "contract_typed_sentence_ratio": round(float(contract_typed_avg), 3),
            "contract_low_confidence_ratio": round(float(contract_low_avg), 3),
            "core_downgraded_to_watch_count": round(float(downgrade_count_avg), 3),
            "core_anchor_kept_count": round(float(anchor_kept_avg), 3),
            "core_downgrade_rate": round(float(downgrade_rate_avg), 3),
            "core_downgrade_slot_cov_cutoff_effective": round(float(downgrade_slot_cutoff_avg), 3),
            "core_downgrade_score_cutoff_effective": round(float(downgrade_score_cutoff_avg), 3),
        },
        "core_downgrade_reason_counts": {k: int(v) for k, v in sorted(downgrade_reason_counts.items())},
        "window_ready": int(status.get("ready", 0) or 0),
        "warmup_ready": int(status.get("warmup_ready", 0) or 0),
        "window_failures": status.get("failures") if isinstance(status.get("failures"), list) else [],
        "latest": latest if isinstance(latest, dict) else {},
        "tuning_hint": {
            "recommended_core_downgrade_max_slot_coverage": round(float(tune_slot_cutoff), 3),
            "recommended_core_downgrade_score_margin": round(float(tune_score_margin), 3),
            "reasons": tuning_reasons,
        },
        "thresholds": {
            "max_causal_mismatch": float(POLYMATH_NEWS_BRIEF_SHADOW_READY_MAX_CAUSAL_MISMATCH),
            "max_macro_overinjection": float(POLYMATH_NEWS_BRIEF_SHADOW_READY_MAX_MACRO_OVERINJECTION),
            "min_slot_reference_coverage": float(POLYMATH_NEWS_BRIEF_SHADOW_READY_MIN_SLOT_REFERENCE_COVERAGE),
            "max_route_low_confidence": float(POLYMATH_NEWS_BRIEF_SHADOW_READY_MAX_ROUTE_LOW_CONFIDENCE),
            "min_contract_chain_valid_ratio": 0.60,
            "min_contract_typed_sentence_ratio": 0.60,
            "max_contract_low_confidence_ratio": 0.55,
            "base_core_downgrade_max_slot_coverage": float(POLYMATH_NEWS_BRIEF_CORE_DOWNGRADE_MAX_SLOT_COVERAGE),
            "base_core_downgrade_score_margin": float(POLYMATH_NEWS_BRIEF_CORE_DOWNGRADE_SCORE_MARGIN),
            "min_ready_ratio": float(POLYMATH_NEWS_BRIEF_SHADOW_CUTOVER_READY_RATIO),
            "min_window_runs": int(POLYMATH_NEWS_BRIEF_SHADOW_AGG_MIN_RUNS),
        },
    }


def _news_brief_write_shadow_report(report: Dict[str, Any]) -> None:
    if not isinstance(report, dict):
        return
    try:
        LEARNING_DATA_DIR.mkdir(parents=True, exist_ok=True)
        NEWS_BRIEF_SHADOW_REPORT_LATEST_PATH.write_text(
            json.dumps(
                {
                    "ts": datetime.now(timezone.utc).isoformat(),
                    **report,
                },
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )
    except Exception:
        pass


def _news_brief_log_shadow_metric(row: Dict[str, Any]) -> None:
    if not isinstance(row, dict):
        return
    try:
        LEARNING_DATA_DIR.mkdir(parents=True, exist_ok=True)
        with NEWS_BRIEF_SHADOW_METRICS_PATH.open("a", encoding="utf-8") as fp:
            fp.write(json.dumps(row, ensure_ascii=False) + "\n")
    except Exception:
        pass


def _news_brief_dynamic_gate_config(shadow_report: Dict[str, Any]) -> Dict[str, Any]:
    base_gate = float(POLYMATH_NEWS_BRIEF_CAUSAL_GATE_MIN_SCORE)
    base_nli = float(POLYMATH_NEWS_BRIEF_CAUSAL_NLI_MIN_SCORE)
    profile = str(POLYMATH_NEWS_BRIEF_SHADOW_CUTOVER_PROFILE or "mild").strip().lower()
    delta_gate = float(POLYMATH_NEWS_BRIEF_SHADOW_CUTOVER_DELTA_CAUSAL_GATE)
    delta_nli = float(POLYMATH_NEWS_BRIEF_SHADOW_CUTOVER_DELTA_NLI)
    if profile == "strict":
        delta_gate = max(delta_gate, 0.07)
        delta_nli = max(delta_nli, 0.05)

    report = shadow_report if isinstance(shadow_report, dict) else {}
    window_ready = bool(report.get("window_ready"))
    warmup_ready = bool(report.get("warmup_ready"))
    if not POLYMATH_NEWS_BRIEF_SHADOW_CUTOVER_ENABLE:
        return {
            "active_profile": "base",
            "causal_gate_min_score": base_gate,
            "causal_nli_min_score": base_nli,
            "macro_overreach_block": bool(POLYMATH_NEWS_BRIEF_CAUSAL_MACRO_OVERREACH_BLOCK),
            "shadow_window_ready": 0,
        }
    if window_ready:
        return {
            "active_profile": f"cutover_{profile}",
            "causal_gate_min_score": round(min(0.85, base_gate + delta_gate), 4),
            "causal_nli_min_score": round(min(0.45, base_nli + delta_nli), 4),
            "macro_overreach_block": True,
            "shadow_window_ready": 1,
        }
    if warmup_ready:
        return {
            "active_profile": f"warmup_{profile}",
            "causal_gate_min_score": round(min(0.85, base_gate + (delta_gate * 0.5)), 4),
            "causal_nli_min_score": round(min(0.45, base_nli + (delta_nli * 0.5)), 4),
            "macro_overreach_block": True,
            "shadow_window_ready": 0,
        }
    return {
        "active_profile": "base",
        "causal_gate_min_score": base_gate,
        "causal_nli_min_score": base_nli,
        "macro_overreach_block": bool(POLYMATH_NEWS_BRIEF_CAUSAL_MACRO_OVERREACH_BLOCK),
        "shadow_window_ready": 0,
    }


def _resolve_core_downgrade_base_cutoffs(*, shadow_report: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    slot_cov = float(POLYMATH_NEWS_BRIEF_CORE_DOWNGRADE_MAX_SLOT_COVERAGE)
    score_margin = float(POLYMATH_NEWS_BRIEF_CORE_DOWNGRADE_SCORE_MARGIN)
    out: Dict[str, Any] = {
        "slot_coverage": round(slot_cov, 3),
        "score_margin": round(score_margin, 3),
        "autotune_applied": 0,
        "autotune_source": "base",
        "autotune_reasons": [],
    }
    enabled = str(os.getenv("POLYMATH_NEWS_BRIEF_CORE_DOWNGRADE_AUTOTUNE_ENABLE", "0") or "0").strip() == "1"
    if not enabled:
        return out

    report: Dict[str, Any] = {}
    if isinstance(shadow_report, dict) and shadow_report:
        report = shadow_report
    else:
        try:
            if NEWS_BRIEF_SHADOW_REPORT_LATEST_PATH.exists():
                loaded = json.loads(NEWS_BRIEF_SHADOW_REPORT_LATEST_PATH.read_text(encoding="utf-8"))
                if isinstance(loaded, dict):
                    report = loaded
        except Exception:
            report = {}
    if not report:
        out["autotune_reasons"] = ["shadow_report_missing"]
        return out

    sample_count = int(report.get("sample_count", 0) or 0)
    min_runs = int(POLYMATH_NEWS_BRIEF_SHADOW_AGG_MIN_RUNS)
    if sample_count < min_runs:
        out["autotune_reasons"] = ["insufficient_window_runs"]
        return out

    hint = report.get("tuning_hint") if isinstance(report.get("tuning_hint"), dict) else {}
    if not hint:
        out["autotune_reasons"] = ["tuning_hint_missing"]
        return out

    try:
        rec_slot_cov = float(hint.get("recommended_core_downgrade_max_slot_coverage", slot_cov) or slot_cov)
        rec_score_margin = float(hint.get("recommended_core_downgrade_score_margin", score_margin) or score_margin)
    except Exception:
        out["autotune_reasons"] = ["tuning_hint_parse_failed"]
        return out
    rec_slot_cov = max(0.0, min(1.0, rec_slot_cov))
    rec_score_margin = max(0.0, min(0.3, rec_score_margin))

    out["slot_coverage"] = round(float(rec_slot_cov), 3)
    out["score_margin"] = round(float(rec_score_margin), 3)
    out["autotune_applied"] = 1
    out["autotune_source"] = "shadow_report"
    hint_reasons = hint.get("reasons") if isinstance(hint.get("reasons"), list) else []
    out["autotune_reasons"] = [str(x) for x in hint_reasons if str(x).strip()][:6]
    return out


def _contains_any(text: str, keywords: List[str]) -> bool:
    return any(k in text for k in keywords)


def _contains_keyword(text: str, keyword: str) -> bool:
    t = str(text or "").lower()
    k = str(keyword or "").lower().strip()
    if not t or not k:
        return False
    # Latin tokens should match word boundaries to avoid false positives (e.g., again -> ai).
    if re.fullmatch(r"[a-z0-9\+\-]{2,}", k):
        return re.search(rf"(?<![a-z0-9]){re.escape(k)}(?![a-z0-9])", t) is not None
    return k in t


def _contains_any_keyword(text: str, keywords: List[str]) -> bool:
    return any(_contains_keyword(text, k) for k in keywords)


def _has_english_lead(text: str) -> bool:
    head = (text or "").strip()[:32]
    return bool(re.match(r"^[A-Za-z]", head))


def _extract_country_scopes(command: str) -> List[str]:
    c = (command or "").lower()
    scopes = []
    if any(k in c for k in ["한국", "국내", "korea", "kr"]):
        scopes.append("kr")
    if any(k in c for k in ["미국", "usa", "us", "u.s"]):
        scopes.append("us")
    if any(k in c for k in ["일본", "japan", "jp"]):
        scopes.append("jp")
    if any(k in c for k in ["중국", "china", "cn"]):
        scopes.append("cn")
    if any(k in c for k in ["러시아", "russia", "ru"]):
        scopes.append("ru")
    if any(k in c for k in ["유럽", "europe", "eu", "유로존"]):
        scopes.append("eu")
    return scopes


def _now_kst() -> datetime:
    return datetime.now(timezone(timedelta(hours=9)))


def _today_kst_str() -> str:
    return _now_kst().strftime("%Y-%m-%d")


def _parse_published_to_kst_date(published: str) -> Optional[str]:
    s = (published or "").strip()
    if not s:
        return None
    try:
        dt = parsedate_to_datetime(s)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone(timedelta(hours=9))).strftime("%Y-%m-%d")
    except Exception:
        pass

    iso = s.replace("Z", "+00:00")
    try:
        dt2 = datetime.fromisoformat(iso)
        if dt2.tzinfo is None:
            dt2 = dt2.replace(tzinfo=timezone.utc)
        return dt2.astimezone(timezone(timedelta(hours=9))).strftime("%Y-%m-%d")
    except Exception:
        pass

    # Fallback: parse textual dates in titles/feeds (e.g., 2026년 2월 19일, 26-02-19, 2월 19일)
    now_kst = _now_kst()
    m1 = re.search(r"(\d{2,4})\s*[년./-]\s*(\d{1,2})\s*[월./-]\s*(\d{1,2})", s)
    if m1:
        try:
            y = int(m1.group(1))
            if y < 100:
                y += 2000
            mm = int(m1.group(2))
            dd = int(m1.group(3))
            dt3 = datetime(y, mm, dd, tzinfo=timezone(timedelta(hours=9)))
            return dt3.strftime("%Y-%m-%d")
        except Exception:
            pass

    m2 = re.search(r"(\d{1,2})\s*월\s*(\d{1,2})\s*일", s)
    if m2:
        try:
            mm = int(m2.group(1))
            dd = int(m2.group(2))
            dt4 = datetime(now_kst.year, mm, dd, tzinfo=timezone(timedelta(hours=9)))
            return dt4.strftime("%Y-%m-%d")
        except Exception:
            pass
    return None


def _extract_outlet_from_title(title: str) -> str:
    t = (title or "").strip()
    if " - " in t:
        return t.rsplit(" - ", 1)[-1].strip()[:60]
    return "unknown"


def _extract_outlet_from_url(url: str) -> str:
    u = (url or "").strip().lower()
    if not u:
        return "unknown"
    try:
        host = re.sub(r"^https?://", "", u).split("/")[0]
        host = host.replace("www.", "").strip()
        return host or "unknown"
    except Exception:
        return "unknown"


def _title_tokens(title: str) -> List[str]:
    txt = re.sub(r"\[[^\]]+\]", " ", _sanitize_title_text(title).lower())
    txt = re.sub(r"[^0-9a-zA-Z가-힣\s]", " ", txt)
    raw = [w.strip() for w in txt.split() if len(w.strip()) >= 2]
    stop = {
        "오늘", "주요", "뉴스", "속보", "단독", "대한", "관련", "대한민국", "미국", "한국", "일본", "중국",
        "the", "and", "for", "with", "from", "this", "that", "news",
    }
    return [w for w in raw if w not in stop][:12]


def _story_key_from_title(title: str) -> str:
    toks = _title_tokens(title)
    if not toks:
        return re.sub(r"\s+", " ", (title or "").strip().lower())[:40]
    return "|".join(toks[:4])


def _has_ai_policy_signal(text: str) -> bool:
    lower = _sanitize_title_text(text).lower()
    direct_terms = [
        "anthropic",
        "openai",
        "government to stop using",
        "정부 사용",
        "사용 중단",
        "행정명령",
    ]
    if any(term in lower for term in direct_terms):
        return True
    ai_terms = [" ai ", "ai ", " ai", "인공지능", "모델", "챗봇", "llm", "gpu"]
    policy_terms = ["금지", "규제", "제한", "사용 금지", "사용 제한", "ban", "restrict", "policy", "regulation"]
    has_ai = any(term in f" {lower} " for term in ai_terms)
    has_policy = any(term in lower for term in policy_terms)
    return has_ai and has_policy


def _raw_story_axis_from_title(title: str) -> str:
    text = _sanitize_title_text(title).lower()
    if _has_ai_policy_signal(text):
        return "ai_policy"
    if (
        any(k in text for k in ["수입", "수출", "무역", "통상", "공급망", "import", "export", "supply chain"])
        and any(k in text for k in ["포럼", "전시", "박람회", "정책", "경쟁력", "회의", "행사", "forum", "expo", "policy"])
        and not any(k in text for k in ["이란", "중동", "전쟁", "제재", "핵", "안보", "war", "iran", "sanction"])
    ):
        return "trade_industry"
    if (
        any(k in text for k in ["부동산", "아파트", "주택", "전세", "월세", "재건축", "재개발", "집값", "매물", "매매", "임대", "분양", "주택시장"])
        and any(k in text for k in ["대통령", "정부", "청와대", "국토부", "시장 정상화", "정상화", "규제", "공급", "대출", "등록임대", "정책"])
    ):
        return "housing_policy"
    if any(k in text for k in ["부동산", "아파트", "주택", "전세", "월세", "재건축", "재개발", "집값", "매물", "매매", "임대", "분양", "주택시장"]):
        return "housing_market"
    if any(k in text for k in ["교민", "안전 최우선", "대책 점검", "보고받", "대응 점검"]):
        return "geo_response"
    if any(k in text for k in ["정부 접수", "정권 교체", "끝나면", "our attack", "regime", "운명 결정", "전멸시킬", "파괴하고", "wipe out", "take over"]):
        return "geo_escalation"
    if any(k in text for k in ["보복", "retaliat"]):
        return "geo_retaliation"
    if any(k in text for k in ["미사일", "방공망", "포착", "intercept"]):
        return "geo_missile"
    if any(k in text for k in ["평화적 해결", "평화적 문제 해결", "평화 해결", "휴전", "중재", "평화 촉구", "해결 촉구", "긴장 완화"]):
        return "geo_diplomacy"
    if any(k in text for k in ["협상", "회담", "talks", "negotiation", "deal", "합의"]):
        return "geo_talks"
    if any(k in text for k in ["이란", "중동", "핵", "제재", "전쟁", "iran", "nuclear", "sanction", "war"]):
        return "geo_general"
    if any(k in text for k in ["빚투", "신용거래", "신용거래잔고", "레버리지", "margin", "credit balance", "leveraged"]):
        return "leverage"
    if any(k in text for k in ["날씨", "비", "눈", "기온", "건조", "한파", "폭설", "태풍", "폭우", "weather", "rain", "snow", "storm"]):
        return "weather"
    return "general"


def _axes_compatible(a: str, b: str) -> bool:
    if a == b:
        return True
    if a == "general" or b == "general":
        return True
    if a.startswith("geo_") and b.startswith("geo_"):
        return False
    return False


def _build_verified_story_groups(items: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    clusters: List[Dict[str, Any]] = []
    for it in items:
        title = (it.get("title") or "").strip()
        if not title:
            continue
        toks = set(_title_tokens(title))
        if not toks:
            toks = set((_story_key_from_title(title) or title[:20]).split("|"))
        outlet = (it.get("outlet") or "unknown").strip().lower()
        axis = _raw_story_axis_from_title(title)
        placed = False
        for c in clusters:
            overlap = len(toks.intersection(c["tokens"]))
            # 제목이 완전 동일하지 않아도 토큰 중첩 2개 이상이면 같은 이슈로 간주
            if overlap >= 2 and _axes_compatible(axis, c["axis"]):
                c["items"].append(it)
                c["tokens"].update(toks)
                if c["axis"] == "general":
                    c["axis"] = axis
                if outlet:
                    c["outlets"].add(outlet)
                placed = True
                break
        if not placed:
            clusters.append({"items": [it], "tokens": set(toks), "outlets": set([outlet] if outlet else []), "axis": axis})

    ranked: List[Dict[str, Any]] = []
    for c in clusters:
        unique_by_title = []
        seen_titles = set()
        for it in c["items"]:
            t = (it.get("title") or "").strip()
            if not t or t in seen_titles:
                continue
            seen_titles.add(t)
            unique_by_title.append(it)
        if not unique_by_title:
            continue
        ranked.append(
            {
                "items": unique_by_title,
                "outlets": sorted(list(c["outlets"])),
                "verified": len(c["outlets"]) >= 2,
                "score": len(c["outlets"]) * 10 + len(unique_by_title),
                "topic_hint": " ".join(list(c["tokens"])[:6]),
                "axis": c.get("axis", "general"),
            }
        )

    ranked.sort(key=lambda x: x["score"], reverse=True)
    return ranked


def _load_smart_lens_context() -> Dict[str, Any]:
    backend_root = Path(__file__).resolve().parents[1]
    library_root = backend_root / "data" / "library"
    lens_snippets: List[Dict[str, str]] = []

    try:
        md_files = sorted(library_root.rglob("*.md"))[:8]
        for p in md_files:
            try:
                txt = p.read_text(encoding="utf-8", errors="ignore")
                snippet = re.sub(r"\s+", " ", txt).strip()[:320]
                if snippet:
                    lens_snippets.append({"file": str(p.relative_to(backend_root)), "snippet": snippet})
            except Exception:
                continue
    except Exception:
        pass

    mem_facts: List[Dict[str, Any]] = []
    past_outcomes: List[Dict[str, Any]] = []
    past_news_titles: List[str] = []
    try:
        from polymath.vault_db import vault

        mem_facts = (vault.list_memory_facts(limit=12) or [])[:12]
        past_outcomes = (vault.get_recent_outcomes(limit=8) or [])[:8]
        recent_news = (vault.get_recent_news(scopes=[], limit=20, max_age_hours=168) or [])[:20]
        for n in recent_news:
            t = (n.get("title") or "").strip()
            if t:
                past_news_titles.append(t[:140])
    except Exception:
        pass

    return {
        "lens_snippets": lens_snippets,
        "memory_facts": mem_facts,
        "past_outcomes": past_outcomes,
        "past_news_titles": past_news_titles,
    }


def _as_float(x: Any, default: float = 0.0) -> float:
    try:
        return float(x)
    except Exception:
        return default


def _extract_outcome_feedback(outcomes: List[Dict[str, Any]]) -> Dict[str, Any]:
    """
    Normalize heterogeneous outcome rows into compact feedback signals.
    """
    rows = outcomes or []
    hit_flags: List[int] = []
    returns: List[float] = []

    bool_keys = ["hit", "is_hit", "win", "is_win", "success", "profitable", "passed"]
    return_keys = ["realized_return", "return", "ret", "pnl_pct", "profit_pct", "roi", "outcome_return", "result"]

    for r in rows:
        if not isinstance(r, dict):
            continue

        hit_found = False
        for k in bool_keys:
            if k in r:
                v = r.get(k)
                if isinstance(v, bool):
                    hit_flags.append(1 if v else 0)
                    hit_found = True
                    break
                if isinstance(v, (int, float)) and not isinstance(v, bool):
                    if abs(float(v)) <= 1:
                        hit_flags.append(1 if float(v) >= 0.5 else 0)
                        hit_found = True
                        break

        ret_val: Optional[float] = None
        for k in return_keys:
            if k in r:
                rv = _as_float(r.get(k), default=0.0)
                if abs(rv) > 2.0 and abs(rv) <= 200.0:
                    rv = rv / 100.0
                ret_val = max(-1.0, min(1.0, rv))
                break

        if ret_val is not None:
            returns.append(ret_val)
            if not hit_found:
                hit_flags.append(1 if ret_val > 0 else 0)

    sample_count = len(hit_flags)
    hit_rate = (sum(hit_flags) / sample_count) if sample_count else 0.5
    avg_return = (sum(returns) / len(returns)) if returns else 0.0

    return {
        "sample_count": sample_count,
        "hit_rate": round(hit_rate, 4),
        "avg_return": round(avg_return, 4),
    }


LOW_QUALITY_TITLE_PATTERNS = [
    r"오늘의?\s*주요뉴스",
    r"\d+부\s+오늘의?\s*주요뉴스",
    r"뉴스브리핑",
    r"헤드라인\s*모음",
    r"오늘장\s*전략",
    r"장전\s*전략",
    r"실시간\s*속보\s*모음",
    r"오늘\s*\(\s*\d+월\s*\d+일\s*\)\s*(유가|원유|wti|브렌트)\s*:\s*(급등|급락|상승|하락|보합)",
    r"(유가|원유|wti|브렌트)\s*:\s*(급등|급락|상승|하락|보합)",
    r"처음\s+본\s+사람",
    r"충격",
    r"믿기\s*힘든",
    r"화제",
    r"누리꾼",
    r"커뮤니티",
    r"sns",
]

CORROBORATION_BANNED_TERMS = [
    "운세", "띠별", "사주", "토정비결", "연애", "남친", "여친", "충격", "썰", "루머", "가십", "연예인",
    "처음 본", "클릭", "조회수", "화제", "짤", "커뮤니티", "sns",
]


TRUSTED_OUTLET_HINTS = [
    "연합뉴스", "로이터", "reuters", "ap", "afp", "bbc", "wsj", "nyt", "ft", "bloomberg", "cnbc",
    "조선", "중앙", "동아", "한겨레", "한국경제", "매일경제", "노컷뉴스", "mbc", "kbs", "sbs", "jtbc",
    "nikkei", "nhk", "voa",
]

NEWS_THEME_KEYWORDS: Dict[str, List[str]] = {
    "자동차관세": ["자동차", "관세"],
    "관세": ["관세", "상호관세", "무역", "수입세"],
    "금리": ["금리", "기준금리", "연준", "국채"],
    "환율": ["환율", "원달러", "엔화", "달러", "외환"],
    "반도체AI": ["반도체", "ai", "chip", "엔비디아", "데이터센터"],
    "에너지": ["유가", "원유", "가스", "에너지", "전력", "opec"],
    "외교안보": ["정상회담", "외교", "제재", "전쟁", "휴전", "안보"],
}

PRIORITY_THEMES = ["자동차관세", "관세", "금리", "환율", "반도체AI", "에너지", "외교안보"]

INVESTMENT_SIGNAL_KEYWORDS = [
    "관세", "무역", "수출", "수입", "제재", "협상", "금리", "연준", "국채", "채권", "물가", "cpi",
    "환율", "달러", "dxy", "원달러", "유가", "원유", "가스", "opec", "반도체", "ai", "chip",
    "capex", "가이던스", "실적", "영업이익", "마진", "수요", "공급", "지수", "코스피", "나스닥",
    "외국인", "순매수", "순매도", "리스크", "정책", "외교", "안보", "iran", "middle east", "troops",
    "military", "ukraine", "nato", "군수지원",
]

INVESTMENT_IRRELEVANT_KEYWORDS = [
    "공연", "콘서트", "예매", "팬미팅", "드라마", "예능", "연예", "가수", "배우", "결혼", "열애",
    "스포츠", "경기 결과", "득점", "승부", "부상", "사망", "체포", "음주운전", "도주", "날씨",
    "운세", "레시피", "맛집", "세금 신고", "리뷰", "쇼핑", "라이프", "패션", "스케이팅", "선수",
    "출렁다리", "재개장", "관광", "축제", "벚꽃", "athlete", "skating",
]

GENERAL_NEWS_HARD_NOISE_KEYWORDS = [
    "운세", "띠별", "사주", "토정비결", "연애", "남친", "여친", "충격", "루머", "가십",
    "클릭", "조회수", "커뮤니티", "sns", "팬미팅", "연예", "예능", "드라마",
]

GENERAL_NEWS_LOCAL_INCIDENT_KEYWORDS = [
    "화재", "사고", "추돌", "폭행", "절도", "도난", "체포", "사망", "살인", "실종",
    "붕괴", "침수", "화재사고", "교통사고", "방화", "검거", "훔친", "붙잡혀", "경찰에 붙잡혀",
    "맨홀", "전력케이블", "구리 케이블", "동케이블",
]

GENERAL_NEWS_BROAD_IMPACT_KEYWORDS = [
    "정부", "정책", "대통령", "국회", "법원", "선거", "노조", "전국", "대규모",
    "경제", "산업", "기업", "실적", "가이던스", "반도체", "ai", "금리", "환율",
    "수출", "고용", "물가", "증시", "외교", "전쟁", "안보", "지진", "태풍",
    "폭설", "항공", "철도", "지하철", "병원", "학교", "재난", "공공",
]

LOW_INFO_FACT_PATTERNS = [
    r"경제\s*현안을\s*보다\s*쉽게\s*풀어보는",
    r"시간입니다",
    r"알아보겠습니다",
    r"전해드립니다",
    r"앵커",
    r"기자",
    r"포스터",
    r"화면출처",
    r"자료사진",
    r"^[가-힣A-Za-z0-9\.\-]{2,12}$",
]

FACT_ACTION_HINTS = [
    "발표", "확정", "검토", "참여", "합의", "인상", "인하", "확대", "축소", "중단", "재개", "승인", "제재",
    "announced", "approved", "plans", "will", "agreed", "raised", "cut", "support", "review",
]

CARD_TRANSLATE_FIELDS = ["headline", "what_happened"]


def _is_trusted_outlet(outlet: str) -> bool:
    o = (outlet or "").lower()
    return any(h.lower() in o for h in TRUSTED_OUTLET_HINTS)


def _is_low_quality_title(title: str) -> bool:
    t = (title or "").strip().lower()
    if not t:
        return True
    for pat in LOW_QUALITY_TITLE_PATTERNS:
        if re.search(pat, t, flags=re.IGNORECASE):
            return True
    if any(bt in t for bt in CORROBORATION_BANNED_TERMS):
        return True
    return False


def _is_english_dominant_headline(title: str) -> bool:
    t = str(title or "").strip()
    if not t:
        return False
    ko_count = len(re.findall(r"[가-힣]", t))
    en_tokens = re.findall(r"[A-Za-z]{3,}", t)
    en_chars = len("".join(en_tokens))
    if ko_count >= 2:
        return False
    if len(en_tokens) >= 5:
        return True
    return ko_count == 0 and en_chars >= 18


def _sanitize_corroboration_query(title: str) -> Optional[str]:
    t = _clean_headline(title or "")
    if _is_low_quality_title(t):
        return None
    t = re.sub(r"[^0-9a-zA-Z가-힣\s]", " ", t)
    toks = [w for w in t.split() if len(w) >= 2]
    toks = [w for w in toks if w.lower() not in {"오늘", "뉴스", "속보", "단독"}]
    if not toks:
        return None
    q = " ".join(toks[:8]).strip()
    if not q or any(bt in q.lower() for bt in CORROBORATION_BANNED_TERMS):
        return None
    return q


def _dedupe_keep_order(values: List[str]) -> List[str]:
    out: List[str] = []
    seen = set()
    for v in values:
        vv = (v or "").strip()
        if not vv or vv in seen:
            continue
        seen.add(vv)
        out.append(vv)
    return out


def _extract_theme_tags(text: str) -> List[str]:
    t = (text or "").lower()
    tags: List[str] = []
    if _contains_keyword(t, "자동차") and _contains_keyword(t, "관세"):
        tags.append("자동차관세")
    for theme, kws in NEWS_THEME_KEYWORDS.items():
        if theme == "자동차관세":
            continue
        if any(_contains_keyword(t, k) for k in kws):
            tags.append(theme)
    return _dedupe_keep_order(tags)


def _normalize_title_key(title: str) -> str:
    t = re.sub(r"\[[^\]]+\]", " ", _sanitize_title_text(title).lower())
    t = re.sub(r"[^0-9a-zA-Z가-힣\s]", " ", t)
    t = re.sub(r"\s+", " ", t).strip()
    return t[:180]


def _sanitize_title_text(text: str) -> str:
    s = unescape(str(text or ""))
    s = re.sub(r"<script[\s\S]*?</script>", " ", s, flags=re.IGNORECASE)
    s = re.sub(r"<style[\s\S]*?</style>", " ", s, flags=re.IGNORECASE)
    s = re.sub(r"<[^>]+>", " ", s)
    s = re.sub(r"https?://\S+", " ", s)
    s = re.sub(r"www\.\S+", " ", s)
    s = re.sub(r"[<>{}\[\]\"'`]", " ", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s


def _strip_key_value_artifact(text: str) -> str:
    s = str(text or "")
    m = re.search(
        r"\bkey\s*:\s*(?P<key>.+?)\s*(?:[,/|]\s*)\bvalue\s*:\s*(?P<value>.+)$",
        s,
        flags=re.IGNORECASE,
    )
    if m:
        key_part = _sanitize_title_text(m.group("key") or "")
        value_part = _sanitize_title_text(m.group("value") or "")
        if value_part and (re.search(r"[가-힣]", value_part) or len(value_part) >= max(8, len(key_part) - 2)):
            s = value_part
        else:
            s = key_part or value_part
    s = re.sub(r"\b(?:key|value)\s*:\s*", " ", s, flags=re.IGNORECASE)
    s = re.sub(r"\s+", " ", s).strip(" ,.")
    return s


def _clean_headline(title: str) -> str:
    t = _strip_key_value_artifact(_sanitize_title_text(title))
    if " - " in t:
        t = t.rsplit(" - ", 1)[0].strip()
    t = re.sub(r"\s+", " ", t).strip()
    return t[:180]


def _extract_outlet(item: Dict[str, Any]) -> str:
    title = str(item.get("title") or "")
    url = str(item.get("url") or item.get("link") or "")
    publisher = str(item.get("publisher") or "").strip()
    if publisher:
        return publisher.strip()
    out1 = _extract_outlet_from_title(title)
    if out1 != "unknown":
        return out1.strip()
    dom = _extract_outlet_from_url(url)
    return dom.strip()


def _classify_region(item: Dict[str, Any]) -> str:
    txt = " ".join(
        [
            str(item.get("query", "")),
            str(item.get("title", "")),
            str(item.get("outlet", "")),
        ]
    ).lower()
    if any(k in txt for k in ["한국", "국내", "코스피", "코스닥", ".kr", "연합뉴스", "조선", "중앙", "동아", "한경"]):
        return "KR"
    if any(k in txt for k in ["미국", "usa", "u.s", "nasdaq", "s&p", "fed", "reuters", "bloomberg", "cnbc"]):
        return "US"
    if any(k in txt for k in ["일본", "japan", "닛케이", "nikkei"]):
        return "JP"
    if any(k in txt for k in ["중국", "china", "상하이", "베이징"]):
        return "CN"
    if any(k in txt for k in ["러시아", "russia", "모스크바"]):
        return "RU"
    if any(k in txt for k in ["유럽", "europe", "eu", "ecb", "영국", "프랑스", "독일"]):
        return "EU"
    return "GLOBAL"


def _infer_topic(title: str, query: str) -> str:
    txt = f"{title} {query}".lower()
    if _contains_any_keyword(txt, ["금리", "채권", "국채", "연준", "fed", "ecb"]):
        return "금리/채권"
    if _contains_any_keyword(txt, ["환율", "달러", "dxy", "원달러"]):
        return "환율"
    if _contains_any_keyword(txt, ["반도체", "ai", "데이터센터", "chip", "semiconductor"]):
        return "기술/반도체"
    if _contains_any_keyword(txt, ["유가", "원유", "가스", "energy", "전력망", "전기요금", "전력수급"]):
        return "에너지"
    if _contains_any_keyword(txt, ["무역", "관세", "제재", "정상회담", "외교"]):
        return "정책/지정학"
    if _contains_any_keyword(txt, ["증시", "주식", "etf", "nasdaq", "kospi"]):
        return "증시"
    return "일반"


def _infer_category(title: str, query: str, topic: str, region: str) -> str:
    q = (query or "").lower()
    txt = f"{title} {query}".lower()
    # Prefer explicit query intent to improve category diversity coverage.
    if _contains_any_keyword(q, ["문화", "예술", "공연", "전시", "영화", "음악", "문학", "축제"]):
        return "문화/예술"
    if _contains_any_keyword(q, ["과학", "기술", "ai", "반도체", "연구", "우주", "바이오"]):
        return "과학/기술"
    if _contains_any_keyword(q, ["정치", "외교", "정부", "국회", "정상회담", "선거"]):
        return "정치"
    if _contains_any_keyword(q, ["사회", "사건", "사고", "치안", "교육", "노동", "복지", "의료"]):
        return "사회"
    if _contains_any_keyword(q, ["경제", "증시", "주식", "etf", "금리", "환율", "무역", "관세"]):
        return "경제"
    if _contains_any_keyword(txt, ["경제", "증시", "주식", "etf", "금리", "환율", "무역", "관세", "물가", "실적", "투자"]):
        return "경제"
    if _contains_any_keyword(txt, ["대통령", "정부", "국회", "정책", "선거", "정상회담", "외교", "장관", "협상"]):
        return "정치"
    if _contains_any_keyword(txt, ["사회", "사건", "사고", "치안", "교육", "노동", "복지", "의료", "재난", "범죄"]):
        return "사회"
    if _contains_any_keyword(txt, ["문화", "예술", "공연", "전시", "영화", "드라마", "음악", "문학", "축제", "박람회"]):
        return "문화/예술"
    if _contains_any_keyword(txt, ["과학", "연구", "기술", "ai", "반도체", "우주", "바이오", "특허"]):
        return "과학/기술"
    if region in {"US", "JP", "CN", "RU", "EU", "GLOBAL"}:
        return "국제"
    if topic in {"금리/채권", "환율", "증시"}:
        return "경제"
    if topic == "정책/지정학":
        return "정치"
    if topic == "기술/반도체":
        return "과학/기술"
    return "국제"


def _needs_korean_translation(text: str) -> bool:
    t = str(text or "").strip()
    if len(t) < 16:
        return False
    if re.match(r"^[\s\"'“”‘’\(\[]*[A-Za-z]", t):
        return True
    alpha = len(re.findall(r"[A-Za-z]", t))
    hangul = len(re.findall(r"[가-힣]", t))
    if alpha < 12:
        return False
    if hangul == 0:
        return True
    return alpha > (hangul * 1.8)


def _safe_json_obj(raw: str) -> Optional[Dict[str, Any]]:
    s = str(raw or "").strip()
    if not s:
        return None
    s = re.sub(r"^```(?:json)?\s*", "", s, flags=re.IGNORECASE).strip()
    s = re.sub(r"\s*```$", "", s).strip()
    start = s.find("{")
    end = s.rfind("}")
    if start < 0 or end <= start:
        return None
    try:
        obj = json.loads(s[start : end + 1])
        return obj if isinstance(obj, dict) else None
    except Exception:
        return None


def _safe_json_list(raw: str) -> Optional[List[Any]]:
    s = str(raw or "").strip()
    if not s:
        return None
    s = re.sub(r"^```(?:json)?\s*", "", s, flags=re.IGNORECASE).strip()
    s = re.sub(r"\s*```$", "", s).strip()
    try:
        obj = json.loads(s)
        if isinstance(obj, list):
            return obj
        if isinstance(obj, dict):
            items = obj.get("items")
            if isinstance(items, list):
                return items
    except Exception:
        pass
    start = s.find("[")
    end = s.rfind("]")
    if start < 0 or end <= start:
        return None
    try:
        obj = json.loads(s[start : end + 1])
        return obj if isinstance(obj, list) else None
    except Exception:
        return None


def _fact_information_score(text: str) -> int:
    t = re.sub(r"\s+", " ", str(text or "").strip())
    if not t:
        return 0
    if any(re.search(p, t, flags=re.IGNORECASE) for p in LOW_INFO_FACT_PATTERNS):
        return 0

    score = 0
    if 24 <= len(t) <= 180:
        score += 1
    if _extract_numeric_signals(t):
        score += 1
    if any(k in t.lower() for k in FACT_ACTION_HINTS):
        score += 1
    if re.search(r"(정부|당국|기업|회사|은행|의회|국회|장관|대통령|연준|중앙은행)", t):
        score += 1
    if len(re.findall(r"\b[A-Z][a-z]{2,}\b", t)) >= 2:
        score += 1
    return score


def _is_investment_irrelevant_story(
    title: str,
    summary: str,
    topic: str,
    category: str,
    theme_tags: Optional[List[str]] = None,
) -> bool:
    txt = f"{title} {summary}".lower()
    tags = theme_tags or []

    score = 0
    if topic in {"금리/채권", "환율", "증시", "정책/지정학", "기술/반도체", "에너지"}:
        score += 3
    if category in {"경제", "정치", "국제"}:
        score += 2
    if any(t in PRIORITY_THEMES for t in tags):
        score += 3

    signal_hits = sum(1 for k in INVESTMENT_SIGNAL_KEYWORDS if _contains_keyword(txt, k))
    score += min(4, signal_hits)

    if any(_contains_keyword(txt, k) for k in INVESTMENT_IRRELEVANT_KEYWORDS):
        score -= 3
    hard_irrelevant = any(
        _contains_keyword(txt, k)
        for k in [
            "skating", "athlete", "공연", "예매", "출렁다리", "재개장", "관광", "축제", "스케이팅",
            "연예", "드라마", "팬미팅", "가수", "배우",
        ]
    )
    if hard_irrelevant and signal_hits <= 1 and not any(t in PRIORITY_THEMES for t in tags):
        return True
    if category in {"문화/예술", "사회"} and signal_hits == 0:
        score -= 2
    if re.search(r"\b(skating|concert|celebrity|recipe|fashion|lifestyle)\b", txt):
        score -= 2

    return score <= 0


def _general_news_relevance_score(
    title: str,
    summary: str,
    topic: str,
    category: str,
    outlet: str = "",
    theme_tags: Optional[List[str]] = None,
) -> int:
    txt = f"{title} {summary}".lower()
    tags = theme_tags or []
    score = 0

    if category in {"경제", "정치", "국제", "과학/기술"}:
        score += 3
    elif category in {"사회", "문화/예술"}:
        score += 1

    if topic in {"금리/채권", "환율", "증시", "정책/지정학", "기술/반도체", "에너지"}:
        score += 2

    if any(t in PRIORITY_THEMES for t in tags):
        score += 2

    if _is_trusted_outlet(outlet):
        score += 1

    score += min(3, sum(1 for k in GENERAL_NEWS_BROAD_IMPACT_KEYWORDS if _contains_keyword(txt, k)))
    score += min(2, sum(1 for k in INVESTMENT_SIGNAL_KEYWORDS if _contains_keyword(txt, k)))

    if any(_contains_keyword(txt, k) for k in GENERAL_NEWS_HARD_NOISE_KEYWORDS):
        score -= 5

    local_incident = any(_contains_keyword(txt, k) for k in GENERAL_NEWS_LOCAL_INCIDENT_KEYWORDS)
    broad_impact = any(_contains_keyword(txt, k) for k in GENERAL_NEWS_BROAD_IMPACT_KEYWORDS)
    if local_incident and not broad_impact:
        score -= 4

    if category == "사회" and local_incident and not broad_impact:
        score -= 2

    return score


def _is_general_news_noise_story(
    *,
    title: str,
    summary: str,
    topic: str,
    category: str,
    outlet: str = "",
    theme_tags: Optional[List[str]] = None,
) -> bool:
    txt = f"{title} {summary}".lower()
    market_link_terms = [
        "유가", "환율", "운임", "원가", "수요", "공급", "실적", "매출", "증시", "주가", "항공주", "물류", "보험", "금리", "관세", "제재",
        "oil", "fx", "fare", "cost", "demand", "supply", "earnings", "sales", "market", "stock", "logistics", "insurance", "rate", "tariff", "sanction",
    ]
    if _is_low_quality_title(title):
        return True
    if any(k in txt for k in ["이시각헤드라인", "헤드라인 ", "headlines", "roundup", "briefing"]):
        return True
    if any(k in txt for k in ["epstein", "hot tub", "엡스타인", "클린턴"]) and not any(
        k in txt for k in ["제재", "관세", "환율", "유가", "sanction", "tariff", "oil", "fx"]
    ):
        return True
    if any(k in txt for k in ["가우디", "반려동물", "pet", "marriage instead", "결혼 대신"]) and not any(
        k in txt for k in ["소비", "매출", "관광", "유통", "sales", "tourism", "consumer"]
    ):
        return True
    if any(k in txt for k in ["국빈 방문", "state visit", "official visit", "순방"]) and not any(
        k in txt
        for k in [
            "투자", "협정", "공급망", "에너지", "방산", "무역", "정상회담",
            "investment", "trade", "summit", "deal", "tariff", "supply chain",
        ]
    ):
        return True
    if (
        any(
            k in txt
            for k in [
                "관광객", "입국", "귀국", "귀국편", "귀환", "철수", "대피", "전세기", "관광객들 귀국길",
                "tourist", "repatriation", "evacuation flight",
            ]
        )
        and not any(k in txt for k in market_link_terms)
    ):
        return True
    if (
        (
            "응시율" in txt
            and any(k in txt for k in ["국가공무원", "지방공무원", "외교관", "5급", "7급", "9급", "공채", "공무원"])
            and any(k in txt for k in ["시험", "1차", "2차", "필기"])
        )
        or any(k in txt for k in ["국가공무원 5급", "외교관 1차 시험", "응시율 67.8"])
    ) and not any(k in txt for k in market_link_terms):
        return True
    if any(k in txt for k in ["징병제", "학생 반대 시위", "청문회장", "입틀막", "왜 죽어야 하나"]) and not any(
        k in txt
        for k in [
            "국방예산", "방산", "군수", "탄약", "유가", "환율", "시장", "주가", "리스크", "oil", "fx", "defense", "budget", "stock",
        ]
    ):
        return True
    if (
        any(k in txt for k in ["쓰레기봉투", "봉투서", "주인을 찾습니다", "분실물", "현금"])
        and any(k in txt for k in ["발견", "습득", "찾습니다", "주인을", "돌려"])
        and not any(
            k in txt
            for k in [
                "증시", "주가", "환율", "유가", "금리", "관세", "제재", "정책", "공급망", "시장", "실적", "매출",
                "stock", "market", "fx", "oil", "rate", "tariff", "sanction", "policy", "supply chain",
            ]
        )
    ):
        return True
    if (
        (re.search(r"징역\\s*\\d+\\s*년", txt) is not None or any(k in txt for k in ["항소포기", "실형 선고"]))
        and not any(
            k in txt
            for k in [
                "시장", "증시", "주가", "환율", "유가", "금리", "관세", "제재", "정책", "공급망", "실적", "매출",
                "market", "stock", "fx", "oil", "rate", "tariff", "sanction", "policy", "supply chain",
            ]
        )
    ):
        return True
    if (
        any(k in txt for k in ["벌금형", "징역형", "실형", "무단 경작", "체포", "검거", "절도", "사기"])
        and not any(
            k in txt
            for k in [
                "증시", "주가", "환율", "유가", "금리", "관세", "제재", "정책", "공급망", "시장", "실적", "매출",
                "stock", "market", "fx", "oil", "rate", "tariff", "sanction", "policy", "supply chain",
            ]
        )
    ):
        return True
    if (
        any(k in txt for k in ["참사", "희생자", "유해", "시신", "사망", "사망자", "추모", "애도", "사고 현장"])
        and not any(
            k in txt
            for k in [
                "증시", "주가", "환율", "유가", "금리", "관세", "제재", "정책", "공급망", "시장", "실적", "매출", "운임", "보험", "재건",
                "stock", "market", "fx", "oil", "rate", "tariff", "sanction", "policy", "supply chain", "earnings", "sales", "insurance",
            ]
        )
    ):
        return True
    if (
        any(k in txt for k in ["부동산", "아파트", "주택", "집값", "매물", "주택시장"])
        and any(k in txt for k in ["대통령", "대통령실", "정부", "청와대", "시장"])
        and any(k in txt for k in ["관심", "배워갈", "배워", "언급", "강조", "평가", "메시지"])
        and not any(k in txt for k in ["공급", "대출", "규제", "세제", "법안", "재건축", "재개발", "정책 발표", "대책"])
    ):
        return True
    if any(_contains_keyword(txt, k) for k in GENERAL_NEWS_HARD_NOISE_KEYWORDS):
        return True
    return _general_news_relevance_score(
        title=title,
        summary=summary,
        topic=topic,
        category=category,
        outlet=outlet,
        theme_tags=theme_tags,
    ) <= 0


async def _translate_card_fields_to_korean(card: Dict[str, Any]) -> Dict[str, Any]:
    original_why = str(card.get("why_important", "")).strip()
    payload = _build_card_translate_payload(card)
    if not payload:
        return card

    def _normalize_fact_sentence(text: str) -> str:
        t = re.sub(r"\s+", " ", str(text or "").strip())
        t = t.replace("US-", "미국 ").replace("US ", "미국 ")
        t = re.sub(r"\s*-\s*", " ", t)
        t = re.sub(r"\.\.+", ".", t).strip()
        if t and t[-1] not in ".?!":
            t += "."
        return t

    def _looks_bad_structured(text: str) -> bool:
        t = str(text or "").strip()
        if not t or len(t) < 14:
            return True
        if _needs_korean_translation(t):
            return True
        if re.search(r"[A-Za-z]{2,}\s*-\s*", t):
            return True
        if t.count("-") >= 2:
            return True
        return False

    async def _direct_translate(text: str) -> str:
        system = (
            "너는 금융 뉴스 번역가다. 원문 사실을 왜곡 없이 한국어로 번역한다. "
            "추가 해석/추가 사실 삽입 금지. 고유명사/브랜드/지명은 영문 표기를 유지한다. "
            "문장은 자연스러운 한국어로 1문장으로 작성하고 하이픈 나열을 쓰지 않는다. "
            "JSON 객체로만 출력한다."
        )
        user = (
            "다음 JSON의 what_happened 값을 한국어로 번역해 같은 키의 JSON 객체만 출력하라.\n"
            f"{json.dumps({'what_happened': text}, ensure_ascii=False)}"
        )
        try:
            raw = await call_role(
                "learner",
                [{"role": "system", "content": system}, {"role": "user", "content": user}],
                temperature=0.1,
            )
            obj = _safe_json_obj(raw)
            if not obj:
                return ""
            out = _normalize_fact_sentence(str(obj.get("what_happened", "")).strip())
            if _looks_bad_structured(out):
                return ""
            return out
        except Exception:
            return ""

    async def _structured_korean_fact(headline: str, fact: str) -> str:
        system = (
            "너는 영어 뉴스 사실을 한국어로 구조화 요약하는 에디터다. "
            "출력은 사실만 사용하고, 추정/과장/새 정보 추가를 금지한다. "
            "형식은 반드시 '주체, 행동, 영향(가능 시)' 순서를 따르며 하이픈 나열을 금지한다."
        )
        user = (
            "다음 영어 사실을 구조화해라.\n"
            "- subject(주체)와 action(행동)은 반드시 채워라.\n"
            "- impact(영향)는 사실 기반으로 가능한 경우에만 채워라.\n"
            "- 고유명사(회사명/기관명/지명)는 영문 표기를 유지하라.\n"
            "- 영어 단어+하이픈 조합(예: US-...)을 쓰지 말고 자연어 문장으로 써라.\n"
            "- 모르는 사실은 추정하지 말고 생략하라.\n"
            "- 출력은 반드시 JSON 객체 하나만: {\"subject\":\"...\",\"action\":\"...\",\"impact\":\"...\"}\n\n"
            f"헤드라인: {headline}\n"
            f"원문 사실: {fact}"
        )
        try:
            raw = await call_role(
                "learner",
                [{"role": "system", "content": system}, {"role": "user", "content": user}],
                temperature=0.1,
            )
            obj = _safe_json_obj(raw)
            if not obj:
                return ""
            subject = str(obj.get("subject", "")).strip()
            action = str(obj.get("action", "")).strip()
            impact = str(obj.get("impact", "")).strip()
            if not subject or not action:
                return ""
            out = f"주체: {subject} / 행동: {action}"
            if impact:
                out += f" / 영향: {impact}"
            out = _normalize_fact_sentence(out)
            if _looks_bad_structured(out):
                return ""
            return out
        except Exception:
            return ""

    system = (
        "너는 금융 뉴스 편집 번역가다. 입력 문장을 사실 왜곡 없이 한국어로 번역한다. "
        "요약/추가 해석/추가 사실 삽입 금지. 고유명사/브랜드/지명은 영문 표기를 유지한다. "
        "결과는 반드시 JSON 객체로만 출력한다."
    )
    user = (
        "다음 JSON 값들을 한국어로 번역하라. 키는 그대로 유지하고 값만 번역하라.\n"
        f"{json.dumps(payload, ensure_ascii=False)}"
    )
    try:
        raw = await call_role(
            "learner",
            [{"role": "system", "content": system}, {"role": "user", "content": user}],
            temperature=0.1,
        )
        obj = _safe_json_obj(raw)
        if not obj:
            return card
        for k, src in payload.items():
            nv = str(obj.get(k, "")).strip()
            if not nv:
                continue
            nv = re.sub(r"\s+", " ", nv).strip()
            if k == "what_happened" and _needs_korean_translation(src):
                hline = str(card.get("headline", "")).strip()
                structured = await _structured_korean_fact(hline, src)
                if structured:
                    nv = structured
                else:
                    direct = await _direct_translate(src)
                    if direct:
                        nv = direct
            if len(nv) >= 6:
                card[k] = nv

        # If why_important remains English, rebuild with a simple Korean action-oriented fallback.
        why_txt = original_why
        wh = str(card.get("what_happened", "")).strip()
        if why_txt and wh and _needs_korean_translation(why_txt):
            wh_lead = wh.rstrip(".!?,;: ")
            card["why_important"] = (
                f"{wh_lead}. 쉽게 말해 이 뉴스가 공식 확인되면 관련 자산 가격이 빠르게 움직일 수 있습니다. "
                "대응은 무리한 추격보다 분할 진입과 손절 기준 점검이 우선입니다."
            )
    except Exception as e:
        print(f"[NewsBrief] card translation skipped: {e}", flush=True)
    return card


def _build_card_translate_payload(card: Dict[str, Any]) -> Dict[str, str]:
    payload: Dict[str, str] = {}
    for k in CARD_TRANSLATE_FIELDS:
        v = str(card.get(k, "")).strip()
        if v and _needs_korean_translation(v):
            payload[k] = v[:600]
    return payload


async def _localize_news_cards_to_korean(cards: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    if os.getenv("POLYMATH_NEWS_FORCE_KOREAN", "1") != "1":
        return cards
    localize_t0 = time.perf_counter()
    localize_budget_sec = float(POLYMATH_NEWS_LOCALIZE_TOTAL_BUDGET_SEC)

    def _localize_budget_exhausted() -> bool:
        return (time.perf_counter() - localize_t0) >= localize_budget_sec

    system = (
        "너는 금융 뉴스 편집 번역가다. 입력 JSON 배열 각 항목의 fields 값을 한국어로 번역한다. "
        "요약/추가 해석/추가 사실 삽입 금지. 고유명사/브랜드/지명은 영문 표기를 유지한다. "
        "반드시 JSON 배열만 출력하고 각 항목의 idx와 fields 키를 유지한다."
    )

    def _apply_cached_translation(payload: Dict[str, str], card: Dict[str, Any]) -> bool:
        if not POLYMATH_NEWS_LOCALIZE_CACHE or not payload:
            return False
        _cache_prune(_NEWS_LOCALIZE_CACHE, POLYMATH_NEWS_LOCALIZE_CACHE_MAX, POLYMATH_NEWS_LOCALIZE_CACHE_TTL_SEC)
        key = _localize_cache_key(payload)
        row = _NEWS_LOCALIZE_CACHE.get(key) or {}
        fields = row.get("fields") if isinstance(row.get("fields"), dict) else {}
        if not fields:
            return False
        applied = 0
        for k in payload.keys():
            nv = str(fields.get(k, "")).strip()
            if len(nv) >= 6:
                card[k] = nv
                applied += 1
        return applied == len(payload)

    def _store_localize_cache(payload: Dict[str, str], translated_fields: Dict[str, str]) -> None:
        if not POLYMATH_NEWS_LOCALIZE_CACHE or not payload or not translated_fields:
            return
        if len(translated_fields) < len(payload):
            return
        _cache_prune(_NEWS_LOCALIZE_CACHE, POLYMATH_NEWS_LOCALIZE_CACHE_MAX, POLYMATH_NEWS_LOCALIZE_CACHE_TTL_SEC)
        key = _localize_cache_key(payload)
        _NEWS_LOCALIZE_CACHE[key] = {"ts": time.time(), "fields": dict(translated_fields)}

    async def _apply_batch_translation(rows: List[Dict[str, Any]]) -> bool:
        if not rows:
            return False
        if _localize_budget_exhausted():
            return False
        user = (
            "다음 JSON 배열의 각 항목에서 idx는 그대로 두고 fields 값만 한국어로 번역하라.\n"
            f"{json.dumps(rows, ensure_ascii=False)}"
        )
        try:
            raw = await asyncio.wait_for(
                call_role(
                    "learner",
                    [{"role": "system", "content": system}, {"role": "user", "content": user}],
                    temperature=0.1,
                ),
                timeout=float(POLYMATH_NEWS_LOCALIZE_BATCH_TIMEOUT_SEC),
            )
            translated_rows = _safe_json_list(raw) or []
            for row in translated_rows:
                if not isinstance(row, dict):
                    continue
                try:
                    idx = int(row.get("idx"))
                except Exception:
                    continue
                if idx < 0 or idx >= len(cards):
                    continue
                fields = row.get("fields")
                if not isinstance(fields, dict):
                    continue
                src_payload = _build_card_translate_payload(cards[idx])
                translated_for_cache: Dict[str, str] = {}
                for key in src_payload.keys():
                    nv = str(fields.get(key, "")).strip()
                    if not nv:
                        continue
                    nv = re.sub(r"\s+", " ", nv).strip()
                    if len(nv) >= 6:
                        cards[idx][key] = nv
                        translated_for_cache[key] = nv
                if translated_for_cache:
                    _store_localize_cache(src_payload, translated_for_cache)
            return True
        except asyncio.TimeoutError:
            print(
                f"[NewsBrief] batch translation timeout: {POLYMATH_NEWS_LOCALIZE_BATCH_TIMEOUT_SEC}s",
                flush=True,
            )
            return False
        except Exception as e:
            print(f"[NewsBrief] batch translation skipped: {e}", flush=True)
            return False

    batch_rows: List[Dict[str, Any]] = []
    for idx, card in enumerate(cards):
        payload = _build_card_translate_payload(card)
        if payload:
            if _apply_cached_translation(payload, card):
                continue
            batch_rows.append({"idx": idx, "fields": payload})

    first_batch_ok = await _apply_batch_translation(batch_rows) if batch_rows else False

    # If the first batch worked but left partial English fields, do one more compact batch pass
    # before falling back to per-card translation calls.
    if first_batch_ok and not _localize_budget_exhausted():
        remain_rows: List[Dict[str, Any]] = []
        for idx, card in enumerate(cards):
            payload = _build_card_translate_payload(card)
            if payload:
                remain_rows.append({"idx": idx, "fields": payload})
        if len(remain_rows) >= 2:
            await _apply_batch_translation(remain_rows)

    # Keep the existing per-card fallback for items the batch did not fully localize.
    for c in cards:
        if _localize_budget_exhausted():
            print(
                f"[NewsBrief] localize budget exhausted: {POLYMATH_NEWS_LOCALIZE_TOTAL_BUDGET_SEC}s",
                flush=True,
            )
            break
        if _build_card_translate_payload(c):
            try:
                before_payload = _build_card_translate_payload(c)
                updated = await asyncio.wait_for(
                    _translate_card_fields_to_korean(c),
                    timeout=float(POLYMATH_NEWS_LOCALIZE_CARD_TIMEOUT_SEC),
                )
                after_payload = _build_card_translate_payload(updated)
                translated_for_cache: Dict[str, str] = {}
                for key in before_payload.keys():
                    if key in after_payload:
                        continue
                    nv = str(updated.get(key, "")).strip()
                    if len(nv) >= 6:
                        translated_for_cache[key] = nv
                if translated_for_cache:
                    _store_localize_cache(before_payload, translated_for_cache)
            except asyncio.TimeoutError:
                print(
                    f"[NewsBrief] per-card translation timeout: {POLYMATH_NEWS_LOCALIZE_CARD_TIMEOUT_SEC}s",
                    flush=True,
                )
    return cards


def _pick_diverse_cards(cards: List[Dict[str, Any]], max_cards: int = 8) -> List[Dict[str, Any]]:
    """
    Category-balanced selection:
    - prioritize one card per key category if available
    - then fill by density score
    """
    if not cards:
        return []
    wanted = ["경제", "정치", "사회", "문화/예술", "과학/기술", "국제"]
    picked: List[Dict[str, Any]] = []
    used_ids = set()

    for cat in wanted:
        cat_cards = [c for c in cards if c.get("category") == cat]
        cat_cards.sort(key=lambda c: (c.get("final_score", 0), c.get("impact_score", 0), c.get("density_score", 0)), reverse=True)
        if cat_cards:
            c = cat_cards[0]
            cid = id(c)
            if cid not in used_ids:
                picked.append(c)
                used_ids.add(cid)
        if len(picked) >= max_cards:
            return picked[:max_cards]

    remain = sorted(cards, key=lambda c: (c.get("final_score", 0), c.get("impact_score", 0), c.get("density_score", 0)), reverse=True)
    for c in remain:
        cid = id(c)
        if cid in used_ids:
            continue
        picked.append(c)
        used_ids.add(cid)
        if len(picked) >= max_cards:
            break
    return picked[:max_cards]


def _merge_similar_groups(groups: List[Dict[str, Any]], min_overlap: int = 3) -> List[Dict[str, Any]]:
    merged: List[Dict[str, Any]] = []
    for g in groups:
        g_items = g.get("items", []) or []
        g_tokens = set()
        for it in g_items:
            g_tokens.update(_title_tokens(str(it.get("title", ""))))
        if not g_tokens:
            g_tokens = set((_story_key_from_title(str((g_items[0] if g_items else {}).get("title", "")))).split("|"))
        placed = False
        for m in merged:
            overlap = len(g_tokens.intersection(m["tokens"]))
            if overlap >= min_overlap and _axes_compatible(str(g.get("axis", "general")), str(m.get("axis", "general"))):
                m["items"].extend(g_items)
                m["tokens"].update(g_tokens)
                if str(m.get("axis", "general")) == "general":
                    m["axis"] = str(g.get("axis", "general"))
                placed = True
                break
        if not placed:
            merged.append({"items": list(g_items), "tokens": set(g_tokens), "axis": str(g.get("axis", "general"))})

    out: List[Dict[str, Any]] = []
    for m in merged:
        uniq_items = []
        seen = set()
        for it in m["items"]:
            key = _normalize_title_key(str(it.get("title", "")))
            if not key or key in seen:
                continue
            seen.add(key)
            uniq_items.append(it)
        outlets = sorted(list({str(it.get("outlet", "")).strip().lower() for it in uniq_items if str(it.get("outlet", "")).strip()}))
        out.append(
            {
                "items": uniq_items,
                "outlets": outlets,
                "verified": len(outlets) >= 2,
                "score": len(outlets) * 10 + len(uniq_items),
                "topic_hint": " ".join(list(m["tokens"])[:6]),
                "axis": str(m.get("axis", "general")),
            }
        )
    out.sort(key=lambda x: x["score"], reverse=True)
    return out


def _dedupe_repeated_tokens(text: str) -> str:
    toks = [t for t in re.split(r"\s+", text.strip()) if t]
    if not toks:
        return ""
    out: List[str] = []
    for t in toks:
        if len(out) >= 2 and out[-1] == t and out[-2] == t:
            continue
        out.append(t)
    joined = " ".join(out)
    # Remove repeated chunks like "A B C A B C"
    for n in [8, 6, 4]:
        words = joined.split()
        if len(words) >= n * 2 and words[:n] == words[n : n * 2]:
            joined = " ".join(words[:n] + words[n * 2 :])
            break
    return re.sub(r"\s+", " ", joined).strip()


def _fact_from_item(it: Dict[str, Any]) -> str:
    title = _clean_headline(str(it.get("title", "")).strip())
    snippet = _sanitize_summary_text(str(it.get("summary", "") or ""), title=title)
    snippet = _dedupe_repeated_tokens(snippet)
    if snippet:
        core = re.split(r"(?<=[\.\!\?])\s+", snippet)[0].strip() or snippet
        if any(re.search(p, core, flags=re.IGNORECASE) for p in LOW_INFO_FACT_PATTERNS):
            core = ""
        if not core:
            core = title
        if len(core) <= 15 and _fact_information_score(core) < 2:
            core = title
        if _fact_information_score(core) < 2 and _fact_information_score(title) >= 2:
            core = title
        core = _shorten_text(core, 120)
        nums = _extract_numeric_signals(f"{title} {snippet}")
        if nums:
            return f"{core} (핵심수치: {', '.join(nums[:2])})"
        if _fact_information_score(core) >= 2:
            return core
        if nums:
            return f"기사 핵심수치: {', '.join(nums[:2])}"
        return core
    nums = _extract_numeric_signals(title)
    if nums:
        return f"기사 핵심수치: {', '.join(nums[:2])}"
    return title


def _fact_duplicate_of_headline(headline: str, fact: str) -> bool:
    head_toks = set(_title_tokens(_clean_headline(headline)))
    fact_toks = set(_title_tokens(_clean_headline(fact)))
    if not head_toks or not fact_toks:
        return False
    overlap = len(head_toks.intersection(fact_toks))
    base = max(1, min(len(head_toks), len(fact_toks)))
    ratio = overlap / base
    return ratio >= 0.6


def _build_next_checks(topic: str, region: str, category: str) -> List[Dict[str, str]]:
    market_reaction = {
        "KR": {
            "indicator": "KOSPI/KOSDAQ + 원/달러",
            "watch": "뉴스 발표 후 1~2거래일에 주가와 환율이 같은 방향으로 크게 움직이는지",
            "meaning": "주가 하락+원/달러 상승이면 위험회피 강화, 주가 상승+원/달러 안정이면 위험선호 회복 신호",
        },
        "US": {
            "indicator": "S&P500/Nasdaq + 미 국채 10Y",
            "watch": "주가와 10년물 금리의 동반 상승/하락 여부",
            "meaning": "주가 약세+금리 하락이면 안전자산 선호, 주가 강세+금리 상승이면 성장 기대 우위",
        },
        "GLOBAL": {
            "indicator": "주요 지수 + 달러인덱스(DXY)",
            "watch": "주식과 달러가 같은 방향인지 반대 방향인지",
            "meaning": "주식 약세+달러 강세면 위험회피 전환, 주식 강세+달러 약세면 위험선호 회복 가능성",
        },
    }.get(
        region,
        {
            "indicator": "주요 지수 + 달러인덱스(DXY)",
            "watch": "발표 후 1~2거래일에 주식/달러 방향이 갈리는지",
            "meaning": "달러 강세가 동반되면 방어적 포지션 필요, 달러 안정이면 이벤트 충격 완화 가능성",
        },
    )

    if category == "정치" or topic == "정책/지정학":
        return [
            {
                "indicator": "정부/당국 공식 발표문",
                "watch": "핵심 조치의 수위·시행시점·예외조항이 실제로 어떻게 적혔는지",
                "meaning": "문구가 강경해지면 긴장 확대 가능성, 완화 표현/유예 조항이 많으면 단기 충격 완화 가능성",
            },
            {
                "indicator": "상대국 대응 일정",
                "watch": "보복조치 발표인지, 협상 재개 발표인지",
                "meaning": "보복조치면 갈등 확산 시나리오, 협상 재개면 리스크 프리미엄 축소 시나리오",
            },
            market_reaction,
        ]
    if topic == "금리/채권":
        return [
            {"indicator": "국채 2Y·10Y 금리", "watch": "발표 직후 금리 급등/급락", "meaning": "긴축/완화 기대 변화와 할인율 재조정"},
            {"indicator": "중앙은행 발언", "watch": "물가·성장 판단 문구 변화", "meaning": "향후 정책 경로(인하/동결/인상) 재평가"},
            market_reaction,
        ]
    if topic == "환율":
        return [
            {"indicator": "달러인덱스(DXY)·원/달러", "watch": "동반 상승/하락 여부", "meaning": "수출입 채산성과 외화자산 민감도 변화"},
            {"indicator": "외국인 현물 수급", "watch": "순매수/순매도 전환", "meaning": "국내 주식시장 자금 유입/이탈 압력"},
            market_reaction,
        ]
    if topic == "기술/반도체":
        return [
            {"indicator": "주요 기업 가이던스", "watch": "CAPEX·수요 전망 상향/하향", "meaning": "밸류체인 실적 추정치 재조정"},
            {"indicator": "반도체 업황지표", "watch": "재고·가격·출하 개선 여부", "meaning": "사이클 회복/둔화 판단의 핵심 근거"},
            market_reaction,
        ]
    if topic == "에너지":
        return [
            {"indicator": "WTI/브렌트", "watch": "배럴당 가격 추세 지속 여부", "meaning": "물가와 비용 민감 업종 마진 변화"},
            {"indicator": "재고·공급 뉴스", "watch": "감산/증산·재고 급증/급감", "meaning": "에너지 가격 변동성 확대/완화"},
            market_reaction,
        ]
    if topic == "증시":
        return [
            {"indicator": "거래대금·시장폭", "watch": "상승 종목수/하락 종목수 확산", "meaning": "지수 반등/하락의 지속 가능성"},
            {"indicator": "외국인/기관 수급", "watch": "순매수 주체의 전환", "meaning": "섹터 로테이션과 단기 추세 전환"},
            market_reaction,
        ]
    if category == "사회":
        return [
            {"indicator": "후속 보도/공식 브리핑", "watch": "사실관계 정정 또는 추가 확인", "meaning": "초기 뉴스 신뢰도 보강/훼손"},
            {"indicator": "관련 통계 발표", "watch": "실물 지표의 동행 여부", "meaning": "심리 이슈가 실제 수요/활동으로 전이되는지 확인"},
            market_reaction,
        ]
    if category == "과학/기술":
        return [
            {"indicator": "실증/도입 발표", "watch": "파일럿에서 상용화 전환", "meaning": "기술 기대가 매출/수익 추정치로 연결"},
            {"indicator": "규제/표준 업데이트", "watch": "허용 범위 확대·축소", "meaning": "시장 규모와 도입 속도 변화"},
            market_reaction,
        ]
    return [
        {"indicator": "공식 확인자료", "watch": "초기 보도와 사실 일치 여부", "meaning": "뉴스 신뢰도 재평가"},
        {"indicator": "후속 시장 반응", "watch": "지수/환율/금리 동행 방향", "meaning": "실제 자금 이동 강도 확인"},
        market_reaction,
    ]


def _next_check_action_hint(topic: str, region: str, category: str, indicator: str, meaning: str) -> str:
    joined = f"{indicator} {meaning}".lower()
    if "원/달러" in indicator or "dxy" in joined or topic == "환율":
        return "원/달러가 급등하면 달러는 한 번에 늘리지 말고 분할로 대응하고, 수입비용 부담이 큰 종목 비중을 먼저 점검하세요."
    if "국채" in indicator or "10y" in joined or "2y" in joined or topic == "금리/채권":
        return "금리가 오르면 성장주 비중을 급하게 늘리지 말고, 현금·단기채 비중을 유지한 뒤 금리 안정 신호가 확인되면 단계적으로 위험자산을 늘리세요."
    if category == "정치" or topic == "정책/지정학":
        return "공식 문구가 강해지면 방어적으로 대응하고, 협상/완화 문구가 나오면 분할로 위험자산 비중을 복원하세요."
    if topic == "기술/반도체":
        return "가이던스가 하향되면 밸류체인 전반을 보수적으로 보고, 수요·재고 지표가 함께 개선될 때만 비중 확대를 검토하세요."
    if topic == "에너지":
        return "유가 급등이 이어지면 비용 민감 업종 비중을 줄이고, 유가 안정 시점에 소비·운송 업종 비중을 재점검하세요."
    if topic == "증시":
        return "지수만 보지 말고 상승 종목 확산이 확인될 때 비중을 늘리고, 소수 대형주만 오르면 추격 매수는 줄이세요."
    return "신호가 확인되기 전에는 비중을 크게 바꾸지 말고 분할 진입으로 대응하세요."


def _format_next_check_line(
    next_checks: List[Dict[str, str]],
    limit: int = 2,
    topic: str = "일반",
    region: str = "GLOBAL",
    category: str = "국제",
) -> str:
    if not next_checks:
        return "-"
    chunks: List[str] = []
    for c in next_checks[:limit]:
        indicator = str(c.get("indicator", "")).strip()
        watch = str(c.get("watch", "")).strip()
        meaning = _explain_terms(str(c.get("meaning", "")).strip())
        action = str(c.get("action", "")).strip() or _next_check_action_hint(
            topic=topic, region=region, category=category, indicator=indicator, meaning=meaning
        )
        action = _explain_terms(action)
        if indicator and watch and meaning:
            chunks.append(f"{indicator}: {watch}. 이렇게 나오면 {meaning}. 대응: {action}")
        elif indicator:
            chunks.append(indicator)
    return " / ".join(chunks) if chunks else "-"


def _build_fact_points(items: List[Dict[str, Any]], max_points: int = 2) -> List[str]:
    points: List[str] = []
    seen = set()
    used_outlets = set()
    for it in items:
        out = str(it.get("outlet", "")).strip().lower()
        if out and out in used_outlets:
            continue
        fp = _fact_from_item(it).strip()
        if not fp:
            continue
        k = fp[:80].lower()
        if k in seen:
            continue
        seen.add(k)
        if out:
            used_outlets.add(out)
        points.append(fp)
        if len(points) >= max_points:
            break
    return points


def _topic_impact_hint(topic: str) -> str:
    if topic == "금리/채권":
        return "금리가 오르면 성장주가 상대적으로 불리해지고, 금리 안정/하락 시 성장주가 다시 유리해질 수 있음"
    if topic == "환율":
        return "원/달러 상승 시 수입비용 부담 기업은 불리하고, 수출 비중 높은 기업은 상대적으로 유리할 수 있음"
    if topic == "기술/반도체":
        return "CAPEX(설비투자)·수요 전망 변화로 반도체 공급망 종목이 함께 재평가될 수 있음"
    if topic == "에너지":
        return "유가 변화가 물가와 기업 비용에 바로 영향을 줘 민감 업종 주가가 크게 흔들릴 수 있음"
    if topic == "정책/지정학":
        return "정책 불확실성이 커지면 위험자산을 피하려는 흐름이 강해져 원/달러·지수 변동이 커질 수 있음"
    if topic == "증시":
        return "지수보다 업종 간 강약이 먼저 갈리며 단기 매매 난도가 올라갈 수 있음"
    return "관련 업종과 시장 심리가 빠르게 흔들릴 수 있어 확인 신호를 보며 대응해야 함"


def _sanitize_summary_text(text: str, title: str = "") -> str:
    s = _strip_key_value_artifact(unescape(str(text or "")))
    s = re.sub(r"<script[\s\S]*?</script>", " ", s, flags=re.IGNORECASE)
    s = re.sub(r"<style[\s\S]*?</style>", " ", s, flags=re.IGNORECASE)
    s = re.sub(r"<[^>]+>", " ", s)
    s = re.sub(r"<a\s+href\s*=\s*['\"]?[^>\s]+", " ", s, flags=re.IGNORECASE)
    s = re.sub(r"https?://\S+", " ", s)
    s = re.sub(r"www\.\S+", " ", s)
    s = re.sub(r"(로이터|연합뉴스|AP|AFP|EPA)\s*=\s*(로이터|연합뉴스|AP|AFP|EPA)\s*(제공|자료사진)?", " ", s, flags=re.IGNORECASE)
    s = re.sub(r"(사진|자료)?\s*=?\s*(연합뉴스|로이터|AP|AFP|EPA)\s*(제공|자료사진)?", " ", s, flags=re.IGNORECASE)
    s = re.sub(r"(포스터|화면)?\s*출처\s*:\s*[^,.;/|]+", " ", s, flags=re.IGNORECASE)
    s = re.sub(r"(포스터|화면)?\s*출처\s*[^\s]{1,30}", " ", s, flags=re.IGNORECASE)
    s = re.sub(r"\(\s*href\s*=\s*[^)]+\)", " ", s, flags=re.IGNORECASE)
    s = re.sub(r"\b(href|target|rel)\s*=\s*['\"][^'\"]+['\"]", " ", s, flags=re.IGNORECASE)
    s = re.sub(r"[<>(){}\[\]\"'`]", " ", s)
    s = re.sub(r"\b(utm_[a-z_]+|oc=\d+|ref=\w+)\b", " ", s, flags=re.IGNORECASE)
    s = re.sub(r"\s+", " ", s).strip()
    t = _clean_headline(title or "")
    if t:
        t_esc = re.escape(t)
        s = re.sub(t_esc, " ", s, flags=re.IGNORECASE)
    s = _strip_key_value_artifact(s)
    s = _dedupe_repeated_tokens(s)
    return s[:320]


def _extract_numeric_signals(text: str) -> List[str]:
    src = str(text or "")
    pats = [
        r"\d+(?:\.\d+)?%",
        r"\d[\d,]*(?:조|억|만)?\s*원",
        r"\d[\d,]*(?:\.\d+)?\s*달러",
        r"\d[\d,]*(?:\.\d+)?\s*bp",
    ]
    out: List[str] = []
    for pat in pats:
        for m in re.findall(pat, src, flags=re.IGNORECASE):
            mm = str(m).strip()
            if mm and mm not in out:
                out.append(mm)
            if len(out) >= 2:
                return out
    return out


def _region_label(region: str) -> str:
    return {"KR": "한국", "US": "미국", "JP": "일본", "CN": "중국", "RU": "러시아", "EU": "유럽", "GLOBAL": "글로벌"}.get(region, "글로벌")


def _topic_target(topic: str) -> str:
    return {
        "금리/채권": "채권시장 금리와 밸류에이션",
        "환율": "수출입 기업 채산성과 외화 민감 자산",
        "기술/반도체": "AI/반도체 밸류체인 수요 기대",
        "에너지": "에너지 비용 민감 업종과 물가 기대",
        "정책/지정학": "정책 리스크 프리미엄과 위험자산 선호",
        "증시": "지수 방향성과 섹터 로테이션",
        "일반": "시장 심리와 관련 업종 기대치",
    }.get(topic, "시장 심리와 관련 업종 기대치")


def _topic_channel(topic: str) -> str:
    return {
        "금리/채권": "정책 기대 -> 국채금리 -> 성장/가치 멀티플",
        "환율": "환율 변동 -> 수입단가/수출채산성 -> 실적 추정치",
        "기술/반도체": "수주/투자 시그널 -> 공급망 가동률 -> 실적 가이던스",
        "에너지": "원자재 가격 -> 비용 압력 -> 마진/물가 경로",
        "정책/지정학": "정책·외교 이벤트 -> 리스크 프리미엄 -> 자금 유입/이탈",
        "증시": "수급 이벤트 -> 지수/섹터 강도 -> 종목 체결 흐름",
        "일반": "이벤트 뉴스 -> 기대/우려 재평가 -> 단기 변동성",
    }.get(topic, "이벤트 뉴스 -> 기대/우려 재평가 -> 단기 변동성")


def _expected_reaction(topic: str, region: str, category: str) -> str:
    if category == "정치" or topic == "정책/지정학":
        if region == "KR":
            return "정책/외교 긴장이 커지면 투자자들이 위험자산을 줄이면서 원/달러는 오르고 국내 지수는 흔들릴 가능성이 큽니다."
        if region == "US":
            return "정책 불확실성이 커지면 주식보다 달러·미 국채 같은 안전자산 선호가 먼저 강해질 수 있습니다."
        return "외교 긴장이 커지면 글로벌 자금이 위험자산 비중을 줄여 시장 변동이 커질 수 있습니다."
    if topic == "금리/채권":
        return "금리가 오르면 먼 미래 이익의 현재 가치가 더 크게 깎여 성장주가 불리해지고, 현재 이익이 안정적인 가치주가 상대적으로 버틸 수 있습니다."
    if topic == "환율":
        return "원/달러가 오르면 수입 원가 부담이 큰 기업은 불리해지고, 달러 매출 비중이 높은 수출 기업은 상대적으로 유리해질 수 있습니다."
    if topic == "기술/반도체":
        return "수요와 CAPEX(설비투자) 전망이 바뀌면 반도체 밸류체인(산업 사슬) 전반의 실적 기대가 함께 조정될 수 있습니다."
    if topic == "에너지":
        return "유가가 크게 움직이면 물가와 기업 비용이 같이 흔들려 항공·화학·운송 같은 비용 민감 업종 전망이 달라질 수 있습니다."
    if topic == "증시":
        return "매수·매도 자금 흐름이 바뀌면 지수보다 업종 간 강약 전환이 먼저 나타날 수 있습니다."
    return "후속 기사로 사실이 확인될수록 심리 변화가 실제 자금 이동으로 이어질 가능성이 커집니다."


def _decision_takeaway(topic: str, region: str, category: str) -> str:
    if category == "정치" or topic == "정책/지정학":
        return "제목만 보고 바로 추격하지 말고 공식 발표문 문구를 먼저 확인하세요. 강경 문구면 방어적으로, 완화 문구면 분할 매수로 접근하는 것이 안전합니다."
    if topic in {"금리/채권", "환율", "에너지"}:
        return "거시 변수 이벤트에서는 한 방향 몰빵보다 비중을 작게 나눠 진입하세요. 손절 기준과 현금 비중을 먼저 정한 뒤 대응하는 게 좋습니다."
    if topic in {"기술/반도체", "증시"}:
        return "지수만 보지 말고 업종 내부에서 돈이 어디로 이동하는지 확인하세요. 확인 신호가 붙을 때만 비중을 늘리고, 없으면 관망 비중을 유지하세요."
    return "초기 보도만으로 결론내리지 말고 후속 확인 신호가 붙을 때까지 소액·분할로 대응하세요."


def _non_obvious_insight(topic: str, region: str, category: str, next_checks: List[Dict[str, str]]) -> str:
    first_indicator = str((next_checks[0].get("indicator") if next_checks else "첫 번째 확인 지표") or "첫 번째 확인 지표")
    if category == "정치" or topic == "정책/지정학":
        return f"놓치기 쉬운 포인트는 사건 자체보다 '{first_indicator}'의 단어 수위입니다. 실제 조치 전에도 문구가 강해지면 시장이 먼저 위험회피로 움직일 수 있습니다."
    if topic == "금리/채권":
        return "금리 이벤트는 발표 직후 10분 움직임보다 다음 1~2거래일 추세가 더 중요합니다. 첫 반응이 바로 되돌려지면 초기 해석이 틀렸을 가능성이 큽니다."
    if topic == "환율":
        return "환율은 단독 숫자보다 주가·채권과 같은 방향으로 움직이는지가 핵심입니다. 같이 움직이지 않으면 일시적 뉴스 노이즈일 가능성이 큽니다."
    if topic == "기술/반도체":
        return "기술 뉴스는 발표보다 CAPEX(설비투자)·재고 같은 실제 숫자가 따라오는지가 핵심입니다. 실물 지표가 안 따라오면 기대만 먼저 반영됐을 수 있습니다."
    if topic == "에너지":
        return "유가 급등 뉴스가 나와도 민감 업종 반응이 제각각이면 공급 충격보다 단기 심리 요인일 수 있습니다. 이때는 과잉 추격보다 확인이 우선입니다."
    if topic == "증시":
        return "지수만 오르고 상승 종목이 넓게 퍼지지 않으면 추세 지속성이 약할 수 있습니다. 지수만 보고 추격하면 손실 위험이 커집니다."
    return "표면 뉴스보다 후속 데이터가 같은 방향을 확인해주는지가 더 중요합니다. 확인 데이터가 없으면 단기 노이즈 가능성을 열어둬야 합니다."


def _explain_terms(text: str) -> str:
    out = str(text or "")
    replacements = [
        ("리스크 프리미엄", "리스크 프리미엄(불확실성 때문에 투자자가 더 요구하는 보상)"),
        ("할인율", "할인율(미래 돈을 현재 가치로 바꿀 때 쓰는 기준 금리)"),
        ("채산성", "채산성(팔아서 남는 수익성)"),
        ("밸류체인", "밸류체인(원재료부터 완제품까지 이어지는 산업 사슬)"),
        ("멀티플", "멀티플(이익 대비 주가가 몇 배인지 보여주는 값)"),
        ("수급", "수급(매수·매도 자금 흐름)"),
        ("CAPEX", "CAPEX(설비투자)"),
    ]
    for term, explained in replacements:
        if term in out and explained not in out:
            out = out.replace(term, explained)
    return out


def _topic_next_signals(topic: str, region: str, category: str) -> List[str]:
    checks = _build_next_checks(topic=topic, region=region, category=category)
    out: List[str] = []
    for c in checks:
        indicator = str(c.get("indicator", "")).strip()
        if indicator and indicator not in out:
            out.append(indicator)
    return out or ["공식 확인 자료", "시장 반응"]


def _impact_score(title: str, summary: str, topic: str, category: str) -> int:
    txt = f"{title} {summary}".lower()
    tags = _extract_theme_tags(txt)
    score = 0
    score += min(42, len(tags) * 12)
    if category in {"경제", "정치"}:
        score += 12
    if topic in {"정책/지정학", "금리/채권", "환율", "증시", "기술/반도체", "에너지"}:
        score += 18
    if any(k in txt for k in ["발표", "확정", "인상", "인하", "재개", "중단", "합의", "제재"]):
        score += 12
    if any(k in txt for k in ["자동차", "관세", "금리", "환율", "반도체", "유가", "정상회담", "수출", "국채"]):
        score += 12
    return min(100, score)


def _cause_confidence_score(
    why_pack: Dict[str, Any],
    facts: List[str],
    evidence_count: int,
    trusted_outlet_count: int,
) -> int:
    cause = str(why_pack.get("cause", "")).strip()
    pathway = str(why_pack.get("pathway", "")).strip()
    result = str(why_pack.get("result", "")).strip()
    why_txt = str(why_pack.get("why", "")).strip()
    nums = _extract_numeric_signals(" ".join(facts or []))

    score = 24.0
    score += min(20.0, evidence_count * 8.0)
    score += min(20.0, trusted_outlet_count * 9.0)
    score += min(16.0, len(facts) * 7.0)
    if len(cause) >= 20:
        score += 6.0
    if len(pathway) >= 14:
        score += 6.0
    if len(result) >= 18:
        score += 6.0
    if nums:
        score += 6.0
    if (
        ("원인:" in why_txt and "경로:" in why_txt and "결과:" in why_txt)
        or ("경로로" in why_txt and "확인" in why_txt)
        or ("확정되면" in why_txt and "그래서" in why_txt)
        or ("쉽게 말해" in why_txt and "대응은" in why_txt)
    ):
        score += 6.0
    return int(max(0.0, min(100.0, score)))


def _impact_reliability_score(
    impact_score: int,
    topic: str,
    category: str,
    evidence_count: int,
    trusted_outlet_count: int,
    priority_story: bool,
) -> int:
    score = (impact_score * 0.48) + min(20.0, evidence_count * 8.0) + min(22.0, trusted_outlet_count * 10.0)
    if category in {"경제", "정치"}:
        score += 5.0
    if topic in {"정책/지정학", "금리/채권", "환율", "증시", "기술/반도체", "에너지"}:
        score += 7.0
    if priority_story:
        score += 6.0
    if evidence_count == 1 and trusted_outlet_count == 0:
        score -= 12.0
    return int(max(0.0, min(100.0, score)))


def _shorten_text(s: str, n: int = 72) -> str:
    t = re.sub(r"\s+", " ", str(s or "").strip())
    if len(t) <= n:
        return t
    return t[: n - 1].rstrip() + "…"


def _build_causal_flow(topic: str, region: str, category: str, facts: List[str]) -> Dict[str, str]:
    rlab = _region_label(region)
    lead_fact = _sanitize_title_text((facts[0] if facts else "").strip())
    lead_fact = re.sub(r"\s+", " ", lead_fact)[:120]
    cause = lead_fact or f"{rlab} {category} 분야에서 당일 핵심 이벤트가 확인되었습니다."
    pathway = _topic_channel(topic)
    result = f"{_topic_target(topic)}에 단기 가격/심리 변동을 만들 수 있습니다."
    if category == "정치":
        result = "정책 기대와 리스크 프리미엄 변화로 자산 선호가 빠르게 이동할 수 있습니다."
    if category == "사회":
        result = "소비 심리와 현장 운영 지표 변화로 관련 업종 기대치가 조정될 수 있습니다."
    if category == "문화/예술":
        result = "콘텐츠/관광/소비 수요 경로를 통해 연관 산업의 단기 기대를 바꿀 수 있습니다."
    if category == "과학/기술":
        result = "기술 채택 속도와 공급망 기대치 변화로 밸류에이션 재평가가 발생할 수 있습니다."
    return {"cause": cause, "pathway": pathway, "result": result}


def _build_why_important(topic: str, region: str, category: str, facts: List[str]) -> Dict[str, Any]:
    base_checks = _build_next_checks(topic=topic, region=region, category=category)
    next_checks: List[Dict[str, str]] = []
    for c in base_checks:
        cc = dict(c)
        cc["action"] = _next_check_action_hint(
            topic=topic,
            region=region,
            category=category,
            indicator=str(cc.get("indicator", "")),
            meaning=str(cc.get("meaning", "")),
        )
        next_checks.append(cc)
    next_signals = _topic_next_signals(topic, region, category)
    flow = _build_causal_flow(topic=topic, region=region, category=category, facts=facts)
    raw = " ".join(facts or [])
    nums = _extract_numeric_signals(raw)
    num_txt = f" 참고 수치: {', '.join(nums[:2])}." if nums else ""
    cause_short = _shorten_text(flow["cause"], 110).rstrip(".!?,;: ")
    reaction = _expected_reaction(topic=topic, region=region, category=category)
    takeaway = _decision_takeaway(topic=topic, region=region, category=category)
    why = f"{cause_short}. 쉽게 말해 {reaction} 대응은 {takeaway}"
    if next_signals:
        if len(next_signals) >= 2:
            why += f" 우선 {next_signals[0]}와 {next_signals[1]}부터 확인하세요."
        else:
            why += f" 우선 {next_signals[0]}를 확인하세요."
    if num_txt:
        why += num_txt
    why = _explain_terms(_dedupe_repeated_tokens(why))
    insight = _non_obvious_insight(topic=topic, region=region, category=category, next_checks=next_checks)
    if category == "사회":
        insight = "후속 통계가 동행하면 단순 이슈가 아닌 실물 변화 신호로 해석할 수 있습니다."
    elif category == "문화/예술":
        insight = "참여/수요 지표가 붙으면 관련 업종의 실매출 신호로 전환될 수 있습니다."
    insight = _explain_terms(insight) + " 흐름: 사건 → 가격/심리 변화 → 자금 이동 → 비중 조절."
    next_check_line = _format_next_check_line(next_checks, limit=2, topic=topic, region=region, category=category)
    return {
        "why": why,
        "insight": insight,
        "next_signals": next_signals,
        "next_checks": next_checks,
        "next_check_line": next_check_line,
        "cause": flow["cause"],
        "pathway": flow["pathway"],
        "result": flow["result"],
    }


GENERIC_NEWS_RENDER_PHRASES = [
    "후속 기사로 사실이 확인될수록",
    "실제 자금 이동으로 이어질 가능성",
    "후속 확인 신호에 따라",
    "하루짜리 뉴스가 아니라",
    "공식 확인자료와",
    "유가나 달러 반응",
    "불확실성의 방향",
    "관련 업종과 시장 심리",
    "단기 가격/심리 변동",
]

ENGLISH_ENTITY_STOPWORDS = {
    "today", "global", "official", "officials", "signal", "signals", "amid", "risk", "risks",
    "market", "policy", "inflation", "update", "breaking", "live", "news", "korean", "chipmakers",
    "keeps", "higher", "lower", "jumps", "rises", "plans", "plan", "warns", "warn",
}

ENGLISH_ENTITY_ALLOWLIST = {
    "fed", "opec", "wti", "brent", "cpi", "ppi", "usd", "krw", "fx", "hbm", "ai",
}


def _story_entity_tokens(text: Any, limit: int = 6) -> List[str]:
    raw = _sanitize_title_text(str(text or "").strip())
    toks = re.findall(r"[0-9A-Za-z가-힣]{2,}", raw)
    out: List[str] = []
    seen = set()
    stop = {"오늘", "뉴스", "발표", "전망", "관련", "정부", "시장", "간담회", "긴급", "위키피디아", "캡처", "자료", "사진"}
    for tok in toks:
        token = tok.strip(" ,.;:()[]{}\"'")
        if not token or token in stop:
            continue
        lower = token.lower()
        if re.fullmatch(r"[A-Za-z]{2,}", token):
            if lower in ENGLISH_ENTITY_STOPWORDS:
                continue
            if lower not in ENGLISH_ENTITY_ALLOWLIST and not token[:1].isupper():
                continue
            if lower not in ENGLISH_ENTITY_ALLOWLIST and len(token) <= 3:
                continue
        if len(token) < 2:
            continue
        if lower in seen:
            continue
        seen.add(lower)
        out.append(token)
        if len(out) >= limit:
            break
    return out


def _news_event_id_seed(card: Dict[str, Any]) -> str:
    if not isinstance(card, dict):
        return ""
    headline = re.sub(r"\s+", " ", str(card.get("headline") or "").strip()).lower()
    topic = re.sub(r"\s+", " ", str(card.get("topic") or "").strip()).lower()
    category = re.sub(r"\s+", " ", str(card.get("category") or "").strip()).lower()
    first_fact = ""
    facts = card.get("facts") if isinstance(card.get("facts"), list) else []
    for row in facts:
        txt = re.sub(r"\s+", " ", str(row or "").strip()).lower()
        if txt:
            first_fact = txt
            break
    if not first_fact:
        first_fact = re.sub(r"\s+", " ", str(card.get("what_happened") or "").strip()).lower()
    return "|".join([headline[:180], topic[:80], category[:80], first_fact[:220]])


def _ensure_news_card_event_id(card: Dict[str, Any]) -> str:
    if not isinstance(card, dict):
        return ""
    existing = str(card.get("event_id") or "").strip()
    if existing:
        return existing
    seed = _news_event_id_seed(card)
    if not seed:
        seed = f"fallback|{int(time.time() * 1000)}"
    digest = hashlib.sha1(seed.encode("utf-8")).hexdigest()[:14]
    event_id = f"NE-{digest}"
    card["event_id"] = event_id
    return event_id


def _collect_news_event_ids(cards: List[Dict[str, Any]], limit: int = 64) -> List[str]:
    out: List[str] = []
    seen: set[str] = set()
    for card in (cards or []):
        if not isinstance(card, dict):
            continue
        event_id = _ensure_news_card_event_id(card)
        if not event_id or event_id in seen:
            continue
        seen.add(event_id)
        out.append(event_id)
        if len(out) >= max(1, int(limit)):
            break
    return out


def _normalized_event_id_list(values: Any, limit: int = 128) -> List[str]:
    out: List[str] = []
    seen: set[str] = set()
    for raw in (values if isinstance(values, list) else []):
        token = str(raw or "").strip()
        if not token or token in seen:
            continue
        seen.add(token)
        out.append(token)
        if len(out) >= max(1, int(limit)):
            break
    return out


def _evaluate_news_binding_invariants(
    *,
    selected_event_ids: Any,
    structured_event_ids: Any,
    final_rendered_event_ids: Any,
    top_summary_anchor_event_id: Any,
    action_source_event_ids: Any,
    binding_mismatch_count: int = 0,
    entity_alignment_fail_count: int = 0,
    binding_fail_reasons: Optional[List[str]] = None,
) -> Dict[str, Any]:
    selected_ids = _normalized_event_id_list(selected_event_ids)
    structured_ids = _normalized_event_id_list(structured_event_ids)
    rendered_ids = _normalized_event_id_list(final_rendered_event_ids)
    action_ids = _normalized_event_id_list(action_source_event_ids)
    anchor_id = str(top_summary_anchor_event_id or "").strip()

    selected_set = set(selected_ids)
    structured_set = set(structured_ids)
    rendered_set = set(rendered_ids)
    action_set = set(action_ids)

    selected_structured_set_match = selected_set == structured_set
    selected_rendered_set_match = selected_set == rendered_set
    selected_structured_order_match = selected_ids == structured_ids
    selected_rendered_order_match = selected_ids == rendered_ids
    rendered_outside_selected = [eid for eid in rendered_ids if eid not in selected_set]
    action_outside_rendered = [eid for eid in action_ids if eid not in rendered_set]
    summary_anchor_match = bool(rendered_ids) and bool(anchor_id) and anchor_id == rendered_ids[0]

    fail_reasons: List[str] = []
    if not selected_structured_set_match:
        fail_reasons.append("selected_structured_set_mismatch")
    if not selected_rendered_set_match:
        fail_reasons.append("selected_rendered_set_mismatch")
    # Order mismatch is tracked as a diagnostic metric, but does not by itself
    # hard-fail the briefing contract when set-level identity is preserved.
    if rendered_outside_selected:
        fail_reasons.append("rendered_outside_selected")
    if not summary_anchor_match:
        fail_reasons.append("summary_anchor_mismatch")
    if action_outside_rendered:
        fail_reasons.append("action_outside_rendered")
    if int(binding_mismatch_count or 0) > 0:
        fail_reasons.append("binding_mismatch_count")
    if int(entity_alignment_fail_count or 0) > 0:
        fail_reasons.append("entity_alignment_fail_count")
    for reason in (binding_fail_reasons or []):
        token = str(reason or "").strip()
        if token and token not in fail_reasons:
            fail_reasons.append(token)

    invariant_failed = bool(fail_reasons)
    return {
        "selected_event_ids": selected_ids,
        "structured_event_ids": structured_ids,
        "final_rendered_event_ids": rendered_ids,
        "top_summary_anchor_event_id": anchor_id,
        "action_source_event_ids": action_ids,
        "selected_structured_set_match": 1 if selected_structured_set_match else 0,
        "selected_rendered_set_match": 1 if selected_rendered_set_match else 0,
        "selected_structured_order_match": 1 if selected_structured_order_match else 0,
        "selected_rendered_order_match": 1 if selected_rendered_order_match else 0,
        "summary_anchor_match": 1 if summary_anchor_match else 0,
        "rendered_outside_selected_event_ids": rendered_outside_selected,
        "action_outside_rendered_event_ids": action_outside_rendered,
        "binding_mismatch_count": int(binding_mismatch_count or 0),
        "entity_alignment_fail_count": int(entity_alignment_fail_count or 0),
        "fail_reasons": fail_reasons,
        "invariant_failed": 1 if invariant_failed else 0,
    }


def _decide_news_output_mode(
    *,
    semantic_core_cards: int,
    validated_core_count: int,
    validated_watch_count: int,
    slot_reference_coverage: float,
    contract_chain_valid_ratio: float,
    contract_typed_sentence_ratio: float,
    binding_report: Optional[Dict[str, Any]] = None,
    enforce_hard_contract: bool = True,
) -> Dict[str, Any]:
    report = binding_report if isinstance(binding_report, dict) else {}
    reasons: List[str] = []
    hard_fail = False

    binding_mismatch_count = int(report.get("binding_mismatch_count", 0) or 0)
    entity_alignment_fail_count = int(report.get("entity_alignment_fail_count", 0) or 0)
    binding_fail_reasons = [str(x) for x in (report.get("fail_reasons") or []) if str(x).strip()]
    if enforce_hard_contract and binding_mismatch_count > 0:
        reasons.append("binding_mismatch_count")
        hard_fail = True
    if enforce_hard_contract and entity_alignment_fail_count > 0:
        reasons.append("entity_alignment_fail_count")
        hard_fail = True
    if enforce_hard_contract and binding_fail_reasons:
        reasons.extend([x for x in binding_fail_reasons if x not in reasons])
        hard_fail = True
    core_context = int(semantic_core_cards) > 0 or int(validated_core_count) > 0
    if enforce_hard_contract and core_context and float(slot_reference_coverage) == 0.0:
        reasons.append("slot_reference_zero")
        hard_fail = True
    if enforce_hard_contract and core_context and float(contract_chain_valid_ratio) == 0.0:
        reasons.append("contract_chain_zero")
        hard_fail = True
    if enforce_hard_contract and core_context and float(contract_typed_sentence_ratio) == 0.0:
        reasons.append("contract_typed_zero")
        hard_fail = True

    if hard_fail:
        return {
            "output_mode": "fail_closed",
            "normal_core_allowed": 0,
            "hard_fail": 1,
            "reasons": reasons,
        }

    normal_core_allowed = (
        int(validated_core_count) >= 1
        and int(semantic_core_cards) >= 1
        and float(slot_reference_coverage) >= 0.8
        and float(contract_chain_valid_ratio) >= 0.8
        and float(contract_typed_sentence_ratio) >= 0.8
        and int(report.get("invariant_failed", 0) or 0) == 0
    )
    if normal_core_allowed:
        return {
            "output_mode": "core",
            "normal_core_allowed": 1,
            "hard_fail": 0,
            "reasons": [],
        }

    if int(semantic_core_cards) == 0 and int(validated_watch_count) >= 1 and int(report.get("invariant_failed", 0) or 0) == 0:
        return {
            "output_mode": "watch_only",
            "normal_core_allowed": 0,
            "hard_fail": 0,
            "reasons": [],
        }

    degraded_reasons: List[str] = []
    if float(slot_reference_coverage) < 0.8:
        degraded_reasons.append("slot_reference_low")
    if float(contract_chain_valid_ratio) < 0.8:
        degraded_reasons.append("contract_chain_valid_low")
    if float(contract_typed_sentence_ratio) < 0.8:
        degraded_reasons.append("contract_typed_sentence_low")
    if int(report.get("invariant_failed", 0) or 0) == 1 and not degraded_reasons:
        degraded_reasons.append("binding_invariant_warning")
    return {
        "output_mode": "degraded",
        "normal_core_allowed": 0,
        "hard_fail": 0,
        "reasons": degraded_reasons,
    }


def _card_story_keywords(card: Dict[str, Any], limit: int = 8) -> List[str]:
    headline = str(card.get("headline") or "").strip()
    facts = [str(x or "").strip() for x in (card.get("facts") or []) if str(x or "").strip()]
    topic = str(card.get("topic") or "").strip()
    axis = _story_event_axis(card)
    flags = _story_flags(card)
    keywords: List[str] = []
    keywords.extend(_story_entity_tokens(headline, limit=5))
    for fact in facts[:2]:
        keywords.extend(_story_entity_tokens(fact, limit=4))
    for tag in (card.get("theme_tags") or [])[:3]:
        tag_s = str(tag or "").strip()
        if tag_s:
            keywords.append(tag_s)
            for piece in re.split(r"[\\/·,&+]+", tag_s):
                piece_s = str(piece or "").strip()
                if piece_s and piece_s != tag_s:
                    keywords.append(piece_s)
    if axis == "ai_policy":
        keywords.extend(["AI", "계약", "감시", "가이드라인"])
    if axis == "geo_talks":
        keywords.extend(["협력", "발표문", "후속 일정"])
    if axis == "trade_industry":
        keywords.extend(["수입", "공급망", "통상", "원가", "정책"])
    if axis in {"geo_attack", "geo_retaliation", "geo_escalation", "geo_missile"}:
        keywords.extend(["중동", "유가", "위험회피", "확전"])
    if flags["geo"]:
        keywords.extend(["중동", "지정학", "유가", "달러", "위험회피"])
    if flags["housing"]:
        keywords.extend(["공시가격", "보유세", "거래량", "매물"])
    if flags["semi"]:
        keywords.extend(["반도체", "수요", "가이던스", "재고"])
    if topic:
        keywords.append(topic)
        for piece in re.split(r"[\\/·,&+]+", topic):
            piece_s = str(piece or "").strip()
            if piece_s and piece_s != topic:
                keywords.append(piece_s)
    uniq: List[str] = []
    seen = set()
    for kw in keywords:
        key = str(kw).strip().lower()
        if not key or key in seen:
            continue
        seen.add(key)
        uniq.append(str(kw).strip())
        if len(uniq) >= limit:
            break
    return uniq


def _text_keyword_hit_count(text: Any, keywords: List[str]) -> int:
    line = str(text or "").lower()
    hits = 0
    for kw in keywords:
        token = str(kw or "").strip().lower()
        if token and token in line:
            hits += 1
    return hits


def _generic_phrase_count(text: Any) -> int:
    line = str(text or "").strip().lower()
    return sum(1 for phrase in GENERIC_NEWS_RENDER_PHRASES if phrase in line)


def _card_specificity_score(card: Dict[str, Any]) -> int:
    keywords = _card_story_keywords(card, limit=8)
    if not keywords:
        return 0
    headline = str(card.get("headline") or "").strip()
    fact_blob = " ".join([str(x or "").strip() for x in (card.get("facts") or [])[:2]])
    why = str(card.get("why_important") or "").strip()
    result = str(card.get("result") or "").strip()
    score = 18.0
    score += min(26.0, _text_keyword_hit_count(headline, keywords) * 7.0)
    score += min(24.0, _text_keyword_hit_count(fact_blob, keywords) * 6.0)
    score += min(18.0, _text_keyword_hit_count(why, keywords) * 4.0)
    score += min(14.0, _text_keyword_hit_count(result, keywords) * 3.0)
    return int(max(0.0, min(100.0, score)))


def _card_generic_penalty(card: Dict[str, Any]) -> int:
    why = str(card.get("why_important") or "").strip()
    insight = str(card.get("insight") or "").strip()
    result = str(card.get("result") or "").strip()
    total = _generic_phrase_count(why) + _generic_phrase_count(insight) + _generic_phrase_count(result)
    return min(100, total * 16)


def _build_what_happened(headline: str, facts: List[str]) -> str:
    head = _shorten_text(_clean_headline(headline), 70)
    if not facts:
        return "기사 본문 기준의 핵심 사실 확인이 필요합니다."

    cleaned_facts: List[str] = []
    for f in facts:
        ff = _sanitize_title_text(str(f or "").strip())
        ff = re.sub(r"\(핵심수치:\s*[^)]+\)", "", ff).strip()
        ff = _shorten_text(ff, 100)
        if not ff:
            continue
        if head and _fact_duplicate_of_headline(head, ff):
            continue
        cleaned_facts.append(ff)

    if cleaned_facts:
        scored = sorted(cleaned_facts, key=lambda x: (_fact_information_score(x), len(x)), reverse=True)
        if _fact_information_score(scored[0]) >= 2:
            return scored[0]

    nums = _extract_numeric_signals(" ".join(facts or []))
    if nums:
        return f"기사 핵심수치: {', '.join(nums[:2])}"
    if head and _fact_information_score(head) >= 2:
        return _shorten_text(head, 96)
    return "제목 외 핵심 사실은 기사 본문 추가 확인이 필요합니다."


def _structured_impact_hint(topic: str, category: str, region: str) -> str:
    if category == "정치" or topic == "정책/지정학":
        if region == "KR":
            return "긴장 확대 시 원/달러 상승·국내지수 변동성 확대 가능, 완화 문구 나오면 반대 흐름 가능"
        return "정책 불확실성이 커지면 위험자산 회피가 강해질 수 있음"
    if topic == "금리/채권":
        return "금리 상승 시 성장주 불리·가치주 상대 강세 가능, 금리 안정 시 반대 가능"
    if topic == "환율":
        return "원/달러 상승 시 수입비용 부담 기업 불리, 수출 비중 기업 상대 유리 가능"
    if topic == "기술/반도체":
        return "수요·CAPEX(설비투자) 전망 변화로 반도체 공급망 종목 재평가 가능"
    if topic == "에너지":
        return "유가 변동으로 물가와 비용 민감 업종 수익 전망이 빠르게 바뀔 수 있음"
    if topic == "증시":
        return "매수·매도 자금 흐름 변화로 섹터 순환이 빨라질 수 있음"
    return "후속 확인 신호에 따라 심리 변화가 실제 자금 이동으로 이어질 수 있음"


def _build_what_happened_struct(headline: str, what_happened: str, topic: str, category: str, region: str) -> Dict[str, str]:
    raw = re.sub(r"\s+", " ", str(what_happened or "").strip())
    if not raw:
        raw = _clean_headline(headline)

    # Parse existing label format if already present.
    m_label = re.search(
        r"주체:\s*(?P<subject>.+?)\s*/\s*행동:\s*(?P<action>.+?)(?:\s*/\s*영향:\s*(?P<impact>.+))?$",
        raw,
    )
    if m_label:
        subject = _shorten_text(str(m_label.group("subject") or "").strip(), 48)
        action = _shorten_text(str(m_label.group("action") or "").strip(), 110)
        impact = _shorten_text(str(m_label.group("impact") or "").strip(), 98) if m_label.group("impact") else ""
        if subject and action:
            return {"subject": subject, "action": action, "impact": impact or _structured_impact_hint(topic, category, region)}

    sent = re.split(r"(?<=[\.\!\?])\s+", raw)[0].strip() or raw
    sent = sent.rstrip(".!?,;: ").strip()
    subject = ""
    action = sent

    # Korean particle split: "미국은 ...", "정부가 ..."
    m_kr = re.match(r"^(?P<subject>.{1,32}?(?:은|는|이|가))\s+(?P<action>.+)$", sent)
    if m_kr:
        subject = m_kr.group("subject").strip()
        action = m_kr.group("action").strip()
    else:
        # Headline prefix or first tokens fallback
        head = _clean_headline(headline)
        if "," in head:
            subject = head.split(",", 1)[0].strip()
        elif "…" in head:
            subject = head.split("…", 1)[0].strip()
        else:
            toks = [w for w in head.split() if w][:4]
            subject = " ".join(toks).strip() or "핵심 주체"
        if action == subject:
            action = sent if sent else head

    subject = _shorten_text(subject or "핵심 주체", 48)
    action = _shorten_text(action or _clean_headline(headline), 112)
    impact = _structured_impact_hint(topic, category, region)
    return {"subject": subject, "action": action, "impact": impact}


def _format_what_happened_struct_line(structured: Dict[str, str]) -> str:
    subject = _shorten_text(str(structured.get("subject", "")).strip() or "핵심 주체", 48)
    action = _shorten_text(str(structured.get("action", "")).strip() or "핵심 행동 확인 필요", 112)
    impact = _shorten_text(str(structured.get("impact", "")).strip() or "후속 확인 신호에 따라 영향 재평가", 108)
    return f"주체: {subject} / 행동: {action} / 영향: {impact}"


def _refresh_card_fact_structure(card: Dict[str, Any]) -> None:
    headline = str(card.get("headline", "")).strip()
    what_happened = str(card.get("what_happened", "")).strip()
    topic = str(card.get("topic", "일반"))
    category = str(card.get("category", "국제"))
    region = str(card.get("region", "GLOBAL"))
    structured = _build_what_happened_struct(
        headline=headline,
        what_happened=what_happened,
        topic=topic,
        category=category,
        region=region,
    )
    card["what_happened_struct"] = structured
    card["what_happened_line"] = _format_what_happened_struct_line(structured)


def _build_source_compact_line(refs: List[Dict[str, Any]]) -> str:
    outlets = _dedupe_keep_order([str(r.get("outlet", "")).strip() for r in refs if str(r.get("outlet", "")).strip()])
    if not outlets:
        return "출처 없음"
    names = " / ".join(outlets[:3])
    more = f" 외 {len(outlets) - 3}" if len(outlets) > 3 else ""
    return f"{len(outlets)}개 출처 · {names}{more}"


def _apply_automl_ranking(cards: List[Dict[str, Any]], enabled: Optional[bool] = None) -> List[Dict[str, Any]]:
    if not cards:
        return cards
    if enabled is None:
        enabled = os.getenv("POLYMATH_AUTOML_NEWS_ENABLE", "0") == "1"
    if not enabled:
        return cards
    try:
        from tools.automl_ranker import rank_news_cards

        ranked = rank_news_cards(cards)
        return ranked if ranked else cards
    except Exception as e:
        print(f"[AutoML] ranking skipped: {e}", flush=True)
        return cards


def _apply_automl_idea_ranking(idea_cards: List[Dict[str, Any]], context: Optional[Dict[str, Any]] = None) -> List[Dict[str, Any]]:
    if not idea_cards:
        return idea_cards
    if os.getenv("POLYMATH_AUTOML_IDEA_ENABLE", "0") != "1":
        return idea_cards
    try:
        from tools.automl_ranker import rank_stock_idea_cards

        ranked = rank_stock_idea_cards(idea_cards, context=context or {})
        return ranked if ranked else idea_cards
    except Exception as e:
        print(f"[AutoML] idea ranking skipped: {e}", flush=True)
        return idea_cards


def _passes_quality_gate(card: Dict[str, Any]) -> bool:
    if card.get("confidence") != "high":
        return False
    if _is_low_quality_title(str(card.get("headline", ""))):
        return False
    if len(card.get("evidence_ids", []) or []) < 2:
        return False
    if len(card.get("facts", []) or []) < 2:
        return False
    if int(card.get("trusted_outlet_count", 0)) < 1:
        return False
    what_happened = str(card.get("what_happened", "")).strip()
    if len(what_happened) < 14:
        return False
    if _fact_information_score(what_happened) < 2:
        return False
    why = str(card.get("why_important", "")).strip()
    if len(why) < 36:
        return False
    if len(str(card.get("cause", "")).strip()) < 10:
        return False
    if len(str(card.get("pathway", "")).strip()) < 10:
        return False
    if len(str(card.get("result", "")).strip()) < 10:
        return False
    if _as_float(card.get("cause_confidence_score", 50), default=50.0) < 32:
        return False
    if _as_float(card.get("impact_reliability_score", 50), default=50.0) < 32:
        return False
    if int(card.get("specificity_score", 0) or 0) < 34:
        return False
    if int(card.get("generic_penalty", 0) or 0) > 48:
        return False
    return True


def _corroborate_group_via_rss(headline: str, max_items: int = 12) -> List[Dict[str, Any]]:
    """
    Additional corroboration pass for low-confidence stories.
    Uses only Google RSS (no paid/API key dependency).
    """
    try:
        from tools.news_harvester import NewsHarvester

        h = _clean_headline(headline)
        q_seed = _sanitize_corroboration_query(h)
        if not q_seed:
            return []
        toks = _title_tokens(h)
        q1 = q_seed[:80]
        q2 = " ".join([w for w in toks[:6] if len(w) >= 2]) if toks else q_seed[:50]
        queries = [q1]
        if q2 and q2 != q1:
            queries.append(q2)
        harvester = NewsHarvester(
            queries=queries,
            per_query=8,
            use_search_boost=False,
            use_broad_boost=False,
            use_public_rss=False,
        )
        out = harvester.harvest(keywords=None)
        items = harvester.news or []
        merged: List[Dict[str, Any]] = []
        seen = set()
        for n in items:
            t = _sanitize_title_text((n.get("title") or "").strip())
            if not t or _is_low_quality_title(t):
                continue
            k = _normalize_title_key(t)
            if k in seen:
                continue
            seen.add(k)
            merged.append(
                {
                    "title": t,
                    "url": (n.get("url") or "").strip(),
                    "outlet": _extract_outlet(n),
                    "published": (n.get("published") or n.get("published_at") or "").strip(),
                    "summary": _sanitize_summary_text((n.get("summary") or "").strip()),
                    "query": (n.get("query") or "").strip(),
                    "source_type": "corroboration",
                    "report": out,
                }
            )
            if len(merged) >= max_items:
                break
        return merged
    except Exception:
        return []


async def _corroborate_group_via_rss_async(headline: str, max_items: int = 12) -> Tuple[List[Dict[str, Any]], bool]:
    clean_headline = _clean_headline(headline or "")
    if not clean_headline:
        return [], False
    cache_key = _corroborate_cache_key(clean_headline, max_items=max_items)
    if POLYMATH_NEWS_CORROBORATE_CACHE:
        _cache_prune(
            _NEWS_CORROBORATE_CACHE,
            POLYMATH_NEWS_CORROBORATE_CACHE_MAX,
            POLYMATH_NEWS_CORROBORATE_CACHE_TTL_SEC,
        )
        row = _NEWS_CORROBORATE_CACHE.get(cache_key) or {}
        cached_rows = row.get("rows")
        if isinstance(cached_rows, list) and cached_rows:
            return [dict(x) for x in cached_rows if isinstance(x, dict)], False
    try:
        rows = await asyncio.wait_for(
            asyncio.to_thread(_corroborate_group_via_rss, clean_headline, max_items),
            timeout=float(POLYMATH_NEWS_CORROBORATE_TIMEOUT_SEC),
        )
        resolved_rows = [dict(x) for x in (rows or []) if isinstance(x, dict)]
        if POLYMATH_NEWS_CORROBORATE_CACHE and resolved_rows:
            _cache_prune(
                _NEWS_CORROBORATE_CACHE,
                POLYMATH_NEWS_CORROBORATE_CACHE_MAX,
                POLYMATH_NEWS_CORROBORATE_CACHE_TTL_SEC,
            )
            _NEWS_CORROBORATE_CACHE[cache_key] = {"ts": time.time(), "rows": resolved_rows}
        return resolved_rows, False
    except asyncio.TimeoutError:
        print(f"[NewsBrief] corroboration timeout: {POLYMATH_NEWS_CORROBORATE_TIMEOUT_SEC}s", flush=True)
        return [], True
    except Exception as e:
        print(f"[NewsBrief] corroboration skipped: {e}", flush=True)
        return [], False


def detect_intent(command: str) -> Literal["chat", "news", "emergence", "analysis"]:
    raw = (command or "").strip().lower()
    if not raw:
        return "chat"

    compact = re.sub(r"[\s\W_]+", "", raw)
    smalltalk = {"안녕", "안녕하세요", "ㅎㅇ", "하이", "반가워", "고마워", "감사", "hello", "hi", "hey"}
    if compact in smalltalk:
        return "chat"

    analysis_terms = ["연관", "상관", "인과", "유사", "과거에", "비슷한 사례", "relationship", "correlation", "causal"]
    emergence_terms = ["창발", "아이디어", "가설", "전략", "포트폴리오", "리밸런싱", "종목 추천", "감리", "시나리오"]
    news_terms = ["뉴스", "헤드라인", "기사", "브리핑", "속보", "시장동향", "오늘 뉴스", "news"]

    if _contains_any(raw, analysis_terms):
        return "analysis"
    if _contains_any(raw, emergence_terms):
        return "emergence"
    if _contains_any(raw, news_terms):
        return "news"
    if "날씨" in raw or "기온" in raw or "weather" in raw:
        return "chat"
    return "chat"


def is_simple_greeting(command: str) -> bool:
    c = re.sub(r"[!?.\s]+", "", (command or "").lower())
    return c in {"안녕", "안녕하세요", "ㅎㅇ", "하이", "hello", "hi", "hey"}


CITY_COORDS: Dict[str, Dict[str, float]] = {
    "서울": {"lat": 37.5665, "lon": 126.9780},
    "부산": {"lat": 35.1796, "lon": 129.0756},
    "대구": {"lat": 35.8722, "lon": 128.6025},
    "인천": {"lat": 37.4563, "lon": 126.7052},
    "광주": {"lat": 35.1595, "lon": 126.8526},
    "대전": {"lat": 36.3504, "lon": 127.3845},
    "울산": {"lat": 35.5384, "lon": 129.3114},
    "제주": {"lat": 33.4996, "lon": 126.5312},
    "수원": {"lat": 37.2636, "lon": 127.0286},
}


def _is_weather_query(command: str) -> bool:
    c = (command or "").lower()
    return any(k in c for k in ["날씨", "기온", "비", "눈", "강수", "weather", "temperature"])


def _extract_city(command: str) -> Optional[str]:
    for city in CITY_COORDS.keys():
        if city in (command or ""):
            return city
    return None


async def _fetch_weather_evidence(city: str) -> Dict[str, Any]:
    coord = CITY_COORDS[city]
    url = (
        "https://api.open-meteo.com/v1/forecast"
        f"?latitude={coord['lat']}&longitude={coord['lon']}"
        "&current=temperature_2m,precipitation,weather_code"
        "&daily=precipitation_probability_max,weather_code"
        "&timezone=auto&forecast_days=1"
    )
    async with httpx.AsyncClient(timeout=12) as client:
        r = await client.get(url)
        r.raise_for_status()
        data = r.json()

    cur = (data.get("current") or {})
    daily = (data.get("daily") or {})
    pops = daily.get("precipitation_probability_max") or []
    pop = pops[0] if isinstance(pops, list) and pops else None
    return {
        "city": city,
        "temperature_2m": cur.get("temperature_2m"),
        "precipitation": cur.get("precipitation"),
        "weather_code": cur.get("weather_code"),
        "precipitation_probability_max": pop,
        "observed_at": cur.get("time"),
        "source": "open-meteo",
    }


def _build_default_news_queries(command: str) -> List[str]:
    scope_name = {
        "kr": "한국",
        "us": "미국",
        "jp": "일본",
        "cn": "중국",
        "ru": "러시아",
        "eu": "유럽",
    }
    cat_terms = ["경제", "정치", "사회", "문화 예술", "과학 기술"]
    base_global = [
        "오늘 한국 경제 뉴스",
        "오늘 한국 정치 뉴스",
        "오늘 한국 사회 뉴스",
        "오늘 한국 문화 예술 뉴스",
        "오늘 한국 과학 기술 뉴스",
        "오늘 글로벌 경제 뉴스",
        "오늘 글로벌 정치 뉴스",
        "오늘 글로벌 사회 뉴스",
        "오늘 글로벌 문화 예술 뉴스",
        "오늘 글로벌 과학 기술 뉴스",
    ]
    base_priority = [
        "오늘 한국 자동차 관세 뉴스",
        "오늘 미국 자동차 관세 뉴스",
        "오늘 일본 자동차 관세 뉴스",
        "오늘 한국 부동산 정책 뉴스",
        "오늘 한국 금리 환율 뉴스",
        "오늘 미국 금리 환율 뉴스",
        "오늘 한국 반도체 AI 뉴스",
        "오늘 미국 반도체 AI 뉴스",
        "오늘 글로벌 에너지 유가 뉴스",
        "오늘 글로벌 외교 안보 뉴스",
    ]
    scopes = _extract_country_scopes(command)
    raw = (command or "").lower()
    user_priority: List[str] = []
    if "관세" in raw or "자동차" in raw:
        user_priority += ["오늘 한국 자동차 관세 뉴스", "오늘 미국 자동차 관세 뉴스", "오늘 일본 관세 뉴스"]
    if any(k in raw for k in ["금리", "연준", "국채", "환율", "달러"]):
        user_priority += ["오늘 한국 금리 환율 뉴스", "오늘 미국 금리 환율 뉴스"]
    if any(k in raw for k in ["부동산", "아파트", "주택", "전세", "월세", "집값", "매물", "청약", "재건축", "재개발"]):
        user_priority += ["오늘 한국 부동산 정책 뉴스"]
    if any(k in raw for k in ["반도체", "ai", "chip", "엔비디아"]):
        user_priority += ["오늘 한국 반도체 AI 뉴스", "오늘 미국 반도체 AI 뉴스"]
    if any(k in raw for k in ["유가", "원유", "에너지", "가스"]):
        user_priority += ["오늘 글로벌 에너지 유가 뉴스"]
    if any(k in raw for k in ["외교", "정상회담", "제재", "전쟁"]):
        user_priority += ["오늘 글로벌 외교 안보 뉴스"]

    if not scopes:
        # 기본값: 오늘의 뉴스 = 국내+해외 + 카테고리 다양성
        return _dedupe_keep_order(base_global + base_priority + user_priority)

    selected: List[str] = []
    for s in scopes:
        nm = scope_name.get(s)
        if not nm:
            continue
        for c in cat_terms:
            selected.append(f"오늘 {nm} {c} 뉴스")
        selected += [
            f"오늘 {nm} 자동차 관세 뉴스",
            f"오늘 {nm} 부동산 정책 뉴스",
            f"오늘 {nm} 금리 환율 뉴스",
            f"오늘 {nm} 반도체 AI 뉴스",
            f"오늘 {nm} 에너지 뉴스",
            f"오늘 {nm} 외교 안보 뉴스",
        ]

    # 범위를 좁혀도 국제 축은 유지
    if "kr" in scopes and len(scopes) == 1:
        selected += ["오늘 미국 주요 뉴스", "오늘 일본 주요 뉴스", "오늘 국제 뉴스"]
    return _dedupe_keep_order(selected + user_priority) or _dedupe_keep_order(base_global + base_priority)


def _compact_news_brief_queries(command: str, queries: List[str]) -> List[str]:
    limit = max(4, _env_int("POLYMATH_NEWS_BRIEF_QUERY_LIMIT", 8))
    deduped = _dedupe_keep_order(queries or [])
    if len(deduped) <= limit:
        return deduped

    raw = (command or "").lower()
    if any(k in raw for k in ["관세", "자동차", "금리", "환율", "달러", "반도체", "ai", "chip", "유가", "에너지", "외교", "전쟁"]):
        return deduped[:limit]

    preferred_terms = [
        "한국 경제",
        "한국 정치",
        "한국 부동산 정책",
        "글로벌 경제",
        "한국 금리 환율",
        "한국 반도체 AI",
        "글로벌 에너지 유가",
        "글로벌 외교 안보",
        "한국 사회",
    ]
    selected: List[str] = []
    for term in preferred_terms:
        for q in deduped:
            if term in q and q not in selected:
                selected.append(q)
                break
        if len(selected) >= limit:
            break

    return _dedupe_keep_order(selected + deduped)[:limit]


async def run_simple_chat(command: str, pinned: str) -> str:
    if is_simple_greeting(command):
        return "안녕하세요! 무엇을 도와드릴까요? 일반 대화, 뉴스 브리핑, 창발 아이디어, 연관성 분석 중 원하는 방식으로 말씀해 주세요."

    if _is_weather_query(command):
        city = _extract_city(command)
        if not city:
            return "근거 기반으로 날씨를 답변하려면 도시명이 필요합니다. 예: '서울 오늘 날씨 알려줘'."
        try:
            wx = await _fetch_weather_evidence(city)
            temp = wx.get("temperature_2m")
            pop = wx.get("precipitation_probability_max")
            obs = wx.get("observed_at")
            return f"{city} 현재 기온은 {temp}도이며, 오늘 최대 강수확률은 {pop}%입니다. (근거: Open-Meteo, 관측시각 {obs})"
        except Exception as e:
            return f"실시간 날씨 근거 수집에 실패해 답변을 보류합니다. 원인: {e}"

    system = (
        "너는 한국어로만 답하는 근거 중심 비서다. "
        "추정 수치/사실을 만들지 말고, 불확실하면 불확실하다고 분명히 말하라. "
        "사실성 질문은 반드시 근거와 날짜를 명시하고, 근거가 없으면 답변을 보류하라."
    )
    user = f"사용자 요청: {command}\n추가 맥락: {pinned or '(없음)'}"
    answer = await call_role(
        "learner",
        [{"role": "system", "content": system}, {"role": "user", "content": user}],
        temperature=0.2,
    )
    if _has_english_lead(answer):
        answer = await call_role(
            "learner",
            [
                {"role": "system", "content": "항상 한국어로만 자연스럽게 답하라."},
                {"role": "user", "content": f"다음을 의미를 바꾸지 말고 한국어로만 다시 써라:\n{answer}"},
            ],
            temperature=0.1,
        )
    return answer


async def _polish_with_learner(
    text: str,
    *,
    instruction: str,
    max_chars: int = 3200,
) -> str:
    raw = str(text or "").strip()
    if not POLYMATH_LEARNER_POLISH_ENABLE or not raw:
        return raw
    clipped = _trim_text_block(raw, max_chars)
    cache_key = _polish_cache_key(instruction, clipped)
    if POLYMATH_LEARNER_POLISH_CACHE:
        _cache_prune(_LEARNER_POLISH_CACHE, POLYMATH_LEARNER_POLISH_CACHE_MAX, POLYMATH_LEARNER_POLISH_CACHE_TTL_SEC)
        row = _LEARNER_POLISH_CACHE.get(cache_key) or {}
        cached_text = str(row.get("text", "")).strip()
        if cached_text:
            return cached_text
    try:
        polished = await asyncio.wait_for(
            call_role(
                "learner",
                [
                    {
                        "role": "system",
                        "content": (
                            "너는 한국어 편집자다. 새로운 사실을 추가하지 말고, 기존 정보만 더 자연스럽고 "
                            "인과가 보이게 다시 쓴다. 마크다운 구조와 숫자/고유명사는 유지한다."
                        ),
                    },
                    {
                        "role": "user",
                        "content": f"[편집 지시]\n{instruction}\n\n[원문]\n{clipped}",
                    },
                ],
                temperature=0.15,
            ),
            timeout=float(POLYMATH_LEARNER_POLISH_TIMEOUT_SEC),
        )
        polished = str(polished or "").strip()
        resolved = polished or raw
        if POLYMATH_LEARNER_POLISH_CACHE and resolved:
            _cache_prune(_LEARNER_POLISH_CACHE, POLYMATH_LEARNER_POLISH_CACHE_MAX, POLYMATH_LEARNER_POLISH_CACHE_TTL_SEC)
            _LEARNER_POLISH_CACHE[cache_key] = {"ts": time.time(), "text": resolved}
        return resolved
    except asyncio.TimeoutError:
        print(f"[LearnerPolish] timeout: {POLYMATH_LEARNER_POLISH_TIMEOUT_SEC}s", flush=True)
        return raw
    except Exception as e:
        print(f"[LearnerPolish] skipped: {e}", flush=True)
        return raw


async def _ensure_korean_news_summary(text: str, *, timeout_sec: float = 16.0) -> str:
    raw = str(text or "").strip()
    if not raw:
        return raw
    if not _has_english_lead(raw) and not _needs_korean_translation(raw):
        return raw
    clipped = _trim_text_block(raw, 5200)
    try:
        rewritten = await asyncio.wait_for(
            call_role(
                "learner",
                [
                    {
                        "role": "system",
                        "content": (
                            "너는 금융 뉴스 한국어 편집자다. 입력의 사실/수치/고유명사/마크다운 구조를 유지한 채 "
                            "영어 문장을 자연스러운 한국어로만 바꿔라. 새 사실 추가/삭제 금지."
                        ),
                    },
                    {
                        "role": "user",
                        "content": f"다음 텍스트를 한국어로만 다시 써라:\n\n{clipped}",
                    },
                ],
                temperature=0.05,
            ),
            timeout=float(timeout_sec),
        )
        resolved = str(rewritten or "").strip()
        return resolved or raw
    except asyncio.TimeoutError:
        print(f"[NewsBrief] summary korean rewrite timeout: {timeout_sec}s", flush=True)
        return raw
    except Exception as e:
        print(f"[NewsBrief] summary korean rewrite skipped: {e}", flush=True)
        return raw


def _korean_summary_fallback_from_news_digest(news_digest: Dict[str, Any]) -> str:
    if not isinstance(news_digest, dict):
        return ""
    cards = news_digest.get("cards") if isinstance(news_digest.get("cards"), list) else []
    if not cards:
        return ""
    stats = news_digest.get("stats") if isinstance(news_digest.get("stats"), dict) else {}
    covered_categories = stats.get("covered_categories") if isinstance(stats.get("covered_categories"), list) else []
    covered_themes = stats.get("covered_themes") if isinstance(stats.get("covered_themes"), list) else []
    missing_categories = stats.get("missing_categories") if isinstance(stats.get("missing_categories"), list) else []
    today_kst = str(news_digest.get("date_kst") or _today_kst_str())
    try:
        payload = _build_structured_news_summary_payload(
            today_kst=today_kst,
            final_cards=[c for c in cards if isinstance(c, dict)],
            covered_categories=[str(x) for x in covered_categories],
            covered_themes=[str(x) for x in covered_themes],
            missing_categories=[str(x) for x in missing_categories],
        )
        return str(payload.get("text") or "").strip()
    except Exception:
        return ""


async def _ensure_korean_news_summary_strict(
    text: str,
    *,
    fallback_text: str = "",
    timeout_sec: float = 16.0,
) -> Tuple[str, bool, bool]:
    raw = str(text or "").strip()
    if not raw:
        return raw, False, False
    first = await _ensure_korean_news_summary(raw, timeout_sec=timeout_sec)
    if first and not (_has_english_lead(first) or _needs_korean_translation(first)):
        return first, first != raw, False

    second = first
    try:
        retried = await asyncio.wait_for(
            call_role(
                "learner",
                [
                    {
                        "role": "system",
                        "content": (
                            "너는 한국어 편집자다. 출력은 한국어만 허용된다. "
                            "영어 문장, 영어 소제목, 영어 불릿을 모두 자연스러운 한국어로 바꿔라. "
                            "새 사실 추가/삭제 금지."
                        ),
                    },
                    {
                        "role": "user",
                        "content": f"다음 텍스트를 한국어로만 다시 써라:\n\n{_trim_text_block(first, 5200)}",
                    },
                ],
                temperature=0.03,
            ),
            timeout=float(timeout_sec),
        )
        second = str(retried or "").strip() or first
    except Exception:
        second = first

    if second and not (_has_english_lead(second) or _needs_korean_translation(second)):
        return second, second != raw, False

    fb = str(fallback_text or "").strip()
    if fb:
        fb2 = fb
        if _has_english_lead(fb2) or _needs_korean_translation(fb2):
            fb2 = await _ensure_korean_news_summary(fb2, timeout_sec=timeout_sec)
        if fb2 and not (_has_english_lead(fb2) or _needs_korean_translation(fb2)):
            return fb2, fb2 != raw, True
    return second, second != raw, False


def _brief_trim_line(text: Any, max_len: int = 120) -> str:
    t = re.sub(r"\s+", " ", str(text or "")).strip()
    if len(t) <= max_len:
        return t
    return t[:max_len].rstrip(" ,.;:") + "..."


def _brief_tokens(text: Any) -> set:
    t = re.sub(r"\[[^\]]*\]", " ", str(text or "").lower())
    t = re.sub(r"[^0-9a-z가-힣\s]", " ", t, flags=re.IGNORECASE)
    toks = [x for x in re.split(r"\s+", t) if len(x) >= 2]
    return set(toks[:24])


def _brief_line_similarity(a: Any, b: Any) -> float:
    ta = _brief_tokens(a)
    tb = _brief_tokens(b)
    if not ta or not tb:
        return 0.0
    inter = len(ta.intersection(tb))
    denom = max(1, min(len(ta), len(tb)))
    return float(inter) / float(denom)


def _brief_unique_lines(lines: List[str], max_items: int, threshold: float = 0.74) -> List[str]:
    out: List[str] = []
    for raw in lines:
        line = _brief_trim_line(raw, 160)
        if not line:
            continue
        if any(_brief_line_similarity(line, x) >= threshold for x in out):
            continue
        out.append(line)
        if len(out) >= max_items:
            break
    return out


def _brief_what_line(card: Dict[str, Any]) -> str:
    line = str(card.get("what_happened_line") or "").strip()
    if line:
        return line
    ws = card.get("what_happened_struct") if isinstance(card.get("what_happened_struct"), dict) else {}
    if ws:
        try:
            return _format_what_happened_struct_line(ws)
        except Exception:
            pass
    return str(card.get("what_happened") or card.get("summary") or "").strip()


def _friendly_sentence(text: str) -> str:
    s = re.sub(r"\s+", " ", str(text or "").strip())
    if not s:
        return ""
    if s[-1] not in ".!?":
        s += "."
    return s


def _friendly_card_read_line(card: Dict[str, Any]) -> str:
    headline = _brief_trim_line(str(card.get("headline") or "").strip(), 72)
    what_line = _brief_trim_line(_brief_what_line(card), 120)
    why_line = _brief_trim_line(str(card.get("why_important") or card.get("insight") or "").strip(), 110)
    connect_line = _brief_trim_line(str(card.get("market_impact_path") or "").strip(), 90)

    parts: List[str] = []
    if headline:
        parts.append(_friendly_sentence(f"{headline} 소식이 나왔습니다"))
    elif what_line:
        parts.append(_friendly_sentence(what_line))

    if what_line and headline and headline not in what_line:
        parts.append(_friendly_sentence(f"일단 {what_line} 정도로 보면 됩니다"))

    if why_line:
        parts.append(_friendly_sentence(f"그런데 포인트는 {why_line}"))
    if connect_line and connect_line != "-":
        parts.append(_friendly_sentence(f"그래서 {connect_line} 흐름까지 같이 보면 됩니다"))
    return " ".join([p for p in parts if p]).strip()


def _friendly_watch_line(card: Dict[str, Any], checks: Optional[List[str]] = None) -> str:
    collected: List[str] = []
    next_line = str(card.get("next_check_line") or "").strip()
    if next_line:
        collected.append(next_line)
    for item in (checks or []):
        text = str(item or "").strip()
        if text:
            collected.append(text)
    for item in (card.get("next_signals") or [])[:2]:
        text = str(item or "").strip()
        if text:
            collected.append(text)
    picked = _brief_unique_lines(collected, max_items=2, threshold=0.76)
    if not picked:
        return "내일은 후속 기사와 공식 발표가 실제로 이어지는지만 보면 됩니다."
    if len(picked) == 1:
        return _friendly_sentence(f"내일은 {picked[0]}만 보면 됩니다")
    return _friendly_sentence(f"내일은 {picked[0]}와 {picked[1]} 같이 보면 됩니다")


def _friendly_watch_fragment(card: Dict[str, Any], checks: Optional[List[str]] = None) -> str:
    collected: List[str] = []
    next_line = str(card.get("next_check_line") or "").strip()
    if next_line:
        collected.append(next_line)
    for item in (checks or []):
        text = str(item or "").strip()
        if text:
            collected.append(text)
    for item in (card.get("next_signals") or [])[:2]:
        text = str(item or "").strip()
        if text:
            collected.append(text)
    picked = _brief_unique_lines(collected, max_items=2, threshold=0.76)
    if not picked:
        return ""
    if len(picked) == 1:
        return _friendly_sentence(f"지금은 {picked[0]}만 확인하면 됩니다")
    return _friendly_sentence(f"지금은 {picked[0]}와 {picked[1]}를 같이 보면 됩니다")


def _brief_plain_what_line(card: Dict[str, Any]) -> str:
    raw = str(card.get("what_happened") or card.get("summary") or "").strip()
    if raw:
        return _brief_trim_line(raw, 150)
    line = _brief_trim_line(_brief_what_line(card), 150)
    if not line:
        return ""
    line = re.sub(r"주체:\s*", "", line)
    line = re.sub(r"\s*/\s*행동:\s*", ", ", line)
    line = re.sub(r"\s*/\s*영향:\s*", ", ", line)
    return _brief_trim_line(line, 150)


def _friendly_join_checks(checks: List[str]) -> str:
    cleaned = [str(x or "").strip() for x in checks if str(x or "").strip()]
    if not cleaned:
        return ""
    if len(cleaned) == 1:
        return cleaned[0]
    return f"{cleaned[0]}, {cleaned[1]}"


def _friendly_check_focus(item: str) -> str:
    text = _brief_trim_line(str(item or "").strip(), 120)
    if not text:
        return ""
    lower = text.lower()
    if "정부 규제 문구" in text or "기업 사용 제한 범위" in text or "관련 종목 변동성" in text:
        return text
    if "정부 대응 수위" in text or "교민 안전 조치" in text or "보복 실행 여부" in text:
        return text
    if "추가 미사일 탐지" in text or "방공망 가동 범위" in text or "미국 공식 발표 수위" in text:
        return text
    if "정부 부동산 메시지" in text or "청와대 메시지" in text or "매물 증가 흐름" in text or "주택 거래량" in text:
        return text
    if "주요 기업 가이던스" in text or "capex" in lower:
        return "기업들의 설비투자 계획"
    if "반도체 업황지표" in text or "재고" in text:
        return "재고 흐름"
    if "정부/당국 공식 발표문" in text:
        return "공식 발표"
    if "후속 시장 반응" in text:
        return "유가나 달러 반응"
    if ":" in text:
        head = text.split(":", 1)[0].strip()
        if head:
            return head
    return text


def _has_any(text: str, keywords: List[str]) -> bool:
    lower = str(text or "").lower()
    return any(k in lower for k in keywords)


def _story_core_text(card: Dict[str, Any]) -> str:
    headline = str(card.get("headline") or "").strip()
    pieces: List[str] = [headline]
    for extra in [str(card.get("what_happened") or "").strip(), str(card.get("summary") or "").strip()]:
        if extra and _brief_line_similarity(headline, extra) >= 0.38:
            pieces.append(extra)
    return " ".join([p for p in pieces if p]).strip()


@lru_cache(maxsize=2048)
def _story_flags_from_text(merged: str) -> Tuple[Tuple[str, bool], ...]:
    energy_text = merged.replace("가스라이팅", " ")
    flags = {
        "geo": _has_any(merged, ["이란", "중동", "핵", "제재", "관세", "전쟁", "안보", "tariff", "iran", "nuclear", "sanction", "war", "middle east"]),
        "geo_attack": _has_any(merged, ["예방타격", "타격", "폭발", "공습", "공격", "미사일", "strike", "attack", "blast", "airstrike", "missile"]),
        "geo_threat": _has_any(merged, ["전멸시킬", "파괴하고", "공격 끝나면", "정부 접수", "운명 결정", "will destroy", "wipe out", "take over", "regime"]),
        "geo_talks": _has_any(merged, ["협상", "회담", "대화", "talks", "negotiation", "deal", "합의"]),
        "geo_scope": _has_any(merged, ["해상", "공중", "지상", "영공", "해협", "기지", "시설", "naval", "aerial", "air and sea", "base", "facility"]),
        "geo_official": _has_any(merged, ["당국자", "관계자", "백악관", "국방부", "official", "officials", "pentagon", "confirmed", "확인"]),
        "geo_ongoing": _has_any(merged, ["진행 중", "진행중", "현재", "ongoing", "underway", "in progress"]),
        "semi": _has_any(merged, ["반도체", "semiconductor", "chip", "gpu", "hbm", "데이터센터", "파운드리", "메모리"]),
        "ai_policy": _has_ai_policy_signal(merged),
        "demand_weakness": _has_any(merged, ["수요", "약세", "둔화", "부진", "감소", "약화", "weak", "slowdown", "slump"]),
        "capex": _has_any(merged, ["capex", "설비투자", "투자 축소", "투자 감소"]),
        "rates": _has_any(merged, ["금리", "채권", "국채", "연준", "fed", "bond", "yield"]),
        "fx": _has_any(merged, ["환율", "달러", "원/달러", "dollar", "fx", "won"]),
        "energy": _has_any(energy_text, ["유가", "원유", "석유", "가스", "oil", "crude", "opec"]),
        "housing": _has_any(merged, ["부동산", "아파트", "주택", "전세", "월세", "재건축", "재개발", "집값", "매물", "매매", "임대", "분양", "주택시장", "청약"]),
        "housing_policy": _has_any(merged, ["부동산", "아파트", "주택", "전세", "월세", "재건축", "재개발", "집값", "매물", "매매", "임대", "분양", "주택시장", "청약"])
        and _has_any(merged, ["대통령", "정부", "청와대", "국토부", "시장 정상화", "정상화", "규제", "공급", "대출", "등록임대", "정책"]),
        "leverage": _has_any(merged, ["빚투", "신용거래", "신용거래잔고", "레버리지", "margin", "credit balance", "leveraged"]),
        "service": _has_any(merged, ["서비스", "배송", "유통", "플랫폼", "도입", "상용화", "실증", "출시", "구독", "delivery", "platform", "launch"]),
        "trade": _has_any(
            merged,
            [
                "수입", "수출", "무역", "통상", "공급망", "포럼", "박람회", "전시회", "경쟁력",
                "import", "export", "trade", "supply chain", "logistics", "forum", "expo",
            ],
        ),
        "agri": _has_any(merged, ["미생물", "농업", "축산", "비료", "친환경", "farm", "agri"]),
        "weather": _has_any(
            merged,
            [
                "날씨", "기상", "강수", "강설", "기온", "건조", "한파", "폭염", "폭설", "태풍", "폭우",
                "기상특보", "weather", "rainfall", "snowfall", "storm", "typhoon", "heat wave", "cold wave",
            ],
        ),
        "crime": _has_any(
            merged,
            [
                "범죄",
                "보복 대행", "탄원서", "대질조사", "수사 확대", "검찰", "송치", "폭행", "절도", "도난",
                "훔친", "훔쳐", "훔치다", "검거", "체포", "붙잡혀", "경찰에 붙잡혀", "맨홀", "전력케이블",
                "구리 케이블", "동케이블", "갈취", "사기", "가짜", "적발", "복역중", "무속인", "가스라이팅",
                "가로챈", "대출받아 가로챈", "벌금형", "징역형", "실형", "무단 경작", "murder", "arrest", "theft", "stole", "stolen",
            ],
        ),
        "appointment": _has_any(merged, ["임명", "인선", "내정", "차관", "차장", "청장", "장관", "appointment", "nominee"]),
        "entertainment": _has_any(merged, ["블랙핑크", "아이튠즈", "앨범", "발매", "콘서트", "드라마", "영화", "뮤직", "box office", "itunes", "album", "concert"]),
        "consumer_metric": _has_any(merged, ["매출", "판매", "방문객", "예매", "티켓", "주문", "sales", "visitors", "bookings"]),
    }
    return tuple(flags.items())


def _story_flags(card: Dict[str, Any]) -> Dict[str, bool]:
    merged = _story_core_text(card).lower()
    return dict(_story_flags_from_text(merged))


def _story_event_axis(card: Dict[str, Any]) -> str:
    flags = _story_flags(card)
    headline_axis = _raw_story_axis_from_title(str(card.get("headline") or ""))
    if headline_axis != "general":
        return headline_axis
    text = _card_text_blob(card)
    if flags["geo"]:
        if any(k in text for k in ["평화적 해결", "평화적 문제 해결", "평화 해결", "휴전", "중재", "평화 촉구", "해결 촉구", "긴장 완화"]):
            return "geo_diplomacy"
        if any(k in text for k in ["교민", "안전 최우선", "대책 점검", "보고받", "대응 점검"]):
            return "geo_response"
        if flags["geo_threat"] or any(k in text for k in ["정부 접수", "정권 교체", "끝나면", "our attack", "regime", "운명 결정"]):
            return "geo_escalation"
        if any(k in text for k in ["보복", "retaliat"]):
            return "geo_retaliation"
        if any(k in text for k in ["미사일", "방공망", "포착", "intercept"]):
            return "geo_missile"
        if flags["geo_talks"]:
            return "geo_talks"
        if flags["geo_attack"]:
            return "geo_attack"
        return "geo_general"
    if flags["ai_policy"]:
        return "ai_policy"
    if flags["semi"] and flags["demand_weakness"]:
        return "semi_demand"
    if flags["semi"] and flags["capex"]:
        return "semi_capex"
    if flags["semi"]:
        return "semi_general"
    if flags["trade"]:
        return "trade_industry"
    if flags["housing"] and flags["housing_policy"]:
        return "housing_policy"
    if flags["housing"]:
        return "housing_market"
    if flags["leverage"]:
        return "leverage"
    if flags["weather"]:
        return "weather"
    if flags["rates"]:
        return "rates"
    if flags["fx"]:
        return "fx"
    if flags["energy"]:
        return "energy"
    return "general"


def _normalized_item_story_axis(item: Dict[str, Any]) -> str:
    return _story_event_axis(
        {
            "headline": str(item.get("title") or "").strip(),
            "what_happened": str(item.get("summary") or "").strip(),
            "summary": str(item.get("summary") or "").strip(),
        }
    )


def _carryover_axis_priority(axis: str) -> int:
    weights = {
        "geo_diplomacy": 4,
        "trade_industry": 5,
        "housing_policy": 7,
        "housing_market": 6,
        "ai_policy": 6,
        "semi_demand": 5,
        "semi_capex": 5,
        "semi_general": 4,
        "rates": 5,
        "fx": 5,
        "energy": 5,
        "leverage": 5,
    }
    return int(weights.get(axis, 0))


def _clause_matches_story(card: Dict[str, Any], clause: str) -> bool:
    base = _story_core_text(card).lower()
    line = str(clause or "").strip().lower()
    if not line:
        return False
    domain_checks = [
        ["이란", "중동", "핵", "제재", "관세", "무역", "전쟁", "iran", "nuclear", "sanction", "tariff"],
        ["반도체", "semiconductor", "chip", "ai", "gpu", "hbm"],
        ["부동산", "아파트", "주택", "전세", "월세", "집값", "매물", "임대", "청약", "housing", "real estate"],
        ["금리", "채권", "연준", "fed", "yield"],
        ["환율", "달러", "fx", "won"],
        ["유가", "원유", "oil", "crude"],
        ["서비스", "배송", "유통", "플랫폼", "도입", "상용화", "delivery", "platform"],
    ]
    for keywords in domain_checks:
        if any(k in line for k in keywords) and not any(k in base for k in keywords):
            return False
    clause_tokens = {tok for tok in re.findall(r"[0-9a-zA-Z가-힣]{2,}", line) if len(tok) >= 2}
    base_tokens = {tok for tok in re.findall(r"[0-9a-zA-Z가-힣]{2,}", base) if len(tok) >= 2}
    if not clause_tokens or not base_tokens:
        return True
    overlap = len(clause_tokens.intersection(base_tokens))
    if overlap >= 2:
        return True
    return overlap >= 1 and len(clause_tokens) <= 6


def _headline_token_set(text: str) -> set[str]:
    tokens = {
        tok
        for tok in re.findall(r"[0-9a-zA-Z가-힣]{2,}", str(text or "").lower())
        if len(tok) >= 2
    }
    stopwords = {
        "속보", "오늘", "미국", "관련", "뉴스", "기자", "대한", "진행", "중", "조금전",
        "latest", "after", "with", "from", "over", "amid", "says", "say", "more",
    }
    return {tok for tok in tokens if tok not in stopwords}


def _headlines_too_similar(a: str, b: str) -> bool:
    ta = _headline_token_set(a)
    tb = _headline_token_set(b)
    if not ta or not tb:
        return False
    overlap = len(ta.intersection(tb))
    base = min(len(ta), len(tb))
    if base <= 0:
        return False
    return overlap >= 3 and (overlap / base) >= 0.6


def _split_text_fragments(text: str) -> List[str]:
    raw = re.sub(r"\s+", " ", str(text or "").strip())
    if not raw:
        return []
    parts = re.split(r"(?<=[\.\!\?])\s+|\s{2,}", raw)
    out: List[str] = []
    for part in parts:
        line = re.sub(r"\s+", " ", str(part or "").strip(" /,;")).strip()
        if line:
            out.append(line)
    return out


def _dedupe_text_fragments(text: str, seeds: Optional[List[str]] = None, max_items: int = 3) -> str:
    parts = _split_text_fragments(text)
    if not parts:
        return ""
    base_lines = [re.sub(r"\s+", " ", str(x or "").strip()) for x in (seeds or []) if str(x or "").strip()]
    out: List[str] = []
    for raw in parts:
        line = _dedupe_repeated_tokens(raw)
        line = re.sub(r"\s+", " ", line).strip(" /,;")
        if not line:
            continue
        if any(_brief_line_similarity(line, prev) >= 0.84 for prev in (base_lines + out)):
            continue
        out.append(line)
        if len(out) >= max_items:
            break
    if not out:
        out = [_dedupe_repeated_tokens(parts[0]).strip()]
    normalized: List[str] = []
    for line in out:
        if not line:
            continue
        if line[-1] not in ".!?":
            line += "."
        normalized.append(line)
    return " ".join(normalized).strip()


def _finalize_news_card_text(card: Dict[str, Any]) -> Dict[str, Any]:
    headline = _clean_headline(str(card.get("headline", "")).strip())
    facts = [str(x or "").strip() for x in (card.get("facts") or []) if str(x or "").strip()]
    facts = _brief_unique_lines([_dedupe_repeated_tokens(x) for x in facts], max_items=3, threshold=0.82)
    if facts:
        card["facts"] = facts

    what = _dedupe_text_fragments(
        str(card.get("what_happened") or card.get("summary") or "").strip(),
        seeds=[headline],
        max_items=2,
    )
    if not what and facts:
        what = _build_what_happened(headline, facts)
    card["what_happened"] = what or str(card.get("what_happened") or card.get("summary") or "").strip()
    card["summary"] = card["what_happened"]

    why = _dedupe_text_fragments(
        str(card.get("why_important") or "").strip(),
        seeds=[headline, card["what_happened"]],
        max_items=2,
    )
    if why:
        card["why_important"] = why

    insight = _dedupe_text_fragments(
        str(card.get("insight") or "").strip(),
        seeds=[headline, card["what_happened"], str(card.get("why_important") or "").strip()],
        max_items=2,
    )
    if insight:
        card["insight"] = insight

    for key in ["cause", "pathway", "result"]:
        cleaned = _dedupe_text_fragments(
            str(card.get(key) or "").strip(),
            seeds=[headline, card["what_happened"], str(card.get("why_important") or "").strip()],
            max_items=1,
        )
        if cleaned:
            card[key] = cleaned

    next_signals = _brief_unique_lines(
        [_dedupe_repeated_tokens(str(x or "").strip()) for x in (card.get("next_signals") or []) if str(x or "").strip()],
        max_items=3,
        threshold=0.8,
    )
    if next_signals:
        card["next_signals"] = next_signals

    return card


def _cards_too_similar(a: Dict[str, Any], b: Dict[str, Any]) -> bool:
    head_a = str(a.get("headline") or "").strip()
    head_b = str(b.get("headline") or "").strip()
    if head_a and head_b and _headlines_too_similar(head_a, head_b):
        return True
    axis_a = _story_event_axis(a)
    axis_b = _story_event_axis(b)
    core_a = _story_core_text(a)
    core_b = _story_core_text(b)
    # Keep strict dedupe for near-identical headlines, but avoid collapsing distinct
    # same-axis events into one card too aggressively.
    if axis_a == axis_b and axis_a != "general" and _brief_line_similarity(core_a, core_b) >= 0.72:
        return True
    what_a = str(a.get("what_happened") or a.get("summary") or "").strip()
    what_b = str(b.get("what_happened") or b.get("summary") or "").strip()
    if what_a and what_b and _brief_line_similarity(what_a, what_b) >= 0.9:
        return True
    themes_a = set([str(x).strip() for x in (a.get("theme_tags") or []) if str(x).strip()])
    themes_b = set([str(x).strip() for x in (b.get("theme_tags") or []) if str(x).strip()])
    if themes_a.intersection(themes_b) and _brief_line_similarity(core_a, core_b) >= 0.56:
        return True
    return False


def _final_card_rank(card: Dict[str, Any]) -> tuple:
    evidence_count = int(card.get("evidence_count", 0) or 0)
    trusted_outlet_count = int(card.get("trusted_outlet_count", 0) or 0)
    evidence_tier = 2 if evidence_count >= 2 else (1 if trusted_outlet_count >= 1 else 0)
    weak_single_evidence = evidence_count <= 1 and trusted_outlet_count == 0
    return (
        1 if _passes_quality_gate(card) else 0,
        1 if _is_market_relevant_card(card) else 0,
        0 if weak_single_evidence else 1,
        evidence_tier,
        1 if bool(card.get("priority_story")) else 0,
        int(card.get("general_relevance", 0) or 0),
        int(card.get("final_score", 0) or 0),
        int(card.get("impact_score", 0) or 0),
        int(card.get("density_score", 0) or 0),
        trusted_outlet_count,
        evidence_count,
    )


_NEWS_ALWAYS_DROP_KEYWORDS = [
    "포토",
    "화보",
    "자료사진",
    "캡처",
    "스크린샷",
    "협찬",
    "이벤트 안내",
]


def _is_almost_always_drop_story(card: Dict[str, Any]) -> bool:
    title = str(card.get("headline", "")).strip().lower()
    summary = " ".join(card.get("facts", []) or []) or str(card.get("what_happened", "")).strip().lower()
    blob = f"{title} {summary}"
    return any(k in blob for k in _NEWS_ALWAYS_DROP_KEYWORDS)


def _news_slot_fill_ratio(card: Dict[str, Any]) -> float:
    slots = [
        1 if len(str(card.get("what_happened", "")).strip()) >= 16 else 0,
        1 if len(str(card.get("why_important", "")).strip()) >= 24 else 0,
        1
        if (
            len(str(card.get("result", "")).strip()) >= 16
            or len(str(card.get("insight", "")).strip()) >= 16
        )
        else 0,
        1
        if (
            len(str(card.get("next_check_line", "")).strip()) >= 8
            or bool(card.get("next_checks"))
            or bool(card.get("next_signals"))
        )
        else 0,
    ]
    return float(sum(slots) / max(1, len(slots)))


def _passes_strict_min_fill_quality(card: Dict[str, Any]) -> bool:
    sel_debug = card.get("selection_debug") if isinstance(card.get("selection_debug"), dict) else {}
    sem_score = float(sel_debug.get("final_semantic_score", 0.0) or 0.0)
    noise_prior = float(sel_debug.get("noise_prior", 1.0) or 1.0)
    slot_fill_ratio = float(_news_slot_fill_ratio(card))
    if sem_score < float(STRICT_MIN_FILL_SEMANTIC_CUTOFF):
        return False
    if noise_prior > float(STRICT_MIN_FILL_NOISE_PRIOR_CUTOFF):
        return False
    if slot_fill_ratio < float(STRICT_MIN_FILL_SLOT_FILL_CUTOFF):
        return False
    return True


def _news_selection_scores(card: Dict[str, Any]) -> Dict[str, float]:
    axis = _story_event_axis(card)
    topic = str(card.get("topic", "")).strip()
    category = str(card.get("category", "")).strip()
    tags = [str(x).strip() for x in (card.get("theme_tags") or []) if str(x).strip()]
    blob = " ".join(
        [
            str(card.get("headline", "")),
            str(card.get("what_happened", "")),
            str(card.get("summary", "")),
            " ".join([str(x) for x in (card.get("facts") or []) if str(x).strip()]),
        ]
    ).lower()

    impact_score = int(card.get("impact_score", 0) or 0)
    general_relevance = int(card.get("general_relevance", 0) or 0)
    evidence_count = int(card.get("evidence_count", 0) or 0)
    trusted_count = int(card.get("trusted_outlet_count", 0) or 0)

    noise_prior = 0.0
    if _is_general_news_noise_story(
        title=str(card.get("headline", "")),
        summary=" ".join(card.get("facts", []) or []) or str(card.get("what_happened", "")),
        topic=topic or "일반",
        category=category or "국제",
        outlet=str(card.get("source_line", "")),
        theme_tags=tags,
    ):
        noise_prior += 0.45
    if category in {"사회", "문화/예술"} and impact_score < 55:
        noise_prior += 0.15
    if any(k in blob for k in ["여론조사", "지지도", "단독 인터뷰", "오늘장전략"]):
        noise_prior += 0.12
    if evidence_count <= 1:
        noise_prior += 0.08
    noise_prior = max(0.0, min(1.0, noise_prior))

    market_impact = min(
        1.0,
        max(
            0.0,
            (impact_score / 100.0) * 0.65
            + (0.2 if axis in {"fx", "rates", "energy"} else 0.0)
            + (0.15 if _is_market_relevant_card(card) else 0.0),
        ),
    )
    macro_linkage = min(
        1.0,
        max(
            0.0,
            (0.4 if axis in {"fx", "rates", "energy"} else 0.0)
            + (0.25 if axis.startswith("geo_") else 0.0)
            + (0.2 if any(k in blob for k in ["유가", "환율", "금리", "달러", "국채", "원자재"]) else 0.0),
        ),
    )
    policy_relevance = min(
        1.0,
        max(
            0.0,
            (0.45 if axis in {"trade_industry", "ai_policy", "housing_policy"} else 0.0)
            + (0.3 if any(k in blob for k in ["정책", "규제", "관세", "지원책", "세제", "당국", "금융위", "금감원"]) else 0.0)
            + (0.15 if category in {"경제", "정치", "국제"} else 0.0),
        ),
    )
    earnings_linkage = min(
        1.0,
        max(
            0.0,
            (0.35 if axis.startswith("semi") else 0.0)
            + (0.25 if any(k in blob for k in ["실적", "수요", "공급", "원가", "수주", "재고", "매출", "마진"]) else 0.0)
            + (0.2 if axis in {"trade_industry", "energy"} else 0.0),
        ),
    )
    source_reliability = min(1.0, max(0.0, (0.45 if trusted_count >= 1 else 0.2) + min(0.4, evidence_count * 0.12)))
    genericity = min(1.0, max(0.0, (0.15 if len(str(card.get("why_important", "")).strip()) < 24 else 0.0)))
    locality_penalty = 0.12 if any(k in blob for k in ["구청", "시청", "지자체", "군청", "면허 취소", "과태료"]) else 0.0
    headline_bait_penalty = 0.1 if any(k in blob for k in ["충격", "패닉", "폭락 경고", "긴급 속보"]) else 0.0
    consumer_reaction_penalty = 0.0
    if any(k in blob for k in ["운전자", "시민들", "소비자", "직장인", "네티즌", "한숨", "체감", "으름장"]):
        consumer_reaction_penalty += 0.24
    if any(k in blob for k in ["오늘 기름값", "기름값 300원", "주유소", "휘발유 부담"]):
        consumer_reaction_penalty += 0.22
    if category in {"사회", "문화/예술"} and not _is_market_relevant_card(card):
        consumer_reaction_penalty += 0.1
    consumer_reaction_penalty = min(1.0, max(0.0, consumer_reaction_penalty))
    video_lifestyle_penalty = 0.0
    if any(k in blob for k in ["영상", "유튜브", "댓글", "조회수", "사진", "화보", "캡처"]):
        video_lifestyle_penalty += 0.26
    if any(k in blob for k in ["왜?", "보자", "충격", "단독 영상", "속보 영상"]):
        video_lifestyle_penalty += 0.18
    video_lifestyle_penalty = min(1.0, max(0.0, video_lifestyle_penalty))

    exception_lift = 0.0
    if noise_prior >= 0.2 and (policy_relevance >= 0.55 or market_impact >= 0.62 or earnings_linkage >= 0.55):
        exception_lift += 0.18
    if any(t in PRIORITY_THEMES for t in tags):
        exception_lift += 0.08
    exception_lift = min(0.35, exception_lift)

    final_score = max(
        0.0,
        min(
            1.0,
            (
                0.30 * market_impact
                + 0.20 * macro_linkage
                + 0.20 * policy_relevance
                + 0.20 * earnings_linkage
                + 0.10 * source_reliability
                + 0.10 * exception_lift
                - 0.30 * noise_prior
                - 0.15 * genericity
                - 0.10 * locality_penalty
                - 0.10 * headline_bait_penalty
                - 0.18 * consumer_reaction_penalty
                - 0.20 * video_lifestyle_penalty
                + 0.30
            ),
        ),
    )
    return {
        "noise_prior": round(float(noise_prior), 3),
        "market_impact_score": round(float(market_impact), 3),
        "macro_linkage_score": round(float(macro_linkage), 3),
        "policy_relevance_score": round(float(policy_relevance), 3),
        "earnings_linkage_score": round(float(earnings_linkage), 3),
        "source_reliability_score": round(float(source_reliability), 3),
        "genericity_score": round(float(genericity), 3),
        "locality_penalty": round(float(locality_penalty), 3),
        "headline_bait_penalty": round(float(headline_bait_penalty), 3),
        "consumer_reaction_penalty": round(float(consumer_reaction_penalty), 3),
        "video_lifestyle_penalty": round(float(video_lifestyle_penalty), 3),
        "exception_lift": round(float(exception_lift), 3),
        "final_semantic_score": round(float(final_score), 3),
    }


def _news_selection_bucket(card: Dict[str, Any], scores: Dict[str, float]) -> Tuple[str, List[str]]:
    reasons: List[str] = []
    headline = str(card.get("headline", "")).strip().lower()
    summary = " ".join([str(x) for x in (card.get("facts") or []) if str(x).strip()])
    blob = f"{headline} {summary}".lower()
    evidence_count = int(card.get("evidence_count", 0) or 0)
    trusted_count = int(card.get("trusted_outlet_count", 0) or 0)
    slot_fill = _news_slot_fill_ratio(card)
    final_score = float(scores.get("final_semantic_score", 0.0) or 0.0)
    market_impact = float(scores.get("market_impact_score", 0.0) or 0.0)
    macro_linkage = float(scores.get("macro_linkage_score", 0.0) or 0.0)
    policy_relevance = float(scores.get("policy_relevance_score", 0.0) or 0.0)
    earnings_linkage = float(scores.get("earnings_linkage_score", 0.0) or 0.0)
    exception_lift = float(scores.get("exception_lift", 0.0) or 0.0)
    noise_prior = float(scores.get("noise_prior", 0.0) or 0.0)
    consumer_penalty = float(scores.get("consumer_reaction_penalty", 0.0) or 0.0)
    video_penalty = float(scores.get("video_lifestyle_penalty", 0.0) or 0.0)
    axis = _story_event_axis(card)
    what_line = str(card.get("what_happened", "")).strip()
    why_line = str(card.get("why_important", "")).strip()
    fact_specificity = min(1.0, max(0.0, float(_fact_information_score(what_line)) / 4.0))
    path_specificity = max(0.0, 1.0 - min(1.0, float(_generic_phrase_count(why_line)) / 3.0))
    if (
        any(k in blob for k in ["유가 변화", "원가와 물가 기대", "업종별 자금 흐름 차별화", "시장 심리 자극"])
        and axis not in {"fx", "rates", "energy"}
        and not axis.startswith("geo_")
    ):
        path_specificity = max(0.0, path_specificity - 0.35)

    if _is_almost_always_drop_story(card):
        return "drop", ["always_drop_pattern"]
    if any(k in blob for k in ["오늘장전략", "오늘장 전략", "장전전략", "장전 전략"]):
        return "drop", ["strategy_brief_noise"]
    if noise_prior >= 0.92:
        return "drop", ["noise_prior_high"]
    if (
        evidence_count < 2
        and any(k in blob for k in ["운전자들 한숨", "주유소 북새통", "휘발유 부담", "기름값 부담"])
        and policy_relevance < 0.5
    ):
        return "drop", ["consumer_energy_noise"]
    if (
        (consumer_penalty >= 0.36 or video_penalty >= 0.3)
        and policy_relevance < 0.62
        and market_impact < 0.74
    ):
        return "drop", ["consumer_video_lifestyle_penalty"]

    if market_impact >= 0.7:
        reasons.append("market_impact_high")
    if macro_linkage >= 0.65:
        reasons.append("macro_linkage_high")
    if policy_relevance >= 0.65:
        reasons.append("policy_relevance_high")
    if earnings_linkage >= 0.6:
        reasons.append("earnings_linkage_high")
    if exception_lift >= 0.18:
        reasons.append("exception_lift")

    core_exception = bool(
        evidence_count == 1
        and trusted_count >= 1
        and final_score >= 0.78
        and market_impact >= 0.68
        and policy_relevance >= 0.55
    )
    if core_exception:
        reasons.append("evidence1_core_exception")
    high_evidence_core = bool(
        evidence_count >= 3
        and final_score >= 0.56
        and market_impact >= 0.48
        and (
            max(macro_linkage, policy_relevance, earnings_linkage) >= 0.2
            or _is_market_relevant_card(card)
        )
        and noise_prior <= 0.55
    )
    if high_evidence_core:
        reasons.append("high_evidence_core")

    if (
        (final_score >= 0.67 or high_evidence_core)
        and slot_fill >= 0.75
        and (evidence_count >= 2 or core_exception or high_evidence_core)
        and (max(market_impact, macro_linkage, policy_relevance, earnings_linkage) >= 0.5 or high_evidence_core)
        and noise_prior <= 0.7
        and fact_specificity >= 0.55
        and path_specificity >= 0.45
        and consumer_penalty <= 0.35
        and video_penalty <= 0.28
    ):
        return "core", reasons
    if (final_score >= 0.48 or exception_lift >= 0.22) and (consumer_penalty < 0.7 and video_penalty < 0.7):
        return "watch", reasons
    return "drop", reasons


def _is_blocked_news_card(card: Dict[str, Any]) -> bool:
    flags = _story_flags(card)
    if flags["crime"] or flags["appointment"]:
        return True
    if flags["entertainment"] and not flags["consumer_metric"]:
        return True
    headline = str(card.get("headline", "")).strip()
    summary = " ".join(card.get("facts", []) or []) or str(card.get("what_happened", "")).strip()
    blob = f"{headline} {summary}".lower()
    if any(k in blob for k in ["오늘장 미리보기", "장 마감 브리핑", "장전 브리핑", "시황 브리핑", "오늘장전략", "오늘장 전략"]):
        return True
    if any(k in blob for k in ["참사", "희생자", "유해", "시신"]) and any(
        k in blob for k in ["발견", "수습", "추정", "신원 확인", "현장"]
    ):
        return True
    if any(
        k in blob
        for k in [
            "오늘 글로벌 경제지표와 일정",
            "오늘 글로벌 경제 지표와 일정",
            "오늘의 글로벌마켓",
            "글로벌 경제지표와 일정",
            "economic calendar",
            "시장 일정 브리핑",
            "이시각 헤드라인",
        ]
    ):
        return True
    if "지역상품권" in blob and any(k in blob for k in ["확약서", "전달", "지자체", "시청", "구매"]):
        return True
    if (
        "임상시험" in blob
        and "지난해" in blob
        and any(k in blob for k in ["건", "늘어", "증가"])
        and not any(k in blob for k in ["회사", "기업", "제약", "임상 3상", "허가 신청", "실적", "매출", "주가"])
    ):
        return True
    if any(k in blob for k in ["정부가 시장 못 이겨", "공급 확대해야", "단기 처방", "정책 비판"]):
        return True
    if any(k in blob for k in ["청문회장", "입틀막", "왜 죽어야 하나", "학생 반대 시위", "징병제"]) and not any(
        k in blob for k in ["국방", "방산", "탄약", "국방예산", "유가", "환율", "시장", "주가"]
    ):
        return True
    topic = str(card.get("topic", "일반"))
    category = str(card.get("category", "국제"))
    theme_tags = [str(x).strip() for x in (card.get("theme_tags") or []) if str(x).strip()]
    local_admin_noise = [
        "지방세 감면",
        "교민철수",
        "군자산",
        "즉각 투입",
        "화학단지 살리자",
        "지원 요청시",
        "충남도",
    ]
    if any(k in blob for k in local_admin_noise):
        if not any(flags[key] for key in ["geo_attack", "geo_threat", "rates", "fx", "energy", "semi", "housing_policy"]):
            return True
    if _is_general_news_noise_story(
        title=headline,
        summary=summary,
        topic=topic,
        category=category,
        outlet=str(card.get("source_line", "")),
        theme_tags=theme_tags,
    ):
        # Keep noise filter as a prior, but preserve policy/market-linked exceptions.
        axis = _story_event_axis(card)
        if not (
            _is_market_relevant_card(card)
            or bool(card.get("priority_story"))
            or axis in {"fx", "rates", "energy", "trade_industry", "ai_policy", "housing_policy"}
            or axis.startswith("semi")
            or axis.startswith("geo_")
        ):
            return True
    return False


def _skip_card_in_final_mix(card: Dict[str, Any]) -> bool:
    if _is_blocked_news_card(card):
        return True
    headline = str(card.get("headline", "")).strip()
    summary = " ".join(card.get("facts", []) or []) or str(card.get("what_happened", "")).strip()
    topic = str(card.get("topic", "일반"))
    category = str(card.get("category", "국제"))
    theme_tags = [str(x).strip() for x in (card.get("theme_tags") or []) if str(x).strip()]
    if _is_market_relevant_card(card):
        return False
    general_relevance = int(card.get("general_relevance", 0) or 0)
    impact_score = int(card.get("impact_score", 0) or 0)
    evidence_count = int(card.get("evidence_count", 0) or 0)
    trusted_outlet_count = int(card.get("trusted_outlet_count", 0) or 0)
    if evidence_count < 2 and trusted_outlet_count == 0 and impact_score < 65:
        return True
    if category in {"사회", "문화/예술"} and general_relevance < 4:
        return True
    if general_relevance < 3 and impact_score < 40 and evidence_count < 2:
        return True
    return False


def _allow_card_for_minimum_display(card: Dict[str, Any]) -> bool:
    """Relaxed guard used only when strict template would otherwise under-fill cards."""
    if not isinstance(card, dict):
        return False
    if _is_blocked_news_card(card):
        return False
    headline = str(card.get("headline", "")).strip()
    if not headline or _is_low_quality_title(headline):
        return False
    if POLYMATH_NEWS_BRIEF_STRICT_BEGINNER_TEMPLATE and _is_english_dominant_headline(headline):
        return False
    evidence_count = int(card.get("evidence_count", 0) or 0)
    trusted_outlet_count = int(card.get("trusted_outlet_count", 0) or 0)
    impact_score = int(card.get("impact_score", 0) or 0)
    general_relevance = int(card.get("general_relevance", 0) or 0)
    if evidence_count >= 2:
        return True
    if trusted_outlet_count >= 1 and (impact_score >= 40 or general_relevance >= 4):
        return True
    if bool(card.get("priority_story")) and impact_score >= 45 and general_relevance >= 5:
        return True
    axis = _story_event_axis(card)
    if axis.startswith("geo_") and (trusted_outlet_count >= 1 or impact_score >= 45):
        return True
    return False


def _merge_final_news_cards(
    selected: List[Dict[str, Any]],
    candidates: List[Dict[str, Any]],
    max_cards: int,
    stats: Optional[Dict[str, int]] = None,
    *,
    allow_relaxed_minimum: bool = False,
) -> List[Dict[str, Any]]:
    out = list(selected)
    for card in candidates:
        if not isinstance(card, dict):
            continue
        if _skip_card_in_final_mix(card):
            if allow_relaxed_minimum and _allow_card_for_minimum_display(card):
                pass
            else:
                if stats is not None:
                    stats["skipped_noise"] = int(stats.get("skipped_noise", 0) or 0) + 1
                continue
        replaced = False
        for idx, existing in enumerate(out):
            if _cards_too_similar(existing, card):
                if _final_card_rank(card) > _final_card_rank(existing):
                    out[idx] = card
                    if stats is not None:
                        stats["replaced_similar"] = int(stats.get("replaced_similar", 0) or 0) + 1
                else:
                    if stats is not None:
                        stats["merged_similar"] = int(stats.get("merged_similar", 0) or 0) + 1
                replaced = True
                break
        if replaced:
            continue
        out.append(card)
        out.sort(key=_final_card_rank, reverse=True)
        if len(out) > max_cards:
            out = out[:max_cards]
    out.sort(key=_final_card_rank, reverse=True)
    return out[:max_cards]


def _rebalance_final_news_cards(
    selected: List[Dict[str, Any]],
    candidate_pool: List[Dict[str, Any]],
    *,
    max_cards: int,
    axis_cap: int = 2,
    target_categories: Optional[List[str]] = None,
    force_target_replace: bool = False,
) -> Tuple[List[Dict[str, Any]], Dict[str, int]]:
    out = [c for c in selected if isinstance(c, dict)][: max(1, max_cards)]
    stats = {"axis_replaced": 0, "category_replaced": 0}
    if not out:
        return out, stats
    pool = [c for c in candidate_pool if isinstance(c, dict)]
    pool.sort(key=_final_card_rank, reverse=True)
    targets = target_categories or ["과학/기술", "사회", "문화/예술"]

    if axis_cap > 0 and len(out) >= 4:
        while True:
            axis_counts: Dict[str, int] = {}
            for card in out:
                axis = _story_event_axis(card)
                axis_counts[axis] = axis_counts.get(axis, 0) + 1
            overweight_axes = [
                axis for axis, cnt in sorted(axis_counts.items(), key=lambda x: x[1], reverse=True)
                if axis != "general" and cnt > axis_cap
            ]
            if not overweight_axes:
                break
            changed = False
            for axis in overweight_axes:
                replace_idx = -1
                replace_rank = None
                for idx, card in enumerate(out):
                    if _story_event_axis(card) != axis:
                        continue
                    rank = _final_card_rank(card)
                    if replace_idx < 0 or (replace_rank is not None and rank < replace_rank) or replace_rank is None:
                        replace_idx = idx
                        replace_rank = rank
                if replace_idx < 0:
                    continue
                replacement = None
                for cand in pool:
                    if cand in out:
                        continue
                    cand_axis = _story_event_axis(cand)
                    if cand_axis == axis:
                        continue
                    if _skip_card_in_final_mix(cand):
                        continue
                    if cand_axis != "general" and axis_counts.get(cand_axis, 0) >= axis_cap:
                        continue
                    if any(_cards_too_similar(cand, ex) for i, ex in enumerate(out) if i != replace_idx):
                        continue
                    replacement = cand
                    break
                if replacement is None:
                    continue
                out[replace_idx] = replacement
                stats["axis_replaced"] += 1
                changed = True
            if not changed:
                break

    for target in targets:
        covered = {str(c.get("category", "")).strip() for c in out}
        if target in covered:
            continue
        candidate = None
        for cand in pool:
            if cand in out:
                continue
            if str(cand.get("category", "")).strip() != target:
                continue
            if _skip_card_in_final_mix(cand):
                continue
            if (
                int(cand.get("evidence_count", 0) or 0) < 2
                and int(cand.get("trusted_outlet_count", 0) or 0) < 1
                and int(cand.get("impact_score", 0) or 0) < 55
                and int(cand.get("general_relevance", 0) or 0) < 4
            ):
                continue
            candidate = cand
            break
        if candidate is None:
            continue

        cat_counts: Dict[str, int] = {}
        for card in out:
            cat = str(card.get("category", "")).strip()
            cat_counts[cat] = cat_counts.get(cat, 0) + 1

        replace_idx = -1
        replace_rank = None
        for idx, card in enumerate(out):
            cat = str(card.get("category", "")).strip()
            if cat == target:
                continue
            if not force_target_replace and cat_counts.get(cat, 0) <= 1:
                continue
            if force_target_replace and cat in targets[:2] and cat_counts.get(cat, 0) <= 1:
                # Keep already-secured top watch categories when force mode is enabled.
                continue
            if bool(card.get("priority_story")) and int(card.get("evidence_count", 0) or 0) >= 2:
                continue
            rank = _final_card_rank(card)
            if replace_idx < 0 or (replace_rank is not None and rank < replace_rank) or replace_rank is None:
                replace_idx = idx
                replace_rank = rank
        if replace_idx < 0:
            continue
        if any(_cards_too_similar(candidate, ex) for i, ex in enumerate(out) if i != replace_idx):
            continue
        out[replace_idx] = candidate
        stats["category_replaced"] += 1

    out.sort(key=_final_card_rank, reverse=True)
    return out[: max(1, max_cards)], stats


def _is_market_relevant_card(card: Dict[str, Any]) -> bool:
    flags = _story_flags(card)
    impact_score = int(card.get("impact_score", 0) or 0)
    priority_story = bool(card.get("priority_story"))
    if flags["crime"] or flags["appointment"]:
        return False
    if flags["entertainment"] and not flags["consumer_metric"]:
        return False
    if priority_story or impact_score >= 60:
        return True
    if any(flags[k] for k in ["geo", "ai_policy", "semi", "rates", "fx", "energy", "housing", "leverage"]):
        return True
    if flags["service"] and impact_score >= 35:
        return True
    return False


def _infer_news_link_mode(card: Dict[str, Any]) -> str:
    if _is_market_relevant_card(card):
        return "direct"
    flags = _story_flags(card)
    general_relevance = int(card.get("general_relevance", 0) or 0)
    if flags["service"] or (general_relevance >= 4 and flags["agri"]):
        return "indirect"
    return "general"


def _card_text_blob(card: Dict[str, Any]) -> str:
    return " ".join(
        [
            str(card.get("headline") or ""),
            str(card.get("what_happened") or ""),
            " ".join([str(x) for x in (card.get("facts") or [])]),
            str(card.get("cause") or ""),
            str(card.get("pathway") or ""),
            str(card.get("result") or ""),
        ]
    ).lower()


def _extract_easy_clause(text: Any) -> str:
    clause = _brief_trim_line(str(text or "").strip(), 240)
    if not clause:
        return ""
    if "쉽게 말해" in clause:
        clause = clause.split("쉽게 말해", 1)[1]
    for sep in [" 대응은 ", " 대응:", " 우선 ", " 흐름:", " 참고 수치:", " 이렇게 나오면 "]:
        if sep in clause:
            clause = clause.split(sep, 1)[0]
    clause = re.sub(r"\s+", " ", clause).strip(" .")
    if not clause:
        return ""
    if clause[-1] not in ".!?":
        clause += "."
    return clause


def _friend_style_source_meaning(card: Dict[str, Any]) -> str:
    for raw in [card.get("why_important"), card.get("insight"), card.get("market_impact_path")]:
        clause = _extract_easy_clause(raw)
        if not clause:
            continue
        if not _clause_matches_story(card, clause):
            continue
        return clause
    return ""


def _friend_style_renderable(card: Dict[str, Any]) -> bool:
    flags = _story_flags(card)
    link_mode = _infer_news_link_mode(card)
    impact_score = int(card.get("impact_score", 0) or 0)
    general_relevance = int(card.get("general_relevance", 0) or 0)
    base_text = " ".join(
        [
            str(card.get("headline") or ""),
            str(card.get("what_happened") or ""),
            " ".join([str(x) for x in (card.get("facts") or [])]),
        ]
    ).lower()
    text = (base_text + " " + str(card.get("why_important") or "")).lower()
    if not base_text.strip():
        return False

    if any(k in base_text for k in ["epstein", "hot tub photo", "연루의혹", "엡스타인"]) and not any(k in base_text for k in ["제재", "관세", "환율", "유가"]):
        return False
    if any(k in base_text for k in ["이시각헤드라인", "headlines", "roundup", "briefing"]):
        return False
    if any(k in base_text for k in ["오늘장 미리보기", "장 마감 브리핑", "시황 브리핑", "장전 브리핑"]):
        return False
    if any(k in base_text for k in ["가우디", "반려동물", "pet", "결혼 대신"]):
        return False
    if flags["crime"] and not any(k in base_text for k in ["전국", "대규모", "공공", "정책"]):
        return False
    if flags["appointment"] and not flags["geo"]:
        return False
    if flags["entertainment"] and not flags["consumer_metric"]:
        return False
    if (
        any(k in base_text for k in ["부동산", "아파트", "주택", "공급"])
        and any(k in base_text for k in ["비판", "주장", "못 이겨", "확대해야", "메시지", "언급", "강조", "평가"])
        and not any(k in base_text for k in ["대책", "정책 발표", "공시가격", "규제", "대출", "세제", "공급 계획", "재건축", "재개발", "분양", "법안"])
    ):
        return False
    why_line = _extract_easy_clause(card.get("why_important") or card.get("insight") or "")
    if why_line and not _clause_matches_story(card, why_line):
        return False
    if _is_placeholder_summary_line(str(card.get("what_happened") or "").strip()):
        return False
    if _is_placeholder_summary_line(str(card.get("key_fact") or "").strip()):
        return False
    fact_line = _primary_fact_sentence(card)
    headline = _brief_trim_line(str(card.get("headline") or "").strip(), 88)
    if not fact_line or _is_placeholder_summary_line(fact_line):
        return False
    if headline and _brief_line_similarity(headline, fact_line) >= 0.8 and not _meaning_sentence(card, link_mode):
        return False

    if link_mode == "direct":
        return any(flags[k] for k in ["geo", "semi", "rates", "fx", "energy", "housing", "leverage"])

    if link_mode == "indirect":
        return flags["service"] or flags["agri"]

    if flags["weather"] or any(k in base_text for k in ["태풍", "폭설", "지진", "철도", "항공", "전국", "공공"]):
        return True
    if not _has_marketish_signal(card):
        return False
    if why_line or _brief_trim_line(str(card.get("result") or "").strip(), 80):
        return impact_score >= 25 or general_relevance >= 3
    return False


def _has_marketish_signal(card: Dict[str, Any]) -> bool:
    blob = _card_text_blob(card)
    return any(
        k in blob
        for k in [
            "시장", "증시", "주가", "지수", "수요", "실적", "투자", "공급망", "금리", "환율", "유가",
            "부동산", "아파트", "주택", "집값", "매물", "거래량", "전세", "월세", "청약", "housing", "real estate",
            "신용거래", "빚투", "레버리지", "반도체", "ai", "관세", "무역", "협상", "제재",
            "market", "stock", "shares", "demand", "earnings", "investment", "yield", "fx", "oil",
            "margin", "leveraged", "semiconductor", "tariff", "trade", "sanction",
        ]
    )


def _friend_style_salvageable(card: Dict[str, Any]) -> bool:
    flags = _story_flags(card)
    if flags["crime"] or (flags["appointment"] and not flags["geo"]):
        return False
    if flags["entertainment"] and not flags["consumer_metric"]:
        return False
    blob = _card_text_blob(card)
    headline = str(card.get("headline") or "").strip().lower()
    if any(k in blob for k in ["이시각헤드라인", "headlines", "roundup", "briefing"]):
        return False
    if any(k in headline for k in ["오늘장 미리보기", "장 마감 브리핑", "장전 브리핑", "시황 브리핑"]):
        return False
    if any(k in blob for k in ["정부가 시장 못 이겨", "공급 확대해야", "단기 처방", "정책 비판"]):
        return False
    if any(k in blob for k in ["epstein", "hot tub", "엡스타인", "클린턴"]):
        return False
    if any(k in blob for k in ["가우디", "반려동물", "pet", "결혼 대신"]):
        return False
    if _is_placeholder_summary_line(str(card.get("what_happened") or "").strip()):
        return False
    if _is_placeholder_summary_line(str(card.get("key_fact") or "").strip()):
        return False
    fact_line = _primary_fact_sentence(card)
    if not fact_line or _is_placeholder_summary_line(fact_line):
        return False
    if any(k in blob for k in ["국빈 방문", "state visit", "official visit", "순방"]) and not any(
        k in blob
        for k in ["투자", "협정", "공급망", "에너지", "방산", "무역", "investment", "trade", "summit", "deal"]
    ):
        return False
    if not any(flags[k] for k in ["geo", "semi", "rates", "fx", "energy", "housing", "leverage", "service", "agri", "weather"]) and not _has_marketish_signal(card):
        return False
    headline = str(card.get("headline") or "").strip()
    what_happened = str(card.get("what_happened") or "").strip()
    return bool(headline) and len(headline) >= 12 and len(what_happened) >= 12


def _friend_style_geo_signal(text: str) -> bool:
    lower = str(text or "").lower()
    return any(
        k in lower
        for k in [
            "이란", "중동", "핵", "제재", "관세", "무역", "전쟁", "안보",
            "iran", "nuclear", "sanction", "tariff", "trade", "war", "middle east",
        ]
    )


def _friend_style_indirect_checks(card: Dict[str, Any]) -> List[str]:
    text = _card_text_blob(card)
    if any(k in text for k in ["배송", "물류", "바로배송", "유통"]):
        return ["반복 이용률", "배송 운영 범위", "현장 신청 추이"]
    if any(k in text for k in ["서비스", "플랫폼", "구독", "앱"]):
        return ["이용자 수", "반복 이용률", "운영 범위"]
    if any(k in text for k in ["미생물", "농업", "축산", "비료"]):
        return ["현장 신청 추이", "반복 이용률", "보급 범위"]
    return []


def _infer_indirect_path_hint(card: Dict[str, Any]) -> str:
    text = _card_text_blob(card)
    if any(k in text for k in ["배송", "물류", "바로배송", "새벽배송", "유통"]):
        return "이 서비스가 실제로 자리 잡으면 주문 빈도, 배송 운영, 포장·보관 같은 현장 수요가 붙는지 같이 볼 수 있습니다."
    if any(k in text for k in ["플랫폼", "앱", "서비스", "구독"]):
        return "이게 단발 소식으로 끝나지 않으면 이용자 수, 반복 이용률, 운영 인프라 쪽으로 확산되는지 볼 수 있습니다."
    if any(k in text for k in ["미생물", "농업", "축산", "비료", "친환경"]):
        return "이런 흐름이 커지면 관련 유통, 보급, 현장 적용 서비스 쪽 수요가 붙는지 연결해서 볼 수 있습니다."
    if any(k in text for k in ["실증", "도입", "상용화", "출시"]):
        return "핵심은 이 이슈가 실제 예산·발주·원가 변화로 이어지는지입니다."
    pathway = _brief_trim_line(str(card.get("pathway") or "").strip(), 120)
    result = _brief_trim_line(str(card.get("result") or "").strip(), 120)
    if pathway and result:
        return _friendly_sentence(f"이 뉴스를 굳이 연결해서 보면 {pathway}를 거쳐 {result}")
    if result:
        return _friendly_sentence(f"이게 실제로 커지면 {result}")
    return "이건 직접 시장 뉴스는 아니어도, 실제 확산이 붙으면 주변 수요가 어디로 번질지 생각해볼 수 있는 이슈예요."


def _friend_style_opening(card: Dict[str, Any], link_mode: str) -> str:
    flags = _story_flags(card)
    axis = _story_event_axis(card)
    if flags["geo"]:
        return "이건 단순히 국제 뉴스 하나 나왔다 수준으로 보면 아쉬운 뉴스예요."
    if flags["semi"]:
        if axis == "ai_policy":
            return "이건 단순히 AI 기업 하나 제재받았다 수준으로 보면 아쉬운 뉴스예요."
        return "이건 단순히 오늘 반도체주가 좀 약하다 수준으로 보면 아쉬운 뉴스예요."
    if flags["housing"]:
        if axis == "housing_policy":
            return "이건 그냥 대통령 개인 재산 뉴스 하나로 보면 아쉬운 뉴스예요."
        return "이건 그냥 부동산 기사 하나 떴다 수준으로 보면 아쉬운 뉴스예요."
    if flags["rates"]:
        return "이건 그냥 지표 숫자 하나 나왔다 수준으로 보면 아쉬운 뉴스예요."
    if flags["fx"]:
        return "이건 그냥 환율이 조금 움직였다 수준으로 보면 아쉬운 뉴스예요."
    if flags["energy"]:
        return "이건 그냥 유가 뉴스 하나 나왔다 수준으로 보면 아쉬운 뉴스예요."
    if flags["leverage"]:
        return "이건 그냥 증시 과열 기사 하나 나왔다 수준으로 보면 아쉬운 뉴스예요."
    if link_mode == "indirect":
        if flags["service"] or flags["agri"]:
            return "이건 그냥 서비스 소식 하나 나왔다 정도로 넘기면 아쉬운 뉴스예요."
        return "이건 그냥 생활 뉴스처럼 지나가면 아쉬운 뉴스예요."
    if flags["weather"]:
        return "이건 그냥 날씨 한 줄로 보고 넘기면 아쉬운 뉴스예요."
    return "이건 제목만 훑고 넘기기보다, 실제 의미를 한 번 더 봐야 하는 뉴스예요."


def _friend_style_concern(card: Dict[str, Any], link_mode: str) -> str:
    flags = _story_flags(card)
    text = _card_text_blob(card)
    axis = _story_event_axis(card)
    source_meaning = _friend_style_source_meaning(card)
    prefer_story_specific = (
        (flags["geo"] and axis != "geo_general")
        or (flags["semi"] and (flags["demand_weakness"] or flags["capex"] or flags["ai_policy"]))
        or flags["housing"]
        or flags["leverage"]
    )
    if source_meaning and not prefer_story_specific:
        if link_mode == "general" and any(k in source_meaning for k in ["시장", "자금", "비중", "대응", "투자"]):
            source_meaning = ""
    if source_meaning:
        cleaned = source_meaning.strip()
        if cleaned.endswith("."):
            cleaned = cleaned[:-1]
        return cleaned + "."
    if flags["geo"]:
        if axis == "geo_response":
            return "중동 긴장이 커질수록 국내에서는 교민 안전이나 외교 대응처럼 현실 대응 부담도 함께 커질 수 있다는 점입니다."
        if axis == "geo_retaliation":
            return "이란 쪽 보복이 현실화되면 긴장이 말이 아니라 실제 보복 사이클로 들어갈 수 있다는 점입니다."
        if axis == "geo_missile":
            return "실제 미사일 탐지나 방공망 가동이 붙으면 긴장 뉴스가 확인 단계로 넘어간다는 점입니다."
        if axis == "geo_escalation":
            return "공격 이후 메시지가 더 강경해지면 단기 충돌이 아니라 확전 우려로 읽힐 수 있다는 점입니다."
        if flags["geo_attack"]:
            if flags["geo_scope"]:
                return "중동 긴장이 단발 충돌이 아니라 해상·공중까지 걸친 작전 범위로 넓어질 수 있다는 점입니다."
            if flags["geo_official"]:
                return "공격 보도에 당국자 확인까지 붙으면 시장이 이걸 일회성 소문보다 공식 군사행동으로 받아들일 수 있다는 점입니다."
            if flags["geo_ongoing"]:
                return "이미 벌어진 사건을 설명하는 게 아니라 충돌이 아직 진행형일 수 있다는 점입니다."
            return "중동 긴장이 말 단계가 아니라 실제 충돌 수위로 번질 수 있다는 점입니다."
        if flags["geo_talks"]:
            return "협상은 이어져도 미국 쪽 톤이 강경하면 긴장 완화 기대가 다시 꺾일 수 있다는 점입니다."
        if any(k in text for k in ["이란", "중동", "핵", "제재"]):
            return "이란 관련 불확실성이 다시 커질 수 있고, 그게 유가나 안전자산 쪽 반응으로 번질 수 있다는 점입니다."
        if any(k in text for k in ["관세", "무역", "tariff", "trade"]):
            return "관세나 무역 갈등이 다시 세지면 기업 실적 기대와 환율 반응이 같이 흔들릴 수 있다는 점입니다."
        return "정책이나 외교 불확실성이 커지면 시장이 위험자산보다 안전한 쪽으로 움직일 수 있다는 점입니다."
    if flags["rates"]:
        return "시장이나 업계가 금리 숫자 자체보다 앞으로의 금리 기대가 예상과 다르게 움직일 수 있다고 보는 점입니다."
    if flags["fx"]:
        return "환율이 잠깐 튄 게 아니라 실제 자금 이동 신호일 수도 있다는 점입니다."
    if flags["semi"]:
        if axis == "ai_policy":
            return "AI 사용이나 공급 정책이 흔들리면 관련 기업 실적보다 먼저 정책 리스크 프리미엄이 붙을 수 있다는 점입니다."
        if flags["demand_weakness"]:
            return "시장이 걱정하는 건 반도체랑 AI 쪽 수요가 예전만큼 강하지 않을 수도 있다는 점입니다."
        if flags["capex"]:
            return "기업들이 설비투자 속도를 늦추면서 업황 기대를 다시 낮춰볼 수 있다는 점입니다."
        return "반도체와 AI 관련 업황 기대가 생각보다 빨리 꺾일 수 있다는 점입니다."
    if flags["housing"]:
        if axis == "housing_policy":
            return "시장이나 정책을 보는 사람들은 이걸 개인 매매보다도 부동산 정상화 메시지로 읽을 수 있다는 점입니다."
        return "주택시장 뉴스는 가격 숫자보다 매도자와 매수자 심리가 먼저 흔들릴 수 있다는 점입니다."
    if flags["energy"]:
        return "유가 움직임이 단순 뉴스로 끝나지 않고 물가나 기업 비용 부담으로 번질 수 있다는 점입니다."
    if flags["leverage"]:
        return "지수가 오르는 것보다 더 빠르게 신용거래가 불어나면 작은 조정도 변동성을 크게 키울 수 있다는 점입니다."
    if link_mode == "indirect":
        return _infer_indirect_path_hint(card)
    if flags["weather"]:
        return "기상 변수는 단순 체감보다 물류 지연·운임·에너지 수요 같은 비용 경로를 통해 시장에 반영될 수 있다는 점입니다."
    result = _brief_trim_line(str(card.get("result") or "").strip(), 120)
    if result:
        return _friendly_sentence(f"핵심은 이 변화가 이어지면 {result}")
    return "이 이슈가 단발 화제가 아니라 실제 변화로 이어질 수도 있다는 점입니다."


def _friend_style_one_liner(card: Dict[str, Any], link_mode: str) -> str:
    flags = _story_flags(card)
    text = _card_text_blob(card)
    axis = _story_event_axis(card)
    if flags["geo"]:
        if axis == "geo_response":
            return "이 뉴스는 시장 숫자보다 실제 대응 수위가 커지는지 보는 게 맞아요."
        if axis == "geo_retaliation":
            return "이 뉴스는 발언보다 실제 보복 단계 진입 여부를 봐야 해요."
        if axis == "geo_missile":
            return "이 뉴스는 추측보다 실제 군사 확인 단계로 봐야 하는 뉴스예요."
        if axis == "geo_escalation":
            return "이 뉴스는 단기 충돌보다 확전 메시지 강도를 봐야 하는 뉴스예요."
        if flags["geo_attack"]:
            if flags["geo_scope"]:
                return "이 뉴스는 단발 충돌보다 작전 범위를 봐야 하는 뉴스예요."
            if flags["geo_official"]:
                return "이 뉴스는 소문보다 공식 확인의 무게가 붙는 국면으로 봐야 해요."
            if flags["geo_ongoing"]:
                return "이 뉴스는 결과보다 진행형 충돌인지 먼저 봐야 하는 뉴스예요."
            return "이 뉴스는 발언보다 충돌 수위 자체를 봐야 하는 뉴스예요."
        if flags["geo_talks"]:
            return "이 뉴스는 합의 기대보다 협상 톤 변화를 봐야 하는 뉴스예요."
        return "이 뉴스는 확정 정보보다 불확실성의 방향을 보는 게 맞아요."
    if flags["rates"]:
        return "이 뉴스는 숫자보다 금리 기대 변화가 핵심인 뉴스예요."
    if flags["fx"]:
        return "이 뉴스는 환율 수준보다 자금 이동의 강도를 보는 뉴스예요."
    if flags["semi"]:
        if axis == "ai_policy":
            return "이 뉴스는 실적보다 AI 정책 리스크가 어떻게 번지는지 보는 게 핵심이에요."
        if flags["demand_weakness"]:
            return "이 뉴스는 가격보다 업황 기대가 흔들리는 신호로 읽는 게 맞아요."
        return "이 뉴스는 기사보다 업황 기대가 실제 숫자로 이어지는지 보는 게 핵심이에요."
    if flags["housing"]:
        if axis == "housing_policy":
            return "이 뉴스는 개인 매매보다 주택시장에 주는 메시지로 읽는 게 맞아요."
        return "이 뉴스는 가격보다 주택시장 심리 변화 신호로 보는 게 맞아요."
    if flags["energy"]:
        return "이 뉴스는 유가보다 비용 압력이 번지는지 보는 뉴스예요."
    if flags["leverage"]:
        return "이 뉴스는 상승폭보다 과열된 레버리지가 얼마나 쌓였는지 보는 게 핵심이에요."
    if link_mode == "indirect":
        if flags["service"] or flags["agri"]:
            return "이 뉴스는 시작 자체보다 실제 확산 속도를 먼저 봐야 해요."
        return "이 뉴스는 화제보다 실제 확산 여부를 먼저 봐야 해요."
    if link_mode == "general":
        if flags["weather"]:
            return "이 뉴스는 분위기보다 실제 영향 시간대를 먼저 보는 게 맞아요."
        if _brief_trim_line(str(card.get("result") or "").strip(), 90):
            return "이 뉴스는 사실보다 실제 파급이 어디까지 이어지는지 보는 게 맞아요."
        return "이 뉴스는 시장 해석보다 사실관계와 실제 파급 범위를 먼저 보는 게 맞아요."
    return "이 뉴스는 단정적인 해석보다 후속 확인이 더 중요한 뉴스예요."


def _friend_style_consequence(card: Dict[str, Any], link_mode: str) -> str:
    flags = _story_flags(card)
    text = _card_text_blob(card)
    axis = _story_event_axis(card)
    if flags["semi"]:
        if axis == "ai_policy":
            return "이렇게 되면 기업 가치보다도 정책 규제 방향에 따라 관련 종목 변동성이 먼저 커질 수 있어요."
        return "이런 걱정이 커지면 관련 기업들 실적 기대도 같이 낮아질 수 있어요."
    if flags["housing"]:
        if axis == "housing_policy":
            return "이렇게 되면 매물 확대 기대나 거래 심리 변화가 실제 시장 반응으로 먼저 이어질 수 있어요."
        return "이렇게 되면 호가보다 먼저 거래량이나 매수 심리 변화가 더 빨리 드러날 수 있어요."
    if flags["geo"]:
        if axis == "geo_response":
            return "이렇게 되면 시장 반응과 별개로 정부 대응 수위나 안전 조치가 더 빨라질 수 있어요."
        if axis == "geo_retaliation":
            return "이렇게 되면 유가와 안전자산 쪽 반응이 한 번 더 강하게 출렁일 수 있어요."
        if axis == "geo_missile":
            return "이렇게 되면 안전자산 선호와 장중 변동성이 더 즉각적으로 반응할 수 있어요."
        if axis == "geo_escalation":
            return "이렇게 되면 시장이 짧은 충돌보다 더 긴 긴장 국면을 가격에 반영할 수 있어요."
        if flags["geo_attack"]:
            if flags["geo_scope"]:
                return "이렇게 되면 유가뿐 아니라 중동 에너지 경로 불안 우려까지 같이 커질 수 있어요."
            if flags["geo_official"]:
                return "이렇게 되면 유가와 달러 반응이 단기 충격이 아니라 조금 더 길게 이어질 수 있어요."
            if flags["geo_ongoing"]:
                return "이렇게 되면 장중 변동성도 한 번 출렁이고 끝나지 않을 수 있어요."
            return "이렇게 되면 유가와 안전자산 쪽 반응이 더 즉각적으로 커질 수 있어요."
        if flags["geo_talks"]:
            return "이렇게 되면 시장이 기대했던 긴장 완화 시나리오가 다시 흔들릴 수 있어요."
        if any(k in text for k in ["이란", "중동", "핵", "제재"]):
            return "이 경우 유가나 달러, 안전자산 쪽 반응이 먼저 커질 수 있어요."
        if any(k in text for k in ["관세", "무역", "tariff", "trade"]):
            return "이렇게 되면 환율과 수출주 쪽 반응이 먼저 예민해질 수 있어요."
        return "이 경우 환율이나 지수 변동성이 먼저 커질 수 있어요."
    if flags["rates"]:
        return "이 차이가 커지면 성장주와 가치주 쪽 강약도 다시 달라질 수 있어요."
    if flags["fx"]:
        return "이렇게 되면 수입 원가 부담 기업과 수출 기업의 체감이 달라질 수 있어요."
    if flags["energy"]:
        return "이렇게 되면 비용 민감 업종들 전망도 같이 흔들릴 수 있어요."
    if flags["leverage"]:
        return "이렇게 되면 지수가 조금만 흔들려도 신용 반대매매 압력이 더 빨리 커질 수 있어요."
    if link_mode == "indirect":
        if any(k in text for k in ["배송", "물류", "바로배송", "유통"]):
            return "실제로 확산되면 배송 운영, 지역 물류, 포장·보관 같은 주변 수요도 같이 붙는지 볼 수 있어요."
        if any(k in text for k in ["미생물", "농업", "축산", "비료"]):
            return "실제로 수요가 붙으면 관련 유통과 현장 적용 서비스 쪽도 같이 늘어나는지 볼 수 있어요."
        return "실제 확산이 붙으면 예산·발주·원가 경로를 통해 관련 섹터 수익 추정치 조정으로 이어질 수 있어요."
    if flags["weather"]:
        return "이렇게 되면 물류 차질과 운임·보험 비용 변동이 동시에 커지면서 관련 업종 실적 가정이 흔들릴 수 있어요."
    result = _brief_trim_line(str(card.get("result") or "").strip(), 120)
    if result:
        return _friendly_sentence(f"이 흐름이 이어지면 {result}")
    return ""


def _friend_style_default_checks(card: Dict[str, Any], link_mode: str) -> List[str]:
    flags = _story_flags(card)
    axis = _story_event_axis(card)
    if flags["geo"] and link_mode == "direct":
        if axis == "geo_response":
            return ["정부 대응 수위", "교민 안전 조치", "상대국 대응 일정"]
        if axis == "geo_retaliation":
            return ["보복 실행 여부", "국제유가 반응", "안전자산 움직임"]
        if axis == "geo_missile":
            return ["추가 미사일 탐지", "방공망 가동 범위", "국제유가 반응"]
        if axis == "geo_escalation":
            return ["미국 공식 발표 수위", "추가 군사 조치", "유가나 달러 반응"]
        if flags["geo_attack"] and flags["geo_scope"]:
            return ["추가 타격 범위", "국제유가 반응", "공식 군사 브리핑"]
        if flags["geo_attack"] and flags["geo_official"]:
            return ["미국 공식 발표 수위", "추가 타격 여부", "유가나 달러 반응"]
        if flags["geo_attack"] and flags["geo_ongoing"]:
            return ["추가 타격 여부", "국제유가 반응", "장중 시장 변동성"]
        if flags["geo_talks"]:
            return ["미국 발언 수위", "추가 협상 일정", "유가나 달러 반응"]
        return ["공식 확인자료", "유가나 달러 반응", "추가 발표 여부"]
    if flags["semi"] and link_mode == "direct":
        if axis == "ai_policy":
            return ["정부 규제 문구", "기업 사용 제한 범위", "관련 종목 변동성"]
        if flags["demand_weakness"]:
            return ["기업들의 설비투자 계획", "재고 흐름", "수요 전망"]
        if flags["capex"]:
            return ["기업들의 설비투자 계획", "고객사 주문 흐름", "가이던스 변화"]
        return ["실적 가이던스", "재고 흐름", "수요 전망"]
    if flags["housing"] and link_mode == "direct":
        if axis == "housing_policy":
            return ["정부 부동산 메시지", "매물 증가 흐름", "주택 거래량"]
        return ["주택 거래량", "매물 증가 흐름", "가격 반응"]
    if flags["leverage"] and link_mode == "direct":
        return ["신용거래잔고 추이", "반대매매 위험", "지수 변동성"]
    return []


def _friend_style_watch_text(card: Dict[str, Any], checks: List[str], link_mode: str) -> str:
    focuses: List[str] = []
    for item in checks:
        focus = _friendly_check_focus(item)
        if focus:
            focuses.append(focus)
    if not focuses:
        return ""
    joined = ",\n".join(focuses[:3])
    if link_mode == "indirect":
        return (
            "그래서 지금은 이걸 바로 수혜라고 단정하기보다,\n"
            f"{joined} 같은 지표를 먼저 확인하는 게 더 중요합니다."
        )
    if link_mode == "general":
        return (
            "그래서 지금은 제목만 보고 단정하기보다,\n"
            f"{joined} 같은 지표를 먼저 확인하는 게 더 중요합니다."
        )
    return (
        "그래서 지금은 하루 주가나 헤드라인보다,\n"
        f"{joined} 같은 지표를 먼저 보는 게 더 중요합니다."
    )


def _stable_variant_seed(card: Dict[str, Any]) -> int:
    base = str(card.get("headline") or card.get("what_happened") or card.get("summary") or "")
    return sum(ord(ch) for ch in base) % 997 if base else 0


def _pick_variant(card: Dict[str, Any], options: List[str], offset: int = 0) -> str:
    if not options:
        return ""
    idx = (_stable_variant_seed(card) + offset) % len(options)
    return str(options[idx])


def _naturalize_sentence(text: str) -> str:
    s = re.sub(r"\s+", " ", str(text or "").strip())
    s = re.sub(r"^(쉽게 말해|한 줄로 말하면|정리하면)\s*", "", s)
    s = s.strip(" .")
    if not s:
        return ""
    if s[-1] not in ".!?":
        s += "."
    return s


def _dedupe_sentence_lines(lines: List[str], threshold: float = 0.8) -> List[str]:
    out: List[str] = []
    for raw in lines:
        line = _naturalize_sentence(raw)
        if not line:
            continue
        if any(_brief_line_similarity(line, prev) >= threshold for prev in out):
            continue
        out.append(line)
    return out


def _is_placeholder_summary_line(text: str) -> bool:
    lower = str(text or "").strip().lower()
    if not lower:
        return True
    return any(
        key in lower
        for key in [
            "제목 외 핵심 사실은 기사 본문 추가 확인이 필요합니다",
            "기사 본문 추가 확인이 필요합니다",
            "핵심 사실 확인이 필요합니다",
            "핵심 사실 확인 중입니다",
            "핵심 사실 확인 중",
            "관련 사실 확인 중입니다",
            "사실 확인 중입니다",
        ]
    )


def _first_fact_sentence(card: Dict[str, Any]) -> str:
    facts = card.get("facts") if isinstance(card.get("facts"), list) else []
    headline = _brief_trim_line(str(card.get("headline") or "").strip(), 150)
    for raw in facts:
        line = _brief_trim_line(str(raw or "").strip(), 150)
        if not line or _is_placeholder_summary_line(line):
            continue
        if headline and _brief_line_similarity(headline, line) >= 0.84:
            continue
        if _is_low_quality_title(line):
            continue
        return line
    return ""


def _strip_sentence_lead(text: str) -> str:
    s = _naturalize_sentence(text)
    s = re.sub(
        r"^(그래서|결국 다음 반응은|결국|이렇게 되면|이 경우|이 흐름이 이어지면|우선|먼저|핵심은)\s+",
        "",
        s,
    )
    return _naturalize_sentence(s)


def _sentence_chunks(text: str) -> List[str]:
    raw = re.sub(r"\s+", " ", str(text or "").strip())
    if not raw:
        return []
    parts = re.split(r"(?<=[.!?])\s+", raw)
    return [p.strip() for p in parts if str(p).strip()]


def _clean_story_slot_text(text: str) -> str:
    raw = re.sub(r"\s+", " ", str(text or "").strip())
    if not raw:
        return ""
    raw = re.sub(r"^(쉽게 말해|일단|우선|핵심은|포인트는|의미를 붙이면|시장이나 업계가 보는 지점은)\s*", "", raw)
    raw = re.sub(r"\b대응은\s*.*$", "", raw).strip(" /,")
    pieces = _sentence_chunks(raw)
    if not pieces:
        return ""
    return _naturalize_sentence(pieces[0])


def _is_generic_story_sentence(text: str) -> bool:
    line = _naturalize_sentence(text)
    if not line:
        return True
    lower = line.lower()
    generic_patterns = [
        "후속 기사로 사실이 확인될수록",
        "심리 변화가 실제 자금 이동으로 이어질 가능성",
        "후속 확인 신호에 따라",
        "실제 자금 이동으로 이어질 수 있음",
        "there are no reports of casualties",
        "officials say",
        "시장 심리와 관련 업종 기대치",
        "단기 가격/심리 변동을 만들 수 있습니다",
    ]
    if any(p in lower for p in generic_patterns):
        return True
    alpha_count = sum(ch.isascii() and ch.isalpha() for ch in line)
    korean_count = sum("\uac00" <= ch <= "\ud7a3" for ch in line)
    if alpha_count >= 12 and alpha_count > korean_count:
        return True
    return False


def _extract_action_fragment(text: str) -> str:
    raw = re.sub(r"\s+", " ", str(text or "").strip())
    if not raw:
        return ""
    if _is_placeholder_summary_line(raw):
        return ""
    raw = re.sub(r"([가-힣A-Za-z])(\d{4}\.\d{1,2}\.\d{1,2})", r"\1 \2", raw)
    raw = re.sub(r"\b(\d{4}\.\d{1,2}\.\d{1,2})\s+\1\b", r"\1", raw)
    m = re.search(
        r"주체:\s*(?P<subject>.+?)\s*/\s*행동:\s*(?P<action>.+?)(?:\s*/\s*영향:\s*(?P<impact>.+))?$",
        raw,
    )
    if m:
        subject = _brief_trim_line(m.group("subject") or "", 36)
        action = _brief_trim_line(m.group("action") or "", 150)
        if action and not _is_placeholder_summary_line(action):
            if subject and subject not in action:
                return _naturalize_sentence(f"{subject} {action}")
            return _naturalize_sentence(action)
        return ""
    cleaned = raw
    cleaned = re.sub(r"주체:\s*", "", cleaned)
    cleaned = re.sub(r"\s*/\s*행동:\s*", ", ", cleaned)
    cleaned = re.sub(r"\s*/\s*영향:\s*", ", ", cleaned)
    if _is_placeholder_summary_line(cleaned):
        return ""
    return _naturalize_sentence(_brief_trim_line(cleaned, 160))


def _primary_fact_sentence(card: Dict[str, Any]) -> str:
    candidates = [
        _extract_action_fragment(str(card.get("key_fact") or "").strip()),
        _extract_action_fragment(str(card.get("what_happened") or "").strip()),
        _extract_action_fragment(str(card.get("summary") or "").strip()),
        _first_fact_sentence(card),
    ]
    for raw in candidates:
        line = _naturalize_sentence(raw)
        if line and not _is_placeholder_summary_line(line):
            return line
    return ""


def _meaning_sentence(card: Dict[str, Any], link_mode: str) -> str:
    fact = _primary_fact_sentence(card)
    candidates = [
        _clean_story_slot_text(str(card.get("why_important") or "").strip()),
        _clean_story_slot_text(str(card.get("why_now") or "").strip()),
        _clean_story_slot_text(_friend_style_concern(card, link_mode)),
    ]
    for raw in candidates:
        line = _naturalize_sentence(raw)
        if not line:
            continue
        if _is_generic_story_sentence(line):
            continue
        if fact and _brief_line_similarity(fact, line) >= 0.68:
            continue
        return line
    return ""


def _compressed_watch_sentence(card: Dict[str, Any], checks: List[str], link_mode: str) -> str:
    watch_line = _clean_story_slot_text(str(card.get("watch_line") or "").strip())
    if watch_line:
        watch_line = re.sub(r"^(내일은|지금은|다음으로는)\s*", "", watch_line)
        watch_line = re.sub(r"\s*같이 보면 됩니다\.?$", "", watch_line)
        watch_line = re.sub(r"\s*먼저 확인하면 됩니다\.?$", "", watch_line)
        watch_line = re.sub(r"\s*보면 됩니다\.?$", "", watch_line)
        watch_line = watch_line.replace("반응를", "반응을")
        return _naturalize_sentence(f"지금은 {watch_line}")
    return _friend_style_watch_sentence(card, checks, link_mode)


def _friend_style_watch_sentence(card: Dict[str, Any], checks: List[str], link_mode: str) -> str:
    focuses: List[str] = []
    for item in checks:
        focus = _friendly_check_focus(item)
        if focus:
            focuses.append(focus)
    focuses = _brief_unique_lines(focuses, max_items=2, threshold=0.82)
    if not focuses:
        return ""
    joined = _friendly_join_checks(focuses)
    if link_mode == "indirect":
        return _naturalize_sentence(f"지금은 {joined}부터 확인해 두는 편이 낫습니다")
    if link_mode == "general":
        return _naturalize_sentence(f"지금은 {joined} 같이 챙겨봐야 흐름이 또렷해집니다")
    return _naturalize_sentence(f"다음으로는 {joined} 같이 보면 됩니다")


def _friend_style_takeaway_sentence(card: Dict[str, Any], link_mode: str) -> str:
    takeaway = _naturalize_sentence(_friend_style_one_liner(card, link_mode))
    if not takeaway:
        return ""
    prefix = _pick_variant(
        card,
        [
            "정리하면",
            "결국",
            "투자 관점에서는",
            "핵심만 남기면",
        ],
        offset=19,
    )
    return _naturalize_sentence(f"{prefix} {takeaway}")


def _friend_style_body_sentences(card: Dict[str, Any], link_mode: str, checks: List[str]) -> List[str]:
    headline = _brief_trim_line(str(card.get("headline") or "").strip(), 88)
    fact_line = _primary_fact_sentence(card)
    if headline and fact_line and _brief_line_similarity(headline, fact_line) >= 0.8:
        fact_line = ""
    meaning_line = _meaning_sentence(card, link_mode)
    watch = _compressed_watch_sentence(card, checks, link_mode)
    if not meaning_line:
        consequence = _strip_sentence_lead(_friend_style_consequence(card, link_mode))
        if consequence and (not fact_line or _brief_line_similarity(fact_line, consequence) < 0.72):
            meaning_line = consequence

    return _dedupe_sentence_lines([fact_line, meaning_line, watch], threshold=0.76)


def _build_friend_style_news_paragraph(card: Dict[str, Any]) -> str:
    headline = _brief_trim_line(str(card.get("headline") or "").strip(), 88)
    link_mode = _infer_news_link_mode(card)
    axis = _story_event_axis(card)
    default_checks = _friend_style_default_checks(card, link_mode)
    raw_checks: List[str] = []
    for q in (card.get("what_to_check_next") or []):
        if str(q).strip():
            raw_checks.append(str(q).strip())
    if not raw_checks:
        next_checks = card.get("next_checks") if isinstance(card.get("next_checks"), list) else []
        for entry in next_checks:
            if not isinstance(entry, dict):
                continue
            indicator = str(entry.get("indicator") or "").strip()
            if indicator:
                raw_checks.append(indicator)
    if not raw_checks:
        for q in (card.get("next_signals") or []):
            if str(q).strip():
                raw_checks.append(str(q).strip())
    next_check_line = str(card.get("next_check_line") or "").strip()
    if next_check_line:
        raw_checks.append(next_check_line)
    generic_direct_checks = {
        "공식 확인자료",
        "후속 시장 반응",
        "정부/당국 공식 발표문",
        "유가나 달러 반응",
        "추가 발표 여부",
        "후속 기사",
    }
    if axis == "ai_policy" and default_checks:
        raw_checks = default_checks
    if default_checks and (
        not raw_checks
        or all(str(x).strip() in generic_direct_checks for x in raw_checks[:2])
    ):
        raw_checks = default_checks
    if link_mode == "indirect":
        generic_indirect_checks = {"공식 확인자료", "후속 시장 반응", "정부/당국 공식 발표문"}
        if not raw_checks or all(str(x).strip() in generic_indirect_checks for x in raw_checks[:2]):
            raw_checks = _friend_style_indirect_checks(card) or raw_checks
    checks = _brief_unique_lines(raw_checks, max_items=2, threshold=0.82)
    title_line = headline or _brief_plain_what_line(card) or "핵심 뉴스"
    body = _friend_style_body_sentences(card, link_mode, checks)
    if not body:
        fallback = _dedupe_sentence_lines(
            [
                _brief_plain_what_line(card),
                _friend_style_concern(card, link_mode),
                _friend_style_takeaway_sentence(card, link_mode),
            ],
            threshold=0.78,
        )
        body = fallback
    return "\n\n".join([title_line] + [line for line in body if str(line).strip()]).strip()


def _build_friend_style_news_lines(
    *,
    final_cards: List[Dict[str, Any]],
    covered_categories: List[str],
    covered_themes: List[str],
) -> List[str]:
    del covered_categories, covered_themes
    cards = [c for c in (final_cards or []) if isinstance(c, dict)]
    target_items = 3
    cards.sort(
        key=lambda c: (
            2 if _infer_news_link_mode(c) == "direct" else 1 if _infer_news_link_mode(c) == "indirect" else 0,
            _carryover_axis_priority(_story_event_axis(c)),
            int(c.get("final_score", 0) or 0),
            int(c.get("impact_score", 0) or 0),
        ),
        reverse=True,
    )
    eligible_cards = [
        c
        for c in cards
        if _friend_style_renderable(c) and _infer_news_link_mode(c) in {"direct", "indirect"}
    ]
    if len(eligible_cards) < 2:
        for card in cards:
            if card in eligible_cards:
                continue
            if not _friend_style_renderable(card):
                continue
            eligible_cards.append(card)
            if len(eligible_cards) >= target_items:
                break
    if len(eligible_cards) < target_items:
        for card in cards:
            if card in eligible_cards:
                continue
            if not _friend_style_salvageable(card):
                continue
            eligible_cards.append(card)
            if len(eligible_cards) >= target_items:
                break
    selected_cards: List[Dict[str, Any]] = []
    seen_signatures: set[tuple[str, str, str]] = set()
    seen_axes: set[str] = set()
    seen_headlines: List[str] = []
    for card in eligible_cards:
        if len(selected_cards) >= target_items:
            break
        link_mode = _infer_news_link_mode(card)
        meaning = _meaning_sentence(card, link_mode)
        if not meaning:
            continue
        axis = _story_event_axis(card)
        concern = meaning or _friend_style_concern(card, link_mode)
        one_liner = _compressed_watch_sentence(card, [], link_mode) or _friend_style_one_liner(card, link_mode)
        headline = str(card.get("headline") or "")
        signature = (
            axis,
            concern[:90].strip().lower(),
            one_liner[:90].strip().lower(),
        )
        if signature in seen_signatures:
            continue
        if axis in seen_axes and axis != "general":
            continue
        if any(_headlines_too_similar(headline, prior) for prior in seen_headlines):
            continue
        seen_signatures.add(signature)
        seen_axes.add(axis)
        seen_headlines.append(headline)
        selected_cards.append(card)
    if len(selected_cards) < min(4, target_items):
        for card in eligible_cards:
            if len(selected_cards) >= target_items:
                break
            if card in selected_cards:
                continue
            link_mode = _infer_news_link_mode(card)
            meaning = _meaning_sentence(card, link_mode)
            if not meaning:
                continue
            axis = _story_event_axis(card)
            concern = meaning or _friend_style_concern(card, link_mode)
            one_liner = _compressed_watch_sentence(card, [], link_mode) or _friend_style_one_liner(card, link_mode)
            headline = str(card.get("headline") or "")
            signature = (
                axis,
                concern[:90].strip().lower(),
                one_liner[:90].strip().lower(),
            )
            if signature in seen_signatures:
                continue
            if axis in seen_axes and axis != "general":
                continue
            if any(_headlines_too_similar(headline, prior) for prior in seen_headlines):
                continue
            seen_signatures.add(signature)
            seen_axes.add(axis)
            seen_headlines.append(headline)
            selected_cards.append(card)
    if len(selected_cards) < 3:
        for card in eligible_cards:
            if len(selected_cards) >= target_items:
                break
            if card in selected_cards:
                continue
            link_mode = _infer_news_link_mode(card)
            if not _meaning_sentence(card, link_mode):
                continue
            selected_cards.append(card)
    if not selected_cards:
        fallback_cards = [c for c in cards if _is_market_relevant_card(c)][:3]
        if not fallback_cards:
            return ["지금은 표시할 만한 핵심 뉴스가 정리되지 않았습니다."]
        selected_cards = fallback_cards
    return [
        f"{idx}. {paragraph}"
        for idx, paragraph in enumerate((_build_friend_style_news_paragraph(card) for card in selected_cards), start=1)
        if paragraph
    ]


def _build_structured_news_summary_payload(
    *,
    today_kst: str,
    final_cards: List[Dict[str, Any]],
    covered_categories: List[str],
    covered_themes: List[str],
    missing_categories: List[str],
    gate_config: Optional[Dict[str, Any]] = None,
    shadow_report: Optional[Dict[str, Any]] = None,
    selection_contract: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    if not final_cards:
        return {
            "text": "표시 가능한 핵심 뉴스가 없습니다. 잠시 후 다시 시도해 주세요.",
            "items": [],
            "quality_metrics": {
                "item_count": 0,
                "structure_coverage_ratio": 0.0,
                "keyword_coverage_ratio": 0.0,
                "generic_ratio": 1.0,
                "duplicate_ratio": 1.0,
                "conclusion_useful_ratio": 0.0,
                "item_distinct_ratio": 0.0,
                "overall_quality_score": 0.0,
            },
        }
    del today_kst, missing_categories
    display_limit = max(4, _env_int("POLYMATH_NEWS_BRIEF_DISPLAY_ITEMS", 4))
    min_display_items = max(2, min(display_limit, _env_int("POLYMATH_NEWS_BRIEF_MIN_DISPLAY_ITEMS", 3)))
    if POLYMATH_NEWS_BRIEF_STRICT_BEGINNER_TEMPLATE:
        min_display_items = display_limit
    gate_cfg = gate_config if isinstance(gate_config, dict) else {}
    active_gate_profile = str(gate_cfg.get("active_profile") or "base").strip().lower() or "base"
    active_causal_gate_min_score = float(gate_cfg.get("causal_gate_min_score", POLYMATH_NEWS_BRIEF_CAUSAL_GATE_MIN_SCORE) or POLYMATH_NEWS_BRIEF_CAUSAL_GATE_MIN_SCORE)
    active_causal_nli_min_score = float(gate_cfg.get("causal_nli_min_score", POLYMATH_NEWS_BRIEF_CAUSAL_NLI_MIN_SCORE) or POLYMATH_NEWS_BRIEF_CAUSAL_NLI_MIN_SCORE)
    active_causal_macro_overreach_block = bool(
        gate_cfg.get("macro_overreach_block", POLYMATH_NEWS_BRIEF_CAUSAL_MACRO_OVERREACH_BLOCK)
    )
    selection_contract_obj = selection_contract if isinstance(selection_contract, dict) else {}
    try:
        raw_semantic_core_hint = selection_contract_obj.get("semantic_core_cards", -1)
        semantic_core_hint = int(raw_semantic_core_hint if raw_semantic_core_hint is not None else -1)
    except Exception:
        semantic_core_hint = -1
    enforce_watch_only_mode = semantic_core_hint == 0
    enforce_binding_contract = bool(selection_contract_obj.get("enforce_binding"))
    selection_watch_candidates = (
        selection_contract_obj.get("watch_candidates")
        if isinstance(selection_contract_obj.get("watch_candidates"), list)
        else []
    )
    selected_event_ids: List[str] = []
    raw_selected_event_ids = (
        selection_contract_obj.get("selected_event_ids")
        if isinstance(selection_contract_obj.get("selected_event_ids"), list)
        else []
    )
    for event_id in raw_selected_event_ids:
        event_key = str(event_id or "").strip()
        if not event_key or event_key in selected_event_ids:
            continue
        selected_event_ids.append(event_key)
    if not selected_event_ids:
        selected_event_ids = _collect_news_event_ids([c for c in final_cards if isinstance(c, dict)])
    selected_event_id_set = set(selected_event_ids)
    binding_mismatch_count = 0
    entity_alignment_fail_count = 0
    binding_fail_reasons: List[str] = []
    text_blocks: List[str] = []
    actions: List[str] = []
    strict_entries: List[Dict[str, Any]] = []
    strict_core_rows: List[str] = []
    strict_watch_rows: List[str] = []

    def _overview_target_label(item: Dict[str, Any]) -> str:
        axis = str(item.get("axis") or "").strip()
        headline = str(item.get("headline") or "").strip()
        blob = f"{headline} {item.get('why_important','')} {item.get('market_impact','')}".lower()
        if axis.startswith("geo_"):
            return "유가·달러·방산/정유 반응"
        if axis == "trade_industry" or any(k in blob for k in ["공급망", "통상", "관세", "수입산업"]):
            return "원가 민감 소비재·유통·물류"
        if axis == "ai_policy" or any(k in blob for k in ["openai", "오픈ai", "국방부", "ai"]):
            return "AI 인프라·공공/방산 계약주"
        if axis.startswith("semi") or any(k in blob for k in ["반도체", "hbm", "chip", "gpu"]):
            return "반도체 대형주·장비/부품"
        if axis in {"rates", "fx"} or any(k in blob for k in ["금리", "환율", "국채", "달러"]):
            return "원/달러·국채금리·금리 민감주"
        if axis.startswith("housing") or any(k in blob for k in ["부동산", "아파트", "공시가격"]):
            return "건설·은행·주택 거래량"
        if axis == "energy" or any(k in blob for k in ["유가", "원유", "정유", "항공", "화학"]):
            return "정유·항공·화학"
        return ""

    def _overview_flow_line(items: List[Dict[str, Any]]) -> str:
        axes = {str(item.get("axis") or "").strip() for item in items if str(item.get("axis") or "").strip()}
        if any(axis.startswith("geo_") for axis in axes) and any(axis in {"rates", "fx", "trade_industry"} for axis in axes):
            return "오늘 뉴스는 대외 변수와 환율·정책 민감 뉴스가 같이 들어오면서 위험선호보다 방어 신호를 먼저 확인해야 하는 흐름입니다."
        if any(axis.startswith("semi") or axis == "ai_policy" for axis in axes) and "trade_industry" in axes:
            return "오늘 뉴스는 기술 업황 기대와 공급망 비용 이슈가 같이 움직여서 성장 기대와 원가 부담을 함께 봐야 하는 흐름입니다."
        if any(axis.startswith("housing") for axis in axes) and any(axis in {"rates", "fx"} for axis in axes):
            return "오늘 뉴스는 부동산 정책과 금리 민감 신호가 맞물려 거래 심리와 금리 민감 업종을 같이 봐야 하는 흐름입니다."
        if covered_themes:
            joined = ", ".join([str(x) for x in covered_themes[:3]])
            return f"오늘 뉴스는 {joined} 축이 따로 보이지만 실제로는 같은 시장 심리 흐름 안에서 이어지는 기사들입니다."
        if covered_categories:
            joined = ", ".join([str(x) for x in covered_categories[:3]])
            return f"오늘 뉴스는 {joined} 이슈가 따로 보이지만 실제로는 같은 흐름으로 묶어 보는 편이 맞습니다."
        return "오늘 뉴스는 기사 하나씩보다 서로 이어지는 공통 흐름으로 보는 편이 이해가 더 쉽습니다."

    def _overview_causal_lines(items: List[Dict[str, Any]]) -> List[str]:
        axes = {str(item.get("axis") or "").strip() for item in items if str(item.get("axis") or "").strip()}
        blob = " ".join(
            re.sub(r"\s+", " ", f"{item.get('headline','')} {item.get('why_important','')} {item.get('market_impact','')}")
            for item in items
            if isinstance(item, dict)
        ).lower()
        if (
            any(axis in {"rates", "fx"} for axis in axes)
            and any(k in blob for k in ["유가", "원유", "중동", "wti", "brent", "브렌트"])
        ):
            return [
                "발단: 중동 긴장이나 유가 급등 소식과 금리 부담 뉴스가 같은 날 겹치면서 시장이 비용과 안전자산 선호를 동시에 의식하기 시작했습니다.",
                "원인: 유가가 오르면 한국처럼 수입 원가에 민감한 시장은 물가 부담이 커지고, 미국 금리까지 높아지면 달러 자산 선호가 강해져 원화가 약세로 밀리기 쉽습니다.",
                "결과: 그래서 환율 상승, 외국인 수급 둔화, 금리 민감주와 운송·항공·화학 같은 비용 민감 업종 압박이 한 묶음으로 나타날 수 있습니다.",
            ]
        if any(axis.startswith("housing") for axis in axes) and any(axis in {"rates", "fx"} for axis in axes):
            return [
                "발단: 부동산 정책 메시지와 공시가격·금리 뉴스가 같이 나오면서 주택 보유 부담과 거래 심리가 동시에 흔들릴 수 있는 구간이 열렸습니다.",
                "원인: 세금과 대출 부담이 커질지 작아질지에 따라 실수요자와 투자자 판단이 같이 바뀌고, 이 변화가 매수보다 매물과 거래량에 먼저 반영되기 쉽기 때문입니다.",
                "결과: 건설·은행 같은 금리 민감 업종 반응보다 먼저 거래량과 매물 흐름을 확인해야 실제 정책 체감을 읽을 수 있습니다.",
            ]
        if any(axis in {"trade_industry"} for axis in axes) and any(axis in {"rates", "fx"} for axis in axes):
            return [
                "발단: 공급망·통상 기사와 환율 뉴스가 함께 보이면 단순 정책 기사보다 수입 원가 변화 가능성에 먼저 주목해야 합니다.",
                "원인: 관세·통관·물류비 이슈는 원가를 흔들고, 동시에 환율이 오르면 같은 상품을 들여오는 비용이 한 번 더 올라 기업 마진에 이중 부담을 줍니다.",
                "결과: 유통·소비재·부품 조달 업종은 가격 전가 가능성에 따라 주가 차별화가 커질 수 있고, 시장은 후속 제도 일정까지 확인하려 할 가능성이 큽니다.",
            ]
        if any(axis.startswith("semi") or axis == "ai_policy" for axis in axes) and "trade_industry" in axes:
            return [
                "발단: 기술 투자 기대 뉴스와 공급망·통상 기사가 동시에 나오면 성장 서사와 비용 서사가 충돌하는 날로 볼 수 있습니다.",
                "원인: AI·반도체는 수요 기대가 밸류를 밀어 올리지만, 부품 조달과 통상 비용이 같이 커지면 같은 업종 안에서도 수혜와 부담이 갈리기 때문입니다.",
                "결과: 그래서 대형 플랫폼·반도체 본주와 장비·부품주가 같은 방향으로만 움직이지 않을 수 있고, 실제 수주와 가이던스 확인이 더 중요해집니다.",
            ]
        return []

    def _build_overview_text(items: List[Dict[str, Any]]) -> str:
        if not items:
            return ""
        meaning_lines = _brief_unique_lines(
            [str(item.get("why_important") or "").strip() for item in items if str(item.get("why_important") or "").strip()],
            max_items=2,
            threshold=0.78,
        )

        def _axis_subject(axis: str) -> str:
            if axis.startswith("geo_"):
                return "중동/지정학 리스크"
            if axis.startswith("semi") or axis == "ai_policy":
                return "반도체·AI 수급"
            if axis in {"rates", "fx"}:
                return "금리·환율 경로"
            if axis == "trade_industry":
                return "공급망·통상 이슈"
            if axis.startswith("housing"):
                return "부동산·금리 민감도"
            if axis == "energy":
                return "유가·원가 압력"
            return ""

        def _chain_subject(item: Dict[str, Any]) -> str:
            axis = str(item.get("axis") or "").strip()
            axis_subj = _axis_subject(axis)
            if axis_subj:
                return axis_subj
            head = _brief_trim_line(str(item.get("headline") or "").strip(), 68)
            if head and re.search(r"[가-힣]", head):
                return head
            kw_raw = [str(x) for x in (item.get("keywords") or []) if str(x).strip()]
            preferred: List[str] = []
            for kw in kw_raw:
                token = str(kw or "").strip()
                if not token:
                    continue
                if re.search(r"[가-힣]", token):
                    preferred.append(token)
                    continue
                if token.lower() in ENGLISH_ENTITY_ALLOWLIST:
                    preferred.append(token.upper() if token.islower() else token)
            kw_subject = _keyword_phrase(preferred or kw_raw, max_items=2)
            return kw_subject or head or "핵심 이슈"

        chain_candidates: List[str] = []
        used_chain_axes: set[str] = set()
        for item in items:
            axis = str(item.get("axis") or "").strip() or "general"
            if axis in used_chain_axes:
                continue
            if not (
                str(item.get("headline") or "").strip()
                and str(item.get("why_important") or "").strip()
                and str(item.get("market_impact") or "").strip()
            ):
                continue
            used_chain_axes.add(axis)
            chain_candidates.append(
                _brief_trim_line(
                    _naturalize_sentence(
                        f"{_chain_subject(item)}: "
                        f"{_strip_lead_phrase(str(item.get('why_important') or '').strip())} "
                        f"그래서 {_strip_lead_phrase(str(item.get('market_impact') or '').strip())}"
                    ),
                    200,
                )
            )
            if len(chain_candidates) >= 3:
                break
        chain_lines = _brief_unique_lines(chain_candidates, max_items=3, threshold=0.82)
        causal_lines = _overview_causal_lines(items)
        target_lines = _brief_unique_lines(
            [_overview_target_label(item) for item in items if _overview_target_label(item)],
            max_items=3,
            threshold=0.84,
        )
        watch_lines = _brief_unique_lines(
            [str(item.get("checkpoint") or "").strip() for item in items if str(item.get("checkpoint") or "").strip()],
            max_items=2,
            threshold=0.8,
        )
        overview_lines = ["## 오늘 흐름", _overview_flow_line(items)]
        if causal_lines:
            overview_lines.append("")
            overview_lines.append("## 발단-원인-결과")
            overview_lines.extend([f"- {line}" for line in causal_lines])
        if meaning_lines:
            overview_lines.append("")
            overview_lines.append("## 핵심 의미")
            overview_lines.extend([f"- {line}" for line in meaning_lines])
        if chain_lines:
            overview_lines.append("")
            overview_lines.append("## 인과 연결(핵심뉴스 기준)")
            overview_lines.extend([f"- {line}" for line in chain_lines])
        if target_lines:
            overview_lines.append("")
            overview_lines.append("## 연결해서 볼 대상")
            overview_lines.append(f"- {', '.join(target_lines)}")
        if watch_lines:
            overview_lines.append("")
            overview_lines.append("## 지금 볼 포인트")
            overview_lines.extend([f"- {line}" for line in watch_lines])
        return "\n".join(overview_lines).strip()

    def _display_card_is_eligible(card: Dict[str, Any]) -> bool:
        flags = _story_flags(card)
        axis = _story_event_axis(card)
        headline = str(card.get("headline") or "").strip()
        blob = _card_text_blob(card)
        if POLYMATH_NEWS_BRIEF_STRICT_BEGINNER_TEMPLATE and _is_english_dominant_headline(headline):
            return False
        if any(k in headline for k in ["TK 통합법", "신경전", "브리핑", "라운드업"]) or any(
            k in blob for k in ["시황 브리핑", "오늘장", "헤드라인 모음"]
        ):
            return False
        if POLYMATH_NEWS_BRIEF_STRICT_BEGINNER_TEMPLATE and _is_general_news_noise_story(
            title=headline,
            summary=" ".join([str(x) for x in (card.get("facts") or []) if str(x).strip()]) or str(card.get("what_happened") or ""),
            topic=str(card.get("topic") or "일반"),
            category=str(card.get("category") or "국제"),
            outlet=str(card.get("source_line") or ""),
            theme_tags=(card.get("theme_tags") or []),
        ):
            return False
        if POLYMATH_NEWS_BRIEF_STRICT_BEGINNER_TEMPLATE:
            local_infra_noise = any(k in headline for k in ["예타", "지하철", "노선", "연장", "검단", "김포"])
            local_context = f"{headline} {str(card.get('what_happened') or '')} {str(card.get('summary') or '')}".lower()
            market_linked = any(k in local_context for k in ["건설사", "수주", "투자", "원가", "금리", "환율", "증시", "주가", "리츠"])
            if local_infra_noise and not market_linked:
                return False
        if _is_market_relevant_card(card):
            return True
        if axis.startswith("geo_"):
            return True
        return any(
            [
                flags["geo"],
                flags["ai_policy"],
                flags["trade"],
                flags["energy"],
                flags["rates"],
                flags["fx"],
                flags["semi"],
                flags["housing_policy"],
                flags["leverage"],
            ]
        )

    def _contains_display_noise(text: str) -> bool:
        line = str(text or "").strip()
        if not line:
            return True
        noise_patterns = [
            "기사 핵심수치",
            "기사 본문 추가 확인",
            "핵심 사실 확인이 필요합니다",
            "촬영 ",
            " 제공",
            "전경",
            "자료사진",
            "위성사진",
            "캡처파일",
            "스크린샷",
            "screenshot",
            "명백한 범죄",
            "핵심 사실 확인 중입니다",
            "관련 사실 확인 중입니다",
            "사실 확인 중입니다",
        ]
        return any(p in line for p in noise_patterns)

    def _postfix_korean_grammar(line: str) -> str:
        out = str(line or "").strip()
        if not out:
            return ""
        out = out.replace("리스크이 ", "리스크가 ")
        out = out.replace("뉴스이 ", "뉴스가 ")
        out = re.sub(r"\s*수 있음\.?$", " 수 있습니다.", out)
        out = re.sub(r"\s*수 있음\.", " 수 있습니다.", out)
        out = re.sub(r"\b(확대|축소|증가|감소|악화|개선|하락|상승)\s+수 있습니다\.", r"\1될 수 있습니다.", out)
        out = re.sub(r"\s*가능\.$", " 가능성이 있습니다.", out)
        out = re.sub(r"\s+", " ", out).strip()
        return out

    def _clean_display_sentence(text: str, headline: str = "") -> str:
        raw = _sanitize_summary_text(str(text or "").strip(), title=headline)
        raw = _strip_key_value_artifact(raw)
        raw = re.sub(r"\b\d{4}\.\d{1,2}\.\d{1,2}\b", " ", raw)
        raw = re.sub(r"기사 핵심수치\s*:\s*[^.,;]+", " ", raw)
        raw = re.sub(r"\b핵심수치\s*:\s*[^.,;]+", " ", raw)
        raw = re.sub(r"\(\s*핵심수치\s*:\s*[^)]+\)", " ", raw)
        raw = re.sub(r"\b(왼쪽|오른쪽)\s*(첫|두|세|네|다섯|1|2|3|4|5)\s*번째\b", " ", raw)
        raw = re.sub(r"\b(사진|자료|화면)\s*[=:]\s*[^.,;]+", " ", raw)
        raw = re.sub(r"\b(앵커|기자)\s*[=:]?\s*[가-힣A-Za-z\s]{2,20}", " ", raw)
        raw = re.sub(r"(위키피디아|자료|화면|바탕화면|데스크톱)\s*캡처(?:파일)?", " ", raw, flags=re.IGNORECASE)
        raw = re.sub(r"\b(screenshot|screen\s?shot|capture\s?file)\b", " ", raw, flags=re.IGNORECASE)
        raw = re.sub(r"\b(자료사진|전경|로이터|연합뉴스|AP|AFP|EPA)\b", " ", raw, flags=re.IGNORECASE)
        raw = re.sub(r"\b명백한\s*범죄\b", " ", raw)
        raw = re.sub(r"\b(오른쪽|왼쪽)\s*두\s*번째\b", " ", raw)
        if "사망" in raw and "사상자 보고" in raw:
            raw = re.sub(r"[, ]*사상자 보고[^.,;]*", " ", raw)
        raw = _dedupe_repeated_tokens(raw)
        raw = re.sub(r"\s+", " ", raw).strip(" ,.")
        line = _naturalize_sentence(raw)
        line = _postfix_korean_grammar(line)
        if not line or _contains_display_noise(line):
            return ""
        return line

    def _subject_particle(text: str) -> str:
        raw = str(text or "").strip()
        if not raw:
            return "이"
        last = raw[-1]
        if "\uac00" <= last <= "\ud7a3":
            return "이" if (ord(last) - ord("\uac00")) % 28 else "가"
        return "이"

    def _topic_particle(text: str) -> str:
        raw = str(text or "").strip()
        if not raw:
            return "는"
        last = raw[-1]
        if "\uac00" <= last <= "\ud7a3":
            return "은" if (ord(last) - ord("\uac00")) % 28 else "는"
        return "는"

    def _pair_join(left: str, right: str) -> str:
        left = str(left or "").strip()
        right = str(right or "").strip()
        if not left:
            return right
        if not right:
            return left
        particle = "과"
        last = left[-1]
        if "\uac00" <= last <= "\ud7a3" and (ord(last) - ord("\uac00")) % 28 == 0:
            particle = "와"
        return f"{left}{particle} {right}"

    def _strip_lead_phrase(text: str) -> str:
        line = _naturalize_sentence(text)
        line = re.sub(r"^(이 뉴스는|이번 일정은|핵심은|결국은|결국)\s*", "", line)
        return _naturalize_sentence(line)

    def _keyword_phrase(keywords: List[str], max_items: int = 3) -> str:
        items = []
        for raw in keywords:
            token = str(raw or "").strip()
            token = re.sub(r"(은|는|이|가|을|를|에|와|과|로|도)$", "", token)
            token = token.strip(" ,.;:()[]{}\"'")
            if token:
                items.append(token)
        if not items:
            return ""
        return "·".join(items[:max_items])

    def _focus_label(card: Dict[str, Any], keywords: List[str]) -> str:
        headline = _brief_trim_line(str(card.get("headline") or "").strip(), 96)
        axis = _story_event_axis(card)
        if axis == "geo_diplomacy" and "중앙아 5개국" in headline:
            return "중앙아 5개국의 평화 촉구"
        if axis == "geo_talks" and "필리핀" in headline and ("원전" in headline or "방산" in headline):
            return "필리핀 정상회담과 원전·방산 협력"
        if axis == "trade_industry" and any(k in headline for k in ["수입산업", "IMPORT", "수입정책포럼"]):
            return "수입산업 경쟁력과 공급망"
        if axis in {"geo_general", "geo_attack", "geo_retaliation", "geo_escalation", "geo_missile"} and "이스라엘" in headline and "이란" in headline:
            return "이스라엘·이란 충돌"
        if axis == "ai_policy" and any(k in headline.lower() for k in ["openai", "오픈ai", "국방부"]):
            return "오픈AI와 국방부 계약"
        if axis.startswith("semi"):
            return "반도체 수급"
        if axis == "energy":
            return "유가와 원가 압력"
        if axis in {"rates", "fx"}:
            return "금리·환율 흐름"
        if axis == "trade_industry":
            return "공급망·통상 이슈"
        if axis.startswith("geo_") and "중동" in headline and any(k in headline for k in ["긴장", "충돌", "군사", "확전", "전쟁"]):
            return "중동 긴장"
        if axis.startswith("geo_"):
            return "지정학 리스크"
        parts = _story_entity_tokens(headline, limit=4)
        natural_parts: List[str] = []
        for part in parts:
            token = str(part or "").strip()
            low = token.lower()
            if not token:
                continue
            if re.search(r"[가-힣]", token):
                natural_parts.append(token)
                continue
            if re.fullmatch(r"[A-Z0-9]{2,8}", token):
                natural_parts.append(token)
                continue
            if low in ENGLISH_ENTITY_ALLOWLIST:
                natural_parts.append(token.upper() if token.islower() else token)
        if len(natural_parts) >= 2:
            return "·".join(natural_parts[:2])
        if natural_parts:
            return natural_parts[0]
        return _keyword_phrase(keywords, max_items=2)

    def _card_signal_blob(card: Dict[str, Any]) -> str:
        facts_joined = " ".join([str(x) for x in (card.get("facts") or []) if str(x).strip()])
        themes_joined = " ".join([str(x) for x in (card.get("theme_tags") or []) if str(x).strip()])
        return " ".join(
            [
                str(card.get("headline") or ""),
                str(card.get("what_happened") or ""),
                str(card.get("summary") or ""),
                facts_joined,
                str(card.get("topic") or ""),
                str(card.get("category") or ""),
                themes_joined,
            ]
        ).lower()

    def _line_has_macro_path(line: str) -> bool:
        txt = str(line or "").lower()
        if not txt:
            return False
        return any(
            k in txt
            for k in [
                "금리",
                "금리차",
                "국채",
                "연준",
                "달러지수",
                "원달러",
                "원/달러",
                "외환",
                "엔화",
                "원화",
                "달러 선호",
                "외국인 수급",
                "yield",
                "fed",
                "fx",
            ]
        )

    def _headline_has_macro_signal(headline: str) -> bool:
        txt = str(headline or "").lower()
        if not txt:
            return False
        return any(
            k in txt
            for k in [
                "환율",
                "원달러",
                "원/달러",
                "달러",
                "달러지수",
                "국채",
                "금리",
                "연준",
                "fomc",
                "cpi",
                "pce",
                "엔화",
                "원화",
                "외환",
                "fed",
                "yield",
                "fx",
            ]
        )

    def _is_non_macro_investment_headline(headline: str) -> bool:
        txt = str(headline or "").lower()
        if not txt:
            return False
        if _headline_has_macro_signal(txt):
            return False
        return any(
            k in txt
            for k in [
                "대미투자",
                "투자",
                "프로젝트",
                "증설",
                "신설",
                "공장",
                "생산",
                "정련",
                "원전",
                "디스플레이",
                "합작",
                "설비",
                "공급망",
            ]
        )

    def _is_macro_context_card(card: Dict[str, Any]) -> bool:
        axis = _story_event_axis(card)
        if axis in {"fx", "rates"}:
            return True
        blob = _card_signal_blob(card)
        return any(
            k in blob
            for k in [
                "환율",
                "원달러",
                "원/달러",
                "달러지수",
                "국채",
                "금리",
                "연준",
                "외환",
                "엔화",
                "원화",
                "fed",
                "yield",
                "fx",
            ]
        )

    def _line_is_numeric_stub(line: str) -> bool:
        txt = re.sub(r"\s+", " ", str(line or "").strip())
        if not txt:
            return True
        if re.fullmatch(r"[\d\.,%\s원달러엔¥$~\-·:]+", txt):
            return True
        if re.search(r"^\s*[\d,\.]+(원|달러|%)\s*(,\s*[\d,\.]+(원|달러|%))+\s*\.?$", txt):
            return True
        if len(txt) <= 20 and re.search(r"\d", txt) and not re.search(r"[가-힣A-Za-z]{2,}", txt):
            return True
        return False

    def _has_semi_metric_signal(card: Dict[str, Any]) -> bool:
        signal_blob = _card_signal_blob(card)
        return any(
            k in signal_blob
            for k in ["가이던스", "재고", "출하", "수주", "가동률", "capex", "실적", "주문", "백로그", "수주잔고"]
        )

    def _is_healthcare_geo_card(card: Dict[str, Any]) -> bool:
        if not isinstance(card, dict):
            return False
        axis = _story_event_axis(card)
        topic = str(card.get("topic") or "").strip()
        if not (axis.startswith("geo_") or topic == "정책/지정학"):
            return False
        raw_blob = " ".join(
            [
                str(card.get("headline") or ""),
                str(card.get("what_happened") or ""),
                str(card.get("summary") or ""),
                " ".join([str(x) for x in (card.get("facts") or []) if str(x).strip()]),
            ]
        ).lower()
        if not any(k in raw_blob for k in ["보건", "의료", "의약품", "병원", "피해지원센터", "지원센터", "제약", "진료"]):
            return False
        if any(k in raw_blob for k in ["유가", "원유", "oil", "달러", "환율", "금리"]):
            return False
        return True

    def _collect_check_focuses(card: Dict[str, Any], link_mode: str) -> List[str]:
        raw_checks: List[str] = list(_friend_style_default_checks(card, link_mode))
        for q in (card.get("what_to_check_next") or []):
            if str(q).strip():
                raw_checks.append(str(q).strip())
        next_checks = card.get("next_checks") if isinstance(card.get("next_checks"), list) else []
        for entry in next_checks:
            if not isinstance(entry, dict):
                continue
            indicator = str(entry.get("indicator") or "").strip()
            if indicator:
                raw_checks.append(indicator)
        focuses = [_friendly_check_focus(x) for x in raw_checks if _friendly_check_focus(x)]
        return _brief_unique_lines(focuses, max_items=2, threshold=0.82)

    def _pick_section_line(
        candidates: List[str],
        *,
        headline: str = "",
        keywords: Optional[List[str]] = None,
        reject_lines: Optional[List[str]] = None,
        prior_lines: Optional[List[str]] = None,
        min_keyword_hits: int = 0,
    ) -> str:
        kws = keywords or []
        rejects = [str(x or "").strip() for x in (reject_lines or []) if str(x or "").strip()]
        priors = [str(x or "").strip() for x in (prior_lines or []) if str(x or "").strip()]
        best_line = ""
        best_score = -10_000.0
        for raw in candidates:
            line = _clean_display_sentence(raw, headline=headline)
            if not line or _is_generic_story_sentence(line):
                continue
            if _line_is_numeric_stub(line):
                continue
            if "핵심수치" in line:
                continue
            if any(_brief_line_similarity(line, other) >= 0.76 for other in rejects):
                continue
            keyword_hits = _text_keyword_hit_count(line, kws)
            if min_keyword_hits and keyword_hits < min_keyword_hits:
                continue
            prior_dup = 0.0
            if priors:
                prior_dup = max(_brief_line_similarity(line, other) for other in priors)
            causal_hits = sum(
                1
                for token in ["때문", "그래서", "결과", "이어", "전이", "압력", "수급", "금리차", "원가", "마진"]
                if token in line
            )
            causal_chain = 1 if ("때문" in line and ("그래서" in line or "결과" in line)) else 0
            awkward_english_join = bool(re.search(r"[A-Za-z]{3,}\s*[·/]\s*[A-Za-z]{3,}", line))
            score = (
                (keyword_hits * 18.0)
                + min(16.0, causal_hits * 3.5)
                + (8.0 if causal_chain else 0.0)
                - (_generic_phrase_count(line) * 20.0)
                - (prior_dup * 40.0)
                - (10.0 if (headline and _brief_line_similarity(line, headline) >= 0.80) else 0.0)
                - (18.0 if awkward_english_join else 0.0)
                - (8.0 if len(line) < 22 else 0.0)
                + min(10.0, len(line) / 14.0)
            )
            if score > best_score:
                best_score = score
                best_line = line
        if best_line or min_keyword_hits <= 0:
            return best_line
        return _pick_section_line(
            candidates,
            headline=headline,
            keywords=kws,
            reject_lines=rejects,
            prior_lines=priors,
            min_keyword_hits=0,
        )

    def _line_matches_fact_context(line: str, headline: str, axis: str) -> bool:
        if not line:
            return False
        if re.search(r"(월스트리트나우|칼럼|사설|기자노트|오피니언)", line):
            return False
        h_tokens = {str(tok).lower() for tok in _story_entity_tokens(headline, limit=6)}
        if not h_tokens:
            return True
        l_tokens = {str(tok).lower() for tok in _story_entity_tokens(line, limit=8)}
        if h_tokens.intersection(l_tokens):
            return True
        axis_keywords = {
            "geo": ["중동", "이란", "이스라엘", "제재", "군사", "외교", "정상회담"],
            "semi": ["반도체", "데이터센터", "ai", "hbm", "가이던스", "재고"],
            "fx": ["환율", "달러", "원/달러", "금리", "국채"],
            "rates": ["금리", "국채", "연준", "fed", "달러"],
            "energy": ["유가", "원유", "브렌트", "wti", "정유", "연료"],
        }
        for group, kws in axis_keywords.items():
            if not axis.startswith(group):
                continue
            h_hits = {k for k in kws if k in headline.lower()}
            l_hits = {k for k in kws if k in line.lower()}
            if h_hits.intersection(l_hits):
                return True
        return False

    def _display_fact_sentence(card: Dict[str, Any], keywords: List[str]) -> str:
        headline = _brief_trim_line(str(card.get("headline") or "").strip(), 96)
        blob = _card_text_blob(card)
        axis = _story_event_axis(card)
        wh_struct = card.get("what_happened_struct") if isinstance(card.get("what_happened_struct"), dict) else {}
        candidates = [
            str(wh_struct.get("action") or "").strip(),
            str(card.get("what_happened") or "").strip(),
            _first_fact_sentence(card),
            str(card.get("summary") or "").strip(),
        ]
        for raw in candidates:
            line = _clean_display_sentence(raw, headline=headline)
            if not line or _is_placeholder_summary_line(line):
                continue
            compressed_line = re.sub(r"\s+", "", str(line).lower())
            if re.fullmatch(r"[\d\.,%\s원달러\-~]+", line):
                continue
            if any(
                bad in compressed_line
                for bad in [
                    "관련사실이확인됐",
                    "관련내용이확인됐",
                    "관련사실확인",
                    "변동신호가포착",
                    "신호가관측",
                    "지표가관측",
                ]
            ):
                continue
            if headline and _brief_line_similarity(headline, line) >= 0.84:
                continue
            if _fact_information_score(line) < 1 and len(line) < 28:
                continue
            if keywords and _text_keyword_hit_count(line, keywords) <= 0 and len(line) < 30:
                continue
            if POLYMATH_NEWS_BRIEF_STRICT_BEGINNER_TEMPLATE and not _line_matches_fact_context(line, headline, axis):
                continue
            return line
        if headline and _fact_information_score(headline) >= 2 and axis in {"geo_talks", "geo_diplomacy", "ai_policy", "housing_policy", "trade_industry"}:
            return _naturalize_sentence(headline)
        if any(k in blob for k in ["공시가격", "보유세", "아파트"]):
            return "다음주 공시가격 발표를 앞두고 서울 아파트 보유 부담이 얼마나 커질지에 관심이 다시 쏠리고 있습니다."
        return ""

    def _display_meaning_sentence(card: Dict[str, Any], link_mode: str, fact: str, keywords: List[str], prior_lines: List[str]) -> str:
        headline = _brief_trim_line(str(card.get("headline") or "").strip(), 96)
        flags = _story_flags(card)
        axis = _story_event_axis(card)
        signal_blob = _card_signal_blob(card)
        healthcare_geo = _is_healthcare_geo_card(card)
        focus = _focus_label(card, keywords)
        focus_subject = f"{focus}{_subject_particle(focus)}" if focus else ""
        focus_topic = f"{focus}{_topic_particle(focus)}" if focus else ""
        custom_candidates: List[str] = []
        if healthcare_geo:
            custom_candidates.append(
                f"{focus or '이 보건 대응 이슈'}의 핵심은 지정학 헤드라인보다 지원 대상과 공급망 안정 조치가 실제 현장 운영 안정으로 이어지는지입니다"
            )
        if axis == "geo_diplomacy":
            custom_candidates.append(f"{focus_subject or '이 움직임은'} 전쟁이 끝났다는 뜻보다 각국이 확전 비용을 의식해 중재와 완화 수위를 높이기 시작했다는 신호로 보는 편이 맞습니다")
        if axis == "trade_industry" or any(k in signal_blob for k in ["수입산업", "수입정책포럼", "공급망", "통상", "import"]):
            custom_candidates.append(f"{focus or '이 기사'}의 핵심은 행사 자체보다 수입 원가와 공급망 부담을 줄일 정책 논의가 실제 제도 변화로 이어질지에 있습니다")
        if axis == "ai_policy" or any(k in signal_blob for k in ["openai", "오픈ai", "인공지능", "대중 감시", "군사적", "국방부"]):
            custom_candidates.append(f"{focus or '이 계약'} 뉴스의 핵심은 기술 도입 자체보다 어디까지 허용하고 무엇을 금지할지 기준을 계약 안에 다시 적기 시작했다는 점입니다")
        if any(k in signal_blob for k in ["공시가격", "보유세", "아파트"]):
            custom_candidates.append(f"{focus or '공시가격'} 이슈는 세금 부담과 보유 심리에 바로 닿아 있어서 발표 폭이 커지면 매도자와 매수자의 판단도 같이 흔들릴 수 있습니다")
        if axis == "geo_talks" or any(k in signal_blob for k in ["정상회담", "원전", "방산", "협력"]):
            custom_candidates.append(f"{focus or '이번 일정'} 뉴스는 외교 행사 자체보다 협력 문구가 실제 합의나 후속 수주 기대로 이어질지가 더 중요합니다")
        if (not healthcare_geo) and (axis in {"geo_attack", "geo_retaliation", "geo_escalation", "geo_missile"} or (
            flags["geo"] and any(k in signal_blob for k in ["이란", "이스라엘", "레바논", "미사일", "공습", "장기전"])
        )):
            custom_candidates.append(f"{focus or '중동 긴장'} 뉴스는 충돌 한 건보다 확전 가능성과 위험회피 심리가 같이 커지는지에 더 무게를 두고 봐야 합니다")
        if (not healthcare_geo) and flags["geo"] and any(k in signal_blob for k in ["중동", "긴장", "군사", "분쟁", "확전", "전쟁"]):
            custom_candidates.append(f"{focus_topic or '중동 변수는'} 단기 헤드라인보다 유가와 달러가 같이 반응하며 위험회피 심리로 번지는지가 핵심입니다")
        if flags["semi"]:
            if _has_semi_metric_signal(card):
                custom_candidates.append(
                    f"{focus or '반도체'} 뉴스의 핵심은 실적 가이던스가 상향 또는 최소 유지되고, 재고일수가 실제로 감소하는지 두 조건이 함께 확인되는지입니다"
                )
            else:
                custom_candidates.append(f"{focus or '데이터센터·반도체'} 뉴스는 투자 발표가 실제 계약과 집행으로 이어지는지부터 확인하는 게 핵심입니다")
        if flags["housing_policy"]:
            custom_candidates.append(f"{focus or '부동산 정책'} 뉴스는 가격보다 매물과 거래 심리가 실제로 바뀌는지가 더 중요합니다")
        if (flags["fx"] or flags["rates"]) and _is_macro_context_card(card):
            custom_candidates.append(f"{focus or '이 흐름'} 뉴스는 숫자 하나보다 환율과 금리 방향이 며칠 더 이어지는지가 더 중요합니다")
            custom_candidates.append("미국 금리와 달러가 같이 오를 때 원화가 약해지는 건 금리차 때문에 달러 자산 선호가 강해지고, 위험회피가 겹치면 외국인 자금도 같은 방향으로 움직이기 쉽기 때문입니다")
        if flags["energy"] and (flags["fx"] or flags["rates"]) and _is_macro_context_card(card):
            custom_candidates.append("유가 상승과 금리 부담이 동시에 나오면 수입물가와 달러 선호가 함께 커져 환율 상승 압력이 더 빨리 시장 가격에 반영될 수 있습니다")
        candidates = [
            *custom_candidates,
            _meaning_sentence(card, link_mode),
            _clean_story_slot_text(_friend_style_consequence(card, link_mode)),
            _clean_story_slot_text(str(card.get("why_important") or "").strip()),
        ]
        return _pick_section_line(
            candidates,
            headline=headline,
            keywords=keywords,
            reject_lines=[fact, headline],
            prior_lines=prior_lines,
            min_keyword_hits=1,
        )

    def _display_impact_sentence(
        card: Dict[str, Any],
        fact: str,
        meaning: str,
        keywords: List[str],
        prior_lines: List[str],
    ) -> str:
        headline = _brief_trim_line(str(card.get("headline") or "").strip(), 96)
        flags = _story_flags(card)
        axis = _story_event_axis(card)
        topic = str(card.get("topic") or "").strip()
        signal_blob = _card_signal_blob(card)
        healthcare_geo = _is_healthcare_geo_card(card)
        focus = _focus_label(card, keywords)
        focus_subject = f"{focus}{_subject_particle(focus)}" if focus else ""
        focus_topic = f"{focus}{_topic_particle(focus)}" if focus else ""
        candidates: List[str] = []
        if healthcare_geo:
            candidates.append(
                f"{focus_topic or '이 변화는'} 지원 대상과 의약품·물류 조달 범위가 확정될 경우 보건·의료 현장 운영 안정성과 관련 비용 경로에 먼저 반영될 수 있습니다"
            )
        if axis == "geo_diplomacy":
            candidates.append(f"{focus_subject or '이 중재 신호는'} 즉각적인 안도 랠리보다 유가와 달러에 붙은 확전 프리미엄이 조금이라도 꺾이는지 확인하는 재료에 가깝습니다")
        if axis == "trade_industry" or any(k in signal_blob for k in ["수입산업", "수입정책포럼", "공급망", "통상", "import"]):
            candidates.append(f"{focus_subject or '이 논의는'} 관세·통관·물류비 변화에 민감한 유통·소비재·부품 조달 업종의 원가 부담을 다시 점검하게 만들 수 있습니다")
        if axis == "ai_policy" or any(k in signal_blob for k in ["openai", "오픈ai", "인공지능", "대중 감시", "국방부"]):
            candidates.append(f"{focus_topic or '이 변화는'} 당장 실적 뉴스라기보다 공공·방산 AI 계약에서 납품 범위와 준수 기준이 더 까다로워질 가능성을 키웁니다")
        if axis == "geo_talks" or any(k in signal_blob for k in ["정상회담", "원전", "방산", "협력"]):
            candidates.append(f"{focus_subject or '이 협력 의제는'} 발표 뒤 후속 협상이나 수주 기대가 붙을 수 있어서 관련 산업 기대를 다시 자극할 수 있습니다")
        if (not healthcare_geo) and (axis in {"geo_attack", "geo_retaliation", "geo_escalation", "geo_missile"} or (
            flags["geo"] and any(k in signal_blob for k in ["이란", "이스라엘", "레바논", "미사일", "공습", "장기전"])
        )):
            candidates.append(f"{focus_subject or '이 충돌이'} 길어지면 유가와 달러, 위험회피 심리가 먼저 움직이면서 국내 증시 변동성도 다시 커질 수 있습니다")
        if (not healthcare_geo) and flags["geo"] and any(k in signal_blob for k in ["중동", "긴장", "군사", "분쟁", "확전", "전쟁"]):
            candidates.append(f"{focus_subject or '이 지정학 변수는'} 유가·달러와 안전자산 선호를 자극해 비용 민감 업종과 위험자산 변동성을 동시에 키울 수 있습니다")
        if any(k in signal_blob for k in ["공시가격", "보유세", "아파트"]):
            candidates.append(f"{focus_topic or '공시가격 변화는'} 보유세 부담과 거래 심리에 직접 닿아서 건설·은행·부동산 관련 체감에도 영향을 줄 수 있습니다")
        if flags["semi"]:
            if _has_semi_metric_signal(card):
                candidates.append(
                    "가이던스 상향 또는 유지와 재고일수 감소가 같이 확인되면 밸류체인 전반의 실적 기대가 살아날 수 있고, 둘 중 하나라도 꺾이면 업종 내 차별화가 더 커질 수 있습니다"
                )
            else:
                candidates.append("데이터센터 투자 계획이 실제 계약·집행으로 이어지면 장비·전력·냉각 수요가 확산될 수 있고, 일정 지연이면 기대가 빠르게 꺾일 수 있습니다")
        if flags["fx"] or flags["rates"]:
            candidates.append(f"{focus_topic or '이 흐름은'} 환율과 금리 방향이 이어질 경우 금리 민감주와 원화 자산 선호에 직접 영향을 줄 수 있습니다")
            candidates.append("같은 방향의 금리·달러 움직임이 이어지면 자금은 원화 자산보다 달러·미국채·방어주 쪽으로 더 쏠리고, 국내 성장주와 내수주는 상대적으로 압박을 받을 수 있습니다")
        if flags["energy"]:
            candidates.append(f"{focus_topic or '에너지 이슈는'} 유가와 원가 부담을 통해 운송·화학·항공 같은 비용 민감 업종에 먼저 반영될 수 있습니다")
            if flags["fx"] or flags["rates"]:
                candidates.append("특히 유가 상승이 환율 약세와 겹치면 같은 원유를 들여오는 비용이 한 번 더 올라 기업 마진과 물가 기대를 동시에 자극할 수 있습니다")
        candidates.extend(
            [
                _clean_story_slot_text(str(card.get("result") or "").strip()),
                _clean_story_slot_text(str(card.get("how_to_read") or "").strip()),
                _structured_impact_hint(topic, str(card.get("category") or "국제"), str(card.get("region") or "GLOBAL")),
            ]
        )
        return _pick_section_line(
            candidates,
            headline=headline,
            keywords=keywords,
            reject_lines=[fact, meaning, headline],
            prior_lines=prior_lines,
            min_keyword_hits=1 if keywords else 0,
        )

    def _display_watch_sentence(card: Dict[str, Any], link_mode: str, keywords: List[str], prior_lines: List[str]) -> str:
        flags = _story_flags(card)
        axis = _story_event_axis(card)
        signal_blob = _card_signal_blob(card)
        healthcare_geo = _is_healthcare_geo_card(card)
        focuses = _collect_check_focuses(card, link_mode)
        if flags["semi"] and not _has_semi_metric_signal(card):
            focuses = ["신규 데이터센터 투자 공시", "실제 자금 집행 속도"]
        elif flags["semi"] and _has_semi_metric_signal(card):
            focuses = ["실적 가이던스 방향", "재고 일수 추이"]
        if axis == "ai_policy" or any(k in signal_blob for k in ["openai", "오픈ai", "인공지능", "대중 감시", "국방부"]):
            focuses = ["계약 수정 문구", "추가 가이드라인"]
        elif axis == "trade_industry" or any(k in signal_blob for k in ["수입산업", "수입정책포럼", "공급망", "통상", "import"]):
            focuses = ["정책 발표 내용", "후속 제도 일정"]
        elif any(k in signal_blob for k in ["공시가격", "보유세", "아파트"]):
            focuses = ["공시가격 발표 폭", "주택 거래량"]
        elif healthcare_geo:
            focuses = ["지원 대상 확정", "의약품·물류 수급 지표"]
        if not focuses:
            return ""
        joined = _pair_join(focuses[0], focuses[1]) if len(focuses) >= 2 else focuses[0]
        focus = _focus_label(card, keywords)
        candidates: List[str] = []
        if axis == "geo_diplomacy":
            candidates.append(f"실제로는 {joined}{_subject_particle(joined)} 각국의 공동 대응이나 추가 중재 채널로 이어지는지 확인해야 {focus or '이 평화 촉구'}의 실질성을 판단할 수 있습니다")
        if axis == "ai_policy" or any(k in signal_blob for k in ["openai", "오픈ai", "인공지능", "대중 감시", "국방부"]):
            candidates.append(f"그래서 당장은 {joined}{_subject_particle(joined)} 실제 계약 기준으로 굳어지는지 확인해 두는 편이 좋습니다")
        if any(k in signal_blob for k in ["공시가격", "보유세", "아파트"]):
            candidates.append(f"그래서 당장은 {joined}{_subject_particle(joined)} 실제 거래 심리와 매물 흐름으로 이어지는지 보는 게 중요합니다")
        if axis == "geo_talks" or any(k in signal_blob for k in ["정상회담", "원전", "방산", "협력"]):
            candidates.append(f"실제로는 {joined}{_subject_particle(joined)} 어느 수준까지 구체화되는지 봐야 {focus or '이 일정'}의 무게를 판단할 수 있습니다")
        if axis in {"geo_attack", "geo_retaliation", "geo_escalation", "geo_missile"} or (
            flags["geo"] and any(k in signal_blob for k in ["이란", "이스라엘", "레바논", "미사일", "공습", "장기전"])
        ):
            candidates.append(f"실제로는 {joined}{_subject_particle(joined)} 확전 신호로 이어지는지 확인해야 이 충돌의 다음 단계를 읽을 수 있습니다")
        if healthcare_geo:
            candidates.append(f"실제로는 {joined}{_subject_particle(joined)} 실제 공급·운영 안정 신호로 이어지는지 함께 확인해야 합니다")
        elif flags["geo"] and any(k in signal_blob for k in ["중동", "긴장", "군사", "분쟁", "확전", "전쟁"]):
            if "공식 확인자료" in joined:
                candidates.append("실제로는 공식 확인자료와 유가·달러 반응이 며칠 더 같은 방향으로 움직이는지 함께 확인해야 합니다")
            else:
                candidates.append(f"실제로는 {joined}{_subject_particle(joined)} 유가·달러와 위험회피 심리 확대로 연결되는지 함께 확인해야 합니다")
        if flags["semi"]:
            candidates.append(f"실제로는 {joined}{_subject_particle(joined)} 실제 수주·집행 데이터로 확인되는지 봐야 기대가 유지되는지 알 수 있습니다")
            if _has_semi_metric_signal(card):
                candidates.append("실제로는 가이던스가 상향 또는 유지되고 재고일수가 전분기 대비 감소하는지 함께 확인해야 방향을 판단할 수 있습니다")
        if flags["housing_policy"]:
            candidates.append(f"실제로는 {joined}{_subject_particle(joined)} 거래량과 매물 변화로 이어지는지 확인해야 정책 체감을 판단할 수 있습니다")
        if flags["energy"] or ((flags["fx"] or flags["rates"]) and _is_macro_context_card(card)):
            candidates.append(f"실제로는 {joined}{_subject_particle(joined)} 며칠 더 같은 방향으로 움직이는지 봐야 시장 영향의 지속성을 알 수 있습니다")
        if (flags["fx"] or flags["rates"]) and _is_macro_context_card(card):
            candidates.append("실제로는 미국 10년물·달러인덱스·원/달러와 외국인 현선물 수급이 같은 방향으로 움직이는지 함께 봐야 자금 흐름이 이어지는지 판단할 수 있습니다")
        if len(focuses) == 1:
            candidates.append(f"지금은 {focuses[0]} 확인이 우선입니다")
        else:
            candidates.append(f"지금은 {focuses[0]}와 {focuses[1]} 확인이 우선입니다")
        return _pick_section_line(
            candidates,
            keywords=keywords,
            reject_lines=[],
            prior_lines=prior_lines,
            min_keyword_hits=0,
        )

    def _display_conclusion_sentence(card: Dict[str, Any], link_mode: str, keywords: List[str], prior_lines: List[str]) -> str:
        flags = _story_flags(card)
        axis = _story_event_axis(card)
        signal_blob = _card_signal_blob(card)
        healthcare_geo = _is_healthcare_geo_card(card)
        focus = _focus_label(card, keywords)
        custom_candidates: List[str] = []
        if axis == "geo_diplomacy":
            custom_candidates.append(f"결국 이 뉴스는 {focus or '평화 촉구'} 자체보다 확전 프리미엄이 더 커질지, 아니면 완화 기대가 처음으로 생기는지 판단하는 신호로 읽는 게 맞습니다")
        if axis == "trade_industry" or any(k in signal_blob for k in ["수입산업", "수입정책포럼", "공급망", "통상", "import"]):
            focus_label = focus or "수입산업 논의"
            custom_candidates.append(
                f"결국 이 뉴스는 {focus_label}{_subject_particle(focus_label)} 행사 기사 한 건으로 끝나는지, 아니면 공급망과 원가 부담을 건드리는 후속 정책으로 이어지는지로 읽는 편이 맞습니다"
            )
        if axis == "ai_policy" or any(k in signal_blob for k in ["openai", "오픈ai", "인공지능", "대중 감시", "국방부"]):
            custom_candidates.append(f"결국 이 뉴스는 {focus or 'AI 계약'} 확대보다 허용선과 책임 기준이 어디까지 분명해지는지를 판단하는 기사로 읽는 게 맞습니다")
        if any(k in signal_blob for k in ["공시가격", "보유세", "아파트"]):
            custom_candidates.append(f"결국 이 뉴스는 {focus or '공시가격 변화'}가 집값 기사 한 건이 아니라 보유 부담과 거래 심리 재조정의 출발점인지로 읽는 게 더 맞습니다")
        if axis == "geo_talks" or any(k in signal_blob for k in ["정상회담", "원전", "방산", "협력"]):
            custom_candidates.append(f"결국 이 뉴스의 무게는 {focus or '정상회담'} 자체보다 발표문에 실제 사업과 후속 일정이 얼마나 구체적으로 적히느냐에 달려 있습니다")
        if axis in {"geo_attack", "geo_retaliation", "geo_escalation", "geo_missile"} or (
            flags["geo"] and any(k in signal_blob for k in ["이란", "이스라엘", "레바논", "미사일", "공습", "장기전"])
        ):
            custom_candidates.append(f"결국 이 뉴스는 {focus or '중동 긴장'}이 하루짜리 헤드라인으로 끝나는지, 아니면 유가와 위험회피 흐름을 다시 키우는지로 무게가 갈릴 가능성이 큽니다")
        if healthcare_geo:
            custom_candidates.append("결국 이 뉴스는 지정학 헤드라인보다 의료 지원 조치가 실제 공급·운영 안정으로 이어지는지가 핵심입니다")
        elif flags["geo"] and any(k in signal_blob for k in ["중동", "긴장", "군사", "분쟁", "확전", "전쟁"]):
            custom_candidates.append(f"결국 이 뉴스는 {focus or '중동 변수'}의 자극이 단기 뉴스로 끝나는지, 아니면 유가·달러와 위험회피 흐름으로 이어지는지가 핵심입니다")
        if flags["housing_policy"]:
            custom_candidates.append(f"결국 중요한 건 {focus or '정책 발언'}보다 실제 거래가 살아나는지 여부라서, 시장은 말보다 매물과 거래량부터 확인하려 할 가능성이 큽니다")
        if flags["semi"]:
            if _has_semi_metric_signal(card):
                custom_candidates.append(
                    f"결국 이 뉴스는 {focus or '반도체 뉴스'}에서 가이던스 상향/유지와 재고일수 감소가 동시에 확인되는지로 방향이 갈릴 가능성이 큽니다"
                )
            else:
                custom_candidates.append(f"결국 이 뉴스는 {focus or '데이터센터·반도체'} 투자 계획이 기사로 끝나는지, 실제 계약·집행으로 이어지는지로 무게가 갈립니다")
        if (flags["fx"] or flags["rates"]) and _is_macro_context_card(card):
            custom_candidates.append(f"결국 이 뉴스는 {focus or '이 흐름'}의 수치 자체보다 자금이 같은 방향으로 더 움직이느냐가 의미를 결정할 가능성이 큽니다")
            custom_candidates.append("결국 숫자 하나보다 금리차와 위험회피 심리가 겹쳐 달러 선호가 더 강해지는지, 그 결과 원화와 국내 위험자산이 같이 눌리는지가 핵심입니다")
        if flags["energy"] and (flags["fx"] or flags["rates"]) and _is_macro_context_card(card):
            custom_candidates.append("결국 이 뉴스는 유가 자체보다 에너지 비용 상승과 환율 약세가 겹쳐 기업 원가와 시장 심리를 동시에 눌러버리는 구간인지로 읽는 편이 맞습니다")
        takeaway = _strip_lead_phrase(_friend_style_takeaway_sentence(card, link_mode))
        if takeaway:
            custom_candidates.append(_naturalize_sentence(f"결국 {takeaway}"))
        one_liner = _strip_lead_phrase(_friend_style_one_liner(card, link_mode))
        if one_liner:
            custom_candidates.append(_naturalize_sentence(f"결국 {one_liner}"))
        return _pick_section_line(
            custom_candidates,
            keywords=keywords,
            reject_lines=[],
            prior_lines=prior_lines,
            min_keyword_hits=1 if keywords else 0,
        )

    def _strict_slot_fallback_line(slot: str, *, headline: str = "", item: Optional[Dict[str, Any]] = None) -> str:
        card = item or {}
        axis = _story_event_axis(card)
        topic = str(card.get("topic") or "").strip()
        signal_blob = _card_signal_blob(card)
        evidence_count = int(card.get("evidence_count", 0) or 0)
        healthcare_geo = _is_healthcare_geo_card(card)
        factual_blob = " ".join(
            [
                str(card.get("headline") or ""),
                str(card.get("what_happened") or ""),
                str(card.get("summary") or ""),
                " ".join([str(x) for x in (card.get("facts") or []) if str(x).strip()]),
            ]
        ).lower()
        geo_macro_allowed = bool(
            any(k in factual_blob for k in ["유가", "원유", "달러", "환율", "금리", "국채", "원/달러", "원달러", "dxy", "wti", "브렌트"])
        )
        head = _brief_trim_line(_strip_key_value_artifact(_sanitize_summary_text(headline)), 72)
        if head in {"추가 근거 확인 필요", "관찰 이슈 보강 필요"}:
            head = ""
        investment_non_macro = _is_non_macro_investment_headline(head or str(card.get("headline") or ""))
        headline_tokens = _story_entity_tokens(head or str(card.get("headline") or ""), limit=6)
        fact_operator_tokens = tuple(str(x).lower() for x in _FACT_OPERATOR_TOKENS)
        fact_interpretive_tokens = tuple(str(x).lower() for x in _FACT_INTERPRETIVE_TOKENS)

        def _pick_fact_anchor_sentence() -> str:
            raw_candidates: List[str] = []
            raw_candidates.extend([str(x).strip() for x in (card.get("facts") or []) if str(x).strip()])
            raw_candidates.append(str(card.get("what_happened") or "").strip())
            raw_candidates.append(str(card.get("summary") or "").strip())
            seen: set[str] = set()
            for raw in raw_candidates:
                cand = _brief_trim_line(_clean_display_sentence(raw, headline=head), 120)
                if not cand:
                    continue
                low = cand.lower()
                if any(t in low for t in fact_operator_tokens):
                    continue
                if any(t in low for t in fact_interpretive_tokens):
                    continue
                if any(
                    bad in low
                    for bad in [
                        "관련 사실이 확인됐",
                        "관련 사실 확인",
                        "변동 신호가 포착",
                        "지표가 관측",
                        "신호가 관측",
                    ]
                ):
                    continue
                if cand in seen:
                    continue
                seen.add(cand)
                if head and _brief_line_similarity(cand, head) >= 0.9 and not re.search(r"\d", cand):
                    continue
                anchor_hits = 0
                if re.search(r"\d", cand):
                    anchor_hits += 1
                if any(tok and tok in cand for tok in headline_tokens[:4]):
                    anchor_hits += 1
                if anchor_hits >= 1:
                    return cand
            return ""

        def _macro_focus() -> Tuple[str, str, str]:
            blob = f"{signal_blob} {factual_blob}"
            has_rate = any(k in blob for k in ["금리", "국채", "fed", "연준", "채권"])
            has_fx = any(k in blob for k in ["환율", "원달러", "원/달러", "달러", "dxy", "외환"])
            has_energy = any(k in blob for k in ["유가", "원유", "wti", "브렌트", "에너지"])
            if has_energy and (has_fx or has_rate):
                return "유가·환율·금리", "원가·할인율·수급", "유가·원달러·국채금리"
            if has_energy:
                return "유가", "원가와 물가 기대", "WTI/브렌트·정제마진"
            if has_fx:
                return "환율·달러", "수입단가와 외국인 수급", "원/달러·달러인덱스·외국인 수급"
            if has_rate:
                return "금리", "할인율과 밸류에이션", "국채 2Y·10Y·중앙은행 발언"
            return "거시 변수", "원가·할인율·수급", "주요 거시 지표"

        event_type = _classify_generalized_event_type(
            axis=axis,
            topic=topic,
            signal_blob=signal_blob,
            factual_blob=factual_blob,
            healthcare_geo=healthcare_geo,
            investment_non_macro=investment_non_macro,
            geo_macro_allowed=geo_macro_allowed,
        )

        def _causal_triplet() -> Tuple[str, str, str]:
            focus, channel, checkpoints = _macro_focus()
            return _build_generalized_causal_triplet(
                event_type=event_type,
                focus=focus,
                channel=channel,
                checkpoints=checkpoints,
            )
        if slot == "fact":
            anchored_fact = _pick_fact_anchor_sentence()
            if anchored_fact:
                return anchored_fact
            focus, _, _ = _macro_focus()
            return _build_generalized_fact_fallback(
                event_type=event_type,
                headline=head or str(card.get("headline") or ""),
                focus=focus,
            )
        if slot == "why_important":
            cause, path, impact = _causal_triplet()
            return f"원인: {cause}. 경로: {path}. 영향: {impact}."
        if slot == "checkpoint":
            if event_type == "policy_execution_watch":
                base = "정책 문서 원문·시행 일정·적용 범위가 실제로 확정되는지 함께 확인해 주세요."
                return f"승격 조건: {base}" if evidence_count < 2 else base
            if event_type == "geo_macro_spillover":
                base = "발표문 수위와 브렌트·원/달러·국채금리가 같은 방향으로 확대되는지 확인해 주세요."
                return f"승격 조건: {base}" if evidence_count < 2 else base
            if event_type == "macro_transmission":
                _, _, checkpoints = _macro_focus()
                base = f"{checkpoints} 선행 반응과 업종 원가·수급 지표가 같은 방향인지 확인해 주세요."
                return f"승격 조건: {base}" if evidence_count < 2 else base
            if event_type == "investment_execution":
                base = "투자 발표 기업의 발주·계약 공시와 집행 일정 확정 여부를 함께 확인해 주세요."
                return f"승격 조건: {base}" if evidence_count < 2 else base
            if event_type == "semi_execution":
                if _has_semi_metric_signal(card):
                    base = "수주 공시와 가이던스(상향/유지), 재고일수(감소) 동행 여부를 함께 확인해 주세요."
                    return f"승격 조건: {base}" if evidence_count < 2 else base
                base = "수주 공시와 CAPEX 집행 속도, 양산 일정 확정 여부를 함께 확인해 주세요."
                return f"승격 조건: {base}" if evidence_count < 2 else base
            if event_type == "energy_policy_intervention":
                base = "정책안 발표문 수위와 정제마진·소비자 가격 반응이 함께 움직이는지 확인해 주세요."
                return f"승격 조건: {base}" if evidence_count < 2 else base
            if event_type == "regulatory_action":
                base = "시행 일정과 적용 범위, 업종 가격 전가 지표를 함께 확인해 주세요."
                return f"승격 조건: {base}" if evidence_count < 2 else base
            if event_type == "commodity_cost_pass_through":
                base = "WTI/브렌트와 기대 인플레·원/달러 반응이 함께 이어지는지 확인해 주세요."
                return f"승격 조건: {base}" if evidence_count < 2 else base
            if investment_non_macro:
                base = "후속 공식 발표에서 투자 집행 일정과 계약 확정 여부를 함께 확인해 주세요."
                return f"승격 조건: {base}" if evidence_count < 2 else base
            if healthcare_geo:
                base = "정부 시행 지침, 지원 대상 확정, 의약품·물류 수급 지표를 함께 확인해 주세요."
                return f"승격 조건: {base}" if evidence_count < 2 else base
            if axis.startswith("geo_") or topic == "정책/지정학":
                if geo_macro_allowed:
                    base = "공식 발표문 수위와 유가·달러 반응이 같은 방향으로 이어지는지 확인해 주세요."
                    return f"승격 조건: {base}" if evidence_count < 2 else base
                base = "공식 발표문 수위와 후속 조치 범위가 실제 일정으로 이어지는지 확인해 주세요."
                return f"승격 조건: {base}" if evidence_count < 2 else base
            if axis.startswith("semi") or "반도체" in topic:
                if _has_semi_metric_signal(card):
                    base = "신규 계약 공시와 함께 가이던스(상향/유지), 재고일수(감소) 여부를 같이 확인해 주세요."
                    return f"승격 조건: {base}" if evidence_count < 2 else base
                base = "신규 계약 공시와 실제 자금 집행 속도를 함께 확인해 주세요."
                return f"승격 조건: {base}" if evidence_count < 2 else base
            if axis in {"fx", "rates", "energy"} or topic in {"환율", "금리/채권", "에너지"}:
                _, _, checkpoints = _macro_focus()
                base = f"{checkpoints}{_subject_particle(checkpoints)} 같은 방향으로 이어지는지 확인해 주세요."
                return f"승격 조건: {base}" if evidence_count < 2 else base
            base = "후속 공식 발표와 가격 반응을 함께 확인해 주세요."
            return f"승격 조건: {base}" if evidence_count < 2 else base
        focus, channel, _ = _macro_focus()
        return _build_generalized_conclusion_fallback(
            event_type=event_type,
            focus=focus,
            channel=channel,
            evidence_count=evidence_count,
        )

    entity_anchor_stopwords = {
        "오늘", "뉴스", "시장", "정부", "관련", "이슈", "핵심", "국제", "경제", "정치", "사회", "과학", "기술",
        "관찰", "핵심뉴스", "변동", "상승", "하락", "확대", "축소", "발표", "시작", "상반기", "하반기", "신입", "채용",
        "공채", "실적", "전망", "우려", "속보", "분석",
    }

    def _has_entity_binding_mismatch(card: Dict[str, Any], sections: Dict[str, str]) -> bool:
        headline = str(card.get("headline") or "").strip()
        if not headline:
            return False
        if _is_macro_context_card(card) and _headline_has_macro_signal(headline):
            return False
        headline_anchors = [
            tok
            for tok in _story_entity_tokens(headline, limit=8)
            if tok and str(tok).strip().lower() not in entity_anchor_stopwords and len(str(tok).strip()) >= 2
        ]
        if not headline_anchors:
            return False
        headline_anchor_set = {str(x).lower() for x in headline_anchors}
        source_blob = " ".join(
            [
                str(card.get("what_happened") or ""),
                str(card.get("summary") or ""),
                " ".join([str(x) for x in (card.get("facts") or []) if str(x).strip()]),
            ]
        ).strip()
        if source_blob:
            source_tokens = [
                tok
                for tok in _story_entity_tokens(source_blob, limit=10)
                if tok and str(tok).strip().lower() not in entity_anchor_stopwords
            ]
            if source_tokens:
                source_anchor_set = {str(x).lower() for x in source_tokens}
                if source_anchor_set and source_anchor_set.isdisjoint(headline_anchor_set):
                    return True
        return False

    def _build_display_item(
        card: Dict[str, Any],
        prior_items: List[Dict[str, Any]],
        *,
        relaxed: bool = False,
    ) -> Optional[Dict[str, Any]]:
        nonlocal entity_alignment_fail_count
        nonlocal binding_mismatch_count
        event_id = _ensure_news_card_event_id(card)
        if enforce_binding_contract and selected_event_id_set and event_id not in selected_event_id_set:
            binding_mismatch_count += 1
            return None
        headline = _brief_trim_line(str(card.get("headline") or "").strip(), 96)
        if not headline or _is_low_quality_title(headline):
            return None
        axis = _story_event_axis(card)
        topic = str(card.get("topic") or "").strip()
        link_mode = _infer_news_link_mode(card)
        keywords = _card_story_keywords(card, limit=8)
        prior_lines = [str(prev.get(key) or "").strip() for prev in prior_items for key in ("why_important", "market_impact", "checkpoint", "conclusion")]
        fact = _display_fact_sentence(card, keywords)
        meaning = _display_meaning_sentence(card, link_mode, fact, keywords, prior_lines)
        impact = _display_impact_sentence(card, fact, meaning, keywords, prior_lines)
        watch = _display_watch_sentence(card, link_mode, keywords, prior_lines)
        conclusion = _display_conclusion_sentence(card, link_mode, keywords, prior_lines)
        if not fact:
            fallback_fact = _clean_display_sentence(_brief_plain_what_line(card), headline=headline)
            if (not POLYMATH_NEWS_BRIEF_STRICT_BEGINNER_TEMPLATE) or _line_matches_fact_context(
                fallback_fact,
                headline,
                _story_event_axis(card),
            ):
                fact = fallback_fact
        if not meaning:
            meaning = _clean_display_sentence(
                _meaning_sentence(card, link_mode) or str(card.get("why_important") or ""),
                headline=headline,
            )
        if not impact:
            impact = _clean_display_sentence(
                _friend_style_consequence(card, link_mode) or str(card.get("result") or ""),
                headline=headline,
            )
        if not watch:
            focuses = _collect_check_focuses(card, link_mode)
            if focuses:
                joined = _pair_join(focuses[0], focuses[1]) if len(focuses) >= 2 else focuses[0]
                watch = _naturalize_sentence(f"지금은 {joined} 확인이 우선입니다")
            elif POLYMATH_NEWS_BRIEF_STRICT_BEGINNER_TEMPLATE:
                watch = "후속 공식 발표와 가격 반응을 확인해 주세요."
        if not conclusion:
            conclusion = _clean_display_sentence(
                _friend_style_takeaway_sentence(card, link_mode) or _friend_style_one_liner(card, link_mode),
                headline=headline,
            )
        if not conclusion and meaning:
            meaning_tail = re.sub(r"^(결국|핵심은)\s*", "", meaning).strip()
            conclusion = _naturalize_sentence(f"결국 {meaning_tail}")
        if POLYMATH_NEWS_BRIEF_STRICT_BEGINNER_TEMPLATE:
            if not fact:
                fact = _strict_slot_fallback_line("fact", headline=headline, item=card)
            if not meaning:
                meaning = _strict_slot_fallback_line("why_important", headline=headline, item=card)
            if not impact:
                impact = "시장 영향은 후속 지표 확인 뒤 판단하는 편이 안전합니다."
            if not watch:
                watch = _strict_slot_fallback_line("checkpoint", headline=headline, item=card)
            if not conclusion:
                conclusion = _strict_slot_fallback_line("conclusion", headline=headline, item=card)
        if not meaning or not impact or not watch or not conclusion:
            return None
        if not fact and link_mode == "general":
            return None
        sections = {
            "fact": fact,
            "why_important": meaning,
            "market_impact": impact,
            "checkpoint": watch,
            "conclusion": conclusion,
        }
        if enforce_binding_contract and _has_entity_binding_mismatch(card, sections):
            entity_alignment_fail_count += 1
            return None
        # Keep slot-to-evidence mapping stable by anchoring generic lines to the card headline.
        # This avoids losing evidence refs when fallback lines become too abstract.
        def _anchor_with_headline(line: str, slot: str) -> str:
            txt = str(line or "").strip()
            if not txt:
                return txt
            anchor = _brief_trim_line(re.sub(r"\s+", " ", headline).strip(), 18)
            if not anchor or anchor == "추가 근거 확인 필요":
                return txt
            if anchor in txt:
                return txt
            suffix = "이슈"
            if slot == "checkpoint":
                suffix = "관련 지표"
            elif slot == "conclusion":
                suffix = "관찰"
            return _brief_trim_line(f"{txt} ({anchor} {suffix})", 130)

        for slot_key in ("why_important", "market_impact", "checkpoint", "conclusion"):
            sections[slot_key] = _anchor_with_headline(str(sections.get(slot_key) or ""), slot_key)

        # Avoid repeating near-identical slot lines across cards.
        for slot_key in ("why_important", "checkpoint", "conclusion"):
            current_line = str(sections.get(slot_key) or "").strip()
            if not current_line:
                continue
            prior_same_slot = [str(prev.get(slot_key) or "").strip() for prev in prior_items if str(prev.get(slot_key) or "").strip()]
            if any(_brief_line_similarity(current_line, prev_line) >= 0.86 for prev_line in prior_same_slot):
                replacement = _strict_slot_fallback_line(slot_key, headline=headline, item=card)
                if replacement and not any(_brief_line_similarity(replacement, prev_line) >= 0.86 for prev_line in prior_same_slot):
                    sections[slot_key] = replacement
                else:
                    focus_tag = _focus_label(card, keywords) or _brief_trim_line(headline, 16)
                    sections[slot_key] = _brief_trim_line(f"{current_line} (핵심 변수: {focus_tag})", 130)
        if POLYMATH_NEWS_BRIEF_STRICT_BEGINNER_TEMPLATE:
            def _section_conflicts_with_axis(line: str) -> bool:
                txt = str(line or "").lower()
                if not txt:
                    return False
                headline_macro = _headline_has_macro_signal(headline)
                if any(k in txt for k in ["주택시장", "아파트", "공시가격", "보유세", "매물", "주택 거래"]) and axis != "housing_policy":
                    return True
                if any(k in txt for k in ["가이던스", "재고일수", "재고 일수", "반도체"]) and not (
                    axis.startswith("semi") or axis == "ai_policy" or "반도체" in topic
                ):
                    return True
                if any(k in txt for k in ["유가·달러", "유가와 달러", "원달러·국채금리·유가"]) and _is_healthcare_geo_card(card):
                    return True
                if _line_has_macro_path(txt) and not headline_macro and (
                    _is_non_macro_investment_headline(headline) or not _is_macro_context_card(card)
                ):
                    return True
                if _line_is_numeric_stub(txt):
                    return True
                return False

            if _section_conflicts_with_axis(sections.get("why_important", "")):
                sections["why_important"] = _strict_slot_fallback_line("why_important", headline=headline, item=card)
            if _section_conflicts_with_axis(sections.get("checkpoint", "")):
                sections["checkpoint"] = _strict_slot_fallback_line("checkpoint", headline=headline, item=card)
            if _section_conflicts_with_axis(sections.get("conclusion", "")):
                sections["conclusion"] = _strict_slot_fallback_line("conclusion", headline=headline, item=card)
            if _line_has_macro_path(sections.get("why_important", "")) and _is_non_macro_investment_headline(headline):
                sections["why_important"] = _strict_slot_fallback_line("why_important", headline=headline, item=card)
            if _line_has_macro_path(sections.get("checkpoint", "")) and _is_non_macro_investment_headline(headline):
                sections["checkpoint"] = _strict_slot_fallback_line("checkpoint", headline=headline, item=card)
            if _line_has_macro_path(sections.get("conclusion", "")) and _is_non_macro_investment_headline(headline):
                sections["conclusion"] = _strict_slot_fallback_line("conclusion", headline=headline, item=card)
            checkpoint_line = str(sections.get("checkpoint") or "")
            if any(
                token in checkpoint_line
                for token in [
                    "후속 공식 발표와 가격 반응",
                    "가격 반응을 확인해 주세요",
                    "체크포인트 확인 후 판단",
                ]
            ):
                sections["checkpoint"] = _strict_slot_fallback_line("checkpoint", headline=headline, item=card)
            if _is_non_macro_investment_headline(headline) and (
                not str(sections.get("checkpoint") or "").strip()
                or "가격 반응" in str(sections.get("checkpoint") or "")
            ):
                sections["checkpoint"] = _strict_slot_fallback_line("checkpoint", headline=headline, item=card)
            if _line_is_numeric_stub(sections.get("why_important", "")):
                sections["why_important"] = _strict_slot_fallback_line("why_important", headline=headline, item=card)
            if _line_is_numeric_stub(sections.get("market_impact", "")):
                sections["market_impact"] = "시장 영향은 후속 지표 확인 뒤 판단하는 편이 안전합니다."
            if _line_is_numeric_stub(sections.get("conclusion", "")):
                sections["conclusion"] = _strict_slot_fallback_line("conclusion", headline=headline, item=card)

        causal_gate_score = 0.5
        causal_validator_score = 0.5
        causal_validator_report: Dict[str, Any] = {}
        shadow_delta: Dict[str, Any] = {"slot_changed_count": 0, "macro_path_removed_count": 0, "slot_count": 4}
        if POLYMATH_NEWS_BRIEF_CAUSAL_GATE_ENABLE:
            legacy_sections = dict(sections)
            try:
                causal_validator_report = _evaluate_causal_chain(
                    card=card,
                    axis=axis,
                    topic=topic,
                    sections=sections,
                    enable_nli=POLYMATH_NEWS_BRIEF_CAUSAL_NLI_ENABLE,
                    min_entailment_score=active_causal_nli_min_score,
                    macro_overreach_block=active_causal_macro_overreach_block,
                    enable_ts=POLYMATH_NEWS_BRIEF_CAUSAL_TS_ENABLE,
                )
            except Exception:
                causal_validator_report = {}

            rewrite_slots = (
                causal_validator_report.get("rewrite_slots")
                if isinstance(causal_validator_report.get("rewrite_slots"), list)
                else []
            )
            for slot in rewrite_slots:
                if slot == "market_impact":
                    sections["market_impact"] = "시장 영향은 후속 지표 확인 뒤 판단하는 편이 안전합니다."
                    continue
                sections[slot] = _strict_slot_fallback_line(slot, headline=headline, item=card)

            if rewrite_slots:
                _news_brief_log_hard_negative(
                    headline=headline,
                    axis=axis,
                    topic=topic,
                    route=causal_validator_report.get("route") if isinstance(causal_validator_report.get("route"), dict) else {},
                    reasons=causal_validator_report.get("reasons") if isinstance(causal_validator_report.get("reasons"), list) else [],
                    sections=legacy_sections,
                )

            try:
                causal_validator_score = float(causal_validator_report.get("overall_score") or 0.5)
            except Exception:
                causal_validator_score = 0.5

            ml_causal_score = 0.5
            try:
                ml_causal_score = float(
                    _score_why_alignment(
                        headline=headline,
                        why=str(sections.get("why_important") or ""),
                        axis=axis,
                        topic=topic,
                        model_path=POLYMATH_NEWS_BRIEF_CAUSAL_GATE_MODEL_PATH or None,
                    )
                )
            except Exception:
                ml_causal_score = 0.5
            causal_gate_score = float((ml_causal_score * 0.55) + (causal_validator_score * 0.45))
            if causal_gate_score < float(active_causal_gate_min_score):
                sections["why_important"] = _strict_slot_fallback_line("why_important", headline=headline, item=card)
                if _line_has_macro_path(str(sections.get("conclusion") or "")) and not _is_macro_context_card(card):
                    sections["conclusion"] = _strict_slot_fallback_line("conclusion", headline=headline, item=card)
            if POLYMATH_NEWS_BRIEF_SHADOW_MODE:
                shadow_delta = _shadow_causal_delta(legacy_sections, sections)

        non_empty = [line for line in sections.values() if str(line or "").strip()]
        min_non_empty = 4 if relaxed else 5
        if len(non_empty) < min_non_empty:
            return None
        keyword_hits = sum(_text_keyword_hit_count(sections[key], keywords) for key in sections)
        duplicate_hits = 0
        for prev in prior_items:
            for key in ("why_important", "market_impact", "checkpoint", "conclusion"):
                prev_line = str(prev.get(key) or "").strip()
                curr_line = str(sections.get(key) or "").strip()
                if prev_line and curr_line and _brief_line_similarity(prev_line, curr_line) >= 0.78:
                    duplicate_hits += 1
        generic_hits = sum(_generic_phrase_count(sections[key]) for key in sections)
        structure_score = 1.0
        quality_score = max(
            0.0,
            min(
                1.0,
                (
                    0.34
                    + min(0.24, keyword_hits * 0.03)
                    + min(0.20, (int(card.get("specificity_score", 0) or 0) / 100.0) * 0.20)
                    - min(0.22, duplicate_hits * 0.08)
                    - min(0.18, generic_hits * 0.06)
                    - min(0.12, (int(card.get("generic_penalty", 0) or 0) / 100.0) * 0.12)
                ),
            ),
        )
        strict_relaxed = bool(POLYMATH_NEWS_BRIEF_STRICT_BEGINNER_TEMPLATE and relaxed)
        min_keyword_hits = 0 if strict_relaxed else (1 if relaxed else 2)
        min_quality_score = 0.18 if strict_relaxed else (0.34 if relaxed else 0.42)
        if keyword_hits < min_keyword_hits or quality_score < min_quality_score:
            return None
        chain_map = causal_validator_report.get("chain") if isinstance(causal_validator_report.get("chain"), dict) else {}
        graph_obj = causal_validator_report.get("graph") if isinstance(causal_validator_report.get("graph"), dict) else {}
        if not isinstance(graph_obj, dict) or not graph_obj:
            try:
                graph_obj = _build_news_event_graph(card=card, axis=axis, topic=topic)
            except Exception:
                graph_obj = {}
        # Always remap slot references against final (post-rewrite) sections.
        # This prevents stale references from pre-rewrite claims.
        final_chain_map: Dict[str, Any] = {}
        if isinstance(graph_obj, dict) and graph_obj:
            try:
                final_chain_map = _build_news_causal_chain(graph=graph_obj, sections=sections)
            except Exception:
                final_chain_map = {}
        ref_source = final_chain_map if final_chain_map else chain_map
        card_evidence_refs = [int(x) for x in (card.get("evidence_ids") or []) if str(x).isdigit()]
        if not card_evidence_refs:
            fallback_ref_count = max(1, min(2, int(card.get("evidence_count", 0) or 0)))
            card_evidence_refs = list(range(1, fallback_ref_count + 1))
        slot_text_map = {
            "cause": str(sections.get("why_important") or "").strip(),
            "pathway": str(sections.get("market_impact") or "").strip(),
            "impact_target": str(sections.get("conclusion") or "").strip(),
            "checkpoint": str(sections.get("checkpoint") or "").strip(),
        }

        def _slot_refs(slot_key: str) -> List[int]:
            slot_obj = ref_source.get(slot_key) if isinstance(ref_source.get(slot_key), dict) else {}
            refs = slot_obj.get("evidence_ids") if isinstance(slot_obj.get("evidence_ids"), list) else []
            refs_clean = [int(x) for x in refs if str(x).isdigit()]
            if refs_clean:
                return refs_clean
            if slot_text_map.get(slot_key) and card_evidence_refs:
                return card_evidence_refs[:]
            return refs_clean

        return {
            "event_id": event_id,
            "headline": headline,
            **sections,
            "keywords": keywords,
            "keyword_hits": keyword_hits,
            "duplicate_hits": duplicate_hits,
            "generic_hits": generic_hits,
            "quality_score": round(quality_score, 3),
            "axis": axis,
            "link_mode": link_mode,
            "category": str(card.get("category") or "").strip(),
            "topic": topic,
            "card_final_score": int(card.get("final_score", 0) or 0),
            "evidence_count": int(card.get("evidence_count", 0) or 0),
            "trusted_outlet_count": int(card.get("trusted_outlet_count", 0) or 0),
            "causal_gate_score": round(float(causal_gate_score), 3),
            "causal_validator_score": round(float(causal_validator_score), 3),
            "causal_validator_rewrites": len(
                causal_validator_report.get("rewrite_slots")
                if isinstance(causal_validator_report.get("rewrite_slots"), list)
                else []
            ),
            "causal_macro_overreach": 1 if bool(causal_validator_report.get("macro_overreach")) else 0,
            "causal_route": causal_validator_report.get("route") if isinstance(causal_validator_report.get("route"), dict) else {},
            "causal_slot_evidence_ids": {
                "cause": _slot_refs("cause"),
                "pathway": _slot_refs("pathway"),
                "impact_target": _slot_refs("impact_target"),
                "checkpoint": _slot_refs("checkpoint"),
            },
            "causal_shadow_slot_changed_count": int(shadow_delta.get("slot_changed_count", 0) or 0),
            "causal_shadow_macro_removed_count": int(shadow_delta.get("macro_path_removed_count", 0) or 0),
            "selection_bucket": str(card.get("selection_bucket") or "").strip().lower(),
            "watch_reason": str(card.get("watch_reason") or "").strip(),
            "idea_status": str(card.get("idea_status") or "").strip().lower(),
            "selection_debug": card.get("selection_debug") if isinstance(card.get("selection_debug"), dict) else {},
        }

    cards = [c for c in (final_cards or []) if isinstance(c, dict)]
    for card in cards:
        _ensure_news_card_event_id(card)
    if selected_event_id_set:
        scoped_cards: List[Dict[str, Any]] = []
        for card in cards:
            event_id = str(card.get("event_id") or "").strip()
            if event_id in selected_event_id_set:
                scoped_cards.append(card)
            elif enforce_binding_contract:
                binding_mismatch_count += 1
        if scoped_cards:
            cards = scoped_cards
    cards.sort(
        key=lambda c: (
            2 if _infer_news_link_mode(c) == "direct" else 1 if _infer_news_link_mode(c) == "indirect" else 0,
            _carryover_axis_priority(_story_event_axis(c)),
            int(c.get("final_score", 0) or 0),
            int(c.get("impact_score", 0) or 0),
        ),
        reverse=True,
    )
    supplement_cards: List[Dict[str, Any]] = list(cards)
    seen_supp_heads: set[str] = {re.sub(r"\s+", " ", str(c.get("headline", "")).strip()).lower() for c in supplement_cards if str(c.get("headline", "")).strip()}
    for cand in selection_watch_candidates:
        if not isinstance(cand, dict):
            continue
        event_id = _ensure_news_card_event_id(cand)
        if selected_event_id_set and event_id not in selected_event_id_set:
            if enforce_binding_contract:
                binding_mismatch_count += 1
            continue
        head = re.sub(r"\s+", " ", str(cand.get("headline", "")).strip()).lower()
        if not head or head in seen_supp_heads:
            continue
        seen_supp_heads.add(head)
        supplement_cards.append(cand)
    supplement_cards.sort(
        key=lambda c: (
            float((c.get("selection_debug") or {}).get("final_semantic_score", 0.0) or 0.0),
            int(c.get("evidence_count", 0) or 0),
            int(c.get("impact_score", 0) or 0),
            int(c.get("final_score", 0) or 0),
        ),
        reverse=True,
    )
    selected: List[Dict[str, Any]] = []
    seen_axes: set[str] = set()
    seen_headlines: List[str] = []
    for card in cards:
        if len(selected) >= display_limit:
            break
        if _is_blocked_news_card(card):
            continue
        if not _display_card_is_eligible(card):
            continue
        if _infer_news_link_mode(card) == "general":
            continue
        item = _build_display_item(card, selected)
        if not item:
            continue
        headline = str(card.get("headline") or "")
        axis = _story_event_axis(card)
        if axis in seen_axes and axis != "general":
            continue
        if any(_headlines_too_similar(headline, prior) for prior in seen_headlines):
            continue
        seen_axes.add(axis)
        seen_headlines.append(headline)
        selected.append(item)
    if len(selected) < 2:
        for card in supplement_cards:
            if len(selected) >= display_limit:
                break
            headline = str(card.get("headline") or "")
            if any(_headlines_too_similar(headline, prior) for prior in seen_headlines):
                continue
            if not _display_card_is_eligible(card):
                continue
            item = _build_display_item(card, selected)
            if not item:
                continue
            seen_headlines.append(headline)
            selected.append(item)
    if len(selected) < min_display_items:
        for card in supplement_cards:
            if len(selected) >= min_display_items:
                break
            if _is_blocked_news_card(card):
                continue
            if not _display_card_is_eligible(card):
                continue
            headline = str(card.get("headline") or "")
            if any(_headlines_too_similar(headline, prior) for prior in seen_headlines):
                continue
            item = _build_display_item(card, selected, relaxed=True)
            if not item:
                continue
            seen_headlines.append(headline)
            selected.append(item)
    if not selected:
        return {
            "text": "표시 가능한 핵심 뉴스가 없습니다. 잠시 후 다시 시도해 주세요.",
            "items": [],
            "quality_metrics": {
                "item_count": 0,
                "structure_coverage_ratio": 0.0,
                "keyword_coverage_ratio": 0.0,
                "generic_ratio": 1.0,
                "duplicate_ratio": 1.0,
                "conclusion_useful_ratio": 0.0,
                "item_distinct_ratio": 0.0,
                "overall_quality_score": 0.0,
            },
        }

    selected.sort(
        key=lambda item: (
            1 if int(item.get("evidence_count", 0) or 0) >= 2 else 0,
            1 if int(item.get("trusted_outlet_count", 0) or 0) >= 1 else 0,
            float(item.get("quality_score", 0.0) or 0.0),
            int(item.get("card_final_score", 0) or 0),
        ),
        reverse=True,
    )

    core_target = min(4, len(selected))
    def _item_is_core_eligible(item: Dict[str, Any]) -> bool:
        if not isinstance(item, dict):
            return False
        if str(item.get("idea_status") or "").strip().lower() == "watch":
            return False
        bucket = str(item.get("selection_bucket") or "").strip().lower()
        if bucket:
            return bucket == "core"
        if enforce_watch_only_mode:
            return False
        return int(item.get("evidence_count", 0) or 0) >= 2

    strong_items = [item for item in selected if _item_is_core_eligible(item)]
    preferred_categories = ["경제", "국제", "정치", "과학/기술", "사회", "문화/예술"]
    core_selected: List[Dict[str, Any]] = []
    used_categories: set[str] = set()

    def _append_core_from_pool(pool: List[Dict[str, Any]]) -> None:
        if len(core_selected) >= core_target:
            return
        for cat in preferred_categories:
            if cat in used_categories:
                continue
            for item in pool:
                if item in core_selected:
                    continue
                if str(item.get("category") or "").strip() != cat:
                    continue
                core_selected.append(item)
                used_categories.add(cat)
                break
            if len(core_selected) >= core_target:
                return
        for item in pool:
            if len(core_selected) >= core_target:
                return
            if item in core_selected:
                continue
            cat = str(item.get("category") or "").strip()
            core_selected.append(item)
            if cat:
                used_categories.add(cat)

    _append_core_from_pool(strong_items)

    def _item_slot_reference_coverage(item: Dict[str, Any]) -> float:
        ref_map = item.get("causal_slot_evidence_ids") if isinstance(item.get("causal_slot_evidence_ids"), dict) else {}
        present = 0
        total = 4
        for slot_key in ("cause", "pathway", "impact_target", "checkpoint"):
            refs = ref_map.get(slot_key) if isinstance(ref_map.get(slot_key), list) else []
            if refs:
                present += 1
        return float(present / max(1, total))

    def _calibrate_causal_score(item: Dict[str, Any]) -> float:
        try:
            raw = float(item.get("causal_gate_score", 0.5) or 0.5)
        except Exception:
            raw = 0.5
        try:
            validator = float(item.get("causal_validator_score", raw) or raw)
        except Exception:
            validator = raw
        evidence_count = int(item.get("evidence_count", 0) or 0)
        trusted_count = int(item.get("trusted_outlet_count", 0) or 0)
        route_conf = str((item.get("causal_route") or {}).get("confidence") or "").strip().lower()
        slot_cov = _item_slot_reference_coverage(item)

        # Keep the base gate score, but recover from token-overlap undershoot
        # when slot-level evidence mapping is structurally strong.
        calibrated = max(raw, (raw * 0.72) + (validator * 0.28))
        if slot_cov >= 0.75 and route_conf in {"high", "medium"}:
            calibrated = max(calibrated, raw + 0.08)
        if slot_cov >= 0.75 and route_conf == "medium" and evidence_count >= 1 and validator >= float(active_causal_nli_min_score):
            calibrated = max(calibrated, raw + 0.11)
        if slot_cov >= 0.75 and route_conf == "high" and evidence_count >= 2 and trusted_count >= 1:
            calibrated = max(calibrated, raw + 0.14)

        cap = 0.66 if route_conf == "high" else 0.58 if route_conf == "medium" else 0.54
        calibrated = min(calibrated, cap)
        return round(max(0.0, min(1.0, calibrated)), 3)

    for item in core_selected:
        if not isinstance(item, dict):
            continue
        item["causal_effective_score"] = _calibrate_causal_score(item)

    contract_stats: Dict[str, Any] = {}
    if core_selected:
        try:
            core_selected, contract_stats = _enforce_news_brief_contract(core_selected)
        except Exception:
            contract_stats = {}

    downgraded_core_items: List[Dict[str, Any]] = []
    core_anchor_kept_count = 0
    core_downgrade_base_cfg = _resolve_core_downgrade_base_cutoffs(shadow_report=shadow_report)
    core_downgrade_base_slot_cov = float(core_downgrade_base_cfg.get("slot_coverage", POLYMATH_NEWS_BRIEF_CORE_DOWNGRADE_MAX_SLOT_COVERAGE) or POLYMATH_NEWS_BRIEF_CORE_DOWNGRADE_MAX_SLOT_COVERAGE)
    core_downgrade_base_score_margin = float(core_downgrade_base_cfg.get("score_margin", POLYMATH_NEWS_BRIEF_CORE_DOWNGRADE_SCORE_MARGIN) or POLYMATH_NEWS_BRIEF_CORE_DOWNGRADE_SCORE_MARGIN)
    core_downgrade_autotune_applied = int(core_downgrade_base_cfg.get("autotune_applied", 0) or 0)
    core_downgrade_autotune_source = str(core_downgrade_base_cfg.get("autotune_source") or "base")
    core_downgrade_autotune_reasons = (
        core_downgrade_base_cfg.get("autotune_reasons")
        if isinstance(core_downgrade_base_cfg.get("autotune_reasons"), list)
        else []
    )
    core_downgrade_slot_cov_cutoff_effective = float(core_downgrade_base_slot_cov)
    core_downgrade_score_cutoff_effective = float(active_causal_gate_min_score) - float(core_downgrade_base_score_margin)
    core_downgrade_reason_counts: Dict[str, int] = {
        "contract_watch_status": 0,
        "weak_chain_and_slot_reference": 0,
        "low_causal_confidence_with_low_slot_reference": 0,
    }
    if core_selected:
        retained_core_items: List[Dict[str, Any]] = []
        downgrade_candidates: List[Dict[str, Any]] = []
        # Adaptive cutoffs: keep quality strict when contract quality is weak,
        # but avoid over-demotion when core card count is already low.
        contract_watch_ratio = float(contract_stats.get("watch_ratio", 0.0) or 0.0)
        contract_chain_valid_ratio = float(contract_stats.get("chain_valid_ratio", 0.0) or 0.0)
        core_count_pre = max(0, len(core_selected))
        slot_cov_cutoff = float(core_downgrade_base_slot_cov)
        score_cutoff = float(active_causal_gate_min_score) - float(core_downgrade_base_score_margin)
        if contract_watch_ratio >= 0.5 and contract_chain_valid_ratio < 0.7:
            slot_cov_cutoff = min(0.8, slot_cov_cutoff + 0.08)
            score_cutoff = min(1.0, score_cutoff + 0.02)
        if core_count_pre <= 2:
            slot_cov_cutoff = max(0.35, slot_cov_cutoff - 0.06)
            score_cutoff = max(0.0, score_cutoff - 0.03)
        elif core_count_pre >= 4:
            slot_cov_cutoff = min(0.8, slot_cov_cutoff + 0.05)
        core_downgrade_slot_cov_cutoff_effective = float(slot_cov_cutoff)
        core_downgrade_score_cutoff_effective = float(score_cutoff)
        for item in core_selected:
            if not isinstance(item, dict):
                continue
            idea_status = str(item.get("idea_status") or "").strip().lower()
            chain_obj = item.get("causal_chain_contract") if isinstance(item.get("causal_chain_contract"), dict) else {}
            chain_valid = int(chain_obj.get("valid", 0) or 0)
            slot_cov = _item_slot_reference_coverage(item)
            try:
                effective_score = float(item.get("causal_effective_score", item.get("causal_gate_score", 0.5)) or 0.5)
            except Exception:
                effective_score = 0.5
            downgrade_reasons: List[str] = []
            if idea_status == "watch":
                downgrade_reasons.append("contract_watch_status")
            if chain_valid <= 0 and slot_cov < slot_cov_cutoff:
                downgrade_reasons.append("weak_chain_and_slot_reference")
            if effective_score < score_cutoff and slot_cov < slot_cov_cutoff:
                downgrade_reasons.append("low_causal_confidence_with_low_slot_reference")
            if downgrade_reasons:
                for reason in downgrade_reasons:
                    core_downgrade_reason_counts[reason] = int(core_downgrade_reason_counts.get(reason, 0) or 0) + 1
                downgraded = dict(item)
                downgraded["idea_status"] = "watch"
                downgraded["watch_reason"] = ",".join(downgrade_reasons)
                downgraded["downgraded_from_core"] = 1
                downgrade_candidates.append(downgraded)
            else:
                retained_core_items.append(item)
        if not retained_core_items and downgrade_candidates and not enforce_watch_only_mode:
            # Keep one anchor row only when explicit watch-only mode is not requested.
            downgrade_candidates.sort(
                key=lambda item: (
                    _item_slot_reference_coverage(item),
                    int(item.get("evidence_count", 0) or 0),
                    int(item.get("trusted_outlet_count", 0) or 0),
                    float(item.get("causal_effective_score", item.get("causal_gate_score", 0.5)) or 0.5),
                    float(item.get("quality_score", 0.0) or 0.0),
                ),
                reverse=True,
            )
            kept_anchor = dict(downgrade_candidates[0])
            kept_anchor["idea_status"] = "core"
            kept_anchor["downgraded_from_core"] = 0
            kept_anchor["watch_reason"] = ""
            retained_core_items = [kept_anchor]
            core_anchor_kept_count = 1
            downgraded_core_items = downgrade_candidates[1:]
        else:
            if not retained_core_items:
                # Respect semantic/render contract: when watch-only mode is active,
                # do not force an anchor row back into core.
                core_anchor_kept_count = 0
            downgraded_core_items = downgrade_candidates
        core_selected = retained_core_items

    watch_selected: List[Dict[str, Any]] = []
    seen_watch_heads: set[str] = set()
    for item in downgraded_core_items:
        head = str(item.get("headline") or "").strip()
        if not head or head in seen_watch_heads:
            continue
        event_id = _ensure_news_card_event_id(item)
        watch_selected.append(
            {
                "headline": head,
                "event_id": event_id,
                "evidence_count": int(item.get("evidence_count", 0) or 0),
                "downgraded_from_core": 1,
                "watch_reason": str(item.get("watch_reason") or "").strip(),
            }
        )
        seen_watch_heads.add(head)
    for item in selected:
        if item in core_selected or int(item.get("evidence_count", 0) or 0) >= 2:
            continue
        head = str(item.get("headline") or "").strip()
        if not head or head in seen_watch_heads:
            continue
        event_id = _ensure_news_card_event_id(item)
        watch_selected.append(
            {
                "headline": head,
                "event_id": event_id,
                "evidence_count": int(item.get("evidence_count", 0) or 0),
            }
        )
        seen_watch_heads.add(head)
    if len(watch_selected) < 2:
        seen_watch_heads = {str(item.get("headline") or "").strip() for item in watch_selected}
        core_heads = {str(item.get("headline") or "").strip() for item in core_selected}
        for card in cards:
            if len(watch_selected) >= 3:
                break
            if _is_blocked_news_card(card):
                continue
            if not _display_card_is_eligible(card):
                continue
            if int(card.get("evidence_count", 0) or 0) >= 2:
                continue
            headline = _brief_trim_line(str(card.get("headline") or "").strip(), 96)
            if not headline or headline in seen_watch_heads or headline in core_heads:
                continue
            if any(_headlines_too_similar(headline, h) for h in list(seen_watch_heads) + list(core_heads)):
                continue
            watch_selected.append(
                {
                    "headline": headline,
                    "event_id": _ensure_news_card_event_id(card),
                    "evidence_count": int(card.get("evidence_count", 0) or 0),
                }
            )
            seen_watch_heads.add(headline)

    selected_by_headline = {
        str(item.get("headline") or "").strip(): item
        for item in selected
        if str(item.get("headline") or "").strip()
    }

    display_rows: List[Dict[str, Any]] = []
    seen_display_heads: set[str] = set()

    def _render_status_label(item: Dict[str, Any]) -> str:
        if not isinstance(item, dict):
            return "관찰"
        if enforce_watch_only_mode:
            return "관찰"
        idea_status = str(item.get("idea_status") or "").strip().lower()
        selection_bucket = str(item.get("selection_bucket") or "").strip().lower()
        watch_reason = str(item.get("watch_reason") or "").strip()
        if idea_status == "watch" or selection_bucket == "watch" or watch_reason:
            return "관찰"
        return "핵심" if int(item.get("evidence_count", 0) or 0) >= 2 else "관찰"

    for item in core_selected:
        headline = str(item.get("headline") or "").strip()
        if not headline or headline in seen_display_heads:
            continue
        status_label = _render_status_label(item)
        display_rows.append({**item, "event_id": _ensure_news_card_event_id(item), "status_label": status_label})
        seen_display_heads.add(headline)
    for watch in watch_selected:
        if len(display_rows) >= 4:
            break
        headline = str(watch.get("headline") or "").strip()
        if not headline or headline in seen_display_heads:
            continue
        base = selected_by_headline.get(headline, {})
        display_rows.append(
            {
                **base,
                "headline": headline,
                "event_id": str(watch.get("event_id") or base.get("event_id") or "").strip(),
                "evidence_count": int(watch.get("evidence_count", 0) or 0),
                "status_label": "관찰",
            }
        )
        seen_display_heads.add(headline)
    for item in selected:
        if len(display_rows) >= 4:
            break
        headline = str(item.get("headline") or "").strip()
        if not headline or headline in seen_display_heads:
            continue
        status_label = _render_status_label(item)
        display_rows.append({**item, "event_id": _ensure_news_card_event_id(item), "status_label": status_label})
        seen_display_heads.add(headline)

    formatted = []
    for idx, item in enumerate(display_rows[:4], start=1):
        status_label = str(item.get("status_label") or "관찰").strip()
        evidence_count = int(item.get("evidence_count", 0) or 0)
        fact_line = str(item.get("fact") or "").strip() or "기사 원문 핵심 팩트를 추가 확인해 주세요."
        why_line = str(item.get("why_important") or "").strip() or "시장 영향 경로는 후속 근거를 확인한 뒤 확정하는 편이 안전합니다."
        check_line = str(item.get("checkpoint") or "").strip() or "후속 공식 발표와 가격 반응을 우선 확인해 주세요."
        conclusion_line = str(item.get("conclusion") or "").strip() or "근거가 약하면 보류/관찰로 두는 판단이 맞습니다."
        formatted.append(
            "\n".join(
                [
                    f"{idx}. {str(item.get('headline') or '').strip()} ({status_label}, evidence={evidence_count})",
                    f"- 핵심 사실: {fact_line}",
                    f"- 왜 중요한지: {why_line}",
                    f"- 오늘 볼 지표: {check_line}",
                    f"- 한줄 결론: {conclusion_line}",
                ]
            )
        )

    overview_text = _build_overview_text(core_selected)

    total_sections = len(core_selected) * 5
    filled_sections = sum(1 for item in core_selected for key in ("fact", "why_important", "market_impact", "checkpoint", "conclusion") if str(item.get(key) or "").strip())
    generic_total = sum(int(item.get("generic_hits", 0) or 0) for item in core_selected)
    duplicate_total = sum(int(item.get("duplicate_hits", 0) or 0) for item in core_selected)
    keyword_total = sum(int(item.get("keyword_hits", 0) or 0) for item in core_selected)
    def _exclude_from_causal_kpi(item: Dict[str, Any]) -> bool:
        route = item.get("causal_route") if isinstance(item.get("causal_route"), dict) else {}
        link = str(route.get("market_link") or "").strip().lower()
        conf = str(route.get("confidence") or "").strip().lower()
        chain_obj = item.get("causal_chain_contract") if isinstance(item.get("causal_chain_contract"), dict) else {}
        chain_valid = int(chain_obj.get("valid", 0) or 0)
        slot_cov = _item_slot_reference_coverage(item)
        # Indirect route cards with valid chain/slot refs are tracked as watch-context quality,
        # and excluded from strict causal mismatch KPI aggregation.
        return bool(link == "indirect" and conf in {"high", "medium"} and chain_valid >= 1 and slot_cov >= 0.75)

    causal_eval_candidates = [
        item
        for item in core_selected
        if str(item.get("idea_status") or "").strip().lower() != "watch"
    ]
    causal_kpi_excluded_indirect_count = sum(1 for item in causal_eval_candidates if _exclude_from_causal_kpi(item))
    causal_eval_items = [item for item in causal_eval_candidates if not _exclude_from_causal_kpi(item)]

    causal_scores_raw = [float(item.get("causal_gate_score", 0.5) or 0.5) for item in causal_eval_items]
    causal_scores_effective = [
        float(item.get("causal_effective_score", item.get("causal_gate_score", 0.5)) or 0.5)
        for item in causal_eval_items
    ]
    causal_validator_scores = [float(item.get("causal_validator_score", 0.5) or 0.5) for item in causal_eval_items]
    causal_macro_overreach_count = sum(int(item.get("causal_macro_overreach", 0) or 0) for item in causal_eval_items)
    route_low_confidence_count = sum(
        1
        for item in core_selected
        if str((item.get("causal_route") or {}).get("confidence") or "").strip().lower() == "low"
    )
    shadow_slot_changed_total = sum(int(item.get("causal_shadow_slot_changed_count", 0) or 0) for item in core_selected)
    shadow_macro_removed_total = sum(int(item.get("causal_shadow_macro_removed_count", 0) or 0) for item in core_selected)
    slot_reference_items = [
        item
        for item in core_selected
        if str(item.get("idea_status") or "").strip().lower() != "watch"
    ]
    if not slot_reference_items:
        slot_reference_items = core_selected
    slot_reference_total = 0
    slot_reference_present = 0
    for item in slot_reference_items:
        ref_map = item.get("causal_slot_evidence_ids") if isinstance(item.get("causal_slot_evidence_ids"), dict) else {}
        for slot_key in ["cause", "pathway", "impact_target", "checkpoint"]:
            slot_reference_total += 1
            refs = ref_map.get(slot_key) if isinstance(ref_map.get(slot_key), list) else []
            if refs:
                slot_reference_present += 1
    causal_low_count = sum(1 for score in causal_scores_effective if score < float(active_causal_gate_min_score))
    causal_low_count_raw = sum(1 for score in causal_scores_raw if score < float(active_causal_gate_min_score))
    conclusion_useful = sum(
        1
        for item in core_selected
        if str(item.get("conclusion") or "").strip()
        and _text_keyword_hit_count(str(item.get("conclusion") or ""), item.get("keywords") or []) >= 1
        and _generic_phrase_count(str(item.get("conclusion") or "")) == 0
    )
    strict_operator_terms = [str(x).lower() for x in _FACT_OPERATOR_TOKENS] + ["확인해 주세요", "후속 공식 발표", "관찰 유지"]
    strict_interpretive_terms = [str(x).lower() for x in _FACT_INTERPRETIVE_TOKENS]
    fact_pure_count = 0
    operator_leak_count = 0
    why_focus_format_count = 0
    for item in core_selected:
        fact_line = str(item.get("fact") or "").strip()
        fact_low = fact_line.lower()
        if fact_line and not any(tok in fact_low for tok in strict_operator_terms) and not any(tok in fact_low for tok in strict_interpretive_terms):
            fact_pure_count += 1

        body_slots = [
            str(item.get("why_important") or "").lower(),
            str(item.get("market_impact") or "").lower(),
            str(item.get("conclusion") or "").lower(),
        ]
        if any(any(tok in slot for tok in strict_operator_terms) for slot in body_slots):
            operator_leak_count += 1

        why_line = str(item.get("why_important") or "")
        if "핵심 축:" in why_line and "인과:" in why_line:
            why_focus_format_count += 1

    distinct_pairs = 0
    all_pairs = 0
    for idx, item in enumerate(core_selected):
        for other in core_selected[idx + 1 :]:
            all_pairs += 1
            similarities = [
                _brief_line_similarity(str(item.get(key) or ""), str(other.get(key) or ""))
                for key in ("why_important", "market_impact", "checkpoint", "conclusion")
            ]
            if max(similarities or [0.0]) < 0.72:
                distinct_pairs += 1

    quality_item_count = max(len(core_selected), min(4, len(final_cards)))

    quality_metrics = {
        "item_count": quality_item_count,
        "structure_coverage_ratio": round(filled_sections / max(1, total_sections), 3),
        "keyword_coverage_ratio": round(min(1.0, keyword_total / max(1, len(core_selected) * 8)), 3),
        "generic_ratio": round(min(1.0, generic_total / max(1, total_sections)), 3),
        "duplicate_ratio": round(min(1.0, duplicate_total / max(1, len(core_selected) * 4)), 3),
        "conclusion_useful_ratio": round(conclusion_useful / max(1, len(core_selected)), 3),
        "fact_purity_rate": round(fact_pure_count / max(1, len(core_selected)), 3),
        "operator_leak_ratio": round(operator_leak_count / max(1, len(core_selected)), 3),
        "why_focus_format_ratio": round(why_focus_format_count / max(1, len(core_selected)), 3),
        "item_distinct_ratio": round((distinct_pairs / max(1, all_pairs)) if all_pairs else 1.0, 3),
        "overall_quality_score": round(sum(float(item.get("quality_score", 0.0) or 0.0) for item in core_selected) / max(1, len(core_selected)), 3),
        "causal_gate_enabled": 1 if POLYMATH_NEWS_BRIEF_CAUSAL_GATE_ENABLE else 0,
        "causal_gate_active_profile": active_gate_profile,
        "causal_gate_active_min_score": round(float(active_causal_gate_min_score), 3),
        "causal_nli_active_min_score": round(float(active_causal_nli_min_score), 3),
        "causal_macro_overreach_block_active": 1 if active_causal_macro_overreach_block else 0,
        "causal_gate_raw_mean_score": round(sum(causal_scores_raw) / max(1, len(causal_scores_raw)), 3),
        "causal_gate_mean_score": round(sum(causal_scores_effective) / max(1, len(causal_scores_effective)), 3),
        "causal_gate_low_ratio_raw": round(causal_low_count_raw / max(1, len(causal_scores_raw)), 3),
        "causal_gate_low_ratio": round(causal_low_count / max(1, len(causal_scores_effective)), 3),
        "causal_validator_mean_score": round(sum(causal_validator_scores) / max(1, len(causal_validator_scores)), 3),
        "causal_macro_overreach_ratio": round(causal_macro_overreach_count / max(1, len(causal_eval_items)), 3),
        "causal_kpi_item_count": int(len(causal_eval_items)),
        "causal_kpi_excluded_indirect_count": int(causal_kpi_excluded_indirect_count),
        "route_low_confidence_ratio": round(route_low_confidence_count / max(1, len(core_selected)), 3),
        "causal_slot_reference_coverage": round(slot_reference_present / max(1, slot_reference_total), 3),
        "shadow_slot_change_ratio": round(shadow_slot_changed_total / max(1, len(core_selected) * 4), 3),
        "shadow_macro_removed_ratio": round(shadow_macro_removed_total / max(1, len(core_selected) * 4), 3),
        "contract_chain_valid_ratio": round(float(contract_stats.get("chain_valid_ratio", 0.0) or 0.0), 3),
        "contract_typed_sentence_ratio": round(float(contract_stats.get("typed_sentence_ratio", 0.0) or 0.0), 3),
        "contract_watch_ratio": round(float(contract_stats.get("watch_ratio", 0.0) or 0.0), 3),
        "contract_low_confidence_ratio": round(float(contract_stats.get("low_confidence_ratio", 0.0) or 0.0), 3),
        "contract_rewritten_slots": int(contract_stats.get("rewritten_slots", 0) or 0),
        "core_downgraded_to_watch_count": int(len(downgraded_core_items)),
        "core_anchor_kept_count": int(core_anchor_kept_count),
        "core_downgrade_base_slot_cov": round(float(core_downgrade_base_slot_cov), 3),
        "core_downgrade_base_score_margin": round(float(core_downgrade_base_score_margin), 3),
        "core_downgrade_slot_cov_cutoff_effective": round(float(core_downgrade_slot_cov_cutoff_effective), 3),
        "core_downgrade_score_cutoff_effective": round(float(core_downgrade_score_cutoff_effective), 3),
        "core_downgrade_autotune_applied": int(core_downgrade_autotune_applied),
        "core_downgrade_autotune_source": str(core_downgrade_autotune_source),
        "core_downgrade_autotune_reasons": [str(x) for x in core_downgrade_autotune_reasons if str(x).strip()][:6],
        "core_downgrade_reason_counts": dict(core_downgrade_reason_counts),
    }
    cutover_status = _shadow_cutover_status(quality_metrics=quality_metrics, item_count=quality_item_count)
    quality_metrics["shadow_cutover_ready"] = int(cutover_status.get("ready", 0) or 0)
    quality_metrics["shadow_cutover_failures"] = cutover_status.get("failures") if isinstance(cutover_status.get("failures"), list) else []

    def _strict_three_line_summary(items: List[Dict[str, Any]]) -> List[str]:
        if not items:
            return [
                "오늘은 확인 가능한 핵심 이슈를 먼저 압축해서 보시는 날입니다.",
                "기사별로 근거 강도가 달라서 관찰과 확정 판단을 분리해 보셔야 합니다.",
                "근거가 약한 뉴스는 관찰로 두고 후속 지표가 맞을 때만 대응하는 편이 안전합니다.",
            ]
        ranked_items = [item for item in items if isinstance(item, dict)]
        ranked_items.sort(
            key=lambda item: (
                int(item.get("evidence_count", 0) or 0),
                int(item.get("card_final_score", 0) or 0),
                int(item.get("trusted_outlet_count", 0) or 0),
                float(item.get("quality_score", 0.0) or 0.0),
            ),
            reverse=True,
        )
        top_item = ranked_items[0] if ranked_items else {}
        top_headline = _brief_trim_line(
            re.sub(
                r"([가-힣])([A-Z]{3,})(?=\\b)",
                r"\\1",
                _strip_key_value_artifact(_sanitize_summary_text(str(top_item.get("headline") or "").strip())),
            ),
            88,
        )
        top_why = re.sub(r"^영향 경로:\s*", "", str(top_item.get("why_important") or "").strip())
        top_checkpoint = str(top_item.get("checkpoint") or "").strip()
        top_blob = " ".join(
            [
                str(top_item.get("headline") or ""),
                str(top_item.get("what_happened") or ""),
                str(top_item.get("summary") or ""),
                " ".join([str(x) for x in (top_item.get("facts") or []) if str(x).strip()]),
            ]
        ).lower()
        top_chain = top_item.get("causal_chain_contract") if isinstance(top_item.get("causal_chain_contract"), dict) else {}
        top_cause_raw = str(top_chain.get("cause") or "").strip() if isinstance(top_chain, dict) else ""
        top_path_raw = str(top_chain.get("pathway") or "").strip() if isinstance(top_chain, dict) else ""
        top_cause_raw = re.sub(r"^(원인|cause)\s*:\s*", "", top_cause_raw, flags=re.IGNORECASE)
        top_path_raw = re.sub(r"^(경로|path|pathway)\s*:\s*", "", top_path_raw, flags=re.IGNORECASE)
        top_cause = _brief_trim_line(top_cause_raw, 34)
        top_path = _brief_trim_line(top_path_raw, 40)
        parsed_cause = ""
        parsed_impact = ""
        compact_chain = ""
        compact_impact = ""
        summary_generic_patterns = [
            "단일수치보다",
            "연속방향",
            "며칠연속같은방향",
            "자금흐름변화",
            "원인→경로→결과를함께확인",
            "원인->경로->결과를함께확인",
            "후속근거가실제가격과수급으로이어지는지",
            "헤드라인보다확정근거의질이핵심",
            "초기보도→후속공식자료확인→시장반응검증",
            "초기보도->후속공식자료확인->시장반응검증",
            "후속공식발표와가격반응",
            "같은방향으로이어지는지확인",
            "체크포인트확인후판단",
            "확인후판단하는방식이안전",
            "추격대응보다체크포인트확인후판단",
            "단정적해석보다후속확인",
        ]

        def _is_generic_summary_line(text: str) -> bool:
            compressed = re.sub(r"\s+", "", str(text or "").lower())
            if not compressed:
                return True
            return any(pattern in compressed for pattern in summary_generic_patterns)

        def _compact_from_causal_line(text: str) -> Tuple[str, str]:
            txt = str(text or "").strip()
            if not txt:
                return "", ""
            local_impact = ""
            local_chain = ""
            if ("원인:" in txt) and ("경로:" in txt) and ("영향:" in txt):
                cause_match = re.search(r"원인:\s*(.*?)\s*경로:", txt)
                path_match = re.search(r"경로:\s*(.*?)\s*영향:", txt)
                impact_match = re.search(r"영향:\s*(.*)$", txt)
                cause_raw_local = str(cause_match.group(1) if cause_match else "")
                path_raw_local = str(path_match.group(1) if path_match else "")
                impact_raw_local = str(impact_match.group(1) if impact_match else "")
                cause_compact, path_compact, impact_compact = _compact_generalized_causal_for_display(
                    cause=cause_raw_local,
                    path=path_raw_local,
                    impact=impact_raw_local,
                )
                local_impact = _brief_trim_line(str(impact_compact or "").strip().rstrip(" .,:;"), 56)
                local_chain = _brief_trim_line(f"{cause_compact} → {path_compact}".strip(" →"), 78).rstrip(" .,:;")
                return local_impact, local_chain
            if "인과:" in txt:
                chain_match = re.search(r"인과:\s*(.*)$", txt)
                impact_match = re.search(r"핵심 축:\s*(.*?)\s*(?:\||$)", txt)
                local_chain = _brief_trim_line(str(chain_match.group(1) if chain_match else "").strip().rstrip(" .,:;"), 78)
                local_impact = _brief_trim_line(str(impact_match.group(1) if impact_match else "").strip().rstrip(" .,:;"), 56)
            return local_impact, local_chain
        if top_why and not _is_generic_summary_line(top_why) and ("원인:" in top_why) and ("영향:" in top_why):
            cause_match = re.search(r"원인:\s*(.*?)\s*경로:", top_why)
            path_match = re.search(r"경로:\s*(.*?)\s*영향:", top_why)
            impact_match = re.search(r"영향:\s*(.*)$", top_why)
            parsed_cause = _brief_trim_line(str(cause_match.group(1) if cause_match else "").strip(), 42)
            parsed_path = _brief_trim_line(str(path_match.group(1) if path_match else "").strip(), 56)
            parsed_impact = _brief_trim_line(str(impact_match.group(1) if impact_match else "").strip(), 46)
            parsed_cause = parsed_cause.rstrip(" .,:;")
            parsed_path = parsed_path.rstrip(" .,:;")
            parsed_impact = parsed_impact.rstrip(" .,:;")
            compact_impact = parsed_impact
            if parsed_path:
                compact_chain = _brief_trim_line(parsed_path, 78).rstrip(" .,:;")
        if top_why and not _is_generic_summary_line(top_why) and "인과:" in top_why:
            compact_match = re.search(r"인과:\s*(.*)$", top_why)
            compact_chain = _brief_trim_line(str(compact_match.group(1) if compact_match else "").strip().rstrip(" .,:;"), 78)
            compact_chain = compact_chain.rstrip(" .,:;")
            impact_match = re.search(r"핵심 축:\s*(.*?)\s*(?:\||$)", top_why)
            compact_impact = _brief_trim_line(str(impact_match.group(1) if impact_match else "").strip().rstrip(" .,:;"), 56)
        if not compact_chain:
            strict_why = _strict_slot_fallback_line("why_important", headline=top_headline, item=top_item)
            if strict_why and not _is_generic_summary_line(strict_why):
                strict_impact, strict_chain = _compact_from_causal_line(strict_why)
                compact_chain = compact_chain or strict_chain
                compact_impact = compact_impact or strict_impact

        def _fallback_top_checkpoint() -> str:
            if any(k in top_blob for k in ["유가", "원유", "wti", "브렌트"]) and any(
                k in top_blob for k in ["환율", "원달러", "원/달러", "달러", "금리", "국채"]
            ):
                return "유가·원달러·국채금리가 함께 움직이는지 확인해 주세요."
            if any(k in top_blob for k in ["유가", "원유", "wti", "브렌트", "정제마진"]):
                return "WTI/브렌트·정제마진·원/달러 반응을 함께 확인해 주세요."
            if any(k in top_blob for k in ["환율", "원달러", "원/달러", "달러", "외환"]):
                return "원/달러·달러인덱스·외국인 수급을 함께 확인해 주세요."
            if any(k in top_blob for k in ["금리", "국채", "채권"]):
                return "국채 2Y·10Y·원/달러 동행 여부를 확인해 주세요."
            if any(k in top_blob for k in ["가격상한제", "정유업계", "정책", "규제", "소환"]):
                return "정책 발표문 수위와 정제마진·소비자 가격 반응을 함께 확인해 주세요."
            return "후속 공식 발표와 가격 반응을 함께 확인해 주세요."

        def _shorten_summary_phrase(text: str, limit: int) -> str:
            txt = str(text or "").strip().rstrip(" .,:;")
            if not txt:
                return txt
            if "원/달러" in txt and "국채금리" in txt:
                return "원/달러·국채금리 안정 여부"
            if "정유 마진" in txt and ("인플레" in txt or "물가" in txt):
                return "정유 마진·물가 경로 분기"
            if "가격 전이 압력" in txt:
                return "가격 전이 압력"
            for sep in ["이며", "이고", "하면서", "하고", "와", "과"]:
                if sep in txt and len(txt) > limit:
                    left = txt.split(sep, 1)[0].strip().rstrip(" .,:;")
                    if len(left) >= 10:
                        txt = left
                        break
            if "→" in txt and len(txt) > limit:
                parts = [p.strip() for p in txt.split("→") if p.strip()]
                if len(parts) >= 3:
                    left = _brief_trim_line(parts[0], 20).rstrip(" .,:;")
                    right = _brief_trim_line(parts[-1], 20).rstrip(" .,:;")
                    txt = f"{left} → {right}"
            return _brief_trim_line(txt, limit).rstrip(" .,:;")
        def _axis_label(item: Dict[str, Any]) -> str:
            axis = str(item.get("axis") or "").strip()
            topic = str(item.get("topic") or "").strip()
            head = str(item.get("headline") or "")
            if axis.startswith("semi"):
                return "반도체·AI"
            if axis.startswith("geo_"):
                return "지정학"
            if axis == "fx":
                return "환율"
            if axis == "rates":
                return "금리"
            if axis == "energy":
                return "에너지"
            if axis == "trade_industry":
                return "공급망·통상"
            if axis == "housing_policy":
                return "부동산 정책"
            if topic == "정책/지정학" or any(k in head for k in ["제재", "외교", "대사관", "회담", "중동", "군사"]):
                return "지정학"
            if topic in {"금리/채권", "환율", "에너지"}:
                return topic
            return "핵심"
        heads = [
            _brief_trim_line(
                re.sub(
                    r"([가-힣])([A-Z]{3,})(?=\b)",
                    r"\1",
                    _strip_key_value_artifact(_sanitize_summary_text(str(item.get("headline") or "").strip())),
                ),
                42,
            )
            for item in items
            if str(item.get("headline") or "").strip()
        ]
        heads = [h for h in heads if h]
        axes = {str(item.get("axis") or "").strip() for item in items if str(item.get("axis") or "").strip()}
        healthcare_geo = any(_is_healthcare_geo_card(item) for item in items if isinstance(item, dict))
        if top_headline:
            line1 = f"오늘은 {top_headline} 이슈를 먼저 보시면 됩니다."
        elif len(heads) >= 2 and (len(heads[0]) + len(heads[1]) > 52):
            axis_labels = _brief_unique_lines([_axis_label(item) for item in items if isinstance(item, dict)], max_items=2, threshold=1.0)
            axis_labels = [x for x in axis_labels if x != "핵심"] or axis_labels
            if len(axis_labels) >= 2:
                line1 = f"오늘은 {_pair_join(axis_labels[0], axis_labels[1])} 이슈를 먼저 보시면 됩니다."
            elif axis_labels:
                line1 = f"오늘은 {axis_labels[0]} 이슈를 먼저 보시면 됩니다."
            else:
                line1 = f"오늘은 {_pair_join(heads[0], heads[1])} 이슈를 먼저 보시면 됩니다."
        else:
            line1 = (
                f"오늘은 {_pair_join(heads[0], heads[1])} 이슈를 먼저 보시면 됩니다."
                if len(heads) >= 2
                else f"오늘은 {heads[0]} 이슈를 먼저 보시면 됩니다."
            )
        if any(axis.startswith("semi") for axis in axes):
            line2 = "반도체·AI는 투자 발표가 실제 계약·집행 데이터로 이어지는지가 핵심입니다."
        elif compact_impact and compact_chain:
            short_impact = _shorten_summary_phrase(compact_impact, 34)
            short_chain = _shorten_summary_phrase(compact_chain, 52)
            line2 = _brief_trim_line(f"핵심 축: {short_impact} | 인과: {short_chain}", 98)
        elif compact_chain:
            line2 = _brief_trim_line(f"핵심 흐름: {compact_chain}", 98)
        elif parsed_cause and parsed_impact:
            line2 = _brief_trim_line(f"핵심 흐름: {parsed_cause} → {parsed_impact}", 98)
        elif top_cause and top_path:
            line2 = _brief_trim_line(f"핵심 경로는 {top_cause} → {top_path} 입니다.", 98)
        elif top_why and not _is_generic_summary_line(top_why):
            line2 = _brief_trim_line(_strip_lead_phrase(top_why), 98)
        elif healthcare_geo:
            line2 = "보건·의료 대응 뉴스는 지원 조치가 실제 공급·운영 안정으로 이어지는지 확인하는 게 핵심입니다."
        elif any(axis.startswith("geo_") for axis in axes):
            line2 = "핵심은 지정학 이슈가 유가·달러 변동으로 번진 뒤 원가·수급 경로로 전이되는지입니다."
        elif any(axis in {"rates", "fx", "energy"} for axis in axes):
            line2 = "핵심은 금리·환율·유가 중 선행 축이 어디인지와, 그 신호가 원가·수급 경로로 실제 전이되는지입니다."
        else:
            line2 = "핵심은 핵심 변수 반응이 가격·수급 경로로 실제 전이되는지입니다."
        strict_checkpoint = _strict_slot_fallback_line("checkpoint", headline=top_headline, item=top_item)
        if top_checkpoint and not _is_generic_summary_line(top_checkpoint) and not any(
            token in top_checkpoint
            for token in [
                "후속 공식 발표와 가격 반응",
                "같은 방향으로 이어지는지 확인해 주세요",
                "공식 확인자료",
                "체크포인트 확인 후 판단",
                "확인 후 판단하는 방식이 안전",
            ]
        ):
            line3 = _brief_trim_line(f"오늘은 {top_checkpoint}", 98)
        elif strict_checkpoint and not _is_generic_summary_line(strict_checkpoint):
            line3 = _brief_trim_line(f"오늘은 {strict_checkpoint}", 98)
        elif top_checkpoint:
            line3 = _brief_trim_line(f"오늘은 {_fallback_top_checkpoint()}", 98)
        elif top_headline:
            line3 = _brief_trim_line(f"오늘은 {top_headline} 관련 체크포인트 확인 후 판단하는 방식이 안전합니다.", 98)
        else:
            line3 = "오늘은 추격 대응보다 체크포인트 확인 후 판단하는 방식이 안전합니다."
        return [line1, line2, line3]

    def _strict_actions(items: List[Dict[str, Any]]) -> List[str]:
        axes = {str(item.get("axis") or "").strip() for item in items if str(item.get("axis") or "").strip()}
        healthcare_geo = any(_is_healthcare_geo_card(item) for item in items if isinstance(item, dict))
        if any(axis.startswith("semi") for axis in axes):
            return [
                "데이터센터·반도체는 신규 투자 공시와 실제 계약·집행 데이터(자금 집행 속도)를 먼저 확인합니다.",
                "가이던스·재고 같은 확정 지표가 나오기 전에는 추격매수를 보류합니다.",
                "확인 지표가 같은 방향으로 붙는 종목만 소액·분할로 대응합니다.",
            ]
        if healthcare_geo:
            return [
                "보건·의료 지원 조치의 공식 시행 지침과 적용 대상을 먼저 확인합니다.",
                "의약품·원자재·물류 수급 지표가 실제로 안정되는지 관찰 리스트로 관리합니다.",
                "후속 공문과 현장 집행 데이터가 같은 방향으로 확인될 때만 대응합니다.",
            ]
        if any(axis.startswith("geo_") for axis in axes) or any(axis in {"fx", "rates", "energy"} for axis in axes):
            return [
                "유가·원달러 방향만 먼저 확인하고 추격매수는 보류합니다.",
                "에너지/운송/화학은 관찰 리스트로 두고 근거 추가를 기다립니다.",
                "후속 공식 발표와 가격 반응이 같은 방향으로 이어질 때만 대응합니다.",
            ]
        return [
            "근거가 강한 기사부터 순서대로 확인하고 단건 뉴스 추격은 보류합니다.",
            "근거가 약한 기사(evidence 1)는 관찰 리스트로만 관리합니다.",
            "핵심 뉴스의 후속 공식 발표·정정 여부를 재확인한 뒤 판단합니다.",
        ]

    three_line_summary = _strict_three_line_summary(core_selected or selected)

    strict_slot_max_len = {
        "fact": 120,
        "why_important": 160,
        "checkpoint": 130,
        "conclusion": 130,
    }
    strict_noise_tokens = [
        "캡처파일",
        "자료사진",
        "스크린샷",
        "screenshot",
        "screen shot",
        "capture file",
        "명백한 범죄",
        "핵심 사실 확인 중입니다",
        "관련 사실 확인 중입니다",
    ]
    strict_noise_tokens_lower = [token.lower() for token in strict_noise_tokens]
    strict_fact_operator_tokens = list(
        dict.fromkeys(
            [
                *[str(x) for x in _FACT_OPERATOR_TOKENS],
                "먼저 확인",
                "관찰 유지",
                "시장 영향의 지속성",
            ]
        )
    )

    def _normalize_strict_category(raw: Any) -> str:
        category = str(raw or "").strip()
        if not category:
            return "일반"
        alias = {
            "과학기술": "과학/기술",
            "기술": "과학/기술",
            "문화": "문화/예술",
            "예술": "문화/예술",
        }
        normalized = alias.get(category, category)
        allowed = {"경제", "국제", "정치", "사회", "과학/기술", "문화/예술"}
        return normalized if normalized in allowed else "일반"

    def _normalize_strict_headline(raw: Any) -> str:
        headline = _strip_key_value_artifact(_sanitize_summary_text(str(raw or "").strip()))
        headline = re.sub(r"\(\s*관찰\s*\)", " ", headline)
        headline = re.sub(r"(위키피디아|자료|화면|바탕화면|데스크톱)\s*캡처(?:파일)?", " ", headline, flags=re.IGNORECASE)
        headline = re.sub(r"\b(screenshot|screen\s?shot|capture\s?file)\b", " ", headline, flags=re.IGNORECASE)
        headline = re.sub(r"\b(?:key|value)\s*:\s*", " ", headline, flags=re.IGNORECASE)
        # Remove broken OCR-like uppercase tails attached to Korean tokens (e.g., "회TERM").
        headline = re.sub(r"([가-힣])([A-Z]{3,})(?=\b)", r"\1", headline)
        headline = re.sub(r"\s+", " ", headline).strip(" ,.")
        headline = _brief_trim_line(headline, 96)
        if not headline or _contains_display_noise(headline) or _is_english_dominant_headline(headline):
            return "관찰 이슈 보강 필요"
        return headline

    def _normalize_strict_template_slot(
        slot: str,
        raw: Any,
        *,
        headline: str = "",
        context: Optional[Dict[str, Any]] = None,
        used_lines: Optional[List[str]] = None,
    ) -> str:
        line = _clean_display_sentence(str(raw or "").strip(), headline=headline)
        if line:
            lowered_line = str(line).lower()
            line = re.sub(r"^(핵심 사실|왜 중요(?:한지)?|오늘 볼 지표|한줄 결론)\s*:\s*", "", line)
            line = re.sub(r"^(결국\s*){2,}", "결국 ", line)
            if slot == "fact":
                line = re.sub(r"^(결국|그래서|실제로는)\s*", "", line)
                if _is_placeholder_summary_line(line):
                    line = ""
                if re.search(r"(핵심|관련)\s*사실.*확인\s*중", line):
                    line = ""
                compressed_fact = re.sub(r"\s+", "", str(line or "").lower())
                if any(
                    bad in compressed_fact
                    for bad in [
                        "관련사실이확인됐",
                        "관련사실확인",
                        "변동신호가포착",
                        "신호가관측",
                        "지표가관측",
                    ]
                ):
                    line = ""
                if any(
                    token in lowered_line
                    for token in [
                        "퍼펙트 스톰",
                        "오일 쇼크급",
                        "대란",
                        "패닉",
                        "충격",
                    ]
                ):
                    line = ""
                if any(token in lowered_line for token in strict_fact_operator_tokens):
                    line = ""
            if slot == "checkpoint":
                line = re.sub(r"^(실제로는|그래서)\s*", "", line)
                if len(line) > 95:
                    line = ""
                elif not re.search(r"(확인|점검|체크|지표|발표|추이|공시|수치)", line):
                    line = ""
            if slot == "why_important" and ("핵심수치" in line or re.search(r"^\s*[\d,\.]+(원|달러|%)", line)):
                line = ""
            if slot == "why_important":
                compressed = re.sub(r"\s+", "", line.lower())
                generic_why_patterns = [
                    "원인과경로가시장가격형성에직접연결되는지확인이필요합니다",
                    "원인→경로→결과를함께확인",
                    "원인->경로->결과를함께확인",
                    "단일수치보다",
                    "며칠연속같은방향",
                    "자금흐름변화로이어지는지를확인",
                    "후속근거가실제가격과수급으로이어지는지",
                    "거시민감업종심리",
                    "업종별자금흐름차별화",
                    "방향신뢰도가올라",
                    "헤드라인보다확정근거의질이핵심",
                    "초기보도→후속공식자료확인→시장반응검증",
                    "초기보도->후속공식자료확인->시장반응검증",
                ]
                if any(pattern in compressed for pattern in generic_why_patterns):
                    line = ""
            if slot == "conclusion":
                line = re.sub(r"^(그래서|즉|요약하면)\s*", "", line)
                compressed = re.sub(r"\s+", "", line.lower())
                generic_conclusion_patterns = [
                    "단정적인해석보다후속확인이더중요",
                    "근거가보강될때까지관찰",
                    "관찰이맞습니다",
                    "후속확인이중요한뉴스",
                    "후속확인이더중요한뉴스",
                    "후속확인이더중요한뉴스예요",
                    "추가확인이필요한뉴스",
                    "단정적인해석보다후속확인이더중요한뉴스",
                    "숫자하나보다",
                    "보는뉴스예요",
                ]
                if any(pattern in compressed for pattern in generic_conclusion_patterns):
                    line = ""
                if line and not line.startswith("결국"):
                    line = _naturalize_sentence(f"결국 {line}")
            fragments = [frag.strip() for frag in re.split(r"(?<=[.!?])\s+", line) if frag.strip()]
            if fragments:
                uniq_fragments: List[str] = []
                for frag in fragments:
                    if any(_brief_line_similarity(frag, prev) >= 0.9 for prev in uniq_fragments):
                        continue
                    uniq_fragments.append(frag)
                line = " ".join(uniq_fragments)
            line = _postfix_korean_grammar(line)
            line = _brief_trim_line(line, strict_slot_max_len.get(slot, 120))
            if used_lines and any(_brief_line_similarity(line, prev) >= 0.9 for prev in used_lines):
                line = ""
        lowered = str(line or "").lower()
        if not line or any(token in lowered for token in strict_noise_tokens_lower):
            line = _strict_slot_fallback_line(slot, headline=headline, item=context or {})
        return line

    top_summary_anchor_event_id = ""
    action_source_event_ids: List[str] = []
    final_rendered_event_ids: List[str] = []
    structured_event_ids: List[str] = []

    if POLYMATH_NEWS_BRIEF_STRICT_BEGINNER_TEMPLATE:
        min_rows = 2
        seen_display_heads = {str(item.get("headline") or "").strip() for item in display_rows if str(item.get("headline") or "").strip()}
        strict_prior_rows: List[Dict[str, Any]] = [dict(row) for row in display_rows]
        if len(display_rows) < min_rows:
            for card in supplement_cards:
                if len(display_rows) >= min_rows:
                    break
                if _is_blocked_news_card(card) or not _display_card_is_eligible(card):
                    continue
                headline = str(card.get("headline") or "").strip()
                if not headline or headline in seen_display_heads:
                    continue
                if any(_headlines_too_similar(headline, prior) for prior in seen_display_heads):
                    continue
                extra_item = _build_display_item(card, strict_prior_rows, relaxed=True)
                if not extra_item:
                    continue
                display_rows.append(
                    {
                        **extra_item,
                        "evidence_count": int(card.get("evidence_count", 0) or 0),
                        "status_label": _render_status_label(card),
                    }
                )
                strict_prior_rows.append(extra_item)
                seen_display_heads.add(headline)
        if len(display_rows) < min_rows:
            for card in supplement_cards:
                if len(display_rows) >= min_rows:
                    break
                if not isinstance(card, dict):
                    continue
                headline = _brief_trim_line(str(card.get("headline") or "").strip(), 96)
                if not headline or headline in seen_display_heads:
                    continue
                if _is_low_quality_title(headline) or _is_english_dominant_headline(headline):
                    continue
                if not enforce_watch_only_mode:
                    local_infra_noise = any(k in headline for k in ["예타", "지하철", "노선", "연장", "검단", "김포"])
                    local_context = f"{headline} {str(card.get('what_happened') or '')} {str(card.get('summary') or '')}".lower()
                    market_linked = any(k in local_context for k in ["건설사", "수주", "투자", "원가", "금리", "환율", "증시", "주가", "리츠"])
                    if local_infra_noise and not market_linked:
                        continue
                    if _is_blocked_news_card(card) and not _allow_card_for_minimum_display(card):
                        continue
                elif _is_almost_always_drop_story(card):
                    continue
                display_rows.append(
                    {
                        "headline": headline,
                        "fact": _strict_slot_fallback_line("fact", headline=headline, item=card),
                        "why_important": _strict_slot_fallback_line("why_important", headline=headline, item=card),
                        "market_impact": "시장 영향은 후속 지표 확인 뒤 판단하는 편이 안전합니다.",
                        "checkpoint": _strict_slot_fallback_line("checkpoint", headline=headline, item=card),
                        "conclusion": _strict_slot_fallback_line("conclusion", headline=headline, item=card),
                        "category": str(card.get("category") or "일반").strip() or "일반",
                        "evidence_count": int(card.get("evidence_count", 0) or 0),
                        "status_label": _render_status_label(card),
                    }
                )
                seen_display_heads.add(headline)
        if len(display_rows) < min_rows:
            while len(display_rows) < min_rows:
                row_no = len(display_rows) + 1
                display_rows.append(
                    {
                        "headline": f"관찰 이슈 보강 필요 {row_no}",
                        "fact": "핵심 카드 수가 부족해 관찰 가능한 신호를 우선 정리했습니다.",
                        "why_important": "근거가 약한 상태에서 성급히 방향을 정하면 오판 가능성이 커질 수 있습니다.",
                        "market_impact": "시장 영향은 후속 지표 확인 뒤 판단하는 편이 안전합니다.",
                        "checkpoint": "후속 공식 발표와 가격 반응이 같은 방향인지 먼저 확인해 주세요.",
                        "conclusion": "결국 근거가 보강될 때까지 관찰로 두는 판단이 맞습니다.",
                        "category": "일반",
                        "evidence_count": 0,
                        "status_label": "관찰",
                    }
                )
        if not display_rows:
            display_rows = [
                {
                    "headline": "관찰 이슈 보강 필요",
                    "fact": "핵심 기사 수가 부족해 우선 관찰 가능한 변수부터 정리했습니다.",
                    "why_important": "근거가 약한 상태에서 성급히 방향을 정하면 오판 가능성이 커질 수 있습니다.",
                    "checkpoint": "후속 공식 발표와 가격 반응이 같은 방향인지 먼저 확인해 주세요.",
                    "conclusion": "결국 근거가 보강될 때까지 관찰로 두는 판단이 맞습니다.",
                    "category": "일반",
                    "evidence_count": 0,
                    "status_label": "관찰",
                }
            ]
        strict_entries = []
        strict_seen_heads: set[str] = set()
        strict_slot_history: Dict[str, List[str]] = {"why_important": [], "checkpoint": [], "conclusion": []}
        strict_generic_tokens = [
            "단일 수치보다",
            "연속 방향",
            "며칠 연속 같은 방향",
            "자금 흐름 변화",
            "거시 민감 업종 심리",
            "업종별 자금 흐름 차별화",
            "방향 신뢰도가 올라",
            "후속 근거가 실제 가격과 수급",
            "원인→경로→결과를 함께 확인",
            "원인->경로->결과를 함께 확인",
            "헤드라인보다 확정 근거의 질이 핵심",
            "초기 보도",
            "후속 공식 자료 확인",
            "시장 반응 검증",
            "관련 사실이 확인",
            "변동 신호가 포착",
            "지표가 관측",
        ]
        strict_fact_operator_terms = [str(x).lower() for x in _FACT_OPERATOR_TOKENS] + [
            "관련 사실이 확인",
            "신호가 포착",
            "신호가 관측",
            "지표가 관측",
        ]
        strict_fact_interpretive_terms = [str(x).lower() for x in _FACT_INTERPRETIVE_TOKENS]
        strict_body_operator_terms = [str(x).lower() for x in _FACT_OPERATOR_TOKENS] + [
            "후속 공식 발표",
            "관찰 유지",
        ]
        strict_generic_anchor_stop = {
            "유가", "환율", "금리", "달러", "원달러", "원/달러", "수급", "시장", "뉴스", "핵심", "흐름", "경로", "영향",
        }

        def _strict_anchor_score(line: str, *, row_headline: str, row_item: Dict[str, Any]) -> int:
            txt = str(line or "").strip()
            if not txt:
                return 0
            compressed = re.sub(r"\s+", "", txt.lower())
            if any(
                bad in compressed
                for bad in [
                    "관련사실이확인됐",
                    "관련내용이확인됐",
                    "변동신호가포착",
                    "신호가관측",
                    "지표가관측",
                    "헤드라인보다확정근거의질이핵심",
                    "초기보도→후속공식자료확인→시장반응검증",
                    "초기보도->후속공식자료확인->시장반응검증",
                ]
            ):
                return 0
            score = 0
            if re.search(r"\d", txt):
                score += 1
            if any(k in txt for k in ["한은", "연준", "정부", "당국", "국채", "WTI", "브렌트", "원/달러", "원달러", "달러"]):
                score += 1
            if any(k in txt for k in ["유가", "환율", "금리", "수급", "원가", "물가", "할인율", "정책", "공급망"]):
                score += 1
            headline_tokens = _story_entity_tokens(row_headline, limit=4)
            if any(tok and tok in txt for tok in headline_tokens):
                score += 1
            if any(str(x).strip() and str(x).strip() in txt for x in (row_item.get("keywords") or [])[:3]):
                score += 1
            return score

        def _has_specific_headline_anchor(line: str, *, row_headline: str) -> bool:
            txt = str(line or "").strip()
            if not txt:
                return False
            anchors = [
                tok
                for tok in _story_entity_tokens(row_headline, limit=8)
                if tok and tok not in strict_generic_anchor_stop and not re.fullmatch(r"[0-9\.,]+", tok)
            ]
            return any(anchor in txt for anchor in anchors[:4])

        def _is_generic_slot_line(line: str) -> bool:
            normalized = re.sub(r"\s+", " ", str(line or "").strip())
            if not normalized:
                return True
            lowered = normalized.lower()
            return any(token in lowered for token in strict_generic_tokens)

        def _compact_causal_why(line: str) -> str:
            txt = str(line or "").strip()
            if not txt:
                return txt
            if not ("원인:" in txt and "경로:" in txt and "영향:" in txt):
                return _brief_trim_line(txt, strict_slot_max_len.get("why_important", 180))
            cause_match = re.search(r"원인:\s*(.*?)\s*경로:", txt)
            path_match = re.search(r"경로:\s*(.*?)\s*영향:", txt)
            impact_match = re.search(r"영향:\s*(.*)$", txt)
            cause_raw = str(cause_match.group(1) if cause_match else "")
            path_raw = str(path_match.group(1) if path_match else "")
            impact_raw = str(impact_match.group(1) if impact_match else "")
            cause, path, impact = _compact_generalized_causal_for_display(
                cause=cause_raw,
                path=path_raw,
                impact=impact_raw,
            )
            if not path:
                return _brief_trim_line(txt, strict_slot_max_len.get("why_important", 180))
            if impact:
                return _brief_trim_line(f"핵심 축: {impact} | 인과: {cause} → {path}.", strict_slot_max_len.get("why_important", 180))
            return _brief_trim_line(f"인과: {cause} → {path}.", strict_slot_max_len.get("why_important", 180))

        def _dedupe_strict_slot(slot: str, line: str, *, row_headline: str, row_item: Dict[str, Any]) -> str:
            txt = str(line or "").strip()
            if not txt:
                return txt
            prev_lines = strict_slot_history.get(slot) or []
            if any(_brief_line_similarity(txt, prev) >= 0.84 for prev in prev_lines):
                alt = _strict_slot_fallback_line(slot, headline=row_headline, item=row_item)
                if alt and not any(_brief_line_similarity(alt, prev) >= 0.84 for prev in prev_lines):
                    txt = alt
                else:
                    focus = _focus_label(row_item, _card_story_keywords(row_item, limit=4)) or _brief_trim_line(row_headline, 18)
                    if slot == "why_important":
                        txt = _brief_trim_line(f"{txt} (핵심 경로: {focus})", 130)
                    elif slot == "checkpoint":
                        txt = _brief_trim_line(f"{txt} (체크 축: {focus})", 120)
                    else:
                        txt = _brief_trim_line(f"{txt} (판단 축: {focus})", 120)
            strict_slot_history.setdefault(slot, []).append(txt)
            return txt

        strict_rows = display_rows[:4]
        for item in strict_rows:
            category_label = _normalize_strict_category(item.get("category"))
            headline = _normalize_strict_headline(item.get("headline"))
            if headline in strict_seen_heads:
                continue
            strict_seen_heads.add(headline)
            evidence_count = int(item.get("evidence_count", 0) or 0)
            used_row_lines: List[str] = []
            fact_line = _normalize_strict_template_slot(
                "fact",
                item.get("fact"),
                headline=headline,
                context=item,
                used_lines=used_row_lines,
            )
            fact_low = str(fact_line or "").lower()
            if any(tok in fact_low for tok in strict_fact_operator_terms) or any(
                tok in fact_low for tok in strict_fact_interpretive_terms
            ):
                fact_line = _strict_slot_fallback_line("fact", headline=headline, item=item)
            if _strict_anchor_score(fact_line, row_headline=headline, row_item=item) < 2:
                fact_line = _strict_slot_fallback_line("fact", headline=headline, item=item)
            if evidence_count < 2:
                watch_signal = re.sub(r"\s+", " ", str(fact_line or "").strip())
                watch_signal = re.sub(r"(관련 (이슈|보도)가 나왔고,?)", "", watch_signal).strip(" .")
                if watch_signal:
                    fact_line = _brief_trim_line(f"관찰 신호: {watch_signal}", 120)
                else:
                    fact_line = "관찰 신호: 추가 확인이 필요한 보조 이슈입니다."
            used_row_lines.append(fact_line)
            why_line = _normalize_strict_template_slot(
                "why_important",
                item.get("why_important"),
                headline=headline,
                context=item,
                used_lines=used_row_lines,
            )
            if evidence_count < 2:
                why_line = _strict_slot_fallback_line("why_important", headline=headline, item=item)
            if _strict_anchor_score(why_line, row_headline=headline, row_item=item) < 2:
                why_line = _strict_slot_fallback_line("why_important", headline=headline, item=item)
            if _is_generic_slot_line(why_line):
                why_line = _strict_slot_fallback_line("why_important", headline=headline, item=item)
            if evidence_count >= 2 and (not _is_macro_context_card(item)) and (not _has_specific_headline_anchor(why_line, row_headline=headline)):
                why_line = _strict_slot_fallback_line("why_important", headline=headline, item=item)
            if evidence_count >= 2:
                if not ("원인:" in why_line and "경로:" in why_line and "영향:" in why_line):
                    why_line = _strict_slot_fallback_line("why_important", headline=headline, item=item)
                why_line = _compact_causal_why(why_line)
                if "인과:" not in why_line:
                    why_line = _compact_causal_why(
                        _strict_slot_fallback_line("why_important", headline=headline, item=item)
                    )
                why_low = str(why_line or "").lower()
                if any(tok in why_low for tok in strict_body_operator_terms):
                    why_line = _compact_causal_why(
                        _strict_slot_fallback_line("why_important", headline=headline, item=item)
                    )
            if evidence_count < 2:
                reason = re.sub(r"^핵심 축:\s*", "", why_line).strip()
                reason = re.sub(r"^원인:\s*", "", reason)
                reason = re.sub(r"\s*경로:.*$", "", reason)
                reason = _brief_trim_line(reason, 92)
                if reason:
                    why_line = f"관찰 이유: {reason}"
                else:
                    why_line = "관찰 이유: 근거가 제한적이라 추가 확인이 필요합니다."
            why_line = _dedupe_strict_slot("why_important", why_line, row_headline=headline, row_item=item)
            used_row_lines.append(why_line)
            check_line = _normalize_strict_template_slot(
                "checkpoint",
                item.get("checkpoint"),
                headline=headline,
                context=item,
                used_lines=used_row_lines,
            )
            if evidence_count < 2:
                check_line = _strict_slot_fallback_line("checkpoint", headline=headline, item=item)
            if _strict_anchor_score(check_line, row_headline=headline, row_item=item) < 1:
                check_line = _strict_slot_fallback_line("checkpoint", headline=headline, item=item)
            if evidence_count >= 2 and any(
                token in str(check_line or "")
                for token in [
                    "후속 공식 발표와 가격 반응을 확인해 주세요",
                    "같은 방향으로 이어지는지 확인해 주세요",
                    "공식 확인자료",
                    "후속 공식 자료",
                ]
            ):
                check_line = _strict_slot_fallback_line("checkpoint", headline=headline, item=item)
            check_line = _dedupe_strict_slot("checkpoint", check_line, row_headline=headline, row_item=item)
            used_row_lines.append(check_line)
            conclusion_line = _normalize_strict_template_slot(
                "conclusion",
                item.get("conclusion"),
                headline=headline,
                context=item,
                used_lines=used_row_lines,
            )
            if evidence_count < 2:
                conclusion_line = _strict_slot_fallback_line("conclusion", headline=headline, item=item)
            if _strict_anchor_score(conclusion_line, row_headline=headline, row_item=item) < 1:
                conclusion_line = _strict_slot_fallback_line("conclusion", headline=headline, item=item)
            if evidence_count >= 2:
                conc_low = str(conclusion_line or "").lower()
                if any(tok in conc_low for tok in strict_body_operator_terms):
                    conclusion_line = _strict_slot_fallback_line("conclusion", headline=headline, item=item)
            conclusion_line = _dedupe_strict_slot("conclusion", conclusion_line, row_headline=headline, row_item=item)
            if evidence_count < 2 and "(관찰)" not in conclusion_line:
                conclusion_line = "현재 상태: 관찰 유지. (관찰)"
            row_no = len(strict_entries) + 1
            strict_entries.append(
                {
                    "evidence_count": evidence_count,
                    "status_label": "핵심" if str(item.get("status_label") or "").strip() == "핵심" else "관찰",
                    "item": item,
                    "row": "\n".join(
                        [
                            f"{row_no}) [{category_label}] {headline}",
                            f"- 핵심 사실: {fact_line}",
                            f"- 왜 중요: {why_line}",
                            f"- 오늘 볼 지표: {check_line}",
                            f"- 한줄 결론: {conclusion_line}",
                        ]
                    ),
                }
            )

        # Recompute quality diagnostics from final strict-rendered rows to avoid pre-render drift.
        strict_fact_pure_count = 0
        strict_operator_leak_count = 0
        strict_why_focus_count = 0
        strict_row_count = 0
        strict_operator_terms = [str(x).lower() for x in _FACT_OPERATOR_TOKENS] + ["후속 공식 발표", "관찰 유지"]
        strict_interpretive_terms = [str(x).lower() for x in _FACT_INTERPRETIVE_TOKENS]
        for entry in strict_entries:
            row_txt = str(entry.get("row") or "")
            if not row_txt:
                continue
            strict_row_count += 1
            fact_match = re.search(r"- 핵심 사실:\s*(.+)", row_txt)
            why_match = re.search(r"- 왜 중요:\s*(.+)", row_txt)
            conclusion_match = re.search(r"- 한줄 결론:\s*(.+)", row_txt)
            fact_line = str(fact_match.group(1) if fact_match else "").strip()
            why_line = str(why_match.group(1) if why_match else "").strip()
            conclusion_line = str(conclusion_match.group(1) if conclusion_match else "").strip()
            fact_low = fact_line.lower()
            if fact_line and not any(tok in fact_low for tok in strict_operator_terms) and not any(tok in fact_low for tok in strict_interpretive_terms):
                strict_fact_pure_count += 1
            body_blob = f"{why_line} {conclusion_line}".lower()
            if any(tok in body_blob for tok in strict_operator_terms):
                strict_operator_leak_count += 1
            if "핵심 축:" in why_line and "인과:" in why_line:
                strict_why_focus_count += 1
        quality_metrics["fact_purity_rate"] = round(strict_fact_pure_count / max(1, strict_row_count), 3)
        quality_metrics["operator_leak_ratio"] = round(strict_operator_leak_count / max(1, strict_row_count), 3)
        quality_metrics["why_focus_format_ratio"] = round(strict_why_focus_count / max(1, strict_row_count), 3)
        slot_reference_cov = float(quality_metrics.get("causal_slot_reference_coverage", 0.0) or 0.0)
        contract_chain_ratio = float(quality_metrics.get("contract_chain_valid_ratio", 0.0) or 0.0)
        contract_typed_ratio = float(quality_metrics.get("contract_typed_sentence_ratio", 0.0) or 0.0)
        if enforce_binding_contract and not enforce_watch_only_mode:
            if slot_reference_cov < 0.8:
                binding_fail_reasons.append("slot_reference_low")
            if contract_chain_ratio < 0.8:
                binding_fail_reasons.append("contract_chain_valid_low")
            if contract_typed_ratio < 0.8:
                binding_fail_reasons.append("contract_typed_sentence_low")
        if enforce_binding_contract and selected_event_id_set:
            scoped_entries: List[Dict[str, Any]] = []
            for entry in strict_entries:
                item_obj = entry.get("item") if isinstance(entry.get("item"), dict) else {}
                event_id = _ensure_news_card_event_id(item_obj) if isinstance(item_obj, dict) else ""
                if event_id and event_id in selected_event_id_set:
                    scoped_entries.append(entry)
                else:
                    binding_mismatch_count += 1
            if scoped_entries:
                strict_entries = scoped_entries

        binding_gate_failed = bool(
            enforce_binding_contract
            and (
                binding_mismatch_count > 0
                or entity_alignment_fail_count > 0
                or bool(binding_fail_reasons)
            )
        )
        if binding_gate_failed:
            for entry in strict_entries:
                entry["status_label"] = "관찰"

        strict_core_rows = [entry["row"] for entry in strict_entries if str(entry.get("status_label") or "") == "핵심"]
        strict_watch_rows = [entry["row"] for entry in strict_entries if str(entry.get("status_label") or "") != "핵심"]
        strict_formatted = strict_core_rows + strict_watch_rows
        summary_seed_items = [
            entry.get("item")
            for entry in strict_entries
            if str(entry.get("status_label") or "") == "핵심" and isinstance(entry.get("item"), dict)
        ]
        summary_anchor_item = summary_seed_items[0] if summary_seed_items else (
            strict_entries[0].get("item") if strict_entries and isinstance(strict_entries[0].get("item"), dict) else {}
        )
        top_summary_anchor_event_id = _ensure_news_card_event_id(summary_anchor_item) if isinstance(summary_anchor_item, dict) else ""
        if summary_seed_items:
            # Keep 3-line summary anchor consistent with the first rendered core row.
            three_line_summary = _strict_three_line_summary([dict(summary_seed_items[0])])
        elif strict_entries:
            top_watch = strict_entries[0].get("item") if isinstance(strict_entries[0].get("item"), dict) else {}
            watch_headline = _brief_trim_line(str((top_watch or {}).get("headline") or "").strip(), 72)
            three_line_summary = [
                "오늘은 강한 핵심 뉴스보다 관찰 이슈를 먼저 확인하셔야 하는 날입니다.",
                f"첫 관찰 이슈는 {watch_headline} 입니다." if watch_headline else "첫 관찰 이슈의 후속 공시·지표를 먼저 확인해 주세요.",
                "오늘은 후속 공식 발표와 가격 반응이 같은 방향으로 이어지는지 확인해 주세요.",
            ]
        else:
            three_line_summary = _strict_three_line_summary([])

        action_source_items: List[Dict[str, Any]] = []
        if summary_seed_items:
            action_source_items = [dict(summary_seed_items[0])]
        else:
            action_source_items = [
                dict(entry.get("item"))
                for entry in strict_entries[:2]
                if isinstance(entry.get("item"), dict)
            ]
        action_source_event_ids = _collect_news_event_ids(action_source_items)
        actions = _strict_actions(action_source_items or core_selected or selected)
        final_rendered_event_ids = _collect_news_event_ids(
            [entry.get("item") for entry in strict_entries if isinstance(entry.get("item"), dict)]
        )
        structured_event_ids = _collect_news_event_ids(core_selected + [entry.get("item") for entry in strict_entries if isinstance(entry.get("item"), dict)])

        text_blocks = []
        text_blocks.append("## 오늘 3줄 요약")
        text_blocks.extend([f"{idx}) {line}" for idx, line in enumerate(three_line_summary, start=1)])
        display_count = max(1, min(4, len(strict_formatted)))
        text_blocks.append(f"## 핵심 뉴스 {display_count}건" if strict_core_rows else f"## 관찰 뉴스 {display_count}건")
        if strict_core_rows:
            text_blocks.append("### 핵심")
            text_blocks.append("\n\n".join(strict_core_rows))
        if strict_watch_rows:
            text_blocks.append("### 추가 관찰" if strict_core_rows else "### 관찰")
            text_blocks.append("\n\n".join(strict_watch_rows))
        text_blocks.append("## 오늘 액션 3개")
        text_blocks.extend([f"{idx}) {line}" for idx, line in enumerate(actions, start=1)])
    else:
        three_line_candidates = _brief_unique_lines(
            [
                _overview_flow_line(core_selected or selected),
                *[str(item.get("why_important") or "").strip() for item in display_rows[:2]],
                *[str(item.get("conclusion") or "").strip() for item in display_rows[:2]],
            ],
            max_items=6,
            threshold=0.8,
        )
        three_line_summary = [line for line in three_line_candidates if str(line).strip()][:3]
        while len(three_line_summary) < 3:
            fallback_lines = [
                "오늘은 단일 기사보다 후속 발표와 시장 반응의 연속성을 먼저 보는 날입니다.",
                "근거 강도가 낮은 기사는 즉시 매수보다 관찰로 분류하는 편이 안전합니다.",
                "유가·환율·금리 같은 공통 변수의 방향이 같게 움직이는지 먼저 확인해 주세요.",
            ]
            three_line_summary.append(fallback_lines[len(three_line_summary)])

        text_blocks = []
        text_blocks.append("## 오늘 3줄 요약")
        text_blocks.extend([f"{idx}. {line}" for idx, line in enumerate(three_line_summary, start=1)])
        if overview_text:
            text_blocks.append(overview_text)
        text_blocks.append("## 핵심 뉴스 4건")
        text_blocks.append("\n\n".join(formatted))
        text_blocks.append("## 오늘 액션 3개")
        actions = [
            "유가·원달러·국채금리 방향을 먼저 확인하고 추격 매수는 보류합니다.",
            "근거가 약한 기사(evidence 1)는 관찰 리스트로만 관리합니다.",
            "핵심 뉴스의 후속 공식 발표/정정 여부를 재확인하고 판단합니다.",
        ]
        text_blocks.extend([f"{idx}. {line}" for idx, line in enumerate(actions, start=1)])
        summary_anchor = (core_selected or selected or [{}])[0]
        if isinstance(summary_anchor, dict):
            top_summary_anchor_event_id = _ensure_news_card_event_id(summary_anchor)
        action_source_event_ids = _collect_news_event_ids(core_selected or selected)
        final_rendered_event_ids = _collect_news_event_ids(display_rows)
        structured_event_ids = _collect_news_event_ids(core_selected or selected)
    return_items: List[Dict[str, Any]] = [dict(item) for item in core_selected if isinstance(item, dict)]
    if not return_items:
        for row in display_rows:
            if not isinstance(row, dict):
                continue
            head = str(row.get("headline") or "").strip()
            if not head:
                continue
            fallback_item = dict(row)
            if not str(fallback_item.get("selection_bucket") or "").strip():
                fallback_item["selection_bucket"] = "watch"
            if not str(fallback_item.get("idea_status") or "").strip():
                fallback_item["idea_status"] = "watch"
            _ensure_news_card_event_id(fallback_item)
            return_items.append(fallback_item)
            if len(return_items) >= 2:
                break
    for item in return_items:
        _ensure_news_card_event_id(item)
    if enforce_binding_contract and selected_event_id_set:
        scoped_return_items: List[Dict[str, Any]] = []
        for item in return_items:
            event_id = str(item.get("event_id") or "").strip()
            if event_id in selected_event_id_set:
                scoped_return_items.append(item)
            else:
                binding_mismatch_count += 1
        if scoped_return_items:
            return_items = scoped_return_items
    if not structured_event_ids:
        structured_event_ids = _collect_news_event_ids(return_items)
    if not final_rendered_event_ids:
        final_rendered_event_ids = _collect_news_event_ids(display_rows)
    if not top_summary_anchor_event_id and final_rendered_event_ids:
        top_summary_anchor_event_id = final_rendered_event_ids[0]
    if not action_source_event_ids:
        action_source_event_ids = _collect_news_event_ids(return_items)
    validated_core_count = len(strict_core_rows)
    if validated_core_count <= 0:
        validated_core_count = sum(
            1
            for item in return_items
            if isinstance(item, dict)
            and str(item.get("selection_bucket") or item.get("idea_status") or "").strip().lower() in {"core", "buy"}
        )
    validated_watch_count = len(strict_watch_rows)
    if validated_watch_count <= 0:
        validated_watch_count = max(0, len(return_items) - validated_core_count)
    if validated_watch_count <= 0 and return_items and validated_core_count <= 0:
        validated_watch_count = len(return_items)
    slot_reference_cov = float(quality_metrics.get("causal_slot_reference_coverage", 0.0) or 0.0)
    contract_chain_ratio = float(quality_metrics.get("contract_chain_valid_ratio", 0.0) or 0.0)
    contract_typed_ratio = float(quality_metrics.get("contract_typed_sentence_ratio", 0.0) or 0.0)
    semantic_core_cards = int(semantic_core_hint if semantic_core_hint >= 0 else len(core_selected))
    binding_report = _evaluate_news_binding_invariants(
        selected_event_ids=selected_event_ids,
        structured_event_ids=structured_event_ids,
        final_rendered_event_ids=final_rendered_event_ids,
        top_summary_anchor_event_id=top_summary_anchor_event_id,
        action_source_event_ids=action_source_event_ids,
        binding_mismatch_count=binding_mismatch_count,
        entity_alignment_fail_count=entity_alignment_fail_count,
        binding_fail_reasons=binding_fail_reasons,
    )
    mode_binding_report = dict(binding_report)
    if not enforce_binding_contract:
        mode_binding_report["fail_reasons"] = []
        mode_binding_report["invariant_failed"] = 0
        mode_binding_report["binding_mismatch_count"] = 0
        mode_binding_report["entity_alignment_fail_count"] = 0
    mode_decision = _decide_news_output_mode(
        semantic_core_cards=semantic_core_cards,
        validated_core_count=validated_core_count,
        validated_watch_count=validated_watch_count,
        slot_reference_coverage=slot_reference_cov,
        contract_chain_valid_ratio=contract_chain_ratio,
        contract_typed_sentence_ratio=contract_typed_ratio,
        binding_report=mode_binding_report,
        enforce_hard_contract=enforce_binding_contract,
    )
    output_mode = str(mode_decision.get("output_mode") or "degraded").strip().lower()

    watch_blocked_phrase_map = {
        "시장 연결 축": "시장 반응 포인트",
        "정책 수위": "정책 강도",
        "체감도 반영": "실제 영향 반영",
        "거시 민감 업종 심리": "관련 업종 반응",
        "자금 흐름 차별화": "업종별 반응 차이",
        "방향 신뢰도": "흐름 일치 여부",
    }
    watch_blocked_phrases = set(watch_blocked_phrase_map.keys())

    def _watch_plain_slot(slot: str, line: str, *, headline: str, item: Dict[str, Any]) -> str:
        txt = _clean_display_sentence(str(line or "").strip(), headline=headline)
        txt = re.sub(r"^(관찰 신호|관찰 이유|승격 조건)\s*:\s*", "", txt)
        txt = re.sub(r"\(\s*관찰\s*\)", "", txt)
        txt = re.sub(r"\s+", " ", txt).strip(" .")
        if slot == "why" and ("원인:" in txt and "경로:" in txt and "영향:" in txt):
            cause_match = re.search(r"원인:\s*(.*?)\s*경로:", txt)
            path_match = re.search(r"경로:\s*(.*?)\s*영향:", txt)
            impact_match = re.search(r"영향:\s*(.*)$", txt)
            cause_raw = str(cause_match.group(1) if cause_match else "").strip()
            path_raw = str(path_match.group(1) if path_match else "").strip()
            impact_raw = str(impact_match.group(1) if impact_match else "").strip()
            cause, path, impact = _compact_generalized_causal_for_display(
                cause=cause_raw,
                path=path_raw,
                impact=impact_raw,
            )
            if impact:
                txt = f"{impact}가 실제로 나타나는지가 중요합니다."
            elif path:
                txt = f"{path}가 실제로 이어지는지가 중요합니다."
            elif cause:
                txt = f"{cause}가 시장 반응에 영향을 줄 수 있습니다."
        for bad, good in watch_blocked_phrase_map.items():
            txt = txt.replace(bad, good)
        if any(term in txt for term in watch_blocked_phrases):
            if slot == "fact":
                txt = _strict_slot_fallback_line("fact", headline=headline, item=item)
            elif slot == "why":
                txt = "후속 발표 내용이 실제 지표로 이어지는지 확인이 필요합니다."
            else:
                txt = _strict_slot_fallback_line("checkpoint", headline=headline, item=item)
        limit = 96 if slot != "check" else 110
        return _brief_trim_line(_postfix_korean_grammar(txt), limit)

    def _watch_mode_item_lines(entry: Dict[str, Any], idx: int) -> str:
        row_entry = entry if isinstance(entry, dict) else {}
        row_item = row_entry.get("item") if isinstance(row_entry.get("item"), dict) else {}
        row_text = str(row_entry.get("row") or "")
        headline = _normalize_strict_headline(row_item.get("headline"))
        category = _normalize_strict_category(row_item.get("category"))
        fact_match = re.search(r"- 핵심 사실:\s*(.+)", row_text)
        why_match = re.search(r"- 왜 중요:\s*(.+)", row_text)
        check_match = re.search(r"- 오늘 볼 지표:\s*(.+)", row_text)
        fact_seed = str(fact_match.group(1) if fact_match else "").strip()
        fact_src = fact_seed or (
            row_item.get("what_happened")
            or " ".join([str(x) for x in (row_item.get("facts") or []) if str(x).strip()])
            or row_item.get("summary")
        )
        why_seed = str(why_match.group(1) if why_match else "").strip()
        why_src = why_seed or row_item.get("why_important") or row_item.get("market_impact")
        check_seed = str(check_match.group(1) if check_match else "").strip()
        check_src = check_seed or row_item.get("checkpoint")
        fact_line = _watch_plain_slot(
            "fact",
            fact_src if fact_seed else _normalize_strict_template_slot("fact", fact_src, headline=headline, context=row_item),
            headline=headline,
            item=row_item,
        )
        why_line = _watch_plain_slot(
            "why",
            why_src if why_seed else _normalize_strict_template_slot("why_important", why_src, headline=headline, context=row_item),
            headline=headline,
            item=row_item,
        )
        check_line = _watch_plain_slot(
            "check",
            check_src if check_seed else _normalize_strict_template_slot("checkpoint", check_src, headline=headline, context=row_item),
            headline=headline,
            item=row_item,
        )
        return "\n".join(
            [
                f"{idx}) [{category}] {headline}",
                f"- 무슨 일이 있었는지: {fact_line}",
                f"- 왜 시장에 연결될 수 있는지: {why_line}",
                f"- 무엇을 확인해야 하는지: {check_line}",
            ]
        )

    if output_mode in {"watch_only", "degraded", "fail_closed"}:
        mode_entries = [entry for entry in strict_entries if isinstance(entry, dict) and isinstance(entry.get("item"), dict)]
        mode_items = [entry.get("item") for entry in mode_entries]
        if not mode_items:
            mode_entries = []
            mode_items = [item for item in return_items if isinstance(item, dict)]
        if not mode_entries and mode_items:
            mode_entries = [{"item": item, "row": ""} for item in mode_items if isinstance(item, dict)]
        mode_entries = mode_entries[:2]
        mode_items = mode_items[:2]
        text_blocks = []
        if output_mode == "watch_only":
            top_headline = _brief_trim_line(str((mode_items[0] if mode_items else {}).get("headline") or "").strip(), 72)
            text_blocks.append("## 오늘 3줄 요약")
            text_blocks.append("1) 오늘은 강한 핵심 뉴스보다 관찰 이슈를 먼저 보셔야 하는 날입니다.")
            text_blocks.append(f"2) 첫 관찰 이슈는 {top_headline} 입니다." if top_headline else "2) 첫 관찰 이슈의 후속 공시·지표를 먼저 확인해 주세요.")
            text_blocks.append("3) 오늘은 공식 발표와 가격 반응이 같은 방향으로 이어지는지 확인해 주세요.")
            text_blocks.append(f"## 관찰 뉴스 {max(1, len(mode_items))}건")
            text_blocks.append("### 관찰")
            text_blocks.append("\n\n".join([_watch_mode_item_lines(entry, idx) for idx, entry in enumerate(mode_entries, start=1)]))
            text_blocks.append("## 오늘 액션 3개")
            if not actions:
                actions = _strict_actions(mode_items or return_items or selected)
            text_blocks.extend([f"{idx}) {line}" for idx, line in enumerate(actions[:3], start=1)])
        elif output_mode == "degraded":
            text_blocks.append("## 제한 브리핑")
            text_blocks.append("오늘은 구조 검증이 충분하지 않아 검증 통과 카드만 제한적으로 제공합니다.")
            text_blocks.append(f"## 관찰 뉴스 {max(1, len(mode_items))}건")
            text_blocks.append("\n".join([f"{idx}) {str(item.get('headline') or '').strip()}" for idx, item in enumerate(mode_items, start=1) if str(item.get('headline') or '').strip()]))
            text_blocks.append("## 오늘 액션")
            if not actions:
                actions = _strict_actions(mode_items or return_items or selected)
            text_blocks.extend([f"{idx}) {line}" for idx, line in enumerate(actions[:2], start=1)])
        else:
            text_blocks.append("## 자동 브리핑 제한")
            text_blocks.append("오늘은 구조화 검증 실패로 핵심 브리핑을 제한합니다.")
            text_blocks.append("## 검증 통과 헤드라인")
            text_blocks.extend(
                [
                    f"{idx}) {str(item.get('headline') or '').strip()}"
                    for idx, item in enumerate(mode_items[:2], start=1)
                    if str(item.get("headline") or "").strip()
                ]
            )
            text_blocks.append("## 최소 액션")
            if not actions:
                actions = _strict_actions(mode_items or return_items or selected)
            text_blocks.extend([f"{idx}) {line}" for idx, line in enumerate(actions[:2], start=1)])

    quality_metrics["binding_mismatch_count"] = int(binding_mismatch_count)
    quality_metrics["entity_alignment_fail_count"] = int(entity_alignment_fail_count)
    quality_metrics["selected_event_ids"] = [str(x) for x in selected_event_ids]
    quality_metrics["structured_event_ids"] = [str(x) for x in structured_event_ids]
    quality_metrics["final_rendered_event_ids"] = [str(x) for x in final_rendered_event_ids]
    quality_metrics["top_summary_anchor_event_id"] = str(top_summary_anchor_event_id or "")
    quality_metrics["action_source_event_ids"] = [str(x) for x in action_source_event_ids]
    quality_metrics["binding_fail_reasons"] = [str(x) for x in binding_fail_reasons]
    quality_metrics["binding_gate_failed"] = 1 if (
        enforce_binding_contract and (binding_mismatch_count > 0 or entity_alignment_fail_count > 0 or bool(binding_fail_reasons))
    ) else 0
    quality_metrics["output_mode"] = output_mode
    quality_metrics["validated_core_count"] = int(validated_core_count)
    quality_metrics["validated_watch_count"] = int(validated_watch_count)
    quality_metrics["operator_leak_rate"] = float(quality_metrics.get("operator_leak_ratio", 0.0) or 0.0)
    quality_metrics["path_specificity_rate"] = round(
        float(
            max(
                float(quality_metrics.get("contract_chain_valid_ratio", 0.0) or 0.0),
                float(quality_metrics.get("why_focus_format_ratio", 0.0) or 0.0),
            )
        ),
        3,
    )
    quality_metrics["summary_anchor_alignment"] = 1.0 if int(binding_report.get("summary_anchor_match", 0) or 0) == 1 else 0.0
    binding_report["output_mode"] = output_mode
    binding_report["validated_core_count"] = int(validated_core_count)
    binding_report["validated_watch_count"] = int(validated_watch_count)
    binding_report["slot_reference_coverage"] = round(float(slot_reference_cov), 3)
    binding_report["contract_chain_valid_ratio"] = round(float(contract_chain_ratio), 3)
    binding_report["contract_typed_sentence_ratio"] = round(float(contract_typed_ratio), 3)
    binding_report["mode_reasons"] = [str(x) for x in (mode_decision.get("reasons") or []) if str(x).strip()]
    return {
        "text": "\n\n".join([block for block in text_blocks if block]).strip(),
        "items": return_items,
        "supplement_items": watch_selected,
        "quality_metrics": quality_metrics,
        "overview": {"text": overview_text},
        "binding_report": binding_report,
    }


def _build_compact_news_summary(
    *,
    today_kst: str,
    final_cards: List[Dict[str, Any]],
    covered_categories: List[str],
    covered_themes: List[str],
    missing_categories: List[str],
    shadow_report: Optional[Dict[str, Any]] = None,
) -> str:
    payload = _build_structured_news_summary_payload(
        today_kst=today_kst,
        final_cards=final_cards,
        covered_categories=covered_categories,
        covered_themes=covered_themes,
        missing_categories=missing_categories,
        shadow_report=shadow_report,
    )
    return str(payload.get("text") or "표시 가능한 핵심 뉴스가 없습니다. 잠시 후 다시 시도해 주세요.")


async def run_news_brief(command: str, pinned: str, focus: str) -> Dict[str, Any]:
    from tools.news_harvester import NewsHarvester

    req_t0 = time.perf_counter()
    run_id = hex(int(time.time() * 1000))[2:]

    def _elapsed_ms() -> int:
        return int((time.perf_counter() - req_t0) * 1000)

    def _remaining_budget_ms() -> int:
        return max(0, int(POLYMATH_NEWS_BRIEF_SOFT_DEADLINE_MS) - _elapsed_ms())

    def _trace(stage: str, **meta: Any) -> None:
        _news_brief_trace_emit(run_id=run_id, stage=stage, elapsed_ms=_elapsed_ms(), **meta)

    def _important_headlines_from_cards(cards: Any, limit: int = 4) -> List[str]:
        out: List[str] = []
        for card in (cards if isinstance(cards, list) else []):
            if not isinstance(card, dict):
                continue
            head = str(card.get("headline") or "").strip()
            if not head or _is_low_quality_title(head):
                continue
            if head in out:
                continue
            out.append(head)
            if len(out) >= max(1, int(limit)):
                break
        return out

    def _record_style_gate_stage_counts(
        stage_counts_obj: Dict[str, Any],
        *,
        enabled: bool,
        report: Optional[Dict[str, Any]] = None,
    ) -> None:
        stage_counts_obj["style_gate_enabled"] = 1 if enabled else 0
        if not enabled or not isinstance(report, dict):
            stage_counts_obj["style_gate_ok"] = 0
            stage_counts_obj["style_gate_fallback_applied"] = 0
            stage_counts_obj["style_gate_missing_sections"] = 0
            stage_counts_obj["style_gate_banned_hits"] = 0
            stage_counts_obj["style_gate_missing_important"] = 0
            return
        primary = report.get("primary") if isinstance(report.get("primary"), dict) else {}
        stage_counts_obj["style_gate_ok"] = 1 if bool(report.get("ok")) else 0
        stage_counts_obj["style_gate_fallback_applied"] = 1 if bool(report.get("fallback_applied")) else 0
        stage_counts_obj["style_gate_missing_sections"] = len(primary.get("missing_sections") or [])
        stage_counts_obj["style_gate_banned_hits"] = len(primary.get("banned_hits") or [])
        stage_counts_obj["style_gate_missing_important"] = len(primary.get("missing_important_headlines") or [])

    today_kst = _today_kst_str()
    queries = _compact_news_brief_queries(command, _build_default_news_queries(command))
    brief_search_boost = os.getenv("POLYMATH_NEWS_BRIEF_USE_SEARCH_BOOST", "0") == "1"
    brief_automl_enabled = os.getenv("POLYMATH_AUTOML_NEWS_BRIEF_ENABLE", "0") == "1"
    brief_per_query = max(4, _env_int("POLYMATH_NEWS_BRIEF_PER_QUERY", 10))
    brief_target_items = max(24, _env_int("POLYMATH_NEWS_BRIEF_TARGET_ITEMS", 90))
    brief_harvest_timeout_ms = max(5000, _env_int("POLYMATH_NEWS_BRIEF_HARVEST_TIMEOUT_MS", 45000))
    cache_key = _news_brief_result_cache_key(today_kst=today_kst, command=command, focus=focus, queries=queries)
    _trace(
        "start",
        query_count=len(queries),
        per_query=brief_per_query,
        target_item_count=brief_target_items,
        soft_deadline_ms=POLYMATH_NEWS_BRIEF_SOFT_DEADLINE_MS,
    )

    def _cache_and_return(payload: Dict[str, Any]) -> Dict[str, Any]:
        digest = payload.get("news_digest") if isinstance(payload.get("news_digest"), dict) else {}
        stats = digest.get("stats") if isinstance(digest.get("stats"), dict) else {}
        stage_counts = stats.get("stage_counts") if isinstance(stats.get("stage_counts"), dict) else {}
        quality_metrics = stats.get("quality_metrics") if isinstance(stats.get("quality_metrics"), dict) else {}
        if int(stage_counts.get("__shadow_logged", 0) or 0) != 1:
            shadow_row = {
                "ts": datetime.now(timezone.utc).isoformat(),
                "run_id": str(run_id),
                "date_kst": str(today_kst),
                "cache_hit": int(stage_counts.get("result_cache_hit", 0) or 0),
                "final_cards": int(stage_counts.get("final_cards", 0) or 0),
                "no_cards_run": 1 if int(stage_counts.get("final_cards", 0) or 0) <= 0 else 0,
                "causal_mismatch_ratio": float(stage_counts.get("causal_mismatch_ratio", 0.0) or 0.0),
                "macro_overinjection_ratio": float(stage_counts.get("macro_overinjection_ratio", 0.0) or 0.0),
                "slot_reference_coverage": float(stage_counts.get("slot_reference_coverage", 0.0) or 0.0),
                "route_low_confidence_ratio": float(stage_counts.get("route_low_confidence_ratio", 0.0) or 0.0),
                "contract_chain_valid_ratio": float(stage_counts.get("contract_chain_valid_ratio", 1.0) or 0.0),
                "contract_typed_sentence_ratio": float(stage_counts.get("contract_typed_sentence_ratio", 1.0) or 0.0),
                "contract_low_confidence_ratio": float(stage_counts.get("contract_low_confidence_ratio", 0.0) or 0.0),
                "core_downgraded_to_watch_count": int(stage_counts.get("core_downgraded_to_watch_count", 0) or 0),
                "core_anchor_kept_count": int(stage_counts.get("core_anchor_kept_count", 0) or 0),
                "core_downgrade_slot_cov_cutoff_effective": float(
                    stage_counts.get("core_downgrade_slot_cov_cutoff_effective", 0.0) or 0.0
                ),
                "core_downgrade_score_cutoff_effective": float(
                    stage_counts.get("core_downgrade_score_cutoff_effective", 0.0) or 0.0
                ),
                "core_downgrade_autotune_applied": int(stage_counts.get("core_downgrade_autotune_applied", 0) or 0),
                "core_downgrade_autotune_source": str(stage_counts.get("core_downgrade_autotune_source") or "base"),
                "shadow_cutover_ready": int(stage_counts.get("shadow_cutover_ready", 0) or 0),
                "causal_gate_profile": str(
                    stage_counts.get("causal_gate_dynamic_profile")
                    or quality_metrics.get("causal_gate_dynamic_profile")
                    or quality_metrics.get("causal_gate_active_profile")
                    or "base"
                ),
            }
            _news_brief_log_shadow_metric(shadow_row)
            shadow_report = _news_brief_shadow_aggregate(window=POLYMATH_NEWS_BRIEF_SHADOW_AGG_WINDOW)
            _news_brief_write_shadow_report(shadow_report)
            stage_counts["causal_gate_dynamic_profile"] = str(shadow_row.get("causal_gate_profile") or "base")
            stage_counts["shadow_window_sample_count"] = int(shadow_report.get("sample_count", 0) or 0)
            stage_counts["shadow_window_ready_ratio"] = float(shadow_report.get("ready_ratio", 0.0) or 0.0)
            stage_counts["shadow_window_ready"] = int(shadow_report.get("window_ready", 0) or 0)
            stage_counts["shadow_window_warmup_ready"] = int(shadow_report.get("warmup_ready", 0) or 0)
            stage_counts["shadow_window_failures"] = (
                shadow_report.get("window_failures") if isinstance(shadow_report.get("window_failures"), list) else []
            )
            stage_counts["__shadow_logged"] = 1
            if isinstance(quality_metrics, dict):
                quality_metrics["causal_gate_dynamic_profile"] = str(shadow_row.get("causal_gate_profile") or "base")
                quality_metrics["shadow_window_sample_count"] = int(shadow_report.get("sample_count", 0) or 0)
                quality_metrics["shadow_window_ready_ratio"] = float(shadow_report.get("ready_ratio", 0.0) or 0.0)
                quality_metrics["shadow_window_ready"] = int(shadow_report.get("window_ready", 0) or 0)
                quality_metrics["shadow_window_warmup_ready"] = int(shadow_report.get("warmup_ready", 0) or 0)
                quality_metrics["shadow_window_failures"] = (
                    shadow_report.get("window_failures")
                    if isinstance(shadow_report.get("window_failures"), list)
                    else []
                )
                stats["quality_metrics"] = quality_metrics
            stats["stage_counts"] = stage_counts
            digest["stats"] = stats
            if isinstance(payload, dict):
                payload["news_digest"] = digest
                payload["news_digest_v2"] = _build_news_digest_v2(digest)
        _trace(
            "return",
            final_cards=int(stage_counts.get("final_cards") or 0),
            cache_hit=int(stage_counts.get("result_cache_hit") or 0),
            remaining_ms=_remaining_budget_ms(),
        )
        if POLYMATH_NEWS_BRIEF_RESULT_CACHE and isinstance(payload, dict):
            _cache_prune(
                _NEWS_BRIEF_RESULT_CACHE,
                POLYMATH_NEWS_BRIEF_RESULT_CACHE_MAX,
                POLYMATH_NEWS_BRIEF_RESULT_CACHE_TTL_SEC,
            )
            _NEWS_BRIEF_RESULT_CACHE[cache_key] = {"ts": time.time(), "payload": deepcopy(payload)}
        return payload

    if POLYMATH_NEWS_BRIEF_RESULT_CACHE:
        _cache_prune(
            _NEWS_BRIEF_RESULT_CACHE,
            POLYMATH_NEWS_BRIEF_RESULT_CACHE_MAX,
            POLYMATH_NEWS_BRIEF_RESULT_CACHE_TTL_SEC,
        )
        row = _NEWS_BRIEF_RESULT_CACHE.get(cache_key) or {}
        cached_payload = deepcopy(row.get("payload") or {}) if isinstance(row.get("payload"), dict) else {}
        if cached_payload:
            digest = cached_payload.get("news_digest") if isinstance(cached_payload.get("news_digest"), dict) else {}
            stats = digest.get("stats") if isinstance(digest.get("stats"), dict) else {}
            stage_counts = stats.get("stage_counts") if isinstance(stats.get("stage_counts"), dict) else {}
            stage_counts["result_cache_hit"] = 1
            stage_counts["result_cache_ttl_sec"] = int(POLYMATH_NEWS_BRIEF_RESULT_CACHE_TTL_SEC)
            stats["stage_counts"] = stage_counts
            digest["stats"] = stats
            cached_payload["news_digest"] = digest
            cached_payload["news_digest_v2"] = _build_news_digest_v2(digest)
            harvest_report = cached_payload.get("harvest_report")
            if isinstance(harvest_report, dict):
                harvest_report["cached"] = True
            else:
                cached_payload["harvest_report"] = {"ok": True, "cached": True, "source": "news_brief_result_cache"}
            cached_summary = str(cached_payload.get("summary") or "").strip()
            if cached_summary:
                cached_fallback = _korean_summary_fallback_from_news_digest(digest)
                rewritten_cached_summary, rewritten_flag, fallback_used = await _ensure_korean_news_summary_strict(
                    cached_summary,
                    fallback_text=cached_fallback,
                )
                cached_payload["summary"] = rewritten_cached_summary
                stage_counts["summary_korean_rewrite"] = 1 if rewritten_flag else 0
                stage_counts["summary_korean_forced_fallback"] = 1 if fallback_used else 0
                style_gate_report: Dict[str, Any] = {}
                if POLYMATH_NEWS_BRIEF_STYLE_GATE_ENABLE:
                    important_cached_heads = _important_headlines_from_cards(
                        digest.get("structured_items") if isinstance(digest.get("structured_items"), list) else digest.get("cards")
                    )
                    styled_cached_summary, style_gate_report = _enforce_news_brief_style_gate(
                        rewritten_cached_summary,
                        fallback_text=cached_fallback,
                        important_headlines=important_cached_heads,
                        contract_path=POLYMATH_NEWS_BRIEF_STYLE_CONTRACT_PATH or None,
                        require_important=POLYMATH_NEWS_BRIEF_STYLE_GATE_REQUIRE_IMPORTANT,
                    )
                    cached_payload["summary"] = styled_cached_summary
                    cached_payload["summary_style_gate_report"] = style_gate_report
                _record_style_gate_stage_counts(
                    stage_counts,
                    enabled=POLYMATH_NEWS_BRIEF_STYLE_GATE_ENABLE,
                    report=style_gate_report if POLYMATH_NEWS_BRIEF_STYLE_GATE_ENABLE else None,
                )
                stats["style_gate"] = style_gate_report
            else:
                stage_counts["summary_korean_rewrite"] = 0
                stage_counts["summary_korean_forced_fallback"] = 0
                _record_style_gate_stage_counts(stage_counts, enabled=POLYMATH_NEWS_BRIEF_STYLE_GATE_ENABLE, report=None)
                stats["style_gate"] = {}
            stats["stage_counts"] = stage_counts
            digest["stats"] = stats
            cached_payload["news_digest"] = digest
            cached_payload["news_digest_v2"] = _build_news_digest_v2(digest)
            _trace("cache_hit", ttl_sec=int(POLYMATH_NEWS_BRIEF_RESULT_CACHE_TTL_SEC))
            return cached_payload

    harvester = NewsHarvester(
        queries=queries,
        per_query=brief_per_query,
        use_search_boost=brief_search_boost,
        use_broad_boost=False,
        use_public_rss=True,
        target_item_count=brief_target_items,
    )
    # 뉴스 브리핑에서는 투자 focus 키워드 주입을 금지해 범용 뉴스 품질을 유지
    harvest_timed_out = False
    harvest_error = ""
    try:
        report = await asyncio.wait_for(
            asyncio.to_thread(harvester.harvest, keywords=None),
            timeout=float(brief_harvest_timeout_ms) / 1000.0,
        )
    except asyncio.TimeoutError:
        harvest_timed_out = True
        report = {}
        harvest_error = f"news_harvest_timeout_{brief_harvest_timeout_ms}ms"
        try:
            harvester.news = []
        except Exception:
            pass
    except Exception as e:
        report = {}
        harvest_error = str(e)
        try:
            harvester.news = []
        except Exception:
            pass
    news_items = harvester.news or []
    stage_counts: Dict[str, Any] = {"raw_collected": len(news_items)}
    stage_counts["query_count"] = len(queries)
    stage_counts["per_query"] = brief_per_query
    stage_counts["target_item_count"] = brief_target_items
    stage_counts["harvest_timeout_ms"] = brief_harvest_timeout_ms
    stage_counts["harvest_timed_out"] = 1 if harvest_timed_out else 0
    stage_counts["harvest_error"] = 1 if harvest_error else 0
    stage_counts["harvest_ms"] = int(report.get("harvest_ms") or 0)
    stage_counts["automl_enabled"] = 1 if brief_automl_enabled else 0
    stage_counts["result_cache_hit"] = 0
    stage_counts["result_cache_ttl_sec"] = int(POLYMATH_NEWS_BRIEF_RESULT_CACHE_TTL_SEC)
    stage_counts["soft_deadline_ms"] = int(POLYMATH_NEWS_BRIEF_SOFT_DEADLINE_MS)
    stage_counts["soft_deadline_hit"] = 0
    stage_counts["localize_skipped_deadline"] = 0
    stage_counts["polish_skipped_deadline"] = 0
    stage_counts["style_gate_enabled"] = 1 if POLYMATH_NEWS_BRIEF_STYLE_GATE_ENABLE else 0
    stage_counts["style_gate_ok"] = 0
    stage_counts["style_gate_fallback_applied"] = 0
    stage_counts["style_gate_missing_sections"] = 0
    stage_counts["style_gate_banned_hits"] = 0
    stage_counts["style_gate_missing_important"] = 0
    _trace(
        "harvest_done",
        raw_collected=len(news_items),
        harvest_ms=int(report.get("harvest_ms") or 0),
        timed_out=1 if harvest_timed_out else 0,
        remaining_ms=_remaining_budget_ms(),
    )

    normalized_items: List[Dict[str, Any]] = []
    seen_title_keys = set()
    seen_urls = set()
    drop_counts = {"no_title": 0, "low_quality": 0, "duplicate": 0, "undated": 0, "irrelevant": 0}

    for n in news_items:
        title = _sanitize_title_text((n.get("title") or "").strip())
        if not title:
            drop_counts["no_title"] += 1
            continue
        if _is_low_quality_title(title):
            drop_counts["low_quality"] += 1
            continue
        u = (n.get("url") or "").strip()
        if u and u in seen_urls:
            drop_counts["duplicate"] += 1
            continue
        tkey = _normalize_title_key(title)
        if tkey in seen_title_keys:
            drop_counts["duplicate"] += 1
            continue
        seen_title_keys.add(tkey)
        if u:
            seen_urls.add(u)

        summary_clean = _sanitize_summary_text((n.get("summary") or "").strip(), title=title)
        outlet = _extract_outlet({**n, "title": title})
        pub_raw = (n.get("published") or n.get("published_at") or "").strip()
        pub_kst_date = _parse_published_to_kst_date(pub_raw)
        if not pub_kst_date:
            drop_counts["undated"] += 1
        region = _classify_region({"title": title, "query": n.get("query", ""), "outlet": outlet})
        topic = _infer_topic(title, str(n.get("query", "")))
        category = _infer_category(title=title, query=str(n.get("query", "")), topic=topic, region=region)
        theme_tags = _extract_theme_tags(f"{title} {summary_clean} {n.get('query','')}")
        general_relevance = _general_news_relevance_score(
            title=title,
            summary=f"{summary_clean} {n.get('query', '')}",
            topic=topic,
            category=category,
            outlet=outlet,
            theme_tags=theme_tags,
        )
        if _is_general_news_noise_story(
            title=title,
            summary=f"{summary_clean} {n.get('query', '')}",
            topic=topic,
            category=category,
            outlet=outlet,
            theme_tags=theme_tags,
        ):
            drop_counts["irrelevant"] += 1
            continue

        normalized_items.append(
            {
                "title": title,
                "url": u,
                "source": (n.get("source") or n.get("query") or "news").strip(),
                "outlet": outlet,
                "published": pub_raw,
                "published_kst_date": pub_kst_date,
                "query": (n.get("query") or "").strip(),
                "summary": summary_clean,
                "region": region,
                "topic": topic,
                "category": category,
                "trusted": _is_trusted_outlet(outlet),
                "theme_tags": theme_tags,
                "general_relevance": general_relevance,
            }
        )

    stage_counts["normalized"] = len(normalized_items)
    stage_counts["drop_no_title"] = drop_counts["no_title"]
    stage_counts["drop_low_quality"] = drop_counts["low_quality"]
    stage_counts["drop_duplicate"] = drop_counts["duplicate"]
    stage_counts["drop_undated"] = drop_counts["undated"]
    stage_counts["drop_irrelevant"] = drop_counts["irrelevant"]

    today_items = [it for it in normalized_items if it.get("published_kst_date") == today_kst]
    stage_counts["today_filtered"] = len(today_items)
    # Primary policy: KST 당일 기사만 사용.
    # Soft fallback: 날짜 파싱 실패 기사 중 제목/질의에 '오늘' 단서가 있으면 보조 후보로 포함.
    soft_today_items = [
        it
        for it in normalized_items
        if not it.get("published_kst_date")
        and ("오늘" in str(it.get("title", "")) or "today" in str(it.get("title", "")).lower() or "오늘" in str(it.get("query", "")))
    ]
    stage_counts["soft_today"] = len(soft_today_items)

    candidate_items = list(today_items)
    candidate_title_keys = {
        _normalize_title_key(str(it.get("title", "")))
        for it in candidate_items
        if str(it.get("title", "")).strip()
    }
    for it in soft_today_items:
        k = _normalize_title_key(str(it.get("title", "")))
        if k and k not in candidate_title_keys:
            candidate_items.append(it)
            candidate_title_keys.add(k)
    today_axes = {
        _normalized_item_story_axis(it)
        for it in candidate_items
        if str(it.get("title", "")).strip()
    }
    yesterday_kst = (_now_kst() - timedelta(days=1)).strftime("%Y-%m-%d")
    carryover_ranked: List[Tuple[int, Dict[str, Any]]] = []
    for it in normalized_items:
        if it.get("published_kst_date") != yesterday_kst:
            continue
        axis = _normalized_item_story_axis(it)
        axis_priority = _carryover_axis_priority(axis)
        if axis_priority <= 0:
            continue
        if axis in today_axes and axis != "general":
            continue
        general_relevance = int(it.get("general_relevance", 0) or 0)
        trusted_bonus = 2 if bool(it.get("trusted")) else 0
        if general_relevance < 3 and not trusted_bonus:
            continue
        carryover_ranked.append((axis_priority + general_relevance + trusted_bonus, it))
    carryover_ranked.sort(
        key=lambda pair: (
            pair[0],
            int(pair[1].get("general_relevance", 0) or 0),
            1 if pair[1].get("trusted") else 0,
        ),
        reverse=True,
    )
    stage_counts["carryover_candidates"] = len(carryover_ranked)
    for _, it in carryover_ranked[:4]:
        k = _normalize_title_key(str(it.get("title", "")))
        if not k:
            continue
        if k in candidate_title_keys:
            continue
        candidate_items.append(it)
        candidate_title_keys.add(k)
    stage_counts["candidate_pool"] = len(candidate_items)

    if not candidate_items:
        if harvest_timed_out:
            msg = (
                f"뉴스 수집이 제한 시간({int(brief_harvest_timeout_ms/1000)}초)을 초과해 이번 실행은 보수 모드로 종료했습니다. "
                f"(기준일 {today_kst}, KST)"
            )
        elif harvest_error:
            msg = f"뉴스 수집 중 오류가 발생해 표시 가능한 후보 기사가 없습니다. (기준일 {today_kst}, KST)"
        else:
            msg = f"요청은 처리되었지만 표시 가능한 후보 기사가 없습니다. (기준일 {today_kst}, KST)"
        news_digest_obj = {"date_kst": today_kst, "cards": [], "evidence_rows": [], "stats": {"stage_counts": stage_counts}}
        return _cache_and_return({
            "summary": msg,
            "news_items": [],
            "verified_cards": [],
            "evidence_rows": [],
            "news_digest": news_digest_obj,
            "news_digest_v2": _build_news_digest_v2(news_digest_obj),
            "harvest_report": report,
        })

    grouped = _build_verified_story_groups(candidate_items)
    grouped = _merge_similar_groups(grouped, min_overlap=3)
    stage_counts["grouped"] = len(grouped)
    _trace("grouped", grouped=len(grouped), candidate_pool=len(candidate_items), remaining_ms=_remaining_budget_ms())
    if not grouped:
        msg = f"요청은 처리되었지만 이슈 그룹을 만들지 못했습니다. (기준일 {today_kst}, KST)"
        news_digest_obj = {"date_kst": today_kst, "cards": [], "evidence_rows": [], "stats": {"stage_counts": stage_counts}}
        return _cache_and_return({
            "summary": msg,
            "news_items": candidate_items[:20],
            "verified_cards": [],
            "evidence_rows": [],
            "news_digest": news_digest_obj,
            "news_digest_v2": _build_news_digest_v2(news_digest_obj),
            "harvest_report": report,
        })

    # 2nd-pass corroboration only for plausible low-confidence groups.
    corroborate_attempted = 0
    corroborate_applied = 0
    corroborate_timeouts = 0
    corroborate_budget_exhausted = 0
    corroborate_t0 = time.perf_counter()
    if POLYMATH_NEWS_CORROBORATE_MAX_GROUPS > 0:
        for g in grouped:
            if _remaining_budget_ms() <= 0:
                stage_counts["soft_deadline_hit"] = 1
                break
            if corroborate_attempted >= POLYMATH_NEWS_CORROBORATE_MAX_GROUPS:
                break
            if (time.perf_counter() - corroborate_t0) >= float(POLYMATH_NEWS_CORROBORATE_BUDGET_SEC):
                corroborate_budget_exhausted = 1
                break
            if g.get("verified"):
                continue
            base_items = g.get("items", [])
            if not base_items:
                continue
            group_axis = str(g.get("axis", "general"))
            allow_yesterday = _carryover_axis_priority(group_axis) > 0
            head = str(base_items[0].get("title", ""))
            if _is_low_quality_title(head):
                continue
            corroborate_attempted += 1
            corroborated, timed_out = await _corroborate_group_via_rss_async(headline=head, max_items=8)
            if timed_out:
                corroborate_timeouts += 1
            if not corroborated:
                continue
            base_tokens = set(_title_tokens(head))
            added_count = 0
            for c in corroborated:
                ct = str(c.get("title", ""))
                if _is_low_quality_title(ct):
                    continue
                overlap = len(base_tokens.intersection(set(_title_tokens(ct))))
                if overlap < 2:
                    continue
                c_pub = _parse_published_to_kst_date(str(c.get("published", "")))
                if c_pub not in {today_kst, yesterday_kst if allow_yesterday else None}:
                    continue
                c["published_kst_date"] = c_pub
                c["region"] = _classify_region(c)
                c["topic"] = _infer_topic(str(c.get("title", "")), str(c.get("query", "")))
                c["category"] = _infer_category(
                    title=str(c.get("title", "")),
                    query=str(c.get("query", "")),
                    topic=str(c.get("topic", "일반")),
                    region=str(c.get("region", "GLOBAL")),
                )
                c["trusted"] = _is_trusted_outlet(str(c.get("outlet", "")))
                g["items"].append(c)
                added_count += 1
            if added_count > 0:
                corroborate_applied += 1
            outs = sorted(list({str(it.get("outlet", "")).strip().lower() for it in g.get("items", []) if str(it.get("outlet", "")).strip()}))
            g["outlets"] = outs
            g["verified"] = len(outs) >= 2
            g["score"] = len(outs) * 10 + len(g.get("items", []))
    stage_counts["corroborate_max_groups"] = POLYMATH_NEWS_CORROBORATE_MAX_GROUPS
    stage_counts["corroborate_budget_sec"] = int(POLYMATH_NEWS_CORROBORATE_BUDGET_SEC)
    stage_counts["corroborate_budget_exhausted"] = int(corroborate_budget_exhausted)
    stage_counts["corroborate_attempted"] = corroborate_attempted
    stage_counts["corroborate_applied"] = corroborate_applied
    stage_counts["corroborate_timeouts"] = corroborate_timeouts
    _trace(
        "corroboration_done",
        attempted=corroborate_attempted,
        applied=corroborate_applied,
        timeouts=corroborate_timeouts,
        budget_exhausted=corroborate_budget_exhausted,
        remaining_ms=_remaining_budget_ms(),
    )

    grouped = _merge_similar_groups(grouped, min_overlap=3)
    grouped.sort(key=lambda x: x.get("score", 0), reverse=True)
    stage_counts["verified_groups"] = len([g for g in grouped if g.get("verified")])

    evidence_rows: List[Dict[str, Any]] = []
    verified_cards: List[Dict[str, Any]] = []
    filtered_irrelevant_cards = 0

    for gidx, g in enumerate(grouped, start=1):
        g_items = g.get("items", [])
        if not g_items:
            continue
        group_axis = str(g.get("axis", "general"))
        allow_yesterday = _carryover_axis_priority(group_axis) > 0
        allowed_dates = {today_kst, None}
        if allow_yesterday:
            allowed_dates.add(yesterday_kst)

        used_outlets = set()
        refs = []
        for it in g_items:
            pdate = it.get("published_kst_date")
            if pdate not in allowed_dates:
                continue
            outlet = str(it.get("outlet", "")).strip().lower()
            if not outlet or outlet in used_outlets:
                continue
            used_outlets.add(outlet)
            row = {
                "gid": gidx,
                "title": it.get("title", ""),
                "outlet": it.get("outlet", ""),
                "published": it.get("published", ""),
                "url": it.get("url", ""),
                "region": it.get("region", "GLOBAL"),
                "topic": it.get("topic", "일반"),
                "category": it.get("category", "국제"),
                "snippet": (it.get("summary") or "")[:240],
                "trusted": bool(it.get("trusted", False)),
            }
            refs.append(row)
            evidence_rows.append(row)
            if len(used_outlets) >= 3:
                break

        if not refs:
            continue

        region = refs[0].get("region", "GLOBAL")
        topic = refs[0].get("topic", "일반")
        category = refs[0].get("category", "국제")
        facts = _build_fact_points(g_items, max_points=2)
        if not facts:
            continue
        why_pack = _build_why_important(topic=topic, region=region, category=category, facts=facts)
        next_signals = why_pack.get("next_signals", [])
        next_checks = why_pack.get("next_checks", [])
        next_check_line = why_pack.get("next_check_line", "")
        trusted_outlet_count = len({str(r.get("outlet", "")).strip().lower() for r in refs if r.get("trusted")})
        evidence_count = len({str(r.get("outlet", "")).strip().lower() for r in refs if str(r.get("outlet", "")).strip()})
        headline = _clean_headline(str(refs[0]["title"]))
        what_happened = _build_what_happened(headline, facts)
        source_links = [
            {"outlet": str(r.get("outlet", "")).strip(), "url": str(r.get("url", "")).strip()}
            for r in refs
            if str(r.get("url", "")).strip()
        ]
        source_links = [x for i, x in enumerate(source_links) if x["url"] and x["outlet"] and x not in source_links[:i]][:3]
        source_line = _build_source_compact_line(refs)
        theme_tags = _extract_theme_tags(f"{headline} {' '.join(facts)} {topic} {category}")
        if _is_general_news_noise_story(
            title=headline,
            summary=" ".join(facts),
            topic=topic,
            category=category,
            outlet=" ".join([str(r.get("outlet", "")) for r in refs if r.get("outlet")]),
            theme_tags=theme_tags,
        ):
            filtered_irrelevant_cards += 1
            continue
        impact_score = _impact_score(headline, " ".join(facts), topic, category)
        raw_priority_story = ("자동차관세" in theme_tags) or any(t in PRIORITY_THEMES for t in theme_tags) or impact_score >= 65
        general_relevance = max(int(max([int(it.get("general_relevance", 0) or 0) for it in g_items] or [0])), 0)
        priority_probe = {
            "headline": headline,
            "facts": facts,
            "what_happened": what_happened,
            "topic": topic,
            "category": category,
            "theme_tags": theme_tags,
            "source_line": source_line,
            "general_relevance": general_relevance,
        }
        priority_story = bool(raw_priority_story) and not _is_blocked_news_card(priority_probe)
        if evidence_count < 2 and not (trusted_outlet_count >= 1 and (priority_story or impact_score >= 48 or general_relevance >= 4)):
            continue

        density_score = min(
            100,
            (evidence_count * 28)
            + (trusted_outlet_count * 18)
            + (len(facts) * 16)
            + (10 if topic != "일반" else 0)
            + (8 if category in {"경제", "정치", "사회", "문화/예술", "과학/기술"} else 0),
        )
        cause_confidence_score = _cause_confidence_score(
            why_pack=why_pack,
            facts=facts,
            evidence_count=evidence_count,
            trusted_outlet_count=trusted_outlet_count,
        )
        impact_reliability_score = _impact_reliability_score(
            impact_score=impact_score,
            topic=topic,
            category=category,
            evidence_count=evidence_count,
            trusted_outlet_count=trusted_outlet_count,
            priority_story=priority_story,
        )
        temp_card = {
            "headline": headline,
            "facts": facts,
            "topic": topic,
            "category": category,
            "region": region,
            "theme_tags": theme_tags,
            "why_important": why_pack.get("why", ""),
            "insight": why_pack.get("insight", ""),
            "result": why_pack.get("result", ""),
            "priority_story": priority_story,
        }
        specificity_score = _card_specificity_score(temp_card)
        generic_penalty = _card_generic_penalty(temp_card)
        final_score = min(
            100,
            int(
                (density_score * 0.42)
                + (impact_score * 0.30)
                + (cause_confidence_score * 0.14)
                + (impact_reliability_score * 0.14)
                + (specificity_score * 0.10)
                - (generic_penalty * 0.08)
                + (8 if priority_story else 0)
            ),
        )
        card = {
            "headline": headline,
            "summary": what_happened,
            "evidence_ids": [i for i, e in enumerate(evidence_rows, start=1) if e["gid"] == gidx][:3],
            "confidence": "high" if (g.get("verified") and evidence_count >= 2) else "medium",
            "region": region,
            "topic": topic,
            "category": category,
            "facts": facts,
            "density_score": density_score,
            "impact_score": impact_score,
            "cause_confidence_score": cause_confidence_score,
            "impact_reliability_score": impact_reliability_score,
            "specificity_score": specificity_score,
            "generic_penalty": generic_penalty,
            "final_score": final_score,
            "why_important": why_pack.get("why", ""),
            "insight": why_pack.get("insight", ""),
            "cause": why_pack.get("cause", ""),
            "pathway": why_pack.get("pathway", ""),
            "result": why_pack.get("result", ""),
            "next_signals": next_signals,
            "next_checks": next_checks,
            "next_check_line": next_check_line,
            "impact": _topic_impact_hint(topic),
            "what_happened": what_happened,
            "evidence_count": evidence_count,
            "trusted_outlet_count": trusted_outlet_count,
            "source_line": source_line,
            "source_links": source_links,
            "theme_tags": theme_tags,
            "priority_story": priority_story,
            "general_relevance": general_relevance,
            "verification_note": "교차검증(2개 이상 출처)" if evidence_count >= 2 else "단일 고신뢰 출처(추가 검증 필요)",
        }
        _refresh_card_fact_structure(card)
        verified_cards.append(card)

    # Priority-theme fallback:
    # If a critical theme exists in candidates but is absent in cards, build a compact fallback card.
    existing_heads = {str(c.get("headline", "")).strip().lower() for c in verified_cards}
    existing_themes = {t for c in verified_cards for t in (c.get("theme_tags") or [])}
    existing_axes = {_story_event_axis(c) for c in verified_cards}
    fallback_added = 0
    for theme in PRIORITY_THEMES:
        themed_items = [it for it in candidate_items if theme in (it.get("theme_tags") or [])]
        if not themed_items:
            continue
        if theme in existing_themes:
            continue

        themed_items.sort(
            key=lambda it: (
                1 if bool(it.get("trusted")) else 0,
                1 if bool(it.get("published_kst_date")) else 0,
                len(str(it.get("title", ""))),
            ),
            reverse=True,
        )

        refs = []
        used_outlets = set()
        gid = 9000 + fallback_added
        for it in themed_items:
            outlet = str(it.get("outlet", "")).strip().lower()
            if outlet and outlet in used_outlets:
                continue
            if outlet:
                used_outlets.add(outlet)
            row = {
                "gid": gid,
                "title": it.get("title", ""),
                "outlet": it.get("outlet", ""),
                "published": it.get("published", ""),
                "url": it.get("url", ""),
                "region": it.get("region", "GLOBAL"),
                "topic": it.get("topic", "일반"),
                "category": it.get("category", "국제"),
                "snippet": (it.get("summary") or "")[:220],
                "trusted": bool(it.get("trusted", False)),
            }
            refs.append(row)
            evidence_rows.append(row)
            if len(refs) >= 2:
                break

        if not refs:
            continue

        headline = _clean_headline(str(refs[0]["title"]))
        hkey = headline.strip().lower()
        if not hkey or hkey in existing_heads:
            continue

        region = refs[0].get("region", "GLOBAL")
        topic = refs[0].get("topic", "일반")
        category = refs[0].get("category", "국제")
        facts = [_fact_from_item(themed_items[0])]
        if len(themed_items) > 1:
            f2 = _fact_from_item(themed_items[1])
            if f2 != facts[0]:
                facts.append(f2)
        why_pack = _build_why_important(topic=topic, region=region, category=category, facts=facts)
        what_happened = _build_what_happened(headline, facts)
        source_links = [
            {"outlet": str(r.get("outlet", "")).strip(), "url": str(r.get("url", "")).strip()}
            for r in refs
            if str(r.get("url", "")).strip()
        ]
        source_links = [x for i, x in enumerate(source_links) if x["url"] and x["outlet"] and x not in source_links[:i]][:3]
        source_line = _build_source_compact_line(refs)
        evidence_count = len({str(r.get("outlet", "")).strip().lower() for r in refs if str(r.get("outlet", "")).strip()})
        trusted_outlet_count = len({str(r.get("outlet", "")).strip().lower() for r in refs if r.get("trusted")})
        impact_score = _impact_score(headline, " ".join(facts), topic, category)
        if _is_general_news_noise_story(
            title=headline,
            summary=" ".join(facts),
            topic=topic,
            category=category,
            outlet=" ".join([str(r.get("outlet", "")) for r in refs if r.get("outlet")]),
            theme_tags=[theme] + [t for t in _extract_theme_tags(f"{headline} {' '.join(facts)}") if t != theme],
        ):
            filtered_irrelevant_cards += 1
            continue
        density_score = min(100, (evidence_count * 24) + (trusted_outlet_count * 20) + (len(facts) * 16) + 10)
        cause_confidence_score = _cause_confidence_score(
            why_pack=why_pack,
            facts=facts,
            evidence_count=evidence_count,
            trusted_outlet_count=trusted_outlet_count,
        )
        impact_reliability_score = _impact_reliability_score(
            impact_score=impact_score,
            topic=topic,
            category=category,
            evidence_count=evidence_count,
            trusted_outlet_count=trusted_outlet_count,
            priority_story=True,
        )
        temp_card = {
            "headline": headline,
            "facts": facts,
            "topic": topic,
            "category": category,
            "region": region,
            "theme_tags": [theme] + [t for t in _extract_theme_tags(f"{headline} {' '.join(facts)}") if t != theme],
            "why_important": why_pack.get("why", ""),
            "insight": why_pack.get("insight", ""),
            "result": why_pack.get("result", ""),
            "priority_story": True,
        }
        specificity_score = _card_specificity_score(temp_card)
        generic_penalty = _card_generic_penalty(temp_card)
        final_score = min(
            100,
            int(
                (density_score * 0.36)
                + (impact_score * 0.30)
                + (cause_confidence_score * 0.17)
                + (impact_reliability_score * 0.17)
                + (specificity_score * 0.10)
                - (generic_penalty * 0.08)
                + 10
            ),
        )

        ev_ids = [i for i, e in enumerate(evidence_rows, start=1) if e["gid"] == gid][:2]
        fallback_card = {
            "headline": headline,
            "summary": what_happened,
            "evidence_ids": ev_ids,
            "confidence": "high" if evidence_count >= 2 else "medium",
            "region": region,
            "topic": topic,
            "category": category,
            "facts": facts,
            "density_score": density_score,
            "impact_score": impact_score,
            "cause_confidence_score": cause_confidence_score,
            "impact_reliability_score": impact_reliability_score,
            "specificity_score": specificity_score,
            "generic_penalty": generic_penalty,
            "final_score": final_score,
            "why_important": why_pack.get("why", ""),
            "insight": why_pack.get("insight", ""),
            "cause": why_pack.get("cause", ""),
            "pathway": why_pack.get("pathway", ""),
            "result": why_pack.get("result", ""),
            "next_signals": why_pack.get("next_signals", []),
            "next_checks": why_pack.get("next_checks", []),
            "next_check_line": why_pack.get("next_check_line", ""),
            "impact": _topic_impact_hint(topic),
            "what_happened": what_happened,
            "evidence_count": evidence_count,
            "trusted_outlet_count": trusted_outlet_count,
            "source_line": source_line,
            "source_links": source_links,
            "theme_tags": [theme] + [t for t in _extract_theme_tags(f"{headline} {' '.join(facts)}") if t != theme],
            "priority_story": True,
            "general_relevance": max(int(themed_items[0].get("general_relevance", 0) or 0), 0),
            "verification_note": "교차검증(2개 이상 출처)" if evidence_count >= 2 else "고신뢰 단일출처(추가 확인 권장)",
        }
        if _is_blocked_news_card(fallback_card):
            filtered_irrelevant_cards += 1
            continue
        verified_cards.append(fallback_card)
        _refresh_card_fact_structure(verified_cards[-1])
        existing_heads.add(hkey)
        existing_axes.add(_story_event_axis(verified_cards[-1]))
        fallback_added += 1

    stage_counts["priority_fallback_added"] = fallback_added

    axis_fallback_added = 0
    axis_items: Dict[str, List[Dict[str, Any]]] = {}
    for it in candidate_items:
        axis = _normalized_item_story_axis(it)
        if _carryover_axis_priority(axis) <= 0:
            continue
        if axis in existing_axes:
            continue
        axis_items.setdefault(axis, []).append(it)

    for axis, items in sorted(
        axis_items.items(),
        key=lambda kv: (
            _carryover_axis_priority(kv[0]),
            max([int(it.get("general_relevance", 0) or 0) for it in kv[1]] or [0]),
            max([1 if it.get("trusted") else 0 for it in kv[1]] or [0]),
        ),
        reverse=True,
    ):
        if axis_fallback_added >= 2:
            break
        items.sort(
            key=lambda it: (
                1 if bool(it.get("trusted")) else 0,
                int(it.get("general_relevance", 0) or 0),
                1 if bool(it.get("published_kst_date")) else 0,
            ),
            reverse=True,
        )
        gid = 9500 + axis_fallback_added
        refs = []
        used_outlets = set()
        for it in items:
            outlet = str(it.get("outlet", "")).strip().lower()
            if outlet and outlet in used_outlets:
                continue
            if outlet:
                used_outlets.add(outlet)
            row = {
                "gid": gid,
                "title": it.get("title", ""),
                "outlet": it.get("outlet", ""),
                "published": it.get("published", ""),
                "url": it.get("url", ""),
                "region": it.get("region", "GLOBAL"),
                "topic": it.get("topic", "일반"),
                "category": it.get("category", "국제"),
                "snippet": (it.get("summary") or "")[:220],
                "trusted": bool(it.get("trusted", False)),
            }
            refs.append(row)
            evidence_rows.append(row)
            if len(refs) >= 2:
                break
        if not refs:
            continue

        headline = _clean_headline(str(refs[0]["title"]))
        hkey = headline.strip().lower()
        if not hkey or hkey in existing_heads:
            continue

        region = refs[0].get("region", "GLOBAL")
        topic = refs[0].get("topic", "일반")
        category = refs[0].get("category", "국제")
        facts = [_fact_from_item(items[0])]
        if len(items) > 1:
            f2 = _fact_from_item(items[1])
            if f2 != facts[0]:
                facts.append(f2)
        why_pack = _build_why_important(topic=topic, region=region, category=category, facts=facts)
        what_happened = _build_what_happened(headline, facts)
        source_links = [
            {"outlet": str(r.get("outlet", "")).strip(), "url": str(r.get("url", "")).strip()}
            for r in refs
            if str(r.get("url", "")).strip()
        ]
        source_links = [x for i, x in enumerate(source_links) if x["url"] and x["outlet"] and x not in source_links[:i]][:3]
        source_line = _build_source_compact_line(refs)
        evidence_count = len({str(r.get("outlet", "")).strip().lower() for r in refs if str(r.get("outlet", "")).strip()})
        trusted_outlet_count = len({str(r.get("outlet", "")).strip().lower() for r in refs if r.get("trusted")})
        general_relevance = max([int(it.get("general_relevance", 0) or 0) for it in items] or [0])
        impact_score = _impact_score(headline, " ".join(facts), topic, category)
        theme_tags = _extract_theme_tags(f"{headline} {' '.join(facts)} {topic} {category}")
        if _is_general_news_noise_story(
            title=headline,
            summary=" ".join(facts),
            topic=topic,
            category=category,
            outlet=" ".join([str(r.get("outlet", "")) for r in refs if r.get("outlet")]),
            theme_tags=theme_tags,
        ):
            filtered_irrelevant_cards += 1
            continue
        density_score = min(100, (evidence_count * 22) + (trusted_outlet_count * 18) + (len(facts) * 16) + 12)
        cause_confidence_score = _cause_confidence_score(
            why_pack=why_pack,
            facts=facts,
            evidence_count=evidence_count,
            trusted_outlet_count=trusted_outlet_count,
        )
        impact_reliability_score = _impact_reliability_score(
            impact_score=impact_score,
            topic=topic,
            category=category,
            evidence_count=evidence_count,
            trusted_outlet_count=trusted_outlet_count,
            priority_story=True,
        )
        temp_card = {
            "headline": headline,
            "facts": facts,
            "topic": topic,
            "category": category,
            "region": region,
            "theme_tags": theme_tags,
            "why_important": why_pack.get("why", ""),
            "insight": why_pack.get("insight", ""),
            "result": why_pack.get("result", ""),
            "priority_story": True,
        }
        specificity_score = _card_specificity_score(temp_card)
        generic_penalty = _card_generic_penalty(temp_card)
        final_score = min(
            100,
            int(
                (density_score * 0.34)
                + (impact_score * 0.30)
                + (cause_confidence_score * 0.18)
                + (impact_reliability_score * 0.18)
                + (specificity_score * 0.10)
                - (generic_penalty * 0.08)
                + 8
            ),
        )
        ev_ids = [i for i, e in enumerate(evidence_rows, start=1) if e["gid"] == gid][:2]
        axis_card = {
            "headline": headline,
            "summary": what_happened,
            "evidence_ids": ev_ids,
            "confidence": "medium" if evidence_count < 2 else "high",
            "region": region,
            "topic": topic,
            "category": category,
            "facts": facts,
            "density_score": density_score,
            "impact_score": impact_score,
            "cause_confidence_score": cause_confidence_score,
            "impact_reliability_score": impact_reliability_score,
            "specificity_score": specificity_score,
            "generic_penalty": generic_penalty,
            "final_score": final_score,
            "why_important": why_pack.get("why", ""),
            "insight": why_pack.get("insight", ""),
            "cause": why_pack.get("cause", ""),
            "pathway": why_pack.get("pathway", ""),
            "result": why_pack.get("result", ""),
            "next_signals": why_pack.get("next_signals", []),
            "next_checks": why_pack.get("next_checks", []),
            "next_check_line": why_pack.get("next_check_line", ""),
            "impact": _topic_impact_hint(topic),
            "what_happened": what_happened,
            "evidence_count": evidence_count,
            "trusted_outlet_count": trusted_outlet_count,
            "source_line": source_line,
            "source_links": source_links,
            "theme_tags": theme_tags,
            "priority_story": True,
            "general_relevance": general_relevance,
            "verification_note": "축 보강 fallback(단일/복수 출처 혼합, 추가 확인 권장)" if evidence_count < 2 else "축 보강 fallback(교차확인)",
        }
        if _is_blocked_news_card(axis_card):
            filtered_irrelevant_cards += 1
            continue
        verified_cards.append(axis_card)
        _refresh_card_fact_structure(verified_cards[-1])
        existing_heads.add(hkey)
        existing_axes.add(axis)
        axis_fallback_added += 1

    stage_counts["axis_fallback_added"] = axis_fallback_added
    stage_counts["cards_filtered_irrelevant"] = filtered_irrelevant_cards

    stage_counts["cards_before_gate"] = len(verified_cards)
    quality_cards = [
        c
        for c in verified_cards
        if _passes_quality_gate(c)
        and c.get("density_score", 0) >= 58
        and c.get("impact_score", 0) >= 45
        and (not POLYMATH_NEWS_BRIEF_STRICT_BEGINNER_TEMPLATE or not _is_english_dominant_headline(str(c.get("headline", ""))))
    ]
    if not quality_cards and verified_cards:
        recovered_cards = [
            c
            for c in verified_cards
            if not _is_low_quality_title(str(c.get("headline", "")))
            and (not POLYMATH_NEWS_BRIEF_STRICT_BEGINNER_TEMPLATE or not _is_english_dominant_headline(str(c.get("headline", ""))))
            and (
                int(c.get("evidence_count", 0)) >= 2
                or int(c.get("trusted_outlet_count", 0)) >= 1
                or bool(c.get("priority_story"))
            )
            and len(str(c.get("what_happened", "")).strip()) >= 16
            and len(str(c.get("why_important", "")).strip()) >= 20
        ]
        if recovered_cards:
            quality_cards = recovered_cards
            stage_counts["cards_after_gate_recovered"] = len(recovered_cards)
    quality_cards.sort(key=lambda c: (c.get("final_score", 0), c.get("impact_score", 0), c.get("density_score", 0)), reverse=True)
    stage_counts["cards_after_gate"] = len(quality_cards)
    relaxed_cards = [
        c
        for c in verified_cards
        if not _is_low_quality_title(str(c.get("headline", "")))
        and (not POLYMATH_NEWS_BRIEF_STRICT_BEGINNER_TEMPLATE or not _is_english_dominant_headline(str(c.get("headline", ""))))
        and (
            int(c.get("evidence_count", 0)) >= 2
            or bool(c.get("priority_story"))
            or (int(c.get("trusted_outlet_count", 0)) >= 1 and int(c.get("general_relevance", 0)) >= 4)
        )
        and not _is_general_news_noise_story(
            title=str(c.get("headline", "")),
            summary=" ".join(c.get("facts", []) or []),
            topic=str(c.get("topic", "일반")),
            category=str(c.get("category", "국제")),
            outlet=str(c.get("source_line", "")),
            theme_tags=(c.get("theme_tags") or []),
        )
        and len(str(c.get("what_happened", "")).strip()) >= 18
        and _fact_information_score(str(c.get("what_happened", "")).strip()) >= 2
        and len(str(c.get("why_important", "")).strip()) >= 36
    ]
    relaxed_cards.sort(key=lambda c: (c.get("final_score", 0), c.get("impact_score", 0), c.get("density_score", 0)), reverse=True)
    stage_counts["cards_relaxed"] = len(relaxed_cards)

    rank_pool = quality_cards if len(quality_cards) >= 4 else (quality_cards + [c for c in relaxed_cards if c not in quality_cards])
    if not rank_pool:
        rank_pool = sorted(verified_cards, key=lambda c: (c.get("final_score", 0), c.get("impact_score", 0), c.get("density_score", 0)), reverse=True)
    if POLYMATH_NEWS_BRIEF_STRICT_BEGINNER_TEMPLATE:
        ko_rank_pool = [c for c in rank_pool if not _is_english_dominant_headline(str(c.get("headline", "")))]
        if ko_rank_pool:
            rank_pool = ko_rank_pool
    rank_pool = _apply_automl_ranking(rank_pool, enabled=brief_automl_enabled)
    core_target_cards = max(2, _env_int("POLYMATH_NEWS_BRIEF_TARGET_CORE_CARDS", 2))
    max_core_cards = max(core_target_cards, _env_int("POLYMATH_NEWS_BRIEF_MAX_CORE_CARDS", 5))
    watch_fill_limit = max(0, _env_int("POLYMATH_NEWS_BRIEF_WATCH_FILL_LIMIT", 1))
    allow_watch_fill = os.getenv("POLYMATH_NEWS_BRIEF_ALLOW_WATCH_FILL", "0") == "1"
    stage_counts["min_cards"] = core_target_cards
    stage_counts["target_core_cards"] = core_target_cards
    stage_counts["max_core_cards"] = max_core_cards

    candidate_pool: List[Dict[str, Any]] = []
    seen_candidate_heads: set[str] = set()
    for cand in (rank_pool + relaxed_cards + verified_cards):
        if not isinstance(cand, dict):
            continue
        head = str(cand.get("headline", "")).strip()
        if not head:
            continue
        key = re.sub(r"\s+", " ", head).strip().lower()
        if key in seen_candidate_heads:
            continue
        seen_candidate_heads.add(key)
        _ensure_news_card_event_id(cand)
        candidate_pool.append(cand)

    semantic_core_cards: List[Dict[str, Any]] = []
    semantic_watch_cards: List[Dict[str, Any]] = []
    semantic_drop_count = 0
    for cand in candidate_pool:
        if _is_blocked_news_card(cand):
            semantic_drop_count += 1
            continue
        scores = _news_selection_scores(cand)
        bucket, reasons = _news_selection_bucket(cand, scores)
        cand["selection_bucket"] = bucket
        cand["selection_debug"] = {
            "bucket": bucket,
            "reasons": reasons,
            "slot_fill_ratio": round(float(_news_slot_fill_ratio(cand)), 3),
            **scores,
        }
        if bucket == "core":
            semantic_core_cards.append(cand)
        elif bucket == "watch":
            semantic_watch_cards.append(cand)
        else:
            semantic_drop_count += 1

    semantic_core_cards.sort(
        key=lambda c: (
            float((c.get("selection_debug") or {}).get("final_semantic_score", 0.0) or 0.0),
            int(c.get("final_score", 0) or 0),
            int(c.get("impact_score", 0) or 0),
            int(c.get("density_score", 0) or 0),
        ),
        reverse=True,
    )
    semantic_watch_cards.sort(
        key=lambda c: (
            float((c.get("selection_debug") or {}).get("final_semantic_score", 0.0) or 0.0),
            float((c.get("selection_debug") or {}).get("exception_lift", 0.0) or 0.0),
            int(c.get("impact_score", 0) or 0),
        ),
        reverse=True,
    )
    watch_fill_candidates = [
        c
        for c in semantic_watch_cards
        if (
            int(c.get("evidence_count", 0) or 0) >= 2
            or (
                int(c.get("trusted_outlet_count", 0) or 0) >= 1
                and float((c.get("selection_debug") or {}).get("final_semantic_score", 0.0) or 0.0) >= 0.62
                and float((c.get("selection_debug") or {}).get("noise_prior", 0.0) or 0.0) <= 0.35
            )
        )
    ]
    if not watch_fill_candidates:
        watch_fill_candidates = [
            c
            for c in semantic_watch_cards
            if (
                float((c.get("selection_debug") or {}).get("final_semantic_score", 0.0) or 0.0) >= 0.6
                and float((c.get("selection_debug") or {}).get("noise_prior", 0.0) or 0.0) <= 0.2
            )
        ]

    stage_counts["semantic_core_cards"] = len(semantic_core_cards)
    stage_counts["semantic_watch_cards"] = len(semantic_watch_cards)
    stage_counts["semantic_drop_cards"] = int(semantic_drop_count)

    priority_cards: List[Dict[str, Any]] = []
    for theme in PRIORITY_THEMES:
        theme_candidates = [c for c in semantic_core_cards if theme in (c.get("theme_tags") or [])]
        if not theme_candidates:
            continue
        priority_cards.append(theme_candidates[0])

    axis_priority_cards: List[Dict[str, Any]] = []
    seen_axis_priority = set()
    for c in semantic_core_cards:
        axis = _story_event_axis(c)
        if _carryover_axis_priority(axis) <= 0:
            continue
        if axis in seen_axis_priority:
            continue
        axis_priority_cards.append(c)
        seen_axis_priority.add(axis)
        if len(axis_priority_cards) >= 2:
            break
    stage_counts["axis_priority_selected"] = len(axis_priority_cards)

    selection_stats: Dict[str, int] = {"skipped_noise": 0, "merged_similar": 0, "replaced_similar": 0}
    final_cards: List[Dict[str, Any]] = []
    final_cards = _merge_final_news_cards(final_cards, axis_priority_cards, max_cards=max_core_cards, stats=selection_stats)
    final_cards = _merge_final_news_cards(final_cards, priority_cards, max_cards=max_core_cards, stats=selection_stats)
    final_cards = _merge_final_news_cards(final_cards, semantic_core_cards, max_cards=max_core_cards, stats=selection_stats)

    # Quality-first: do not force card count with relaxed/noise candidates.
    if allow_watch_fill and len(final_cards) < core_target_cards and watch_fill_candidates:
        final_cards = _merge_final_news_cards(
            final_cards,
            watch_fill_candidates,
            max_cards=min(max_core_cards, core_target_cards + watch_fill_limit),
            stats=selection_stats,
            allow_relaxed_minimum=False,
        )
    if not final_cards and watch_fill_candidates:
        final_cards = _merge_final_news_cards(
            [],
            watch_fill_candidates,
            max_cards=max(1, min(max_core_cards, 2)),
            stats=selection_stats,
            allow_relaxed_minimum=False,
        )
    watch_only_min_cards = max(1, _env_int("POLYMATH_NEWS_BRIEF_WATCH_ONLY_MIN_CARDS", 2))
    stage_counts["watch_only_min_target"] = int(watch_only_min_cards if len(semantic_core_cards) == 0 else 0)
    stage_counts["watch_only_min_added"] = 0
    stage_counts["watch_only_category_replaced"] = 0
    stage_counts["watch_only_rescue_added"] = 0
    watch_only_pool: List[Dict[str, Any]] = []
    if len(semantic_core_cards) == 0 and len(final_cards) < watch_only_min_cards and semantic_watch_cards:
        seen_watch_keys: set[str] = set()
        for c in [*watch_fill_candidates, *semantic_watch_cards]:
            if not isinstance(c, dict):
                continue
            head = re.sub(r"\s+", " ", str(c.get("headline", "")).strip()).lower()
            if not head or head in seen_watch_keys:
                continue
            seen_watch_keys.add(head)
            watch_only_pool.append(c)
        before_count = len(final_cards)
        final_cards = _merge_final_news_cards(
            final_cards,
            watch_only_pool,
            max_cards=max(watch_only_min_cards, len(final_cards)),
            stats=selection_stats,
            allow_relaxed_minimum=True,
        )
        if len(final_cards) < watch_only_min_cards:
            seen_heads = [str(c.get("headline", "")).strip() for c in final_cards if str(c.get("headline", "")).strip()]
            for c in watch_only_pool:
                if len(final_cards) >= watch_only_min_cards:
                    break
                if not isinstance(c, dict) or c in final_cards:
                    continue
                head = str(c.get("headline", "")).strip()
                if not head or _is_low_quality_title(head):
                    continue
                if POLYMATH_NEWS_BRIEF_STRICT_BEGINNER_TEMPLATE and _is_english_dominant_headline(head):
                    continue
                if any(_headlines_too_similar(head, prev) for prev in seen_heads):
                    continue
                if _is_blocked_news_card(c) and not _allow_card_for_minimum_display(c):
                    continue
                fact_blob = " ".join(
                    [
                        str(c.get("what_happened") or "").strip(),
                        str(c.get("summary") or "").strip(),
                        " ".join([str(x) for x in (c.get("facts") or []) if str(x).strip()]),
                    ]
                ).strip()
                if len(fact_blob) < 14:
                    continue
                final_cards.append(c)
                seen_heads.append(head)
        if len(final_cards) < watch_only_min_cards:
            # Ultimate safety net for watch-only days:
            # pick additional semantic-watch cards with relaxed dedupe to keep at least 2 rows.
            seen_heads = [str(c.get("headline", "")).strip() for c in final_cards if str(c.get("headline", "")).strip()]
            seen_categories = {str(c.get("category", "")).strip() for c in final_cards if str(c.get("category", "")).strip()}
            relaxed_pool = [
                c
                for c in semantic_watch_cards
                if isinstance(c, dict)
                and c not in final_cards
                and str(c.get("headline", "")).strip()
            ]
            relaxed_pool.sort(
                key=lambda c: (
                    float((c.get("selection_debug") or {}).get("final_semantic_score", 0.0) or 0.0),
                    int(c.get("impact_score", 0) or 0),
                    int(c.get("final_score", 0) or 0),
                ),
                reverse=True,
            )
            for prefer_new_category in (True, False):
                if len(final_cards) >= watch_only_min_cards:
                    break
                for c in relaxed_pool:
                    if len(final_cards) >= watch_only_min_cards:
                        break
                    head = str(c.get("headline", "")).strip()
                    if not head or _is_low_quality_title(head):
                        continue
                    if any(_headlines_too_similar(head, prev) for prev in seen_heads):
                        continue
                    cat = str(c.get("category", "")).strip()
                    if prefer_new_category and seen_categories and cat in seen_categories:
                        continue
                    final_cards.append(c)
                    seen_heads.append(head)
                    if cat:
                        seen_categories.add(cat)
        stage_counts["watch_only_min_added"] = max(0, len(final_cards) - before_count)
    if len(semantic_core_cards) == 0 and len(final_cards) >= 2:
        watch_target_categories = ["국제", "과학/기술", "경제", "정치"]
        watch_diversity_pool = [
            *[c for c in watch_only_pool if isinstance(c, dict)],
            *[c for c in semantic_watch_cards if isinstance(c, dict)],
            *[c for c in rank_pool if isinstance(c, dict)],
            *[c for c in verified_cards if isinstance(c, dict)],
        ]
        final_cards, watch_rebalance_stats = _rebalance_final_news_cards(
            final_cards,
            watch_diversity_pool,
            max_cards=max(2, len(final_cards)),
            axis_cap=max(0, int(POLYMATH_NEWS_BRIEF_AXIS_CAP)),
            target_categories=watch_target_categories,
            force_target_replace=True,
        )
        stage_counts["watch_only_category_replaced"] = int(watch_rebalance_stats.get("category_replaced", 0) or 0)
    if POLYMATH_NEWS_BRIEF_STRICT_BEGINNER_TEMPLATE and final_cards:
        ko_final_cards = [c for c in final_cards if not _is_english_dominant_headline(str(c.get("headline", "")))]
        if ko_final_cards:
            final_cards = ko_final_cards
    if final_cards:
        final_cards, rebalance_stats = _rebalance_final_news_cards(
            final_cards,
            rank_pool + relaxed_cards + verified_cards,
            max_cards=max(1, len(final_cards)),
            axis_cap=max(1, int(POLYMATH_NEWS_BRIEF_AXIS_CAP)),
        )
        stage_counts["axis_rebalanced"] = int(rebalance_stats.get("axis_replaced", 0) or 0)
        stage_counts["category_rebalanced"] = int(rebalance_stats.get("category_replaced", 0) or 0)
        stage_counts["axis_cap"] = int(POLYMATH_NEWS_BRIEF_AXIS_CAP)
    if (
        POLYMATH_NEWS_BRIEF_STRICT_BEGINNER_TEMPLATE
        and len(final_cards) < 4
        and os.getenv("POLYMATH_NEWS_BRIEF_STRICT_MIN_FILL", "0") == "1"
    ):
        seen_heads = [str(c.get("headline", "")).strip() for c in final_cards if str(c.get("headline", "")).strip()]
        # Strict min-fill must remain quality-first: never pull directly from raw verified pool.
        # Use semantic-selected cards only, and keep strong watch cards as fallback.
        strict_watch_candidates: List[Dict[str, Any]] = []
        stage_counts["strict_fill_semantic_cutoff"] = float(STRICT_MIN_FILL_SEMANTIC_CUTOFF)
        stage_counts["strict_fill_noise_cutoff"] = float(STRICT_MIN_FILL_NOISE_PRIOR_CUTOFF)
        stage_counts["strict_fill_slot_fill_cutoff"] = float(STRICT_MIN_FILL_SLOT_FILL_CUTOFF)
        for c in semantic_watch_cards:
            if not _passes_strict_min_fill_quality(c):
                continue
            if not (
                int(c.get("evidence_count", 0) or 0) >= 2
                or int(c.get("trusted_outlet_count", 0) or 0) >= 1
                or bool(c.get("priority_story"))
            ):
                continue
            strict_watch_candidates.append(c)

        supplement_pool = [
            *[c for c in semantic_core_cards if isinstance(c, dict)],
            *[c for c in watch_fill_candidates if isinstance(c, dict)],
            *strict_watch_candidates,
        ]
        stage_counts["strict_fill_candidate_pool"] = len(supplement_pool)
        strict_fill_added = 0
        strict_fill_filtered_low_quality = 0
        for c in supplement_pool:
            if len(final_cards) >= 4:
                break
            if not isinstance(c, dict) or c in final_cards:
                continue
            if not _passes_strict_min_fill_quality(c):
                strict_fill_filtered_low_quality += 1
                continue
            head = str(c.get("headline", "")).strip()
            if not head or _is_low_quality_title(head):
                continue
            if _is_english_dominant_headline(head):
                continue
            if _is_blocked_news_card(c) and not _allow_card_for_minimum_display(c):
                continue
            noisy_story = _is_general_news_noise_story(
                title=head,
                summary=" ".join(c.get("facts", []) or []),
                topic=str(c.get("topic", "일반")),
                category=str(c.get("category", "국제")),
                outlet=str(c.get("source_line", "")),
                theme_tags=(c.get("theme_tags") or []),
            )
            if noisy_story and not _allow_card_for_minimum_display(c):
                continue
            axis = _story_event_axis(c)
            if not (
                _is_market_relevant_card(c)
                or axis.startswith("geo_")
                or axis in {"rates", "fx", "energy", "trade_industry", "ai_policy"}
                or _allow_card_for_minimum_display(c)
            ):
                continue
            if any(_headlines_too_similar(head, prior) for prior in seen_heads):
                continue
            fact_blob = " ".join(
                [
                    str(c.get("what_happened") or "").strip(),
                    str(c.get("summary") or "").strip(),
                    " ".join([str(x) for x in (c.get("facts") or []) if str(x).strip()]),
                ]
            ).strip()
            if len(fact_blob) < 16:
                continue
            final_cards.append(c)
            seen_heads.append(head)
            strict_fill_added += 1
        stage_counts["strict_fill_filtered_low_quality"] = int(strict_fill_filtered_low_quality)
        if strict_fill_added > 0:
            stage_counts["strict_fill_added"] = strict_fill_added

    if len(semantic_core_cards) == 0 and len(final_cards) < watch_only_min_cards and semantic_watch_cards:
        # Last-resort watch-only rescue: keep at least N cards selected so binding contract
        # can still render multiple rows from selected_event_ids.
        rescue_added = 0
        seen_heads = {
            re.sub(r"\s+", " ", str(c.get("headline", "")).strip()).lower()
            for c in final_cards
            if isinstance(c, dict) and str(c.get("headline", "")).strip()
        }
        rescue_pool = [c for c in semantic_watch_cards if isinstance(c, dict)]
        rescue_pool.sort(
            key=lambda c: (
                float((c.get("selection_debug") or {}).get("final_semantic_score", 0.0) or 0.0),
                int(c.get("evidence_count", 0) or 0),
                int(c.get("trusted_outlet_count", 0) or 0),
                int(c.get("impact_score", 0) or 0),
            ),
            reverse=True,
        )
        for allow_similar in (False, True):
            if len(final_cards) >= watch_only_min_cards:
                break
            for cand in rescue_pool:
                if len(final_cards) >= watch_only_min_cards:
                    break
                if cand in final_cards:
                    continue
                head = re.sub(r"\s+", " ", str(cand.get("headline", "")).strip())
                key = head.lower()
                if not head or _is_low_quality_title(head):
                    continue
                if POLYMATH_NEWS_BRIEF_STRICT_BEGINNER_TEMPLATE and _is_english_dominant_headline(head):
                    continue
                if _is_blocked_news_card(cand) and not _allow_card_for_minimum_display(cand):
                    continue
                if (not allow_similar) and (key in seen_heads or any(_headlines_too_similar(head, prior) for prior in seen_heads)):
                    continue
                final_cards.append(cand)
                seen_heads.add(key)
                rescue_added += 1
        stage_counts["watch_only_rescue_added"] = int(rescue_added)

    if final_cards:
        remaining_before_localize = _remaining_budget_ms()
        if remaining_before_localize < int(POLYMATH_NEWS_BRIEF_LOCALIZE_MIN_REMAINING_MS):
            stage_counts["localize_skipped_deadline"] = 1
            stage_counts["soft_deadline_hit"] = 1
            _trace(
                "localize_skipped",
                remaining_ms=remaining_before_localize,
                min_required_ms=int(POLYMATH_NEWS_BRIEF_LOCALIZE_MIN_REMAINING_MS),
            )
        else:
            localize_t0 = time.perf_counter()
            localize_cards = list(final_cards)
            if (
                len(localize_cards) > 3
                and remaining_before_localize < int(POLYMATH_NEWS_BRIEF_POLISH_MIN_REMAINING_MS) + 18000
            ):
                stage_counts["localize_partial_cards"] = 3
                localized_head = await _localize_news_cards_to_korean(localize_cards[:3])
                final_cards = localized_head + localize_cards[3:]
            else:
                final_cards = await _localize_news_cards_to_korean(localize_cards)
            stage_counts["localize_ms"] = int((time.perf_counter() - localize_t0) * 1000)
            _trace("localize_done", localize_ms=stage_counts["localize_ms"], remaining_ms=_remaining_budget_ms())
        for c in final_cards:
            _ensure_news_card_event_id(c)
            _finalize_news_card_text(c)
            _refresh_card_fact_structure(c)

    selected_event_ids = _collect_news_event_ids(final_cards)
    selected_event_id_set = set(selected_event_ids)
    scoped_watch_candidates = [
        c
        for c in semantic_watch_cards[:12]
        if isinstance(c, dict) and _ensure_news_card_event_id(c) in selected_event_id_set
    ]
    stage_counts["selected_event_ids"] = [str(x) for x in selected_event_ids]

    stage_counts["final_cards"] = len(final_cards)
    stage_counts["priority_selected"] = len(priority_cards)
    stage_counts["final_skipped_noise"] = int(selection_stats.get("skipped_noise", 0) or 0)
    stage_counts["final_merged_similar"] = int(selection_stats.get("merged_similar", 0) or 0)
    stage_counts["final_replaced_similar"] = int(selection_stats.get("replaced_similar", 0) or 0)
    _trace("final_cards_ready", final_cards=len(final_cards), remaining_ms=_remaining_budget_ms())

    cat_all = ["경제", "정치", "사회", "문화/예술", "과학/기술", "국제"]
    covered = sorted(list({str(c.get("category", "")) for c in final_cards if str(c.get("category", ""))}))
    missing = [c for c in cat_all if c not in covered]
    covered_themes = sorted(list({t for c in final_cards for t in (c.get("theme_tags") or [])}))

    if not final_cards:
        stage_counts["output_mode"] = "fail_closed"
        stage_counts["validated_core_count"] = 0
        stage_counts["validated_watch_count"] = 0
        stage_counts["operator_leak_rate"] = 0.0
        stage_counts["path_specificity_rate"] = 0.0
        stage_counts["summary_anchor_alignment"] = 0.0
        shadow_report_zero = _news_brief_shadow_aggregate(window=POLYMATH_NEWS_BRIEF_SHADOW_AGG_WINDOW)
        dynamic_gate_zero = _news_brief_dynamic_gate_config(shadow_report_zero)
        stage_counts["causal_gate_dynamic_profile"] = str(dynamic_gate_zero.get("active_profile") or "base")
        stage_counts["shadow_window_sample_count"] = int(shadow_report_zero.get("sample_count", 0) or 0)
        stage_counts["shadow_window_ready_ratio"] = float(shadow_report_zero.get("ready_ratio", 0.0) or 0.0)
        stage_counts["shadow_window_ready"] = int(shadow_report_zero.get("window_ready", 0) or 0)
        stage_counts["shadow_window_warmup_ready"] = int(shadow_report_zero.get("warmup_ready", 0) or 0)
        stage_counts["shadow_window_failures"] = (
            shadow_report_zero.get("window_failures") if isinstance(shadow_report_zero.get("window_failures"), list) else []
        )
        _news_brief_log_shadow_metric(
            {
                "ts": datetime.now(timezone.utc).isoformat(),
                "run_id": str(run_id),
                "date_kst": str(today_kst),
                "cache_hit": int(stage_counts.get("result_cache_hit", 0) or 0),
                "final_cards": 0,
                "no_cards_run": 1,
                "causal_mismatch_ratio": 0.0,
                "macro_overinjection_ratio": 0.0,
                "slot_reference_coverage": 0.0,
                "route_low_confidence_ratio": 0.0,
                "contract_chain_valid_ratio": 0.0,
                "contract_typed_sentence_ratio": 0.0,
                "contract_low_confidence_ratio": 1.0,
                "core_downgraded_to_watch_count": 0,
                "core_anchor_kept_count": 0,
                "core_downgrade_slot_cov_cutoff_effective": float(POLYMATH_NEWS_BRIEF_CORE_DOWNGRADE_MAX_SLOT_COVERAGE),
                "core_downgrade_score_cutoff_effective": float(POLYMATH_NEWS_BRIEF_CAUSAL_GATE_MIN_SCORE),
                "core_downgrade_autotune_applied": 0,
                "core_downgrade_autotune_source": "base",
                "shadow_cutover_ready": 0,
                "causal_gate_profile": str(dynamic_gate_zero.get("active_profile") or "base"),
            }
        )
        _news_brief_write_shadow_report(shadow_report_zero)
        stage_counts["__shadow_logged"] = 1
        msg = (
            f"요청은 처리됐지만 최종 카드가 0건입니다. (기준일 {today_kst}, KST)\n"
            f"- 단계 카운트: {json.dumps(stage_counts, ensure_ascii=False)}\n"
            "- 원인: 교차검증/품질 필터를 동시에 통과한 기사가 부족합니다.\n"
            "- 조치: 잠시 후 재시도하거나 범위를 넓혀 요청하세요. 예) '오늘 글로벌 뉴스 브리핑'"
        )
        news_digest_obj = {
            "date_kst": today_kst,
            "cards": [],
            "evidence_rows": evidence_rows,
            "stats": {
                "total_items": len(candidate_items),
                "high_confidence": len([c for c in verified_cards if c.get("confidence") == "high"]),
                "medium_confidence": len([c for c in verified_cards if c.get("confidence") == "medium"]),
                "covered_categories": covered,
                "covered_themes": covered_themes,
                "missing_categories": missing,
                "stage_counts": stage_counts,
                "quality_metrics": {
                    "item_count": 0,
                    "structure_coverage_ratio": 0.0,
                    "keyword_coverage_ratio": 0.0,
                    "generic_ratio": 1.0,
                    "duplicate_ratio": 1.0,
                    "conclusion_useful_ratio": 0.0,
                    "item_distinct_ratio": 0.0,
                    "overall_quality_score": 0.0,
                },
            },
        }
        return _cache_and_return({
            "summary": msg,
            "news_items": candidate_items[:24],
            "verified_cards": [],
            "evidence_rows": evidence_rows,
            "news_digest": news_digest_obj,
            "news_digest_v2": _build_news_digest_v2(news_digest_obj),
            "harvest_report": report,
        })

    shadow_report_pre = _news_brief_shadow_aggregate(window=POLYMATH_NEWS_BRIEF_SHADOW_AGG_WINDOW)
    dynamic_gate_config = _news_brief_dynamic_gate_config(shadow_report_pre)
    _trace(
        "shadow_gate_profile",
        gate_profile=str(dynamic_gate_config.get("active_profile") or "base"),
        window_samples=int(shadow_report_pre.get("sample_count") or 0),
        window_ready=int(shadow_report_pre.get("window_ready") or 0),
    )

    render_payload = _build_structured_news_summary_payload(
        today_kst=today_kst,
        final_cards=final_cards,
        covered_categories=covered,
        covered_themes=covered_themes,
        missing_categories=missing,
        gate_config=dynamic_gate_config,
        shadow_report=shadow_report_pre,
        selection_contract={
            "semantic_core_cards": int(stage_counts.get("semantic_core_cards", 0) or 0),
            "semantic_watch_cards": int(stage_counts.get("semantic_watch_cards", 0) or 0),
            "watch_candidates": scoped_watch_candidates,
            "selected_event_ids": [str(x) for x in selected_event_ids],
            "enforce_binding": True,
        },
    )
    compact_summary = str(render_payload.get("text") or "표시 가능한 핵심 뉴스가 없습니다. 잠시 후 다시 시도해 주세요.")
    remaining_before_polish = _remaining_budget_ms()
    if POLYMATH_NEWS_BRIEF_STRICT_BEGINNER_TEMPLATE:
        stage_counts["polish_skipped_strict_template"] = 1
        _trace("polish_skipped_strict_template", remaining_ms=remaining_before_polish)
    elif remaining_before_polish >= int(POLYMATH_NEWS_BRIEF_POLISH_MIN_REMAINING_MS):
        polish_t0 = time.perf_counter()
        compact_summary = await _polish_with_learner(
            compact_summary,
            instruction=(
                "뉴스 흐름을 더 자연스럽게 연결하되, 발단-원인-결과가 드러나게 정리하라. "
                "특히 환율·금리·자금흐름 설명은 왜 그런지 한 문장씩 더 분명히 적고, "
                "새 기사나 새 숫자를 추가하지 말 것."
            ),
            max_chars=3600,
        )
        stage_counts["polish_ms"] = int((time.perf_counter() - polish_t0) * 1000)
        _trace("polish_done", polish_ms=stage_counts["polish_ms"], remaining_ms=_remaining_budget_ms())
    else:
        stage_counts["polish_skipped_deadline"] = 1
        stage_counts["soft_deadline_hit"] = 1
        _trace(
            "polish_skipped",
            remaining_ms=remaining_before_polish,
            min_required_ms=int(POLYMATH_NEWS_BRIEF_POLISH_MIN_REMAINING_MS),
        )
    summary_fallback = str(render_payload.get("text") or "").strip() or _korean_summary_fallback_from_news_digest(
        {"date_kst": today_kst, "cards": final_cards, "stats": {"covered_categories": covered, "covered_themes": covered_themes, "missing_categories": missing}}
    )
    compact_summary, rewritten_flag, fallback_used = await _ensure_korean_news_summary_strict(
        compact_summary,
        fallback_text=summary_fallback,
    )
    stage_counts["summary_korean_rewrite"] = 1 if rewritten_flag else 0
    stage_counts["summary_korean_forced_fallback"] = 1 if fallback_used else 0
    style_gate_report: Dict[str, Any] = {}
    core_structured_items = render_payload.get("items") if isinstance(render_payload.get("items"), list) else []
    watch_structured_items = render_payload.get("supplement_items") if isinstance(render_payload.get("supplement_items"), list) else []
    structured_items: List[Dict[str, Any]] = []
    seen_structured_heads: set[str] = set()
    for row in list(core_structured_items) + list(watch_structured_items):
        if not isinstance(row, dict):
            continue
        head = str(row.get("headline") or "").strip()
        if not head or head in seen_structured_heads:
            continue
        seen_structured_heads.add(head)
        structured_items.append(row)

    if POLYMATH_NEWS_BRIEF_STYLE_GATE_ENABLE:
        important_headlines = _important_headlines_from_cards(
            structured_items or final_cards
        )
        compact_summary, style_gate_report = _enforce_news_brief_style_gate(
            compact_summary,
            fallback_text=summary_fallback,
            important_headlines=important_headlines,
            contract_path=POLYMATH_NEWS_BRIEF_STYLE_CONTRACT_PATH or None,
            require_important=POLYMATH_NEWS_BRIEF_STYLE_GATE_REQUIRE_IMPORTANT,
        )
    _record_style_gate_stage_counts(
        stage_counts,
        enabled=POLYMATH_NEWS_BRIEF_STYLE_GATE_ENABLE,
        report=style_gate_report if POLYMATH_NEWS_BRIEF_STYLE_GATE_ENABLE else None,
    )
    quality_metrics = render_payload.get("quality_metrics") if isinstance(render_payload.get("quality_metrics"), dict) else {}
    binding_report = render_payload.get("binding_report") if isinstance(render_payload.get("binding_report"), dict) else {}
    stage_counts["shadow_mode_enabled"] = 1 if POLYMATH_NEWS_BRIEF_SHADOW_MODE else 0
    stage_counts["hard_negative_log_enabled"] = 1 if POLYMATH_NEWS_BRIEF_HARD_NEGATIVE_LOG else 0
    stage_counts["route_low_confidence_ratio"] = float(quality_metrics.get("route_low_confidence_ratio", 0.0) or 0.0)
    stage_counts["causal_mismatch_ratio"] = float(quality_metrics.get("causal_gate_low_ratio", 0.0) or 0.0)
    stage_counts["macro_overinjection_ratio"] = float(quality_metrics.get("causal_macro_overreach_ratio", 0.0) or 0.0)
    stage_counts["slot_reference_coverage"] = float(quality_metrics.get("causal_slot_reference_coverage", 0.0) or 0.0)
    stage_counts["contract_chain_valid_ratio"] = float(quality_metrics.get("contract_chain_valid_ratio", 0.0) or 0.0)
    stage_counts["contract_typed_sentence_ratio"] = float(quality_metrics.get("contract_typed_sentence_ratio", 0.0) or 0.0)
    stage_counts["contract_watch_ratio"] = float(quality_metrics.get("contract_watch_ratio", 0.0) or 0.0)
    stage_counts["contract_low_confidence_ratio"] = float(quality_metrics.get("contract_low_confidence_ratio", 0.0) or 0.0)
    stage_counts["contract_rewritten_slots"] = int(quality_metrics.get("contract_rewritten_slots", 0) or 0)
    stage_counts["core_downgraded_to_watch_count"] = int(quality_metrics.get("core_downgraded_to_watch_count", 0) or 0)
    stage_counts["core_anchor_kept_count"] = int(quality_metrics.get("core_anchor_kept_count", 0) or 0)
    stage_counts["core_downgrade_base_slot_cov"] = float(quality_metrics.get("core_downgrade_base_slot_cov", 0.0) or 0.0)
    stage_counts["core_downgrade_base_score_margin"] = float(quality_metrics.get("core_downgrade_base_score_margin", 0.0) or 0.0)
    stage_counts["core_downgrade_slot_cov_cutoff_effective"] = float(
        quality_metrics.get("core_downgrade_slot_cov_cutoff_effective", 0.0) or 0.0
    )
    stage_counts["core_downgrade_score_cutoff_effective"] = float(
        quality_metrics.get("core_downgrade_score_cutoff_effective", 0.0) or 0.0
    )
    stage_counts["core_downgrade_autotune_applied"] = int(quality_metrics.get("core_downgrade_autotune_applied", 0) or 0)
    stage_counts["core_downgrade_autotune_source"] = str(quality_metrics.get("core_downgrade_autotune_source") or "base")
    stage_counts["core_downgrade_autotune_reasons"] = (
        quality_metrics.get("core_downgrade_autotune_reasons")
        if isinstance(quality_metrics.get("core_downgrade_autotune_reasons"), list)
        else []
    )
    stage_counts["core_downgrade_reason_counts"] = (
        quality_metrics.get("core_downgrade_reason_counts")
        if isinstance(quality_metrics.get("core_downgrade_reason_counts"), dict)
        else {}
    )
    stage_counts["binding_mismatch_count"] = int(quality_metrics.get("binding_mismatch_count", 0) or 0)
    stage_counts["entity_alignment_fail_count"] = int(quality_metrics.get("entity_alignment_fail_count", 0) or 0)
    stage_counts["selected_event_ids"] = (
        binding_report.get("selected_event_ids")
        if isinstance(binding_report.get("selected_event_ids"), list)
        else [str(x) for x in selected_event_ids]
    )
    stage_counts["structured_event_ids"] = (
        binding_report.get("structured_event_ids")
        if isinstance(binding_report.get("structured_event_ids"), list)
        else (quality_metrics.get("structured_event_ids") if isinstance(quality_metrics.get("structured_event_ids"), list) else [])
    )
    stage_counts["final_rendered_event_ids"] = (
        binding_report.get("final_rendered_event_ids")
        if isinstance(binding_report.get("final_rendered_event_ids"), list)
        else (quality_metrics.get("final_rendered_event_ids") if isinstance(quality_metrics.get("final_rendered_event_ids"), list) else [])
    )
    stage_counts["top_summary_anchor_event_id"] = str(
        binding_report.get("top_summary_anchor_event_id")
        or quality_metrics.get("top_summary_anchor_event_id")
        or ""
    )
    stage_counts["action_source_event_ids"] = (
        binding_report.get("action_source_event_ids")
        if isinstance(binding_report.get("action_source_event_ids"), list)
        else (quality_metrics.get("action_source_event_ids") if isinstance(quality_metrics.get("action_source_event_ids"), list) else [])
    )
    stage_counts["binding_fail_reasons"] = (
        binding_report.get("fail_reasons")
        if isinstance(binding_report.get("fail_reasons"), list)
        else (quality_metrics.get("binding_fail_reasons") if isinstance(quality_metrics.get("binding_fail_reasons"), list) else [])
    )
    stage_counts["output_mode"] = str(
        binding_report.get("output_mode")
        or quality_metrics.get("output_mode")
        or ("watch_only" if int(stage_counts.get("semantic_core_cards", 0) or 0) == 0 else "core")
    )
    stage_counts["validated_core_count"] = int(
        binding_report.get("validated_core_count")
        or quality_metrics.get("validated_core_count")
        or 0
    )
    stage_counts["validated_watch_count"] = int(
        binding_report.get("validated_watch_count")
        or quality_metrics.get("validated_watch_count")
        or 0
    )
    stage_counts["operator_leak_rate"] = float(
        quality_metrics.get("operator_leak_rate", quality_metrics.get("operator_leak_ratio", 0.0)) or 0.0
    )
    stage_counts["path_specificity_rate"] = float(quality_metrics.get("path_specificity_rate", 0.0) or 0.0)
    stage_counts["summary_anchor_alignment"] = float(quality_metrics.get("summary_anchor_alignment", 0.0) or 0.0)
    stage_counts["shadow_slot_change_ratio"] = float(quality_metrics.get("shadow_slot_change_ratio", 0.0) or 0.0)
    stage_counts["shadow_macro_removed_ratio"] = float(quality_metrics.get("shadow_macro_removed_ratio", 0.0) or 0.0)
    stage_counts["shadow_cutover_ready"] = int(quality_metrics.get("shadow_cutover_ready", 0) or 0)
    stage_counts["shadow_cutover_failures"] = (
        quality_metrics.get("shadow_cutover_failures")
        if isinstance(quality_metrics.get("shadow_cutover_failures"), list)
        else []
    )
    stage_counts["causal_gate_dynamic_profile"] = str(quality_metrics.get("causal_gate_active_profile") or "base")
    shadow_metric_row = {
        "ts": datetime.now(timezone.utc).isoformat(),
        "run_id": str(run_id),
        "date_kst": str(today_kst),
        "cache_hit": int(stage_counts.get("result_cache_hit", 0) or 0),
        "final_cards": int(stage_counts.get("final_cards", 0) or 0),
        "causal_mismatch_ratio": float(stage_counts.get("causal_mismatch_ratio", 0.0) or 0.0),
        "macro_overinjection_ratio": float(stage_counts.get("macro_overinjection_ratio", 0.0) or 0.0),
        "slot_reference_coverage": float(stage_counts.get("slot_reference_coverage", 0.0) or 0.0),
        "route_low_confidence_ratio": float(stage_counts.get("route_low_confidence_ratio", 0.0) or 0.0),
        "contract_chain_valid_ratio": float(stage_counts.get("contract_chain_valid_ratio", 1.0) or 0.0),
        "contract_typed_sentence_ratio": float(stage_counts.get("contract_typed_sentence_ratio", 1.0) or 0.0),
        "contract_low_confidence_ratio": float(stage_counts.get("contract_low_confidence_ratio", 0.0) or 0.0),
        "shadow_cutover_ready": int(stage_counts.get("shadow_cutover_ready", 0) or 0),
        "causal_gate_profile": str(stage_counts.get("causal_gate_dynamic_profile") or "base"),
    }
    _news_brief_log_shadow_metric(shadow_metric_row)
    shadow_report_post = _news_brief_shadow_aggregate(window=POLYMATH_NEWS_BRIEF_SHADOW_AGG_WINDOW)
    _news_brief_write_shadow_report(shadow_report_post)
    quality_metrics["shadow_window_sample_count"] = int(shadow_report_post.get("sample_count", 0) or 0)
    quality_metrics["shadow_window_ready_ratio"] = float(shadow_report_post.get("ready_ratio", 0.0) or 0.0)
    quality_metrics["shadow_window_ready"] = int(shadow_report_post.get("window_ready", 0) or 0)
    quality_metrics["shadow_window_warmup_ready"] = int(shadow_report_post.get("warmup_ready", 0) or 0)
    quality_metrics["shadow_window_failures"] = (
        shadow_report_post.get("window_failures") if isinstance(shadow_report_post.get("window_failures"), list) else []
    )
    quality_metrics["causal_gate_dynamic_profile"] = str(dynamic_gate_config.get("active_profile") or "base")
    stage_counts["shadow_window_sample_count"] = int(shadow_report_post.get("sample_count", 0) or 0)
    stage_counts["shadow_window_ready_ratio"] = float(shadow_report_post.get("ready_ratio", 0.0) or 0.0)
    stage_counts["shadow_window_ready"] = int(shadow_report_post.get("window_ready", 0) or 0)
    stage_counts["shadow_window_warmup_ready"] = int(shadow_report_post.get("warmup_ready", 0) or 0)
    stage_counts["shadow_window_failures"] = (
        shadow_report_post.get("window_failures") if isinstance(shadow_report_post.get("window_failures"), list) else []
    )
    stage_counts["__shadow_logged"] = 1

    news_digest_obj = {
        "date_kst": today_kst,
        "cards": final_cards,
        "structured_items": structured_items,
        "overview": render_payload.get("overview", {}) if isinstance(render_payload.get("overview"), dict) else {},
        "evidence_rows": evidence_rows,
        "stats": {
            "total_items": len(candidate_items),
            "high_confidence": len([c for c in verified_cards if c.get("confidence") == "high"]),
            "medium_confidence": len([c for c in verified_cards if c.get("confidence") == "medium"]),
            "covered_categories": covered,
            "covered_themes": covered_themes,
            "missing_categories": missing,
            "stage_counts": stage_counts,
            "quality_metrics": quality_metrics,
            "style_gate": style_gate_report,
        },
    }
    try:
        debug_cards_path = ROOT / "backend" / "data" / "learning" / "news_cards_latest.json"
        debug_cards_path.parent.mkdir(parents=True, exist_ok=True)
        debug_cards_path.write_text(
            json.dumps(
                {
                    "date_kst": today_kst,
                    "summary": compact_summary,
                    "structured_items": structured_items,
                    "cards": final_cards,
                    "stats": news_digest_obj.get("stats", {}),
                    "style_gate": style_gate_report,
                },
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )
    except Exception:
        pass
    return _cache_and_return({
        "summary": compact_summary,
        "news_items": candidate_items[:24],
        "verified_cards": final_cards,
        "evidence_rows": evidence_rows,
        "news_digest": news_digest_obj,
        "news_digest_v2": _build_news_digest_v2(news_digest_obj),
        "harvest_report": report,
    })


def _build_news_digest_v2(news_digest: Dict[str, Any]) -> Dict[str, Any]:
    if not isinstance(news_digest, dict):
        return {
            "schema_version": "news_digest_v2",
            "date_kst": "",
            "summary": {
                "one_liner": "뉴스 요약 데이터가 없습니다.",
                "market_context": "",
                "what_to_watch_now": [],
            },
            "clusters": [],
            "cards": [],
            "dedupe_report": {"input_items": 0, "output_cards": 0, "merged_duplicates": 0},
        }

    cards = news_digest.get("cards") if isinstance(news_digest.get("cards"), list) else []
    structured_items = news_digest.get("structured_items") if isinstance(news_digest.get("structured_items"), list) else []
    evidence_rows = news_digest.get("evidence_rows") if isinstance(news_digest.get("evidence_rows"), list) else []
    stats = news_digest.get("stats") if isinstance(news_digest.get("stats"), dict) else {}
    date_kst = str(news_digest.get("date_kst") or "")

    if not cards:
        return {
            "schema_version": "news_digest_v2",
            "date_kst": date_kst,
            "summary": {
                "one_liner": "표시할 뉴스 카드가 없습니다.",
                "market_context": "후속 기사/공식 발표를 다시 확인해 주세요.",
                "what_to_watch_now": [],
            },
            "clusters": [],
            "cards": [],
            "dedupe_report": {"input_items": 0, "output_cards": 0, "merged_duplicates": 0},
        }

    def _norm(s: Any) -> str:
        t = str(s or "").lower()
        t = re.sub(r"\[[^\]]*\]", " ", t)
        t = re.sub(r"[^0-9a-z가-힣\s]", " ", t, flags=re.IGNORECASE)
        t = re.sub(r"\s+", " ", t).strip()
        return t

    def _tokenize(s: Any) -> List[str]:
        stop = {"오늘", "관련", "정부", "시장", "뉴스", "발표", "대응", "가능"}
        toks = [x for x in _norm(s).split(" ") if x and len(x) >= 2 and x not in stop]
        out: List[str] = []
        seen = set()
        for tok in toks:
            if tok in seen:
                continue
            seen.add(tok)
            out.append(tok)
        return out[:8]

    def _char_ngrams(s: Any, n: int = 2) -> set:
        t = _norm(s).replace(" ", "")
        if len(t) < n:
            return {t} if t else set()
        return {t[i : i + n] for i in range(0, len(t) - n + 1)}

    def _jaccard(a: set, b: set) -> float:
        if not a or not b:
            return 0.0
        inter = len(a.intersection(b))
        union = len(a.union(b))
        return (float(inter) / float(union)) if union else 0.0

    def _extract_entityish_tokens(s: Any) -> List[str]:
        toks = _tokenize(s)
        out: List[str] = []
        for t in toks:
            if any(ch.isdigit() for ch in t):
                out.append(t)
                continue
            if len(t) >= 3:
                out.append(t)
        return out[:6]

    def _unique_list(values: List[Any]) -> List[Any]:
        out: List[Any] = []
        seen = set()
        for v in values:
            k = json.dumps(v, ensure_ascii=False, sort_keys=True) if isinstance(v, (dict, list)) else str(v)
            if k in seen:
                continue
            seen.add(k)
            out.append(v)
        return out

    def _resolve_links(card: Dict[str, Any]) -> List[Dict[str, str]]:
        links = card.get("source_links")
        if isinstance(links, list) and links:
            out: List[Dict[str, str]] = []
            for l in links[:5]:
                if not isinstance(l, dict):
                    continue
                url = str(l.get("url") or "").strip()
                if not url:
                    continue
                out.append({"outlet": str(l.get("outlet") or ""), "url": url})
            if out:
                return out
        out: List[Dict[str, str]] = []
        eids = card.get("evidence_ids") if isinstance(card.get("evidence_ids"), list) else []
        for eid in eids:
            try:
                idx = int(eid) - 1
            except Exception:
                continue
            if not (0 <= idx < len(evidence_rows)):
                continue
            row = evidence_rows[idx]
            if not isinstance(row, dict):
                continue
            url = str(row.get("url") or "").strip()
            if not url:
                continue
            out.append({"outlet": str(row.get("outlet") or ""), "url": url})
            if len(out) >= 5:
                break
        return out

    def _what_line(card: Dict[str, Any]) -> str:
        x = str(card.get("what_happened_line") or "").strip()
        if x:
            return x
        ws = card.get("what_happened_struct") if isinstance(card.get("what_happened_struct"), dict) else {}
        if ws:
            try:
                return _format_what_happened_struct_line(ws)
            except Exception:
                pass
        if str(card.get("what_happened") or "").strip():
            return str(card.get("what_happened") or "").strip()
        facts = card.get("facts") if isinstance(card.get("facts"), list) else []
        if facts:
            return " ; ".join([str(f) for f in facts[:3]])
        return "-"

    def _checks(card: Dict[str, Any]) -> List[str]:
        out: List[str] = []
        next_checks = card.get("next_checks") if isinstance(card.get("next_checks"), list) else []
        for c in next_checks[:3]:
            if not isinstance(c, dict):
                continue
            indicator = str(c.get("indicator") or "").strip()
            watch = str(c.get("watch") or "").strip()
            meaning = str(c.get("meaning") or "").strip()
            if indicator and watch and meaning:
                out.append(f"{indicator}: {watch}")
            else:
                txt = indicator or watch or meaning
                if txt:
                    out.append(txt)
        ncl = str(card.get("next_check_line") or "").strip()
        if ncl:
            out.append(ncl)
        ns = card.get("next_signals") if isinstance(card.get("next_signals"), list) else []
        for s in ns[:2]:
            ss = str(s or "").strip()
            if ss:
                out.append(ss)
        out = [x for x in _unique_list(out) if str(x).strip()]
        return out[:3] or ["후속 기사/공식 발표에서 사실관계 확인"]

    def _similarity(a: Any, b: Any) -> float:
        sa = str(a or "").strip()
        sb = str(b or "").strip()
        if not sa or not sb:
            return 0.0
        ta = set(_tokenize(sa))
        tb = set(_tokenize(sb))
        if ta and tb:
            inter = len(ta.intersection(tb))
            tok = float(inter) / float(max(1, min(len(ta), len(tb))))
        else:
            tok = 0.0
        bg = _jaccard(_char_ngrams(sa, 2), _char_ngrams(sb, 2))
        return max(tok, bg)

    def _trim_line(s: Any, max_len: int = 160) -> str:
        t = re.sub(r"\s+", " ", str(s or "")).strip()
        return t[:max_len].rstrip() if len(t) > max_len else t

    def _market_context_template(raw: Dict[str, Any]) -> str:
        category = str(raw.get("category") or "").strip()
        theme = str(raw.get("theme") or "").strip()
        h = f"{category} {theme} {str(raw.get('headline') or '')}".lower()
        if any(k in h for k in ["관세", "무역", "외교", "정책", "정부", "트럼프", "중국", "미국"]):
            return "정책/대외 변수 변화는 환율과 수출주 심리 변동성을 키울 수 있어 후속 확인이 중요합니다."
        if any(k in h for k in ["cpi", "ppi", "고용", "금리", "연준", "경제지표", "물가"]):
            return "지표 결과와 시장 기대치 차이가 금리·환율·주식시장 방향성에 영향을 줄 수 있습니다."
        if any(k in h for k in ["반도체", "ai", "테크", "실적", "가이던스", "기업"]):
            return "업종/기업 이슈는 실적 기대와 밸류에이션 재평가를 통해 섹터 흐름에 영향을 줄 수 있습니다."
        return "관련 지표/정책/심리 변화가 시장 변동성 또는 업종 흐름에 영향을 줄 수 있습니다."

    def _default_checks_for_card(raw: Dict[str, Any]) -> List[str]:
        category = str(raw.get("category") or "").strip()
        theme = str(raw.get("theme") or "").strip()
        h = f"{category} {theme} {str(raw.get('headline') or '')}".lower()
        if any(k in h for k in ["관세", "무역", "외교", "정책", "정부", "트럼프", "중국", "미국"]):
            return [
                "정부/당국 공식 발표 문구 변화",
                "실제 조치 범위와 시행 시점",
                "환율·수출주·지수 반응 확산 여부",
            ]
        if any(k in h for k in ["cpi", "ppi", "고용", "금리", "연준", "경제지표", "물가"]):
            return [
                "발표치와 시장 기대치 차이",
                "금리·환율 초기 반응 방향",
                "장중 반응이 장마감까지 유지되는지",
            ]
        if any(k in h for k in ["실적", "가이던스", "기업", "반도체", "ai"]):
            return [
                "실적/가이던스의 핵심 수치 변화",
                "동종 업종/관련 공급망 반응",
                "발표 후 거래량·주가 반응 지속성",
            ]
        return [
            "후속 기사에서 사실관계 재확인",
            "공식 발표/원문 데이터 공개 여부",
            "시장 반응이 단기 이슈인지 지속 흐름인지",
        ]

    def _default_action_hint(raw: Dict[str, Any]) -> str:
        category = str(raw.get("category") or "").strip()
        theme = str(raw.get("theme") or "").strip()
        h = f"{category} {theme} {str(raw.get('headline') or '')}".lower()
        if any(k in h for k in ["관세", "무역", "외교", "정책", "정부", "트럼프", "중국", "미국"]):
            return "공식 발표 전에는 비중 급변보다 분할 대응과 확인 신호 점검이 안전할 수 있습니다."
        if any(k in h for k in ["cpi", "ppi", "고용", "금리", "연준", "경제지표", "물가"]):
            return "결과 확인 전에는 방향 단정보다 발표치와 초기 시장 반응을 함께 확인하는 접근이 좋습니다."
        if any(k in h for k in ["실적", "가이던스", "기업", "반도체", "ai"]):
            return "헤드라인보다 가이던스·수치 변화와 업종 확산 여부를 확인한 뒤 대응하는 편이 좋습니다."
        return "확인 전에는 비중 급변보다 분할 대응/관찰 중심이 안전할 수 있습니다."

    def _make_distinct_slots(raw: Dict[str, Any], what_happened: str, why_important: str, impact_path: str, checks: List[str], action_hint: str) -> Dict[str, Any]:
        ws = raw.get("what_happened_struct") if isinstance(raw.get("what_happened_struct"), dict) else {}
        debug_flags: Dict[str, Any] = {
            "why_rewritten": False,
            "why_template_used": False,
            "impact_rewritten": False,
            "impact_template_used": False,
            "checks_filtered_removed": 0,
            "checks_fallback_used": False,
            "hint_rewritten": False,
            "hint_template_used": False,
        }
        original_why = _trim_line(why_important or "")
        original_impact = _trim_line((impact_path or "").replace("->", "→"), 120)
        original_checks = [ _trim_line(q, 90) for q in (checks or [])[:5] if _trim_line(q, 90) ]
        original_hint = _trim_line(str(action_hint or "").replace("대응 힌트:", "").strip(), 120)
        why = _trim_line(why_important or "")
        if not why:
            why = _market_context_template(raw)
            debug_flags["why_rewritten"] = True
            debug_flags["why_template_used"] = True
        if _similarity(why, what_happened) >= 0.62:
            why = _market_context_template(raw)
            debug_flags["why_rewritten"] = True
            debug_flags["why_template_used"] = True
        if _similarity(why, what_happened) >= 0.62:
            why = "시장 심리와 자금 흐름 변화 가능성을 가늠하는 신호라 후속 확인이 중요합니다."
            debug_flags["why_rewritten"] = True

        impact = _trim_line(impact_path or "", 120).replace("->", "→")
        if "→" not in impact:
            if ws:
                left = _trim_line(ws.get("action") or "이슈 변화", 28)
                mid = _trim_line(ws.get("impact") or "심리/지표 변화", 28)
                impact = f"{left} → {mid} → 관련 자산/섹터 반응 확인"
            else:
                impact = "이슈 변화 → 심리/지표 변화 → 가격/섹터 반응 확인"
            debug_flags["impact_rewritten"] = True
            debug_flags["impact_template_used"] = True
        if _similarity(impact, what_happened) >= 0.58 or _similarity(impact, why) >= 0.66:
            if ws:
                left = _trim_line(ws.get("action") or "정책/이슈 변화", 28)
                mid = _trim_line(ws.get("impact") or "변동성/심리 변화", 28)
                impact = f"{left} → {mid} → 지수/환율/업종 반응 점검"
            else:
                impact = "이슈 확인 → 위험선호 변화 → 지수/환율/업종 반응 점검"
            debug_flags["impact_rewritten"] = True
            debug_flags["impact_template_used"] = True

        filtered_checks: List[str] = []
        for q in (checks or [])[:5]:
            qt = _trim_line(q, 90)
            if not qt:
                continue
            if _similarity(qt, what_happened) >= 0.62:
                debug_flags["checks_filtered_removed"] = int(debug_flags.get("checks_filtered_removed", 0)) + 1
                continue
            if _similarity(qt, why) >= 0.68:
                debug_flags["checks_filtered_removed"] = int(debug_flags.get("checks_filtered_removed", 0)) + 1
                continue
            if _similarity(qt, impact) >= 0.68:
                debug_flags["checks_filtered_removed"] = int(debug_flags.get("checks_filtered_removed", 0)) + 1
                continue
            filtered_checks.append(qt)
        filtered_checks = _unique_list(filtered_checks)[:3]
        if len(filtered_checks) < 2:
            defaults = _default_checks_for_card(raw)
            debug_flags["checks_fallback_used"] = True
            for q in defaults:
                if len(filtered_checks) >= 3:
                    break
                if any(_similarity(q, x) >= 0.72 for x in filtered_checks):
                    continue
                filtered_checks.append(q)
        filtered_checks = filtered_checks[:3]

        hint = _trim_line(str(action_hint or "").replace("대응 힌트:", "").strip(), 120)
        if not hint or _similarity(hint, what_happened) >= 0.55 or _similarity(hint, why) >= 0.65 or _similarity(hint, impact) >= 0.65:
            hint = _default_action_hint(raw)
            debug_flags["hint_rewritten"] = True
            debug_flags["hint_template_used"] = True
        if any(_similarity(hint, q) >= 0.7 for q in filtered_checks):
            hint = _default_action_hint(raw)
            debug_flags["hint_rewritten"] = True
            debug_flags["hint_template_used"] = True

        slot_similarity = {
            "orig_why_vs_what": round(_similarity(original_why, what_happened), 2),
            "final_why_vs_what": round(_similarity(why, what_happened), 2),
            "orig_impact_vs_what": round(_similarity(original_impact, what_happened), 2),
            "final_impact_vs_what": round(_similarity(impact, what_happened), 2),
            "final_impact_vs_why": round(_similarity(impact, why), 2),
            "orig_hint_vs_what": round(_similarity(original_hint, what_happened), 2),
            "final_hint_vs_what": round(_similarity(hint, what_happened), 2),
        }
        quality_notes: List[str] = []
        if debug_flags["why_rewritten"]:
            quality_notes.append("why_important 재구성")
        if debug_flags["impact_rewritten"]:
            quality_notes.append("market_impact_path 재구성")
        if int(debug_flags.get("checks_filtered_removed", 0)) > 0:
            quality_notes.append(f"중복 체크포인트 제거 {int(debug_flags.get('checks_filtered_removed', 0))}건")
        if debug_flags["checks_fallback_used"]:
            quality_notes.append("체크포인트 템플릿 보강")
        if debug_flags["hint_rewritten"]:
            quality_notes.append("action_hint 재구성")

        return {
            "why_important": why,
            "market_impact_path": impact,
            "what_to_check_next": filtered_checks or _default_checks_for_card(raw)[:3],
            "action_hint": hint,
            "slot_debug": {
                "slot_similarity": slot_similarity,
                "flags": debug_flags,
                "notes": quality_notes,
                "original_samples": {
                    "why_important": original_why[:120],
                    "market_impact_path": original_impact[:120],
                    "action_hint": original_hint[:120],
                    "check_count_before": len(original_checks),
                },
            },
        }

    item_rows: List[Dict[str, Any]] = []
    for i, raw in enumerate(cards):
        if not isinstance(raw, dict):
            continue
        headline = str(raw.get("headline") or f"뉴스 {i+1}").strip()
        what_happened = _what_line(raw)
        why_important = str(raw.get("why_important") or raw.get("insight") or "").strip()
        if not why_important:
            why_important = _market_context_template(raw)
        ws = raw.get("what_happened_struct") if isinstance(raw.get("what_happened_struct"), dict) else {}
        if ws:
            impact_path = f"{str(ws.get('action') or '이슈 변화')} → {str(ws.get('impact') or '시장 반응')}"
        else:
            impact_path = str(raw.get("insight") or "").strip() or "이슈 확인 → 심리 변화 → 가격/섹터 반응 확인"
        links = _resolve_links(raw)
        action_hint = ""
        next_checks = raw.get("next_checks") if isinstance(raw.get("next_checks"), list) else []
        for c in next_checks:
            if isinstance(c, dict) and str(c.get("action") or "").strip():
                action_hint = str(c.get("action") or "").strip()
                break
        if not action_hint:
            insight = str(raw.get("insight") or "").strip()
            action_hint = f"대응 힌트: {insight}" if insight else "확인 전에는 비중 급변보다 분할 대응/관찰 중심이 안전합니다."
        slot_fix = _make_distinct_slots(raw, what_happened, why_important, impact_path, _checks(raw), action_hint)
        tokens = _tokenize(f"{headline} {what_happened}")
        item_rows.append(
            {
                "idx": i,
                "headline": headline,
                "headline_norm": _norm(headline),
                "what_happened": what_happened,
                "what_norm": _norm(what_happened),
                "why_important": slot_fix["why_important"],
                "market_impact_path": slot_fix["market_impact_path"],
                "what_to_check_next": slot_fix["what_to_check_next"],
                "action_hint": slot_fix["action_hint"],
                "slot_debug": slot_fix.get("slot_debug") if isinstance(slot_fix, dict) else {},
                "confidence": str(raw.get("confidence") or "medium").lower(),
                "sources": links,
                "source_line": str(raw.get("source_line") or f"출처 {raw.get('evidence_count') or len(links) or '-'}개"),
                "evidence_refs": [int(x) for x in (raw.get("evidence_ids") or []) if str(x).isdigit()][:8],
                "tokens": tokens,
                "token_set": set(tokens),
                "headline_bigrams": _char_ngrams(headline, 2),
                "what_bigrams": _char_ngrams(what_happened, 2),
                "entity_tokens": set(_extract_entityish_tokens(headline)),
                "dedupe_seed": _norm(headline)[:80],
                "category": str(raw.get("category") or "").strip(),
                "theme_hint": str(raw.get("theme") or raw.get("category") or "").strip(),
            }
        )

    def _token_overlap_ratio(a: set, b: set) -> float:
        if not a or not b:
            return 0.0
        inter = len(a.intersection(b))
        denom = max(1, min(len(a), len(b)))
        return float(inter) / float(denom)

    def _same_story(a: Dict[str, Any], b: Dict[str, Any]) -> bool:
        seed_a = str(a.get("dedupe_seed") or "")
        seed_b = str(b.get("dedupe_seed") or "")
        if seed_a and seed_b and (seed_a[:24] in seed_b or seed_b[:24] in seed_a):
            return True

        tok_ratio = _token_overlap_ratio(a.get("token_set") or set(), b.get("token_set") or set())
        head_j = _jaccard(a.get("headline_bigrams") or set(), b.get("headline_bigrams") or set())
        what_j = _jaccard(a.get("what_bigrams") or set(), b.get("what_bigrams") or set())
        ent_overlap = len((a.get("entity_tokens") or set()).intersection(b.get("entity_tokens") or set()))
        same_cat = str(a.get("category") or "") and str(a.get("category") or "") == str(b.get("category") or "")
        same_theme = str(a.get("theme_hint") or "") and str(a.get("theme_hint") or "") == str(b.get("theme_hint") or "")

        if tok_ratio >= 0.75:
            return True
        if head_j >= 0.72 and (same_cat or same_theme or ent_overlap >= 1):
            return True
        if head_j >= 0.58 and what_j >= 0.58 and (same_cat or ent_overlap >= 1):
            return True
        if what_j >= 0.72 and ent_overlap >= 1:
            return True
        if tok_ratio >= 0.5 and head_j >= 0.5 and ent_overlap >= 2:
            return True
        return False

    groups: List[Dict[str, Any]] = []
    for it in item_rows:
        target = None
        for g in groups:
            if _same_story(g.get("primary") or {}, it):
                target = g
                break
        if target is None:
            target = {
                "id": f"g_{len(groups)+1}",
                "items": [],
                "primary": it,
                "token_set": set(it.get("token_set") or set()),
            }
            groups.append(target)
        target["items"].append(it)
        target["token_set"] = set(target.get("token_set") or set()).union(it.get("token_set") or set())
        target.setdefault("headline_bigrams", set())
        target.setdefault("what_bigrams", set())
        target.setdefault("entity_tokens", set())
        target["headline_bigrams"] = set(target.get("headline_bigrams") or set()).union(it.get("headline_bigrams") or set())
        target["what_bigrams"] = set(target.get("what_bigrams") or set()).union(it.get("what_bigrams") or set())
        target["entity_tokens"] = set(target.get("entity_tokens") or set()).union(it.get("entity_tokens") or set())

        def _score(x: Dict[str, Any]) -> int:
            conf = str(x.get("confidence") or "medium")
            base = 100 if conf == "high" else 60 if conf == "medium" else 30
            return base + len(x.get("sources") or [])

        if _score(it) > _score(target.get("primary") or {}):
            target["primary"] = it

    out_cards: List[Dict[str, Any]] = []
    for i, g in enumerate(groups[:8], start=1):
        primary = g.get("primary") or {}
        items_g = g.get("items") if isinstance(g.get("items"), list) else []
        merged_count = max(0, len(items_g) - 1)
        merged_items_preview: List[Dict[str, Any]] = []
        primary_idx = primary.get("idx")
        for x in items_g:
            if not isinstance(x, dict):
                continue
            if x.get("idx") == primary_idx:
                continue
            merged_items_preview.append(
                {
                    "headline": str(x.get("headline") or "-"),
                    "source_line": str(x.get("source_line") or "-"),
                    "confidence": str(x.get("confidence") or "medium"),
                }
            )
        merged_items_preview = merged_items_preview[:5]
        sources: List[Dict[str, str]] = []
        seen_src = set()
        for x in items_g:
            for s in (x.get("sources") or []):
                if not isinstance(s, dict):
                    continue
                url = str(s.get("url") or "").strip()
                if not url or url in seen_src:
                    continue
                seen_src.add(url)
                sources.append({"outlet": str(s.get("outlet") or ""), "url": url})
                if len(sources) >= 5:
                    break
            if len(sources) >= 5:
                break
        all_checks = _unique_list(
            [q for x in items_g for q in (x.get("what_to_check_next") or []) if str(q).strip()]
        )[:3]
        cluster_id = f"cluster_{i}"
        theme_hint = str(primary.get("theme_hint") or "")
        if theme_hint:
            theme_slug = re.sub(r"\s+", "_", _norm(theme_hint))[:24]
            cluster_id = f"theme_{theme_slug or i}"
        out_cards.append(
            {
                "card_id": f"news_{i}",
                "cluster_id": cluster_id,
                "rank": i,
                "headline": str(primary.get("headline") or "-"),
                "what_happened": str(primary.get("what_happened") or "-"),
                "why_important": str(primary.get("why_important") or "-"),
                "market_impact_path": str(primary.get("market_impact_path") or "-"),
                "what_to_check_next": all_checks or list(primary.get("what_to_check_next") or []),
                "action_hint": str(primary.get("action_hint") or "-"),
                "key_fact": str(primary.get("what_happened") or "-"),
                "why_now": str(primary.get("why_important") or "-"),
                "connect_to": str(primary.get("market_impact_path") or "-"),
                "checkpoints": all_checks or list(primary.get("what_to_check_next") or []),
                "how_to_read": _friendly_card_read_line(primary),
                "watch_line": _friendly_watch_line(primary, all_checks),
                "slot_debug": primary.get("slot_debug") if isinstance(primary.get("slot_debug"), dict) else {},
                "confidence": str(primary.get("confidence") or "medium"),
                "dedupe": {
                    "group_id": str(g.get("id") or f"g_{i}"),
                    "is_primary": True,
                    "merged_count": merged_count,
                    "merged_items_preview": merged_items_preview,
                },
                "sources": sources,
                "source_line": str(primary.get("source_line") or "-"),
                "evidence_refs": _unique_list([eid for x in items_g for eid in (x.get("evidence_refs") or [])])[:8],
            }
        )

    cluster_map: Dict[str, List[Dict[str, Any]]] = {}
    for c in out_cards:
        cluster_map.setdefault(str(c.get("cluster_id") or "cluster"), []).append(c)
    clusters = []
    for cid, vals in list(cluster_map.items())[:8]:
        first = vals[0] if vals else {}
        clusters.append(
            {
                "cluster_id": cid,
                "title": str(first.get("headline") or cid)[:28],
                "why_it_matters": str(first.get("why_important") or "")[:80],
                "item_count": len(vals),
                "priority": "high" if any(str(v.get("confidence") or "") == "high" for v in vals) else "normal",
            }
        )

    covered_themes = stats.get("covered_themes") if isinstance(stats.get("covered_themes"), list) else []
    covered_categories = stats.get("covered_categories") if isinstance(stats.get("covered_categories"), list) else []
    cluster_titles = [str(c.get("headline") or "").strip() for c in out_cards[:3] if str(c.get("headline") or "").strip()]
    if structured_items:
        friend_brief_lines = [
            f"{idx}. {str(item.get('headline') or '').strip()}\n{str(item.get('conclusion') or '').strip()}"
            for idx, item in enumerate(structured_items[:3], start=1)
            if isinstance(item, dict) and str(item.get("headline") or "").strip() and str(item.get("conclusion") or "").strip()
        ]
    else:
        friend_brief_lines = _build_friend_style_news_lines(
            final_cards=out_cards,
            covered_categories=covered_categories,
            covered_themes=covered_themes,
        )
    if covered_themes:
        one_liner = f"오늘 뉴스는 {', '.join([str(x) for x in covered_themes[:3]])} 쪽으로 보면 됩니다."
    elif covered_categories:
        one_liner = f"오늘 뉴스는 {', '.join([str(x) for x in covered_categories[:3]])} 흐름을 같이 보는 편이 이해가 쉽습니다."
    else:
        one_liner = "오늘 뉴스는 기사 하나씩보다 전체 흐름으로 묶어서 보는 편이 낫습니다."
    if structured_items:
        big_picture_lines = _unique_list(
            [str(item.get("why_important") or "").strip() for item in structured_items[:3] if str(item.get("why_important") or "").strip()]
        )[:3]
        top_checks = _unique_list([str(item.get("checkpoint") or "").strip() for item in structured_items[:3] if str(item.get("checkpoint") or "").strip()])[:3]
    else:
        big_picture_lines = _unique_list(
            [str(c.get("how_to_read") or "").strip() for c in out_cards[:3] if str(c.get("how_to_read") or "").strip()]
        )[:3]
        top_checks = _unique_list([q for c in out_cards for q in (c.get("what_to_check_next") or [])])[:3]
    return {
        "schema_version": "news_digest_v2",
        "date_kst": date_kst,
        "summary": {
            "one_liner": one_liner,
            "market_context": (
                f"겉으로는 {' / '.join(cluster_titles[:3])}처럼 따로 보여도, "
                "실제로는 같은 흐름 안에서 이어지는 뉴스로 보면 됩니다."
                if cluster_titles
                else "개별 기사보다 서로 연결되는 흐름으로 같이 보는 편이 맞습니다."
            ),
            "big_picture_lines": big_picture_lines,
            "what_to_watch_now": top_checks,
            "friend_brief_lines": friend_brief_lines,
        },
        "clusters": clusters,
        "cards": out_cards,
        "dedupe_report": {
            "input_items": len(cards),
            "output_cards": len(out_cards),
            "merged_duplicates": max(0, len(cards) - len(out_cards)),
        },
    }


async def run_analysis(command: str, pinned: str) -> str:
    evidence = {"pinned": pinned or "", "last_news_summary": _SESSION_CACHE.get("last_news_summary", "")}
    prompt = (
        f"질문: {command}\n"
        f"근거:\n{json.dumps(evidence, ensure_ascii=False)}\n\n"
        "요구사항:\n"
        "1) 한국어로만 답변\n"
        "2) 연관성/유사사례/차이점을 구분\n"
        "3) 근거가 빈약하면 부족하다고 명시\n"
    )
    ans = await call_role("reasoner", [{"role": "user", "content": prompt}], temperature=0.2)
    if _has_english_lead(ans):
        ans = await call_role(
            "learner",
            [{"role": "system", "content": "항상 한국어로만 답하라."}, {"role": "user", "content": ans}],
            temperature=0.1,
        )
    return ans


def _legacy_idea_card_from_text(idx: int, title: str, thesis: str) -> Dict[str, Any]:
    return {
        "id": idx,
        "title": title,
        "thesis": thesis,
        "lens_combo": [],
        "economic_channels": [],
        "news_cluster_ids": [],
        "asset_mapping": [],
        "past_anchor": "-",
        "tests": [],
    }


def _ragas_contexts_from_news(news_out: Dict[str, Any], limit: int = 6) -> List[str]:
    rows = news_out.get("evidence_rows", []) or []
    out: List[str] = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        title = str(row.get("title", "")).strip()
        outlet = str(row.get("outlet", "")).strip()
        snippet = str(row.get("snippet", "")).strip()
        merged = " | ".join([x for x in [title, outlet, snippet] if x])
        if merged:
            out.append(merged[:500])
        if len(out) >= limit:
            break
    return out


def _ragas_contexts_from_emergence_payload(payload: Dict[str, Any], limit: int = 6) -> List[str]:
    out: List[str] = []
    for cl in payload.get("clusters", []) or []:
        if not isinstance(cl, dict):
            continue
        topic = str(cl.get("topic", "")).strip()
        facts = cl.get("facts", []) or []
        fact_line = ""
        if isinstance(facts, list) and facts:
            first = facts[0]
            if isinstance(first, dict):
                fact_line = str(first.get("claim", "")).strip()
            else:
                fact_line = str(first).strip()
        merged = " | ".join([x for x in [topic, fact_line] if x])
        if merged:
            out.append(merged[:500])
        if len(out) >= limit:
            break
    return out


# ---------------------------
# Learning / Growth Tracking (MVP)
# ---------------------------
def _learning_now_iso() -> str:
    return datetime.now().isoformat(timespec="seconds")


def _learning_ensure_dir() -> None:
    LEARNING_DATA_DIR.mkdir(parents=True, exist_ok=True)


def _learning_normalize_query(text: str) -> str:
    s = (text or "").strip().lower()
    s = re.sub(r"\s+", " ", s)
    return s[:240]


def _learning_text_hash(text: str) -> str:
    return hashlib.sha1((text or "").encode("utf-8")).hexdigest()[:12]


def _learning_extract_answer_text(resp: RunResp) -> str:
    payload = resp.payload if isinstance(resp.payload, dict) else {}
    text = payload.get("chat_answer") or resp.answer_markdown or ""
    return str(text or "")


def _learning_detect_reuse(command: str) -> List[str]:
    ids: List[str] = []
    lower = (command or "").lower()
    if _contains_any(lower, ["방금 뉴스", "직전 뉴스", "그 뉴스", "위 뉴스"]) and _SESSION_CACHE.get("last_news_summary"):
        ids.append("last_news_summary")
    if _contains_any(lower, ["방금 창발", "직전 창발", "위 결과", "이전 결과"]) and _SESSION_CACHE.get("last_emergence_summary"):
        ids.append("last_emergence_summary")
    return ids


def _learning_guard_checks(resp: RunResp) -> Dict[str, Any]:
    payload = resp.payload if isinstance(resp.payload, dict) else {}
    checks: List[tuple[str, bool]] = [
        ("answer_present", bool((resp.answer_markdown or "").strip())),
        ("payload_present", isinstance(payload, dict)),
        ("chat_answer_present", bool(str(payload.get("chat_answer", "")).strip())),
        ("intent_consistent", str(payload.get("intent", resp.intent)) == str(resp.intent)),
    ]
    if resp.intent == "emergence":
        checks.append(("ideas_or_clusters", bool((payload.get("ideas") or payload.get("clusters")))))
        checks.append(("audit_field_present", "audit" in payload))
    elif resp.intent == "news":
        news_digest = payload.get("news_digest") if isinstance(payload.get("news_digest"), dict) else {}
        cards = news_digest.get("cards") if isinstance(news_digest, dict) else []
        checks.append(("news_cards_present", isinstance(cards, list) and len(cards) > 0))

    passed = [name for name, ok in checks if ok]
    failed = [name for name, ok in checks if not ok]
    return {"pass": len(passed), "fail": len(failed), "checks": checks, "failed_names": failed}


def _learning_score(resp: RunResp) -> float:
    payload = resp.payload if isinstance(resp.payload, dict) else {}
    debug = resp.debug if isinstance(resp.debug, dict) else {}
    score = 0.7
    if resp.intent == "emergence":
        score = 0.78
        if bool(payload.get("audit")):
            score += 0.06
        if bool((payload.get("ideas") or [])):
            score += 0.03
        if bool(debug.get("audit_skipped")):
            score -= 0.08
    elif resp.intent == "news":
        score = 0.62
        nd = payload.get("news_digest") if isinstance(payload.get("news_digest"), dict) else {}
        cards = nd.get("cards") if isinstance(nd, dict) else []
        stats = nd.get("stats") if isinstance(nd, dict) else {}
        quality = stats.get("quality_metrics") if isinstance(stats, dict) else {}
        if isinstance(quality, dict) and quality:
            score += min(0.13, float(quality.get("structure_coverage_ratio", 0.0) or 0.0) * 0.13)
            score += min(0.14, float(quality.get("keyword_coverage_ratio", 0.0) or 0.0) * 0.14)
            score += min(0.10, float(quality.get("conclusion_useful_ratio", 0.0) or 0.0) * 0.10)
            score += min(0.08, float(quality.get("item_distinct_ratio", 0.0) or 0.0) * 0.08)
            score += min(0.06, float(quality.get("overall_quality_score", 0.0) or 0.0) * 0.06)
            score -= min(0.12, float(quality.get("duplicate_ratio", 0.0) or 0.0) * 0.12)
            score -= min(0.12, float(quality.get("generic_ratio", 0.0) or 0.0) * 0.12)
        if isinstance(cards, list) and cards:
            high_conf = sum(1 for c in cards if isinstance(c, dict) and str(c.get("confidence", "")).lower() == "high")
            score += min(0.05, high_conf * 0.015)
    elif resp.intent == "analysis":
        score = 0.75

    dqg = debug.get("data_quality_gate") if isinstance(debug.get("data_quality_gate"), dict) else {}
    dqg_warn = int(dqg.get("warning_total", 0) or 0)
    dqg_err = int(dqg.get("error_total", 0) or 0)
    if dqg_warn > 0:
        score -= min(0.06, dqg_warn * 0.01)
    if dqg_err > 0:
        score -= min(0.12, dqg_err * 0.03)
    return round(max(0.0, min(0.99, score)), 2)


def _learning_uncertainty(resp: RunResp) -> Dict[str, Any]:
    payload = resp.payload if isinstance(resp.payload, dict) else {}
    debug = resp.debug if isinstance(resp.debug, dict) else {}
    reasons: List[str] = []
    level = "low"

    if resp.intent == "emergence" and bool(debug.get("audit_skipped")):
        level = "medium"
        reasons.append("audit_skipped")
    dqg = debug.get("data_quality_gate") if isinstance(debug.get("data_quality_gate"), dict) else {}
    if int(dqg.get("error_total", 0) or 0) > 0:
        level = "high"
        reasons.append("data_quality_error")
    elif int(dqg.get("warning_total", 0) or 0) > 0 and level == "low":
        level = "medium"
        reasons.append("data_quality_warning")
    if resp.intent == "chat":
        refs = _learning_detect_reuse(str(payload.get("chat_answer", "")))
        if refs:
            reasons.extend(refs[:1])
    return {"level": level, "reasons": reasons}


def _learning_storage_stats() -> Dict[str, Any]:
    _learning_ensure_dir()
    LEARNING_ARCHIVE_DIR.mkdir(parents=True, exist_ok=True)
    total_bytes = 0
    file_count = 0
    archive_bytes = 0
    for p in LEARNING_DATA_DIR.rglob("*"):
        try:
            if p.is_file():
                file_count += 1
                size = p.stat().st_size
                total_bytes += size
                if p.suffix == ".gz" and LEARNING_ARCHIVE_DIR in p.parents:
                    archive_bytes += size
        except Exception:
            continue
    event_count = 0
    if LEARNING_EVENTS_PATH.exists():
        try:
            with LEARNING_EVENTS_PATH.open("r", encoding="utf-8") as f:
                for _ in f:
                    event_count += 1
        except Exception:
            event_count = 0
    usage_ratio = (total_bytes / LEARNING_STORAGE_BUDGET_BYTES) if LEARNING_STORAGE_BUDGET_BYTES > 0 else 0.0
    warm_days = 0
    if LEARNING_WARM_SUMMARY_PATH.exists():
        try:
            warm_obj = json.loads(LEARNING_WARM_SUMMARY_PATH.read_text(encoding="utf-8"))
            if isinstance(warm_obj, dict):
                warm_days = len([k for k, v in warm_obj.items() if isinstance(v, dict)])
        except Exception:
            warm_days = 0
    return {
        "total_bytes": total_bytes,
        "budget_bytes": LEARNING_STORAGE_BUDGET_BYTES,
        "usage_ratio": round(usage_ratio, 4),
        "file_count": file_count,
        "event_count": event_count,
        "archive_bytes": archive_bytes,
        "warm_days": warm_days,
        "retention": {
            "detailed_days": LEARNING_DETAILED_RETENTION_DAYS,
            "summary_days": LEARNING_SUMMARY_RETENTION_DAYS,
        },
    }


def _learning_parse_ts(ts: Any) -> Optional[datetime]:
    if not isinstance(ts, str) or not ts.strip():
        return None
    try:
        return datetime.fromisoformat(ts)
    except Exception:
        return None


def _learning_read_warm_summary() -> Dict[str, Any]:
    if not LEARNING_WARM_SUMMARY_PATH.exists():
        return {}
    try:
        obj = json.loads(LEARNING_WARM_SUMMARY_PATH.read_text(encoding="utf-8"))
        return obj if isinstance(obj, dict) else {}
    except Exception:
        return {}


def _learning_write_warm_summary(obj: Dict[str, Any]) -> None:
    _learning_ensure_dir()
    LEARNING_WARM_SUMMARY_PATH.write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf-8")


def _learning_archive_rows(rows: List[Dict[str, Any]]) -> Dict[str, Any]:
    if not rows:
        return {"archived_rows": 0, "archived_bytes": 0}
    _learning_ensure_dir()
    LEARNING_ARCHIVE_DIR.mkdir(parents=True, exist_ok=True)
    grouped: Dict[str, List[Dict[str, Any]]] = {}
    for r in rows:
        ts = _learning_parse_ts(r.get("ts"))
        day = ts.date().isoformat() if ts else "unknown"
        grouped.setdefault(day, []).append(r)

    archived_bytes = 0
    for day, day_rows in grouped.items():
        gz_path = LEARNING_ARCHIVE_DIR / f"{day}.jsonl.gz"
        with gzip.open(gz_path, "at", encoding="utf-8") as gz:
            for r in day_rows:
                line = json.dumps(r, ensure_ascii=False, separators=(",", ":"))
                gz.write(line + "\n")
                archived_bytes += len((line + "\n").encode("utf-8"))

    warm = _learning_read_warm_summary()
    for day, day_rows in grouped.items():
        row = warm.get(day) if isinstance(warm.get(day), dict) else {}
        row.setdefault("date", day)
        row["events"] = int(row.get("events", 0) or 0) + len(day_rows)
        row["archived_rows"] = int(row.get("archived_rows", 0) or 0) + len(day_rows)
        scores = [float((x.get("quality") or {}).get("evaluator_score")) for x in day_rows if isinstance((x.get("quality") or {}), dict) and isinstance((x.get("quality") or {}).get("evaluator_score"), (int, float))]
        row["score_sum"] = float(row.get("score_sum", 0.0) or 0.0) + sum(scores)
        row["score_count"] = int(row.get("score_count", 0) or 0) + len(scores)
        row["runtime_knowledge_updates"] = int(row.get("runtime_knowledge_updates", 0) or 0) + sum(
            int(((x.get("runtime_learning") or {}).get("knowledge_updates", 0)) or 0) for x in day_rows if isinstance(x.get("runtime_learning"), dict)
        )
        row["runtime_reuse"] = int(row.get("runtime_reuse", 0) or 0) + sum(
            int(((x.get("runtime_learning") or {}).get("reuse_count", 0)) or 0) for x in day_rows if isinstance(x.get("runtime_learning"), dict)
        )
        row["dev_apply_events"] = int(row.get("dev_apply_events", 0) or 0) + sum(
            1
            for x in day_rows
            if isinstance(x.get("dev_learning"), dict) and int((x.get("dev_learning") or {}).get("devassist_apply_count", 0) or 0) > 0
        )
        row["dev_recover_events"] = int(row.get("dev_recover_events", 0) or 0) + sum(
            int((x.get("dev_learning") or {}).get("devassist_recover_count", 0) or 0)
            for x in day_rows
            if isinstance(x.get("dev_learning"), dict)
        )
        row["dev_suggest_events"] = int(row.get("dev_suggest_events", 0) or 0) + sum(
            int((x.get("dev_learning") or {}).get("devassist_suggest_count", 0) or 0)
            for x in day_rows
            if isinstance(x.get("dev_learning"), dict)
        )
        row["updated_at"] = _learning_now_iso()
        warm[day] = row

    # prune warm summaries beyond summary retention
    cutoff = datetime.now() - timedelta(days=max(1, LEARNING_SUMMARY_RETENTION_DAYS))
    for day in list(warm.keys()):
        try:
            if datetime.fromisoformat(day) < cutoff:
                del warm[day]
        except Exception:
            continue
    _learning_write_warm_summary(warm)
    return {"archived_rows": len(rows), "archived_bytes": archived_bytes}


def _learning_write_events(rows: List[Dict[str, Any]]) -> None:
    _learning_ensure_dir()
    with LEARNING_EVENTS_PATH.open("w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False, separators=(",", ":")) + "\n")


def _learning_maybe_compact() -> Dict[str, Any]:
    rows = _learning_read_events(limit=None)
    if not rows:
        return {"compacted": False}
    now = datetime.now()
    detailed_cutoff = now - timedelta(days=max(1, LEARNING_DETAILED_RETENTION_DAYS))
    stats = _learning_storage_stats()
    usage = float(stats.get("usage_ratio", 0.0) or 0.0)
    reasons: List[str] = []
    keep: List[Dict[str, Any]] = []
    drop: List[Dict[str, Any]] = []
    for r in rows:
        ts = _learning_parse_ts(r.get("ts"))
        if ts and ts < detailed_cutoff:
            drop.append(r)
        else:
            keep.append(r)
    if drop:
        reasons.append("retention")
    if usage >= LEARNING_COMPACT_WATERMARK_RATIO and len(keep) > LEARNING_MIN_KEEP_EVENTS:
        reasons.append("storage_watermark")
        if usage >= LEARNING_HARD_WATERMARK_RATIO:
            overflow = max(0, len(keep) - LEARNING_MIN_KEEP_EVENTS)
            if overflow > 0:
                drop.extend(keep[:overflow])
                keep = keep[overflow:]
                reasons.append("hard_cap")
    if not reasons or not drop:
        return {"compacted": False, "reasons": reasons}
    arch = _learning_archive_rows(drop)
    _learning_write_events(keep)
    return {
        "compacted": True,
        "reasons": reasons,
        "archived_rows": arch.get("archived_rows", 0),
        "archived_bytes": arch.get("archived_bytes", 0),
        "remaining_events": len(keep),
    }


def _learning_force_compact(keep_recent_events: Optional[int] = None) -> Dict[str, Any]:
    rows = _learning_read_events(limit=None)
    if not rows:
        return {"compacted": False, "reason": "no_events"}
    keep_n = int(keep_recent_events or LEARNING_MIN_KEEP_EVENTS)
    keep_n = max(50, min(5000, keep_n))
    if len(rows) <= keep_n:
        return {"compacted": False, "reason": "not_enough_events", "remaining_events": len(rows), "keep_recent_events": keep_n}
    drop = rows[:-keep_n]
    keep = rows[-keep_n:]
    arch = _learning_archive_rows(drop)
    _learning_write_events(keep)
    return {
        "compacted": True,
        "reasons": ["manual_force"],
        "archived_rows": arch.get("archived_rows", 0),
        "archived_bytes": arch.get("archived_bytes", 0),
        "remaining_events": len(keep),
        "keep_recent_events": keep_n,
    }


def _learning_compact_preview(force: bool = False, keep_recent_events: Optional[int] = None) -> Dict[str, Any]:
    rows = _learning_read_events(limit=None)
    total_rows = len(rows)
    if total_rows == 0:
        return {"ok": True, "preview": {"eligible_rows": 0, "estimated_archive_bytes": 0, "remaining_events": 0, "reason": "no_events"}}
    drop: List[Dict[str, Any]] = []
    keep: List[Dict[str, Any]] = []
    if force:
        keep_n = int(keep_recent_events or LEARNING_MIN_KEEP_EVENTS)
        keep_n = max(50, min(5000, keep_n))
        keep = rows[-keep_n:]
        drop = rows[:-keep_n]
        reasons = ["manual_force"] if drop else ["not_enough_events"]
    else:
        now = datetime.now()
        detailed_cutoff = now - timedelta(days=max(1, LEARNING_DETAILED_RETENTION_DAYS))
        stats = _learning_storage_stats()
        usage = float(stats.get("usage_ratio", 0.0) or 0.0)
        reasons: List[str] = []
        for r in rows:
            ts = _learning_parse_ts(r.get("ts"))
            if ts and ts < detailed_cutoff:
                drop.append(r)
            else:
                keep.append(r)
        if drop:
            reasons.append("retention")
        if usage >= LEARNING_COMPACT_WATERMARK_RATIO and len(keep) > LEARNING_MIN_KEEP_EVENTS:
            reasons.append("storage_watermark")
            if usage >= LEARNING_HARD_WATERMARK_RATIO:
                overflow = max(0, len(keep) - LEARNING_MIN_KEEP_EVENTS)
                if overflow > 0:
                    drop.extend(keep[:overflow])
                    keep = keep[overflow:]
                    reasons.append("hard_cap")
    est_bytes = 0
    for r in drop:
        try:
            est_bytes += len((json.dumps(r, ensure_ascii=False, separators=(",", ":")) + "\n").encode("utf-8"))
        except Exception:
            continue
    return {
        "ok": True,
        "preview": {
            "force": bool(force),
            "eligible_rows": len(drop),
            "estimated_archive_bytes": est_bytes,
            "remaining_events": len(keep),
            "total_events": total_rows,
            "keep_recent_events": int(keep_recent_events or LEARNING_MIN_KEEP_EVENTS) if force else None,
            "reasons": reasons,
        },
    }


def _learning_read_events(limit: Optional[int] = None) -> List[Dict[str, Any]]:
    if not LEARNING_EVENTS_PATH.exists():
        return []
    rows: List[Dict[str, Any]] = []
    try:
        with LEARNING_EVENTS_PATH.open("r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    obj = json.loads(line)
                except Exception:
                    continue
                if isinstance(obj, dict):
                    rows.append(obj)
    except Exception:
        return []
    if limit is not None and limit > 0:
        return rows[-limit:]
    return rows


def _learning_append_event(event: Dict[str, Any]) -> Dict[str, Any]:
    _learning_ensure_dir()
    # Two-pass size stamp so persisted event carries a near-exact event_size_bytes.
    size_bytes = 0
    for _ in range(3):
        if isinstance(event.get("storage"), dict):
            event["storage"]["event_size_bytes"] = int(size_bytes)
        line = json.dumps(event, ensure_ascii=False, separators=(",", ":"))
        encoded = (line + "\n").encode("utf-8")
        new_size = len(encoded)
        if new_size == size_bytes:
            break
        size_bytes = new_size
    with LEARNING_EVENTS_PATH.open("ab") as f:
        f.write(encoded)
    compact_meta = _learning_maybe_compact()
    return {"event_size_bytes": len(encoded), "compaction": compact_meta}


def _learning_avg_score(rows: List[Dict[str, Any]]) -> float:
    vals = [float(r.get("quality", {}).get("evaluator_score")) for r in rows if isinstance(r.get("quality"), dict) and isinstance(r.get("quality", {}).get("evaluator_score"), (int, float))]
    if not vals:
        return 0.0
    return round(sum(vals) / len(vals), 2)


def _learning_trends(days: int = 7) -> Dict[str, Any]:
    warm = _learning_read_warm_summary()
    rows = _learning_read_events(limit=800)
    bucket: Dict[str, Dict[str, Any]] = {}

    for day, row in warm.items():
        if not isinstance(row, dict):
            continue
        score_count = int(row.get("score_count", 0) or 0)
        score_sum = float(row.get("score_sum", 0.0) or 0.0)
        bucket[day] = {
            "date": day,
            "events": int(row.get("events", 0) or 0),
            "score_avg": round(score_sum / score_count, 2) if score_count > 0 else 0.0,
            "knowledge_updates": int(row.get("runtime_knowledge_updates", 0) or 0),
            "reuse": int(row.get("runtime_reuse", 0) or 0),
            "dev_apply": int(row.get("dev_apply_events", 0) or 0),
            "dev_recover": int(row.get("dev_recover_events", 0) or 0),
            "dev_suggest": int(row.get("dev_suggest_events", 0) or 0),
            "source": "warm",
        }

    for r in rows:
        ts = _learning_parse_ts(r.get("ts"))
        if not ts:
            continue
        day = ts.date().isoformat()
        b = bucket.get(day) or {
            "date": day, "events": 0, "score_sum_live": 0.0, "score_count_live": 0,
            "knowledge_updates": 0, "reuse": 0, "dev_apply": 0, "dev_recover": 0, "dev_suggest": 0, "source": "hot",
        }
        b["events"] = int(b.get("events", 0) or 0) + 1
        q = r.get("quality") if isinstance(r.get("quality"), dict) else {}
        if isinstance(q.get("evaluator_score"), (int, float)):
            b["score_sum_live"] = float(b.get("score_sum_live", 0.0) or 0.0) + float(q.get("evaluator_score"))
            b["score_count_live"] = int(b.get("score_count_live", 0) or 0) + 1
        rt = r.get("runtime_learning") if isinstance(r.get("runtime_learning"), dict) else {}
        b["knowledge_updates"] = int(b.get("knowledge_updates", 0) or 0) + int(rt.get("knowledge_updates", 0) or 0)
        b["reuse"] = int(b.get("reuse", 0) or 0) + int(rt.get("reuse_count", 0) or 0)
        dl = r.get("dev_learning") if isinstance(r.get("dev_learning"), dict) else {}
        b["dev_apply"] = int(b.get("dev_apply", 0) or 0) + int(dl.get("devassist_apply_count", 0) or 0)
        b["dev_recover"] = int(b.get("dev_recover", 0) or 0) + int(dl.get("devassist_recover_count", 0) or 0)
        b["dev_suggest"] = int(b.get("dev_suggest", 0) or 0) + int(dl.get("devassist_suggest_count", 0) or 0)
        bucket[day] = b

    out_rows: List[Dict[str, Any]] = []
    for day in sorted(bucket.keys())[-max(3, min(days, 30)):]:
        b = bucket[day]
        score_avg = b.get("score_avg")
        if not isinstance(score_avg, (int, float)) or score_avg == 0:
            sc = int(b.get("score_count_live", 0) or 0)
            score_avg = round(float(b.get("score_sum_live", 0.0) or 0.0) / sc, 2) if sc > 0 else 0.0
        out_rows.append(
            {
                "date": day,
                "events": int(b.get("events", 0) or 0),
                "score_avg": round(float(score_avg), 2),
                "knowledge_updates": int(b.get("knowledge_updates", 0) or 0),
                "reuse": int(b.get("reuse", 0) or 0),
                "dev_apply": int(b.get("dev_apply", 0) or 0),
                "dev_recover": int(b.get("dev_recover", 0) or 0),
                "dev_suggest": int(b.get("dev_suggest", 0) or 0),
                "source": str(b.get("source") or "mixed"),
            }
        )

    recent3 = out_rows[-3:]
    prev3 = out_rows[-6:-3]
    recent_avg = round(sum(float(x.get("score_avg", 0) or 0) for x in recent3) / len(recent3), 2) if recent3 else 0.0
    prev_avg = round(sum(float(x.get("score_avg", 0) or 0) for x in prev3) / len(prev3), 2) if prev3 else 0.0
    direction = "flat"
    delta = round(recent_avg - prev_avg, 2) if prev3 else 0.0
    if delta > 0.02:
        direction = "up"
    elif delta < -0.02:
        direction = "down"
    return {
        "days": out_rows,
        "summary": {
            "recent3_avg": recent_avg,
            "prev3_avg": prev_avg,
            "delta": delta,
            "direction": direction,
        },
    }


def _learning_build_snapshot(rows: List[Dict[str, Any]]) -> Dict[str, Any]:
    recent = rows[-20:]
    prev = rows[-40:-20]
    recent_avg = _learning_avg_score(recent)
    prev_avg = _learning_avg_score(prev)
    delta = round(recent_avg - prev_avg, 2) if prev else 0.0

    runtime_total = 0
    rule_total = 0
    reuse_total = 0
    for r in rows:
        rt = r.get("runtime_learning") if isinstance(r.get("runtime_learning"), dict) else {}
        runtime_total += int(rt.get("knowledge_updates", 0) or 0)
        rule_total += int(rt.get("rules_added", 0) or 0)
        reuse_total += int(rt.get("reuse_count", 0) or 0)
    storage = _learning_storage_stats()
    return {
        "engine": f"polymathpro_router:{POLYMATH_LLM_MODE}",
        "events": len(rows),
        "memory_points": runtime_total,
        "rules": rule_total,
        "eval_avg_recent20": recent_avg,
        "eval_delta_vs_prev20": delta,
        "reuse_total": reuse_total,
        "storage": storage,
    }


def _learning_changelog(limit: int = LEARNING_CHANGELOG_DEFAULT_LIMIT) -> List[Dict[str, Any]]:
    rows = _learning_read_events(limit=max(1, min(limit, 50)))
    out: List[Dict[str, Any]] = []
    for r in reversed(rows):
        q = r.get("quality") if isinstance(r.get("quality"), dict) else {}
        rt = r.get("runtime_learning") if isinstance(r.get("runtime_learning"), dict) else {}
        st = r.get("storage") if isinstance(r.get("storage"), dict) else {}
        out.append(
            {
                "event_id": r.get("event_id"),
                "ts": r.get("ts"),
                "intent": r.get("intent"),
                "command_norm": r.get("command_norm"),
                "command_preview": r.get("command_preview"),
                "evaluator_score": q.get("evaluator_score"),
                "guard_pass_fail": q.get("guard_pass_fail"),
                "knowledge_updates": rt.get("knowledge_updates"),
                "reuse_count": rt.get("reuse_count"),
                "storage_delta_bytes": st.get("event_size_bytes"),
            }
        )
    return out


def _learning_replay(query: str) -> Dict[str, Any]:
    rows = _learning_read_events(limit=300)
    if not rows:
        return {"ok": False, "message": "학습 이벤트가 아직 없습니다."}
    qn = _learning_normalize_query(query)
    matches = [r for r in rows if qn and str(r.get("command_norm", "")) == qn]
    target_rows = matches if len(matches) >= 2 else rows
    if len(target_rows) < 2:
        return {"ok": False, "message": "비교할 이전 스냅샷이 부족합니다."}
    newer = target_rows[-1]
    older = target_rows[-2]
    older_excerpt = str(older.get("answer_excerpt", "") or "")
    newer_excerpt = str(newer.get("answer_excerpt", "") or "")
    diff_lines = list(
        difflib.unified_diff(
            older_excerpt.splitlines(),
            newer_excerpt.splitlines(),
            fromfile=str(older.get("event_id", "older")),
            tofile=str(newer.get("event_id", "newer")),
            lineterm="",
        )
    )[:60]
    old_score = float((older.get("quality") or {}).get("evaluator_score", 0) or 0)
    new_score = float((newer.get("quality") or {}).get("evaluator_score", 0) or 0)
    return {
        "ok": True,
        "query": query or str(newer.get("command_preview", "")),
        "matched_exact": len(matches) >= 2,
        "older": {"event_id": older.get("event_id"), "ts": older.get("ts"), "score": round(old_score, 2)},
        "newer": {"event_id": newer.get("event_id"), "ts": newer.get("ts"), "score": round(new_score, 2)},
        "score_delta": round(new_score - old_score, 2),
        "diff_preview": "\n".join(diff_lines) if diff_lines else "(preview diff 없음)",
    }


def _learning_status_payload() -> Dict[str, Any]:
    rows = _learning_read_events(limit=300)
    snapshot = _learning_build_snapshot(rows)
    storage = snapshot.get("storage") if isinstance(snapshot.get("storage"), dict) else {}
    usage_ratio = float(storage.get("usage_ratio", 0.0) or 0.0)
    storage_health = {
        "usage_ratio": round(usage_ratio, 4),
        "level": "critical" if usage_ratio >= LEARNING_HARD_WATERMARK_RATIO else ("warn" if usage_ratio >= 0.8 else "ok"),
        "compact_watermark_ratio": LEARNING_COMPACT_WATERMARK_RATIO,
        "hard_watermark_ratio": LEARNING_HARD_WATERMARK_RATIO,
    }
    return {
        "ok": True,
        "generated_at": _learning_now_iso(),
        "snapshot": snapshot,
        "trends": _learning_trends(days=7),
        "storage_health": storage_health,
        "devassist_recover_stats": _learning_devassist_recover_stats(),
        "recent_changelog": _learning_changelog(limit=5),
    }


def _learning_status_text(data: Dict[str, Any]) -> str:
    snap = data.get("snapshot") if isinstance(data.get("snapshot"), dict) else {}
    trends = data.get("trends") if isinstance(data.get("trends"), dict) else {}
    trend_summary = trends.get("summary") if isinstance(trends.get("summary"), dict) else {}
    storage_health = data.get("storage_health") if isinstance(data.get("storage_health"), dict) else {}
    storage = snap.get("storage") if isinstance(snap.get("storage"), dict) else {}
    used_mb = round(float(storage.get("total_bytes", 0)) / (1024 * 1024), 2)
    budget_mb = round(float(storage.get("budget_bytes", 0)) / (1024 * 1024), 2)
    usage_pct = round(float(storage.get("usage_ratio", 0)) * 100, 1)
    return (
        "## Growth Status\n\n"
        f"- Engine: {snap.get('engine', '-')}\n"
        f"- Memory Points: {snap.get('memory_points', 0)}\n"
        f"- Rules: {snap.get('rules', 0)}\n"
        f"- Eval (recent20): {snap.get('eval_avg_recent20', 0)} "
        f"({snap.get('eval_delta_vs_prev20', 0):+})\n"
        f"- Reuse Total: {snap.get('reuse_total', 0)}\n"
        f"- Trend(3d): {trend_summary.get('direction', 'flat')} "
        f"(recent3 {trend_summary.get('recent3_avg', 0)} / prev3 {trend_summary.get('prev3_avg', 0)} / {trend_summary.get('delta', 0):+})\n"
        f"- Storage: {used_mb}MB / {budget_mb}MB ({usage_pct}%) · events={storage.get('event_count', 0)}\n"
        f"- Storage Health: {storage_health.get('level', 'ok')}\n"
        f"- Storage Tiers: warm_days={storage.get('warm_days', 0)} · archive={round(float(storage.get('archive_bytes', 0))/ (1024*1024), 2)}MB\n"
        f"- Retention: detailed {storage.get('retention', {}).get('detailed_days', LEARNING_DETAILED_RETENTION_DAYS)}d / "
        f"summary {storage.get('retention', {}).get('summary_days', LEARNING_SUMMARY_RETENTION_DAYS)}d\n"
    )


def _learning_changelog_text(rows: List[Dict[str, Any]]) -> str:
    if not rows:
        return "## Learning Changelog\n\n- 아직 기록이 없습니다."
    lines = ["## Learning Changelog", ""]
    for r in rows:
        gp = r.get("guard_pass_fail") if isinstance(r.get("guard_pass_fail"), dict) else {}
        lines.append(
            f"- {r.get('ts', '-')} | {r.get('intent', '-')} | score {r.get('evaluator_score', '-')}"
            f" | guard {gp.get('pass', 0)}/{(gp.get('pass', 0) + gp.get('fail', 0)) if gp else '-'}"
            f" | +knowledge {r.get('knowledge_updates', 0)} | reuse {r.get('reuse_count', 0)}"
            f" | +{r.get('storage_delta_bytes', 0)}B"
        )
        lines.append(f"  {str(r.get('command_preview', '') or '').strip()[:120]}")
    return "\n".join(lines)


def _learning_replay_text(data: Dict[str, Any]) -> str:
    if not data.get("ok"):
        return f"## Replay\n\n- {data.get('message', '비교 실패')}"
    older = data.get("older") if isinstance(data.get("older"), dict) else {}
    newer = data.get("newer") if isinstance(data.get("newer"), dict) else {}
    diff_preview = str(data.get("diff_preview", "") or "")
    return (
        "## Replay (Snapshot Compare)\n\n"
        f"- Query: {data.get('query', '-')}\n"
        f"- Match: {'exact' if data.get('matched_exact') else 'fallback(last two events)'}\n"
        f"- Older: {older.get('event_id', '-')} @ {older.get('ts', '-')} (score {older.get('score', '-')})\n"
        f"- Newer: {newer.get('event_id', '-')} @ {newer.get('ts', '-')} (score {newer.get('score', '-')})\n"
        f"- Score Delta: {data.get('score_delta', 0):+}\n\n"
        "```diff\n"
        f"{diff_preview[:3000]}\n"
        "```\n"
    )


def _learning_read_jsonl(path: Path, limit: int = 500) -> List[Dict[str, Any]]:
    if not path.exists():
        return []
    rows: List[Dict[str, Any]] = []
    try:
        with path.open("r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    obj = json.loads(line)
                except Exception:
                    continue
                if isinstance(obj, dict):
                    rows.append(obj)
    except Exception:
        return []
    return rows[-limit:] if limit > 0 else rows


def _learning_recent_devassist_signal(since_ts: Optional[str]) -> Dict[str, Any]:
    rows = _learning_read_jsonl(DEVASSIST_HISTORY_PATH, limit=500)
    if not rows:
        return {
            "activity_detected": False,
            "activity_type": "none",
            "bugs_fixed": 0,
            "tests": {"pass": 0, "fail": 0},
            "regressions_prevented": 0,
            "changed_modules": [],
            "risk_level": "low",
            "devassist_apply_count": 0,
            "devassist_rollback_count": 0,
            "recent_events": [],
        }
    since_dt = _learning_parse_ts(since_ts) if since_ts else None
    if since_dt is None:
        since_dt = datetime.now() - timedelta(hours=12)

    apply_count = 0
    rollback_count = 0
    recover_count = 0
    suggest_count = 0
    recover_cleaned_v34_total = 0
    recover_lm_load_ok_total = 0
    recover_lm_load_fail_total = 0
    recover_lm_cooldown_blocked_count = 0
    recover_lm_reachable_true_count = 0
    recover_lm_reachable_false_count = 0
    recover_action_counts: Dict[str, int] = {}
    recover_subaction_counts: Dict[str, int] = {}
    recover_action_outcomes: Dict[str, Dict[str, int]] = {}
    changed_modules: List[str] = []
    test_pass = 0
    test_fail = 0
    recent_events: List[Dict[str, Any]] = []
    tx_cache: Dict[str, Dict[str, Any]] = {}

    for row in rows:
        ts = _learning_parse_ts(row.get("ts"))
        if ts and ts < since_dt:
            continue
        event_type = str(row.get("event_type") or "")
        payload = row.get("payload") if isinstance(row.get("payload"), dict) else {}
        if event_type not in {"apply", "rollback", "recover", "proposal_saved"}:
            continue
        recent_events.append({"ts": row.get("ts"), "event_type": event_type, "payload": payload})
        if event_type == "recover":
            recover_count += 1
            act = str(payload.get("action") or "").strip()
            if act:
                recover_action_counts[act] = int(recover_action_counts.get(act, 0) or 0) + 1
                ao = recover_action_outcomes.get(act) if isinstance(recover_action_outcomes.get(act), dict) else {}
                ao.setdefault("runs", 0)
                ao.setdefault("success", 0)
                ao.setdefault("partial", 0)
                ao.setdefault("fail", 0)
                ao.setdefault("unknown", 0)
                ao["runs"] = int(ao.get("runs", 0) or 0) + 1
                lm_reach = payload.get("lmstudio_reachable")
                lm_ok = int(payload.get("lm_load_ok_count", 0) or 0)
                lm_fail = int(payload.get("lm_load_fail_count", 0) or 0)
                cooldown_blocked = bool(payload.get("lm_load_cooldown_blocked"))
                if act == "load_lmstudio_models":
                    if cooldown_blocked and lm_ok == 0 and lm_fail == 0:
                        ao["unknown"] = int(ao.get("unknown", 0) or 0) + 1
                    elif lm_ok > 0 and lm_fail == 0:
                        ao["success"] = int(ao.get("success", 0) or 0) + 1
                    elif lm_ok > 0 and lm_fail > 0:
                        ao["partial"] = int(ao.get("partial", 0) or 0) + 1
                    elif lm_fail > 0:
                        ao["fail"] = int(ao.get("fail", 0) or 0) + 1
                    else:
                        ao["unknown"] = int(ao.get("unknown", 0) or 0) + 1
                else:
                    if lm_reach is True:
                        ao["success"] = int(ao.get("success", 0) or 0) + 1
                    elif lm_reach is False:
                        ao["fail"] = int(ao.get("fail", 0) or 0) + 1
                    else:
                        ao["unknown"] = int(ao.get("unknown", 0) or 0) + 1
                recover_action_outcomes[act] = ao
            for sub in (payload.get("actions") or []):
                s = str(sub or "").strip()
                if not s:
                    continue
                recover_subaction_counts[s] = int(recover_subaction_counts.get(s, 0) or 0) + 1
            recover_cleaned_v34_total += int(payload.get("cleaned_v34_count", 0) or 0)
            recover_lm_load_ok_total += int(payload.get("lm_load_ok_count", 0) or 0)
            recover_lm_load_fail_total += int(payload.get("lm_load_fail_count", 0) or 0)
            if bool(payload.get("lm_load_cooldown_blocked")):
                recover_lm_cooldown_blocked_count += 1
            lm_reach = payload.get("lmstudio_reachable")
            if lm_reach is True:
                recover_lm_reachable_true_count += 1
            elif lm_reach is False:
                recover_lm_reachable_false_count += 1
            continue
        if event_type == "proposal_saved":
            suggest_count += 1
            continue
        if event_type == "rollback":
            rollback_count += 1
            continue
        apply_count += 1
        tx_id = str(payload.get("tx_id") or "")
        if not tx_id:
            continue
        if tx_id not in tx_cache:
            tx_path = DEVASSIST_TX_DIR / f"{re.sub(r'[^a-zA-Z0-9_.-]', '_', tx_id)}.json"
            try:
                tx_obj = json.loads(tx_path.read_text(encoding="utf-8")) if tx_path.exists() else {}
            except Exception:
                tx_obj = {}
            tx_cache[tx_id] = tx_obj if isinstance(tx_obj, dict) else {}
        tx = tx_cache.get(tx_id, {})
        for f in (tx.get("touched_files") or []):
            if isinstance(f, str) and f not in changed_modules:
                changed_modules.append(f)
        validation = tx.get("validation") if isinstance(tx.get("validation"), dict) else {}
        checks = validation.get("checks") if isinstance(validation.get("checks"), list) else []
        for chk in checks:
            if not isinstance(chk, dict):
                continue
            if chk.get("ok") is True:
                test_pass += 1
            elif chk.get("ok") is False:
                test_fail += 1

    activity_detected = (apply_count + rollback_count + recover_count + suggest_count) > 0
    risk = "low"
    if rollback_count > 0 or test_fail > 0:
        risk = "high"
    elif apply_count > 0:
        risk = "medium"
    elif recover_count > 0 or suggest_count > 0:
        risk = "medium"
    return {
        "activity_detected": activity_detected,
        "activity_type": "devassist" if activity_detected else "none",
        "bugs_fixed": apply_count,
        "tests": {"pass": test_pass, "fail": test_fail},
        "regressions_prevented": rollback_count,
        "changed_modules": changed_modules[:8],
        "risk_level": risk,
        "devassist_apply_count": apply_count,
        "devassist_rollback_count": rollback_count,
        "devassist_recover_count": recover_count,
        "devassist_suggest_count": suggest_count,
        "devassist_recover_effects": {
            "cleaned_v34_total": recover_cleaned_v34_total,
            "lm_load_ok_total": recover_lm_load_ok_total,
            "lm_load_fail_total": recover_lm_load_fail_total,
            "lm_load_cooldown_blocked_count": recover_lm_cooldown_blocked_count,
            "lmstudio_reachable_true_count": recover_lm_reachable_true_count,
            "lmstudio_reachable_false_count": recover_lm_reachable_false_count,
            "action_counts": recover_action_counts,
            "subaction_counts": recover_subaction_counts,
            "action_outcomes": recover_action_outcomes,
        },
        "recent_events": recent_events[-8:],
    }


def _learning_devassist_recover_stats_window(hours: int) -> Dict[str, Any]:
    rows = _learning_read_jsonl(DEVASSIST_HISTORY_PATH, limit=2000)
    if not rows:
        return {"window_hours": hours, "total_recover": 0, "actions": {}}
    since_dt = datetime.now() - timedelta(hours=max(1, hours))
    actions: Dict[str, Dict[str, int]] = {}
    total_recover = 0
    for row in rows:
        ts = _learning_parse_ts(row.get("ts"))
        if ts and ts < since_dt:
            continue
        if str(row.get("event_type") or "") != "recover":
            continue
        total_recover += 1
        payload = row.get("payload") if isinstance(row.get("payload"), dict) else {}
        act = str(payload.get("action") or "").strip() or "unknown"
        a = actions.get(act) if isinstance(actions.get(act), dict) else {}
        for k in ["runs", "success", "partial", "fail", "unknown"]:
            a.setdefault(k, 0)
        a["runs"] = int(a.get("runs", 0) or 0) + 1
        lm_reach = payload.get("lmstudio_reachable")
        lm_ok = int(payload.get("lm_load_ok_count", 0) or 0)
        lm_fail = int(payload.get("lm_load_fail_count", 0) or 0)
        cooldown_blocked = bool(payload.get("lm_load_cooldown_blocked"))
        if act == "load_lmstudio_models":
            if cooldown_blocked and lm_ok == 0 and lm_fail == 0:
                a["unknown"] = int(a.get("unknown", 0) or 0) + 1
            elif lm_ok > 0 and lm_fail == 0:
                a["success"] = int(a.get("success", 0) or 0) + 1
            elif lm_ok > 0 and lm_fail > 0:
                a["partial"] = int(a.get("partial", 0) or 0) + 1
            elif lm_fail > 0:
                a["fail"] = int(a.get("fail", 0) or 0) + 1
            else:
                a["unknown"] = int(a.get("unknown", 0) or 0) + 1
        else:
            if lm_reach is True:
                a["success"] = int(a.get("success", 0) or 0) + 1
            elif lm_reach is False:
                a["fail"] = int(a.get("fail", 0) or 0) + 1
            else:
                a["unknown"] = int(a.get("unknown", 0) or 0) + 1
        actions[act] = a
    for a in actions.values():
        runs = max(1, int(a.get("runs", 0) or 0))
        a["success_rate_pct"] = int(round((int(a.get("success", 0) or 0) / runs) * 100))
    return {"window_hours": hours, "total_recover": total_recover, "actions": actions}


def _learning_devassist_recover_stats() -> Dict[str, Any]:
    return {
        "h24": _learning_devassist_recover_stats_window(24),
        "d7": _learning_devassist_recover_stats_window(24 * 7),
    }


def _learning_devassist_recover_stats_window(hours: int) -> Dict[str, Any]:
    rows = _learning_read_jsonl(DEVASSIST_HISTORY_PATH, limit=2000)
    if not rows:
        return {"window_hours": hours, "total_recover": 0, "actions": {}}
    since_dt = datetime.now() - timedelta(hours=max(1, hours))
    actions: Dict[str, Dict[str, int]] = {}
    total_recover = 0
    for row in rows:
        ts = _learning_parse_ts(row.get("ts"))
        if ts and ts < since_dt:
            continue
        if str(row.get("event_type") or "") != "recover":
            continue
        total_recover += 1
        payload = row.get("payload") if isinstance(row.get("payload"), dict) else {}
        act = str(payload.get("action") or "").strip() or "unknown"
        a = actions.get(act) if isinstance(actions.get(act), dict) else {}
        for k in ["runs", "success", "partial", "fail", "unknown"]:
            a.setdefault(k, 0)
        a["runs"] = int(a.get("runs", 0) or 0) + 1
        lm_reach = payload.get("lmstudio_reachable")
        lm_ok = int(payload.get("lm_load_ok_count", 0) or 0)
        lm_fail = int(payload.get("lm_load_fail_count", 0) or 0)
        cooldown_blocked = bool(payload.get("lm_load_cooldown_blocked"))
        if act == "load_lmstudio_models":
            if cooldown_blocked and lm_ok == 0 and lm_fail == 0:
                a["unknown"] = int(a.get("unknown", 0) or 0) + 1
            elif lm_ok > 0 and lm_fail == 0:
                a["success"] = int(a.get("success", 0) or 0) + 1
            elif lm_ok > 0 and lm_fail > 0:
                a["partial"] = int(a.get("partial", 0) or 0) + 1
            elif lm_fail > 0:
                a["fail"] = int(a.get("fail", 0) or 0) + 1
            else:
                a["unknown"] = int(a.get("unknown", 0) or 0) + 1
        else:
            if lm_reach is True:
                a["success"] = int(a.get("success", 0) or 0) + 1
            elif lm_reach is False:
                a["fail"] = int(a.get("fail", 0) or 0) + 1
            else:
                a["unknown"] = int(a.get("unknown", 0) or 0) + 1
        actions[act] = a
    for a in actions.values():
        runs = max(1, int(a.get("runs", 0) or 0))
        a["success_rate_pct"] = int(round((int(a.get("success", 0) or 0) / runs) * 100))
    return {"window_hours": hours, "total_recover": total_recover, "actions": actions}


def _learning_devassist_recover_stats() -> Dict[str, Any]:
    return {
        "h24": _learning_devassist_recover_stats_window(24),
        "d7": _learning_devassist_recover_stats_window(24 * 7),
    }


def _learning_make_event(resp: RunResp, command: str, pinned: str, prior_event_ts: Optional[str] = None) -> Dict[str, Any]:
    answer_text = _learning_extract_answer_text(resp)
    payload = resp.payload if isinstance(resp.payload, dict) else {}
    debug = resp.debug if isinstance(resp.debug, dict) else {}
    guard = _learning_guard_checks(resp)
    score = _learning_score(resp)
    reuse_ids = _learning_detect_reuse(command)
    pinned_present = bool((pinned or "").strip())
    ideas_count = len(payload.get("ideas", []) or [])
    clusters_count = len(payload.get("clusters", []) or [])
    news_cards = 0
    nd = payload.get("news_digest") if isinstance(payload.get("news_digest"), dict) else {}
    if isinstance(nd.get("cards"), list):
        news_cards = len(nd.get("cards", []) or [])
    rules_added = 1 if _contains_any((command or "").lower(), ["룰", "rule", "규칙"]) else 0
    facts_added = min(12, max(clusters_count, news_cards) + (1 if ideas_count > 0 else 0))
    knowledge_updates = rules_added + facts_added + (1 if pinned_present else 0)
    dev_signal = _contains_any((command or "").lower(), ["버그", "디버그", "patch", "패치", "리팩터", "테스트", "fix", "코드"])
    devassist_signal = _learning_recent_devassist_signal(prior_event_ts)
    uncertainty = _learning_uncertainty(resp)
    stage_timings = debug.get("stage_timings_ms") if isinstance(debug.get("stage_timings_ms"), dict) else {}
    total_ms = int(stage_timings.get("total", 0) or 0)

    activity_detected = bool(dev_signal) or bool(devassist_signal.get("activity_detected"))
    activity_type = "devassist+coding_intent" if (dev_signal and devassist_signal.get("activity_detected")) else ("coding_intent" if dev_signal else str(devassist_signal.get("activity_type") or "none"))

    return {
        "event_id": f"LE-{int(time.time() * 1000)}",
        "ts": _learning_now_iso(),
        "run_id": resp.run_id,
        "intent": str(resp.intent),
        "ok": bool(resp.ok and resp.status == "pass"),
        "command_norm": _learning_normalize_query(command),
        "command_preview": str(command or "").strip()[:240],
        "answer_hash": _learning_text_hash(answer_text),
        "answer_excerpt": answer_text[:1200],
        "runtime_learning": {
            "knowledge_updates": knowledge_updates,
            "rules_added": rules_added,
            "facts_added": facts_added,
            "reuse_count": len(reuse_ids),
            "reused_memory_ids": reuse_ids,
            "pinned_context_used": pinned_present,
        },
        "dev_learning": {
            "activity_detected": activity_detected,
            "activity_type": activity_type,
            "bugs_fixed": int(devassist_signal.get("bugs_fixed", 0) or 0),
            "tests": devassist_signal.get("tests", {"pass": 0, "fail": 0}),
            "regressions_prevented": int(devassist_signal.get("regressions_prevented", 0) or 0),
            "changed_modules": devassist_signal.get("changed_modules", []),
            "risk_level": ("medium" if dev_signal else "low") if not devassist_signal.get("activity_detected") else str(devassist_signal.get("risk_level") or "medium"),
            "devassist_apply_count": int(devassist_signal.get("devassist_apply_count", 0) or 0),
            "devassist_rollback_count": int(devassist_signal.get("devassist_rollback_count", 0) or 0),
            "devassist_recover_count": int(devassist_signal.get("devassist_recover_count", 0) or 0),
            "devassist_suggest_count": int(devassist_signal.get("devassist_suggest_count", 0) or 0),
            "devassist_recover_effects": devassist_signal.get("devassist_recover_effects", {}),
            "recent_events": devassist_signal.get("recent_events", []),
        },
        "quality": {
            "evaluator_score": score,
            "guard_pass_fail": {"pass": guard["pass"], "fail": guard["fail"]},
            "guard_failed_names": guard["failed_names"],
            "uncertainty": uncertainty,
            "self_verification_proxy": score,
        },
        "performance": {
            "total_ms": total_ms,
        },
        "storage": {
            "event_size_bytes": 0,
            "storage_tier": "hot",
            "retention_until": (datetime.now() + timedelta(days=LEARNING_DETAILED_RETENTION_DAYS)).isoformat(timespec="seconds"),
            "compressed": False,
            "dedupe_key": f"{_learning_normalize_query(command)}::{_learning_text_hash(answer_text)}",
        },
    }


def _learning_attach_growth_report(resp: RunResp, command: str, pinned: str) -> RunResp:
    try:
        prior_rows = _learning_read_events(limit=300)
        prior_score = None
        prior_event_ts = None
        if prior_rows:
            prior_event_ts = str(prior_rows[-1].get("ts") or "")
            last_q = prior_rows[-1].get("quality") if isinstance(prior_rows[-1].get("quality"), dict) else {}
            if isinstance(last_q.get("evaluator_score"), (int, float)):
                prior_score = float(last_q.get("evaluator_score"))
        event = _learning_make_event(resp, command=command, pinned=pinned, prior_event_ts=prior_event_ts)
        append_meta = _learning_append_event(event)
        event["storage"]["event_size_bytes"] = int(append_meta["event_size_bytes"])
        if bool((append_meta.get("compaction") or {}).get("compacted")):
            rows = _learning_read_events(limit=300)
        else:
            rows = (prior_rows + [event])[-300:]
        snapshot = _learning_build_snapshot(rows)
        storage = snapshot.get("storage") if isinstance(snapshot.get("storage"), dict) else {}
        current_score = float((event.get("quality") or {}).get("evaluator_score", 0) or 0)
        delta = round(current_score - prior_score, 2) if prior_score is not None else 0.0
        guard_pf = (event.get("quality") or {}).get("guard_pass_fail", {})
        runtime = event.get("runtime_learning") if isinstance(event.get("runtime_learning"), dict) else {}
        dev = event.get("dev_learning") if isinstance(event.get("dev_learning"), dict) else {}
        uncertainty = ((event.get("quality") or {}).get("uncertainty") or {}) if isinstance((event.get("quality") or {}).get("uncertainty"), dict) else {}

        resp.growth_report = {
            "ok": True,
            "event_id": event.get("event_id"),
            "ts": event.get("ts"),
            "summary": {
                "label": "Growth Report",
                "intent": resp.intent,
                "evaluator_score": round(current_score, 2),
                "evaluator_delta": delta,
            },
            "runtime_learning": {
                "knowledge_updates": runtime.get("knowledge_updates", 0),
                "rules_added": runtime.get("rules_added", 0),
                "facts_added": runtime.get("facts_added", 0),
                "reuse_count": runtime.get("reuse_count", 0),
                "reused_memory_ids": runtime.get("reused_memory_ids", []),
                "pinned_context_used": runtime.get("pinned_context_used", False),
            },
            "dev_learning": dev,
            "quality": {
                "evaluator_score": round(current_score, 2),
                "evaluator_delta": delta,
                "guard_pass": int(guard_pf.get("pass", 0) or 0),
                "guard_fail": int(guard_pf.get("fail", 0) or 0),
                "uncertainty": uncertainty,
            },
            "storage": {
                "event_size_bytes": event["storage"]["event_size_bytes"],
                "total_bytes": storage.get("total_bytes", 0),
                "budget_bytes": storage.get("budget_bytes", LEARNING_STORAGE_BUDGET_BYTES),
                "usage_ratio": storage.get("usage_ratio", 0),
                "event_count": storage.get("event_count", 0),
                "archive_bytes": storage.get("archive_bytes", 0),
                "warm_days": storage.get("warm_days", 0),
                "retention": storage.get("retention", {}),
                "compaction": append_meta.get("compaction", {}),
            },
            "snapshot": {
                "engine": snapshot.get("engine"),
                "memory_points": snapshot.get("memory_points"),
                "rules": snapshot.get("rules"),
                "eval_avg_recent20": snapshot.get("eval_avg_recent20"),
                "eval_delta_vs_prev20": snapshot.get("eval_delta_vs_prev20"),
                "reuse_total": snapshot.get("reuse_total"),
                "events": snapshot.get("events"),
            },
        }
    except Exception as e:
        resp.growth_report = {
            "ok": False,
            "error": str(e),
            "summary": {"label": "Growth Report (unavailable)"},
        }
    return resp


def _learning_slash_command_response(command: str, mode: str) -> Optional[RunResp]:
    raw = (command or "").strip()
    if not raw.startswith("/"):
        return None
    parts = raw.split(" ", 1)
    op = parts[0].lower()
    arg = parts[1].strip() if len(parts) > 1 else ""
    run_id = hex(int(time.time() * 1000))[2:]

    if op == "/status":
        data = _learning_status_payload()
        text = _learning_status_text(data)
        return RunResp(
            ok=True,
            status="pass",
            intent="analysis",
            run_id=run_id,
            routing=role_plan(),
            answer_markdown=text,
            payload={"intent": "analysis", "chat_answer": text, "learning_status": data, "ideas": [], "clusters": [], "audit": None},
            debug={"mode": mode, "slash_command": op},
            growth_report={
                "ok": True,
                "summary": {"label": "Growth Status Snapshot", "intent": "analysis"},
                "snapshot": (data.get("snapshot") or {}),
                "storage": ((data.get("snapshot") or {}).get("storage") or {}),
            },
        )
    if op == "/changelog":
        limit = LEARNING_CHANGELOG_DEFAULT_LIMIT
        if arg.isdigit():
            limit = max(1, min(int(arg), 20))
        rows = _learning_changelog(limit=limit)
        text = _learning_changelog_text(rows)
        return RunResp(
            ok=True,
            status="pass",
            intent="analysis",
            run_id=run_id,
            routing=role_plan(),
            answer_markdown=text,
            payload={"intent": "analysis", "chat_answer": text, "learning_changelog": rows, "ideas": [], "clusters": [], "audit": None},
            debug={"mode": mode, "slash_command": op},
            growth_report={"ok": True, "summary": {"label": "Learning Changelog", "intent": "analysis"}},
        )
    if op == "/replay":
        data = _learning_replay(arg)
        text = _learning_replay_text(data)
        return RunResp(
            ok=bool(data.get("ok", False)),
            status="pass" if data.get("ok", False) else "fail",
            intent="analysis",
            run_id=run_id,
            routing=role_plan(),
            answer_markdown=text,
            payload={"intent": "analysis", "chat_answer": text, "learning_replay": data, "ideas": [], "clusters": [], "audit": None},
            debug={"mode": mode, "slash_command": op},
            growth_report={"ok": True, "summary": {"label": "Replay Compare", "intent": "analysis"}},
        )
    return None


# ---------------------------
# Endpoints
# ---------------------------
@router.get("/health")
async def api_health():
    return {"ok": True, "mode": POLYMATH_LLM_MODE}


@router.get("/status")
async def api_status():
    out: Dict[str, Any] = {"api": {"ok": True}, "routing": role_plan()}
    out["resources"] = _local_resource_snapshot()
    out["agent_stack"] = get_agent_stack_status(include_probes=False)
    # Probe LM Studio
    try:
        out["lmstudio_loaded_models"] = await _lmstudio_list_loaded_models()
    except Exception as e:
        out["lmstudio_error"] = str(e)
    # Probe Ollama
    try:
        async with httpx.AsyncClient(timeout=5) as client:
            r = await client.get(f"{OLLAMA_BASE_URL}/api/tags")
            out["ollama_ok"] = r.status_code == 200
    except Exception as e:
        out["ollama_error"] = str(e)
    return out


@router.get("/learning/status")
async def api_learning_status():
    return _learning_status_payload()


@router.get("/learning/changelog")
async def api_learning_changelog(limit: int = LEARNING_CHANGELOG_DEFAULT_LIMIT):
    return {"ok": True, "generated_at": _learning_now_iso(), "events": _learning_changelog(limit=limit)}


@router.post("/learning/replay")
async def api_learning_replay(req: LearningReplayReq):
    data = _learning_replay(req.query or "")
    data["generated_at"] = _learning_now_iso()
    return data


@router.post("/learning/compact")
async def api_learning_compact(req: Optional[LearningCompactReq] = None):
    req = req or LearningCompactReq()
    if bool(req.preview):
        result = _learning_compact_preview(force=bool(req.force), keep_recent_events=req.keep_recent_events)
    elif bool(req.force):
        result = _learning_force_compact(keep_recent_events=req.keep_recent_events)
    else:
        result = _learning_maybe_compact()
    return {
        "ok": True,
        "generated_at": _learning_now_iso(),
        "result": result,
        "status": _learning_status_payload(),
    }


@router.get("/agent/stack/status")
async def agent_stack_status():
    return {"ok": True, "stack": get_agent_stack_status(include_probes=True)}


@router.post("/run", response_model=RunResp)
@router.post("/emergence/run", response_model=RunResp)
async def api_run(req: RunReq):
    mode = (req.mode or POLYMATH_LLM_MODE).lower()
    command = (req.command or "").strip()
    if not command:
        raise HTTPException(status_code=400, detail="command is required")
    slash_resp = _learning_slash_command_response(command=command, mode=mode)
    if slash_resp is not None:
        return slash_resp

    run_id = hex(int(time.time() * 1000))[2:]
    trace = start_agent_trace(run_id=run_id, command=command, mode=mode)
    intent: Literal["chat", "news", "emergence", "analysis"] = "chat"
    graph_meta: Dict[str, Any] = {}

    def _finalize_success(resp: RunResp, ragas_answer: str, ragas_contexts: List[str]) -> RunResp:
        merged_debug = dict(resp.debug or {})
        merged_debug.setdefault("mode", mode)
        merged_debug["agent_graph"] = graph_meta
        merged_debug["trace_backend"] = trace.backend
        resp.debug = merged_debug

        trace.finish(
            ok=True,
            intent=str(resp.intent),
            answer_markdown=resp.answer_markdown,
            debug={"mode": mode, "agent_graph": graph_meta},
        )
        log_ragas_sample(
            run_id=run_id,
            question=command,
            answer=ragas_answer,
            contexts=ragas_contexts,
            metadata={"intent": str(resp.intent), "mode": mode},
        )
        return _learning_attach_growth_report(resp, command=command, pinned=req.pinned or "")

    try:
        intent = detect_intent(command)
        if (req.context_mode or "auto") in {"news_stock", "v34_linked"}:
            intent = "emergence"
        graph_meta = build_agent_graph_meta(intent)
        trace.event("intent_detected", {"intent": intent, "graph": graph_meta})

        if intent == "chat":
            chat_answer = await run_simple_chat(command=command, pinned=req.pinned or "")
            answer_md = f"## 응답\n\n{chat_answer}"
            legacy_ideas = [_legacy_idea_card_from_text(1, "대화 응답", chat_answer)]
            resp = RunResp(
                ok=True,
                status="pass",
                intent="chat",
                run_id=run_id,
                routing=role_plan(),
                answer_markdown=answer_md,
                idea_cards=[],
                payload={
                    "intent": "chat",
                    "answer_markdown": answer_md,
                    "chat_answer": chat_answer,
                    "ideas": legacy_ideas,
                    "clusters": [],
                    "audit": None,
                },
                debug={"mode": mode},
            )
            return _finalize_success(resp, ragas_answer=chat_answer, ragas_contexts=[req.pinned or ""])

        if intent == "news":
            news_out = await run_news_brief(command=command, pinned=req.pinned or "", focus=req.focus)
            news_summary = str(news_out.get("summary", "") or "").strip()
            if news_summary and (_has_english_lead(news_summary) or _needs_korean_translation(news_summary)):
                digest_obj = news_out.get("news_digest") if isinstance(news_out.get("news_digest"), dict) else {}
                summary_fallback = _korean_summary_fallback_from_news_digest(digest_obj)
                news_summary, rewritten_flag, fallback_used = await _ensure_korean_news_summary_strict(
                    news_summary,
                    fallback_text=summary_fallback,
                )
                news_out["summary"] = news_summary
                if isinstance(digest_obj, dict):
                    stats_obj = digest_obj.get("stats") if isinstance(digest_obj.get("stats"), dict) else {}
                    stage_counts_obj = stats_obj.get("stage_counts") if isinstance(stats_obj.get("stage_counts"), dict) else {}
                    stage_counts_obj["summary_korean_rewrite"] = 1 if rewritten_flag else int(stage_counts_obj.get("summary_korean_rewrite", 0) or 0)
                    stage_counts_obj["summary_korean_forced_fallback"] = 1 if fallback_used else int(stage_counts_obj.get("summary_korean_forced_fallback", 0) or 0)
                    stats_obj["stage_counts"] = stage_counts_obj
                    digest_obj["stats"] = stats_obj
                    news_out["news_digest"] = digest_obj
            answer_md = news_summary
            legacy_ideas = []
            evidence_rows = news_out.get("evidence_rows", []) or []
            clusters = []
            for i, card in enumerate(news_out.get("verified_cards", []), start=1):
                facts = []
                for eid in card.get("evidence_ids", []):
                    if 1 <= eid <= len(evidence_rows):
                        ev = evidence_rows[eid - 1]
                        facts.append(
                            {
                                "claim": ev.get("title", ""),
                                "source_title": ev.get("outlet", "unknown"),
                                "url": ev.get("url", ""),
                            }
                        )
                if not facts:
                    facts = [{"claim": card.get("summary", ""), "source_title": "verified", "url": ""}]
                clusters.append(
                    {
                        "id": i,
                        "topic": (card.get("headline") or "Untitled")[:120],
                        "facts": facts,
                        "economic_channels": [],
                    }
                )
            _SESSION_CACHE["last_news_items"] = news_out.get("news_items", [])
            _SESSION_CACHE["last_news_summary"] = news_out.get("summary", "")
            _SESSION_CACHE["last_news_ts"] = datetime.now().isoformat(timespec="seconds")
            resp = RunResp(
                ok=True,
                status="pass",
                intent="news",
                run_id=run_id,
                routing=role_plan(),
                answer_markdown=answer_md,
                idea_cards=[],
                payload={
                    "intent": "news",
                    "answer_markdown": answer_md,
                    "chat_answer": news_summary,
                    "ideas": legacy_ideas,
                    "clusters": clusters,
                    "news_digest": news_out.get("news_digest", {}),
                    "news_digest_v2": news_out.get("news_digest_v2", {}),
                    "audit": None,
                },
                debug={"mode": mode, "harvest_report": news_out.get("harvest_report", {})},
            )
            return _finalize_success(
                resp,
                ragas_answer=news_summary,
                ragas_contexts=_ragas_contexts_from_news(news_out),
            )

        if intent == "analysis":
            analysis_answer = await run_analysis(command=command, pinned=req.pinned or "")
            answer_md = f"## 분석 결과\n\n{analysis_answer}"
            legacy_ideas = [_legacy_idea_card_from_text(1, "연관성/유사 분석", analysis_answer)]
            resp = RunResp(
                ok=True,
                status="pass",
                intent="analysis",
                run_id=run_id,
                routing=role_plan(),
                answer_markdown=answer_md,
                idea_cards=[],
                payload={
                    "intent": "analysis",
                    "answer_markdown": answer_md,
                    "chat_answer": analysis_answer,
                    "ideas": legacy_ideas,
                    "clusters": [],
                    "audit": None,
                },
                debug={"mode": mode},
            )
            return _finalize_success(
                resp,
                ragas_answer=analysis_answer,
                ragas_contexts=[str(_SESSION_CACHE.get("last_news_summary", ""))[:500]],
            )

        emergence_command = command
        if _contains_any(command.lower(), ["그 뉴스", "방금 뉴스", "위 뉴스", "이 뉴스", "지금 나온 뉴스", "방금 나온 뉴스"]) and _SESSION_CACHE.get("last_news_summary"):
            emergence_command = f"{command}\n\n[직전 뉴스 요약]\n{_SESSION_CACHE['last_news_summary']}"

        try:
            payload = await asyncio.wait_for(
                run_emergent_invest(
                    command=emergence_command,
                    pinned=req.pinned or "",
                    focus=req.focus,
                    context_mode=req.context_mode or "auto",
                ),
                timeout=EMERGENCE_REQUEST_TIMEOUT_MS / 1000.0,
            )
        except asyncio.TimeoutError as timeout_err:
            raise HTTPException(
                status_code=504,
                detail=(
                    "창발 실행 제한 시간을 초과했습니다. "
                    f"현재 상한은 약 {int(EMERGENCE_REQUEST_TIMEOUT_MS / 1000)}초입니다."
                ),
            ) from timeout_err
        emergence_routing = payload.get("routing") if isinstance(payload.get("routing"), dict) else role_plan(context_mode=payload.get("debug", {}).get("context_mode"))
        raw_idea_cards = payload.get("idea_cards", []) if isinstance(payload.get("idea_cards"), list) else []
        hypotheses_text = str(payload.get("hypotheses", "") or "").strip()
        if not hypotheses_text:
            if raw_idea_cards and isinstance(raw_idea_cards[0], dict):
                c0 = raw_idea_cards[0]
                c_title = str(c0.get("title", "")).strip() or "관찰/대응 가설"
                c_thesis = str(c0.get("thesis", "")).strip() or "reasoner 출력이 비어 카드 기반으로 핵심을 재구성했습니다."
                c_tickers = _normalize_idea_ticker_list(c0.get("tickers", []))
                c_ticker_line = ", ".join(c_tickers[:6]) or "티커 미확정(뉴스 후속 확인 필요)"
                c_risks = _normalize_idea_text_list(c0.get("risks", []))
                c_risk_line = c_risks[0] if c_risks else "근거 강도 확인 전 과도한 확신 금지"
                hypotheses_text = (
                    "## 가설 1\n"
                    f"- Thesis: {c_title} / {c_thesis}\n"
                    "- 연결 근거(현재뉴스+과거사례): reasoner 출력이 비어 builder 카드의 핵심 항목으로 복구했다.\n"
                    f"- 실행안(종목/ETF·트리거·무효화): 우선 관찰 티커 {c_ticker_line}\n"
                    f"- 리스크: {c_risk_line}\n"
                    "- 대체 실행안: 동일 질문 재실행 후 가설 일관성 비교"
                )
            else:
                hypotheses_text = (
                    "## 가설 1\n"
                    "- Thesis: 응답 엔진 출력이 비어 보수적 관찰 모드로 전환했습니다.\n"
                    "- 연결 근거(현재뉴스+과거사례): 수집 컨텍스트는 확보되었으나 추론 결과가 비어 재검증이 필요합니다.\n"
                    "- 실행안(종목/ETF·트리거·무효화): 신규 진입보다 뉴스 후속 확인과 재실행을 우선합니다.\n"
                    "- 리스크: 엔진 출력 부재로 인과 연결 품질 저하\n"
                    "- 대체 실행안: LM Studio 모델 상태 점검 후 동일 명령 재실행"
                )
        audit_text = str(payload.get("audit", "") or "").strip()
        if not audit_text:
            audit_text = (
                "감리 결과가 비어 기본 점검 체크리스트를 제공합니다.\n"
                "- 진입 전 원문 뉴스/공시 확인\n"
                "- 트리거/무효화 조건을 숫자로 명시\n"
                "- 포지션 크기는 보수적으로 제한"
            )
        _SESSION_CACHE["last_emergence_ts"] = datetime.now().isoformat(timespec="seconds")
        _SESSION_CACHE["last_emergence_mode"] = payload.get("debug", {}).get("context_mode")
        _SESSION_CACHE["last_emergence_summary"] = hypotheses_text[:2000]

        answer_md = (
            "## 창발 가설(Reasoner)\n\n"
            f"{hypotheses_text}\n\n"
            "## 감리(Auditor)\n\n"
            f"{audit_text}\n\n"
            "----\n"
            "※ 본 결과는 교육/연구 목적의 후보 아이디어이며, 투자 권유가 아닙니다.\n"
        )

        cards: List[IdeaCard] = []
        for c in payload.get("idea_cards", []) or []:
            normalized_tickers = _normalize_idea_ticker_list(c.get("tickers", []))
            normalized_triggers = _normalize_idea_text_list(c.get("triggers", []))
            normalized_risks = _normalize_idea_text_list(c.get("risks", []))
            normalized_checklist = _normalize_idea_text_list(c.get("checklist", []))
            try:
                cards.append(
                    IdeaCard(
                        **{
                            **c,
                            "tickers": normalized_tickers,
                            "triggers": normalized_triggers,
                            "risks": normalized_risks,
                            "checklist": normalized_checklist,
                        }
                    )
                )
            except Exception:
                cards.append(
                    IdeaCard(
                        title=str(c.get("title", "Untitled")),
                        thesis=str(c.get("thesis", "")),
                        asset_class=str(c.get("asset_class", "unknown")),
                        tickers=normalized_tickers,
                        horizon=str(c.get("horizon", "1~12개월")),
                        triggers=normalized_triggers,
                        risks=normalized_risks,
                        sizing_hint=str(c.get("sizing_hint", "보수적으로")),
                        checklist=normalized_checklist,
                    )
                )

        legacy_ideas = []
        for i, c in enumerate(cards, start=1):
            legacy_ideas.append(
                {
                    "id": i,
                    "title": c.title,
                    "thesis": c.thesis,
                    "lens_combo": [],
                    "economic_channels": [],
                    "news_cluster_ids": [],
                    "asset_mapping": [
                        {
                            "asset_class": c.asset_class,
                            "instrument": ", ".join(c.tickers) if c.tickers else c.title,
                            "direction": "TBD",
                            "timeframe": c.horizon,
                            "entry_triggers": c.triggers,
                            "invalidators": c.risks,
                            "execution": c.sizing_hint,
                        }
                    ],
                    "past_anchor": "-",
                    "tests": c.checklist,
                }
            )

        resp = RunResp(
            ok=True,
            status="pass",
            intent="emergence",
            run_id=run_id,
            routing=emergence_routing,
            answer_markdown=answer_md,
            idea_cards=cards,
            payload={
                "intent": "emergence",
                "answer_markdown": answer_md,
                "chat_answer": hypotheses_text,
                "ideas": legacy_ideas,
                "clusters": payload.get("clusters", []),
                "audit": audit_text,
            },
            debug={
                "mode": mode,
                "harvest_report": payload.get("harvest_report", {}),
                "smart_lens": payload.get("smart_lens_context", {}),
                "context_mode": payload.get("debug", {}).get("context_mode", req.context_mode or "auto"),
                "news_source_mode": payload.get("debug", {}).get("news_source_mode", "unknown"),
                "v34_context": payload.get("v34_context", {}),
                "data_quality_gate": payload.get("debug", {}).get("data_quality_gate", {}),
                "news_count": payload.get("debug", {}).get("news_count"),
                "news_count_harvested": payload.get("debug", {}).get("news_count_harvested"),
                "news_count_selected": payload.get("debug", {}).get("news_count_selected"),
                "stage_timings_ms": payload.get("debug", {}).get("stage_timings_ms", {}),
                "llm_timings_ms": payload.get("debug", {}).get("llm_timings_ms", {}),
                "map_chunk_timings_ms": payload.get("debug", {}).get("map_chunk_timings_ms", []),
                "map_reduce_strategy": payload.get("debug", {}).get("map_reduce_strategy"),
                "map_reduce_role": payload.get("debug", {}).get("map_reduce_role"),
                "post_reasoner_parallel": payload.get("debug", {}).get("post_reasoner_parallel", 0),
                "audit_skipped": payload.get("debug", {}).get("audit_skipped", 0),
                "v34_harvest_limits": payload.get("debug", {}).get("v34_harvest_limits", {}),
            },
        )
        if _ops_monitor_enabled():
            try:
                pdebug = payload.get("debug", {}) if isinstance(payload.get("debug"), dict) else {}
                _ops_record_emergence_run(
                    run_id=run_id,
                    ok=True,
                    context_mode=str(pdebug.get("context_mode") or req.context_mode or "auto"),
                    stage_timings_ms=pdebug.get("stage_timings_ms", {}),
                    llm_timings_ms=pdebug.get("llm_timings_ms", {}),
                    news_count=pdebug.get("news_count"),
                    news_count_harvested=pdebug.get("news_count_harvested"),
                    news_count_selected=pdebug.get("news_count_selected"),
                    map_reduce_strategy=str(pdebug.get("map_reduce_strategy") or ""),
                    audit_skipped=int(pdebug.get("audit_skipped") or 0),
                    data_quality_gate=pdebug.get("data_quality_gate", {}),
                )
            except Exception as e:
                print(f"[OpsMonitor] emergence success record failed: {e}", flush=True)
        return _finalize_success(
            resp,
            ragas_answer=hypotheses_text,
            ragas_contexts=_ragas_contexts_from_emergence_payload(payload),
        )
    except HTTPException as e:
        if _ops_monitor_enabled() and intent == "emergence":
            try:
                _ops_record_emergence_run(
                    run_id=run_id,
                    ok=False,
                    context_mode=str(req.context_mode or "auto"),
                    error=str(e.detail),
                )
            except Exception:
                pass
        trace.finish(
            ok=False,
            intent=intent,
            answer_markdown="",
            error=str(e.detail),
            debug={"mode": mode, "agent_graph": graph_meta},
        )
        raise
    except Exception as e:
        import traceback

        traceback.print_exc()
        if _ops_monitor_enabled() and intent == "emergence":
            try:
                _ops_record_emergence_run(
                    run_id=run_id,
                    ok=False,
                    context_mode=str(req.context_mode or "auto"),
                    error=str(e),
                )
            except Exception:
                pass
        trace.finish(
            ok=False,
            intent=intent,
            answer_markdown="",
            error=str(e),
            debug={"mode": mode, "agent_graph": graph_meta},
        )
        raise HTTPException(status_code=500, detail=str(e))
