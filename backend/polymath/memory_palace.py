# -*- coding: utf-8 -*-
"""
MemoryPalace - 장기기억 저장소 (ChromaDB 벡터 검색 버전)

기능:
- 대화 내용 저장 (add_dialogue)
- 의미 기반 유사 검색 (get_relevant_context)
- 정보 추출 및 구조화 저장
"""
from __future__ import annotations
from dataclasses import dataclass, asdict
from typing import Dict, Any, List, Optional, Tuple
import time
import json
import re
import os
from pathlib import Path
import hashlib

@dataclass
class MemoryItem:
    key: str
    value: Any
    ts: float

class MemoryPalace:
    """
    장기 기억 저장소 - ChromaDB 벡터 검색 지원
    
    기능:
    - 대화 내용 저장 (add_dialogue)
    - 의미 기반 검색 (get_relevant_context)
    - 정보 추출 (이름, 선호도 등)
    """
    
    def __init__(self, storage_path: Path = None):
        self._store: Dict[str, MemoryItem] = {}
        self._dialogues: List[Dict] = []
        self._extracted_facts: Dict[str, str] = {}  # 구조화된 정보
        self._dataset_cache: Dict[str, Dict[str, Any]] = {}  # 파일 기반 데이터셋 인덱스(Chroma 없을 때)
        
        # 저장 경로 설정
        if storage_path is None:
            home = os.getenv("POLYMATH_HOME")
            project_root = Path(home).resolve() if home else Path(__file__).parent.parent
            storage_path = project_root / "vault" / "memory"
        
        self.storage_path = storage_path
        self.storage_path.mkdir(parents=True, exist_ok=True)
        self.memory_file = self.storage_path / "long_term_memory.json"
        self.facts_file = self.storage_path / "extracted_facts.json"
        self.datasets_index_file = self.storage_path / "datasets_index.json"
        
        # ChromaDB 초기화
        self._chroma_available = False
        self._collection = None
        self._init_chromadb()
        
        # 기존 기억 로드
        self._load_memory()
        self._load_facts()
        self._load_datasets_index()
        # 데이터셋 자동 인덱싱 (존재하면)
        self._ingest_datasets()

    def _init_chromadb(self):
        """ChromaDB 초기화 (실패해도 fallback으로 작동)"""
        try:
            import chromadb
            from chromadb.config import Settings
            
            chroma_path = self.storage_path / "chroma_db"
            chroma_path.mkdir(parents=True, exist_ok=True)
            
            self._chroma_client = chromadb.PersistentClient(
                path=str(chroma_path),
                settings=Settings(anonymized_telemetry=False)
            )
            
            self._collection = self._chroma_client.get_or_create_collection(
                name="polymath_memory",
                metadata={"description": "Polymath AI 장기 기억"}
            )
            
            self._chroma_available = True
            print(f"[OK] ChromaDB initialized (docs: {self._collection.count()})")
            
        except ImportError:
            print("[INFO] ChromaDB not installed, using file-based memory")
        except Exception as e:
            print(f"[WARN] ChromaDB init failed: {e}, using file-based memory")

    def _load_memory(self):
        """저장된 기억 로드"""
        if self.memory_file.exists():
            try:
                data = json.loads(self.memory_file.read_text(encoding="utf-8"))
                self._dialogues = data.get("dialogues", [])
                self._dialogues = self._dialogues[-100:]
                print(f"[OK] MemoryPalace: {len(self._dialogues)} dialogues loaded")
            except Exception as e:
                print(f"[WARN] Memory load failed: {e}")
                self._dialogues = []

    def _load_facts(self):
        """추출된 사실 로드"""
        if self.facts_file.exists():
            try:
                self._extracted_facts = json.loads(
                    self.facts_file.read_text(encoding="utf-8")
                )
                print(f"[OK] Extracted facts: {len(self._extracted_facts)}")
            except:
                self._extracted_facts = {}

    def _save_memory(self):
        """기억 저장"""
        try:
            data = {
                "last_updated": time.strftime("%Y-%m-%d %H:%M:%S"),
                "dialogues": self._dialogues[-100:]
            }
            self.memory_file.write_text(
                json.dumps(data, ensure_ascii=False, indent=2),
                encoding="utf-8"
            )
        except Exception as e:
            print(f"[WARN] Memory save failed: {e}")

    def _save_facts(self):
        """추출된 사실 저장"""
        try:
            self.facts_file.write_text(
                json.dumps(self._extracted_facts, ensure_ascii=False, indent=2),
                encoding="utf-8"
            )
        except Exception as e:
            print(f"[WARN] Facts save failed: {e}")

    def _load_datasets_index(self):
        """데이터셋 인덱스 로드 (재인덱싱 방지용)"""
        if self.datasets_index_file.exists():
            try:
                self._dataset_cache = json.loads(self.datasets_index_file.read_text(encoding="utf-8"))
                if not isinstance(self._dataset_cache, dict):
                    self._dataset_cache = {}
            except Exception:
                self._dataset_cache = {}

    def _save_datasets_index(self):
        """데이터셋 인덱스 저장"""
        try:
            self.datasets_index_file.write_text(
                json.dumps(self._dataset_cache, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
        except Exception as e:
            print(f"[WARN] Datasets index save failed: {e}")

    def _file_fingerprint(self, p: Path) -> str:
        """파일 변경 감지용 지문"""
        try:
            stat = p.stat()
            raw = f"{p.as_posix()}::{stat.st_size}::{int(stat.st_mtime)}".encode("utf-8", errors="ignore")
            return hashlib.sha256(raw).hexdigest()[:16]
        except Exception:
            return ""

    def _read_dataset_preview(self, p: Path, max_chars: int = 6000) -> str:
        """데이터셋을 검색용 텍스트로 축약"""
        suffix = p.suffix.lower()
        name = p.name

        # CSV
        if suffix == ".csv":
            try:
                lines = p.read_text(encoding="utf-8", errors="ignore").splitlines()
                head = "\n".join(lines[:50])
                return f"[DATASET:CSV] {name}\n{head}"[:max_chars]
            except Exception as e:
                return f"[DATASET:CSV] {name}\n(미리보기 실패: {e})"[:max_chars]

        # JSON / JSONL
        if suffix in [".json", ".jsonl"]:
            try:
                text = p.read_text(encoding="utf-8", errors="ignore")
                return f"[DATASET:JSON] {name}\n{text[:max_chars]}"
            except Exception as e:
                return f"[DATASET:JSON] {name}\n(미리보기 실패: {e})"[:max_chars]

        # Parquet (선택 의존성)
        if suffix == ".parquet":
            try:
                import pandas as pd  # type: ignore
                df = pd.read_parquet(p)
                preview = df.head(20).to_string(index=False)
                cols = ", ".join([str(c) for c in df.columns[:50]])
                return f"[DATASET:PARQUET] {name}\ncolumns: {cols}\n\n{preview}"[:max_chars]
            except Exception as e:
                return f"[DATASET:PARQUET] {name}\n(미리보기 실패: {e})"[:max_chars]

        # 기타 파일
        try:
            text = p.read_text(encoding="utf-8", errors="ignore")
            return f"[DATASET:FILE] {name}\n{text[:max_chars]}"
        except Exception:
            return f"[DATASET:FILE] {name}\n(텍스트로 읽을 수 없는 파일)"[:max_chars]

    def _ingest_datasets(self):
        """
        backend/data/datasets 폴더의 파일을 '공식 자료'로 간주하고 인덱싱.
        - ChromaDB가 있으면 벡터 컬렉션에 저장(메타데이터 type=dataset)
        - 없으면 파일 기반 캐시에 미리보기 텍스트 저장
        """
        try:
            home = os.getenv("POLYMATH_HOME")
            project_root = Path(home).resolve() if home else Path(__file__).parent.parent
            datasets_dir = project_root / "data" / "datasets"
            if not datasets_dir.exists():
                return

            changed = False
            for p in sorted(datasets_dir.glob("*")):
                if not p.is_file():
                    continue

                fp = self._file_fingerprint(p)
                if not fp:
                    continue

                cached = self._dataset_cache.get(p.name, {})
                if cached.get("fingerprint") == fp:
                    continue  # 변경 없음

                preview = self._read_dataset_preview(p)
                self._dataset_cache[p.name] = {
                    "fingerprint": fp,
                    "path": str(p),
                    "preview": preview,
                    "ts": time.time(),
                }
                changed = True

                # ChromaDB 인덱싱
                if self._chroma_available and self._collection:
                    try:
                        doc_id = f"ds_{p.name}"
                        # upsert 성격: 동일 id가 있으면 삭제 후 재추가
                        try:
                            self._collection.delete(ids=[doc_id])
                        except Exception:
                            pass
                        self._collection.add(
                            documents=[preview],
                            ids=[doc_id],
                            metadatas=[{"type": "dataset", "name": p.name, "path": str(p), "ts": time.time()}],
                        )
                    except Exception as e:
                        print(f"[WARN] ChromaDB dataset save failed: {e}")

            if changed:
                self._save_datasets_index()
        except Exception as e:
            print(f"[WARN] Dataset ingest failed: {e}")

    def search_datasets(self, query: str, max_results: int = 3) -> str:
        """
        공식 자료(데이터셋)에서 관련 텍스트 반환.
        - ChromaDB가 있으면 type=dataset 문서에서 검색
        - 없으면 파일 기반 미리보기에서 키워드 매칭
        """
        query = (query or "").strip()
        if not query:
            return ""

        hits: List[str] = []

        # 1) ChromaDB
        if self._chroma_available and self._collection and self._collection.count() > 0:
            try:
                results = self._collection.query(
                    query_texts=[query],
                    n_results=min(max_results, self._collection.count()),
                    where={"type": "dataset"},
                )
                docs = (results or {}).get("documents") or []
                if docs and docs[0]:
                    for doc in docs[0][:max_results]:
                        if doc and doc not in hits:
                            hits.append(doc[:800])
            except Exception as e:
                print(f"[WARN] ChromaDB dataset search failed: {e}")

        # 2) File-based fallback
        if not hits and self._dataset_cache:
            q = query.lower()
            scored: List[Tuple[int, str]] = []
            for name, obj in self._dataset_cache.items():
                prev = (obj.get("preview") or "")
                score = prev.lower().count(q)
                # 단어 단위 히트도 보강
                if score == 0:
                    for w in q.split():
                        if len(w) >= 2:
                            score += prev.lower().count(w)
                if score > 0:
                    scored.append((score, name))
            scored.sort(reverse=True)
            for _, name in scored[:max_results]:
                prev = self._dataset_cache[name].get("preview") or ""
                hits.append(prev[:800])

        if not hits:
            return ""

        # “찾아봤다/이전에” 같은 메타를 유발하지 않게, 자료 자체만 제공
        joined = "\n\n".join(hits)
        return f"[내부 저장 자료 발췌]\n{joined}"

    def get_dataset_stats(self) -> Dict[str, Any]:
        """데이터셋 인덱스 상태(디버깅/상태 화면용)"""
        try:
            names = sorted(list(self._dataset_cache.keys()))
        except Exception:
            names = []
        return {
            "indexed_count": len(names),
            "names": names[:50],
            "chroma_available": bool(self._chroma_available),
        }

    def is_available(self) -> bool:
        """기억 시스템 사용 가능 여부"""
        return True

    def _extract_info(self, text: str) -> List[Tuple[str, str]]:
        """텍스트에서 핵심 정보 추출"""
        extracted = []
        
        # 이름 패턴 - "난 한정윤이야", "내 이름은 한정윤이야" 등 처리
        # 핵심: 이름 뒤에 붙는 "이야/야/이에요" 등을 캡처 그룹 밖에 둠
        name_patterns = [
            # "내 이름은 한정윤이야" - 어미를 캡처 그룹 밖에 명시
            r"(?:난|나는|내\s*이름은?)\s*([가-힣]{2,5})(?:이야|야|이에요|예요|입니다|요)(?:\s|$|\.|,|!|\?)",
            # "한정윤이라고 불러/해" 형태
            r"([가-힣]{2,5})(?:이?라고?\s*(?:해|불러))",
            # fallback: 어미 없이 끝나는 경우 "내 이름은 한정윤"
            r"(?:내\s*이름은?)\s*([가-힣]{2,5})(?:\s|$|\.|,|!|\?)",
        ]
        for pattern in name_patterns:
            match = re.search(pattern, text)
            if match:
                name = match.group(1).strip()
                # AI 이름과 혼동 방지
                if name.lower() in ["polymath", "폴리매스", "ai", "에이아이"]:
                    continue
                # 어미가 혹시 포함되어 있으면 제거 (안전장치)
                for suffix in ["이야", "야", "입니다", "이에요", "예요", "요", "이"]:
                    if name.endswith(suffix) and len(name) > len(suffix) + 1:
                        name = name[:-len(suffix)]
                        break
                if len(name) >= 2 and len(name) <= 10:
                    extracted.append(("이름", name))
                    print(f"[MEMORY] 이름 추출 성공: {name}")
                    break
        
        # 좋아하는 것 패턴 - "거/것/게" 같은 대명사 제외
        like_patterns = [
            r"(?:난|나는?|저는?)\s*([가-힣a-zA-Z0-9]{2,})(?:을|를|도|은|는)?\s*좋아(?:해|함|합니다)",  # 난 딸기를 좋아해
            r"([가-힣a-zA-Z0-9]{2,})(?:을|를|도|은|는)?\s*좋아(?:해|함|합니다)",  # 딸기를 좋아해
        ]
        # 제외할 단어 (STOPWORDS - 의문사, 대명사, 조사, 동사 등 의미 없는 단어)
        exclude_words = {
            # 의문사
            "무엇", "무었", "뭐", "뭘", "어떤", "누구", "언제", "어디", "어떻게", "왜",
            # 대명사
            "거", "것", "게", "걸", "걸로", "내가", "내", "나", "제가", "저", "너", "우리",
            # 부사/조사
            "정말", "진짜", "너무", "그냥", "함께", "좀", "많이", "매우",
            # 동사형
            "좋아해", "좋아", "싫어", "싫어해",
        }

        
        for pattern in like_patterns:
            match = re.search(pattern, text)
            if match:
                item = match.group(1).strip()
                # 조사 제거
                for particle in ["을", "를", "이", "가", "은", "는", "도"]:
                    if item.endswith(particle) and len(item) > len(particle):
                        item = item[:-len(particle)]
                        break
                
                # 제외 단어 필터링
                if item in exclude_words:
                    continue
                
                if len(item) >= 2:
                    extracted.append(("좋아하는것", item))
        
        # 싫어하는 것 패턴
        hate_patterns = [
            r"([가-힣a-zA-Z0-9]+)(?:을|를)?\s*싫어(?:해|함|합니다)",
        ]
        for pattern in hate_patterns:
            match = re.search(pattern, text)
            if match:
                item = match.group(1).strip()
                extracted.append(("싫어하는것", item))
        
        # 직업/관심사 패턴
        job_patterns = [
            r"(?:나는?|난)\s*([가-힣a-zA-Z]+)(?:야|이야|입니다|이에요)",
        ]
        for pattern in job_patterns:
            match = re.search(pattern, text)
            if match:
                job = match.group(1).strip()
                if job not in ["이름", "뭐", "누구"] and len(job) >= 2:
                    extracted.append(("관심사/직업", job))
        
        return extracted

    def add_dialogue(self, user_input: str, ai_response: str):
        """대화 내용 저장 + 정보 추출"""
        dialogue_id = f"dlg_{int(time.time() * 1000)}"
        
        dialogue = {
            "id": dialogue_id,
            "ts": time.time(),
            "user": user_input,
            "ai": ai_response[:500]
        }
        self._dialogues.append(dialogue)
        
        # 정보 추출
        extracted = self._extract_info(user_input)
        for key, value in extracted:
            # 좋아하는 것, 싫어하는 것은 리스트로 누적 저장
            if key in ["좋아하는것", "싫어하는것"]:
                if key not in self._extracted_facts:
                    self._extracted_facts[key] = []
                if isinstance(self._extracted_facts[key], str):
                    # 기존 문자열을 리스트로 변환
                    self._extracted_facts[key] = [self._extracted_facts[key]]
                if value not in self._extracted_facts[key]:
                    self._extracted_facts[key].append(value)
                    print(f"[SAVE] Info added: {key} += {value}")
            else:
                self._extracted_facts[key] = value
                print(f"[SAVE] Info extracted: {key} = {value}")
        
        if extracted:
            self._save_facts()
        
        # ChromaDB에 저장
        if self._chroma_available and self._collection:
            try:
                self._collection.add(
                    documents=[user_input],
                    ids=[dialogue_id],
                    metadatas=[{"type": "user_input", "ts": time.time()}]
                )
            except Exception as e:
                print(f"[WARN] ChromaDB save failed: {e}")
        
        # 파일 저장
        self._save_memory()

    def get_relevant_context(self, query: str, max_results: int = 5) -> str:
        """쿼리와 관련된 맥락 검색 (v2.0 - Stealth Mode)"""
        context_parts = []
        
        # 1. 구조화된 정보 먼저 반환 (최우선) - 자연스러운 문장 형태로
        query_lower = query.lower()
        
        # 이름 질문
        if any(kw in query_lower for kw in ["이름", "누구", "뭐라고"]):
            if "이름" in self._extracted_facts:
                context_parts.append(f"이 사용자의 이름은 {self._extracted_facts['이름']}입니다.")
        
        # 좋아하는 것 질문
        if any(kw in query_lower for kw in ["좋아", "선호", "취향", "뭘"]):
            if "좋아하는것" in self._extracted_facts:
                likes = self._extracted_facts["좋아하는것"]
                if isinstance(likes, list):
                    likes_str = ", ".join(likes)
                else:
                    likes_str = likes
                context_parts.append(f"사용자가 좋아하는 것은 {likes_str}입니다.")
        
        # 싫어하는 것 질문
        if any(kw in query_lower for kw in ["싫어", "별로"]):
            if "싫어하는것" in self._extracted_facts:
                context_parts.append(f"사용자가 싫어하는 것은 {self._extracted_facts['싫어하는것']}입니다.")
        
        # 2. ChromaDB 벡터 검색 - 자연어로 변환
        if self._chroma_available and self._collection and self._collection.count() > 0:
            try:
                results = self._collection.query(
                    query_texts=[query],
                    n_results=min(max_results, self._collection.count())
                )
                if results and results.get("documents"):
                    for doc in results["documents"][0]:
                        if doc not in context_parts:
                            # 메타 표현(“이전에/말한”)은 모델이 그대로 따라 말하는 경향이 있어 제거
                            context_parts.append(f"{doc[:200]}")
            except Exception as e:
                print(f"[WARN] ChromaDB search failed: {e}")
        
        # 3. 키워드 기반 fallback - 자연어로 변환
        if not context_parts and self._dialogues:
            query_words = set(query.lower().split())
            for d in reversed(self._dialogues[-20:]):
                user_words = set(d["user"].lower().split())
                if query_words & user_words:
                    context_parts.append(f"{d['user'][:100]}")
                    if len(context_parts) >= max_results:
                        break
        
        return "\n".join(context_parts)

    def get_fact(self, key: str) -> Optional[str]:
        """특정 사실 조회"""
        return self._extracted_facts.get(key)

    def upsert(self, key: str, value: Any):
        """키-값 저장"""
        self._store[key] = MemoryItem(key=key, value=value, ts=time.time())

    def get(self, key: str, default=None):
        """키로 값 조회"""
        item = self._store.get(key)
        return item.value if item else default

    def to_dict(self) -> Dict[str, Any]:
        """전체 저장소 딕셔너리 반환"""
        return {k: asdict(v) for k, v in self._store.items()}
    
    def get_stats(self) -> Dict:
        """통계"""
        return {
            "dialogues_count": len(self._dialogues),
            "facts_count": len(self._extracted_facts),
            "chroma_available": self._chroma_available,
            "chroma_docs": self._collection.count() if self._collection else 0
        }

    def get_user_profile(self) -> Dict:
        """
        저장된 사용자 프로필 반환 (v2.1)

        Returns:
            {
                "name": str or None,
                "likes": List[str],
                "dislikes": List[str]
            }
        """
        likes = self._extracted_facts.get("좋아하는것", [])
        if isinstance(likes, str):
            likes = [likes]

        dislikes = self._extracted_facts.get("싫어하는것", [])
        if isinstance(dislikes, str):
            dislikes = [dislikes]

        return {
            "name": self._extracted_facts.get("이름"),
            "likes": likes,
            "dislikes": dislikes
        }

    def get_profile_context(self) -> str:
        """
        사용자 프로필을 컨텍스트 문자열로 반환 (v2.1)

        Returns:
            프로필 정보 문자열 (비어있으면 빈 문자열)
        """
        profile = self.get_user_profile()
        parts = []

        if profile["name"]:
            parts.append(f"사용자 이름: {profile['name']}")

        if profile["likes"]:
            parts.append(f"좋아하는 것: {', '.join(profile['likes'][:5])}")

        if profile["dislikes"]:
            parts.append(f"싫어하는 것: {', '.join(profile['dislikes'][:5])}")

        if parts:
            return "[사용자 프로필]\n" + "\n".join(parts)

        return ""
