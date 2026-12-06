#!/usr/bin/env python3
"""
Deterministic, bijection-verified sequential renumberer for `paper-architect`.

Run strictly AFTER Phase 3 `chief-editor` edits settle (and BEFORE Phase 4
`integrity-auditor` + `assemble_manuscript.py --write-audit-hashes`) when
coordinated sequential renumbering was approved at Gate 1/2.

Capabilities & Hard Safety Guards:
  1. `--renumber-citations`:
     - Scans `draft.md` aligned 100% with `check_integrity.py` (masking YAML
       frontmatter, code fences, multi-backtick inline code, `$...$`/`$$...$$`
       math spans, HTML comments, URLs, Markdown links, ref-style links
       `[text][N]`, ref defs, and `## References`, using 60-char CI lookbehind).
     - Rewrites BOTH before AND after an embedded `## References` section.
     - Parses all numbered reference formats (`1.`, `1\.`, `1)`, `[1]`, `[1].`,
       `**1.**`, `- 1.`), preserving each entry's prefix style.
     - Fails closed if thematic H2/H3 headings sit inside `REFERENCES.md`
       (unless `--flatten-ref-headings`), if `entries == {}`, on duplicate ref
       IDs, or if any cited ID is missing from the reference list.
     - Syncs `--supp` and `--also-sync` files (including uncited-ref tail shifts).
     - Asserts 100% citation-to-reference-body bijection before writing atomically.
  2. `--renumber-supp-notes`:
     - Uses `check_integrity.py`'s guarded `XREF_PLURAL_RE`/`XREF_SINGULAR_RE`
       (never corrupting prose numbers like `"In Supplementary Note 2, 12,400 phages..."`).
     - Supports `Supplementary Note` / `Supp. Note` / optional `S` prefix (`S1`),
       sorted `"and"` lists, H2 & H3 Note headings, deterministic tail IDs for
       unmentioned Notes (zero collisions), and mandatory Note-body bijection
       verification across `draft.md` and `--supp`.
"""
from __future__ import annotations

import argparse
import os
import re
import shutil
import sys
import tempfile
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import check_integrity as ci

# Matches numbered reference entries at line start: `1. `, `1\. `, `1) `, `[1] `, `[1]. `, `**1.** `, `- 1. `, etc.
REF_ENTRY_LINE_RE = re.compile(
    r"^(?P<lead>[ \t]*(?:[-*]\s+)?(?:\*{0,2}))"
    r"(?P<open>\[?)(?P<num>\d{1,4})(?P<close>\]\.?|\\\.|[.)])"
    r"(?P<trail>(?:\*{0,2})[ \t]+)(?=\S)"
)

SUPP_NOTE_HEADING_RE = re.compile(
    r"^(?P<hashes>#{2,3}\s+)(?P<emph>(?:\*{1,2}|_{1,2})?)"
    r"(?P<prefix>(?i:(?:Supplementary|Supporting|Supp\.?)\s+Note\s+))"
    r"(?P<sflag>S?)(?P<num>\d+)\b(?P<rest>.*)$"
)


def read_utf8_exact(path: Path) -> str:
    return path.read_bytes().decode("utf-8")


def _detect_eol(text: str) -> str:
    return "\r\n" if "\r\n" in text else "\n"


def _atomic_write_batch(updates: list[tuple[Path, str]]) -> None:
    """Write multiple files atomically via temp files in target dirs with rollback on failure."""
    backups: list[tuple[Path, bytes, int]] = []
    try:
        for path, new_text in updates:
            old_bytes = path.read_bytes()
            old_mode = path.stat().st_mode
            fd, tmp_name = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.rn_", suffix=".tmp")
            os.close(fd)
            tmp_p = Path(tmp_name)
            try:
                tmp_p.write_bytes(new_text.encode("utf-8"))
                os.chmod(tmp_p, old_mode)
                os.replace(tmp_p, path)
            except Exception:
                tmp_p.unlink(missing_ok=True)
                raise
            backups.append((path, old_bytes, old_mode))
    except Exception:
        for path, old_bytes, old_mode in reversed(backups):
            try:
                path.write_bytes(old_bytes)
                os.chmod(path, old_mode)
            except Exception:
                pass
        raise


def _merge_spans(spans: list[tuple[int, int]]) -> list[tuple[int, int]]:
    if not spans:
        return []
    spans.sort()
    merged = [spans[0]]
    for st, en in spans[1:]:
        if st <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], en))
        else:
            merged.append((st, en))
    return merged


def _protected_spans(text: str) -> list[tuple[int, int]]:
    """Return sorted merged char spans matching check_integrity.py guards (YAML, fences, code, math, HTML comments, links, URLs, ref-style links)."""
    spans: list[tuple[int, int]] = []
    m_yaml = ci.YAML_FRONTMATTER_RE.match(text)
    if m_yaml:
        spans.append((m_yaml.start(), m_yaml.end()))
    for pat in (
        ci.CODE_FENCE_RE,
        ci.HTML_COMMENT_RE,
        ci.MD_IMAGE_RE,
        ci.MD_LINK_RE,
        ci.MD_REF_DEF_RE,
        ci.BARE_URL_RE,
    ):
        for m in pat.finditer(text):
            spans.append((m.start(), m.end()))
    # Multi-backtick inline code AND `$...$` / `$$...$$` math spans
    for st, en in ci._code_and_math_spans(text):
        spans.append((st, en))
    # Reference-style Markdown links `[text][N]` when `[N]: url` exists in document
    ref_def_ids = {int(m.group(1)) for m in ci.MD_REF_DEF_RE.finditer(text)}
    if ref_def_ids:
        for m in ci.MD_REF_LINK_RE.finditer(text):
            if int(m.group(1)) in ref_def_ids:
                spans.append((m.start(), m.end()))
    return _merge_spans(spans)


def _in_spans(pos: int, spans: list[tuple[int, int]]) -> bool:
    lo, hi = 0, len(spans) - 1
    while lo <= hi:
        mid = (lo + hi) // 2
        st, en = spans[mid]
        if st <= pos < en:
            return True
        if pos < st:
            hi = mid - 1
        else:
            lo = mid + 1
    return False


def _find_embedded_refs_span(text: str) -> tuple[int, int] | None:
    """Locate an embedded `## References` section inside draft.md, skipping YAML, fences, and HTML comments."""
    lines = text.splitlines(keepends=True)
    offsets: list[int] = []
    cur = 0
    for ln in lines:
        offsets.append(cur)
        cur += len(ln)

    start_idx = 0
    if lines and re.match(r"^---[ \t]*\r?$", lines[0].lstrip("\ufeff")):
        for i in range(1, len(lines)):
            if re.match(r"^(?:---|\.\.\.)[ \t]*\r?$", lines[i]):
                start_idx = i + 1
                break

    fence_char: str | None = None
    in_comment = False
    ref_start_line: int | None = None
    ref_level = 2

    for idx in range(start_idx, len(lines)):
        s = lines[idx].rstrip("\r\n")
        if idx == 0:
            s = s.lstrip("\ufeff")
        if in_comment:
            if "-->" in ci._mask_inline_code(s):
                in_comment = False
            continue
        toggled, fence_char = ci._fence_toggle(s, fence_char)
        if toggled or fence_char is not None:
            continue
        masked = ci._mask_inline_code(s)
        if "<!--" in masked and "-->" not in masked:
            in_comment = True
            continue
        m_h = re.match(r"^(#{1,6})\s+(.+?)\s*$", s)
        if m_h:
            lvl = len(m_h.group(1))
            title = ci._clean_heading_text(re.sub(r"\s+#+\s*$", "", m_h.group(2)))
            if ref_start_line is None and ci.REFERENCES_HEADING_RE.match(title):
                ref_start_line = idx
                ref_level = lvl
            elif ref_start_line is not None and lvl <= ref_level:
                return (offsets[ref_start_line], offsets[idx])
    if ref_start_line is not None:
        return (offsets[ref_start_line], len(text))
    return None


def _detect_cite_style(text: str, protected: list[tuple[int, int]]) -> tuple[str, str]:
    en_cnt = hy_cnt = sp_cnt = nosp_cnt = 0
    for m in ci.CITE_GROUP_RE.finditer(text):
        if _in_spans(m.start(), protected):
            continue
        grp = m.group(1)
        if ci._parse_valid_cite_group(grp, text[max(0, m.start() - 60) : m.start()], text[m.end() : m.end() + 24]) is None:
            continue
        en_cnt += grp.count("–")
        hy_cnt += grp.count("-")
        sp_cnt += grp.count(", ")
        nosp_cnt += len(re.findall(r",(?!\s)", grp))
    dash = "-" if hy_cnt > en_cnt else "–"
    sep = ", " if sp_cnt > nosp_cnt else ","
    return dash, sep


def _format_cite_nums(nums: list[int], range_dash: str, comma_sep: str) -> str:
    uniq = sorted(set(nums))
    if not uniq:
        return ""
    runs: list[str] = []
    st = prev = uniq[0]
    for n in uniq[1:]:
        if n == prev + 1:
            prev = n
        else:
            if prev - st >= 2:
                runs.append(f"{st}{range_dash}{prev}")
            elif prev == st + 1:
                runs.append(f"{st}{comma_sep}{prev}")
            else:
                runs.append(str(st))
            st = prev = n
    if prev - st >= 2:
        runs.append(f"{st}{range_dash}{prev}")
    elif prev == st + 1:
        runs.append(f"{st}{comma_sep}{prev}")
    else:
        runs.append(str(st))
    return comma_sep.join(runs)


def _iter_valid_citation_matches(
    text: str,
    exclude_span: tuple[int, int] | None = None,
) -> list[tuple[int, int, list[int]]]:
    protected = _protected_spans(text)
    if exclude_span is not None:
        protected = _merge_spans(protected + [exclude_span])
    out: list[tuple[int, int, list[int]]] = []
    for m in ci.CITE_GROUP_RE.finditer(text):
        if _in_spans(m.start(), protected):
            continue
        before = text[max(0, m.start() - 60) : m.start()]
        after = text[m.end() : m.end() + 24]
        nums = ci._parse_valid_cite_group(m.group(1), before, after)
        if nums is not None:
            out.append((m.start(), m.end(), nums))
    return out


def _rewrite_citations_in_text(
    text: str,
    perm: dict[int, int],
    exclude_span: tuple[int, int] | None = None,
) -> tuple[str, list[tuple[list[int], list[int]]]]:
    protected = _protected_spans(text)
    if exclude_span is not None:
        protected = _merge_spans(protected + [exclude_span])
    range_dash, comma_sep = _detect_cite_style(text, protected)
    matches = _iter_valid_citation_matches(text, exclude_span=exclude_span)

    out_parts: list[str] = []
    last = 0
    trace: list[tuple[list[int], list[int]]] = []
    for st, en, old_nums in matches:
        new_nums = [perm.get(n, n) for n in old_nums]
        out_parts.append(text[last:st])
        out_parts.append(f"[{_format_cite_nums(new_nums, range_dash, comma_sep)}]")
        last = en
        trace.append((old_nums, sorted(set(new_nums))))
    out_parts.append(text[last:])
    return "".join(out_parts), trace


def _parse_reference_entries(
    refs_text: str,
) -> tuple[str, str, dict[int, tuple[str, str, str]], list[int], list[int], list[str]]:
    """
    Parse numbered reference entries across all standard formats (`1.`, `1\\.`, `1)`, `[1]`, `**1.**`, `- 1.`).
    Returns: (preamble, footer, entries, orig_order, duplicates, internal_headings)
    where entries[num] = (prefix_before_num, suffix_after_num, stripped_body_text).
    """
    lines = refs_text.splitlines(keepends=True)
    bom = "\ufeff" if (lines and lines[0].startswith("\ufeff")) else ""
    entry_starts: list[tuple[int, int, str, str, str]] = []  # (line_idx, num, pre_num, post_num, first_body)
    fence_char: str | None = None
    in_comment = False

    for idx, raw in enumerate(lines):
        s = raw.rstrip("\r\n")
        if idx == 0 and bom:
            s = s[1:]
        if in_comment:
            if "-->" in ci._mask_inline_code(s):
                in_comment = False
            continue
        toggled, fence_char = ci._fence_toggle(s, fence_char)
        if toggled or fence_char is not None:
            continue
        masked = ci._mask_inline_code(s)
        if "<!--" in masked and "-->" not in masked:
            in_comment = True
            continue
        m = REF_ENTRY_LINE_RE.match(s)
        if m:
            num = int(m.group("num"))
            if 1 <= num <= 2000:
                pre_num = m.group("lead") + m.group("open")
                post_num = m.group("close") + m.group("trail")
                rest = s[m.end() :]
                entry_starts.append((idx, num, pre_num, post_num, rest))

    if not entry_starts:
        return refs_text, "", {}, [], [], []

    first_line = entry_starts[0][0]
    preamble = bom if first_line == 0 else "".join(lines[:first_line])
    entries: dict[int, tuple[str, str, str]] = {}
    orig_order: list[int] = []
    duplicates: list[int] = []
    internal_headings: list[str] = []
    footer_start = len(lines)

    for i, (st_ln, num, pre_num, post_num, first_body) in enumerate(entry_starts):
        next_st = entry_starts[i + 1][0] if i + 1 < len(entry_starts) else len(lines)
        body_lines = [first_body]
        # Scan continuation lines until blank+heading/HR/footer or next entry
        j = st_ln + 1
        while j < next_st:
            s = lines[j].rstrip("\r\n")
            if re.match(r"^#{1,6}\s+", s):
                if i + 1 < len(entry_starts):
                    internal_headings.append(s.strip())
                else:
                    footer_start = j
                break
            if ci._HR_RE.match(s.strip()):
                if i + 1 == len(entry_starts):
                    footer_start = j
                break
            if not s.strip():
                # Look ahead past blank lines for a heading, HR, or footer note after the last entry
                k = j
                while k < next_st and not lines[k].strip():
                    k += 1
                if k == next_st:
                    if i + 1 == len(entry_starts):
                        footer_start = j
                    break
                nxt_s = lines[k].rstrip("\r\n")
                if re.match(r"^#{1,6}\s+", nxt_s):
                    if i + 1 < len(entry_starts):
                        internal_headings.append(nxt_s.strip())
                    else:
                        footer_start = j
                    break
                if ci._HR_RE.match(nxt_s.strip()):
                    if i + 1 == len(entry_starts):
                        footer_start = j
                    break
                if i + 1 == len(entry_starts):
                    footer_start = j
                    break
            body_lines.append(s)
            j += 1

        body_clean = "\n".join(body_lines).strip()
        if num in entries:
            duplicates.append(num)
        else:
            entries[num] = (pre_num, post_num, body_clean)
            orig_order.append(num)

    footer = "".join(lines[footer_start:]) if footer_start < len(lines) else ""
    return preamble, footer, entries, orig_order, duplicates, internal_headings


def _reorder_references_text(
    refs_text: str,
    perm: dict[int, int],
    flatten_headings: bool,
) -> tuple[bool, str, dict[int, str], dict[int, int], list[int], str | None]:
    """
    Reorder reference entries according to `perm` (old_id -> new_id).
    Returns: (ok, new_refs_text, new_ref_bodies, full_perm, uncited, error_msg)
    """
    eol = _detect_eol(refs_text)
    preamble, footer, entries, orig_order, duplicates, internal_headings = _parse_reference_entries(refs_text)
    if not entries:
        return False, refs_text, {}, dict(perm), [], "ERROR: failed to parse any numbered reference entries (refusing to desync draft vs references)."
    if duplicates:
        return False, refs_text, {}, dict(perm), [], f"ERROR: duplicate reference numbers in reference list: {duplicates}."
    if internal_headings and not flatten_headings:
        return (
            False,
            refs_text,
            {},
            dict(perm),
            [],
            f"ERROR: reference list contains thematic subheadings ({internal_headings[:3]}) that cannot be safely reordered without flattening. "
            f"Pass --flatten-ref-headings only if you explicitly want a flat sequential list.",
        )

    missing_cited = sorted(k for k in perm if k not in entries)
    if missing_cited:
        return (
            False,
            refs_text,
            {},
            dict(perm),
            [],
            f"ERROR: in-text cited reference ID(s) missing from reference list: {missing_cited}.",
        )

    # Detect whether entries are separated by blank lines in original text
    blank_sep = bool(re.search(r"(?:\r?\n){2,}", refs_text[len(preamble) : len(refs_text) - len(footer)].strip()))
    entry_sep = (eol + eol) if blank_sep else eol

    full_perm = dict(perm)
    inv_perm: dict[int, int] = {new_id: old_id for old_id, new_id in perm.items()}
    used_old: set[int] = set()
    new_entries: dict[int, str] = {}
    formatted_items: list[str] = []

    for new_id in sorted(inv_perm.keys()):
        old_id = inv_perm[new_id]
        used_old.add(old_id)
        pre_num, post_num, body_clean = entries[old_id]
        body_out = body_clean.replace("\n", eol)
        formatted_items.append(f"{pre_num}{new_id}{post_num}{body_out}")
        new_entries[new_id] = body_clean

    uncited = [n for n in orig_order if n not in used_old]
    next_id = (max(inv_perm.keys()) + 1) if inv_perm else 1
    for old_id in uncited:
        full_perm[old_id] = next_id
        pre_num, post_num, body_clean = entries[old_id]
        body_out = body_clean.replace("\n", eol)
        formatted_items.append(f"{pre_num}{next_id}{post_num}{body_out}")
        new_entries[next_id] = body_clean
        next_id += 1

    body_joined = entry_sep.join(formatted_items) + eol
    if footer:
        if not footer.startswith(eol) and not body_joined.endswith(eol + eol):
            body_joined += eol
    new_refs_text = preamble + body_joined + footer
    return True, new_refs_text, new_entries, full_perm, uncited, None


def renumber_citations(
    draft_path: Path,
    refs_path: Path | None,
    supp_paths: list[Path],
    also_sync: list[Path],
    dry_run: bool,
    flatten_ref_headings: bool,
    allow_no_refs_file: bool,
) -> tuple[bool, list[str]]:
    msgs: list[str] = []
    draft_text = read_utf8_exact(draft_path)
    emb_span = _find_embedded_refs_span(draft_text) if refs_path is None else None

    matches = _iter_valid_citation_matches(draft_text, exclude_span=emb_span)
    first_order: list[int] = []
    seen: set[int] = set()
    for _, _, nums in matches:
        for n in nums:
            if n not in seen:
                seen.add(n)
                first_order.append(n)

    if not first_order:
        return True, ["CITATIONS: no numeric citations found; nothing to renumber."]

    perm = {old_n: new_n for new_n, old_n in enumerate(first_order, start=1)}
    changed = {k: v for k, v in perm.items() if k != v}
    if not changed:
        return True, [f"CITATIONS: all {len(perm)} unique citations already in sequential 1..{len(perm)} order."]

    msgs.append(f"CITATIONS: renumbering {len(changed)}/{len(perm)} citation IDs into strict 1..{len(perm)} order.")
    sample_map = ", ".join(f"{k}->{v}" for k, v in list(changed.items())[:12])
    msgs.append(f"  Permutation sample: {sample_map}" + (" ..." if len(changed) > 12 else ""))

    if refs_path is not None:
        old_refs_text = read_utf8_exact(refs_path)
    elif emb_span is not None:
        old_refs_text = draft_text[emb_span[0] : emb_span[1]]
    else:
        if not allow_no_refs_file:
            return False, msgs + [
                "ERROR: neither --refs nor an embedded ## References section was found; refusing to renumber draft without reference list "
                "(pass --allow-no-refs-file only if intentional)."
            ]
        old_refs_text = None

    old_ref_bodies: dict[int, str] = {}
    new_ref_bodies: dict[int, str] = {}
    new_refs_text: str | None = None
    full_perm = dict(perm)

    if old_refs_text is not None:
        _, _, parsed_old, _, _, _ = _parse_reference_entries(old_refs_text)
        old_ref_bodies = {k: v[2] for k, v in parsed_old.items()}
        r_ok, new_refs_text, new_ref_bodies, full_perm, uncited, r_err = _reorder_references_text(
            old_refs_text,
            perm,
            flatten_headings=flatten_ref_headings,
        )
        if not r_ok:
            return False, msgs + [r_err or "ERROR: reference reordering failed."]
        if uncited:
            msgs.append(f"  WARNING: {len(uncited)} uncited reference(s) preserved at end of reference list: {uncited}")

    # Rewrite draft text (both before AND after embedded ## References if present!)
    if refs_path is None and emb_span is not None and new_refs_text is not None:
        rewritten_full, _ = _rewrite_citations_in_text(draft_text, full_perm, exclude_span=emb_span)
        # Re-locate embedded refs span inside rewritten_full to splice cleanly
        new_emb = _find_embedded_refs_span(rewritten_full)
        if new_emb is None:
            return False, msgs + ["ERROR: lost embedded ## References span during rewrite."]
        new_draft_text = rewritten_full[: new_emb[0]] + new_refs_text + rewritten_full[new_emb[1] :]
    else:
        new_draft_text, _ = _rewrite_citations_in_text(draft_text, full_perm)

    # Mandatory bijection self-test
    if old_ref_bodies:
        new_emb = _find_embedded_refs_span(new_draft_text) if (refs_path is None and emb_span is not None) else None
        new_matches = _iter_valid_citation_matches(new_draft_text, exclude_span=new_emb)
        if len(new_matches) != len(matches):
            return False, msgs + [f"ERROR: citation site count changed ({len(matches)} -> {len(new_matches)}); aborting."]
        for (_, _, old_ns), (_, _, new_ns) in zip(matches, new_matches):
            old_set = {old_ref_bodies[n] for n in old_ns}
            new_set = {new_ref_bodies[n] for n in new_ns}
            if old_set != new_set:
                return False, msgs + [f"ERROR: citation bijection mismatch ({old_ns} -> {new_ns}); aborting."]
        msgs.append(f"  BIJECTION VERIFIED: all {len(matches)} citation sites map to identical reference texts.")

    # Sync --supp files AND --also-sync companions using full_perm (covers uncited-in-draft tail shifts too!)
    sync_targets: list[Path] = []
    seen_sync: set[Path] = {draft_path.resolve()}
    if refs_path is not None:
        seen_sync.add(refs_path.resolve())
    for p in list(supp_paths) + list(also_sync):
        rp = p.resolve()
        if rp not in seen_sync:
            seen_sync.add(rp)
            sync_targets.append(p)

    pending_writes: list[tuple[Path, str]] = [(draft_path, new_draft_text)]
    if refs_path is not None and new_refs_text is not None:
        pending_writes.append((refs_path, new_refs_text))
    for cp in sync_targets:
        c_txt = read_utf8_exact(cp)
        c_emb = _find_embedded_refs_span(c_txt)
        if c_emb is not None:
            msgs.append(
                f"  SKIPPED citation sync for {cp.name}: independent ## References detected "
                f"(preventing Main-Text bibliography cross-contamination)."
            )
            continue
        c_new, _ = _rewrite_citations_in_text(c_txt, full_perm, exclude_span=None)
        if c_new != c_txt:
            pending_writes.append((cp, c_new))
            msgs.append(f"  Companion synced: {cp.name}")

    if dry_run:
        msgs.append("  [DRY-RUN] No files written.")
    else:
        _atomic_write_batch(pending_writes)
        msgs.append(f"  APPLIED citation renumbering cleanly across {len(pending_writes)} file(s).")
    return True, msgs


# ---------------------------------------------------------------------------
# Supplementary Note Renumbering (guarded via check_integrity XREF matchers)
# ---------------------------------------------------------------------------

def _iter_supp_note_xref_matches(
    text: str,
    exclude_span: tuple[int, int] | None = None,
) -> list[tuple[int, int, str, str, list[tuple[str, int]]]]:
    """
    Find guarded Supplementary Note / Supp. Note mentions using check_integrity's
    XREF_PLURAL_RE and XREF_SINGULAR_RE (never matching unrelated trailing numbers like `12,400 phages`).
    Returns list of (start, end, prefix_str, nums_spec_str, [(s_flag, num), ...]).
    """
    protected = _protected_spans(text)
    if exclude_span is not None:
        protected = _merge_spans(protected + [exclude_span])

    raw_hits: list[tuple[int, int, str, str, list[tuple[str, int]]]] = []
    occupied: list[tuple[int, int]] = []

    for pat in (ci.XREF_PLURAL_RE, ci.XREF_SINGULAR_RE):
        for m in pat.finditer(text):
            if _in_spans(m.start(), protected):
                continue
            prefix, nums_spec = ci._xref_match_parts(m)
            if ci.canonical_xref_prefix(prefix) != "Supplementary Note":
                continue
            # Avoid double-matching singular inside an already-matched plural span
            if any(st <= m.start() < en for st, en in occupied):
                continue
            # Expand `(s_flag, num)` pairs preserving optional `S` prefix (sticky across `S1, 2, and 3`)
            pairs: list[tuple[str, int]] = []
            sticky_s = ""
            for part in re.split(r"(?:,\s*(?:and\s+)?|\s+and\s+)", nums_spec):
                part = part.strip()
                if not part:
                    continue
                m_rng = re.match(r"^(S?)(\d+)\s*[–\-]\s*(S?)(\d+)$", part)
                if m_rng:
                    sf1, a, sf2, b = m_rng.group(1), int(m_rng.group(2)), m_rng.group(3), int(m_rng.group(4))
                    if sf1 or sf2:
                        sticky_s = sf1 or sf2
                    if a <= b:
                        sf = sf1 or sf2 or sticky_s
                        for n in range(a, b + 1):
                            pairs.append((sf, n))
                else:
                    m_one = re.match(r"^(S?)(\d+)$", part)
                    if m_one:
                        if m_one.group(1):
                            sticky_s = m_one.group(1)
                        pairs.append((m_one.group(1) or sticky_s, int(m_one.group(2))))
            if pairs:
                occupied.append((m.start(), m.end()))
                raw_hits.append((m.start(), m.end(), prefix, nums_spec, pairs))

    raw_hits.sort(key=lambda x: x[0])
    return raw_hits


def _extract_supp_note_headings(supp_text: str) -> dict[tuple[str, int], str]:
    """Return {(s_flag, num): normalized_heading_rest_and_body_fingerprint} for H2/H3 Supplementary Note blocks."""
    lines = supp_text.splitlines(keepends=True)
    fence_char: str | None = None
    in_comment = False
    blocks: list[tuple[int, int, str, int, str]] = []  # (line_idx, level, s_flag, num, rest)
    all_headings: list[tuple[int, int]] = []  # (line_idx, level) outside fences/HTML comments

    for idx, raw in enumerate(lines):
        s = raw.rstrip("\r\n")
        if idx == 0:
            s = s.lstrip("\ufeff")
        if in_comment:
            if "-->" in ci._mask_inline_code(s):
                in_comment = False
            continue
        toggled, fence_char = ci._fence_toggle(s, fence_char)
        if toggled or fence_char is not None:
            continue
        masked = ci._mask_inline_code(s)
        if "<!--" in masked and "-->" not in masked:
            in_comment = True
            continue
        mh = re.match(r"^(#{1,6})\s+", s)
        if mh:
            all_headings.append((idx, len(mh.group(1))))
        m_n = SUPP_NOTE_HEADING_RE.match(s)
        if m_n:
            lvl = len(m_n.group("hashes").strip())
            blocks.append((idx, lvl, m_n.group("sflag"), int(m_n.group("num")), m_n.group("rest").strip()))

    out: dict[tuple[str, int], str] = {}
    for st, lvl, sf, num, rest in blocks:
        # End at next real Markdown heading of level <= lvl (skipping fenced code & HTML comments)
        en = len(lines)
        for h_idx, h_lvl in all_headings:
            if h_idx > st and h_lvl <= lvl:
                en = h_idx
                break
        body_tail = "".join(lines[st + 1 : en]).strip()
        out[(sf, num)] = f"{rest}\n{body_tail}".strip()
    return out


def _format_note_list(pairs: list[tuple[str, int]], orig_spec: str) -> str:
    # Deduplicate & sort by numeric value while keeping s_flag
    uniq = sorted(set(pairs), key=lambda x: x[1])
    if len(uniq) == 1:
        return f"{uniq[0][0]}{uniq[0][1]}"
    dash = "-" if ("-" in orig_spec and "–" not in orig_spec) else "–"
    has_and = bool(re.search(r"\band\b", orig_spec))
    if len(uniq) == 2 and has_and and "," not in orig_spec:
        return f"{uniq[0][0]}{uniq[0][1]} and {uniq[1][0]}{uniq[1][1]}"
    # Compress consecutive runs of 3+
    runs: list[str] = []
    st_sf, st_n = uniq[0]
    prev_sf, prev_n = uniq[0]
    for sf, n in uniq[1:]:
        if n == prev_n + 1 and sf == prev_sf:
            prev_sf, prev_n = sf, n
        else:
            if prev_n - st_n >= 2:
                runs.append(f"{st_sf}{st_n}{dash}{prev_sf}{prev_n}")
            elif prev_n == st_n + 1:
                runs.append(f"{st_sf}{st_n}")
                runs.append(f"{prev_sf}{prev_n}")
            else:
                runs.append(f"{st_sf}{st_n}")
            st_sf, st_n = sf, n
            prev_sf, prev_n = sf, n
    if prev_n - st_n >= 2:
        runs.append(f"{st_sf}{st_n}{dash}{prev_sf}{prev_n}")
    elif prev_n == st_n + 1:
        runs.append(f"{st_sf}{st_n}")
        runs.append(f"{prev_sf}{prev_n}")
    else:
        runs.append(f"{st_sf}{st_n}")

    if len(runs) == 1:
        return runs[0]
    if has_and:
        if len(runs) == 2:
            return f"{runs[0]} and {runs[1]}"
        return ", ".join(runs[:-1]) + f", and {runs[-1]}"
    return ", ".join(runs)


def _rewrite_supp_notes_in_text(
    text: str,
    perm: dict[tuple[str, int], tuple[str, int]],
    exclude_span: tuple[int, int] | None = None,
) -> str:
    hits = _iter_supp_note_xref_matches(text, exclude_span=exclude_span)
    if not hits:
        return text
    parts: list[str] = []
    last = 0
    for st, en, prefix, spec, pairs in hits:
        orig_full = text[st:en]
        # Replace ONLY the trailing spec substring inside orig_full so spacing/prefix stay exact
        mapped = [perm.get(p, p) for p in pairs]
        new_spec = _format_note_list(mapped, spec)
        spec_pos = orig_full.rfind(spec)
        if spec_pos == -1:
            replacement = orig_full
        else:
            replacement = orig_full[:spec_pos] + new_spec + orig_full[spec_pos + len(spec) :]
        parts.append(text[last:st])
        parts.append(replacement)
        last = en
    parts.append(text[last:])
    return "".join(parts)


def _rewrite_and_reorder_supp_note_blocks(
    supp_text: str,
    perm: dict[tuple[str, int], tuple[str, int]],
) -> str:
    """Rewrite Supplementary Note H2/H3 headings & inline mentions, then reorder contiguous Note blocks into ascending order."""
    eol = _detect_eol(supp_text)
    double_eol = eol + eol

    # First rewrite Supplementary Note headings (including Supporting Note / case variants)
    # AND inline mentions in a single non-overlapping offset pass.
    raw_lines = supp_text.splitlines(keepends=True)
    heading_repls: list[tuple[int, int, str]] = []
    heading_spans: list[tuple[int, int]] = []
    offset = 0
    fence_char: str | None = None
    in_comment = False
    for idx, raw in enumerate(raw_lines):
        line_eol = raw[len(raw.rstrip("\r\n")) :]
        s = raw[: len(raw) - len(line_eol)]
        bom_pfx = ""
        if idx == 0 and s.startswith("\ufeff"):
            bom_pfx = "\ufeff"
            s = s[1:]
        if in_comment:
            if "-->" in ci._mask_inline_code(s):
                in_comment = False
        else:
            toggled, fence_char = ci._fence_toggle(s, fence_char)
            if not toggled and fence_char is None:
                masked = ci._mask_inline_code(s)
                if "<!--" in masked and "-->" not in masked:
                    in_comment = True
                else:
                    m_n = SUPP_NOTE_HEADING_RE.match(s)
                    if m_n:
                        old_k = (m_n.group("sflag"), int(m_n.group("num")))
                        new_sf, new_num = perm.get(old_k, old_k)
                        new_rest = _rewrite_supp_notes_in_text(m_n.group("rest"), perm)
                        new_line = (
                            f"{bom_pfx}{m_n.group('hashes')}{m_n.group('emph')}"
                            f"{m_n.group('prefix')}{new_sf}{new_num}{new_rest}{line_eol}"
                        )
                        heading_spans.append((offset, offset + len(raw)))
                        heading_repls.append((offset, offset + len(raw), new_line))
        offset += len(raw)

    body_hits = _iter_supp_note_xref_matches(supp_text)
    all_repls: list[tuple[int, int, str]] = list(heading_repls)
    for st, en, _prefix, spec, pairs in body_hits:
        if any(hst <= st < hen for hst, hen in heading_spans):
            continue
        orig_full = supp_text[st:en]
        mapped = [perm.get(p, p) for p in pairs]
        new_spec = _format_note_list(mapped, spec)
        spec_pos = orig_full.rfind(spec)
        replacement = orig_full if spec_pos == -1 else (orig_full[:spec_pos] + new_spec + orig_full[spec_pos + len(spec) :])
        all_repls.append((st, en, replacement))

    all_repls.sort(key=lambda x: x[0])
    if all_repls:
        parts: list[str] = []
        last = 0
        for st, en, repl in all_repls:
            parts.append(supp_text[last:st])
            parts.append(repl)
            last = en
        parts.append(supp_text[last:])
        rewritten = "".join(parts)
    else:
        rewritten = supp_text

    # Now reorder Note blocks at each heading level (H2 or H3) while preserving clean `\n\n` boundaries
    lines = rewritten.splitlines(keepends=True)
    fence_char = None
    in_comment = False

    for target_lvl in (2, 3):
        heading_starts: list[tuple[int, int, int | None]] = []  # (idx, lvl, note_num_or_None)
        fence_char = None
        in_comment = False
        for idx, raw in enumerate(lines):
            s = raw.rstrip("\r\n")
            if idx == 0:
                s = s.lstrip("\ufeff")
            if in_comment:
                if "-->" in ci._mask_inline_code(s):
                    in_comment = False
                continue
            toggled, fence_char = ci._fence_toggle(s, fence_char)
            if toggled or fence_char is not None:
                continue
            masked = ci._mask_inline_code(s)
            if "<!--" in masked and "-->" not in masked:
                in_comment = True
                continue
            mh = re.match(r"^(#{1,6})\s+", s)
            if mh:
                lvl = len(mh.group(1))
                if lvl <= target_lvl:
                    m_n = SUPP_NOTE_HEADING_RE.match(s) if lvl == target_lvl else None
                    note_num = int(m_n.group("num")) if m_n else None
                    heading_starts.append((idx, lvl, note_num))

        # Reorder within each contiguous parent group (delimited by lvl < target_lvl)
        note_positions = [i for i, (_, lvl, num) in enumerate(heading_starts) if lvl == target_lvl and num is not None]
        if len(note_positions) < 2:
            continue

        prefix = "".join(lines[: heading_starts[0][0]])
        blocks: list[tuple[int, int | None, str]] = []
        for i, (st, lvl, num) in enumerate(heading_starts):
            en = heading_starts[i + 1][0] if i + 1 < len(heading_starts) else len(lines)
            blocks.append((lvl, num, "".join(lines[st:en])))

        # Partition blocks into runs bounded by lvl < target_lvl
        out_blocks = list(blocks)
        run_indices: list[int] = []

        def flush_run() -> None:
            if len(run_indices) >= 2:
                sorted_run = sorted((blocks[idx] for idx in run_indices), key=lambda x: x[1] or 0)
                for pos, item in zip(run_indices, sorted_run):
                    out_blocks[pos] = item
            run_indices.clear()

        for i, (lvl, num, _) in enumerate(blocks):
            if lvl < target_lvl:
                flush_run()
            elif lvl == target_lvl and num is not None:
                run_indices.append(i)
        flush_run()

        # Rejoin ensuring clean blank-line separation between blocks (fixes EOF block lacking \n)
        rejoined_parts: list[str] = [prefix]
        for b_idx, (_, _, b_txt) in enumerate(out_blocks):
            if b_idx > 0 and rejoined_parts[-1]:
                prev = rejoined_parts[-1]
                if not prev.endswith(double_eol) and not b_txt.startswith(eol):
                    if prev.endswith(eol):
                        rejoined_parts.append(eol)
                    else:
                        rejoined_parts.append(double_eol)
            rejoined_parts.append(b_txt)
        rewritten = "".join(rejoined_parts)
        lines = rewritten.splitlines(keepends=True)

    return rewritten


def renumber_supp_notes(
    draft_path: Path,
    supp_paths: list[Path],
    also_sync: list[Path],
    dry_run: bool,
) -> tuple[bool, list[str]]:
    msgs: list[str] = []
    draft_text = read_utf8_exact(draft_path)
    emb_refs = _find_embedded_refs_span(draft_text)

    draft_hits = _iter_supp_note_xref_matches(draft_text, exclude_span=emb_refs)
    first_order: list[tuple[str, int]] = []
    seen: set[tuple[str, int]] = set()
    for _, _, _, _, pairs in draft_hits:
        for p in pairs:
            if p not in seen:
                seen.add(p)
                first_order.append(p)

    if not first_order:
        return True, ["SUPP NOTES: no Supplementary Note references found in draft."]

    # Discover all Note headings defined across --supp files so unmentioned Notes get collision-free tail IDs!
    old_note_bodies: dict[tuple[str, int], str] = {}
    defined_order: list[tuple[str, int]] = []
    for sp in supp_paths:
        bodies = _extract_supp_note_headings(read_utf8_exact(sp))
        for k, v in bodies.items():
            if k in old_note_bodies:
                return False, [f"ERROR: duplicate Supplementary Note heading {k[0]}{k[1]} across --supp files."]
            old_note_bodies[k] = v
            defined_order.append(k)

    # Preserve S-prefix convention consistently from first_order / defined_order
    all_keys = list(first_order)
    for k in sorted(defined_order, key=lambda x: x[1]):
        if k not in seen:
            seen.add(k)
            all_keys.append(k)

    perm: dict[tuple[str, int], tuple[str, int]] = {}
    for new_num, (sf, old_num) in enumerate(all_keys, start=1):
        perm[(sf, old_num)] = (sf, new_num)

    changed = {f"{k[0]}{k[1]}": f"{v[0]}{v[1]}" for k, v in perm.items() if k != v}
    if not changed:
        return True, [f"SUPP NOTES: all {len(perm)} Supplementary Notes already in sequential order."]

    msgs.append(f"SUPP NOTES: renumbering {len(changed)}/{len(perm)} Supplementary Notes: {changed}")

    new_draft = _rewrite_supp_notes_in_text(draft_text, perm, exclude_span=emb_refs)
    pending_writes: list[tuple[Path, str]] = [(draft_path, new_draft)]

    new_note_bodies: dict[tuple[str, int], str] = {}
    for sp in supp_paths:
        s_old = read_utf8_exact(sp)
        # Advisory check: if preamble (before first H2) lists Supplementary Notes (e.g. a TOC), warn to verify bullet order
        first_h2_m = re.search(r"(?m)^##\s+", s_old)
        if first_h2_m:
            pre_txt = s_old[: first_h2_m.start()]
            if _iter_supp_note_xref_matches(pre_txt):
                msgs.append(
                    f"  ADVISORY [{sp.name}]: preamble/TOC references Supplementary Note(s); "
                    f"labels were updated, please verify TOC bullet order matches reordered sections."
                )
        s_new = _rewrite_and_reorder_supp_note_blocks(s_old, perm)
        pending_writes.append((sp, s_new))
        # Extract rewritten Note bodies for bijection self-test
        for k, v in _extract_supp_note_headings(s_new).items():
            if k in new_note_bodies:
                return False, msgs + [f"ERROR: Supplementary Note collision produced duplicate Note {k[0]}{k[1]}; aborting."]
            new_note_bodies[k] = v

    # Mandatory Note-body bijection self-test!
    if old_note_bodies:
        new_draft_hits = _iter_supp_note_xref_matches(new_draft, exclude_span=_find_embedded_refs_span(new_draft))
        if len(new_draft_hits) != len(draft_hits):
            return False, msgs + [
                f"ERROR: Supplementary Note mention count changed ({len(draft_hits)} -> {len(new_draft_hits)}); aborting."
            ]
        for old_k, new_k in perm.items():
            if old_k in old_note_bodies:
                if new_k not in new_note_bodies:
                    return False, msgs + [f"ERROR: Supplementary Note {old_k} -> {new_k} vanished from Supplement; aborting."]
                # Normalize internal Note refs inside the body before comparing content identity
                expected_body = _rewrite_supp_notes_in_text(old_note_bodies[old_k], perm)
                if expected_body != new_note_bodies[new_k]:
                    return False, msgs + [f"ERROR: Supplementary Note {old_k} -> {new_k} body mismatch; aborting."]
        msgs.append(f"  NOTE BIJECTION VERIFIED: all {len(old_note_bodies)} Note definition(s) and {len(draft_hits)} draft mention(s) match 1-to-1.")

    for cp in also_sync:
        c_old = read_utf8_exact(cp)
        c_new = _rewrite_supp_notes_in_text(c_old, perm)
        if c_new != c_old:
            pending_writes.append((cp, c_new))
            msgs.append(f"  Companion synced: {cp.name}")

    if dry_run:
        msgs.append("  [DRY-RUN] No files written.")
    else:
        _atomic_write_batch(pending_writes)
        msgs.append(f"  APPLIED Supplementary Note renumbering cleanly across {len(pending_writes)} file(s).")
    return True, msgs


def main() -> int:
    for _stream in (sys.stdout, sys.stderr):
        if hasattr(_stream, "reconfigure"):
            try:
                _stream.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass
    ap = argparse.ArgumentParser(description="Deterministic, bijection-verified sequential renumberer for paper-architect.")
    ap.add_argument("--draft", required=True, help="Main manuscript draft path")
    ap.add_argument("--refs", default=None, help="External REFERENCES.md path (omit if references are embedded in draft)")
    ap.add_argument("--supp", action="append", default=[], help="Companion supplementary file(s)")
    ap.add_argument("--also-sync", action="append", default=[], help="Additional companion file(s) to sync (e.g. FIGURE_SPEC.md, COVER_LETTER.md)")
    ap.add_argument("--renumber-citations", action="store_true", help="Renumber numeric citations [1]..[N] + reference list")
    ap.add_argument("--renumber-supp-notes", action="store_true", help="Renumber Supplementary Note 1..N in Main-Text order")
    ap.add_argument("--flatten-ref-headings", action="store_true", help="Allow flattening thematic H2/H3 subheadings inside REFERENCES.md")
    ap.add_argument("--allow-no-refs-file", action="store_true", help="Allow citation renumbering without an external or embedded reference list")
    ap.add_argument("--dry-run", action="store_true", help="Preview permutation and verify bijection without editing files")
    args = ap.parse_args()

    if not args.renumber_citations and not args.renumber_supp_notes:
        ap.error("Specify at least one of --renumber-citations or --renumber-supp-notes")

    draft_path = Path(args.draft).resolve()
    refs_path = Path(args.refs).resolve() if args.refs else None
    supp_paths = [Path(p).resolve() for p in args.supp]
    also_sync = [Path(p).resolve() for p in args.also_sync]

    if args.renumber_citations:
        ok, msgs = renumber_citations(
            draft_path,
            refs_path,
            supp_paths,
            also_sync,
            dry_run=args.dry_run,
            flatten_ref_headings=args.flatten_ref_headings,
            allow_no_refs_file=args.allow_no_refs_file,
        )
        for m in msgs:
            print(m)
        if not ok:
            return 1

    if args.renumber_supp_notes:
        ok, msgs = renumber_supp_notes(draft_path, supp_paths, also_sync, dry_run=args.dry_run)
        for m in msgs:
            print(m)
        if not ok:
            return 1

    return 0


if __name__ == "__main__":
    sys.exit(main())
