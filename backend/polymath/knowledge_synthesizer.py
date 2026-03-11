# -*- coding: utf-8 -*-
"""
KnowledgeSynthesizer - 지식 통합 및 연결 모듈

기능:
- 여러 통찰을 연결하여 새로운 지식 생성
- 패턴 기반 지식 융합
- 창발적 연결 발견
"""
from typing import Dict, List, Any, Optional
import time
import json
from pathlib import Path


class KnowledgeSynthesizer:
    """
    여러 통찰을 연결하여 새로운 지식을 생성하는 모듈
    
    핵심 기능:
    - 관련 통찰 그룹화
    - 패턴 발견
    - 융합 지식 생성
    """
    
    def __init__(self, oracle=None, memory_palace=None, **kwargs):
        self.oracle = oracle
        self.memory_palace = memory_palace
        
        # 저장 경로
        project_root = Path(__file__).parent.parent
        self.synth_path = project_root / "vault" / "synthesis"
        self.synth_path.mkdir(parents=True, exist_ok=True)
        self.synth_file = self.synth_path / "synthesized_knowledge.json"
        
        # 통합 지식 저장소
        self._synthesized: List[Dict] = []
        self._connections: List[Dict] = []  # 개념 연결
        
        self._load_synthesis()
    
    def _load_synthesis(self):
        """저장된 통합 지식 로드"""
        if self.synth_file.exists():
            try:
                data = json.loads(self.synth_file.read_text(encoding="utf-8"))
                self._synthesized = data.get("synthesized", [])
                self._connections = data.get("connections", [])
            except:
                pass
    
    def _save_synthesis(self):
        """통합 지식 저장"""
        try:
            data = {
                "last_updated": time.strftime("%Y-%m-%d %H:%M:%S"),
                "synthesized": self._synthesized[-50:],
                "connections": self._connections[-100:]
            }
            self.synth_file.write_text(
                json.dumps(data, ensure_ascii=False, indent=2),
                encoding="utf-8"
            )
        except Exception as e:
            print(f"⚠️ Synthesis save failed: {e}")
    
    def synthesize(self, items: List[Any]) -> Dict:
        """여러 항목을 통합"""
        if not items:
            return {"result": None, "connections": []}
        
        # 단순 통합 (텍스트 결합)
        if all(isinstance(i, str) for i in items):
            combined = " | ".join(items)
            synthesis = {
                "type": "text_merge",
                "content": combined,
                "source_count": len(items),
                "ts": time.time()
            }
            self._synthesized.append(synthesis)
            self._save_synthesis()
            return {"result": synthesis, "connections": []}
        
        return {"result": items, "connections": []}
    
    def find_connections(self, concept: str) -> List[Dict]:
        """개념과 관련된 연결 찾기"""
        related = []
        concept_lower = concept.lower()
        
        for conn in self._connections:
            if concept_lower in conn.get("concepts", []):
                related.append(conn)
        
        return related
    
    def add_connection(self, concept_a: str, concept_b: str, relation: str = "관련"):
        """두 개념 간 연결 추가"""
        connection = {
            "concepts": [concept_a.lower(), concept_b.lower()],
            "relation": relation,
            "ts": time.time()
        }
        
        # 중복 체크
        for conn in self._connections:
            if set(conn["concepts"]) == set(connection["concepts"]):
                return  # 이미 존재
        
        self._connections.append(connection)
        self._save_synthesis()
        print(f"🔗 연결 추가: {concept_a} ↔ {concept_b} ({relation})")
    
    def get_knowledge_graph(self) -> Dict:
        """지식 그래프 반환 (시각화용)"""
        nodes = set()
        edges = []
        
        for conn in self._connections:
            concepts = conn.get("concepts", [])
            for c in concepts:
                nodes.add(c)
            if len(concepts) == 2:
                edges.append({
                    "from": concepts[0],
                    "to": concepts[1],
                    "label": conn.get("relation", "관련")
                })
        
        return {
            "nodes": list(nodes),
            "edges": edges,
            "total_connections": len(self._connections)
        }
    
    def generate_insight(self, topic: str) -> Optional[str]:
        """주제에 대한 융합 통찰 생성"""
        connections = self.find_connections(topic)
        
        if not connections:
            return None
        
        # 연결된 개념들 수집
        related_concepts = set()
        for conn in connections:
            related_concepts.update(conn["concepts"])
        
        # 간단한 통찰 생성
        if len(related_concepts) > 1:
            concepts_str = ", ".join(list(related_concepts)[:5])
            return f"'{topic}'는 {concepts_str}와 연결되어 있습니다."
        
        return None
    
    def get_stats(self) -> Dict:
        """통계"""
        return {
            "synthesized_count": len(self._synthesized),
            "connections_count": len(self._connections),
            "unique_concepts": len(set(
                c for conn in self._connections 
                for c in conn.get("concepts", [])
            ))
        }
