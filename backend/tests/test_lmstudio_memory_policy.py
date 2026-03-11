import sys
from pathlib import Path


backend_path = Path(__file__).parent.parent
sys.path.append(str(backend_path))

import api.polymathpro_router as pr


def test_is_lmstudio_resource_error_detects_oom_signals():
    assert pr._is_lmstudio_resource_error(RuntimeError("CUDA out of memory"))
    assert pr._is_lmstudio_resource_error(RuntimeError("failed to load model: insufficient system resources"))
    assert not pr._is_lmstudio_resource_error(RuntimeError("connection refused"))


def test_resolve_lmstudio_oom_fallback_model_prefers_role_model():
    old_role = pr.LMSTUDIO_REASONER_FALLBACK_MODEL
    old_global = pr.LMSTUDIO_OOM_FALLBACK_MODEL
    try:
        pr.LMSTUDIO_REASONER_FALLBACK_MODEL = "qwen2.5-7b-instruct"
        pr.LMSTUDIO_OOM_FALLBACK_MODEL = "gemma-3-4b-it"
        got = pr._resolve_lmstudio_oom_fallback_model("reasoner", "qwen3-30b")
        assert got == "qwen2.5-7b-instruct"
    finally:
        pr.LMSTUDIO_REASONER_FALLBACK_MODEL = old_role
        pr.LMSTUDIO_OOM_FALLBACK_MODEL = old_global


def test_resolve_lmstudio_oom_fallback_model_uses_global_when_role_empty():
    old_role = pr.LMSTUDIO_LEARNER_FALLBACK_MODEL
    old_global = pr.LMSTUDIO_OOM_FALLBACK_MODEL
    try:
        pr.LMSTUDIO_LEARNER_FALLBACK_MODEL = ""
        pr.LMSTUDIO_OOM_FALLBACK_MODEL = "gemma-3-4b-it"
        got = pr._resolve_lmstudio_oom_fallback_model("learner", "gemma-3-27b")
        assert got == "gemma-3-4b-it"
    finally:
        pr.LMSTUDIO_LEARNER_FALLBACK_MODEL = old_role
        pr.LMSTUDIO_OOM_FALLBACK_MODEL = old_global


def test_resolve_lmstudio_oom_fallback_model_avoids_same_model():
    old_role = pr.LMSTUDIO_BUILDER_FALLBACK_MODEL
    old_global = pr.LMSTUDIO_OOM_FALLBACK_MODEL
    try:
        pr.LMSTUDIO_BUILDER_FALLBACK_MODEL = "qwen2.5-coder-32b-instruct"
        pr.LMSTUDIO_OOM_FALLBACK_MODEL = ""
        got = pr._resolve_lmstudio_oom_fallback_model("builder", "qwen2.5-coder-32b-instruct")
        assert got == ""
    finally:
        pr.LMSTUDIO_BUILDER_FALLBACK_MODEL = old_role
        pr.LMSTUDIO_OOM_FALLBACK_MODEL = old_global
