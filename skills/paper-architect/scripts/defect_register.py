#!/usr/bin/env python3
"""
Concurrency-safe Defect Register & Deterministic Scope-Lock CLI (`defect_register.json`)
for `paper-architect`.

Tracks named, anchored manuscript defects (`D-01`..`D-NN`) across `audit-only`,
`surgical`, and `architecture` workflows, and deterministically enforces
No-Edit-Unless-Defect-Named (`SCOPE-CREEP` fail-closed guard) by parsing
Markdown documents into ordered structural blocks and diffing baseline vs.
staged/working files via `difflib.SequenceMatcher(autojunk=False)`.

Uses cross-platform advisory locking (`.defect_register.lock`) and atomic JSON
writes via `_pa_shared.py` (stdlib + `_pa_shared.py` only).
"""
from __future__ import annotations

import argparse
import difflib
import json
import re
import sys
from dataclasses import dataclass
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import _pa_shared as ps

REGISTER_FILENAME = "defect_register.json"
LOCK_FILENAME = ".defect_register.lock"

VALID_SEVERITIES = ("BLOCKER", "MAJOR", "MINOR")
VALID_CATEGORIES = (
    "factual",
    "numeric",
    "cross-ref",
    "citation",
    "markup",
    "table",
    "caption",
    "word-cap",
    "clarity",
    "voice",
    "structure",
    "other",
)
VALID_STATUSES = ("proposed", "approved", "rejected", "fixed", "verified")
DECIDE_STATUSES = ("approved", "rejected", "fixed", "verified")
RENDER_STATUSES = ("all", "proposed", "approved", "rejected", "fixed", "verified")
APPROVED_STATES = ("approved", "fixed", "verified")

ALLOWED_TRANSITIONS: dict[str, frozenset[str]] = {
    "approved": frozenset({"proposed", "approved", "rejected", "fixed"}),
    "rejected": frozenset({"proposed", "approved", "rejected"}),
    "fixed": frozenset({"approved", "fixed"}),
    "verified": frozenset({"approved", "fixed", "verified"}),
}

SEVERITY_RANK = {"BLOCKER": 0, "MAJOR": 1, "MINOR": 2}

_FENCE_OPEN_RE = re.compile(r"^[ \t]{0,3}(`{3,}|~{3,})(.*)$")
_HR_RE = re.compile(r"^[ \t]{0,3}(?:(?:\*[ \t]*){3,}|(?:-[ \t]*){3,}|(?:_[ \t]*){3,})$")
_ATX_HEADING_RE = re.compile(r"^[ \t]{0,3}(#{1,6})(?:[ \t]+(.*?))?[ \t]*$")
_LIST_LINE_RE = re.compile(r"^[ \t]*(?:[-*+][ \t]+|\d{1,9}(?:\\\.|[.)])[ \t]+)")
_PLAIN_CAPTION_LINE_RE = re.compile(
    r"^(?:Extended\s+Data\s+|ED\s+|Supplementary\s+|Supporting\s+|Supp\.?\s*)?"
    r"(?:Figure|Fig\.?|Table)\s+S?\d+[A-Za-z]?(?:\s*[.:|—–]|\s+-\s+)",
    re.IGNORECASE,
)

# Renumbering normalization patterns (for --allow-unregistered-renumber / passport.renumbered)
_CITE_GROUP_RE = re.compile(
    r"(?<!\])\[(?:\d{1,4}(?:\s*[-–—]\s*\d{1,4})?(?:\s*,\s*\d{1,4}(?:\s*[-–—]\s*\d{1,4})?)*)\](?!\()"
)
_SUPP_NOTE_RE = re.compile(
    r"((?:Supplementary|Supporting|Supp\.?)\s+Notes?\s+)"
    r"(?:S?\d{1,4}(?:\s*[-–—]\s*S?\d{1,4})?(?:\s*(?:,\s*(?:and\s+)?|\s+and\s+)S?\d{1,4}(?:\s*[-–—]\s*S?\d{1,4})?)*)",
    re.IGNORECASE,
)
_NOTE_S_RE = re.compile(
    r"(\bNotes?\s+)"
    r"(?:S\d{1,4}(?:\s*[-–—]\s*S?\d{1,4})?(?:\s*(?:,\s*(?:and\s+)?|\s+and\s+)S?\d{1,4}(?:\s*[-–—]\s*S?\d{1,4})?)*)",
    re.IGNORECASE,
)
_REF_ENTRY_LINE_RE = re.compile(
    r"^(?P<lead>[ \t]*(?:[-*]\s+)?(?:\*{0,2}))"
    r"(?P<open>\[?)(?P<num>\d{1,4})(?P<close>\]\.?|\\\.|[.)])"
    r"(?P<trail>(?:\*{0,2})[ \t]+)(?=\S)"
)
_SUPP_NOTE_HEADING_TOKEN_RE = re.compile(
    r"(?:(?:Supplementary|Supporting|Supp\.?)\s+Note\s+S?\d+|\bNote\s+S\d+)\b",
    re.IGNORECASE,
)


@dataclass
class MarkdownBlock:
    index: int
    kind: str  # heading|para|table|caption|image|blockquote|code|list|hr|yaml|comment
    heading_path: str
    heading_title: str
    heading_level: int
    para_index_in_file: int | None
    para_index_in_heading: int | None
    start_line: int  # 1-based
    end_line: int  # 1-based inclusive
    raw_text: str


def _fence_toggle(line_no_eol: str, active_fence: str | None) -> tuple[bool, str | None]:
    """CommonMark fenced code block state transition (`active_fence` is opening delimiter string or None)."""
    if active_fence is None:
        m = _FENCE_OPEN_RE.match(line_no_eol)
        if not m:
            return False, None
        delim, info = m.group(1), m.group(2)
        if delim[0] == "`" and "`" in info:
            return False, None
        return True, delim
    close_re = re.compile(
        r"^[ \t]{0,3}" + re.escape(active_fence[0]) + r"{" + str(len(active_fence)) + r",}[ \t]*$"
    )
    if close_re.match(line_no_eol):
        return True, None
    return False, active_fence


def _clean_heading_text(raw: str) -> str:
    txt = ps.strip_closing_atx(raw)
    txt = re.sub(r"</?[A-Za-z][^>]*>", "", txt)
    txt = re.sub(r"^\s*(?:\*{1,3}|_{1,3}|`+)|(?:\*{1,3}|_{1,3}|`+)\s*$", "", txt)
    return re.sub(r"\s+", " ", txt).strip()


def _norm_heading_key(text: str) -> str:
    cleaned = re.sub(r"^[ \t]{0,3}#{1,6}[ \t]+", "", text.strip())
    cleaned = _clean_heading_text(cleaned)
    return re.sub(r"\s+", " ", cleaned).strip().lower()


def _is_caption_line(stripped_line: str) -> bool:
    return bool(ps.INLINE_CAPTION_LINE_RE.match(stripped_line) or _PLAIN_CAPTION_LINE_RE.match(stripped_line))


def parse_markdown_blocks(text: str) -> list[MarkdownBlock]:
    """
    Parse Markdown text into ordered non-blank structural blocks:
    `heading`, `para`, `table`, `caption`, `image`, `blockquote`, `code`, `list`, `hr`, `yaml`
    (plus `comment` for standalone HTML comment blocks so comment edits are still tracked
    without shifting paragraph indices).
    """
    if not text:
        return []
    body = text[1:] if text.startswith("\ufeff") else text
    norm = body.replace("\r\n", "\n").replace("\r", "\n")
    raw_lines_keep = norm.splitlines(keepends=True)
    lines = norm.splitlines()
    if not lines:
        return []

    blocks: list[MarkdownBlock] = []
    heading_stack: list[tuple[int, str]] = []
    para_in_file = 0
    para_in_heading = 0
    just_after_table = False

    def _cur_heading() -> tuple[str, str, int]:
        if not heading_stack:
            return "", "", 0
        return " > ".join(t for _, t in heading_stack), heading_stack[-1][1], heading_stack[-1][0]

    def _emit(kind: str, start_idx: int, end_idx: int, blk_lines: list[str], *, override_heading: tuple[str, str, int] | None = None) -> None:
        nonlocal para_in_file, para_in_heading, just_after_table
        raw_blk = "\n".join(blk_lines)
        h_path, h_title, h_lvl = override_heading if override_heading is not None else _cur_heading()
        if kind == "para":
            first_s = blk_lines[0].strip() if blk_lines else ""
            if _is_caption_line(first_s) or (just_after_table and ps.is_table_footnote_para(raw_blk)):
                kind = "caption"
        if kind == "para":
            para_in_file += 1
            para_in_heading += 1
            p_file: int | None = para_in_file
            p_head: int | None = para_in_heading
        else:
            p_file = None
            p_head = None
        blocks.append(
            MarkdownBlock(
                index=len(blocks),
                kind=kind,
                heading_path=h_path,
                heading_title=h_title,
                heading_level=h_lvl,
                para_index_in_file=p_file,
                para_index_in_heading=p_head,
                start_line=start_idx + 1,
                end_line=end_idx + 1,
                raw_text=raw_blk,
            )
        )
        if kind == "table":
            just_after_table = True
        elif kind != "caption":
            just_after_table = False

    idx = 0
    yaml_end = ps.yaml_frontmatter_end_line(raw_lines_keep)
    if yaml_end > 0:
        _emit("yaml", 0, yaml_end - 1, lines[:yaml_end])
        idx = yaml_end

    cur_kind: str | None = None
    cur_start = 0
    cur_lines: list[str] = []
    active_fence: str | None = None
    in_comment = False

    def _flush(reset_table: bool = False) -> None:
        nonlocal cur_kind, cur_start, cur_lines, just_after_table
        if cur_kind is not None and cur_lines:
            _emit(cur_kind, cur_start, cur_start + len(cur_lines) - 1, cur_lines)
        cur_kind = None
        cur_start = 0
        cur_lines = []
        if reset_table:
            just_after_table = False

    while idx < len(lines):
        ln = lines[idx]
        s = ln.strip()

        # Inside fenced code block
        if active_fence is not None:
            cur_lines.append(ln)
            _toggled, active_fence = _fence_toggle(ln, active_fence)
            if active_fence is None:
                _flush(reset_table=True)
            idx += 1
            continue

        # Inside multiline standalone HTML comment
        if in_comment:
            cur_lines.append(ln)
            end_c = ln.find("-->")
            if end_c != -1:
                in_comment = False
                _flush()
            idx += 1
            continue

        # Opening fenced code block
        is_fence, next_fence = _fence_toggle(ln, None)
        if is_fence and next_fence is not None:
            _flush(reset_table=True)
            cur_kind = "code"
            cur_start = idx
            cur_lines = [ln]
            active_fence = next_fence
            idx += 1
            continue

        # Blank line flushes open block
        if not s:
            _flush()
            idx += 1
            continue

        # Standalone HTML comment
        if s.startswith("<!--"):
            end_c = s.find("-->", 4)
            if end_c == -1:
                _flush()
                cur_kind = "comment"
                cur_start = idx
                cur_lines = [ln]
                in_comment = True
                idx += 1
                continue
            if not s[end_c + 3 :].strip():
                _flush()
                _emit("comment", idx, idx, [ln])
                idx += 1
                continue

        # ATX Heading
        m_h = _ATX_HEADING_RE.match(ln)
        if m_h:
            _flush(reset_table=True)
            level = len(m_h.group(1))
            title = _clean_heading_text(m_h.group(2) or "")
            while heading_stack and heading_stack[-1][0] >= level:
                heading_stack.pop()
            heading_stack.append((level, title))
            para_in_heading = 0
            _emit("heading", idx, idx, [ln])
            idx += 1
            continue

        # Horizontal rule
        if _HR_RE.match(s):
            _flush(reset_table=True)
            _emit("hr", idx, idx, [ln])
            idx += 1
            continue

        # Image or structural placeholder macro
        if s.startswith("![") or ps.STRUCTURAL_PLACEHOLDER_RE.fullmatch(s):
            _flush(reset_table=True)
            _emit("image", idx, idx, [ln])
            idx += 1
            continue

        # Pipe table
        if s.startswith("|"):
            if cur_kind != "table":
                _flush()
                cur_kind = "table"
                cur_start = idx
                cur_lines = [ln]
            else:
                cur_lines.append(ln)
            idx += 1
            continue

        # Blockquote
        if s.startswith(">"):
            if cur_kind != "blockquote":
                _flush(reset_table=True)
                cur_kind = "blockquote"
                cur_start = idx
                cur_lines = [ln]
            else:
                cur_lines.append(ln)
            idx += 1
            continue

        # List item (bullet or numbered)
        if _LIST_LINE_RE.match(ln):
            if cur_kind != "list":
                _flush(reset_table=True)
                cur_kind = "list"
                cur_start = idx
                cur_lines = [ln]
            else:
                cur_lines.append(ln)
            idx += 1
            continue

        # Continuation line inside list, or regular paragraph/caption
        if cur_kind == "list":
            cur_lines.append(ln)
            idx += 1
            continue

        if cur_kind != "para":
            _flush()
            cur_kind = "para"
            cur_start = idx
            cur_lines = [ln]
        else:
            cur_lines.append(ln)
        idx += 1

    _flush()
    return blocks


def _register_lock(run_dir: Path, exclusive: bool):
    return ps.file_lock(run_dir / LOCK_FILENAME, exclusive=exclusive)


def _default_register() -> dict:
    ts = ps.now_iso()
    return {
        "version": 1,
        "created_at": ts,
        "updated_at": ts,
        "defects": [],
    }


def load_register(run_dir: Path) -> dict:
    """Load `<run_dir>/defect_register.json` (returns empty v1 structure if absent)."""
    p = Path(run_dir) / REGISTER_FILENAME
    if not p.is_file():
        return {"version": 1, "created_at": None, "updated_at": None, "defects": []}
    return ps.load_json(p)


def _save_register(run_dir: Path, data: dict) -> None:
    data["updated_at"] = ps.now_iso()
    if not data.get("created_at"):
        data["created_at"] = data["updated_at"]
    ps.save_json_atomic(Path(run_dir) / REGISTER_FILENAME, data)


def init_register(run_dir: Path, overwrite: bool = False) -> dict:
    """Initialize `<run_dir>/defect_register.json` (fails if present unless `overwrite=True`)."""
    run_dir = Path(run_dir)
    with _register_lock(run_dir, exclusive=True):
        p = run_dir / REGISTER_FILENAME
        if p.exists() and not overwrite:
            raise FileExistsError(
                f"{REGISTER_FILENAME} already exists in {run_dir} (pass --overwrite to reset)."
            )
        data = _default_register()
        _save_register(run_dir, data)
        return data


def _next_defect_id(defects: list[dict]) -> str:
    max_n = 0
    existing: set[str] = set()
    for d in defects:
        did = str(d.get("id") or "")
        existing.add(did)
        m = re.fullmatch(r"D-(\d+)", did, re.IGNORECASE)
        if m:
            max_n = max(max_n, int(m.group(1)))
    cand_n = max_n + 1
    while f"D-{cand_n:02d}" in existing:
        cand_n += 1
    return f"D-{cand_n:02d}"


def get_approved_defect_ids(run_dir: Path) -> list[str]:
    """Return deduplicated defect IDs currently in Gate-approved states (`approved`, `fixed`, `verified`)."""
    reg = load_register(Path(run_dir))
    ids: list[str] = []
    seen: set[str] = set()
    for d in reg.get("defects", []):
        if d.get("status") in APPROVED_STATES:
            did = str(d.get("id") or "")
            if did and did not in seen:
                seen.add(did)
                ids.append(did)
    return ids


def _passport_renumbered(run_dir: Path) -> bool:
    pp_p = Path(run_dir) / "passport.json"
    if not pp_p.is_file():
        return False
    try:
        return bool(ps.load_json(pp_p).get("renumbered"))
    except Exception:
        return False


def _count_by_status(defects: list[dict]) -> dict[str, int]:
    counts = {
        "total": len(defects),
        "proposed": 0,
        "approved": 0,
        "rejected": 0,
        "fixed": 0,
        "verified": 0,
    }
    for d in defects:
        st = str(d.get("status", "proposed"))
        if st in counts:
            counts[st] += 1
    return counts


def _strip_leading_num(text: str) -> str:
    return re.sub(r"^\d+(?:\.\d+)*\.?\s+", "", text).strip()


def _match_heading_blocks(blocks: list[MarkdownBlock], heading_scope: str) -> list[MarkdownBlock]:
    """Select all blocks belonging to `heading_scope` (heading block + nested blocks until sibling/parent)."""
    norm_scope = _norm_heading_key(heading_scope)
    if not norm_scope:
        return []
    scope_no_num = _strip_leading_num(norm_scope)

    def _exact_match(b: MarkdownBlock) -> bool:
        if not b.heading_path:
            return False
        path_norm = _norm_heading_key(b.heading_path)
        if path_norm == norm_scope:
            return True
        for seg in b.heading_path.split(" > "):
            sn = _norm_heading_key(seg)
            if sn == norm_scope or (scope_no_num and _strip_leading_num(sn) == scope_no_num):
                return True
        return False

    exact = [b for b in blocks if _exact_match(b)]
    if exact:
        return exact

    # Fallback: case-insensitive substring match against heading_title or heading_path
    return [
        b
        for b in blocks
        if b.heading_path
        and (norm_scope in _norm_heading_key(b.heading_title) or norm_scope in _norm_heading_key(b.heading_path))
    ]


def _resolve_defect_blocks(
    blocks: list[MarkdownBlock],
    *,
    heading_scope: str | None = None,
    paragraph_indices: list[int] | None = None,
    anchor_regex: str | None = None,
    whole_file: bool = False,
) -> tuple[set[int], str | None]:
    """
    Resolve defect targeting selectors onto 0-based indices into `blocks`.
    Returns `(matched_indices, error_message_or_None)`.
    """
    para_list = list(paragraph_indices or [])
    for p_idx in para_list:
        if p_idx <= 0:
            return set(), f"--paragraph-index must be >= 1 (got {p_idx})."

    compiled_re: re.Pattern[str] | None = None
    if anchor_regex is not None:
        if not anchor_regex:
            return set(), "--anchor-regex must be a non-empty regular expression."
        try:
            compiled_re = re.compile(anchor_regex)
        except re.error as exc:
            return set(), f"Invalid --anchor-regex {anchor_regex!r}: {exc}"

    if not (whole_file or heading_scope or para_list or compiled_re is not None):
        return set(), "At least one of --paragraph-index, --anchor-regex, --heading-scope, or --whole-file is required."

    if whole_file:
        if compiled_re is not None:
            if not any(compiled_re.search(b.raw_text) for b in blocks):
                return set(), f"--anchor-regex {anchor_regex!r} matched 0 baseline blocks."
        if heading_scope:
            if not _match_heading_blocks(blocks, heading_scope):
                return set(), f"--heading-scope {heading_scope!r} matched 0 baseline blocks."
        return {b.index for b in blocks}, None

    candidates = blocks
    if heading_scope:
        candidates = _match_heading_blocks(blocks, heading_scope)
        if not candidates:
            return set(), f"--heading-scope {heading_scope!r} matched 0 baseline blocks."

    if para_list:
        prose_cands = [b for b in candidates if b.kind == "para"]
        if not prose_cands:
            prose_cands = [b for b in candidates if b.kind in ("caption", "list", "blockquote")]
        if not prose_cands:
            scope_lbl = f" under heading {heading_scope!r}" if heading_scope else ""
            return set(), f"No paragraph blocks found{scope_lbl} for --paragraph-index {para_list}."
        selected_para_blocks: list[MarkdownBlock] = []
        seen_idx: set[int] = set()
        for p_idx in para_list:
            if p_idx > len(prose_cands):
                scope_lbl = f" under heading {heading_scope!r}" if heading_scope else ""
                return set(), f"--paragraph-index {p_idx} out of range{scope_lbl} (found {len(prose_cands)} paragraph(s))."
            blk = prose_cands[p_idx - 1]
            if blk.index not in seen_idx:
                seen_idx.add(blk.index)
                selected_para_blocks.append(blk)
        candidates = selected_para_blocks

    if compiled_re is not None:
        matched = {b.index for b in candidates if compiled_re.search(b.raw_text)}
        if not matched:
            return set(), f"--anchor-regex {anchor_regex!r} matched 0 baseline blocks."
        return matched, None

    return {b.index for b in candidates}, None


def _resolve_target_file(
    run_dir: Path,
    file_arg: str,
    manifest: dict | None,
) -> tuple[dict | None, str | None]:
    """
    Resolve `--file` (accepting `source_id`, `section_id`, relative/basename/absolute path)
    against `manifest.json` (or directly on disk when no manifest exists).
    Returns `({source_id, section_id, file, baseline_path}, error_or_None)`.
    """
    raw = file_arg.strip()
    if not raw:
        return None, "--file must be non-empty."
    raw_posix = raw.replace("\\", "/")

    if manifest is not None:
        sources = manifest.get("sources", [])
        sections = manifest.get("sections", [])

        # 1. Exact section_id match
        for sec in sections:
            if sec.get("id") == raw:
                b_rel = sec.get("baseline_section_file") or sec.get("file")
                return {
                    "source_id": sec.get("source_id"),
                    "section_id": sec.get("id"),
                    "file": sec.get("file"),
                    "baseline_path": run_dir / b_rel,
                }, None

        # 2. Exact source_id match
        for src in sources:
            if src.get("id") == raw:
                work_rel = src.get("staged_file") or src.get("assembled_file") or src.get("baseline_file")
                return {
                    "source_id": src.get("id"),
                    "section_id": None,
                    "file": work_rel,
                    "baseline_path": run_dir / src["baseline_file"],
                }, None

        # 3. Path / basename match against sections
        raw_abs = Path(raw).resolve() if Path(raw).is_absolute() else (run_dir / raw).resolve()
        for sec in sections:
            sec_rel = str(sec.get("file") or "")
            bsec_rel = str(sec.get("baseline_section_file") or "")
            sec_cands = {sec_rel, bsec_rel, Path(sec_rel).name if sec_rel else ""}
            if raw_posix in sec_cands or (sec_rel and (run_dir / sec_rel).resolve() == raw_abs) or (
                bsec_rel and (run_dir / bsec_rel).resolve() == raw_abs
            ):
                b_rel = bsec_rel or sec_rel
                return {
                    "source_id": sec.get("source_id"),
                    "section_id": sec.get("id"),
                    "file": sec_rel,
                    "baseline_path": run_dir / b_rel,
                }, None

        # 4. Path / basename match against sources
        for src in sources:
            b_rel = str(src.get("baseline_file") or "")
            st_rel = str(src.get("staged_file") or "")
            asm_rel = str(src.get("assembled_file") or "")
            orig = str(src.get("original_path") or "")
            bname = str(src.get("basename") or "")
            src_cands = {
                b_rel,
                st_rel,
                asm_rel,
                bname,
                Path(b_rel).name if b_rel else "",
                Path(st_rel).name if st_rel else "",
                orig.replace("\\", "/"),
            }
            matched_abs = any(
                rel and (run_dir / rel).resolve() == raw_abs
                for rel in (b_rel, st_rel, asm_rel)
            ) or (bool(orig) and Path(orig).resolve() == raw_abs)
            if raw_posix in src_cands or matched_abs:
                work_rel = st_rel or asm_rel or b_rel
                return {
                    "source_id": src.get("id"),
                    "section_id": None,
                    "file": work_rel,
                    "baseline_path": run_dir / b_rel,
                }, None

        valid_src = [str(s.get("id")) for s in sources]
        valid_sec = [str(s.get("id")) for s in sections[:10]]
        sec_hint = f" or section_id ({', '.join(valid_sec)}{'...' if len(sections) > 10 else ''})" if valid_sec else ""
        return None, f"Unknown --file target {file_arg!r}; expected source_id ({', '.join(valid_src)}){sec_hint}, or a known file path."

    # Standalone fallback (no manifest.json)
    cand = Path(raw) if Path(raw).is_absolute() else (run_dir / raw)
    if not cand.is_file():
        return None, f"Target file not found (and manifest.json absent in {run_dir}): {cand}"
    try:
        rel_str = cand.resolve().relative_to(run_dir.resolve()).as_posix()
    except ValueError:
        rel_str = cand.name
    return {
        "source_id": None,
        "section_id": None,
        "file": rel_str,
        "baseline_path": cand.resolve(),
    }, None


def _escape_md_cell(text: str | None) -> str:
    if not text:
        return "—"
    return re.sub(r"\s+", " ", str(text)).strip().replace("|", r"\|")


def _format_scope_label(d: dict) -> str:
    parts: list[str] = []
    if d.get("whole_file"):
        parts.append("whole-file")
    if d.get("heading_scope"):
        parts.append(f"heading:`{d['heading_scope']}`")
    p_idxs = d.get("paragraph_indices") or ([d["paragraph_index"]] if d.get("paragraph_index") else [])
    if p_idxs:
        parts.append("¶" + ",".join(str(x) for x in p_idxs))
    if d.get("anchor_regex"):
        rx = str(d["anchor_regex"])
        rx_disp = rx if len(rx) <= 40 else (rx[:37] + "...")
        parts.append(f"re:`{rx_disp}`")
    return "; ".join(parts) if parts else "—"


def render_markdown(run_dir: Path, status_filter: str = "all") -> str:
    """Render `<run_dir>/defect_register.json` as a clean GitHub-Flavored Markdown table."""
    if status_filter not in RENDER_STATUSES:
        raise ValueError(f"Invalid status_filter {status_filter!r}; expected one of {RENDER_STATUSES}.")
    run_dir = Path(run_dir)
    reg = load_register(run_dir)
    all_defects = list(reg.get("defects", []))
    counts = _count_by_status(all_defects)

    if status_filter == "all":
        filtered = all_defects
        hdr = "# Defect Register"
    else:
        filtered = [d for d in all_defects if d.get("status") == status_filter]
        hdr = f"# Defect Register (status: {status_filter})"

    filtered_sorted = sorted(
        filtered,
        key=lambda d: (SEVERITY_RANK.get(str(d.get("severity", "MINOR")), 9), str(d.get("id", ""))),
    )

    lines: list[str] = [
        hdr,
        "",
        (
            f"**Summary:** total={counts['total']} | proposed={counts['proposed']} | "
            f"approved={counts['approved']} | fixed={counts['fixed']} | "
            f"verified={counts['verified']} | rejected={counts['rejected']}"
        ),
        "",
    ]

    if not filtered_sorted:
        msg = "_No defects recorded._" if status_filter == "all" else f"_No defects with status `{status_filter}`._"
        lines.append(msg)
        lines.append("")
        return "\n".join(lines)

    lines.extend([
        "| ID | Severity | Status | Category | Target | Scope | Owner | Summary | Proposed Fix |",
        "|---|---|---|---|---|---|---|---|---|",
    ])
    for d in filtered_sorted:
        tgt = d.get("section_id") or d.get("source_id") or d.get("file") or "—"
        lines.append(
            f"| `{_escape_md_cell(d.get('id'))}` "
            f"| {_escape_md_cell(d.get('severity'))} "
            f"| `{_escape_md_cell(d.get('status'))}` "
            f"| {_escape_md_cell(d.get('category'))} "
            f"| `{_escape_md_cell(tgt)}` "
            f"| {_escape_md_cell(_format_scope_label(d))} "
            f"| {_escape_md_cell(d.get('owner'))} "
            f"| {_escape_md_cell(d.get('summary'))} "
            f"| {_escape_md_cell(d.get('proposed_fix'))} |"
        )
    lines.append("")
    return "\n".join(lines)


def _preview_text(text: str, max_len: int = 110) -> str:
    flat = re.sub(r"\s+", " ", text).strip()
    if len(flat) <= max_len:
        return flat
    return flat[: max_len - 3] + "..."


def _normalize_renumber_text(text: str) -> str:
    """Normalize `[N]` citation groups and `Supplementary Note N` / `Note SN` tokens."""
    out = _CITE_GROUP_RE.sub("[CITE]", text)
    out = _SUPP_NOTE_RE.sub(r"\1<NOTE>", out)
    out = _NOTE_S_RE.sub(r"\1<NOTE>", out)
    return out


def _is_ref_context(block: MarkdownBlock, source_kind: str | None) -> bool:
    if source_kind == "references":
        return True
    if not block.heading_path:
        return False
    for seg in block.heading_path.split(" > "):
        if _strip_leading_num(_norm_heading_key(seg)) in ("references", "bibliography"):
            return True
    return False


def _is_supp_note_context(block: MarkdownBlock, source_kind: str | None) -> bool:
    if source_kind != "supplement":
        return False
    return bool(
        _SUPP_NOTE_HEADING_TOKEN_RE.search(block.heading_path)
        or _SUPP_NOTE_HEADING_TOKEN_RE.search(block.raw_text)
    )


def _normalize_block_for_renumber(block: MarkdownBlock, source_kind: str | None) -> str:
    norm = _normalize_renumber_text(block.raw_text)
    if _is_ref_context(block, source_kind):
        norm_lines: list[str] = []
        for ln in norm.splitlines():
            m = _REF_ENTRY_LINE_RE.match(ln)
            if m:
                norm_lines.append(
                    f"{m.group('lead')}{m.group('open')}<N>{m.group('close')}{m.group('trail')}{ln[m.end():]}"
                )
            else:
                norm_lines.append(ln)
        if len(norm_lines) > 1 and all(_REF_ENTRY_LINE_RE.match(ln) for ln in block.raw_text.splitlines() if ln.strip()):
            norm_lines.sort()
        return "\n".join(norm_lines)
    return norm


def _insert_in_allowed_heading(
    ins_blk: MarkdownBlock,
    base_blocks: list[MarkdownBlock],
    gap_i: int,
    allowed_heading_scopes: list[str],
) -> bool:
    if not allowed_heading_scopes:
        return False
    for h_scope in allowed_heading_scopes:
        if _match_heading_blocks([ins_blk], h_scope):
            return True
        if gap_i > 0 and _match_heading_blocks([base_blocks[gap_i - 1]], h_scope):
            return True
    return False


def _make_violation(
    *,
    code: str,
    file_label: str,
    source_id: str | None,
    section_id: str | None,
    op: str,
    block: MarkdownBlock | None,
    reason: str,
) -> dict:
    return {
        "code": code,
        "file": file_label,
        "source_id": source_id,
        "section_id": section_id,
        "op": op,
        "line": block.start_line if block is not None else 1,
        "heading": (block.heading_path or block.heading_title) if block is not None else "",
        "para_index": block.para_index_in_file if block is not None else None,
        "para_index_in_heading": block.para_index_in_heading if block is not None else None,
        "block_kind": block.kind if block is not None else "file",
        "preview": _preview_text(block.raw_text) if block is not None else "",
        "reason": reason,
    }


def _diff_block_pair(
    *,
    file_label: str,
    source_id: str | None,
    section_id: str | None,
    source_kind: str | None,
    base_bytes: bytes,
    work_bytes: bytes,
    base_blocks: list[MarkdownBlock],
    work_blocks: list[MarkdownBlock],
    allowed_indices: set[int],
    allowed_heading_scopes: list[str],
    whole_file_allowed: bool,
    allow_renumber: bool,
) -> tuple[int, int, int, list[dict]]:
    """
    Compare baseline vs. working blocks and return `(modified_blocks, inserted_blocks, unapproved_total, violations)`.
    """
    n_base = len(base_blocks)
    unapproved_total = 0 if whole_file_allowed else max(0, n_base - len(allowed_indices))
    if base_bytes == work_bytes:
        return 0, 0, unapproved_total, []

    base_texts = [b.raw_text for b in base_blocks]
    work_texts = [b.raw_text for b in work_blocks]
    has_any_approval = whole_file_allowed or bool(allowed_indices) or bool(allowed_heading_scopes)

    matcher = difflib.SequenceMatcher(None, base_texts, work_texts, autojunk=False)
    modified_blocks = 0
    inserted_blocks = 0
    pending_del: list[tuple[MarkdownBlock, dict, bool]] = []
    pending_ins: list[tuple[MarkdownBlock, dict, bool]] = []
    hard_viols: list[dict] = []

    def _record_base_viol(op: str, blk: MarkdownBlock, pairable: bool) -> None:
        v = _make_violation(
            code="SCOPE-CREEP",
            file_label=file_label,
            source_id=source_id,
            section_id=section_id,
            op=op,
            block=blk,
            reason=f"SCOPE-CREEP: unauthorized {op} of {blk.kind} block at line {blk.start_line} in {file_label}",
        )
        if pairable:
            pending_del.append((blk, v, True))
        else:
            hard_viols.append(v)

    def _record_ins_viol(blk: MarkdownBlock, pairable: bool) -> None:
        v = _make_violation(
            code="SCOPE-CREEP",
            file_label=file_label,
            source_id=source_id,
            section_id=section_id,
            op="insert",
            block=blk,
            reason=f"SCOPE-CREEP: unauthorized insert of {blk.kind} block at line {blk.start_line} in {file_label}",
        )
        if pairable:
            pending_ins.append((blk, v, True))
        else:
            hard_viols.append(v)

    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == "equal":
            continue
        if tag == "replace":
            modified_blocks += i2 - i1
            if allow_renumber:
                b_norm = [_normalize_block_for_renumber(base_blocks[k], source_kind) for k in range(i1, i2)]
                w_norm = [_normalize_block_for_renumber(work_blocks[m], source_kind) for m in range(j1, j2)]
                inner = difflib.SequenceMatcher(None, b_norm, w_norm, autojunk=False)
                for itag, ii1, ii2, jj1, jj2 in inner.get_opcodes():
                    if itag == "equal":
                        continue
                    if itag in ("replace", "delete"):
                        for rel_k in range(ii1, ii2):
                            k = i1 + rel_k
                            if whole_file_allowed or k in allowed_indices:
                                continue
                            blk = base_blocks[k]
                            pairable = _is_ref_context(blk, source_kind) or _is_supp_note_context(blk, source_kind)
                            _record_base_viol(itag, blk, pairable)
                    if itag == "insert":
                        gap_i = i1 + ii1
                        for rel_m in range(jj1, jj2):
                            wblk = work_blocks[j1 + rel_m]
                            adj_ok = (
                                whole_file_allowed
                                or ((gap_i - 1) in allowed_indices)
                                or (gap_i in allowed_indices)
                                or _insert_in_allowed_heading(wblk, base_blocks, gap_i, allowed_heading_scopes)
                            )
                            if not adj_ok:
                                pairable = _is_ref_context(wblk, source_kind) or _is_supp_note_context(wblk, source_kind)
                                _record_ins_viol(wblk, pairable)
            else:
                for k in range(i1, i2):
                    if whole_file_allowed or k in allowed_indices:
                        continue
                    _record_base_viol("replace", base_blocks[k], False)
        elif tag == "delete":
            modified_blocks += i2 - i1
            for k in range(i1, i2):
                if whole_file_allowed or k in allowed_indices:
                    continue
                blk = base_blocks[k]
                pairable = allow_renumber and (_is_ref_context(blk, source_kind) or _is_supp_note_context(blk, source_kind))
                _record_base_viol("delete", blk, pairable)
        elif tag == "insert":
            inserted_blocks += j2 - j1
            for m in range(j1, j2):
                wblk = work_blocks[m]
                adj_ok = (
                    whole_file_allowed
                    or ((i1 - 1) in allowed_indices)
                    or (i1 in allowed_indices)
                    or _insert_in_allowed_heading(wblk, base_blocks, i1, allowed_heading_scopes)
                )
                if not adj_ok:
                    pairable = allow_renumber and (_is_ref_context(wblk, source_kind) or _is_supp_note_context(wblk, source_kind))
                    _record_ins_viol(wblk, pairable)

    # Cancel 1-to-1 moved ref / Supplementary Note blocks under allow_renumber
    if allow_renumber and pending_del and pending_ins:
        ins_by_norm: dict[str, list[int]] = {}
        for idx_i, (wblk, _v, _p) in enumerate(pending_ins):
            key = _normalize_block_for_renumber(wblk, source_kind)
            ins_by_norm.setdefault(key, []).append(idx_i)
        matched_ins: set[int] = set()
        for blk, v, _p in pending_del:
            key = _normalize_block_for_renumber(blk, source_kind)
            q = ins_by_norm.get(key)
            if q:
                matched_ins.add(q.pop(0))
            else:
                hard_viols.append(v)
        for idx_i, (_wblk, v, _p) in enumerate(pending_ins):
            if idx_i not in matched_ins:
                hard_viols.append(v)
    else:
        hard_viols.extend(v for _, v, _ in pending_del)
        hard_viols.extend(v for _, v, _ in pending_ins)

    # Byte-changed file with 0 approved defects and identical parsed blocks -> whitespace/EOL drift
    if not has_any_approval and not allow_renumber and not hard_viols:
        hard_viols.append(
            _make_violation(
                code="SCOPE-CREEP",
                file_label=file_label,
                source_id=source_id,
                section_id=section_id,
                op="file-changed",
                block=base_blocks[0] if base_blocks else None,
                reason=f"SCOPE-CREEP: file {file_label} modified on disk despite 0 approved defects",
            )
        )

    return modified_blocks, inserted_blocks, unapproved_total, hard_viols


def _apply_defects_to_blocks(
    defects: list[dict],
    blocks: list[MarkdownBlock],
    *,
    source_baseline_blocks: list[MarkdownBlock] | None = None,
) -> tuple[set[int], list[str], bool]:
    """Union all approved defects targeting a file/section onto `(allowed_indices, allowed_heading_scopes, whole_file)`."""
    allowed: set[int] = set()
    heading_scopes: list[str] = []
    whole_file = False

    for d in defects:
        if d.get("whole_file"):
            whole_file = True
            allowed.update(b.index for b in blocks)
            continue
        h_scope = d.get("heading_scope")
        p_idxs = list(d.get("paragraph_indices") or ([d["paragraph_index"]] if d.get("paragraph_index") else []))
        anchor = d.get("anchor_regex")

        if h_scope and not p_idxs and not anchor:
            heading_scopes.append(str(h_scope))

        # Whole-source defect applied to an architecture section with --paragraph-index: map via baseline text
        if source_baseline_blocks is not None and p_idxs and not d.get("section_id"):
            src_idx, _err = _resolve_defect_blocks(
                source_baseline_blocks,
                heading_scope=h_scope,
                paragraph_indices=p_idxs,
                anchor_regex=anchor,
                whole_file=False,
            )
            wanted_texts = {source_baseline_blocks[i].raw_text for i in src_idx}
            for b in blocks:
                if b.raw_text in wanted_texts:
                    allowed.add(b.index)
            continue

        matched, _err = _resolve_defect_blocks(
            blocks,
            heading_scope=h_scope,
            paragraph_indices=p_idxs,
            anchor_regex=anchor,
            whole_file=False,
        )
        allowed.update(matched)

    return allowed, heading_scopes, whole_file


def _apply_transfers_to_section(
    sec_id: str,
    transfers: list[dict],
    base_blocks: list[MarkdownBlock],
) -> tuple[set[int], bool]:
    """Union approved `transfer_ledger.json` entries onto a section's allowed baseline block indices."""
    allowed: set[int] = set()
    whole_allowed = False
    prose_blocks = [b for b in base_blocks if b.kind in ("para", "list")]

    for t in transfers:
        if t.get("status") not in ("approved", "verified"):
            continue
        if t.get("target_section") == sec_id:
            whole_allowed = True
            allowed.update(b.index for b in base_blocks)
            continue
        if t.get("source_section") != sec_id:
            continue
        matched_any = False
        excerpt = str(t.get("verbatim_excerpt") or "").replace("\r\n", "\n").strip()
        if excerpt:
            ex_paras = [p.strip() for p in re.split(r"\n\s*\n", excerpt) if p.strip()]
            ex_flat = re.sub(r"\s+", " ", excerpt)
            for b in base_blocks:
                b_flat = re.sub(r"\s+", " ", b.raw_text).strip()
                if excerpt in b.raw_text or (ex_flat and ex_flat in b_flat):
                    allowed.add(b.index)
                    matched_any = True
                elif any(ep in b.raw_text or re.sub(r"\s+", " ", ep) in b_flat for ep in ex_paras):
                    allowed.add(b.index)
                    matched_any = True
        p_idx = t.get("paragraph_index")
        if isinstance(p_idx, int) and 1 <= p_idx <= len(prose_blocks):
            allowed.add(prose_blocks[p_idx - 1].index)
            matched_any = True
        if not matched_any:
            whole_allowed = True
            allowed.update(b.index for b in base_blocks)
    return allowed, whole_allowed


def check_scope(
    run_dir: Path,
    allow_unregistered_renumber: bool = False,
    max_untouched_drift_pct: float = 0.0,
) -> tuple[bool, dict, list[str]]:
    """
    Deterministically enforce No-Edit-Unless-Defect-Named (`SCOPE-CREEP` guard) across
    `surgical`, `architecture`, and `audit-only` runs.
    """
    run_dir = Path(run_dir).resolve()
    manifest_p = run_dir / "manifest.json"
    if not manifest_p.is_file():
        rep = {
            "verdict": "FAIL",
            "run_mode": "unknown",
            "total_blocks": 0,
            "modified_blocks": 0,
            "untouched_blocks": 0,
            "untouched_pct": 0.0,
            "untouched_drift_pct": 0.0,
            "violations": [],
            "error": f"manifest.json not found in {run_dir}",
        }
        return False, rep, [f"ERROR: manifest.json not found in {run_dir}."]

    manifest = ps.load_json(manifest_p)
    run_mode = str(manifest.get("run_mode", "architecture"))
    eff_renumber = bool(allow_unregistered_renumber or _passport_renumbered(run_dir))

    reg = load_register(run_dir)
    approved_defects = [d for d in reg.get("defects", []) if d.get("status") in APPROVED_STATES]
    approved_ids = [str(d.get("id")) for d in approved_defects if d.get("id")]

    total_blocks = 0
    modified_blocks = 0
    inserted_blocks = 0
    unapproved_total = 0
    files_checked: list[dict] = []
    violations: list[dict] = []

    if run_mode == "audit-only":
        for src in manifest.get("sources", []):
            b_rel = src.get("baseline_file")
            if not b_rel or not (run_dir / b_rel).is_file():
                violations.append(
                    _make_violation(
                        code="MISSING-FILE",
                        file_label=str(b_rel or src.get("id")),
                        source_id=src.get("id"),
                        section_id=None,
                        op="missing",
                        block=None,
                        reason=f"SCOPE-CREEP: baseline snapshot missing in audit-only mode: {b_rel}",
                    )
                )
                continue
            b_blocks = parse_markdown_blocks(ps.read_utf8_exact(run_dir / b_rel))
            total_blocks += len(b_blocks)
            files_checked.append({
                "file": b_rel,
                "source_id": src.get("id"),
                "section_id": None,
                "total_blocks": len(b_blocks),
                "modified_blocks": 0,
                "untouched_blocks": len(b_blocks),
                "allowed_blocks": 0,
                "violations": 0,
            })
        ok = len(violations) == 0
        rep = {
            "verdict": "PASS" if ok else "FAIL",
            "run_mode": run_mode,
            "allow_unregistered_renumber": eff_renumber,
            "max_untouched_drift_pct": max_untouched_drift_pct,
            "approved_defect_ids": approved_ids,
            "total_blocks": total_blocks,
            "modified_blocks": 0,
            "inserted_blocks": 0,
            "untouched_blocks": total_blocks,
            "untouched_pct": 100.0,
            "untouched_drift_pct": 0.0,
            "files_checked": files_checked,
            "violations": violations,
        }
        msgs = [
            f"SCOPE {'OK' if ok else 'FAIL'} [audit-only]: read-only mode (0 modified / {total_blocks} blocks; 100.0% untouched)."
        ]
        for v in violations:
            msgs.append(f"  - {v['reason']}")
        return ok, rep, msgs

    if run_mode == "surgical":
        for src in manifest.get("sources", []):
            src_id = src.get("id")
            src_kind = src.get("kind")
            b_rel = src.get("baseline_file")
            st_rel = src.get("staged_file") or src.get("assembled_file")
            if not b_rel or not (run_dir / b_rel).is_file() or not st_rel or not (run_dir / st_rel).is_file():
                violations.append(
                    _make_violation(
                        code="MISSING-FILE",
                        file_label=str(st_rel or b_rel or src_id),
                        source_id=src_id,
                        section_id=None,
                        op="missing",
                        block=None,
                        reason=f"SCOPE-CREEP: missing baseline/staged file for source '{src_id}' ({b_rel} / {st_rel})",
                    )
                )
                continue
            base_p = run_dir / b_rel
            work_p = run_dir / st_rel
            base_bytes = base_p.read_bytes()
            work_bytes = work_p.read_bytes()
            base_blocks = parse_markdown_blocks(base_bytes.decode("utf-8"))
            work_blocks = base_blocks if base_bytes == work_bytes else parse_markdown_blocks(work_bytes.decode("utf-8"))
            src_defects = [
                d for d in approved_defects
                if d.get("source_id") == src_id or d.get("file") in (st_rel, b_rel, src.get("basename"))
            ]
            allowed, h_scopes, whole_ok = _apply_defects_to_blocks(src_defects, base_blocks)
            mod_b, ins_b, unap_b, f_viols = _diff_block_pair(
                file_label=st_rel,
                source_id=src_id,
                section_id=None,
                source_kind=src_kind,
                base_bytes=base_bytes,
                work_bytes=work_bytes,
                base_blocks=base_blocks,
                work_blocks=work_blocks,
                allowed_indices=allowed,
                allowed_heading_scopes=h_scopes,
                whole_file_allowed=whole_ok,
                allow_renumber=eff_renumber,
            )
            total_blocks += len(base_blocks)
            modified_blocks += mod_b
            inserted_blocks += ins_b
            unapproved_total += unap_b
            violations.extend(f_viols)
            files_checked.append({
                "file": st_rel,
                "source_id": src_id,
                "section_id": None,
                "total_blocks": len(base_blocks),
                "modified_blocks": mod_b,
                "untouched_blocks": max(0, len(base_blocks) - mod_b),
                "allowed_blocks": len(base_blocks) if whole_ok else len(allowed),
                "violations": len(f_viols),
            })
    else:
        # Architecture mode: compare baseline_sections/ vs sections/, unioning D-IDs + transfer_ledger + Gate-2 lineage
        src_by_id = {s["id"]: s for s in manifest.get("sources", [])}
        sections = manifest.get("sections", [])
        split_parents = {s.get("split_from") for s in sections if s.get("split_from")}

        transfers: list[dict] = []
        tl_p = run_dir / "transfer_ledger.json"
        if tl_p.is_file():
            try:
                transfers = list(ps.load_json(tl_p).get("transfers", []))
            except Exception:
                transfers = []

        src_base_cache: dict[str, list[MarkdownBlock]] = {}

        def _get_src_base_blocks(sid: str) -> list[MarkdownBlock] | None:
            if sid not in src_base_cache:
                smeta = src_by_id.get(sid)
                if smeta and smeta.get("baseline_file") and (run_dir / smeta["baseline_file"]).is_file():
                    src_base_cache[sid] = parse_markdown_blocks(ps.read_utf8_exact(run_dir / smeta["baseline_file"]))
                else:
                    return None
            return src_base_cache[sid]

        for sec in sections:
            sec_id = sec["id"]
            src_id = sec.get("source_id")
            src_kind = src_by_id.get(src_id, {}).get("kind")
            sec_rel = sec["file"]
            sec_p = run_dir / sec_rel
            bsec_rel = sec.get("baseline_section_file")
            bsec_p = (run_dir / bsec_rel) if bsec_rel else None
            has_lineage = bool(
                sec.get("merged_from")
                or sec.get("split_from")
                or sec_id in split_parents
                or sec.get("is_new")
            )
            if not sec_p.is_file():
                violations.append(
                    _make_violation(
                        code="MISSING-FILE",
                        file_label=sec_rel,
                        source_id=src_id,
                        section_id=sec_id,
                        op="missing",
                        block=None,
                        reason=f"SCOPE-CREEP: section file missing on disk: {sec_rel}",
                    )
                )
                continue
            if bsec_p is None or not bsec_p.is_file():
                work_blocks = parse_markdown_blocks(ps.read_utf8_exact(sec_p))
                new_viols = 0
                if not has_lineage:
                    # Check if a whole-file defect or transfer targets this new section
                    sec_defs = [
                        d for d in approved_defects
                        if d.get("section_id") == sec_id or (d.get("section_id") is None and d.get("source_id") == src_id and d.get("whole_file"))
                    ]
                    tr_target = any(t.get("status") in ("approved", "verified") and t.get("target_section") == sec_id for t in transfers)
                    if not sec_defs and not tr_target:
                        new_viols = 1
                        violations.append(
                            _make_violation(
                                code="SCOPE-CREEP",
                                file_label=sec_rel,
                                source_id=src_id,
                                section_id=sec_id,
                                op="insert",
                                block=work_blocks[0] if work_blocks else None,
                                reason=f"SCOPE-CREEP: new section '{sec_id}' has no baseline, lineage, transfer, or approved defect",
                            )
                        )
                files_checked.append({
                    "file": sec_rel,
                    "source_id": src_id,
                    "section_id": sec_id,
                    "total_blocks": 0,
                    "modified_blocks": 0,
                    "untouched_blocks": 0,
                    "allowed_blocks": 0,
                    "violations": new_viols,
                })
                continue

            base_bytes = bsec_p.read_bytes()
            work_bytes = sec_p.read_bytes()
            base_blocks = parse_markdown_blocks(base_bytes.decode("utf-8"))
            work_blocks = base_blocks if base_bytes == work_bytes else parse_markdown_blocks(work_bytes.decode("utf-8"))

            sec_defects = [
                d for d in approved_defects
                if d.get("section_id") == sec_id
                or d.get("file") in (sec_rel, bsec_rel)
                or (d.get("section_id") is None and d.get("source_id") == src_id)
            ]
            allowed, h_scopes, whole_ok = _apply_defects_to_blocks(
                sec_defects,
                base_blocks,
                source_baseline_blocks=_get_src_base_blocks(src_id) if src_id else None,
            )
            tr_allowed, tr_whole = _apply_transfers_to_section(sec_id, transfers, base_blocks)
            allowed |= tr_allowed
            if tr_whole or has_lineage:
                whole_ok = True
                allowed.update(b.index for b in base_blocks)

            mod_b, ins_b, unap_b, f_viols = _diff_block_pair(
                file_label=sec_rel,
                source_id=src_id,
                section_id=sec_id,
                source_kind=src_kind,
                base_bytes=base_bytes,
                work_bytes=work_bytes,
                base_blocks=base_blocks,
                work_blocks=work_blocks,
                allowed_indices=allowed,
                allowed_heading_scopes=h_scopes,
                whole_file_allowed=whole_ok,
                allow_renumber=eff_renumber,
            )
            total_blocks += len(base_blocks)
            modified_blocks += mod_b
            inserted_blocks += ins_b
            unapproved_total += unap_b
            violations.extend(f_viols)
            files_checked.append({
                "file": sec_rel,
                "source_id": src_id,
                "section_id": sec_id,
                "total_blocks": len(base_blocks),
                "modified_blocks": mod_b,
                "untouched_blocks": max(0, len(base_blocks) - mod_b),
                "allowed_blocks": len(base_blocks) if whole_ok else len(allowed),
                "violations": len(f_viols),
            })

    untouched_blocks = max(0, total_blocks - modified_blocks)
    untouched_pct = round((100.0 * untouched_blocks / total_blocks), 2) if total_blocks else 100.0
    drift_denom = max(1, unapproved_total if unapproved_total > 0 else total_blocks)
    untouched_drift_pct = round((100.0 * len(violations) / drift_denom), 4) if violations else 0.0
    has_missing = any(v.get("code") == "MISSING-FILE" for v in violations)
    ok = (not has_missing) and (len(violations) == 0 or (max_untouched_drift_pct > 0.0 and untouched_drift_pct <= max_untouched_drift_pct))

    rep = {
        "verdict": "PASS" if ok else "FAIL",
        "run_mode": run_mode,
        "allow_unregistered_renumber": eff_renumber,
        "max_untouched_drift_pct": max_untouched_drift_pct,
        "approved_defect_ids": approved_ids,
        "total_blocks": total_blocks,
        "modified_blocks": modified_blocks,
        "inserted_blocks": inserted_blocks,
        "untouched_blocks": untouched_blocks,
        "untouched_pct": untouched_pct,
        "untouched_drift_pct": untouched_drift_pct,
        "files_checked": files_checked,
        "violations": violations,
    }
    msgs: list[str] = []
    if ok:
        drift_note = (
            f" (warning: {len(violations)} violation(s) within --max-untouched-drift-pct {max_untouched_drift_pct:.2f}%)"
            if violations
            else ""
        )
        msgs.append(
            f"SCOPE OK [{run_mode}]: {untouched_blocks}/{total_blocks} blocks untouched ({untouched_pct:.1f}%) | "
            f"{modified_blocks} modified, {inserted_blocks} inserted | {len(approved_ids)} approved defect(s){drift_note}."
        )
    else:
        msgs.append(
            f"SCOPE-CREEP FAIL [{run_mode}]: {len(violations)} violation(s) | "
            f"{untouched_blocks}/{total_blocks} blocks untouched ({untouched_pct:.1f}%, drift={untouched_drift_pct:.2f}%)."
        )
        for v in violations[:25]:
            loc = f"{v['file']}:L{v['line']}"
            p_lbl = f" ¶{v['para_index']}" if v.get("para_index") else ""
            h_lbl = f" [{v['heading']}]" if v.get("heading") else ""
            prev = f" :: {v['preview']}" if v.get("preview") else ""
            msgs.append(f"  - {v['code']} ({v['op']}) {loc}{p_lbl}{h_lbl}{prev}")
        if len(violations) > 25:
            msgs.append(f"  ... (+{len(violations) - 25} more violation(s))")
    return ok, rep, msgs


def verify_register(
    run_dir: Path,
    mark_verified: bool = False,
) -> tuple[bool, dict, list[str]]:
    """
    Fail-closed verification of `<run_dir>/defect_register.json` and scope lock:
      1. Register file exists.
      2. Zero `proposed` (undecided) defects remain.
      3. Zero `approved` (unfixed) defects remain (all approved defects must be `fixed` or `verified`).
      4. `check_scope` passes with zero `SCOPE-CREEP` violations.
    When `mark_verified=True` and all checks pass, promotes `fixed` defects to `verified` atomically.
    """
    run_dir = Path(run_dir).resolve()
    reg_p = run_dir / REGISTER_FILENAME
    if not reg_p.is_file():
        err = f"{REGISTER_FILENAME} not found in {run_dir}."
        rep = {
            "verdict": "FAIL",
            "counts": _count_by_status([]),
            "undecided_ids": [],
            "unfixed_approved_ids": [],
            "promoted_to_verified": [],
            "scope": None,
            "errors": [err],
        }
        return False, rep, [f"VERIFY FAIL: {err}"]

    reg = load_register(run_dir)
    defects = list(reg.get("defects", []))
    counts = _count_by_status(defects)
    undecided_ids = [str(d.get("id")) for d in defects if d.get("status") == "proposed"]
    unfixed_approved_ids = [str(d.get("id")) for d in defects if d.get("status") == "approved"]

    errors: list[str] = []
    if undecided_ids:
        errors.append(
            f"Undecided proposed defect(s) remain ({len(undecided_ids)}): {', '.join(undecided_ids)}."
        )
    if unfixed_approved_ids:
        errors.append(
            f"Approved defect(s) not yet marked fixed/verified ({len(unfixed_approved_ids)}): {', '.join(unfixed_approved_ids)}."
        )

    scope_ok, scope_rep, scope_msgs = check_scope(
        run_dir,
        allow_unregistered_renumber=_passport_renumbered(run_dir),
    )
    if not scope_ok:
        errors.append(
            f"Scope check failed with {len(scope_rep.get('violations') or [])} violation(s)."
        )

    promoted: list[str] = []
    if not errors and mark_verified:
        with _register_lock(run_dir, exclusive=True):
            reg_live = load_register(run_dir)
            live_defects = list(reg_live.get("defects", []))
            live_undec = [str(d.get("id")) for d in live_defects if d.get("status") == "proposed"]
            live_unfix = [str(d.get("id")) for d in live_defects if d.get("status") == "approved"]
            if live_undec or live_unfix:
                if live_undec:
                    undecided_ids = live_undec
                    errors.append(f"Undecided proposed defect(s) detected under lock: {', '.join(live_undec)}.")
                if live_unfix:
                    unfixed_approved_ids = live_unfix
                    errors.append(f"Unfixed approved defect(s) detected under lock: {', '.join(live_unfix)}.")
            else:
                ts = ps.now_iso()
                changed = False
                for d in live_defects:
                    if d.get("status") == "fixed":
                        d["status"] = "verified"
                        d["verified_at"] = ts
                        promoted.append(str(d.get("id")))
                        changed = True
                if changed:
                    _save_register(run_dir, reg_live)
                counts = _count_by_status(live_defects)

    ok = len(errors) == 0
    rep = {
        "verdict": "PASS" if ok else "FAIL",
        "counts": counts,
        "undecided_ids": undecided_ids,
        "unfixed_approved_ids": unfixed_approved_ids,
        "promoted_to_verified": promoted,
        "scope": scope_rep,
        "errors": errors,
    }
    msgs: list[str] = list(scope_msgs)
    if ok:
        promo_note = f" | promoted to verified: {', '.join(promoted)}" if promoted else ""
        msgs.append(
            f"VERIFY OK: {counts['total']} defect(s) "
            f"(verified={counts['verified']}, fixed={counts['fixed']}, rejected={counts['rejected']}){promo_note}."
        )
    else:
        for e in errors:
            msgs.append(f"VERIFY FAIL: {e}")
    return ok, rep, msgs


def _add_defect(
    run_dir: Path,
    *,
    defect_id: str | None,
    severity: str,
    category: str,
    file_arg: str,
    heading_scope: str | None,
    paragraph_indices: list[int] | None,
    anchor_regex: str | None,
    whole_file: bool,
    summary: str,
    proposed_fix: str,
    owner: str | None,
) -> tuple[bool, dict | None, str]:
    summary_s = summary.strip()
    fix_s = proposed_fix.strip()
    if not summary_s:
        return False, None, "ERROR: --summary must be non-empty."
    if not fix_s:
        return False, None, "ERROR: --proposed-fix must be non-empty."

    dedup_paras: list[int] = []
    for p in (paragraph_indices or []):
        if p not in dedup_paras:
            dedup_paras.append(p)
    h_scope_s = heading_scope.strip() if heading_scope else None
    if h_scope_s == "":
        h_scope_s = None

    with _register_lock(run_dir, exclusive=True):
        manifest_p = run_dir / "manifest.json"
        manifest = ps.load_json(manifest_p) if manifest_p.is_file() else None
        target, t_err = _resolve_target_file(run_dir, file_arg, manifest)
        if t_err or target is None:
            return False, None, f"ERROR: {t_err}"

        base_p: Path = target["baseline_path"]
        if not base_p.is_file():
            return False, None, f"ERROR: baseline file missing on disk: {base_p}"
        base_blocks = parse_markdown_blocks(ps.read_utf8_exact(base_p))
        matched_idx, s_err = _resolve_defect_blocks(
            base_blocks,
            heading_scope=h_scope_s,
            paragraph_indices=dedup_paras,
            anchor_regex=anchor_regex,
            whole_file=whole_file,
        )
        if s_err:
            return False, None, f"ERROR: {s_err}"
        if not matched_idx:
            return False, None, "ERROR: defect scope matched 0 baseline blocks."

        reg_p = run_dir / REGISTER_FILENAME
        reg = load_register(run_dir) if reg_p.is_file() else _default_register()
        defects = reg.setdefault("defects", [])

        if defect_id is not None:
            did = defect_id.strip()
            if not did:
                return False, None, "ERROR: --id must be non-empty when specified."
            if any(str(d.get("id")) == did for d in defects):
                return False, None, f"ERROR: defect ID '{did}' already exists in {REGISTER_FILENAME}."
        else:
            did = _next_defect_id(defects)

        ts = ps.now_iso()
        rec = {
            "id": did,
            "severity": severity,
            "category": category,
            "source_id": target["source_id"],
            "file": target["file"],
            "section_id": target["section_id"],
            "heading_scope": h_scope_s,
            "paragraph_index": dedup_paras[0] if dedup_paras else None,
            "paragraph_indices": dedup_paras,
            "anchor_regex": anchor_regex,
            "whole_file": bool(whole_file),
            "summary": summary_s,
            "proposed_fix": fix_s,
            "status": "proposed",
            "owner": owner.strip() if owner and owner.strip() else None,
            "created_at": ts,
            "decided_at": None,
            "fixed_by": None,
            "fixed_at": None,
            "verified_at": None,
            "notes": None,
        }
        defects.append(rec)
        _save_register(run_dir, reg)

    tgt_lbl = rec["section_id"] or rec["source_id"] or rec["file"]
    msg = (
        f"Added defect {did} [{severity}/{category}] target={tgt_lbl} "
        f"({len(matched_idx)} baseline block(s) anchored; scope={_format_scope_label(rec)})."
    )
    return True, rec, msg


def _decide_defects(
    run_dir: Path,
    *,
    id_arg: str,
    status: str,
    agent: str | None,
    notes: str | None,
) -> tuple[bool, list[str], str]:
    with _register_lock(run_dir, exclusive=True):
        reg_p = run_dir / REGISTER_FILENAME
        if not reg_p.is_file():
            return False, [], f"ERROR: {REGISTER_FILENAME} not found in {run_dir}."
        reg = load_register(run_dir)
        defects = reg.get("defects", [])
        allowed_from = ALLOWED_TRANSITIONS[status]

        raw_id = id_arg.strip()
        if not raw_id:
            return False, [], "ERROR: --id must be non-empty."

        targets: list[dict] = []
        if raw_id.upper() == "ALL":
            if not defects:
                return False, [], f"ERROR: no defects registered in {REGISTER_FILENAME}."
            if status == "approved":
                proposed = [d for d in defects if d.get("status") == "proposed"]
                targets = proposed if proposed else [d for d in defects if d.get("status") in allowed_from]
            else:
                targets = [d for d in defects if d.get("status") in allowed_from]
            if not targets:
                return (
                    False,
                    [],
                    f"ERROR: no defects eligible for transition to '{status}' "
                    f"(allowed source states: {', '.join(sorted(allowed_from))}).",
                )
        else:
            req_ids: list[str] = []
            for tok in raw_id.split(","):
                t_s = tok.strip()
                if t_s and t_s not in req_ids:
                    req_ids.append(t_s)
            if not req_ids:
                return False, [], "ERROR: --id must specify at least one defect ID."
            by_id = {str(d.get("id")): d for d in defects}
            missing = [rid for rid in req_ids if rid not in by_id]
            if missing:
                return False, [], f"ERROR: unknown defect ID(s): {', '.join(missing)}."
            for rid in req_ids:
                d = by_id[rid]
                cur_st = str(d.get("status", "proposed"))
                if cur_st not in allowed_from:
                    return (
                        False,
                        [],
                        f"ERROR: invalid status transition for '{rid}': '{cur_st}' -> '{status}' "
                        f"(allowed source states for '{status}': {', '.join(sorted(allowed_from))}).",
                    )
                targets.append(d)

        ts = ps.now_iso()
        agent_s = agent.strip() if agent and agent.strip() else None
        notes_s = notes.strip() if notes and notes.strip() else None
        updated_ids: list[str] = []
        for d in targets:
            d["status"] = status
            if status in ("approved", "rejected"):
                d["decided_at"] = ts
                if status == "rejected":
                    d["verified_at"] = None
            elif status == "fixed":
                d["fixed_at"] = ts
                if agent_s:
                    d["fixed_by"] = agent_s
            elif status == "verified":
                d["verified_at"] = ts
            if notes_s:
                prev_notes = d.get("notes")
                if prev_notes and notes_s not in str(prev_notes):
                    d["notes"] = f"{prev_notes} | {notes_s}"
                elif not prev_notes:
                    d["notes"] = notes_s
            updated_ids.append(str(d.get("id")))

        _save_register(run_dir, reg)

    agent_note = f" (agent={agent_s})" if agent_s else ""
    return True, updated_ids, f"Updated {len(updated_ids)} defect(s) to '{status}'{agent_note}: {', '.join(updated_ids)}"


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(
        description="Concurrency-safe Defect Register & Deterministic Scope-Lock CLI for paper-architect."
    )
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_init = sub.add_parser("init", help="Initialize defect_register.json")
    p_init.add_argument("--run-dir", required=True)
    p_init.add_argument("--overwrite", action="store_true", help="Reset an existing defect_register.json")

    p_add = sub.add_parser("add", help="Register a named, anchored manuscript defect")
    p_add.add_argument("--run-dir", required=True)
    p_add.add_argument("--id", default=None, help="Explicit defect ID (default: auto-assigned D-01..D-NN)")
    p_add.add_argument("--severity", required=True, choices=VALID_SEVERITIES)
    p_add.add_argument("--category", required=True, choices=VALID_CATEGORIES)
    p_add.add_argument("--file", required=True, help="Target source_id, section_id, or file path")
    p_add.add_argument("--heading-scope", default=None, help="Target Markdown heading title or path")
    p_add.add_argument(
        "--paragraph-index",
        action="append",
        type=int,
        default=None,
        help="1-based paragraph index (repeatable; scoped to --heading-scope when provided)",
    )
    p_add.add_argument(
        "--anchor-regex",
        default=None,
        help="Regex that must compile and match >=1 baseline block at add time",
    )
    p_add.add_argument("--whole-file", action="store_true", help="Allow edits anywhere in the target file/section")
    p_add.add_argument("--summary", required=True, help="Concise defect description")
    p_add.add_argument("--proposed-fix", required=True, help="Concrete proposed fix")
    p_add.add_argument("--owner", default=None, help="Assigned worker/owner (e.g. surgical-editor)")
    p_add.add_argument("--json", action="store_true", help="Output added defect record as JSON")

    p_dec = sub.add_parser("decide", help="Approve, reject, mark fixed, or verify defects")
    p_dec.add_argument("--run-dir", required=True)
    p_dec.add_argument("--id", required=True, help="Single D-ID, comma-separated CSV (D-01,D-02), or ALL")
    p_dec.add_argument("--status", required=True, choices=DECIDE_STATUSES)
    p_dec.add_argument("--agent", default=None, help="Acting agent/role (recorded in fixed_by for --status fixed)")
    p_dec.add_argument("--notes", default=None, help="Optional decision or fix notes")

    p_ren = sub.add_parser("render", help="Render defect_register.json as Markdown or JSON")
    p_ren.add_argument("--run-dir", required=True)
    p_ren.add_argument("--status", default="all", choices=RENDER_STATUSES, help="Filter defects by status (default: all)")
    p_ren.add_argument("--json", action="store_true", help="Output filtered register as JSON")

    p_sc = sub.add_parser("check-scope", help="Enforce deterministic No-Edit-Unless-Defect-Named scope lock")
    p_sc.add_argument("--run-dir", required=True)
    p_sc.add_argument(
        "--allow-unregistered-renumber",
        action="store_true",
        help="Allow unregistered citation [N] and Supplementary Note N / Note SN renumbering diffs",
    )
    p_sc.add_argument(
        "--max-untouched-drift-pct",
        type=float,
        default=0.0,
        help="Maximum tolerated untouched-block drift percentage (default: 0.0 = strict zero-tolerance)",
    )
    p_sc.add_argument("--json", action="store_true", help="Output full scope report as JSON")

    p_ver = sub.add_parser("verify", help="Verify all defects are decided/fixed and scope check passes")
    p_ver.add_argument("--run-dir", required=True)
    p_ver.add_argument("--mark-verified", action="store_true", help="Promote fixed defects to verified when verification passes")
    p_ver.add_argument("--json", action="store_true", help="Output full verification report as JSON")

    return ap


def main() -> int:
    ps.configure_utf8_stdio()
    ap = build_parser()
    args = ap.parse_args()
    run_dir = Path(args.run_dir).resolve()

    if args.cmd == "init":
        try:
            init_register(run_dir, overwrite=args.overwrite)
        except FileExistsError as exc:
            print(f"ERROR: {exc}", file=sys.stderr)
            return 1
        print(f"Initialized {run_dir / REGISTER_FILENAME}")
        return 0

    if args.cmd == "add":
        ok, rec, msg = _add_defect(
            run_dir,
            defect_id=args.id,
            severity=args.severity,
            category=args.category,
            file_arg=args.file,
            heading_scope=args.heading_scope,
            paragraph_indices=args.paragraph_index,
            anchor_regex=args.anchor_regex,
            whole_file=args.whole_file,
            summary=args.summary,
            proposed_fix=args.proposed_fix,
            owner=args.owner,
        )
        if not ok:
            print(msg, file=sys.stderr)
            return 1
        if args.json:
            print(json.dumps(rec, indent=2, ensure_ascii=False))
        else:
            print(msg)
        return 0

    if args.cmd == "decide":
        ok, _ids, msg = _decide_defects(
            run_dir,
            id_arg=args.id,
            status=args.status,
            agent=args.agent,
            notes=args.notes,
        )
        if not ok:
            print(msg, file=sys.stderr)
            return 1
        print(msg)
        return 0

    if args.cmd == "render":
        if args.json:
            reg = load_register(run_dir)
            all_d = list(reg.get("defects", []))
            filt = all_d if args.status == "all" else [d for d in all_d if d.get("status") == args.status]
            payload = {
                "version": reg.get("version", 1),
                "status_filter": args.status,
                "counts": _count_by_status(all_d),
                "defects": filt,
            }
            print(json.dumps(payload, indent=2, ensure_ascii=False))
        else:
            print(render_markdown(run_dir, status_filter=args.status), end="")
        return 0

    if args.cmd == "check-scope":
        if args.max_untouched_drift_pct < 0.0 or args.max_untouched_drift_pct > 100.0:
            print("ERROR: --max-untouched-drift-pct must be between 0.0 and 100.0.", file=sys.stderr)
            return 1
        ok, rep, msgs = check_scope(
            run_dir,
            allow_unregistered_renumber=args.allow_unregistered_renumber,
            max_untouched_drift_pct=args.max_untouched_drift_pct,
        )
        if args.json:
            print(json.dumps(rep, indent=2, ensure_ascii=False))
        else:
            out_stream = sys.stdout if ok else sys.stderr
            for m in msgs:
                print(m, file=out_stream)
        return 0 if ok else 1

    if args.cmd == "verify":
        ok, rep, msgs = verify_register(run_dir, mark_verified=args.mark_verified)
        if args.json:
            print(json.dumps(rep, indent=2, ensure_ascii=False))
        else:
            out_stream = sys.stdout if ok else sys.stderr
            for m in msgs:
                print(m, file=out_stream)
        return 0 if ok else 1

    return 0


if __name__ == "__main__":
    sys.exit(main())
