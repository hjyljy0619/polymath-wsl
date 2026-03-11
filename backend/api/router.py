from __future__ import annotations
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from typing import Any, Dict, List, Optional, Literal
import datetime

from .state import STATE, set_gate
from .gates import run_gates
from .rag import build_context_pack
from .lmstudio_client import chat as lm_chat
from .patcher import apply_patch, revert_patch
from .vault import save_training_sample, stats as vault_stats
from .training_jobs import start_job, status as training_status
from .model_manager import ensure_model_loaded, ModelRole, get_current_role
from .intent_detector import detect_intent

# 웹 검색 도구 (실시간 정보용)
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).parent.parent))  # polymath 패키지 접근
try:
    from polymath.search_tool import SearchTool
    _search_tool = SearchTool()
except Exception:
    _search_tool = None
    print("[WARN] search_tool 로드 실패 - 웹 검색 비활성화")

try:
    from polymath.logic.distance import select_distant_disciplines
except ImportError:
    select_distant_disciplines = None
    print("[WARN] distance logic 로드 실패")

try:
    from polymath.logic.novelty import check_novelty, register_insight
except ImportError:
    check_novelty = None
    register_insight = None
    print("[WARN] novelty logic 로드 실패")

router = APIRouter(prefix="/api")

class RagReq(BaseModel):
    query: str
    paths: List[str] = ["./"]
    budget_tokens: int = 6000
    top_k: int = 12

class GatesReq(BaseModel):
    preset: Literal["quick", "full"] = "quick"

class PatchApplyReq(BaseModel):
    diff: str
    require_gate_ok: bool = True
    gate_preset: Literal["quick", "full"] = "quick"

class PatchRevertReq(BaseModel):
    session_id: str

class ChatReq(BaseModel):
    mode: Literal["build", "audit", "idea"] = "build"
    message: str
    include_context_pack: bool = True
    context_budget_tokens: int = 2500
    run_tests_before_answer: bool = True

class TrainingSampleReq(BaseModel):
    prompt: str
    assistant: str
    mode: str
    selected_engine: str
    diff: Optional[str] = None
    gate_results: Optional[List[Dict[str, Any]]] = None
    audit_notes: Optional[str] = None
    context_pack: Optional[Dict[str, Any]] = None

class TrainingRunReq(BaseModel):
    preset: str = "quick"

@router.get("/status")
def status():
    current_role = get_current_role()
    return {
        "ok": True,
        "current_model_role": current_role.value if current_role else None,
        "last_gate_ok": STATE.last_gate_ok,
        "last_gate_at": STATE.last_gate_at,
        "last_gate_results": STATE.last_gate_results,
        "last_patch_session": STATE.last_patch_session,
        "last_patch_files": STATE.last_patch_files,
    }

@router.post("/rag/pack")
def rag_pack(req: RagReq):
    return build_context_pack(
        query=req.query,
        paths=req.paths,
        budget_tokens=req.budget_tokens,
        top_k=req.top_k,
    )

@router.post("/gates/run")
def gates_run(req: GatesReq):
    results = run_gates(req.preset)
    set_gate(results)
    return {"ok": True, "results": results}

# [NEW] Intent Preview API - 메시지 전송 전 어떤 모델이 사용될지 미리 알려줌
class IntentReq(BaseModel):
    message: str

@router.post("/intent")
def intent_preview(req: IntentReq):
    """메시지를 분석하여 사용될 모델과 설정을 즉시 반환 (1ms 이내)"""
    intent = detect_intent(req.message)
    
    # 모델 역할 한글 매핑
    role_labels = {
        "builder": "🔨 BUILDER (코딩 전문가)",
        "learner": "💡 LEARNER (아이디어)",
        "auditor": "🔍 AUDITOR (검증/추론)",
        "vision": "👁️ VISION (이미지 분석)",
    }
    
    return {
        "ok": True,
        "mode": intent["mode"],
        "model_role": intent["model_role"],
        "model_label": role_labels.get(intent["model_role"], "🤖 AI"),
        "needs_context": intent["needs_context"],
        "needs_tests": intent["needs_tests"],
        "needs_web_search": intent["needs_web_search"],
    }

def _system_prompt(mode: str, has_web_search: bool = False, has_news_context: bool = False, selected_disciplines: Optional[List[str]] = None) -> str:
    """System Prompt: Only JSON output for News/Emergence Mode"""
    
    if has_news_context:
        return (
            "당신은 박학다식 4-Gate 창발성 엔진입니다. 출력은 **반드시 JSON 형식**으로만 하십시오.\n"
            "**[4-Gate 엄수 사항]**\n"
            "1. Gate A(Evidence): <NEWS_ARTICLES> 본문에서 120자 이내의 [quote]를 정확히 추출하십시오. 없는 내용은 창조하지 마십시오.\n"
            "2. Gate B(Novelty): 뻔한 상식은 배제하고, 기존 통념을 뒤집는 '파괴적 시각'을 제시하십시오.\n"
            f"3. Gate C(Distance): 다음 3개 학문과의 연결을 반드시 시도하십시오: **{', '.join(selected_disciplines) if selected_disciplines else '무작위 이질적 학문'}**.\n"
            "4. Gate D(Falsification): 모든 아이디어는 '이 조건이면 내 가설은 틀린 것이다'라는 [falsify] 조건을 포함해야 합니다.\n"
            "5. **Gate E(Economic Impact):** 아이디어와 연결되는 구체적인 **전통 자산(주식 Ticker, 채권, 원자재)** 또는 **암호화폐**를 명시하십시오. 모호한 조언은 금지합니다.\n\n"
            "**[JSON 구조]**\n"
            "{\n"
            "  \"chain_of_thought\": \"[단계1] 뉴스 팩트 분석 -> [단계2] 미세 신호(Micro-Signal) 포착 -> [단계3] 이질적 학문 결합 -> [단계4] 대담한 가설 도출\",\n"
            "  \"issues\": [\n"
            "    {\n"
            "      \"headline\": \"이슈 제목\",\n"
            "      \"sources\": [{\"idx\": 기사번호, \"title\": \"제목\", \"url\": \"URL\", \"quote\": \"본문 인용(120자)\"}],\n"
            "      \"facts\": [\"수치팩트1\", \"수치팩트2\"],\n"
            "      \"impact_chain\": \"A -> B -> C\",\n"
            "      \"uncertainty\": \"체크포인트\"\n"
            "    }\n"
            "  ],\n"
            "  \"idea\": {\n"
            "    \"hypothesis\": \"창발적 가설\",\n"
            "    \"sources\": [{\"idx\": 기사번호, \"quote\": \"본문 인용\"}],\n"
            "    \"falsify\": \"반증 조건\",\n"
            "    \"signal\": \"관측 트리거\",\n"
            "    \"action\": \"실행 전략\",\n"
            "    \"risk\": \"리스크\",\n"
            "    \"disciplines\": [\"학문1\", \"학문2\"],\n"
            "    \"investment\": {\n"
            "      \"asset\": \"구체적 자산명 (예: NASDAQ: NVDA, Gold Futures, KRW/USD)\",\n"
            "      \"logic\": \"투자 논리\",\n"
            "      \"duration\": \"단기/중기/장기\"\n"
            "    }\n"
            "  }\n"
            "}"
        )

    base = (
        "당신은 Polymath Pro의 AI 전략가입니다. 한국어로 답변하십시오.\n"
        "1. **Emergent CoT**: 답변 전 `[추론]` 섹션을 통해 논리적 도출 과정을 증명하십시오.\n"
        "2. **과학적 실용주의**: 부의 축적과 연결되는 실험 가능한 설계를 제시하십시오.\n"
    )
    
    if mode == "audit":
        return base + "당신은 Auditor입니다. 코드의 결함을 찾아 Diff를 제안하십시오."
    if mode == "idea":
        return base + "당신은 Learner입니다. 창의적인 아이디어를 제안하십시오."
    return base + "당신은 Builder입니다. 사용자의 요청에 코드로 답하십시오."

def debug_news_payload(packed_text: str):
    import re
    print("\n[NEWS DEBUG] Checking Payload...")
    match = re.search(r"<NEWS_ARTICLES>(.*?)</NEWS_ARTICLES>", packed_text, re.DOTALL)
    if not match:
        print("[NEWS DEBUG] ❌ No <NEWS_ARTICLES> tag found in context!")
        return
    content = match.group(1)
    items = re.findall(r"\[(\d+)\] (.*?)\nURL: (.*?)\nTEXT:\n(.*?)(?=\n\[\d+\]|\Z)", content, re.DOTALL)
    print(f"[NEWS DEBUG] used_articles = {len(items)}")
    for i, (idx, title, url, text) in enumerate(items[:2]):
        print(f"TITLE={title.strip()}")
        print(f"URL={url.strip()}")
        print(f"TEXT_HEAD={text.strip()[:200].replace(chr(10), ' ')}")
        print("---")

# === Patch A/B Helpers ===
import re
import json

def is_article_url(url: str) -> bool:
    if not url: return False
    if "naver.com" in url: return bool(re.search(r"/(mnews/)?article/\d+/\d+", url))
    if "daum.net" in url: return bool(re.search(r"/v/\d+", url))
    if "kbs.co.kr" in url: return ("news/view.do" in url) or bool(re.search(r"/news/.*\d", url))
    if "imbc.com" in url: return ("/article/" in url) or ("/news/" in url)
    if "news.google.com" in url: return False
    path = url.split("://")[-1].split("/", 1)[-1]
    if not path or len(path) < 5: return False
    return True

def quote_ok(articles: List[Dict[str, Any]], idx_str: Any, quote_text: str) -> bool:
    """[Gate 1] Evidence Gate: 인용구가 실제 본문에 존재하는지 백엔드에서 강제 검증"""
    if not quote_text or len(str(quote_text).strip()) < 12:
        return False
    try:
        idx = int(idx_str) - 1
        if 0 <= idx < len(articles):
            article_text = articles[idx].get("text", "")
            return str(quote_text).strip() in article_text
    except (ValueError, TypeError):
        pass
    return False

def validate_and_filter_emergence(raw_json_str: str, articles: List[Dict[str, Any]]) -> Dict[str, Any]:
    """
    [Gate A-E System] 
    LLM 응답을 파싱하고 4-Gate를 검증.
    [Relaxed Policy] 실패 시 폐기(Nullify)하지 않고 'validation_status'에 경고를 남김.
    """
    try:
        # Markdown backticks 제거 및 JSON 파싱
        clean_json = re.sub(r"```json\s?|\s?```", "", raw_json_str).strip()
        data = json.loads(clean_json)
    except Exception as e:
        print(f"[EmergenceGate] ❌ JSON Parse Error: {e}")
        return {"error": "Invalid Format", "raw": raw_json_str}

    validation_warnings = []

    # 1. Evidence Gate (이슈 5개 검증)
    valid_issues = []
    for issue in data.get("issues", []):
        sources = issue.get("sources", [])
        if sources and all(quote_ok(articles, s.get("idx"), s.get("quote")) for s in sources):
            valid_issues.append(issue)
        else:
            # 경고를 남기고 이슈는 포함시킴 (사용자가 판단하도록)
            headline = issue.get('headline', 'Unknown')
            validation_warnings.append(f"Issue Evidence Weak: {headline}")
            valid_issues.append(issue) 

    # 2. Falsification Gate (아이디어 검증)
    idea = data.get("idea", {})
    idea_sources = idea.get("sources", [])
    if idea:
        if not (idea_sources and all(quote_ok(articles, s.get("idx"), s.get("quote")) for s in idea_sources)):
            validation_warnings.append("Idea Evidence Weak")
    
    # 반증 조건/시그널 필수 체크
    if idea and not (idea.get("falsify") and idea.get("signal") and idea.get("action")):
         validation_warnings.append("Incomplete Gates (Falsify/Signal missing)")

    # [Gate B] Novelty Check (중복 검사)
    if idea and data["idea"] is not None and check_novelty:
        hyp = idea.get("hypothesis", "")
        if not check_novelty(hyp):
             validation_warnings.append(f"Not Novel (Similar to past insight)")
             # 중복이어도 일단 보여줌 (사용자가 재판단)
        else:
            if register_insight:
                register_insight(
                    hypothesis=hyp, 
                    disciplines=idea.get("disciplines", []),
                    falsify=idea.get("falsify", "")
                )

    data["issues"] = valid_issues
    data["validation_warnings"] = validation_warnings # 프론트엔드에 경고 전달
    return data

@router.post("/chat")
def chat(req: ChatReq):
    # [Full Auto Mode] Intent Detector로 질문 의도 자동 분석
    intent = detect_intent(req.message)
    
    # 0) Auto-determined settings (완전 자동화!)
    auto_mode = intent.get("mode", "build")
    auto_model_role = intent.get("model_role", "builder")
    auto_needs_context = intent.get("needs_context", False)
    auto_needs_tests = intent.get("needs_tests", False)
    auto_needs_web_search = intent.get("needs_web_search", False)  # [NEW] 웹 검색 필요 여부
    
    # [NEW] 웹 검색 수행 (실시간 정보 필요 시)
    web_search_result = None
    print(f"[WebSearch] needs_web_search={auto_needs_web_search}, search_tool={'OK' if _search_tool else 'None'}")
    
    if auto_needs_web_search and _search_tool:
        try:
            web_search_result = _search_tool.search(req.message, k=5)
            if web_search_result:
                print(f"[WebSearch] ✅ 검색 완료: {len(web_search_result)}자 결과")
            else:
                print(f"[WebSearch] ⚠️ 검색 결과 비어있음")
        except Exception as e:
            print(f"[WebSearch] ❌ 검색 실패: {e}")
    
    # 1) Optional gates (테스트) - Intent 결과에 따라 자동 결정
    if auto_needs_tests:
        results = run_gates("quick")
        set_gate(results)

    # 2) Context Pack - Intent 결과에 따라 자동 결정
    pack = None
    has_news_context = False
    
    if auto_needs_context:
        pack = build_context_pack(
            query=req.message,
            paths=["./"],
            budget_tokens=req.context_budget_tokens,
            top_k=12,
        )
        # Check for News Tags in pack (Patch 3 Fix)
        if pack and "<NEWS_ARTICLES>" in pack.get("packed_text", ""):
            has_news_context = True
            # ✅ Debug Log Trigger
            debug_news_payload(pack["packed_text"])
            
    # 3) Model Selection - Intent 결과에 따라 자동 결정 (완전 자동화!)
    role_map = {
        "builder": ("Builder", ModelRole.BUILDER),
        "auditor": ("Auditor", ModelRole.AUDITOR),
        "learner": ("Learner", ModelRole.LEARNER),
        "vision": ("Vision", ModelRole.VISION),
    }
    role, model_role = role_map.get(auto_model_role, ("Builder", ModelRole.BUILDER))

    user_msg = req.message
    
    # [Vision Logic] 
    # If req.message is a JSON string (Vision Payload), switch to Vision model!
    is_vision_request = auto_model_role == "vision"
    
    # [Auto-Switching] 해당 역할의 모델이 로드되었는지 확인하고, 아니면 교체!
    try:
        ensure_model_loaded(model_role)
    except Exception as e:
        raise HTTPException(status_code=503, detail=f"모델 교체 실패: {e}. 잠시 후 다시 시도해주세요.")
    
    # Context Pack + 웹 검색 결과 조합
    context_parts = []
    
    # [NEW] 웹 검색 결과 추가 (실시간 정보)
    if web_search_result:
        context_parts.append(f"📰 **[웹 검색 결과]**\n{web_search_result}")
    
    # Context Pack 추가
    if pack:
        context_parts.append(f"📚 **[프로젝트 컨텍스트]**\n{pack['packed_text']}")
    
    # user_msg 조합
    if context_parts:
        if is_vision_request:
            try:
                content_list = json.loads(req.message)
                for item in content_list:
                    if item.get("type") == "text":
                        item["text"] += "\n\n" + "\n\n".join(context_parts) + "\n"
                        break
                user_msg = json.dumps(content_list)
            except:
                user_msg = f"{req.message}\n\n" + "\n\n".join(context_parts) + "\n"
        else:
            # ✅ [Important] LM Studio의 n_keep 에러를 방지하기 위해 컨텍스트를 사용자 메시지에 명확히 포함
            user_msg = f"### [SEARCH & CONTEXT]\n" + "\n\n".join(context_parts) + f"\n\n### [USER QUESTION]\n{req.message}\n"

    try:
        # [Distance Gate] 학문 추천 (뉴스 모드일 때만)
        selected_disciplines = None
        if has_news_context and select_distant_disciplines:
            try:
                # 사용자 메시지 + 패크 내용을 합쳐서 판단하면 좋겠지만, 
                # 일단 사용자 질문 의도를 기준으로 거리를 둠
                selected_disciplines = select_distant_disciplines(req.message, k=3)
                print(f"[DistanceGate] Selected for Fusion: {selected_disciplines}")
            except Exception as e:
                print(f"[DistanceGate] Error: {e}")

        system_msg = _system_prompt(
            auto_mode, 
            has_web_search=bool(web_search_result),
            has_news_context=has_news_context,
            selected_disciplines=selected_disciplines
        )
        ans = lm_chat(role=role, system=system_msg, user=user_msg)
        
        # ✅ [Gate Integration] 뉴스 모드일 때만 4-Gate 백엔드 검증 가동
        emergence_data = None
        if has_news_context and pack:
            items = pack.get("items", [])
            data = validate_and_filter_emergence(ans, items)
            
            if "error" in data:
                # JSON 파싱 실패 시, 최소한의 구조를 갖춰 노출하거나 재시도 요청 문구로 대체
                ans = "❌ [4-Gate 통과 실패] 모델이 유효한 JSON 형식을 생성하지 못했습니다. 추론 시간을 더 확보하거나 다시 시도해 주세요."
            else:
                emergence_data = data  # Frontend 전달용 데이터 저장
                # 성공 시 예쁘게 포맷팅 (JSON -> Markdown)
                issues_md = "### (1) 오늘의 이슈 5개\n"
                for issue in data.get("issues", []):
                    s = issue.get("sources", [{}])[0]
                    # Safe get with defaults
                    title = s.get("title", "Unknown Source")
                    quote = s.get("quote", "No quote")
                    facts = issue.get("facts", [])
                    # Join safe for non-string elements just in case
                    facts_str = ', '.join(str(f) for f in facts)
                    
                    issues_md += f"- **{issue.get('headline', 'Untitled')}**\n"
                    issues_md += f"  - [근거] {title} | \"{quote}\"\n"
                    issues_md += f"  - [팩트] {facts_str} | [영향] {issue.get('impact_chain', '')}\n"
                    issues_md += f"  - [불확실성] {issue.get('uncertainty', '')}\n"
                
                idea = data.get("idea")
                idea_md = "\n### (2) 창발적 검증 아이디어 1개\n"
                if idea:
                    idea_md += f"- **가설**: {idea.get('hypothesis', '')}\n"
                    idea_md += f"  - [반증조건]: {idea.get('falsify', '')}\n"
                    idea_md += f"  - [시그널]: {idea.get('signal', '')} | [지식합성]: {idea.get('action', '')}\n"
                    idea_md += f"  - [타켓/리스크]: {idea.get('risk', '')}\n"
                else:
                    idea_md += "_[시스템 고지] 이 아이디어는 4-Gate 검증(증거/반증 부족)을 통과하지 못해 폐기되었습니다._\n"
                
                ans = issues_md + idea_md
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"LM Studio call failed: {e}")

    return {
        "mode": auto_mode,
        "selected_engine": role,
        "assistant_message": ans,
        "context_pack": pack,
        "web_search_used": bool(web_search_result),  # [NEW] Frontend에 웹 검색 사용 여부 알림
        "emergence_data": locals().get("emergence_data"), # [NEW] 구조화된 데이터 전달
    }

@router.post("/patch/apply")
def patch_apply(req: PatchApplyReq):
    # gate check
    if req.require_gate_ok:
        results = run_gates(req.gate_preset)
        set_gate(results)
        if not STATE.last_gate_ok:
            raise HTTPException(status_code=400, detail="Gate failed. Refusing to apply patch.")

    try:
        session_id, files = apply_patch(req.diff)
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Patch apply failed: {e}")

    STATE.last_patch_session = session_id
    STATE.last_patch_files = files
    return {"ok": True, "session_id": session_id, "changed_files": files}

@router.post("/patch/revert")
def patch_revert(req: PatchRevertReq):
    try:
        restored = revert_patch(req.session_id)
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Patch revert failed: {e}")
    return {"ok": True, "restored_files": restored}

@router.post("/vault/training-sample")
def vault_training_sample(req: TrainingSampleReq):
    # “승인본” 저장은 gate ok일 때를 권장하지만 강제까지는 안 함
    obj = req.model_dump()
    return save_training_sample(obj)

@router.get("/vault/stats")
def vault_stats_api():
    return vault_stats()

@router.post("/training/run")
def training_run(req: TrainingRunReq):
    return start_job(preset=req.preset)

@router.get("/training/status")
def training_status_api():
    return training_status()


# === NEW: File Upload Endpoint (Streaming) ===
from fastapi import UploadFile, File
import shutil
from pathlib import Path

# 파일 저장 경로: backend/data/uploads
UPLOAD_DIR = Path("./data/uploads")
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)

@router.post("/upload")
def upload_file(file: UploadFile = File(...)):
    """
    파일 업로드 처리 (메모리 안전: Streaming)
    - 허용: 모든 파일 (사용자 요청으로 이미지 제한 해제)
    - 주의: 이미지는 Vision 모델이 아니면 내용을 읽을 수 없음.
    """
    # 1. 확장자 검사 (Security Only - 실행 파일 등만 차단)
    filename = file.filename.lower()
    # 사용자 요청으로 jpg/png 등 미디어 파일 허용으로 변경
    # 진짜 위험한 파일만 차단 (exe, bat, dll, sh 등)
    blocked_exts = [".exe", ".bat", ".cmd", ".sh", ".dll"]
    if any(filename.endswith(ext) for ext in blocked_exts):
        raise HTTPException(status_code=400, detail="실행 파일(.exe, .bat 등)은 보안상 업로드할 수 없습니다.")

    # 2. 파일 저장 (Streaming to Disk)
    save_path = UPLOAD_DIR / file.filename
    try:
        with save_path.open("wb") as buffer:
            shutil.copyfileobj(file.file, buffer)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"파일 저장 실패: {e}")
    finally:
        file.file.close()

    # 3. (Optional) RAG 인덱싱 트리거 또는 로깅
    return {
        "ok": True, 
        "filename": file.filename, 
        "path": str(save_path),
        "message": f"파일이 업로드되었습니다: {file.filename}"
    }

@router.get("/news")
def get_news(limit: int = 20, scope: str = "KR", include_report: bool = True):
    from polymath.vault_db import vault
    try:
        from polymath.news.news_ingestor import NewsIngestor 
        ingestor = NewsIngestor()
    except Exception as e:
        print(f"[NewsRouter] Failed to load NewsIngestor: {e}")
        return {"ok": False, "error": "NewsIngestor Load Failed"}

    # ✅ [Freshness Check] 본문이 있는 최신 기사가 1개라도 있는지 확인
    latest_news = vault.get_recent_news(scopes=[scope], limit=10, max_age_hours=6)
    has_fresh_content = any((it.get("full_text") or it.get("text") or "").strip() for it in latest_news)
    
    if not has_fresh_content:
        try:
            print(f"[NewsRouter] No fresh content found. Triggering sync for {scope}...")
            from polymath.news.rss_collector import collect_news_sync
            collect_news_sync(scope)
        except Exception as e:
            print(f"[NewsRouter] Sync failed: {e}")

    # ✅ Patch A: 10x Oversampling + URL Gate + Quality Gate
    raw = vault.get_recent_news(scopes=[scope], limit=limit * 10)
    valid = []
    skipped = {"url_gate": 0, "missing_text": 0, "quality_fail": 0, "date_filter": 0}

    import datetime
    today = datetime.date.today()
    # 후보 문자열들: "2026-02-07", "07 Feb 2026", "Feb 07 2026"
    today_iso = today.strftime("%Y-%m-%d")
    today_human = today.strftime("%d %b %Y") # "07 Feb 2026"

    for it in raw:
        url = it.get("final_url") or it.get("url") or it.get("link") or ""
        text = (it.get("full_text") or it.get("article_text") or it.get("text") or "").strip()
        pub_at = it.get("published_at") or it.get("pubDate") or ""
        
        # 1. Basic Text & URL Gate
        if not text:
            skipped["missing_text"] += 1
            continue
        if not is_article_url(url):
            skipped["url_gate"] += 1
            continue

        # 2. Strict Date Filtering (Today or Within 24h)
        date_ok = False
        if not pub_at:
            date_ok = True # 날짜 없으면 일단 허용 (품질 게이트에서 걸러짐)
        else:
            pub_str = str(pub_at)
            if (today_iso in pub_str) or (today_human in pub_str):
                date_ok = True
            else:
                # 파싱 시도
                try:
                    from datetime import datetime as dt_obj
                    # Fri, 06 Feb 2026 07:36:03 GMT -> %a, %d %b %Y %H:%M:%S %Z
                    parsed = None
                    for fmt in ["%a, %d %b %Y %H:%M:%S %Z", "%Y-%m-%d %H:%M:%S", "%d %b %Y %H:%M:%S"]:
                        try:
                            parsed = dt_obj.strptime(pub_str, fmt)
                            break
                        except: continue
                    
                    if parsed is not None:
                        # 오늘이거나 24시간 이내인 경우만 허용
                        if (dt_obj.now() - parsed).total_seconds() < 86400:
                            date_ok = True
                except:
                    pass
        
        if not date_ok:
            skipped["date_filter"] += 1
            continue

        # 3. Quality Gate
        q = ingestor._analyze_quality(text)
        if not q.get("ok"):
            skipped["quality_fail"] += 1
            continue

        valid.append({
            "title": (it.get("title") or "")[:200],
            "url": url,
            "published_at": it.get("published_at") or it.get("pubDate") or "",
            "text": text[:1000], # ✅ Quality Expanded Truncation (1,000 chars)
            "quality": q,
        })
        if len(valid) >= limit: break

    resp: Dict[str, Any] = {"ok": True, "count": len(valid), "items": valid}
    if include_report:
        resp["report"] = {"raw": len(raw), "valid": len(valid), "skipped": skipped}
    if len(valid) < 3:
        resp["warning"] = "valid_articles_too_few"

    return resp
