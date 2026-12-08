#!/usr/bin/env python3
"""
Deterministic manuscript assembler & safe applier for `paper-architect`.

Reconstructs every source document in `<run_dir>/manifest.json` from its
ordered section files in `<run_dir>/sections/` into `<run_dir>/assembled/`.

Key modes:
  - Default (no `--apply-staged` / `--export-staged`): reassembles `sections/` -> `assembled/`.
  - `--verify-roundtrip`: asserts bit-for-bit SHA-256 identity with `baseline/`.
  - `--check-ledger`: verifies `transfer_ledger.json` completeness & section-level numeric arrival.
  - `--write-audit-hashes`: records SHA-256 of every staged file in `<run_dir>/assembled_audit.sha256.json`
    (call right after final Phase 3 assembly/renumbering, before Phase 4 `integrity-auditor`).
  - `--apply-staged`: applies the ALREADY-STAGED & AUDITED files in `<run_dir>/assembled/`
    WITHOUT re-assembling from `sections/` (preserving Phase 3 `renumber_manuscript.py` edits!).
    Verifies both `assembled_audit.sha256.json` AND live target `baseline_sha256` (aborting on
    external edits), writes a persistent SHA-256-verified pre-apply backup snapshot (default:
    `~/.paper_architect_backups/`, configurable via `--backup-dir` or `PAPER_ARCHITECT_BACKUP_DIR`,
    opt-out via `--no-backup`) BEFORE modifying any live file, preserves file permissions, and
    rolls back on partial failure.
  - `--restore-backup <backup_dir>`: standalone rollback (no `--run-dir` required) that verifies
    backup SHA-256 integrity, refuses to clobber post-apply manual edits without `--force`, and
    atomically restores overwritten files (leaving newly created files intact unless `--remove-created`).
  - `--export-staged <dir>`: exports already-staged `assembled/` files without re-assembling,
    disambiguating any duplicate basenames across sources.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import difflib
import html
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import zipfile
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import _pa_shared as ps

AUDIT_HASH_FILENAME = "assembled_audit.sha256.json"
BACKUP_MANIFEST_FILENAME = "backup_manifest.json"
BLOCK_START_RE = re.compile(
    rb"^(?:#{1,6}\s+|(?:\*{1,3}|_{1,3})?(?:Extended\s+Data\s+|ED\s+|Supplementary\s+|Supporting\s+)?(?:Fig(?:ure)?\.?|Table|Note)\s+S?\d+|!\[|[-*+]\s+|\d+\.\s+|---|\||>|\{\{)",
    re.IGNORECASE,
)


def _detect_eol(chunks: list[bytes]) -> bytes:
    for c in chunks:
        if b"\r\n" in c:
            return b"\r\n"
        if b"\n" in c:
            return b"\n"
    return b"\n"


def _join_sections_clean(chunks: list[bytes], eol: bytes) -> bytes:
    """Concatenate non-empty chunks ensuring clean blank-line Markdown boundaries and single leading UTF-8 BOM."""
    out: list[bytes] = []
    has_bom = False
    for chunk in chunks:
        if not chunk:
            continue
        if chunk.startswith(b"\xef\xbb\xbf"):
            has_bom = True
            chunk = chunk[3:]
            if not chunk:
                continue
        if out:
            prev = out[-1]
            # Count trailing line breaks in prev (handling mixed CRLF/LF cleanly)
            prev_nl = 0
            p_check = prev
            while p_check.endswith(b"\r\n") or p_check.endswith(b"\n"):
                prev_nl += 1
                p_check = p_check[:-2] if p_check.endswith(b"\r\n") else p_check[:-1]
            # Count leading line breaks in chunk (handling mixed CRLF/LF cleanly)
            lead_nl = 0
            c_check = chunk
            while c_check.startswith(b"\r\n") or c_check.startswith(b"\n"):
                lead_nl += 1
                c_check = c_check[2:] if c_check.startswith(b"\r\n") else c_check[1:]

            total_nl = prev_nl + lead_nl
            needs_blank = bool(BLOCK_START_RE.match(c_check.lstrip(b" \t")))
            required_nl = 2 if needs_blank else 1
            if total_nl < required_nl:
                out.append(eol * (required_nl - total_nl))
        out.append(chunk)
    joined = b"".join(out)
    return (b"\xef\xbb\xbf" + joined) if has_bom else joined


def _reject_audit_only(manifest: dict, action: str) -> tuple[bool, list[str]] | None:
    """Refuse staging/assembly/export/hash/apply operations in read-only 'audit-only' mode."""
    if manifest.get("run_mode", "architecture") == "audit-only":
        return False, [
            f"ABORT: {action} is forbidden in 'audit-only' mode (read-only diagnostic run; no staged/ or assembled/ files exist). "
            f"Re-initialize with `split_manuscript.py --mode surgical` (or `--mode architecture`) to edit files."
        ]
    return None


def _staged_rel_path(src: dict) -> str | None:
    return src.get("staged_file") or src.get("assembled_file")


def _passport_renumbered(run_dir: Path) -> bool:
    pp_p = run_dir / "passport.json"
    if not pp_p.is_file():
        return False
    try:
        return bool(ps.load_json(pp_p).get("renumbered"))
    except Exception:
        return False


def _run_scope_check(run_dir: Path) -> tuple[bool, dict, list[str]]:
    import defect_register as dr
    return dr.check_scope(run_dir, allow_unregistered_renumber=_passport_renumbered(run_dir))


def assemble_and_verify(
    run_dir: Path,
    verify_roundtrip: bool = False,
    check_ledger: bool = False,
    check_scope: bool = False,
) -> tuple[bool, list[str]]:
    manifest_path = run_dir / "manifest.json"
    if not manifest_path.is_file():
        return False, [f"ERROR: manifest.json not found in {run_dir}"]

    manifest = ps.load_json(manifest_path)
    rejected = _reject_audit_only(manifest, "assemble_manuscript.py")
    if rejected is not None:
        return rejected

    run_mode = manifest.get("run_mode", "architecture")
    msgs: list[str] = []
    all_ok = True

    if run_mode == "surgical":
        draft_staged_path: Path | None = None
        for src in manifest["sources"]:
            src_id = src["id"]
            st_rel = _staged_rel_path(src)
            if not st_rel:
                return False, [f"ERROR: source '{src_id}' missing staged_file in manifest.json"]
            st_path = run_dir / st_rel
            if not st_path.is_file():
                return False, [f"ERROR: staged file missing for {src_id}: {st_path}"]
            st_bytes = st_path.read_bytes()
            st_sha = ps.sha256_bytes(st_bytes)
            if src.get("kind") == "draft":
                draft_staged_path = st_path

            if verify_roundtrip:
                expected_sha = src.get("baseline_sha256")
                if src.get("is_new"):
                    msgs.append(f"ROUNDTRIP SKIP [{src_id}]: new file {src['basename']}")
                elif st_sha == expected_sha:
                    msgs.append(f"ROUNDTRIP OK [{src_id}]: {src['basename']} (sha256={st_sha[:12]}...)")
                else:
                    all_ok = False
                    msgs.append(
                        f"ROUNDTRIP FAIL [{src_id}]: {src['basename']} "
                        f"(expected {str(expected_sha)[:12]}..., got {st_sha[:12]}...)"
                    )
            else:
                msgs.append(f"STAGED [{src_id}]: {st_path} ({len(st_bytes):,} bytes)")

        if not verify_roundtrip:
            try:
                import split_manuscript as sm
                ctx_dir = run_dir / "context"
                ctx_dir.mkdir(parents=True, exist_ok=True)
                if draft_staged_path is not None:
                    cur_ro = sm.extract_reverse_outline_from_file(draft_staged_path)
                    ps.atomic_write_bytes(ctx_dir / "reverse_outline_assembled.md", cur_ro.encode("utf-8"))
                    base_ro_p = ctx_dir / "reverse_outline_baseline.md"
                    if base_ro_p.is_file():
                        base_ro = ps.read_utf8_exact(base_ro_p)
                        diff_lines = list(
                            difflib.unified_diff(
                                base_ro.splitlines(keepends=True),
                                cur_ro.splitlines(keepends=True),
                                fromfile="reverse_outline_baseline.md",
                                tofile="reverse_outline_assembled.md",
                                n=2,
                            )
                        )
                        diff_md = (
                            "# Reverse Outline Diff (Baseline -> Staged)\n\n"
                            + ("_No paragraph-opening changes detected._\n" if not diff_lines else "```diff\n" + "".join(diff_lines) + "```\n")
                        )
                        ps.atomic_write_bytes(ctx_dir / "reverse_outline_diff.md", diff_md.encode("utf-8"))
            except Exception as exc:
                msgs.append(f"WARNING: failed to refresh reverse outline diff: {exc}")

            try:
                p3_path = write_phase3_word_diff(run_dir, manifest)
                if p3_path is not None:
                    msgs.append(f"PHASE3 WORD DIFF WRITTEN: {p3_path}")
            except Exception as exc:
                msgs.append(f"WARNING: failed to emit context/phase3_word_diff.md: {exc}")

        if check_ledger:
            if (run_dir / "transfer_ledger.json").is_file():
                import transfer_ledger as tl
                l_ok, l_msgs = tl.verify_ledger(run_dir, use_assembled=True)
                msgs.extend(l_msgs)
                if not l_ok:
                    all_ok = False
            else:
                msgs.append("NOTE: transfer_ledger.json not present in surgical mode (skipped).")

        if check_scope:
            s_ok, _s_rep, s_msgs = _run_scope_check(run_dir)
            msgs.extend(s_msgs)
            if not s_ok:
                all_ok = False

        return all_ok, msgs

    asm_dir = run_dir / "assembled"
    asm_dir.mkdir(parents=True, exist_ok=True)

    known_src_ids = {s["id"] for s in manifest["sources"]}
    sections_by_src: dict[str, list[dict]] = {}
    for sec in manifest["sections"]:
        sid = sec.get("source_id")
        if sid not in known_src_ids:
            return False, [f"ERROR: section '{sec.get('id')}' references unknown source_id '{sid}'."]
        sections_by_src.setdefault(sid, []).append(sec)

    for src in manifest["sources"]:
        src_id = src["id"]
        secs = sections_by_src.get(src_id, [])
        raw_chunks: list[bytes] = []
        for sec in secs:
            sec_path = run_dir / sec["file"]
            if not sec_path.is_file():
                return False, [f"ERROR: missing section file for {sec['id']}: {sec_path}"]
            raw_chunks.append(sec_path.read_bytes())

        if verify_roundtrip:
            assembled_bytes = b"".join(raw_chunks)
        else:
            eol = _detect_eol(raw_chunks)
            assembled_bytes = _join_sections_clean(raw_chunks, eol)

        asm_path = run_dir / src["assembled_file"]
        ps.atomic_write_bytes(asm_path, assembled_bytes)
        asm_sha = ps.sha256_bytes(assembled_bytes)

        if verify_roundtrip:
            expected_sha = src.get("baseline_sha256")
            if src.get("is_new"):
                msgs.append(f"ROUNDTRIP SKIP [{src_id}]: new file {src['basename']}")
            elif asm_sha == expected_sha:
                msgs.append(f"ROUNDTRIP OK [{src_id}]: {src['basename']} (sha256={asm_sha[:12]}...)")
            else:
                all_ok = False
                msgs.append(
                    f"ROUNDTRIP FAIL [{src_id}]: {src['basename']} "
                    f"(expected {str(expected_sha)[:12]}..., got {asm_sha[:12]}...)"
                )
        else:
            msgs.append(f"ASSEMBLED [{src_id}]: {asm_path} ({len(assembled_bytes):,} bytes)")

    if not verify_roundtrip:
        # Refresh assembled reverse outline and Before vs After reverse-outline diff for chief-editor
        try:
            import split_manuscript as sm
            ctx_dir = run_dir / "context"
            ctx_dir.mkdir(parents=True, exist_ok=True)
            cur_ro = _annotate_reverse_outline(
                sm.extract_reverse_outline(manifest["sections"], run_dir),
                manifest["sections"],
            )
            ps.atomic_write_bytes(ctx_dir / "reverse_outline_assembled.md", cur_ro.encode("utf-8"))
            base_ro_p = ctx_dir / "reverse_outline_baseline.md"
            if base_ro_p.is_file():
                base_ro = ps.read_utf8_exact(base_ro_p)
                diff_lines = list(
                    difflib.unified_diff(
                        base_ro.splitlines(keepends=True),
                        cur_ro.splitlines(keepends=True),
                        fromfile="reverse_outline_baseline.md",
                        tofile="reverse_outline_assembled.md",
                        n=2,
                    )
                )
                lineage_note = _format_reverse_outline_lineage_note(manifest["sections"])
                diff_md = (
                    "# Reverse Outline Diff (Baseline -> Assembled)\n\n"
                    + (f"{lineage_note}\n\n" if lineage_note else "")
                    + ("_No paragraph-opening changes detected._\n" if not diff_lines else "```diff\n" + "".join(diff_lines) + "```\n")
                )
                ps.atomic_write_bytes(ctx_dir / "reverse_outline_diff.md", diff_md.encode("utf-8"))
        except Exception as exc:
            msgs.append(f"WARNING: failed to refresh reverse outline diff: {exc}")

        # Auto-emit compact sentence-cropped Phase 3 word diff for chief-editor semantic audit
        try:
            p3_path = write_phase3_word_diff(run_dir, manifest)
            if p3_path is not None:
                msgs.append(f"PHASE3 WORD DIFF WRITTEN: {p3_path}")
        except Exception as exc:
            msgs.append(f"WARNING: failed to emit context/phase3_word_diff.md: {exc}")

    if check_ledger:
        import transfer_ledger as tl
        l_ok, l_msgs = tl.verify_ledger(run_dir, use_assembled=True)
        msgs.extend(l_msgs)
        if not l_ok:
            all_ok = False

    if check_scope:
        s_ok, _s_rep, s_msgs = _run_scope_check(run_dir)
        msgs.extend(s_msgs)
        if not s_ok:
            all_ok = False

    return all_ok, msgs


_WORD_EDIT_RE = re.compile(r"(?:\[-.*?-]|\{\+.*?\+\})")


def _window_long_diff_line(line: str, max_len: int = 1000, pad: int = 120) -> str:
    """For >1,000-char single-line word-diff dumps, show merged ±120-char windows around actual edits."""
    if len(line) <= max_len:
        return line
    spans = [(max(0, m.start() - pad), min(len(line), m.end() + pad)) for m in _WORD_EDIT_RE.finditer(line)]
    if not spans:
        tag = "total" if line.startswith(("+", "-")) else "unchanged"
        return line[:400] + f" ... ({len(line):,} chars {tag})"
    merged: list[tuple[int, int]] = [spans[0]]
    for st, en in spans[1:]:
        if st <= merged[-1][1] + 20:
            merged[-1] = (merged[-1][0], max(merged[-1][1], en))
        else:
            merged.append((st, en))
    parts: list[str] = []
    for st, en in merged:
        prefix = "..." if st > 0 else ""
        suffix = "..." if en < len(line) else ""
        parts.append(f"{prefix}{line[st:en]}{suffix}")
    return "  [...]  ".join(parts)


def _clean_word_diff(raw_diff: str, old_label: str, new_label: str) -> str:
    """Scrub absolute paths from diff headers (before first `@@` hunk) and window >1,000-char single-line dumps."""
    out_lines: list[str] = []
    in_hunk = False
    for ln in raw_diff.splitlines():
        if not in_hunk:
            if ln.startswith("diff --git ") or ln.startswith("index "):
                continue
            if ln.startswith("--- "):
                out_lines.append(f"--- {old_label}")
                continue
            if ln.startswith("+++ "):
                out_lines.append(f"+++ {new_label}")
                continue
            if ln.startswith("@@ "):
                in_hunk = True
        out_lines.append(_window_long_diff_line(ln))
    return "\n".join(out_lines)


def _python_word_diff_core(
    old_text: str,
    new_text: str,
    old_label: str,
    new_label: str,
    crop: bool,
) -> str:
    """Shared pure-Python difflib word-diff renderer (`crop=True` for compact sentence windows, `crop=False` for full lines)."""
    if old_text == new_text:
        return ""
    old_lines = old_text.splitlines()
    new_lines = new_text.splitlines()
    sm_l = difflib.SequenceMatcher(None, old_lines, new_lines, autojunk=False)
    out: list[str] = [f"--- {old_label}", f"+++ {new_label}"]
    for tag, i1, i2, j1, j2 in sm_l.get_opcodes():
        if tag == "equal":
            continue
        hunk_hdr = f"@@ -{i1 + 1},{i2 - i1} +{j1 + 1},{j2 - j1} @@"
        hunk_body: list[str] = []
        if tag == "delete":
            for ln in old_lines[i1:i2]:
                if ln:
                    seg = f"[-{ln}-]"
                    hunk_body.append(_crop_line_to_spans(seg, [(0, len(seg))]) if crop else seg)
                elif not crop:
                    hunk_body.append("")
        elif tag == "insert":
            for ln in new_lines[j1:j2]:
                if ln:
                    seg = f"{{+{ln}+}}"
                    hunk_body.append(_crop_line_to_spans(seg, [(0, len(seg))]) if crop else seg)
                elif not crop:
                    hunk_body.append("")
        else:
            a_toks = re.findall(r"\S+|\s+", "\n".join(old_lines[i1:i2]))
            b_toks = re.findall(r"\S+|\s+", "\n".join(new_lines[j1:j2]))
            sm_w = difflib.SequenceMatcher(None, a_toks, b_toks, autojunk=False)
            cur_parts: list[str] = []
            cur_len = 0
            cur_spans: list[tuple[int, int]] = []

            def _flush_line() -> None:
                nonlocal cur_parts, cur_len, cur_spans
                if cur_spans or (not crop and cur_parts):
                    full = "".join(cur_parts)
                    hunk_body.append(_crop_line_to_spans(full, cur_spans) if crop else full)
                cur_parts, cur_len, cur_spans = [], 0, []

            def _emit_seg(seg: str, kind: str) -> None:
                nonlocal cur_parts, cur_len, cur_spans
                for idx_p, part in enumerate(seg.split("\n")):
                    if idx_p > 0:
                        _flush_line()
                    if part:
                        if kind == "delete" and part.strip():
                            tok = f"[-{part}-]"
                            cur_spans.append((cur_len, cur_len + len(tok)))
                        elif kind == "insert" and part.strip():
                            tok = f"{{+{part}+}}"
                            cur_spans.append((cur_len, cur_len + len(tok)))
                        else:
                            tok = part
                        cur_parts.append(tok)
                        cur_len += len(tok)

            for wt, ai1, ai2, bi1, bi2 in sm_w.get_opcodes():
                if wt == "equal":
                    _emit_seg("".join(a_toks[ai1:ai2]), "equal")
                elif wt == "delete":
                    _emit_seg("".join(a_toks[ai1:ai2]), "delete")
                elif wt == "insert":
                    _emit_seg("".join(b_toks[bi1:bi2]), "insert")
                else:
                    del_s = "".join(a_toks[ai1:ai2])
                    ins_s = "".join(b_toks[bi1:bi2])
                    if del_s.strip():
                        _emit_seg(del_s, "delete")
                    if ins_s.strip():
                        _emit_seg(ins_s, "insert")
                    elif not del_s.strip():
                        _emit_seg(ins_s, "equal")
            _flush_line()
        out.append(hunk_hdr)
        if hunk_body:
            out.extend(hunk_body)
        elif crop:
            out.append("# (whitespace / line-break change only)")
    return "\n".join(out)


def _python_word_diff(old_text: str, new_text: str, old_label: str, new_label: str) -> str:
    """Pure-Python difflib word-level fallback emitting git `--word-diff=plain` (`[-...-]` / `{+...+}`) format."""
    return _python_word_diff_core(old_text, new_text, old_label, new_label, crop=False)


def _crop_line_to_spans(line: str, edit_spans: list[tuple[int, int]], max_pad: int = 220) -> str:
    """Crop a single-line word-diff paragraph down to the sentences enclosing explicit edit `(start, end)` spans."""
    if not edit_spans:
        return _window_long_diff_line(line)
    n = len(line)
    spans: list[tuple[int, int]] = []
    for e_st, e_en in edit_spans:
        left_lim = max(0, e_st - max_pad)
        left_seg = line[left_lim:e_st]
        sent_starts = [b.end() for b in re.finditer(r"[.!?]\s+", left_seg)]
        st = (left_lim + sent_starts[-1]) if sent_starts else left_lim
        if st > 0 and st == left_lim and not line[st - 1].isspace():
            sp = line.find(" ", st, e_st)
            if sp != -1:
                st = sp + 1

        right_lim = min(n, e_en + max_pad)
        right_seg = line[e_en:right_lim]
        sent_end = re.search(r"[.!?](?:\s+|$)", right_seg)
        en = (e_en + sent_end.end()) if sent_end else right_lim
        if en < n and en == right_lim and not line[en].isspace():
            sp = line.rfind(" ", e_en, en)
            if sp != -1:
                en = sp
        spans.append((st, en))

    merged: list[tuple[int, int]] = [spans[0]]
    for st, en in spans[1:]:
        if st <= merged[-1][1] + 30:
            merged[-1] = (merged[-1][0], max(merged[-1][1], en))
        else:
            merged.append((st, en))

    parts: list[str] = []
    for st, en in merged:
        chunk = line[st:en].strip()
        if not chunk:
            continue
        pref = "..." if st > 0 else ""
        suf = "..." if en < n else ""
        parts.append(f"{pref}{chunk}{suf}")
    return "  [...]  ".join(parts) if parts else _window_long_diff_line(line)


def _render_porcelain_word_diff(raw_porcelain: str, old_label: str, new_label: str) -> str:
    """
    Convert `git diff --word-diff=porcelain` output into compact sentence-cropped `[-...-]` / `{+...+}`
    lines using exact token spans (immune to literal prose `[-0.12, 0.02]` or `{+` brackets).
    """
    out_lines: list[str] = []
    in_hunk = False
    hunk_hdr: str | None = None
    hunk_body: list[str] = []
    cur_parts: list[str] = []
    cur_len = 0
    cur_spans: list[tuple[int, int]] = []

    def flush_cur() -> None:
        nonlocal cur_parts, cur_len, cur_spans
        if cur_spans:
            hunk_body.append(_crop_line_to_spans("".join(cur_parts), cur_spans))
        cur_parts = []
        cur_len = 0
        cur_spans = []

    def flush_hunk() -> None:
        nonlocal hunk_hdr, hunk_body
        flush_cur()
        if hunk_hdr is not None:
            out_lines.append(hunk_hdr)
            if hunk_body:
                out_lines.extend(hunk_body)
            else:
                out_lines.append("# (whitespace / line-break change only)")
        hunk_hdr = None
        hunk_body = []

    for ln in raw_porcelain.splitlines():
        if not in_hunk:
            if ln.startswith("diff --git ") or ln.startswith("index "):
                continue
            if ln.startswith("--- "):
                out_lines.append(f"--- {old_label}")
                continue
            if ln.startswith("+++ "):
                out_lines.append(f"+++ {new_label}")
                continue
            if ln.startswith("@@ "):
                in_hunk = True
                hunk_hdr = ln
                continue
            continue
        if ln.startswith("@@ "):
            flush_hunk()
            hunk_hdr = ln
            continue
        if ln == "~":
            flush_cur()
            continue
        if ln.startswith(" "):
            seg = ln[1:]
            cur_parts.append(seg)
            cur_len += len(seg)
        elif ln.startswith("-"):
            seg = f"[-{ln[1:]}-]"
            cur_spans.append((cur_len, cur_len + len(seg)))
            cur_parts.append(seg)
            cur_len += len(seg)
        elif ln.startswith("+"):
            seg = f"{{+{ln[1:]}+}}"
            cur_spans.append((cur_len, cur_len + len(seg)))
            cur_parts.append(seg)
            cur_len += len(seg)
    flush_hunk()
    return "\n".join(out_lines)


def _compact_word_diff(old_path: Path, new_path: Path, old_label: str, new_label: str) -> str:
    """Produce a compact sentence-cropped word diff (zero unchanged boilerplate lines; git porcelain with difflib fallback)."""
    if shutil.which("git"):
        cp = subprocess.run(
            [
                "git", "diff", "--no-index", "--no-ext-diff", "--color=never",
                "-U0", "--word-diff=porcelain", "--", str(old_path), str(new_path),
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
        )
        if cp.returncode in (0, 1):
            return _render_porcelain_word_diff(cp.stdout, old_label, new_label) if cp.stdout else ""

    old_t = ps.read_utf8_exact(old_path, errors="replace") if old_path.is_file() else ""
    new_t = ps.read_utf8_exact(new_path, errors="replace") if new_path.is_file() else ""
    return _python_word_diff_core(old_t, new_t, old_label, new_label, crop=True)


def _section_lineage_tags(sec: dict) -> str:
    """Return formatted structural lineage tags (`(merged from: ...)`, `(split from: ...)`) for headers."""
    tags: list[str] = []
    merged_from = sec.get("merged_from")
    if isinstance(merged_from, list) and merged_from:
        tags.append(f"(merged from: {', '.join(str(x) for x in merged_from)})")
    split_from = sec.get("split_from")
    if isinstance(split_from, str) and split_from:
        tags.append(f"(split from: {split_from})")
    return (" " + " ".join(tags)) if tags else ""


def _annotate_reverse_outline(ro_text: str, sections: list[dict]) -> str:
    """Annotate section header lines in `reverse_outline_assembled.md` with `(merged from: ...)` / `(split from: ...)`."""
    tags_by_id: dict[str, str] = {}
    for sec in sections:
        tag = _section_lineage_tags(sec)
        if tag:
            tags_by_id[sec["id"]] = tag
    if not tags_by_id:
        return ro_text
    out_lines: list[str] = []
    for ln in ro_text.splitlines(keepends=True):
        m = re.match(r"^(## `([^`]+)` — [^\r\n]+?)(\r?\n?)$", ln)
        if m and m.group(2) in tags_by_id:
            tag = tags_by_id[m.group(2)]
            if tag.strip() not in m.group(1):
                out_lines.append(f"{m.group(1)}{tag}{m.group(3)}")
                continue
        out_lines.append(ln)
    return "".join(out_lines)


def _format_reverse_outline_lineage_note(sections: list[dict]) -> str:
    """Build a compact structural-lineage summary line for `reverse_outline_diff.md` when merges/splits occurred."""
    entries: list[str] = []
    for sec in sections:
        tag = _section_lineage_tags(sec).strip()
        if tag:
            entries.append(f"`{sec['id']}` {tag}")
    if not entries:
        return ""
    return f"_Structural lineage: {'; '.join(entries)}._"


def _resolve_merged_baseline_paths(run_dir: Path, sec: dict) -> list[Path]:
    """Resolve ordered existing baseline section files for a merged section (`baseline_section_file` + `merged_from_files`)."""
    merged_from = sec.get("merged_from") or []
    merged_files_raw = sec.get("merged_from_files")
    if not merged_from and not merged_files_raw:
        return []

    raw_rels: list[str] = []
    own_b = sec.get("baseline_section_file")
    if isinstance(own_b, str) and own_b:
        raw_rels.append(own_b)

    if isinstance(merged_files_raw, list):
        for rel in merged_files_raw:
            if isinstance(rel, str) and rel:
                raw_rels.append(rel)

    paths: list[Path] = []
    seen_paths: set[Path] = set()
    for rel in raw_rels:
        cand = (run_dir / rel).resolve()
        if not cand.is_file():
            alt = (run_dir / "baseline_sections" / Path(rel).name).resolve()
            if alt.is_file():
                cand = alt
            else:
                continue
        if cand not in seen_paths:
            seen_paths.add(cand)
            paths.append(cand)
    return paths


def _collect_composite_baseline_bytes(run_dir: Path, sec: dict) -> bytes | None:
    """
    When `sec` carries `merged_from` / `merged_from_files`, concatenate `baseline_sections/<dst>` +
    each `baseline_sections/<src>` cleanly into a virtual composite baseline for surgical diffing.
    Returns None if `sec` is not merged or has no existing baseline files.
    """
    paths = _resolve_merged_baseline_paths(run_dir, sec)
    if not paths:
        return None
    chunks = [p.read_bytes() for p in paths]
    if len(chunks) == 1:
        return chunks[0]
    return _join_sections_clean(chunks, _detect_eol(chunks))


def _compact_word_diff_bytes(old_bytes: bytes, new_path: Path, old_label: str, new_label: str) -> str:
    """Run `_compact_word_diff` against in-memory composite baseline bytes without leaking temp paths."""
    with tempfile.TemporaryDirectory(prefix="pa_vbase_") as tmpdir:
        tmp_old = Path(tmpdir) / "virtual_baseline.md"
        tmp_old.write_bytes(old_bytes)
        return _compact_word_diff(tmp_old, new_path, old_label, new_label)


def _word_or_unified_diff_bytes(old_bytes: bytes, new_path: Path, old_label: str, new_label: str) -> str:
    """Run `_word_or_unified_diff` against in-memory composite baseline bytes without leaking temp paths."""
    with tempfile.TemporaryDirectory(prefix="pa_vbase_") as tmpdir:
        tmp_old = Path(tmpdir) / "virtual_baseline.md"
        tmp_old.write_bytes(old_bytes)
        return _word_or_unified_diff(tmp_old, new_path, old_label, new_label)


def _can_section_diff_source(run_dir: Path, src: dict, src_secs: list[dict], new_bytes: bytes) -> bool:
    """Return True when section files exist and re-join cleanly to match staged assembled bytes."""
    if not src_secs or src.get("is_new"):
        return False
    chunks: list[bytes] = []
    for s in src_secs:
        sp = run_dir / s["file"]
        if not sp.is_file():
            return False
        chunks.append(sp.read_bytes())
    return _join_sections_clean(chunks, _detect_eol(chunks)) == new_bytes


def _iter_source_diff_entries(
    run_dir: Path,
    src: dict,
    src_secs: list[dict],
    target_prefix: str,
    diff_file_fn,
    diff_bytes_fn,
    preview_cap: int | None = None,
) -> tuple[bool, list[str], list[str], list[tuple[str, dict | None, str]]]:
    """
    Shared per-section diff generator for `write_phase3_word_diff` and `write_revision_diff`.
    Returns `(reordered, base_order, cur_order, entries)` where each entry is `(kind, sec_or_None, diff_text)`
    with `kind` in `("order", "modified", "new", "unchanged")`.
    """
    orig_existing = [s for s in src_secs if not s.get("is_new") and s.get("start_line", 0) > 0]
    base_order = [s["id"] for s in sorted(orig_existing, key=lambda x: x["start_line"])]
    cur_order = [s["id"] for s in orig_existing]
    reordered = base_order != cur_order
    entries: list[tuple[str, dict | None, str]] = []
    if reordered:
        ord_lbl = "order" if target_prefix == "assembled" else "section order"
        entries.append((
            "order",
            None,
            f"--- baseline/{src['basename']} ({ord_lbl})\n"
            f"+++ {target_prefix}/{src['basename']} ({ord_lbl})\n"
            f"-order: {', '.join(base_order)}\n+order: {', '.join(cur_order)}",
        ))

    for s in src_secs:
        sp = run_dir / s["file"]
        b_rel = s.get("baseline_section_file")
        bp = (run_dir / b_rel) if b_rel else None
        lineage_tag = _section_lineage_tags(s)
        merged_from = s.get("merged_from") or []
        split_from = s.get("split_from")
        comp_bytes = _collect_composite_baseline_bytes(run_dir, s) if (merged_from or s.get("merged_from_files")) else None

        if comp_bytes is not None:
            cur_bytes = sp.read_bytes()
            merged_lbl = f"baseline/{s['id']}+{'+'.join(str(x) for x in merged_from)}" if merged_from else f"baseline/{s['id']}"
            if comp_bytes.rstrip(b"\r\n") == cur_bytes.rstrip(b"\r\n"):
                entries.append((
                    "modified",
                    s,
                    f"--- {merged_lbl}\n+++ {target_prefix}/{s['id']}{lineage_tag}\n# Merged verbatim (no textual delta)",
                ))
            else:
                to_lbl = f"{target_prefix}/{s['id']}" if target_prefix == "assembled" else f"{target_prefix}/{s['id']}{lineage_tag}"
                d_txt = diff_bytes_fn(comp_bytes, sp, merged_lbl, to_lbl)
                entries.append(("modified", s, d_txt.rstrip()))
        elif s.get("is_new") or bp is None or not bp.is_file():
            body_lines = ps.read_utf8_exact(sp, errors="replace").splitlines()
            if preview_cap is not None:
                shown_lines = body_lines[:preview_cap]
                tail_note = [f"... (+{len(body_lines) - preview_cap} more lines)"] if len(body_lines) > preview_cap else []
            else:
                shown_lines = body_lines
                tail_note = []
            if split_from:
                from_hdr = f"--- baseline/{split_from} (split)"
                to_hdr = f"+++ {target_prefix}/{s['id']}{lineage_tag}"
            else:
                from_hdr = "--- /dev/null"
                to_hdr = f"+++ {target_prefix}/{s['id']} (NEW){lineage_tag}"
            diff_txt = f"{from_hdr}\n{to_hdr}\n" + "\n".join([*(f"+{ln}" for ln in shown_lines), *tail_note])
            entries.append(("new", s, diff_txt))
        elif bp.read_bytes() == sp.read_bytes():
            entries.append(("unchanged", s, ""))
        else:
            to_lbl = f"{target_prefix}/{s['id']}" if target_prefix == "assembled" else f"{target_prefix}/{s['id']}{lineage_tag}"
            d_txt = diff_file_fn(bp, sp, f"baseline/{s['id']}", to_lbl)
            entries.append(("modified", s, d_txt.rstrip()))
    return reordered, base_order, cur_order, entries


def write_phase3_word_diff(run_dir: Path, manifest: dict | None = None) -> Path | None:
    """
    Auto-emit `<run_dir>/context/phase3_word_diff.md` with compact sentence-cropped,
    section-by-section baseline -> draft word diffs for `chief-editor` semantic audit before sign-off.
    Returns the written path, or None if no baseline directory exists yet.
    """
    if manifest is None:
        manifest_p = run_dir / "manifest.json"
        if not manifest_p.is_file():
            return None
        manifest = ps.load_json(manifest_p)
    base_dir = run_dir / "baseline"
    base_sec_dir = run_dir / "baseline_sections"
    if not base_dir.is_dir() and not base_sec_dir.is_dir():
        return None

    ctx_dir = run_dir / "context"
    ctx_dir.mkdir(parents=True, exist_ok=True)
    dest = ctx_dir / "phase3_word_diff.md"

    secs_by_src: dict[str, list[dict]] = {}
    for sec in manifest.get("sections", []):
        secs_by_src.setdefault(sec.get("source_id", ""), []).append(sec)

    is_surgical = manifest.get("run_mode", "architecture") == "surgical"
    target_dir_lbl = "staged" if is_surgical else "assembled"
    unit_lbl = "file(s)" if is_surgical else "section(s)"

    blocks: list[tuple[str, str]] = []
    modified_secs = 0
    unchanged_secs = 0
    new_secs = 0

    for src in manifest.get("sources", []):
        src_id = src["id"]
        st_rel = _staged_rel_path(src)
        if not st_rel:
            continue
        asm_p = run_dir / st_rel
        base_p = run_dir / src["baseline_file"]
        if not asm_p.is_file():
            continue
        old_bytes = base_p.read_bytes() if base_p.is_file() else b""
        new_bytes = asm_p.read_bytes()
        src_secs = secs_by_src.get(src_id, [])

        if (not is_surgical) and base_sec_dir.is_dir() and _can_section_diff_source(run_dir, src, src_secs, new_bytes):
            _, _, _, entries = _iter_source_diff_entries(
                run_dir, src, src_secs, "assembled",
                _compact_word_diff, _compact_word_diff_bytes, preview_cap=30,
            )
            for kind, s, diff_txt in entries:
                if kind == "order":
                    blocks.append((f"`{src_id}` — Section Order Changed (`{src['basename']}`)", diff_txt))
                elif kind == "unchanged":
                    unchanged_secs += 1
                elif kind == "new" and s is not None:
                    new_secs += 1
                    blocks.append((
                        f"`{s['id']}` — {s.get('heading', s['id'])} (`{src_id}`, NEW){_section_lineage_tags(s)}",
                        diff_txt,
                    ))
                elif kind == "modified" and s is not None:
                    modified_secs += 1
                    if diff_txt.strip():
                        blocks.append((
                            f"`{s['id']}` — {s.get('heading', s['id'])} (`{src_id}`, {s.get('role', '')}){_section_lineage_tags(s)}",
                            diff_txt,
                        ))
        else:
            if old_bytes == new_bytes:
                unchanged_secs += max(1, len(src_secs))
                continue
            if src.get("is_new") or not base_p.is_file() or not old_bytes:
                new_secs += max(1, len(src_secs))
                body_lines = new_bytes.decode("utf-8", errors="replace").splitlines()
                preview_lines = body_lines[:30]
                tail_note = [f"... (+{len(body_lines) - 30} more lines)"] if len(body_lines) > 30 else []
                diff_txt = f"--- /dev/null\n+++ {target_dir_lbl}/{src['basename']} (NEW)\n" + "\n".join(
                    [*(f"+{ln}" for ln in preview_lines), *tail_note]
                )
                blocks.append((f"`{src_id}` — `{src['basename']}` (NEW)", diff_txt))
            else:
                modified_secs += 1
                d_txt = _compact_word_diff(base_p, asm_p, f"baseline/{src['basename']}", f"{target_dir_lbl}/{src['basename']}")
                if d_txt.strip():
                    blocks.append((f"`{src_id}` — `{src['basename']}`", d_txt.rstrip()))

    hdr_target = "Staged" if is_surgical else "Assembled"
    md_lines: list[str] = [
        f"# Phase 3 Word-Level Diff (Baseline -> {hdr_target})",
        "",
        "_Auto-generated compact sentence-cropped word diff for semantic-preservation audit before sign-off._",
        f"_Summary: {modified_secs} modified {unit_lbl}, {new_secs} new {unit_lbl}, {unchanged_secs} unchanged {unit_lbl} omitted._",
        "",
    ]
    if not blocks:
        md_lines.append(f"_No textual differences detected between baseline and {target_dir_lbl} outputs._")
    else:
        for title, body in blocks:
            md_lines.extend([f"## {title}", "", "````diff", body.rstrip(), "````", ""])

    ps.atomic_write_bytes(dest, ("\n".join(md_lines).rstrip() + "\n").encode("utf-8"))
    return dest


def _word_or_unified_diff(old_path: Path, new_path: Path, old_label: str | None = None, new_label: str | None = None) -> str:
    """Produce a clean, path-scrubbed, windowed word-diff via `git diff --no-index` (fallback: difflib)."""
    olbl = old_label or f"baseline/{old_path.name}"
    nlbl = new_label or f"final/{new_path.name}"
    if shutil.which("git"):
        cp = subprocess.run(
            [
                "git", "diff", "--no-index", "--no-ext-diff", "--color=never",
                "-U2", "--word-diff=plain", "--", str(old_path), str(new_path),
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
        )
        if cp.returncode in (0, 1):
            return _clean_word_diff(cp.stdout, olbl, nlbl)
    old_lines = ps.read_utf8_exact(old_path, errors="replace").splitlines(keepends=True) if old_path.is_file() else []
    new_lines = ps.read_utf8_exact(new_path, errors="replace").splitlines(keepends=True) if new_path.is_file() else []
    raw_u = "".join(difflib.unified_diff(old_lines, new_lines, fromfile=olbl, tofile=nlbl, n=2))
    return _clean_word_diff(raw_u, olbl, nlbl)


def write_revision_diff(run_dir: Path, out_path: Path | None = None) -> tuple[bool, list[str]]:
    """Emit a coauthor-friendly REVISION_DIFF.md with section-scoped windowed word diffs, Defect Register & untouched-block stats, Reverse Outline diff, and Companion Sync Check."""
    manifest_p = run_dir / "manifest.json"
    if not manifest_p.is_file():
        return False, [f"ERROR: manifest.json not found in {run_dir}"]
    manifest = ps.load_json(manifest_p)
    rejected = _reject_audit_only(manifest, "--write-revision-diff")
    if rejected is not None:
        return rejected

    run_mode = manifest.get("run_mode", "architecture")
    is_surgical = run_mode == "surgical"
    dest = out_path if out_path is not None else (run_dir / "REVISION_DIFF.md")
    dest.parent.mkdir(parents=True, exist_ok=True)
    warn_msgs: list[str] = []

    if (run_dir / "passport.json").is_file():
        try:
            pdata = ps.load_json(run_dir / "passport.json")
            verdict = pdata.get("audit_verdict")
            if verdict == "FAIL":
                warn_msgs.append(
                    "WARNING: passport.json records audit_verdict='FAIL'; resolve Phase 4 BLOCKERs before sharing or applying."
                )
            elif not verdict:
                warn_msgs.append(
                    "NOTE: passport.json audit_verdict is unset (record via `passport.py set-phase ... --audit-verdict PASS` after Phase 4 audit)."
                )
        except Exception:
            pass

    lines: list[str] = [
        "# Paper Architect — Coauthor Revision Diff",
        "",
    ]
    if any("audit_verdict='FAIL'" in w for w in warn_msgs):
        lines.extend([
            "> **WARNING:** `passport.json` records `audit_verdict='FAIL'` — resolve Phase 4 BLOCKERs before sharing or applying.",
            "",
        ])
    final_rev_p = run_dir / "FINAL_REVIEW.md"
    if final_rev_p.is_file():
        fr_body = ps.read_utf8_exact(final_rev_p).lstrip("\ufeff").strip()
        fr_body = re.sub(r"^#\s+[^\n]+\n+", "", fr_body)
        if fr_body:
            lines.extend(["## Final Editorial Improvement Review (Before -> After)", "", fr_body, ""])
    target_hdr = "Staged" if is_surgical else "Assembled"
    lines.extend([
        f"## File Summary (Baseline -> {target_hdr})",
        "",
        f"| Source | File | Status | Baseline Words | {target_hdr} Words | Delta |",
        "|---|---|---|---:|---:|---:|",
    ])
    file_diffs: list[tuple[str, str]] = []
    secs_by_src: dict[str, list[dict]] = {}
    for sec in manifest.get("sections", []):
        secs_by_src.setdefault(sec.get("source_id", ""), []).append(sec)

    for src in manifest.get("sources", []):
        st_rel = _staged_rel_path(src)
        if not st_rel:
            return False, [f"ERROR: source '{src['id']}' missing staged/assembled file in manifest.json"]
        asm_p = run_dir / st_rel
        base_p = run_dir / src["baseline_file"]
        if not asm_p.is_file():
            return False, [f"ERROR: staged assembled file missing: {asm_p}"]
        old_bytes = base_p.read_bytes() if base_p.is_file() else b""
        new_bytes = asm_p.read_bytes()
        old_txt = old_bytes.decode("utf-8")
        new_txt = new_bytes.decode("utf-8")
        ow = len(old_txt.split())
        nw = len(new_txt.split())
        status = "NEW" if src.get("is_new") else ("MODIFIED" if old_bytes != new_bytes else "UNCHANGED")
        lines.append(f"| `{src['id']}` | `{src['basename']}` | {status} | {ow:,} | {nw:,} | {nw - ow:+,} |")
        if old_bytes == new_bytes:
            continue

        # Prefer per-section diffs (`baseline_sections/*` vs `sections/*`) when `assembled/` matches joined `sections/`
        # so paragraph splits & heading renames never misalign across section boundaries!
        src_secs = secs_by_src.get(src["id"], [])
        if (not is_surgical) and _can_section_diff_source(run_dir, src, src_secs, new_bytes):
            reordered, _, _, entries = _iter_source_diff_entries(
                run_dir, src, src_secs, "final",
                _word_or_unified_diff, _word_or_unified_diff_bytes, preview_cap=None,
            )
            sec_diff_blocks = [d_txt for kind, _s, d_txt in entries if kind != "unchanged" and d_txt.strip()]
            if sec_diff_blocks:
                reord_tag = ", reordered" if reordered else ""
                n_mod = len(sec_diff_blocks) - (1 if reordered else 0)
                file_diffs.append((f"{src['basename']} (`{src['id']}` — {n_mod} modified section(s){reord_tag})", "\n\n".join(sec_diff_blocks)))
            else:
                file_diffs.append((f"{src['basename']} (`{src['id']}`)", _word_or_unified_diff(base_p, asm_p, f"baseline/{src['basename']}", f"final/{src['basename']}")))
        else:
            file_diffs.append((f"{src['basename']} (`{src['id']}`)", _word_or_unified_diff(base_p, asm_p, f"baseline/{src['basename']}", f"final/{src['basename']}")))

    if (run_dir / "defect_register.json").is_file():
        lines.extend(["", "## Defect Register & Untouched-Block Conservation", ""])
        try:
            import defect_register as dr
            sc_ok, sc_rep, _sc_msgs = _run_scope_check(run_dir)
            tot_b = sc_rep.get("total_blocks", 0)
            mod_b = sc_rep.get("modified_blocks", 0)
            unt_b = sc_rep.get("untouched_blocks", max(0, tot_b - mod_b))
            unt_pct = sc_rep.get("untouched_pct", (100.0 * unt_b / tot_b) if tot_b else 100.0)
            viol_n = len(sc_rep.get("violations") or [])
            sc_status = "PASS" if sc_ok else f"FAIL ({viol_n} scope violation(s))"
            lines.append(
                f"- **Untouched-block conservation:** {unt_b}/{tot_b} blocks untouched ({unt_pct:.1f}%) | "
                f"{mod_b} modified block(s) | Scope lock: **{sc_status}**"
            )
            lines.append("")
            dr_md = dr.render_markdown(run_dir).rstrip()
            dr_md = re.sub(r"^#\s+[^\n]+\n+", "", dr_md)
            if dr_md:
                lines.append(dr_md)
        except Exception as exc:
            lines.append(f"_Failed to render defect register / scope stats: {exc}_")

    if not is_surgical:
        lines.extend([
            "",
            "## Section Architecture & Density Delta (Baseline -> Final)",
            "",
            "| ID | Role | Words | ¶s | Max ¶w | Nums/Sent | Parens/Sent | >60w | Crowded |",
            "|---|---|---:|---:|---:|---:|---:|---:|---|",
        ])
        import split_manuscript as sm
        unchanged_cnt = 0
        for sec in manifest.get("sections", []):
            if not sec.get("editable") and sec.get("role") not in ("abstract", "intro", "results", "discussion"):
                continue
            sec_p = run_dir / sec["file"]
            if not sec_p.is_file():
                continue
            b_rel = sec.get("baseline_section_file")
            is_merged = bool(sec.get("merged_from") or sec.get("merged_from_files"))
            if not sec.get("is_new") and not is_merged and b_rel and (run_dir / b_rel).is_file():
                if (run_dir / b_rel).read_bytes() == sec_p.read_bytes():
                    unchanged_cnt += 1
                    continue
            if not sec.get("is_new"):
                comp_b = _collect_composite_baseline_bytes(run_dir, sec) if is_merged else None
                if comp_b is not None:
                    old_m = sm.section_metrics(comp_b.decode("utf-8", errors="replace"), sec["role"])
                elif b_rel and (run_dir / b_rel).is_file():
                    old_m = sm.section_metrics(ps.read_utf8_exact(run_dir / b_rel), sec["role"])
                else:
                    old_m = sec.get("metrics") or {}
            else:
                old_m = sec.get("metrics") or {}
            new_m = sm.section_metrics(ps.read_utf8_exact(sec_p), sec["role"])
            ow, nw = old_m.get("words", 0), new_m.get("words", 0)
            if sec.get("is_new"):
                w_col = f"NEW -> {nw}"
            elif ow == nw:
                w_col = f"{nw}"
            else:
                w_col = f"{ow} -> {nw} ({nw - ow:+d})"
            op, np_ = old_m.get("paragraphs", 0), new_m.get("paragraphs", 0)
            p_col = "—" if (op == 0 and np_ == 0) else (f"{np_}" if op == np_ else f"{op} -> {np_}")
            omp, nmp = old_m.get("max_paragraph_words", 0), new_m.get("max_paragraph_words", 0)
            mp_col = "—" if (omp == 0 and nmp == 0) else (f"{nmp}" if omp == nmp else f"{omp} -> {nmp}")
            onps, nnps = old_m.get("numbers_per_sentence", 0.0), new_m.get("numbers_per_sentence", 0.0)
            nps_col = f"{nnps:.2f}" if onps == nnps else f"{onps:.2f} -> {nnps:.2f}"
            opps, npps = old_m.get("parens_per_sentence"), new_m.get("parens_per_sentence")
            if opps is None and npps is None:
                pps_col = "—"
            elif opps is None or npps is None:
                pps_col = f"{'—' if opps is None else f'{opps:.2f}'} -> {'—' if npps is None else f'{npps:.2f}'}"
            else:
                pps_col = f"{npps:.2f}" if opps == npps else f"{opps:.2f} -> {npps:.2f}"
            ogt, ngt = old_m.get("sentences_gt_60w", 0), new_m.get("sentences_gt_60w", 0)
            gt_col = f"{ngt}" if ogt == ngt else f"{ogt} -> {ngt}"
            oc, nc = ("YES" if old_m.get("crowded") else "no"), ("YES" if new_m.get("crowded") else "no")
            cr_col = nc if oc == nc else f"{oc} -> {nc}"
            lines.append(
                f"| `{sec['id']}` | {sec['role']} | {w_col} | {p_col} | {mp_col} | {nps_col} | {pps_col} | {gt_col} | {cr_col} |"
            )
        if unchanged_cnt:
            lines.extend(["", f"_({unchanged_cnt} unchanged editable section(s) omitted from delta table.)_"])

    lines.extend(["", "## Reverse Outline Comparison (Before -> After)", ""])
    ro_diff_p = run_dir / "context/reverse_outline_diff.md"
    if ro_diff_p.is_file():
        ro_body = ps.read_utf8_exact(ro_diff_p)
        ro_body = re.sub(r"^#\s+[^\n]+\n+", "", ro_body)
        lines.append(ro_body.rstrip())
    else:
        lines.append("_Reverse outline diff not generated._")

    if (not is_surgical) or (run_dir / "transfer_ledger.json").is_file():
        lines.extend(["", "## Cross-Section Transfer Ledger", ""])
        import transfer_ledger as tl
        lines.append(tl.render_markdown(run_dir).rstrip())

    # Deterministic read-only Companion Sync Check (COVER_LETTER.md & FIGURE_SPEC.md)
    comp_notes = _companion_sync_check(run_dir, manifest)
    if comp_notes:
        lines.extend(["", "## Companion Sync Check (Read-Only)", ""])
        lines.extend(comp_notes)

    lines.extend(["", "## Per-File Word Diffs", ""])
    if not file_diffs:
        lines.append(f"_No file text differences between baseline and {target_hdr.lower()} outputs._")
    else:
        for title, d_txt in file_diffs:
            lines.extend([f"### {title}", "", "````diff", d_txt.rstrip(), "````", ""])

    ps.atomic_write_bytes(dest, ("\n".join(lines).rstrip() + "\n").encode("utf-8"))
    return True, [f"REVISION DIFF WRITTEN: {dest}"] + warn_msgs


def _norm_fig_title(title: str) -> str:
    """Normalize a Figure / Extended Data Figure title for companion sync comparison."""
    t = re.sub(r"[`*_]", "", title)
    t = re.sub(r"\s+", " ", t).strip()
    return t.rstrip(".,:;").strip()


def _canon_fig_key(prefix: str | None, num: str) -> str:
    if prefix and prefix.strip():
        return f"Extended Data Fig. {int(num)}"
    return f"Fig. {int(num)}"


def _fig_key_sort_key(fkey: str) -> tuple[int, int]:
    return (0 if fkey.startswith("Fig. ") else 1, int(fkey.rsplit(" ", 1)[-1]))


_FIG_HEAD_SYNC_RE = re.compile(
    r"^(?P<pre>[ \t]{0,3}#{2,4}[ \t]+)(?P<open_emph>\*{1,3}|_{1,2})?"
    r"(?P<lbl>(?:Main\s+)?(?P<ed>Extended\s+Data\s+|ED\s+)?Fig(?:ure)?\.?\s+(?P<num>\d+)"
    r"(?P<pre_sep_emph>\*{1,3}|_{1,2})?(?:\s*(?:\||:|\.|—|–)|\s+-\s+))"
    r"(?P<mid_emph>\*{1,3}|_{1,2})?(?P<sp>\s*)(?P<body>.+?)(?P<close>(?:[ \t]+#+)?[ \t]*)$",
    re.IGNORECASE,
)
_FIG_BULLET_SYNC_RE = re.compile(
    r"^(?P<pre>[ \t]{0,3}[-*+][ \t]+(?P<wrap>\*\*|__)(?:Main\s+)?(?P<ed>Extended\s+Data\s+|ED\s+)?Fig(?:ure)?\.?\s+(?P<num>\d+)\s*(?:\||:|\.|—|–|\s+-\s+)\s*)"
    r"(?P<body>(?:(?!\*\*|__).)+?(?:\*(?=\*\*)|_(?=__))?)(?P<tail>(?P=wrap).*)$",
    re.IGNORECASE,
)
_FIGSPEC_TRAILING_META_RE = re.compile(r"(\s*\((?:panels?\b|`)[^)]*\)\s*[:.]?\s*)$", re.IGNORECASE)


def _unwrap_fig_head_body(
    mh: re.Match[str],
    peel_trailing_meta: bool = False,
) -> tuple[str, str, str, str]:
    """Return `(body_open_emph, inner_text, body_close_emph, outer_meta_tail)` for a `_FIG_HEAD_SYNC_RE` match."""
    open_e = mh.group("open_emph") or ""
    closed_early = bool(mh.group("pre_sep_emph") or mh.group("mid_emph"))
    body = mh.group("body")
    outer_meta = ""
    if peel_trailing_meta:
        m_outer = _FIGSPEC_TRAILING_META_RE.search(body)
        if m_outer:
            body_cand = body[:m_outer.start()]
            if (not open_e or closed_early) or body_cand.endswith(open_e):
                outer_meta = m_outer.group(1)
                body = body_cand
    if open_e and not closed_early and body.endswith(open_e):
        return "", body[:-len(open_e)], open_e, outer_meta
    if not open_e or closed_early:
        for tok in ("***", "**", "__", "*", "_"):
            if (
                body.startswith(tok)
                and body.endswith(tok)
                and len(body) > 2 * len(tok)
                and tok not in body[len(tok):-len(tok)]
            ):
                return tok, body[len(tok):-len(tok)], tok, outer_meta
    return "", body, "", outer_meta


def _has_stale_title(haystack: str, old_t: str, new_t: str) -> bool:
    """Return True if `old_t` still appears in `haystack` outside any occurrence of `new_t` (handles shortened & lengthened titles)."""
    if not old_t or old_t == new_t or old_t not in haystack:
        return False
    if new_t and new_t in old_t:
        # Shortened title (`new_t` is a substring of `old_t`): presence of `old_t` proves stale text remains.
        return True
    return old_t in (haystack.replace(new_t, "") if new_t else haystack)


def _replace_stale_title(line: str, old_t: str, new_t: str) -> str:
    """Idempotently replace `old_t` with `new_t` even when one title is a substring of the other."""
    if not _has_stale_title(line, old_t, new_t):
        return line
    if new_t and old_t in new_t and new_t in line:
        return new_t.join(seg.replace(old_t, new_t) for seg in line.split(new_t))
    return line.replace(old_t, new_t)


def _strip_outer_whole_emph(text: str) -> str:
    """Strip balanced whole-string outer Markdown emphasis without stripping inner species italics (`*E. coli* ... *K. pneumoniae*`)."""
    s = text.strip()
    for tok in ("***", "**", "__", "*", "_"):
        if s.startswith(tok) and s.endswith(tok) and len(s) > 2 * len(tok):
            inner = s[len(tok):-len(tok)]
            if tok not in inner:
                return inner.strip()
    return s


def _extract_draft_fig_titles(text: str) -> dict[str, str]:
    """Extract structured Main / Extended Data Figure legend titles from an assembled draft."""
    import check_integrity as ci

    titles: dict[str, str] = {}
    # 1. Whole bold title: `**Fig. 1 | Title.**`, `**Fig. 1 | Host range of *E. coli***`, `**Fig. 1 - Title.**`
    bold_wrap_re = re.compile(
        r"^[ \t]{0,3}(?:\*\*|__)(Extended\s+Data\s+|ED\s+)?Fig(?:ure)?\.?\s+(\d+)\s*(?:\||[:.—–]|\s+-\s+)\s*((?:(?!\*\*|__).)+?(?:\*(?=\*\*)|_(?=__))?)(?:\*\*|__)(?![*_])",
        re.IGNORECASE,
    )
    # 2. Bold label + separate bold title: `**Fig. 1.** **Title.** ...` or `**Fig. 1** — **Title.**`
    bold_split_re = re.compile(
        r"^[ \t]{0,3}(?:\*\*|__)(Extended\s+Data\s+|ED\s+)?Fig(?:ure)?\.?\s+(\d+)\s*(?:\||[:.—–])?(?:\*\*|__)\s*(?:\||[:.—–]|\s*-\s*)?\s*(?:\*\*|__)((?:(?!\*\*|__).)+?(?:\*(?=\*\*)|_(?=__))?)(?:\*\*|__)(?![*_])",
        re.IGNORECASE,
    )
    # 3. Bold label + plain/italic title sentence: `**Fig. 1.** *E. coli* host range. **a**, ...` or `**Fig. 4** — Title.`
    bold_label_re = re.compile(
        r"^[ \t]{0,3}(?:\*\*|__)(Extended\s+Data\s+|ED\s+)?Fig(?:ure)?\.?\s+(\d+)\s*(?:(?:\||[:.—–])(?:\*\*|__)|(?:\*\*|__)\s*(?:\||[:.—–]|\s*-\s*))\s+(.+)$",
        re.IGNORECASE,
    )
    for _, _, clean in ps.iter_markdown_lines(text.splitlines(keepends=True), ci._fence_toggle):
        m = bold_wrap_re.match(clean) or bold_split_re.match(clean)
        if m:
            key = _canon_fig_key(m.group(1), m.group(2))
            title = _strip_outer_whole_emph(ps.strip_closing_atx(m.group(3)))
        else:
            mh = _FIG_HEAD_SYNC_RE.match(clean)
            if mh:
                key = _canon_fig_key(mh.group("ed"), mh.group("num"))
                _, inner, _, _ = _unwrap_fig_head_body(mh)
                title = inner.strip()
            else:
                ml = bold_label_re.match(clean)
                if not ml:
                    continue
                key = _canon_fig_key(ml.group(1), ml.group(2))
                rest = ml.group(3).strip()
                sents = ci.split_sentences(rest)
                title = sents[0].strip() if sents else rest
        title = re.sub(r"\.\s*$", "", title).strip()
        if key not in titles and title:
            titles[key] = title
    return titles


def _extract_figspec_titles(text: str) -> dict[str, str]:
    """Extract structured Main / Extended Data Figure titles from FIGURE_SPEC.md headings or bold bullet headers."""
    import check_integrity as ci

    titles: dict[str, str] = {}
    for _, _, clean in ps.iter_markdown_lines(text.splitlines(keepends=True), ci._fence_toggle):
        mh = _FIG_HEAD_SYNC_RE.match(clean)
        if mh:
            key = _canon_fig_key(mh.group("ed"), mh.group("num"))
            _, inner, _, _ = _unwrap_fig_head_body(mh, peel_trailing_meta=True)
            raw_t = inner.strip()
        else:
            mb = _FIG_BULLET_SYNC_RE.match(clean)
            if not mb:
                continue
            key = _canon_fig_key(mb.group("ed"), mb.group("num"))
            raw_t = _strip_outer_whole_emph(mb.group("body"))
        raw_t = _FIGSPEC_TRAILING_META_RE.sub("", raw_t.rstrip(":.")).rstrip(":.").strip()
        if key not in titles and raw_t:
            titles[key] = raw_t
    return titles


def _find_companion_file(
    draft_dir: Path,
    exact_name: str,
    prefix: str,
    exclude: set[Path] | None = None,
) -> Path | None:
    """Locate exact companion file (e.g. COVER_LETTER.md), falling back to a unique case-insensitive `<prefix>*.md` match."""
    excluded = exclude or set()
    exact = (draft_dir / exact_name).resolve()
    if exact.is_file() and exact not in excluded:
        return exact
    if not draft_dir.is_dir():
        return None
    pfx_low = prefix.lower()
    matches = sorted(
        p.resolve()
        for p in draft_dir.iterdir()
        if p.is_file()
        and p.name.lower().startswith(pfx_low)
        and p.suffix.lower() == ".md"
        and p.resolve() not in excluded
    )
    return matches[0] if len(matches) == 1 else None


def _companion_sync_check(run_dir: Path, manifest: dict) -> list[str]:
    """Deterministically check sibling COVER_LETTER.md and FIGURE_SPEC.md against assembled draft Title & Figure xrefs/titles."""
    draft_src = next((s for s in manifest.get("sources", []) if s.get("kind") == "draft"), None)
    if not draft_src:
        return []
    draft_orig = Path(draft_src["original_path"])
    draft_dir = draft_orig.parent
    draft_st_rel = _staged_rel_path(draft_src)
    if not draft_st_rel:
        return []
    asm_p = run_dir / draft_st_rel
    base_p = run_dir / draft_src["baseline_file"]
    if not asm_p.is_file():
        return []

    import split_manuscript as sm
    import check_integrity as ci

    asm_txt = ps.read_utf8_exact(asm_p)
    base_txt = ps.read_utf8_exact(base_p) if base_p.is_file() else ""
    new_title = sm._extract_h1_title(asm_txt)
    old_title = sm._extract_h1_title(base_txt) if base_txt else None
    new_figs = {x for x in ci.extract_xref_bases(asm_txt) if x.startswith(("Fig. ", "Extended Data Fig. "))}
    old_figs = {x for x in ci.extract_xref_bases(base_txt) if x.startswith(("Fig. ", "Extended Data Fig. "))} if base_txt else set()

    notes: list[str] = []
    # 1. COVER_LETTER.md (or unique cover_letter*.md) check
    cover_p = _find_companion_file(draft_dir, "COVER_LETTER.md", "cover_letter")
    if cover_p is not None and cover_p.is_file():
        cover_txt = ps.read_utf8_exact(cover_p, errors="replace")
        issues: list[str] = []
        if new_title:
            if old_title and _has_stale_title(cover_txt, old_title, new_title):
                issues.append(f"Title updated (`{old_title}` -> `{new_title}`) — update `{cover_p.name}`.")
            elif new_title not in cover_txt:
                issues.append(f"Current Title (`{new_title}`) not found verbatim in `{cover_p.name}`.")
        cover_norm = ps.normalize_ed_xrefs(cover_txt)
        cover_figs = {x for x in ci.extract_xref_bases(cover_norm) if x.startswith(("Fig. ", "Extended Data Fig. "))}
        missing_in_draft = sorted(cover_figs - new_figs)
        if missing_in_draft:
            issues.append(f"Cover letter cites figure(s) absent from assembled draft: {', '.join(missing_in_draft)}.")
        if issues:
            notes.append(f"- **`{cover_p.name}` (ACTION NEEDED):** " + " ".join(issues))
        else:
            notes.append(f"- **`{cover_p.name}`:** Title and figure references appear synchronized.")

    # 2. FIGURE_SPEC.md (or unique figure_spec*.md) check (inventory + H1 title + per-figure titles)
    figspec_p = (
        Path(manifest["figure_spec_path"])
        if manifest.get("figure_spec_path")
        else _find_companion_file(draft_dir, "FIGURE_SPEC.md", "figure_spec")
    )
    if figspec_p is not None and figspec_p.is_file():
        fs_txt = ps.read_utf8_exact(figspec_p, errors="replace")
        fs_norm = ps.normalize_ed_xrefs(fs_txt)
        fs_figs = {x for x in ci.extract_xref_bases(fs_norm) if x.startswith(("Fig. ", "Extended Data Fig. "))}
        added_figs = sorted(new_figs - old_figs)
        dropped_figs = sorted(old_figs - new_figs)
        fs_only = sorted(fs_figs - new_figs)
        fs_issues: list[str] = []
        fs_action_needed = False
        if new_title and old_title and _has_stale_title(fs_txt, old_title, new_title):
            fs_action_needed = True
            fs_issues.append(f"Manuscript Title updated (`{old_title}` -> `{new_title}`) — update `{figspec_p.name}`.")
        if added_figs:
            fs_issues.append(f"New figure ref(s) in draft: {', '.join(added_figs)}.")
        if dropped_figs:
            fs_issues.append(f"Removed figure ref(s) from draft: {', '.join(dropped_figs)}.")
        if fs_only:
            fs_issues.append(f"`{figspec_p.name}` defines figure(s) uncited in assembled draft: {', '.join(fs_only)}.")

        draft_fig_titles = _extract_draft_fig_titles(asm_txt)
        fs_fig_titles = _extract_figspec_titles(fs_txt)
        mismatched_titles: list[str] = []
        for fkey in sorted(set(draft_fig_titles) & set(fs_fig_titles), key=_fig_key_sort_key):
            if _norm_fig_title(draft_fig_titles[fkey]) != _norm_fig_title(fs_fig_titles[fkey]):
                mismatched_titles.append(fkey)
        if mismatched_titles:
            fs_action_needed = True
            fs_issues.append(
                f"{len(mismatched_titles)} figure title(s) differ from assembled draft ({', '.join(mismatched_titles)}) — sync `{figspec_p.name}` titles."
            )

        if fs_issues:
            tag = "ACTION NEEDED" if fs_action_needed else "REVIEW"
            notes.append(f"- **`{figspec_p.name}` ({tag}):** " + " ".join(fs_issues))
        else:
            notes.append(f"- **`{figspec_p.name}`:** Figure inventory and titles match assembled draft.")
    return notes


def _collect_unlocked_title_changes(
    run_dir: Path,
    manifest: dict,
) -> tuple[tuple[str, str] | None, dict[str, tuple[str, str]]]:
    """
    Detect unlocked Manuscript H1 title and Figure/Extended Data Figure title changes between
    Phase-0 baseline and staged assembled draft. Locked sections (`editable=False`) are never synced.
    """
    draft_src = next((s for s in manifest.get("sources", []) if s.get("kind") == "draft"), None)
    if not draft_src:
        return None, {}
    draft_st_rel = _staged_rel_path(draft_src)
    if not draft_st_rel:
        return None, {}
    base_p = run_dir / draft_src["baseline_file"]
    asm_p = run_dir / draft_st_rel
    if not base_p.is_file() or not asm_p.is_file():
        return None, {}

    import split_manuscript as sm

    base_txt = ps.read_utf8_exact(base_p)
    asm_txt = ps.read_utf8_exact(asm_p)

    secs = manifest.get("sections", [])
    fm_sec = next((s for s in secs if s.get("role") == "frontmatter" or s.get("id") == "draft_full"), None)
    h1_unlocked = True if fm_sec is None else bool(fm_sec.get("editable", True))
    old_h1 = sm._extract_h1_title(base_txt)
    new_h1 = sm._extract_h1_title(asm_txt)
    h1_change = (old_h1, new_h1) if (h1_unlocked and old_h1 and new_h1 and old_h1 != new_h1) else None

    locked_fig_keys: set[str] = set()
    for s in secs:
        if s.get("editable", True):
            continue
        if s.get("figure_key"):
            locked_fig_keys.add(s["figure_key"])
        elif s.get("source_id") == draft_src["id"]:
            sec_p = run_dir / s["file"]
            if sec_p.is_file():
                locked_fig_keys.update(_extract_draft_fig_titles(ps.read_utf8_exact(sec_p)).keys())
    old_figs = _extract_draft_fig_titles(base_txt)
    new_figs = _extract_draft_fig_titles(asm_txt)
    fig_changes: dict[str, tuple[str, str]] = {}
    for fkey in sorted(set(old_figs) & set(new_figs), key=_fig_key_sort_key):
        if fkey in locked_fig_keys:
            continue
        if _norm_fig_title(old_figs[fkey]) != _norm_fig_title(new_figs[fkey]):
            fig_changes[fkey] = (old_figs[fkey], new_figs[fkey])
    return h1_change, fig_changes


def _sync_figure_spec_titles(
    fs_text: str,
    h1_change: tuple[str, str] | None,
    fig_changes: dict[str, tuple[str, str]],
) -> tuple[str, list[str]]:
    """Surgically update changed unlocked manuscript/figure titles in FIGURE_SPEC.md, preserving markup & EOLs."""
    import check_integrity as ci

    lines = fs_text.splitlines(keepends=True)
    updated: list[str] = []
    for idx, raw, _clean in ps.iter_markdown_lines(lines, ci._fence_toggle, skip_yaml=False):
        eol = "\r\n" if raw.endswith("\r\n") else ("\n" if raw.endswith("\n") else "")
        line_no_eol = raw[:-len(eol)] if eol else raw
        bom = "\ufeff" if (idx == 0 and line_no_eol.startswith("\ufeff")) else ""
        if bom:
            line_no_eol = line_no_eol[1:]
        if h1_change is not None:
            old_h1, new_h1 = h1_change
            if _has_stale_title(line_no_eol, old_h1, new_h1):
                line_no_eol = _replace_stale_title(line_no_eol, old_h1, new_h1)
                lines[idx] = bom + line_no_eol + eol
                if "Manuscript Title" not in updated:
                    updated.append("Manuscript Title")
                continue

        if not fig_changes:
            continue

        mh = _FIG_HEAD_SYNC_RE.match(line_no_eol)
        if mh:
            fkey = _canon_fig_key(mh.group("ed"), mh.group("num"))
            if fkey in fig_changes:
                _, new_t = fig_changes[fkey]
                body_open, inner, body_close, outer_meta = _unwrap_fig_head_body(mh, peel_trailing_meta=True)
                m_meta = _FIGSPEC_TRAILING_META_RE.search(inner)
                meta_tail = m_meta.group(1) if m_meta else ""
                core = inner[:m_meta.start()] if m_meta else inner
                core_r = core.rstrip()
                punct_tail = core_r[-1] if core_r.endswith((":", ".")) else ""
                core_clean = (core_r[:-1] if punct_tail else core_r).strip()
                if _norm_fig_title(core_clean) != _norm_fig_title(new_t):
                    open_e = mh.group("open_emph") or ""
                    mid_e = mh.group("mid_emph") or ""
                    lines[idx] = (
                        f"{bom}{mh.group('pre')}{open_e}{mh.group('lbl')}{mid_e}{mh.group('sp')}"
                        f"{body_open}{new_t}{punct_tail}{meta_tail}{body_close}{outer_meta}{mh.group('close')}{eol}"
                    )
                    if fkey not in updated:
                        updated.append(fkey)
                continue

        mb = _FIG_BULLET_SYNC_RE.match(line_no_eol)
        if mb:
            fkey = _canon_fig_key(mb.group("ed"), mb.group("num"))
            if fkey in fig_changes:
                _, new_t = fig_changes[fkey]
                body = mb.group("body")
                punct_tail = body.rstrip()[-1] if body.rstrip().endswith((":", ".")) else ""
                body_no_punct = body.rstrip()[:-1] if punct_tail else body
                m_meta = _FIGSPEC_TRAILING_META_RE.search(body_no_punct)
                meta_tail = m_meta.group(1) if m_meta else ""
                core_clean = (body_no_punct[:m_meta.start()] if m_meta else body_no_punct).strip()
                if _norm_fig_title(core_clean) != _norm_fig_title(new_t):
                    lines[idx] = f"{bom}{mb.group('pre')}{new_t}{meta_tail}{punct_tail}{mb.group('tail')}{eol}"
                    if fkey not in updated:
                        updated.append(fkey)
    return "".join(lines), updated


def _sync_cover_letter_titles(
    cl_text: str,
    h1_change: tuple[str, str] | None,
    fig_changes: dict[str, tuple[str, str]],
) -> tuple[str, list[str]]:
    """Surgically update changed unlocked manuscript/figure titles in COVER_LETTER.md, preserving markup & EOLs."""
    import check_integrity as ci

    lines = cl_text.splitlines(keepends=True)
    updated: list[str] = []
    for idx, raw, _clean in ps.iter_markdown_lines(lines, ci._fence_toggle, skip_yaml=False):
        eol = "\r\n" if raw.endswith("\r\n") else ("\n" if raw.endswith("\n") else "")
        line_no_eol = raw[:-len(eol)] if eol else raw
        changed_line = False
        if h1_change is not None:
            old_h1, new_h1 = h1_change
            if _has_stale_title(line_no_eol, old_h1, new_h1):
                line_no_eol = _replace_stale_title(line_no_eol, old_h1, new_h1)
                changed_line = True
                if "Manuscript Title" not in updated:
                    updated.append("Manuscript Title")
        for fkey, (old_t, new_t) in fig_changes.items():
            if len(old_t) >= 8 and _has_stale_title(line_no_eol, old_t, new_t):
                line_no_eol = _replace_stale_title(line_no_eol, old_t, new_t)
                changed_line = True
                if fkey not in updated:
                    updated.append(fkey)
        if changed_line:
            lines[idx] = line_no_eol + eol
    return "".join(lines), updated


def _scan_stale_companion_artifacts(
    draft_dir: Path,
    h1_change: tuple[str, str] | None,
    fig_changes: dict[str, tuple[str, str]],
) -> list[str]:
    """
    Non-destructive read-only advisory scan of nearby `render_figures.py` and `Source_Data_*.xlsx`
    files whenever unlocked manuscript or figure titles changed.
    """
    if h1_change is None and not fig_changes:
        return []

    title_pairs: list[tuple[str, str, str]] = []
    if h1_change is not None and len(h1_change[0]) >= 8:
        title_pairs.append(("Manuscript Title", h1_change[0], h1_change[1]))
    for fkey, (old_t, new_t) in fig_changes.items():
        if len(old_t) >= 8:
            title_pairs.append((fkey, old_t, new_t))

    cand_dirs: list[Path] = [
        draft_dir,
        draft_dir / "figures",
        draft_dir / "source_data",
        draft_dir / "scripts",
        draft_dir.parent,
        draft_dir.parent / "src",
        draft_dir.parent / "scripts",
        draft_dir.parent / "figures",
        draft_dir.parent / "source_data",
        draft_dir.parent / "results",
    ]
    if draft_dir.parent.name.lower() == "docs":
        repo_root = draft_dir.parent.parent
        cand_dirs.extend([
            repo_root / "src",
            repo_root / "src" / draft_dir.name,
            repo_root / "scripts",
            repo_root / "results",
            repo_root / "results" / draft_dir.name,
        ])

    render_files: list[Path] = []
    xlsx_files: list[Path] = []
    seen_dirs: set[Path] = set()
    seen_files: set[Path] = set()
    for d in cand_dirs:
        try:
            d_res = d.resolve()
        except OSError:
            continue
        if d_res in seen_dirs or not d_res.is_dir():
            continue
        seen_dirs.add(d_res)
        try:
            entries = sorted(d_res.iterdir(), key=lambda p: p.name)
        except OSError:
            continue
        for entry in entries:
            if not entry.is_file():
                continue
            e_res = entry.resolve()
            if e_res in seen_files:
                continue
            low = entry.name.lower()
            if low == "render_figures.py" or (low.endswith(".py") and "render_figures" in low):
                seen_files.add(e_res)
                render_files.append(e_res)
            elif low.startswith("source_data_") and low.endswith(".xlsx"):
                seen_files.add(e_res)
                xlsx_files.append(e_res)

    def _find_stale_labels(haystack: str) -> list[str]:
        norm_hay = re.sub(r"\s+", " ", haystack)
        stale: list[str] = []
        for label, old_t, new_t in title_pairs:
            norm_old = _norm_fig_title(old_t)
            norm_new = _norm_fig_title(new_t)
            if _has_stale_title(haystack, old_t, new_t) or (
                len(norm_old) >= 8 and _has_stale_title(norm_hay, norm_old, norm_new)
            ):
                stale.append(label)
        return stale

    advisories: list[str] = []
    for rf in render_files:
        try:
            txt = rf.read_bytes().decode("utf-8", errors="replace")
            stale = _find_stale_labels(txt)
        except OSError:
            stale = []
        if stale:
            advisories.append(
                f"ADVISORY [stale title]: {rf} still references old title(s) ({', '.join(stale)}) — "
                f"update script and re-render manually (not modified)."
            )
        else:
            advisories.append(
                f"ADVISORY [companion check]: {rf} exists nearby — verify plotted titles match updated draft titles (not modified)."
            )

    for xf in xlsx_files:
        stale: list[str] = []
        try:
            if xf.stat().st_size <= 50 * 1024 * 1024:
                with zipfile.ZipFile(xf, "r") as zf:
                    xml_chunks: list[str] = []
                    for name in zf.namelist():
                        if name in ("xl/workbook.xml", "xl/sharedStrings.xml") or (
                            name.startswith("xl/worksheets/") and name.endswith(".xml")
                        ):
                            raw_xml = zf.read(name).decode("utf-8", errors="replace")
                            xml_chunks.append(html.unescape(re.sub(r"<[^>]+>", " ", raw_xml)))
                    if xml_chunks:
                        stale = _find_stale_labels("\n".join(xml_chunks))
        except Exception:
            stale = []
        if stale:
            advisories.append(
                f"ADVISORY [stale title]: {xf} contains old title(s) ({', '.join(stale)}) — "
                f"review/regenerate Source Data workbook manually (not modified)."
            )
        else:
            advisories.append(
                f"ADVISORY [companion check]: {xf} exists nearby — verify Source Data headers/titles match updated draft titles (not modified)."
            )

    return advisories


def _cleanup_backup_dir(bk_dir: Path, created_new: bool) -> None:
    try:
        if created_new:
            shutil.rmtree(bk_dir, ignore_errors=True)
        else:
            for p_child in bk_dir.iterdir():
                if p_child.is_file():
                    p_child.unlink(missing_ok=True)
    except Exception:
        pass


def stage_verify_shadow(
    run_dir: Path,
    shadow_dir: Path | None = None,
    shadow_subdir: str | None = None,
) -> tuple[bool, list[str]]:
    """
    Stage a self-contained `verify_shadow/<study_dir>/` (or `<shadow_root>/<shadow_subdir>/`) directory
    containing untouched sibling companion files from `draft`'s folder overlaid with the exact staged
    `assembled/*` files preserving relative paths so single-study and multi-study (`DOCS/<study>/draft.md`)
    `verify_*.py` scripts check staged outputs safely.
    """
    manifest_p = run_dir / "manifest.json"
    if not manifest_p.is_file():
        return False, [f"ERROR: manifest.json not found in {run_dir}"]
    manifest = ps.load_json(manifest_p)
    rejected = _reject_audit_only(manifest, "--stage-verify-shadow")
    if rejected is not None:
        return rejected
    draft_src = next((s for s in manifest.get("sources", []) if s.get("kind") == "draft"), None)
    if not draft_src:
        return False, ["ERROR: draft source missing in manifest.json"]
    run_root = run_dir.resolve()
    shadow_root = (run_root / "verify_shadow").resolve()
    draft_parent = Path(draft_src["original_path"]).parent.resolve()

    rel_sub: Path | None = None
    if shadow_subdir is not None:
        raw_sub = shadow_subdir.strip().replace("\\", "/")
        if not raw_sub or raw_sub in (".", "./") or Path(raw_sub).is_absolute():
            return False, [f"ABORT: --shadow-subdir must be a non-empty relative path without '..': {shadow_subdir!r}"]
        sub_parts = [p for p in Path(raw_sub).parts if p not in ("", ".")]
        if not sub_parts or any(p == ".." for p in sub_parts):
            return False, [f"ABORT: --shadow-subdir must not contain '..' traversal segments: {shadow_subdir!r}"]
        rel_sub = Path(*sub_parts)
        base_shadow_root = shadow_dir.resolve() if shadow_dir is not None else shadow_root
        dest_dir = (base_shadow_root / rel_sub).resolve()
        if not ps.is_rel_path(dest_dir, base_shadow_root) or dest_dir == base_shadow_root:
            return False, [f"ABORT: --shadow-subdir escapes shadow root: {shadow_subdir!r}"]
    else:
        base_shadow_root = shadow_dir.resolve() if shadow_dir is not None else shadow_root
        dest_dir = (shadow_dir if shadow_dir is not None else (shadow_root / draft_parent.name)).resolve()

    sentinel = dest_dir / ".pa_verify_shadow"

    for check_p in ({dest_dir, base_shadow_root} if rel_sub is not None else {dest_dir}):
        if check_p == draft_parent or ps.is_rel_path(draft_parent, check_p):
            return False, [
                f"ABORT: --stage-verify-shadow destination cannot be the live manuscript directory or an ancestor of it: {check_p}"
            ]
        if check_p == run_root or ps.is_rel_path(run_root, check_p):
            return False, [
                f"ABORT: --stage-verify-shadow destination cannot be run_dir or an ancestor of it: {check_p}"
            ]
    if dest_dir == shadow_root:
        return False, [
            f"ABORT: --stage-verify-shadow destination must be a subdirectory under verify_shadow, not verify_shadow root: {dest_dir}"
        ]
    if ps.is_rel_path(dest_dir, run_root) and not ps.is_rel_path(dest_dir, shadow_root):
        return False, [
            f"ABORT: refusing to stage verify_shadow inside run_dir outside verify_shadow/: {dest_dir}"
        ]

    if dest_dir.exists():
        if not dest_dir.is_dir():
            return False, [f"ABORT: --stage-verify-shadow destination exists and is not a directory: {dest_dir}"]
        in_shadow_subdir = ps.is_rel_path(dest_dir, shadow_root) and dest_dir != shadow_root
        if not in_shadow_subdir and not sentinel.is_file():
            return False, [
                f"ABORT: refusing to overwrite pre-existing directory outside verify_shadow/ without .pa_verify_shadow marker: {dest_dir}"
            ]
        shutil.rmtree(dest_dir)
    dest_dir.mkdir(parents=True, exist_ok=True)
    sentinel.write_bytes(b"paper-architect verify_shadow directory\n")

    # Copy top-level sibling companion files (e.g. COVER_LETTER.md, FIGURE_SPEC.md, numbers.json),
    # excluding non-submitted archive files (`kind == "archive"`).
    archive_orig_paths = {
        Path(s["original_path"]).resolve()
        for s in manifest.get("sources", [])
        if s.get("kind") == "archive"
    }
    copied_companions = 0
    companion_targets: set[Path] = set()
    if draft_parent.is_dir():
        for entry in draft_parent.iterdir():
            is_cut_archive = entry.name.upper().startswith("CUT_FINDINGS") and entry.suffix.lower() == ".md"
            if entry.is_file() and not entry.name.startswith(".") and not is_cut_archive and entry.resolve() not in archive_orig_paths:
                dst_comp = (dest_dir / entry.name).resolve()
                shutil.copy2(entry, dst_comp)
                companion_targets.add(dst_comp)
                copied_companions += 1

    # Overlay every submitted staged assembled file (`kind != "archive"`): preserve relative paths
    # inside draft_parent first, then mirror multi-study sibling sources under base_shadow_root
    # when `--shadow-subdir` is set, falling back to collision-safe placement in dest_dir.
    in_tree_srcs: list[tuple[dict, Path]] = []
    ext_srcs: list[tuple[dict, Path]] = []
    for src in manifest.get("sources", []):
        if src.get("kind") == "archive":
            continue
        orig_p = Path(src["original_path"]).resolve()
        if ps.is_rel_path(orig_p, draft_parent):
            in_tree_srcs.append((src, orig_p))
        else:
            ext_srcs.append((src, orig_p))

    orig_mirror_root: Path | None = None
    if rel_sub is not None and len(draft_parent.parents) >= len(rel_sub.parts):
        orig_mirror_root = draft_parent.parents[len(rel_sub.parts) - 1].resolve()

    overlaid: list[str] = []
    claimed: set[Path] = set(companion_targets)
    for src, orig_p in in_tree_srcs:
        st_rel = _staged_rel_path(src)
        if not st_rel:
            return False, [f"ERROR: source '{src['id']}' missing staged/assembled file for verify_shadow"]
        asm_p = run_dir / st_rel
        if not asm_p.is_file():
            return False, [f"ERROR: staged assembled file missing for verify_shadow: {asm_p}"]
        rel_p = orig_p.relative_to(draft_parent)
        target_p = (dest_dir / rel_p).resolve()
        target_p.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(asm_p, target_p)
        claimed.add(target_p)
        overlaid.append(rel_p.as_posix())

    for src, orig_p in ext_srcs:
        st_rel = _staged_rel_path(src)
        if not st_rel:
            return False, [f"ERROR: source '{src['id']}' missing staged/assembled file for verify_shadow"]
        asm_p = run_dir / st_rel
        if not asm_p.is_file():
            return False, [f"ERROR: staged assembled file missing for verify_shadow: {asm_p}"]
        mirrored = False
        if orig_mirror_root is not None and ps.is_rel_path(orig_p, orig_mirror_root):
            rel_ext = orig_p.relative_to(orig_mirror_root)
            cand_ext = (base_shadow_root / rel_ext).resolve()
            if ps.is_rel_path(cand_ext, base_shadow_root) and cand_ext not in claimed:
                cand_ext.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(asm_p, cand_ext)
                claimed.add(cand_ext)
                overlaid.append(rel_ext.as_posix())
                mirrored = True
        if not mirrored:
            cand = (dest_dir / orig_p.name).resolve()
            if cand in claimed:
                out_name = f"{src['id']}_{orig_p.name}"
                cand = (dest_dir / out_name).resolve()
            else:
                out_name = orig_p.name
            shutil.copy2(asm_p, cand)
            claimed.add(cand)
            overlaid.append(out_name)

    if rel_sub is not None:
        return True, [
            f"VERIFY SHADOW STAGED: {dest_dir} "
            f"(shadow_root={base_shadow_root}, subdir={rel_sub.as_posix()}, "
            f"{copied_companions} companion(s), overlaid: {', '.join(overlaid)})"
        ]
    return True, [
        f"VERIFY SHADOW STAGED: {dest_dir} ({copied_companions} companion(s), overlaid: {', '.join(overlaid)})"
    ]


def write_audit_hashes(run_dir: Path, force: bool = False, _scope_checked: bool = False) -> tuple[bool, list[str]]:
    manifest_p = run_dir / "manifest.json"
    if not manifest_p.is_file():
        return False, [f"ERROR: manifest.json not found in {run_dir}"]
    manifest = ps.load_json(manifest_p)
    rejected = _reject_audit_only(manifest, "--write-audit-hashes")
    if rejected is not None:
        return rejected

    msgs: list[str] = []
    if manifest.get("run_mode", "architecture") == "surgical" and not force and not _scope_checked:
        s_ok, _s_rep, s_msgs = _run_scope_check(run_dir)
        msgs.extend(s_msgs)
        if not s_ok:
            msgs.append(
                "ABORT: defect_register scope check failed; refusing --write-audit-hashes "
                "(fix out-of-scope edits, register/approve defects, or pass --force)."
            )
            return False, msgs

    hashes: dict[str, str] = {}
    for src in manifest["sources"]:
        st_rel = _staged_rel_path(src)
        if not st_rel:
            return False, msgs + [f"ERROR: source '{src['id']}' missing staged/assembled file in manifest.json"]
        asm_path = run_dir / st_rel
        if not asm_path.is_file():
            return False, msgs + [f"ERROR: cannot record audit hash; staged file missing: {asm_path}"]
        hashes[src["id"]] = ps.sha256_file(asm_path)
    out_p = run_dir / AUDIT_HASH_FILENAME
    ps.save_json_atomic(out_p, {"hashes": hashes})
    msgs.append(f"AUDIT HASHES RECORDED: {out_p} ({len(hashes)} file(s))")
    return True, msgs


def _verify_audit_hashes_if_present(run_dir: Path, manifest: dict, force: bool) -> tuple[bool, str | None]:
    hash_p = run_dir / AUDIT_HASH_FILENAME
    if not hash_p.is_file() or force:
        return True, None
    rec = ps.load_json(hash_p).get("hashes", {})
    for src in manifest["sources"]:
        sid = src["id"]
        st_rel = _staged_rel_path(src)
        if not st_rel:
            return False, f"ERROR: source '{sid}' has no staged/assembled file in manifest.json"
        asm_path = run_dir / st_rel
        if not asm_path.is_file():
            return False, f"ERROR: staged file missing: {asm_path}"
        expected = rec.get(sid)
        if not expected:
            return False, (
                f"ABORT: source '{sid}' ('{st_rel}') is missing from {AUDIT_HASH_FILENAME}. "
                f"Re-run --write-audit-hashes and Phase 4 audit or pass --force."
            )
        actual = ps.sha256_file(asm_path)
        if actual != expected:
            return False, (
                f"ABORT: staged file '{st_rel}' changed after audit hash was recorded "
                f"(audited {expected[:12]}..., current {actual[:12]}...). Re-run Phase 4 audit or pass --force."
            )
    return True, None


def _check_staged_audit_gate(run_dir: Path, manifest: dict, force: bool) -> tuple[bool, str | None]:
    """Verify staged audit hashes and refuse apply/export when passport.json records audit_verdict=='FAIL'."""
    h_ok, h_err = _verify_audit_hashes_if_present(run_dir, manifest, force=force)
    if not h_ok:
        return False, h_err or "ERROR: audit hash check failed"
    if not force and (run_dir / "passport.json").is_file():
        try:
            if ps.load_json(run_dir / "passport.json").get("audit_verdict") == "FAIL":
                return False, "ABORT: passport.json records audit_verdict='FAIL'. Fix issues and re-audit (or pass --force)."
        except Exception:
            pass
    return True, None


def _default_backup_dir(manifest: dict, run_dir: Path) -> Path:
    """Choose a persistent, collision-free pre-apply backup directory outside `/tmp` and outside the repo."""
    env_root = os.environ.get("PAPER_ARCHITECT_BACKUP_DIR", "").strip()
    root = Path(env_root).expanduser() if env_root else (Path.home() / ".paper_architect_backups")
    draft_src = next((s for s in manifest.get("sources", []) if s.get("kind") == "draft"), None)
    raw_slug = Path(draft_src["original_path"]).parent.name if draft_src else "manuscript"
    slug = re.sub(r"[^A-Za-z0-9_-]+", "_", raw_slug).strip("_").lower()[:32] or "manuscript"
    ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    short = ps.sha256_bytes(f"{run_dir}:{time.time_ns()}".encode("utf-8"))[:8]
    return (root / f"{slug}_{ts}_{short}").resolve()


def _write_pre_apply_backup(
    run_dir: Path,
    manifest: dict,
    writes: list[tuple[Path, bytes]],
    backup_dir: Path,
    source_records: list[dict] | None = None,
) -> tuple[bool, list[str], Path | None, bool]:
    """
    Write private (0o700/0o600 on POSIX), SHA-256-verified copies of every live file about to be
    overwritten into `backup_dir` BEFORE any live file is modified.
    Returns `(ok, msgs, resolved_backup_dir, created_new_dir)`.
    """
    bk_dir = backup_dir.resolve()
    run_root = run_dir.resolve()
    if bk_dir == run_root or ps.is_rel_path(bk_dir, run_root):
        return (
            False,
            [f"ABORT: backup directory cannot be inside run_dir ({run_root}): {bk_dir}"],
            None,
            False,
        )
    for target, _ in writes:
        t_res = target.resolve()
        if ps.is_rel_path(t_res, bk_dir):
            return (
                False,
                [f"ABORT: backup directory cannot be the live manuscript directory or an ancestor of target {t_res}: {bk_dir}"],
                None,
                False,
            )
    if bk_dir.exists() and not bk_dir.is_dir():
        return False, [f"ABORT: backup path exists and is not a directory: {bk_dir}"], None, False
    if (bk_dir / BACKUP_MANIFEST_FILENAME).exists():
        return (
            False,
            [f"ABORT: refusing to overwrite existing backup snapshot ({bk_dir / BACKUP_MANIFEST_FILENAME}). Choose a fresh --backup-dir."],
            None,
            False,
        )
    if bk_dir.is_dir() and any(bk_dir.iterdir()):
        return (
            False,
            [f"ABORT: refusing to write backup snapshot into non-empty directory: {bk_dir}. Pass an empty or new --backup-dir."],
            None,
            False,
        )

    existed_before = bk_dir.exists()
    overwritten_entries: list[dict] = []
    created_entries: list[dict] = []
    try:
        bk_dir.mkdir(parents=True, exist_ok=True)
        if os.name != "nt":
            os.chmod(bk_dir, 0o700)
        records = source_records if source_records is not None else manifest["sources"]
        for idx, (src, (target, new_bytes)) in enumerate(zip(records, writes)):
            t_res = target.resolve()
            new_sha = ps.sha256_bytes(new_bytes)
            old_bytes: bytes | None = None
            if t_res.is_file():
                old_bytes = t_res.read_bytes()
            elif not src.get("is_new") and src.get("baseline_file"):
                # With --force after an external deletion of a non-new file, preserve its Phase-0 baseline copy
                base_p = run_dir / src["baseline_file"]
                if base_p.is_file():
                    old_bytes = base_p.read_bytes()
            if old_bytes is not None:
                old_sha = ps.sha256_bytes(old_bytes)
                safe_sid = re.sub(r"[^A-Za-z0-9_.-]+", "_", str(src["id"]))
                bk_name = f"{idx:02d}_{safe_sid}_{t_res.name}"
                bk_file = bk_dir / bk_name
                ps.atomic_write_bytes(bk_file, old_bytes, preserve_mode=False, mode=0o600)
                if ps.sha256_file(bk_file) != old_sha:
                    raise RuntimeError(f"backup SHA-256 verification failed for {bk_file}")
                overwritten_entries.append({
                    "source_id": src["id"],
                    "original_path": str(t_res),
                    "backup_file": bk_name,
                    "pre_apply_sha256": old_sha,
                    "applied_sha256": new_sha,
                    "size_bytes": len(old_bytes),
                })
            else:
                created_entries.append({
                    "source_id": src["id"],
                    "original_path": str(t_res),
                    "applied_sha256": new_sha,
                })
        ps.save_json_atomic(
            bk_dir / BACKUP_MANIFEST_FILENAME,
            {
                "version": 1,
                "created_at": ps.now_iso(),
                "run_dir": str(run_root),
                "overwritten_files": overwritten_entries,
                "created_files": created_entries,
            },
            preserve_mode=False,
            mode=0o600,
        )
    except Exception as exc:
        _cleanup_backup_dir(bk_dir, created_new=(not existed_before))
        return False, [f"ABORT: failed to create pre-apply backup in {bk_dir} (no live files modified): {exc}"], None, False

    extra = f", {len(created_entries)} new file(s) recorded" if created_entries else ""
    msgs = [
        f"BACKUP SAVED: {bk_dir} ({len(overwritten_entries)} overwritten file(s) backed up{extra})",
        f'RESTORE COMMAND: python3 "{Path(__file__).resolve()}" --restore-backup "{bk_dir}"',
    ]
    return True, msgs, bk_dir, (not existed_before)


def restore_backup(
    backup_dir: Path,
    force: bool = False,
    remove_created: bool = False,
) -> tuple[bool, list[str]]:
    """
    Standalone atomic rollback from a pre-apply backup snapshot (`backup_manifest.json`).
    Does not require `--run-dir`. Verifies backup SHA-256 hashes, refuses to overwrite
    newer post-apply manual edits unless `--force` is passed, rolls back cleanly on any
    partial error (including `--remove-created`), and synchronizes `passport.json` if present.
    """
    bk_dir = backup_dir.expanduser().resolve()
    man_p = bk_dir / BACKUP_MANIFEST_FILENAME
    if not man_p.is_file():
        return False, [f"ERROR: {BACKUP_MANIFEST_FILENAME} not found in {bk_dir}"]
    try:
        bman = ps.load_json(man_p)
    except Exception as exc:
        return False, [f"ERROR: failed to read {man_p}: {exc}"]
    if not isinstance(bman, dict):
        return False, [f"ERROR: malformed {BACKUP_MANIFEST_FILENAME} (expected JSON object)."]

    overwritten = bman.get("overwritten_files", [])
    created = bman.get("created_files", [])
    if not isinstance(overwritten, list) or not isinstance(created, list):
        return False, [f"ERROR: malformed {BACKUP_MANIFEST_FILENAME} (invalid file lists)."]

    restores: list[tuple[Path, bytes]] = []
    pre_restore_live: list[tuple[Path, bytes | None]] = []
    for entry in overwritten:
        if not isinstance(entry, dict) or not all(k in entry for k in ("source_id", "original_path", "backup_file")):
            return False, [f"ERROR: malformed overwritten_files entry in {BACKUP_MANIFEST_FILENAME}."]
        bk_file = (bk_dir / str(entry["backup_file"])).resolve()
        if not ps.is_rel_path(bk_file, bk_dir):
            return False, [f"ABORT: backup entry escapes backup directory: {entry['backup_file']}"]
        if not bk_file.is_file():
            return False, [f"ABORT: backup file missing: {bk_file}"]
        bk_bytes = bk_file.read_bytes()
        if ps.sha256_bytes(bk_bytes) != entry.get("pre_apply_sha256"):
            return False, [
                f"ABORT: backup file failed SHA-256 integrity check: {bk_file} "
                f"(expected {str(entry.get('pre_apply_sha256'))[:12]}..., got {ps.sha256_bytes(bk_bytes)[:12]}...)"
            ]
        target = Path(str(entry["original_path"])).resolve()
        if target.exists() and not target.is_file():
            return False, [f"ABORT: restore target exists and is not a regular file: {target}"]
        if target.is_file():
            live_bytes = target.read_bytes()
            if not force:
                cur_sha = ps.sha256_bytes(live_bytes)
                if cur_sha not in (entry.get("applied_sha256"), entry.get("pre_apply_sha256")):
                    return False, [
                        f"ABORT: live file was modified after --apply-staged: {target} "
                        f"(applied {str(entry.get('applied_sha256'))[:12]}..., current {cur_sha[:12]}...). "
                        f"Pass --force to overwrite post-apply edits."
                    ]
            pre_restore_live.append((target, live_bytes))
        else:
            pre_restore_live.append((target, None))
        restores.append((target, bk_bytes))

    to_remove: list[tuple[str, Path, bytes]] = []
    for entry in created:
        if not isinstance(entry, dict) or "original_path" not in entry:
            return False, [f"ERROR: malformed created_files entry in {BACKUP_MANIFEST_FILENAME}."]
    if remove_created:
        for entry in created:
            target = Path(str(entry["original_path"])).resolve()
            if not target.exists():
                continue
            if not target.is_file():
                return False, [f"ABORT: created target exists and is not a regular file: {target}"]
            cur_bytes = target.read_bytes()
            if not force:
                cur_sha = ps.sha256_bytes(cur_bytes)
                if cur_sha != entry.get("applied_sha256"):
                    return False, [
                        f"ABORT: newly created file was modified after --apply-staged: {target}. "
                        f"Pass --force to remove it anyway."
                    ]
            to_remove.append((str(entry.get("source_id", "new")), target, cur_bytes))

    msgs: list[str] = []
    unlinked: list[tuple[Path, bytes]] = []
    wrote_restores = False
    try:
        if restores:
            ps.atomic_write_batch(restores, preserve_mode=True)
            wrote_restores = True
        if remove_created:
            for sid, target, cur_bytes in to_remove:
                target.unlink()
                unlinked.append((target, cur_bytes))
    except ps.BatchRollbackError as exc:
        return False, msgs + [f"CRITICAL ERROR during restore (PARTIAL ROLLBACK FAILURE): {exc}"]
    except Exception as exc:
        # Roll back any unlinked created files AND any overwritten restores so restore is all-or-nothing
        rb_errors: list[str] = []
        for u_path, u_bytes in reversed(unlinked):
            try:
                ps.atomic_write_bytes(u_path, u_bytes, preserve_mode=False)
            except Exception as rb_exc:
                rb_errors.append(f"{u_path}: {rb_exc}")
        if wrote_restores:
            for r_path, prev_bytes in reversed(pre_restore_live):
                try:
                    if prev_bytes is None:
                        r_path.unlink(missing_ok=True)
                    else:
                        ps.atomic_write_bytes(r_path, prev_bytes, preserve_mode=True)
                except Exception as rb_exc:
                    rb_errors.append(f"{r_path}: {rb_exc}")
        if rb_errors:
            return False, msgs + [
                f"CRITICAL ERROR during restore (PARTIAL ROLLBACK FAILURE: {'; '.join(rb_errors)}): {exc}"
            ]
        return False, msgs + [f"ERROR during restore (rolled back cleanly): {exc}"]

    if restores:
        for entry, (target, _) in zip(overwritten, restores):
            msgs.append(f"RESTORED [{entry['source_id']}]: {target}")
    else:
        msgs.append("RESTORE: no overwritten files recorded in backup manifest.")

    if remove_created:
        for sid, target, _ in to_remove:
            msgs.append(f"REMOVED CREATED [{sid}]: {target}")
    else:
        for entry in created:
            target = Path(str(entry["original_path"])).resolve()
            if target.is_file():
                msgs.append(f"NOTE: newly created file left intact (pass --remove-created to delete): {target}")

    # Synchronize passport.json if the originating run_dir still exists and references this backup
    raw_run = bman.get("run_dir")
    if isinstance(raw_run, str) and raw_run:
        orig_run = Path(raw_run)
        if (orig_run / "passport.json").is_file():
            try:
                import passport as pp
                with pp._passport_lock(orig_run, exclusive=True):
                    pdata = pp.load_passport(orig_run)
                    known_bks = {pdata.get("backup_dir")} | set(pdata.get("backup_history") or [])
                    if pdata.get("applied") and str(bk_dir) in known_bks:
                        pdata["applied"] = False
                        pdata["phase"] = "phase_3_staged_locked"
                        pp.save_passport(orig_run, pdata)
                        msgs.append("PASSPORT UPDATED: restored -> phase=phase_3_staged_locked (applied=False)")
            except Exception:
                pass

    return True, msgs


def apply_staged(
    run_dir: Path,
    force: bool = False,
    backup: bool = True,
    backup_dir: Path | None = None,
    sync_companion_titles: bool = False,
    figure_spec_path: Path | None = None,
    cover_letter_path: Path | None = None,
    _scope_checked: bool = False,
) -> tuple[bool, list[str]]:
    manifest_p = run_dir / "manifest.json"
    if not manifest_p.is_file():
        return False, [f"ERROR: manifest.json not found in {run_dir}"]
    manifest = ps.load_json(manifest_p)
    rejected = _reject_audit_only(manifest, "--apply-staged")
    if rejected is not None:
        return rejected
    msgs: list[str] = []

    if manifest.get("run_mode", "architecture") == "surgical" and not force and not _scope_checked:
        s_ok, _s_rep, s_msgs = _run_scope_check(run_dir)
        msgs.extend(s_msgs)
        if not s_ok:
            msgs.append(
                "ABORT: defect_register scope check failed; refusing --apply-staged "
                "(fix out-of-scope edits, register/approve defects, or pass --force)."
            )
            return False, msgs

    g_ok, g_err = _check_staged_audit_gate(run_dir, manifest, force=force)
    if not g_ok:
        return False, msgs + [g_err or "ERROR: staged audit check failed"]

    # Pre-flight verification across ALL target files BEFORE writing ANY file
    writes: list[tuple[Path, bytes]] = []
    write_sources: list[dict] = []
    managed_targets: set[Path] = set()
    for src in manifest["sources"]:
        target = Path(src["original_path"]).resolve()
        st_rel = _staged_rel_path(src)
        if not st_rel:
            return False, [f"ERROR: source '{src['id']}' missing staged/assembled file in manifest.json"]
        asm_path = run_dir / st_rel
        if not asm_path.is_file():
            return False, [f"ERROR: staged assembled file missing: {asm_path} (run assemble first)"]
        if target.exists() and not target.is_file():
            return False, [f"ABORT: target path exists and is not a regular file: {target}"]
        if src.get("is_new"):
            if target.exists() and not force:
                return False, [
                    f"ABORT: new source target already exists on disk: {target}. Refusing to overwrite without --force."
                ]
        elif not target.exists():
            if not force:
                return False, [
                    f"ABORT: live target file missing on disk since Phase 0 split: {target}. "
                    f"Refusing to recreate silently; pass --force only after verifying."
                ]
        elif not force:
            cur_sha = ps.sha256_file(target)
            if cur_sha != src.get("baseline_sha256"):
                return False, [
                    f"ABORT: target file modified externally since Phase 0 split: {target} "
                    f"(baseline {str(src.get('baseline_sha256'))[:12]}..., current {cur_sha[:12]}...). "
                    f"Refusing to overwrite; pass --force only after manually reconciling."
                ]
        writes.append((target, asm_path.read_bytes()))
        write_sources.append(src)
        managed_targets.add(target)

    companion_sync_logs: list[str] = []
    companion_advisories: list[str] = []
    if sync_companion_titles:
        draft_src = next((s for s in manifest.get("sources", []) if s.get("kind") == "draft"), None)
        draft_dir = Path(draft_src["original_path"]).resolve().parent if draft_src else run_dir.parent

        fs_target: Path | None = None
        if figure_spec_path is not None:
            fs_target = figure_spec_path.expanduser().resolve()
            if not fs_target.is_file():
                return False, [f"ABORT: --figure-spec path not found or not a regular file: {fs_target}"]
            if fs_target in managed_targets:
                return False, [f"ABORT: --figure-spec path overlaps a managed manifest source: {fs_target}"]
        else:
            if manifest.get("figure_spec_path"):
                default_fs = Path(manifest["figure_spec_path"]).resolve()
                if default_fs.is_file() and default_fs not in managed_targets:
                    fs_target = default_fs
            else:
                fs_target = _find_companion_file(draft_dir, "FIGURE_SPEC.md", "figure_spec", exclude=managed_targets)

        cl_target: Path | None = None
        if cover_letter_path is not None:
            cl_target = cover_letter_path.expanduser().resolve()
            if not cl_target.is_file():
                return False, [f"ABORT: --cover-letter path not found or not a regular file: {cl_target}"]
            if cl_target in managed_targets:
                return False, [f"ABORT: --cover-letter path overlaps a managed manifest source: {cl_target}"]
        else:
            cl_target = _find_companion_file(draft_dir, "COVER_LETTER.md", "cover_letter", exclude=managed_targets)

        if fs_target is not None and cl_target is not None and fs_target == cl_target:
            return False, [f"ABORT: --figure-spec and --cover-letter resolve to the same file: {fs_target}"]

        h1_change, fig_changes = _collect_unlocked_title_changes(run_dir, manifest)
        if h1_change is not None or fig_changes:
            if fs_target is not None:
                orig_fs = ps.read_utf8_exact(fs_target)
                synced_fs, fs_updated = _sync_figure_spec_titles(orig_fs, h1_change, fig_changes)
                if synced_fs != orig_fs:
                    writes.append((fs_target, synced_fs.encode("utf-8")))
                    write_sources.append({
                        "id": "companion_figure_spec",
                        "kind": "companion",
                        "original_path": str(fs_target),
                        "is_new": False,
                    })
                    companion_sync_logs.append(
                        f"SYNCED COMPANION [companion_figure_spec]: {fs_target} ({', '.join(fs_updated)})"
                    )
            if cl_target is not None:
                orig_cl = ps.read_utf8_exact(cl_target)
                synced_cl, cl_updated = _sync_cover_letter_titles(orig_cl, h1_change, fig_changes)
                if synced_cl != orig_cl:
                    writes.append((cl_target, synced_cl.encode("utf-8")))
                    write_sources.append({
                        "id": "companion_cover_letter",
                        "kind": "companion",
                        "original_path": str(cl_target),
                        "is_new": False,
                    })
                    companion_sync_logs.append(
                        f"SYNCED COMPANION [companion_cover_letter]: {cl_target} ({', '.join(cl_updated)})"
                    )
            companion_advisories = _scan_stale_companion_artifacts(draft_dir, h1_change, fig_changes)

    saved_backup_dir: Path | None = None
    bk_created_new = False
    bk_msgs: list[str] = []
    if backup:
        dest_bk = backup_dir if backup_dir is not None else _default_backup_dir(manifest, run_dir)
        bk_ok, bk_msgs, saved_backup_dir, bk_created_new = _write_pre_apply_backup(
            run_dir, manifest, writes, dest_bk, source_records=write_sources
        )
        if not bk_ok:
            return False, bk_msgs

    try:
        ps.atomic_write_batch(writes, preserve_mode=True)
    except ps.BatchRollbackError as exc:
        # Rollback was incomplete — PRESERVE persistent backup so the user can recover live files!
        err_msgs = [f"CRITICAL ERROR during apply AND rollback failed: {exc}"]
        if saved_backup_dir is not None:
            err_msgs.append(f"PERSISTENT BACKUP PRESERVED AT: {saved_backup_dir}")
            err_msgs.append(f'RESTORE COMMAND: python3 "{Path(__file__).resolve()}" --restore-backup "{saved_backup_dir}" --force')
        return False, err_msgs
    except Exception as exc:
        if saved_backup_dir is not None:
            _cleanup_backup_dir(saved_backup_dir, created_new=bk_created_new)
        return False, [f"ERROR during apply (rolled back cleanly): {exc}"]

    msgs.extend(bk_msgs)
    for src, (target, _) in zip(write_sources, writes):
        if src.get("kind") == "companion":
            continue
        msgs.append(f"APPLIED [{src['id']}]: {target}")
    msgs.extend(companion_sync_logs)
    msgs.extend(companion_advisories)

    # Automatically synchronize passport.json on clean apply (preserving explicit Phase 4 audit_verdict!)
    if (run_dir / "passport.json").is_file():
        try:
            import passport as pp
            with pp._passport_lock(run_dir, exclusive=True):
                pdata = pp.load_passport(run_dir)
                pdata["phase"] = "applied"
                pdata["applied"] = True
                if saved_backup_dir is not None:
                    bk_s = str(saved_backup_dir)
                    pdata["backup_dir"] = bk_s
                    hist = pdata.setdefault("backup_history", [])
                    if isinstance(hist, list) and bk_s not in hist:
                        hist.append(bk_s)
                pp.save_passport(run_dir, pdata)
            msgs.append("PASSPORT UPDATED: phase=applied (applied=True)")
        except Exception as exc:
            msgs.append(f"WARNING: failed to auto-update passport.json: {exc}")

    return True, msgs


def export_staged(
    run_dir: Path,
    export_dir: Path,
    force: bool = False,
    _scope_checked: bool = False,
) -> tuple[bool, list[str]]:
    manifest_p = run_dir / "manifest.json"
    if not manifest_p.is_file():
        return False, [f"ERROR: manifest.json not found in {run_dir}"]
    manifest = ps.load_json(manifest_p)
    rejected = _reject_audit_only(manifest, "--export-staged")
    if rejected is not None:
        return rejected

    msgs: list[str] = []
    if manifest.get("run_mode", "architecture") == "surgical" and not force and not _scope_checked:
        s_ok, _s_rep, s_msgs = _run_scope_check(run_dir)
        msgs.extend(s_msgs)
        if not s_ok:
            msgs.append(
                "ABORT: defect_register scope check failed; refusing --export-staged "
                "(fix out-of-scope edits, register/approve defects, or pass --force)."
            )
            return False, msgs

    g_ok, g_err = _check_staged_audit_gate(run_dir, manifest, force=force)
    if not g_ok:
        return False, msgs + [g_err or "ERROR: staged audit check failed"]

    exp_res = export_dir.resolve()
    run_root = run_dir.resolve()
    if exp_res == run_root or ps.is_rel_path(exp_res, run_root):
        return False, [f"ABORT: --export-staged destination cannot be inside run_dir ({run_root}): {exp_res}"]
    for src in manifest["sources"]:
        orig_res = Path(src["original_path"]).resolve()
        if ps.is_rel_path(orig_res, exp_res) or ps.is_rel_path(exp_res, orig_res.parent):
            return False, [
                f"ABORT: --export-staged destination cannot be the live manuscript directory or overlap target {orig_res}: {exp_res}"
            ]
    if exp_res.exists() and not exp_res.is_dir():
        return False, [f"ABORT: --export-staged destination exists and is not a directory: {exp_res}"]

    # Pre-verify ALL staged assembled inputs exist BEFORE creating export_dir or writing any file
    planned: list[tuple[str, Path, Path]] = []
    basename_counts: dict[str, int] = {}
    for src in manifest["sources"]:
        b = src["basename"]
        basename_counts[b] = basename_counts.get(b, 0) + 1
    for src in manifest["sources"]:
        st_rel = _staged_rel_path(src)
        if not st_rel:
            return False, [f"ERROR: source '{src['id']}' missing staged/assembled file in manifest.json"]
        asm_path = run_dir / st_rel
        if not asm_path.is_file():
            return False, [f"ERROR: staged assembled file missing: {asm_path}"]
        b = src["basename"]
        out_name = f"{src['id']}_{b}" if basename_counts[b] > 1 else b
        planned.append((src["id"], asm_path, exp_res / out_name))

    exp_res.mkdir(parents=True, exist_ok=True)
    for sid, asm_path, dest in planned:
        shutil.copy2(asm_path, dest)
        msgs.append(f"EXPORTED [{sid}]: {dest}")

    return True, msgs


def main() -> int:
    ps.configure_utf8_stdio()
    ap = argparse.ArgumentParser(description="Assemble and safely apply split manuscript sections for paper-architect.")
    ap.add_argument("--run-dir", default=None, help="Run directory created by split_manuscript.py (required except with --restore-backup)")
    ap.add_argument("--verify-roundtrip", action="store_true", help="Verify byte-exact SHA-256 identity with baseline")
    ap.add_argument("--check-ledger", action="store_true", help="Verify transfer_ledger.json completeness and numeric arrival")
    ap.add_argument("--check-scope", action="store_true", help="Verify defect_register.py scope lock (no out-of-scope paragraph edits; auto-enforced in surgical mode on --write-audit-hashes / --export-staged / --apply-staged unless --force)")
    ap.add_argument("--write-audit-hashes", action="store_true", help="Record SHA-256 hashes of current staged assembled/ or staged/ files for Phase 4 -> apply lock")
    ap.add_argument("--apply-staged", action="store_true", help="Apply ALREADY-STAGED assembled/ or staged/ files back to live paths WITHOUT re-assembling (writes a persistent pre-apply backup first unless --no-backup)")
    ap.add_argument("--backup-dir", default=None, help="With --apply-staged, custom directory for the pre-apply backup snapshot (default: ~/.paper_architect_backups/<study>_<ts>_<hash>)")
    ap.add_argument("--no-backup", action="store_true", help="With --apply-staged, skip creating a persistent pre-apply backup snapshot")
    ap.add_argument("--restore-backup", default=None, help="Standalone restore from a pre-apply backup directory created by --apply-staged (no --run-dir required)")
    ap.add_argument("--remove-created", action="store_true", help="With --restore-backup, also delete unmodified newly created files recorded in backup_manifest.json")
    ap.add_argument("--force", action="store_true", help="With --write-audit-hashes / --apply-staged / --export-staged / --restore-backup, bypass scope, external modification, or audit-hash checks")
    ap.add_argument("--export-staged", default=None, help="Export ALREADY-STAGED assembled/ or staged/ files to a directory without re-assembling")
    ap.add_argument("--stage-verify-shadow", nargs="?", const="__DEFAULT__", default=None, help="Stage verify_shadow/<study_dir>/ with companions + exact staged files (no re-assembly)")
    ap.add_argument("--shadow-subdir", default=None, help="With --stage-verify-shadow, relative subdirectory path under verify_shadow/ (or custom shadow root) for multi-study verifier layouts (e.g. study_a or docs/study_a)")
    ap.add_argument("--sync-companion-titles", action="store_true", help="With --apply-staged, sync changed unlocked manuscript/figure titles into --figure-spec and --cover-letter inside the same backup & rollback envelope, plus run a non-destructive advisory scan of nearby render_figures.py / Source_Data_*.xlsx")
    ap.add_argument("--figure-spec", default=None, help="With --sync-companion-titles, explicit path to FIGURE_SPEC.md (default: manifest figure_spec_path or sibling FIGURE_SPEC.md)")
    ap.add_argument("--cover-letter", default=None, help="With --sync-companion-titles, explicit path to COVER_LETTER.md (default: sibling COVER_LETTER.md)")
    ap.add_argument("--write-revision-diff", nargs="?", const="__DEFAULT__", default=None, help="Write coauthor-friendly REVISION_DIFF.md (default: <run_dir>/REVISION_DIFF.md or custom path)")
    args = ap.parse_args()

    if args.restore_backup is not None:
        if (
            args.run_dir
            or args.backup_dir
            or args.no_backup
            or args.apply_staged
            or args.export_staged is not None
            or args.write_audit_hashes
            or args.verify_roundtrip
            or args.check_ledger
            or args.check_scope
            or args.stage_verify_shadow is not None
            or args.shadow_subdir is not None
            or args.sync_companion_titles
            or args.figure_spec is not None
            or args.cover_letter is not None
            or args.write_revision_diff is not None
        ):
            ap.error("--restore-backup must be run on its own (optional flags: --force, --remove-created)")
        r_ok, r_msgs = restore_backup(
            Path(args.restore_backup).expanduser().resolve(),
            force=args.force,
            remove_created=args.remove_created,
        )
        for m in r_msgs:
            print(m)
        return 0 if r_ok else 1

    if args.remove_created:
        ap.error("--remove-created can only be used with --restore-backup")
    if not args.run_dir:
        ap.error("--run-dir is required unless --restore-backup is specified")
    if args.backup_dir and args.no_backup:
        ap.error("--backup-dir cannot be combined with --no-backup")
    if (args.backup_dir or args.no_backup) and not args.apply_staged:
        ap.error("--backup-dir and --no-backup can only be used with --apply-staged")
    if args.sync_companion_titles and not args.apply_staged:
        ap.error("--sync-companion-titles can only be used with --apply-staged")
    if (args.figure_spec is not None or args.cover_letter is not None) and not args.sync_companion_titles:
        ap.error("--figure-spec and --cover-letter can only be used with --sync-companion-titles")
    if args.shadow_subdir is not None and args.stage_verify_shadow is None:
        ap.error("--shadow-subdir can only be used with --stage-verify-shadow")
    if args.export_staged is not None and not args.export_staged.strip():
        ap.error("--export-staged requires a non-empty directory path")
    if args.stage_verify_shadow is not None and args.stage_verify_shadow != "__DEFAULT__" and not args.stage_verify_shadow.strip():
        ap.error("--stage-verify-shadow requires a non-empty directory path when provided")

    # Reject mutually incompatible flag combinations that would bypass tamper locks or silently no-op
    if (args.apply_staged or args.export_staged is not None) and args.write_audit_hashes:
        ap.error("--apply-staged / --export-staged cannot be combined with --write-audit-hashes (record audit hashes BEFORE Phase 4 audit)")
    if args.verify_roundtrip and (
        args.apply_staged
        or args.export_staged is not None
        or args.write_audit_hashes
        or args.stage_verify_shadow is not None
        or args.shadow_subdir is not None
        or args.sync_companion_titles
        or args.write_revision_diff is not None
    ):
        ap.error("--verify-roundtrip cannot be combined with staged apply/export/hash/diff flags")

    diff_dest: Path | None = None
    if args.write_revision_diff is not None:
        diff_dest = None if args.write_revision_diff == "__DEFAULT__" else Path(args.write_revision_diff).expanduser().resolve()
        if diff_dest is not None and diff_dest.exists() and diff_dest.is_dir():
            print(f"ERROR: --write-revision-diff destination is a directory, not a file: {diff_dest}", file=sys.stderr)
            return 1

    run_dir = Path(args.run_dir).resolve()

    # Early fail-closed rejection for read-only 'audit-only' mode
    manifest_p = run_dir / "manifest.json"
    if manifest_p.is_file():
        try:
            m_peek = ps.load_json(manifest_p)
            rej = _reject_audit_only(m_peek, "assemble_manuscript.py")
            if rej is not None:
                for m in rej[1]:
                    print(m, file=sys.stderr)
                return 1
        except Exception:
            pass

    # Pure staged operations NEVER re-assemble over audited/renumbered assembled/ files!
    pure_staged_only = bool(
        args.apply_staged
        or args.export_staged is not None
        or args.write_audit_hashes
        or args.stage_verify_shadow is not None
        or args.write_revision_diff is not None
    )

    if not pure_staged_only:
        ok, msgs = assemble_and_verify(
            run_dir,
            verify_roundtrip=args.verify_roundtrip,
            check_ledger=args.check_ledger,
            check_scope=args.check_scope,
        )
        for m in msgs:
            print(m)
        return 0 if ok else 1

    if args.check_ledger:
        import transfer_ledger as tl
        l_ok, l_msgs = tl.verify_ledger(run_dir, use_assembled=True)
        for m in l_msgs:
            print(m)
        if not l_ok:
            return 1
    scope_already_checked = False
    if args.check_scope:
        sc_ok, _sc_rep, sc_msgs = _run_scope_check(run_dir)
        for m in sc_msgs:
            print(m)
        if not sc_ok:
            return 1
        scope_already_checked = True
    if args.write_audit_hashes:
        h_ok, h_msgs = write_audit_hashes(run_dir, force=args.force, _scope_checked=scope_already_checked)
        for m in h_msgs:
            print(m)
        if not h_ok:
            return 1
    if args.stage_verify_shadow is not None:
        sh_dest = None if args.stage_verify_shadow == "__DEFAULT__" else Path(args.stage_verify_shadow).resolve()
        s_ok, s_msgs = stage_verify_shadow(run_dir, sh_dest, shadow_subdir=args.shadow_subdir)
        for m in s_msgs:
            print(m)
        if not s_ok:
            return 1
    if args.export_staged is not None:
        e_ok, e_msgs = export_staged(
            run_dir,
            Path(args.export_staged).expanduser().resolve(),
            force=args.force,
            _scope_checked=scope_already_checked,
        )
        for m in e_msgs:
            print(m)
        if not e_ok:
            return 1
    if args.apply_staged:
        bk_dest = Path(args.backup_dir).expanduser().resolve() if args.backup_dir else None
        fs_opt = Path(args.figure_spec).expanduser().resolve() if args.figure_spec else None
        cl_opt = Path(args.cover_letter).expanduser().resolve() if args.cover_letter else None
        a_ok, a_msgs = apply_staged(
            run_dir,
            force=args.force,
            backup=(not args.no_backup),
            backup_dir=bk_dest,
            sync_companion_titles=args.sync_companion_titles,
            figure_spec_path=fs_opt,
            cover_letter_path=cl_opt,
            _scope_checked=scope_already_checked,
        )
        for m in a_msgs:
            print(m)
        if not a_ok:
            return 1
    if args.write_revision_diff is not None:
        d_ok, d_msgs = write_revision_diff(run_dir, diff_dest)
        for m in d_msgs:
            print(m)
        if not d_ok:
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
