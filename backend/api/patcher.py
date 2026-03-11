from __future__ import annotations
from dataclasses import dataclass
from typing import Dict, List, Tuple
from pathlib import Path
import re
import time

from .paths import project_root, patch_backup_dir

HUNK_RE = re.compile(r"^@@\s-\d+(?:,\d+)?\s\+\d+(?:,\d+)?\s@@")
HEADER_RE = re.compile(r"@@\s-(\d+)(?:,(\d+))?\s\+(\d+)(?:,(\d+))?\s@@")

@dataclass
class Hunk:
    header: str
    lines: List[str]  # includes prefix ' ', '+', '-'

@dataclass
class FilePatch:
    path: str
    hunks: List[Hunk]

def _parse_unified_diff(diff: str) -> List[FilePatch]:
    lines = diff.splitlines()
    i = 0
    patches: List[FilePatch] = []
    current_path = None
    hunks: List[Hunk] = []
    cur_hunk: Hunk | None = None

    def flush():
        nonlocal current_path, hunks
        if current_path and hunks:
            patches.append(FilePatch(path=current_path, hunks=hunks))
        current_path = None
        hunks = []

    while i < len(lines):
        line = lines[i]
        if line.startswith("--- "):
            # next line should be +++
            if i + 1 < len(lines) and lines[i + 1].startswith("+++ "):
                # path is from +++ line
                p = lines[i + 1][4:].strip()
                # strip a/ b/ if present
                p = p.replace("a/", "", 1) if p.startswith("a/") else p
                p = p.replace("b/", "", 1) if p.startswith("b/") else p
                flush()
                current_path = p
                i += 2
                continue

        if HUNK_RE.match(line):
            cur_hunk = Hunk(header=line, lines=[])
            hunks.append(cur_hunk)
            i += 1
            continue

        if cur_hunk and (line.startswith(" ") or line.startswith("+") or line.startswith("-")):
            cur_hunk.lines.append(line)
            i += 1
            continue

        i += 1

    flush()
    return patches

def _apply_hunks(original: List[str], hunks: List[Hunk]) -> List[str]:
    # 매우 보수적: 원본에서 순차적으로 컨텍스트 매칭하면서 적용
    out = original[:]
    offset = 0

    # hunk header에서 시작 라인을 파싱 (대략적인 anchor로 사용)
    for h in hunks:
        # @@ -l1,c1 +l2,c2 @@
        m = HEADER_RE.search(h.header)
        if not m:
            raise ValueError(f"Invalid hunk header: {h.header}")
        old_start = int(m.group(1)) - 1  # 0-based
        idx = max(0, old_start + offset)

        # 컨텍스트를 찾기 위해 작은 window 검색
        # (정확 매칭이 안 되면 실패)
        window = 50
        found = None
        
        # Limit search range
        search_start = max(0, idx - window)
        search_end = min(len(out), idx + window + 1)

        for probe in range(search_start, search_end):
            # probe 위치에서 hunk를 적용 가능한지 테스트
            o = probe
            ok = True
            for ln in h.lines:
                if ln.startswith(" "):
                    if o >= len(out) or out[o] != ln[1:]:
                        ok = False
                        break
                    o += 1
                elif ln.startswith("-"):
                    if o >= len(out) or out[o] != ln[1:]:
                        ok = False
                        break
                    o += 1
                elif ln.startswith("+"):
                    # insertion doesn't consume out line
                    pass
            if ok:
                found = probe
                break

        if found is None:
            # Try expanded search if strict context fails? No, safety first.
            raise RuntimeError(f"Hunk context not found for header {h.header}. Refusing to apply.")

        # 실제 적용
        new_chunk: List[str] = []
        o = found
        for ln in h.lines:
            if ln.startswith(" "):
                new_chunk.append(out[o])
                o += 1
            elif ln.startswith("-"):
                # skip(delete)
                o += 1
            elif ln.startswith("+"):
                new_chunk.append(ln[1:])

        # out[found:o] 를 new_chunk로 교체
        out = out[:found] + new_chunk + out[o:]
        offset = len(out) - len(original)

    return out

def apply_patch(diff: str) -> Tuple[str, List[str]]:
    patches = _parse_unified_diff(diff)
    if not patches:
        raise ValueError("No file patches parsed from diff.")

    session_id = f"s{int(time.time())}"
    backup_root = patch_backup_dir() / session_id
    backup_root.mkdir(parents=True, exist_ok=True)

    changed: List[str] = []
    root = project_root()

    for fp in patches:
        rel = fp.path.strip()
        target = (root / rel).resolve()

        # 안전: 루트 밖으로 나가면 차단
        # Check if target is inside root
        try:
             target.relative_to(root)
        except ValueError:
             raise RuntimeError(f"Refusing to patch outside project: {rel}")

        if not target.exists():
            # For new files, handle creation? The user logic mostly updates.
            # If target doesn't exist, we can't read orig_text.
            # Assuming updates for now as per user code which says "Target file does not exist" raises error.
            raise RuntimeError(f"Target file does not exist: {rel}")

        orig_text = target.read_text(encoding="utf-8", errors="ignore")
        orig_lines = orig_text.splitlines()

        # 백업 저장
        bpath = backup_root / rel
        bpath.parent.mkdir(parents=True, exist_ok=True)
        bpath.write_text(orig_text, encoding="utf-8")

        new_lines = _apply_hunks(orig_lines, fp.hunks)
        target.write_text("\n".join(new_lines) + ("\n" if orig_text.endswith("\n") else ""), encoding="utf-8")

        changed.append(rel)

    return session_id, changed

def revert_patch(session_id: str) -> List[str]:
    backup_root = patch_backup_dir() / session_id
    if not backup_root.exists():
        raise RuntimeError(f"Backup session not found: {session_id}")

    root = project_root()
    restored: List[str] = []
    for p in backup_root.rglob("*"):
        if p.is_dir():
            continue
        rel = str(p.relative_to(backup_root))
        target = (root / rel).resolve()
        data = p.read_text(encoding="utf-8", errors="ignore")
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(data, encoding="utf-8")
        restored.append(rel)
    return restored
