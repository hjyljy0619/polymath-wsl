from typing import Dict, Any, List, Optional
from datetime import datetime
import os
import requests 

# from polymath.schemas_v35 import IdeaV1 # Late import or assume structure

# Defines the standard mapping from internal IdeaV1 schema to Notion DB Properties
# Notion Property Name : IdeaV1 Mapper Function or Key
NOTION_PROPERTY_MAP = {
    "Name": "title",
    "Date": "created_at",  # Should be ISO formatted string or datetime object
    "Type": "idea_type",   # Enum value string
    "Market": "market",    # Enum value string
    "Regime": "regime",    # Enum value string
    "Status": lambda idea: _determine_notion_status(idea), 
    "Confidence": "confidence",
    "Gate Reasons": lambda idea: _summarize_gate_reasons(idea),
    "Run ID": lambda idea: idea.audit_refs.get("run_id", "") if idea.audit_refs else "",
    "Bundle ID": lambda idea: idea.audit_refs.get("bundle_id", "") if idea.audit_refs else "",
    "Idea ID": "idea_id", # Crucial for Upsert
    
    # Recommended/Advanced
    "DQ Score": lambda idea: idea.audit_refs.get("dq_score", 0) if idea.audit_refs else 0,
    "Evidence IDs": lambda idea: ", ".join(idea.evidence_refs[:5]) + ("..." if len(idea.evidence_refs) > 5 else ""),
    "Metrics": lambda idea: idea.test_plan.metrics, 
    "Horizon(days)": lambda idea: idea.test_plan.time_horizon_days,
    "Next Actions": lambda idea: "\n".join(idea.next_actions) if idea.next_actions else ""
}

def _determine_notion_status(idea) -> str:
    """Maps IdeaV1 state to Notion Status Select options: Draft / PASS / ABSTAIN / FAIL / Done"""
    if idea.abstain:
        return "ABSTAIN"
    
    if idea.gate_trace:
        last_gate = idea.gate_trace[-1]
        if last_gate.status == "PASS":
            return "PASS"
        elif last_gate.status == "FAIL":
            return "FAIL"
        elif last_gate.status == "ABSTAIN":
            return "ABSTAIN"
            
    return "Draft" 

def _summarize_gate_reasons(idea) -> str:
    """Summarizes reason codes from the gate trace for human readability"""
    if not idea.gate_trace:
        return ""
    
    summary_lines = []
    for gate in idea.gate_trace:
        if gate.status != "PASS":
            codes = ", ".join(gate.reason_codes)
            summary_lines.append(f"[{gate.gate_name}: {gate.status}] {codes}")
            
    return "\n".join(summary_lines)

def generate_page_content(idea) -> str:
    """Generates the Notion page body markdown based on the IdeaV1 standard template."""
    # ... (Keeping the previous markdown generation logic if needed for simple text, 
    # but for API we might need blocks. For now, we'll keep this helper)
    
    def to_bullet_list(items: List[str]) -> str:
        if not items: return "- (None)"
        return "\n".join([f"- {item}" for item in items])

    claims_text = ""
    if idea.claims:
        for c in idea.claims:
            claims_text += f"- Claim: {c.claim}\n  - Evidence: {', '.join(c.evidence_ids)}\n"
    else: claims_text = "- (No claims structured)"

    risks_list = idea.counterarguments if idea.counterarguments else []
    if idea.risks:
        if idea.risks.tail_risk: risks_list.append(f"Tail Risk: {idea.risks.tail_risk}")
        if idea.risks.execution_risk: risks_list.append(f"Execution Risk: {idea.risks.execution_risk}")
    
    gate_lines = []
    for gate in idea.gate_trace:
        reason_part = f" – Reasons: {', '.join(gate.reasons)}" if gate.reasons else ""
        gate_lines.append(f"- {gate.gate_name}: {gate.status}{reason_part}")
    gate_text = "\n".join(gate_lines) if gate_lines else "- (No gate trace)"

    template = f"""
## 요약
- {idea.summary}

## 핵심 논리(2~5문장)
{to_bullet_list(idea.core_logic)}

## Claims & Evidence
{claims_text}

## 반례/리스크(최소 2개)
{to_bullet_list(risks_list)}

## 검증 계획
- 기간: {idea.test_plan.time_horizon_days} days
- 지표: {', '.join(idea.test_plan.metrics)}
- PASS/FAIL 규칙: {idea.test_plan.pass_fail_rule}
- 최소 실험: {idea.test_plan.minimum_experiment or 'N/A'}

## 다음 액션(1~3개)
{to_bullet_list([f"[ ] {action}" for action in (idea.next_actions or [])])}

## Gate Trace(요약)
{gate_text}
"""
    return template.strip()

# --- Notion API Implementation ---

NOTION_VERSION = "2022-06-28"

def _get_headers(token: str):
    return {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
        "Notion-Version": NOTION_VERSION
    }

def _build_properties(idea, map_config: Dict):
    """Builds the Notion property JSON object dynamically based on the map."""
    props = {}
    
    # helper for value extraction
    def get_val(key, default=None):
        mapper = map_config.get(key)
        if callable(mapper): return mapper(idea)
        if isinstance(mapper, str) and hasattr(idea, mapper): return getattr(idea, mapper)
        return default

    # 1. Title
    props["Name"] = {"title": [{"text": {"content": get_val("Name", "")}}]}
    
    # 2. Date
    date_val = get_val("Date")
    if isinstance(date_val, str): props["Date"] = {"date": {"start": date_val}}
    elif isinstance(date_val, datetime): props["Date"] = {"date": {"start": date_val.isoformat()}}

    # 3. Selects
    for key in ["Type", "Market", "Regime", "Status"]:
        val = get_val(key)
        if val: props[key] = {"select": {"name": str(val)}}
        
    # 4. Number
    props["Confidence"] = {"number": get_val("Confidence", 0)}
    props["DQ Score"] = {"number": get_val("DQ Score", 0)}
    props["Horizon(days)"] = {"number": get_val("Horizon(days)", 0)}
    
    # 5. Rich Text
    for key in ["Gate Reasons", "Run ID", "Bundle ID", "Evidence IDs", "Next Actions", "Idea ID"]:
        val = str(get_val(key, ""))
        # Truncate if too long (Notion limit is 2000 chars usually safe)
        props[key] = {"rich_text": [{"text": {"content": val[:2000]}}]}
        
    # 6. Multi-select
    metrics = get_val("Metrics", [])
    if metrics:
        props["Metrics"] = {"multi_select": [{"name": m} for m in metrics]}

    return props

def _create_children_blocks(idea):
    """Creates the page content blocks from the IdeaV1 object."""
    # Simplified approach: Use the markdown generator and create a single paragraph block 
    # or split by headers if we want to be fancy.
    # For robust implementation, let's parse the generated markdown lightly.
    
    md_content = generate_page_content(idea)
    
    # Simple block construction: Split by lines, check for headers
    blocks = []
    lines = md_content.split('\n')
    
    current_text_buffer = []
    
    def flush_buffer():
        if current_text_buffer:
            text = "\n".join(current_text_buffer).strip()
            if text:
                blocks.append({
                    "object": "block",
                    "type": "paragraph",
                    "paragraph": {"rich_text": [{"type": "text", "text": {"content": text}}]}
                })
            current_text_buffer.clear()

    for line in lines:
        if line.startswith("## "):
            flush_buffer()
            blocks.append({
                "object": "block",
                "type": "heading_2",
                "heading_2": {"rich_text": [{"type": "text", "text": {"content": line[3:].strip()}}]}
            })
        elif line.strip().startswith("- "):
            flush_buffer()
            blocks.append({
                "object": "block",
                "type": "bulleted_list_item",
                "bulleted_list_item": {"rich_text": [{"type": "text", "text": {"content": line.strip()[2:]}}]}
            })
        else:
            current_text_buffer.append(line)
            
    flush_buffer()
    return blocks

def push_idea_to_notion(idea, database_id: str, token: str):
    """
    Push an IdeaV1 to Notion. 
    1. Check if an idea with the same 'Idea ID' exists (Upsert).
    2. If exists -> Update properties.
    3. If new -> Create page with properties and children content.
    """
    headers = _get_headers(token)
    props = _build_properties(idea, NOTION_PROPERTY_MAP)
    children = _create_children_blocks(idea)
    
    # 1. Search for existing idea
    query_url = f"https://api.notion.com/v1/databases/{database_id}/query"
    query_payload = {
        "filter": {
            "property": "Idea ID",
            "rich_text": {
                "equals": idea.idea_id
            }
        }
    }
    
    try:
        resp = requests.post(query_url, json=query_payload, headers=headers)
        resp_json = resp.json()
        
        results = resp_json.get("results", [])
        
        if results:
            # Update Existing
            page_id = results[0]["id"]
            update_url = f"https://api.notion.com/v1/pages/{page_id}"
            requests.patch(update_url, json={"properties": props}, headers=headers)
            print(f"Updated existing idea: {idea.title} ({idea.idea_id})")
        else:
            # Create New
            create_url = "https://api.notion.com/v1/pages"
            create_payload = {
                "parent": {"database_id": database_id},
                "properties": props,
                "children": children
            }
            requests.post(create_url, json=create_payload, headers=headers)
            print(f"Created new idea: {idea.title} ({idea.idea_id})")
            
    except Exception as e:
        print(f"Error pushing to Notion: {e}")
