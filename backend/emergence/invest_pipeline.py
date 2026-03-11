from __future__ import annotations
import json
from datetime import datetime
from typing import Any, Optional

from oracles.lmstudio_oracle import LMStudioOracle
from tools.news_harvester import NewsHarvester
from invest.universe import load_universe, flatten_symbols
from emergence.invest_prompts import (
    SYSTEM_BUILDER, SYSTEM_AUDITOR, PROMPT_CLUSTER, PROMPT_IDEAS, PROMPT_AUDIT, LENSES
)
from emergence.invest_validator import validate

def _jload(s: str) -> Optional[dict]:
    try:
        return json.loads(s)
    except Exception:
        return None

class VaultLite:
    """
    최소 구현(완제품): SQLite에 PASS 결과를 저장하고, 과거 사실(anchors)로 재활용한다.
    """
    def __init__(self, path: str = "data/polymathpro_vault.sqlite"):
        import os, sqlite3
        os.makedirs("data", exist_ok=True)
        self.path = path
        self.conn = sqlite3.connect(self.path, check_same_thread=False)
        self.conn.execute("""
        CREATE TABLE IF NOT EXISTS runs (
          id TEXT PRIMARY KEY,
          created_at TEXT,
          kind TEXT,
          status TEXT,
          payload_json TEXT
        )
        """)
        self.conn.execute("""
        CREATE TABLE IF NOT EXISTS facts (
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          created_at TEXT,
          tag TEXT,
          text TEXT
        )
        """)
        self.conn.commit()

    def save_run(self, kind: str, status: str, payload: dict) -> str:
        import uuid
        rid = str(uuid.uuid4())
        self.conn.execute(
            "INSERT INTO runs(id, created_at, kind, status, payload_json) VALUES(?,?,?,?,?)",
            (rid, datetime.now().isoformat(timespec="seconds"), kind, status, json.dumps(payload, ensure_ascii=False))
        )
        self.conn.commit()
        return rid

    def add_fact(self, tag: str, text: str):
        self.conn.execute(
            "INSERT INTO facts(created_at, tag, text) VALUES(?,?,?)",
            (datetime.now().isoformat(timespec="seconds"), tag, text)
        )
        self.conn.commit()

    def search_facts(self, tag: str = "anchor", limit: int = 12) -> list[dict]:
        cur = self.conn.execute(
            "SELECT created_at, tag, text FROM facts WHERE tag=? ORDER BY created_at DESC LIMIT ?",
            (tag, limit)
        )
        return [{"created_at":a,"tag":t,"text":x} for (a,t,x) in cur.fetchall()]

class EmergenceInvestEngine:
    def __init__(
        self,
        lm: LMStudioOracle,
        builder_model: str,
        auditor_model: str,
        vision_model: str,
        universe_path: str | None = None,
        max_repairs: int = 2,
        vault: Any | None = None
    ):
        self.lm = lm
        self.builder_model = builder_model
        self.auditor_model = auditor_model
        self.vision_model = vision_model
        self.max_repairs = max_repairs
        self.harvester = NewsHarvester()
        self.universe = load_universe(universe_path)
        self.universe_symbols = flatten_symbols(self.universe)
        self.vault = vault or VaultLite()

    def run(self, date: str | None = None) -> dict:
        date = date or datetime.now().strftime("%Y-%m-%d")
        bundle = self.harvester.fetch_today_bundle()
        news_items = bundle.get("news_items", [])
        market = bundle.get("market_snapshot", {})

        if len(news_items) < 40:
            out = {"status":"fail", "error":"insufficient_news_items", "count":len(news_items), "date":date}
            self.vault.save_run("emergence_invest", "fail", out)
            return out

        # 1) clusters
        u1 = PROMPT_CLUSTER.format(
            date=date,
            market_json=json.dumps(market, ensure_ascii=False),
            news_json=json.dumps(news_items, ensure_ascii=False),
        )
        c_raw = self.lm.chat(self.builder_model, SYSTEM_BUILDER, u1, temperature=0.2, max_tokens=2200)
        c = _jload(c_raw) or {}
        clusters = c.get("clusters", [])

        # 2) vault facts (past anchors)
        vault_facts = self.vault.search_facts(tag="anchor", limit=12)

        # 3) ideas
        u2 = PROMPT_IDEAS.format(
            date=date,
            clusters_json=json.dumps(clusters, ensure_ascii=False),
            universe_symbols_json=json.dumps(self.universe_symbols, ensure_ascii=False),
            vault_json=json.dumps(vault_facts, ensure_ascii=False),
            lenses_json=json.dumps(LENSES, ensure_ascii=False),
        )
        i_raw = self.lm.chat(self.builder_model, SYSTEM_BUILDER, u2, temperature=0.25, max_tokens=2600)
        i = _jload(i_raw) or {}
        ideas = i.get("ideas", [])

        result = {"date":date, "market":market, "clusters":clusters, "ideas":ideas}

        # local validate
        failures = validate(result)

        # auditor validate
        a1 = PROMPT_AUDIT.format(result_json=json.dumps(result, ensure_ascii=False))
        a_raw = self.lm.chat(self.auditor_model, SYSTEM_AUDITOR, a1, temperature=0.1, max_tokens=900)
        audit = _jload(a_raw) or {"status":"fail","failures":[{"path":"audit","reason":"invalid json"}]}
        result["audit"] = audit

        # repair loop
        r = 0
        while (failures or audit.get("status") != "pass") and r < self.max_repairs:
            r += 1
            repair_payload = {
                "local_failures": failures,
                "auditor_failures": audit.get("failures", []),
                "constraints": [
                    "clusters>=6", "ideas>=3", "each idea combines>=2 clusters",
                    "each idea includes hedge asset (bonds/gold/silver/copper/cash)",
                    "triggers>=2 and invalidators>=2", "JSON only"
                ]
            }
            repair_prompt = f"""[INPUT JSON]
{json.dumps(result, ensure_ascii=False)}

[REPAIR INSTRUCTIONS]
{json.dumps(repair_payload, ensure_ascii=False)}

Return FULL corrected JSON with keys: date, market, clusters, ideas.
JSON only.
"""
            fixed_raw = self.lm.chat(self.builder_model, SYSTEM_BUILDER, repair_prompt, temperature=0.2, max_tokens=2600)
            fixed = _jload(fixed_raw)
            if not fixed:
                break

            result = {
                "date": date,
                "market": fixed.get("market", market),
                "clusters": fixed.get("clusters", []),
                "ideas": fixed.get("ideas", []),
            }
            failures = validate(result)
            a1 = PROMPT_AUDIT.format(result_json=json.dumps(result, ensure_ascii=False))
            a_raw = self.lm.chat(self.auditor_model, SYSTEM_AUDITOR, a1, temperature=0.1, max_tokens=900)
            audit = _jload(a_raw) or {"status":"fail","failures":[{"path":"audit","reason":"invalid json"}]}
            result["audit"] = audit

        if failures or result["audit"].get("status") != "pass":
            result["status"] = "fail"
            result["audit_local_failures"] = failures
        else:
            result["status"] = "pass"

        self.vault.save_run("emergence_invest", result["status"], result)

        # PASS 결과 중 “과거 패턴 앵커”로 쓸만한 문장 저장(진화 데이터의 씨앗)
        if result["status"] == "pass":
            # 아이디어의 past_anchor를 다시 facts로 축적
            for idea in result.get("ideas", [])[:3]:
                pa = idea.get("past_anchor")
                if pa:
                    self.vault.add_fact("anchor", pa[:400])

        return result

    def analyze_image(self, image_bytes: bytes, mime: str = "image/png") -> dict:
        sys = "You are a visual analyst for PolymathPro. Return JSON only."
        user = """Analyze the image and extract:
{
 "type":"chart|document|ui|other",
 "key_points":[...],
 "market_signals":[...],
 "risks":[...],
 "questions":[...]
}
JSON only.
"""
        raw = self.lm.vision_chat(self.vision_model, sys, user, image_bytes, mime=mime, temperature=0.2, max_tokens=1200)
        j = _jload(raw)
        return j or {"raw": raw}
