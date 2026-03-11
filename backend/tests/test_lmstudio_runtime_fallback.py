import asyncio
import sys
from pathlib import Path


backend_path = Path(__file__).parent.parent
sys.path.append(str(backend_path))

import api.polymathpro_router as pr


def test_call_role_oom_uses_local_fallback_model():
    old_local_fallback = pr.POLYMATH_LMSTUDIO_OOM_LOCAL_FALLBACK
    old_reasoner_fb = pr.LMSTUDIO_REASONER_FALLBACK_MODEL
    try:
        pr.POLYMATH_LMSTUDIO_OOM_LOCAL_FALLBACK = True
        pr.LMSTUDIO_REASONER_FALLBACK_MODEL = "small-local-model"

        def fake_plan(context_mode=None):
            return {
                "reasoner": {"provider": "lmstudio", "model": "big-local-model"},
                "builder": {"provider": "lmstudio", "model": "builder-model"},
            }

        async def fake_ensure_available():
            return True

        async def fake_lmstudio_chat(model_id, messages, temperature=0.2, max_tokens=1200):
            if model_id == "big-local-model":
                raise RuntimeError("CUDA out of memory")
            if model_id == "small-local-model":
                return "local-fallback-ok"
            return f"unexpected:{model_id}"

        async def fake_ollama_chat(model_id, messages, temperature=0.2):
            raise AssertionError("ollama should not be used when local fallback succeeds")

        orig_plan = pr.role_plan
        orig_ensure = pr._ensure_lmstudio_available
        orig_lm_chat = pr.lmstudio_chat
        orig_ollama = pr.ollama_chat
        try:
            pr.role_plan = fake_plan
            pr._ensure_lmstudio_available = fake_ensure_available
            pr.lmstudio_chat = fake_lmstudio_chat
            pr.ollama_chat = fake_ollama_chat
            out = asyncio.run(
                pr.call_role(
                    "reasoner",
                    [{"role": "user", "content": "test"}],
                    temperature=0.2,
                    context_mode="news_stock",
                )
            )
            assert out == "local-fallback-ok"
        finally:
            pr.role_plan = orig_plan
            pr._ensure_lmstudio_available = orig_ensure
            pr.lmstudio_chat = orig_lm_chat
            pr.ollama_chat = orig_ollama
    finally:
        pr.POLYMATH_LMSTUDIO_OOM_LOCAL_FALLBACK = old_local_fallback
        pr.LMSTUDIO_REASONER_FALLBACK_MODEL = old_reasoner_fb


def test_call_role_oom_falls_back_to_ollama_when_local_fallback_missing():
    old_local_fallback = pr.POLYMATH_LMSTUDIO_OOM_LOCAL_FALLBACK
    old_reasoner_fb = pr.LMSTUDIO_REASONER_FALLBACK_MODEL
    old_global_fb = pr.LMSTUDIO_OOM_FALLBACK_MODEL
    try:
        pr.POLYMATH_LMSTUDIO_OOM_LOCAL_FALLBACK = True
        pr.LMSTUDIO_REASONER_FALLBACK_MODEL = ""
        pr.LMSTUDIO_OOM_FALLBACK_MODEL = ""

        def fake_plan(context_mode=None):
            return {"reasoner": {"provider": "lmstudio", "model": "big-local-model"}}

        async def fake_ensure_available():
            return True

        async def fake_lmstudio_chat(model_id, messages, temperature=0.2, max_tokens=1200):
            raise RuntimeError("insufficient system resources")

        async def fake_ollama_chat(model_id, messages, temperature=0.2):
            return "ollama-fallback-ok"

        orig_plan = pr.role_plan
        orig_ensure = pr._ensure_lmstudio_available
        orig_lm_chat = pr.lmstudio_chat
        orig_ollama = pr.ollama_chat
        try:
            pr.role_plan = fake_plan
            pr._ensure_lmstudio_available = fake_ensure_available
            pr.lmstudio_chat = fake_lmstudio_chat
            pr.ollama_chat = fake_ollama_chat
            out = asyncio.run(
                pr.call_role(
                    "reasoner",
                    [{"role": "user", "content": "test"}],
                    temperature=0.2,
                    context_mode="news_stock",
                )
            )
            assert out == "ollama-fallback-ok"
        finally:
            pr.role_plan = orig_plan
            pr._ensure_lmstudio_available = orig_ensure
            pr.lmstudio_chat = orig_lm_chat
            pr.ollama_chat = orig_ollama
    finally:
        pr.POLYMATH_LMSTUDIO_OOM_LOCAL_FALLBACK = old_local_fallback
        pr.LMSTUDIO_REASONER_FALLBACK_MODEL = old_reasoner_fb
        pr.LMSTUDIO_OOM_FALLBACK_MODEL = old_global_fb


def test_lmstudio_ensure_loaded_unloads_previous_model_before_switch():
    old_autoload = pr.POLYMATH_LMSTUDIO_AUTOLOAD
    old_unload_switch = pr.POLYMATH_LMSTUDIO_UNLOAD_ON_SWITCH
    old_idle_sec = pr.POLYMATH_LMSTUDIO_IDLE_UNLOAD_SEC
    old_last_loaded = pr._last_loaded_model
    try:
        pr.POLYMATH_LMSTUDIO_AUTOLOAD = True
        pr.POLYMATH_LMSTUDIO_UNLOAD_ON_SWITCH = True
        pr.POLYMATH_LMSTUDIO_IDLE_UNLOAD_SEC = 0
        pr._last_loaded_model = "old-model"

        calls = {"unload": [], "load": []}

        async def fake_unload(model_id=None, unload_all=False):
            calls["unload"].append({"model_id": model_id, "unload_all": unload_all})
            return True

        async def fake_load(model_id):
            calls["load"].append(model_id)
            return {"ok": True}

        async def fake_sleep(sec):
            return None

        orig_unload = pr._lmstudio_unload_model
        orig_load = pr._lmstudio_load_model
        orig_sleep = pr.asyncio_sleep
        try:
            pr._lmstudio_unload_model = fake_unload
            pr._lmstudio_load_model = fake_load
            pr.asyncio_sleep = fake_sleep
            asyncio.run(pr._lmstudio_ensure_loaded("new-model"))
            assert calls["unload"]
            assert calls["unload"][0]["model_id"] == "old-model"
            assert calls["load"] == ["new-model"]
            assert pr._last_loaded_model == "new-model"
        finally:
            pr._lmstudio_unload_model = orig_unload
            pr._lmstudio_load_model = orig_load
            pr.asyncio_sleep = orig_sleep
    finally:
        pr.POLYMATH_LMSTUDIO_AUTOLOAD = old_autoload
        pr.POLYMATH_LMSTUDIO_UNLOAD_ON_SWITCH = old_unload_switch
        pr.POLYMATH_LMSTUDIO_IDLE_UNLOAD_SEC = old_idle_sec
        pr._last_loaded_model = old_last_loaded
