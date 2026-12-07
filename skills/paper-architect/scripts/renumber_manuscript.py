#!/usr/bin/env python3
r"""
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
     - Syncs `--supp` and `--archive` files (including uncited-ref tail shifts).
     - Asserts 100% citation-to-reference-body bijection before writing atomically.
  2. `--renumber-supp-notes`:
     - Uses `check_integrity.py`'s guarded `XREF_PLURAL_RE`/`XREF_SINGULAR_RE`
       (never corrupting prose numbers like `"In Supplementary Note 2, 12,400 samples..."`).
     - Supports `Supplementary Note` / `Supp. Note` / optional `S` prefix (`S1`),
       sorted `"and"` lists, H2 & H3 Note headings, deterministic tail IDs for
       unmentioned Notes (zero collisions), and mandatory Note-body bijection
       verification across `draft.md` and `--supp`.
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import _pa_shared as ps
import check_integrity as ci

# Matches numbered reference entries at line start: `1. `, `1\. `, `1) `, `[1] `, `[1]. `, `**1.** `, `- 1. `, etc.
REF_ENTRY_LINE_RE = re.compile(
    r"^(?P<lead>[ \t]*(?:[-*]\s+)?(?:\*{0,2}))"
    r"(?P<open>\[?)(?P<num>\d{1,4})(?P<close>\]\.?|\\\.|[.)])"
    r"(?P<trail>(?:\*{0,2})[ \t]+)(?=\S)"
)

SUPP_NOTE_HEADING_RE = re.compile(
    r"^(?P<hashes>#{2,3}\s+)(?P<emph>(?:\*{1,2}|_{1,2})?)"
    r"(?P<prefix>(?i:(?:(?:Supplementary|Supporting|Supp\.?)\s+)?Note\s+))"
    r"(?P<sflag>S?)(?P<num>\d+)\b(?P<rest>.*)$"
)


def _write_utf8_batch(updates: list[tuple[Path, str]]) -> None:
    ps.atomic_write_batch([(p, txt.encode("utf-8")) for p, txt in updates], preserve_mode=True)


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


def _mask_spans_preserving_newlines(text: str, spans: list[tuple[int, int]]) -> str:
    if not spans:
        return text
    buf = list(text)
    for st, en in spans:
        for k in range(st, en):
            if buf[k] != "\n":
                buf[k] = " "
    return "".join(buf)


def _protected_spans(text: str, skip_yaml: bool = True) -> list[tuple[int, int]]:
    """Return sorted merged char spans matching check_integrity.py guards (YAML, fences, HTML comments, links, code, math)."""
    spans: list[tuple[int, int]] = []
    lines = text.splitlines(keepends=True)
    start_line = ps.yaml_frontmatter_end_line(lines) if skip_yaml else 0
    line_off = 0
    if start_line > 0:
        yaml_end = sum(len(lines[i]) for i in range(start_line))
        spans.append((0, yaml_end))
        line_off = yaml_end

    # Single-pass line state machine handles BOTH fences inside HTML comments AND HTML comments inside fences
    fence_char: str | None = None
    fence_start: int | None = None
    in_comment = False
    for idx in range(start_line, len(lines)):
        raw = lines[idx]
        s = raw.rstrip("\r\n")
        if idx == 0:
            s = s.lstrip("\ufeff")
        if fence_char is not None:
            _toggled, fence_char = ci._fence_toggle(s, fence_char)
            if fence_char is None and fence_start is not None:
                spans.append((fence_start, line_off + len(raw)))
                fence_start = None
            line_off += len(raw)
            continue
        if in_comment:
            c_spans, in_comment = ps.find_line_html_comment_spans(raw, True)
            for cst, cen in c_spans:
                spans.append((line_off + cst, line_off + cen))
            line_off += len(raw)
            continue
        toggled, fence_char = ci._fence_toggle(s, fence_char)
        if toggled:
            fence_start = line_off
            line_off += len(raw)
            continue
        if "<!--" in raw:
            c_spans, in_comment = ps.find_line_html_comment_spans(raw, False)
            for cst, cen in c_spans:
                spans.append((line_off + cst, line_off + cen))
        line_off += len(raw)
    if fence_start is not None:
        spans.append((fence_start, len(text)))

    no_fence_or_comment = _mask_spans_preserving_newlines(text, spans)
    inline_code_masked = ci._mask_inline_code(no_fence_or_comment, " ", preserve_len=True)
    # Match Markdown reference-link definitions BEFORE masking BARE_URL_RE so `[1]: https://...` stays protected
    ref_def_ids: set[int] = set()
    for m in ci.MD_REF_DEF_RE.finditer(inline_code_masked):
        spans.append((m.start(), m.end()))
        ref_def_ids.add(int(m.group(1)))
    if ref_def_ids:
        for m in ci.MD_REF_LINK_RE.finditer(inline_code_masked):
            if int(m.group(1)) in ref_def_ids:
                # Keep link label `[Supplementary Note 2]` editable; mask only the trailing `[N]` ref-link bracket
                brk_idx = inline_code_masked.rfind("[", m.start(), m.start(1))
                spans.append((brk_idx if brk_idx != -1 else m.start(), m.end()))
    for pat in (ci.MD_IMAGE_RE, ci.BARE_URL_RE):
        for m in pat.finditer(inline_code_masked):
            spans.append((m.start(), m.end()))
    for m in ci.MD_LINK_RE.finditer(inline_code_masked):
        # Keep link label `[Supplementary Note 2]` editable; mask only the `(#target)` URL suffix
        paren_idx = inline_code_masked.find("](", m.start(), m.end())
        if paren_idx != -1:
            spans.append((paren_idx + 1, m.end()))

    masked = _mask_spans_preserving_newlines(text, spans)
    for st, en in ci._code_and_math_spans(masked):
        spans.append((st, en))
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

    ref_start_line: int | None = None
    ref_level = 2
    for idx, _raw, s in ps.iter_markdown_lines(lines, ci._fence_toggle, skip_yaml=True):
        m_h = re.match(r"^(#{1,6})\s+(.+?)\s*$", s)
        if m_h:
            lvl = len(m_h.group(1))
            title = ci._clean_heading_text(ps.strip_closing_atx(m_h.group(2)))
            if ref_start_line is None and ci.REFERENCES_HEADING_RE.match(title):
                ref_start_line = idx
                ref_level = lvl
            elif ref_start_line is not None and lvl <= ref_level:
                return (offsets[ref_start_line], offsets[idx])
    if ref_start_line is not None:
        return (offsets[ref_start_line], len(text))
    return None


_RAW_NUMERIC_BRACKET_RE = re.compile(r"\[(\s*\d+(?:\s*[,;–\-]\s*\d+)*\s*)\](?!\()")


def _detect_cite_style(
    text: str,
    protected: list[tuple[int, int]],
    max_ref: int | None = None,
) -> tuple[str, str]:
    en_cnt = hy_cnt = sp_cnt = nosp_cnt = 0
    for m in ci.CITE_GROUP_RE.finditer(text):
        if _in_spans(m.start(), protected):
            continue
        grp = m.group(1)
        if ci._parse_valid_cite_group(
            grp,
            text[max(0, m.start() - 60) : m.start()],
            text[m.end() : m.end() + 24],
            max_ref=max_ref,
        ) is None:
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

    def flush(st: int, prev: int) -> None:
        if prev - st >= 2:
            runs.append(f"{st}{range_dash}{prev}")
        elif prev == st + 1:
            runs.append(f"{st}{comma_sep}{prev}")
        else:
            runs.append(str(st))

    st = prev = uniq[0]
    for n in uniq[1:]:
        if n == prev + 1:
            prev = n
        else:
            flush(st, prev)
            st = prev = n
    flush(st, prev)
    return comma_sep.join(runs)


def _iter_valid_citation_matches(
    text: str,
    exclude_span: tuple[int, int] | None = None,
    protected: list[tuple[int, int]] | None = None,
    max_ref: int | None = None,
) -> list[tuple[int, int, list[int]]]:
    if protected is None:
        protected = _protected_spans(text)
        if exclude_span is not None:
            protected = _merge_spans(protected + [exclude_span])
    out: list[tuple[int, int, list[int]]] = []
    for m in ci.CITE_GROUP_RE.finditer(text):
        if _in_spans(m.start(), protected):
            continue
        before = text[max(0, m.start() - 60) : m.start()]
        after = text[m.end() : m.end() + 24]
        nums = ci._parse_valid_cite_group(m.group(1), before, after, max_ref=max_ref)
        if nums is not None:
            out.append((m.start(), m.end(), nums))
    return out


def _find_unmapped_citation_like_brackets(
    text: str,
    mapped_spans: list[tuple[int, int]],
    protected: list[tuple[int, int]],
    max_ref: int | None,
) -> list[tuple[int, str, str]]:
    """
    Fail-closed coverage guard: return `(line_no, bracket, snippet)` for any numeric bracket
    outside `protected` that was NOT parsed as a citation group yet looks like a citation
    (all integers in `1..max_ref` and not an explicit non-citation thousands literal/array,
    padded bracket, math/CI/median interval, count-label bracket, or wide/reversed numeric range).
    """
    mapped_set = set(mapped_spans)
    limit = max_ref if max_ref is not None else 500
    suspicious: list[tuple[int, str, str]] = []
    for m in _RAW_NUMERIC_BRACKET_RE.finditer(text):
        if _in_spans(m.start(), protected) or (m.start(), m.end()) in mapped_set:
            continue
        grp = m.group(1)
        if not grp or grp[0].isspace() or grp[-1].isspace():
            continue
        before = text[max(0, m.start() - 60) : m.start()]
        after = text[m.end() : m.end() + 24]
        raw_nums = re.findall(r"\d+", grp)
        if not raw_nums or any(len(tok) > 4 or (len(tok) > 1 and tok.startswith("0")) for tok in raw_nums):
            continue
        vals = [int(tok) for tok in raw_nums]
        if any(v <= 0 or v > limit for v in vals):
            continue
        if ci._is_thousands_formatted_group(grp, before, max_ref=max_ref):
            continue
        if ci._is_non_citation_bracket_context(grp, vals, before, after):
            continue
        is_attached = bool(ci._WORD_ATTACHED_BEFORE_RE.search(before))
        parts = re.split(r"\s*[,;]\s*", grp.strip())
        has_non_cite_range = False
        for part in parts:
            rng = re.split(r"\s*[–\-]\s*", part)
            if len(rng) == 2 and rng[0].isdigit() and rng[1].isdigit():
                a, b = int(rng[0]), int(rng[1])
                if a >= b or (not is_attached and (b - a) > 50):
                    has_non_cite_range = True
                    break
        if has_non_cite_range:
            continue
        line_no = text[: m.start()].count("\n") + 1
        snippet = text[max(0, m.start() - 25) : min(len(text), m.end() + 25)].replace("\n", " ")
        suspicious.append((line_no, m.group(0), snippet))
    return suspicious


def _rewrite_citations_in_text(
    text: str,
    perm: dict[int, int],
    exclude_span: tuple[int, int] | None = None,
    max_ref: int | None = None,
) -> str:
    protected = _protected_spans(text)
    if exclude_span is not None:
        protected = _merge_spans(protected + [exclude_span])
    range_dash, comma_sep = _detect_cite_style(text, protected, max_ref=max_ref)
    matches = _iter_valid_citation_matches(text, protected=protected, max_ref=max_ref)

    out_parts: list[str] = []
    last = 0
    for st, en, old_nums in matches:
        new_nums = [perm.get(n, n) for n in old_nums]
        out_parts.append(text[last:st])
        out_parts.append(f"[{_format_cite_nums(new_nums, range_dash, comma_sep)}]")
        last = en
    out_parts.append(text[last:])
    return "".join(out_parts)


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
    raw_candidates: list[tuple[int, int, int, str, str, str]] = []  # (line_idx, indent, num, pre_num, post_num, first_body)

    for idx, raw, s in ps.iter_markdown_lines(lines, ci._fence_toggle, skip_yaml=False):
        m = REF_ENTRY_LINE_RE.match(s)
        if m:
            num = int(m.group("num"))
            if 1 <= num <= 2000:
                raw_no_eol = raw.rstrip("\r\n")
                if idx == 0:
                    raw_no_eol = raw_no_eol.lstrip("\ufeff")
                m_raw = REF_ENTRY_LINE_RE.match(raw_no_eol)
                use_m, use_line = (m_raw, raw_no_eol) if m_raw else (m, s)
                pre_num = use_m.group("lead") + use_m.group("open")
                post_num = use_m.group("close") + use_m.group("trail")
                lead_ws = re.match(r"^[ \t]*", pre_num)
                indent_len = len((lead_ws.group(0) if lead_ws else "").expandtabs(4))
                rest = use_line[use_m.end() :]
                raw_candidates.append((idx, indent_len, num, pre_num, post_num, rest))

    if not raw_candidates:
        return refs_text, "", {}, [], [], []

    # Guard against hard-wrapped continuation lines beginning with a year (`   1953. Vol 171...`
    # or flush-left 80-col wrapped `1995. J. R. Stat. Soc.`) or indented numbered sub-items while
    # preserving right-aligned lists (`  1.` .. `100.`).
    min_indent = min(c[1] for c in raw_candidates)
    entry_starts: list[tuple[int, int, str, str, str]] = []
    for idx, indent_len, num, pre_num, post_num, rest in raw_candidates:
        if entry_starts:
            prev_idx, prev_num, prev_pre, prev_post, _ = entry_starts[-1]
            prev_line_nonempty = idx > prev_idx and bool(lines[idx - 1].strip())
            if prev_line_nonempty:
                if num >= 1900 and num > prev_num + 10:
                    continue
                if indent_len >= min_indent + 2:
                    prev_prefix_len = len(f"{prev_pre}{prev_num}{prev_post}".expandtabs(4))
                    if num >= 1900 or indent_len >= prev_prefix_len:
                        continue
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

    def _record_boundary(boundary_s: str, scan_from: int, next_st: int, is_last: bool, break_at: int) -> bool:
        """Handle heading/HR boundary; returns True if caller should break."""
        nonlocal footer_start
        if re.match(r"^#{1,6}\s+", boundary_s):
            if is_last:
                footer_start = break_at
            else:
                internal_headings.append(boundary_s.strip())
            return True
        if ci._HR_RE.match(boundary_s.strip()):
            if is_last:
                footer_start = break_at
            else:
                for m_idx in range(scan_from, next_st):
                    ms = lines[m_idx].rstrip("\r\n")
                    if re.match(r"^#{1,6}\s+", ms):
                        internal_headings.append(ms.strip())
                        break
                else:
                    internal_headings.append(boundary_s.strip())
            return True
        return False

    for i, (st_ln, num, pre_num, post_num, first_body) in enumerate(entry_starts):
        next_st = entry_starts[i + 1][0] if i + 1 < len(entry_starts) else len(lines)
        is_last = i + 1 == len(entry_starts)
        body_lines = [first_body]
        j = st_ln + 1
        while j < next_st:
            s = lines[j].rstrip("\r\n")
            if _record_boundary(s, j + 1, next_st, is_last, j):
                break
            if not s.strip():
                k = j
                while k < next_st and not lines[k].strip():
                    k += 1
                if k == next_st:
                    if is_last:
                        footer_start = j
                    break
                nxt_s = lines[k].rstrip("\r\n")
                if _record_boundary(nxt_s, k + 1, next_st, is_last, j) or is_last:
                    if is_last:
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
    eol = ps.detect_eol(refs_text)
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
    dry_run: bool,
    flatten_ref_headings: bool,
    allow_no_refs_file: bool,
    archive_paths: list[Path] | None = None,
    staged_texts: dict[Path, str] | None = None,
    commit: bool = True,
) -> tuple[bool, list[str], dict[Path, str]]:
    msgs: list[str] = []
    cache = staged_texts or {}

    def _get(p: Path) -> str:
        rp = p.resolve()
        return cache[rp] if rp in cache else ps.read_utf8_exact(p)

    draft_text = _get(draft_path)
    emb_span = _find_embedded_refs_span(draft_text) if refs_path is None else None

    peek_refs_text: str | None = None
    if refs_path is not None:
        peek_refs_text = _get(refs_path)
    elif emb_span is not None:
        peek_refs_text = draft_text[emb_span[0] : emb_span[1]]
    old_max_ref: int | None = None
    if peek_refs_text is not None:
        _, _, peek_parsed, _, _, _ = _parse_reference_entries(peek_refs_text)
        if peek_parsed:
            old_max_ref = max(peek_parsed.keys())

    draft_protected = _protected_spans(draft_text)
    if emb_span is not None:
        draft_protected = _merge_spans(draft_protected + [emb_span])
    matches = _iter_valid_citation_matches(draft_text, protected=draft_protected, max_ref=old_max_ref)
    first_order: list[int] = []
    seen: set[int] = set()
    for _, _, nums in matches:
        for n in nums:
            if n not in seen:
                seen.add(n)
                first_order.append(n)

    eff_old_max = old_max_ref if old_max_ref is not None else (max(seen) if seen else None)
    unmapped_draft = _find_unmapped_citation_like_brackets(
        draft_text,
        [(st, en) for st, en, _ in matches],
        draft_protected,
        eff_old_max,
    )
    if unmapped_draft:
        details = "; ".join(f"L{ln} {brk} ({snip!r})" for ln, brk, snip in unmapped_draft[:5])
        return False, msgs + [
            f"ERROR: fail-closed bracket-coverage guard found {len(unmapped_draft)} unmapped citation-like bracket(s) "
            f"in {draft_path.name}: {details}; aborting to prevent silent partial renumbering."
        ], {}

    if not first_order:
        return True, ["CITATIONS: no numeric citations found; nothing to renumber."], {}

    perm = {old_n: new_n for new_n, old_n in enumerate(first_order, start=1)}
    changed = {k: v for k, v in perm.items() if k != v}
    if not changed:
        return True, [f"CITATIONS: all {len(perm)} unique citations already in sequential 1..{len(perm)} order."], {}

    msgs.append(f"CITATIONS: renumbering {len(changed)}/{len(perm)} citation IDs into strict 1..{len(perm)} order.")
    sample_map = ", ".join(f"{k}->{v}" for k, v in list(changed.items())[:12])
    msgs.append(f"  Permutation sample: {sample_map}" + (" ..." if len(changed) > 12 else ""))

    if refs_path is not None:
        old_refs_text = peek_refs_text
    elif emb_span is not None:
        old_refs_text = peek_refs_text
    else:
        if not allow_no_refs_file:
            return False, msgs + [
                "ERROR: neither --refs nor an embedded ## References section was found; refusing to renumber draft without reference list "
                "(pass --allow-no-refs-file only if intentional)."
            ], {}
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
            return False, msgs + [r_err or "ERROR: reference reordering failed."], {}
        if uncited:
            msgs.append(f"  WARNING: {len(uncited)} uncited reference(s) preserved at end of reference list: {uncited}")

    # Rewrite draft text (both before AND after embedded ## References if present!)
    if refs_path is None and emb_span is not None and new_refs_text is not None:
        rewritten_full = _rewrite_citations_in_text(draft_text, full_perm, exclude_span=emb_span, max_ref=old_max_ref)
        new_emb = _find_embedded_refs_span(rewritten_full)
        if new_emb is None:
            return False, msgs + ["ERROR: lost embedded ## References span during rewrite."], {}
        new_draft_text = rewritten_full[: new_emb[0]] + new_refs_text + rewritten_full[new_emb[1] :]
    else:
        new_draft_text = _rewrite_citations_in_text(draft_text, full_perm, max_ref=old_max_ref)

    # Mandatory bijection & fail-closed bracket-coverage self-test
    new_max_ref = max(new_ref_bodies.keys()) if new_ref_bodies else (max(full_perm.values()) if full_perm else None)
    if old_ref_bodies:
        new_emb = _find_embedded_refs_span(new_draft_text) if (refs_path is None and emb_span is not None) else None
        new_protected = _protected_spans(new_draft_text)
        if new_emb is not None:
            new_protected = _merge_spans(new_protected + [new_emb])
        new_matches = _iter_valid_citation_matches(new_draft_text, protected=new_protected, max_ref=new_max_ref)
        if len(new_matches) != len(matches):
            return False, msgs + [f"ERROR: citation site count changed ({len(matches)} -> {len(new_matches)}); aborting."], {}
        for (_, _, old_ns), (_, _, new_ns) in zip(matches, new_matches):
            old_set = {old_ref_bodies[n] for n in old_ns}
            new_set = {new_ref_bodies[n] for n in new_ns}
            if old_set != new_set:
                return False, msgs + [f"ERROR: citation bijection mismatch ({old_ns} -> {new_ns}); aborting."], {}
        unmapped_post = _find_unmapped_citation_like_brackets(
            new_draft_text,
            [(st, en) for st, en, _ in new_matches],
            new_protected,
            new_max_ref,
        )
        if unmapped_post:
            details = "; ".join(f"L{ln} {brk} ({snip!r})" for ln, brk, snip in unmapped_post[:5])
            return False, msgs + [
                f"ERROR: post-rewrite bracket-coverage guard found {len(unmapped_post)} unmapped citation-like bracket(s): "
                f"{details}; aborting."
            ], {}
        msgs.append(f"  BIJECTION VERIFIED: all {len(matches)} citation sites map to identical reference texts.")

    # Sync --supp and --archive files using full_perm (skipping any Supplement with its own independent ## References!)
    sync_targets: list[tuple[Path, bool]] = []
    seen_sync: set[Path] = {draft_path.resolve()}
    if refs_path is not None:
        seen_sync.add(refs_path.resolve())
    for p in supp_paths:
        rp = p.resolve()
        if rp not in seen_sync:
            seen_sync.add(rp)
            sync_targets.append((p, False))
    for p in (archive_paths or []):
        rp = p.resolve()
        if rp not in seen_sync:
            seen_sync.add(rp)
            sync_targets.append((p, True))

    pending_map: dict[Path, str] = {draft_path.resolve(): new_draft_text}
    if refs_path is not None and new_refs_text is not None:
        pending_map[refs_path.resolve()] = new_refs_text
    for cp, is_arch in sync_targets:
        c_txt = _get(cp)
        c_emb = _find_embedded_refs_span(c_txt)
        if not is_arch and c_emb is not None:
            msgs.append(
                f"  SKIPPED citation sync for {cp.name}: independent ## References detected "
                f"(preventing Main-Text bibliography cross-contamination)."
            )
            continue
        c_excl = c_emb if is_arch else None
        c_prot = _protected_spans(c_txt)
        if c_excl is not None:
            c_prot = _merge_spans(c_prot + [c_excl])
        c_matches = _iter_valid_citation_matches(c_txt, protected=c_prot, max_ref=old_max_ref)
        if not is_arch:
            unmapped_c = _find_unmapped_citation_like_brackets(
                c_txt,
                [(st, en) for st, en, _ in c_matches],
                c_prot,
                eff_old_max,
            )
            if unmapped_c:
                details = "; ".join(f"L{ln} {brk} ({snip!r})" for ln, brk, snip in unmapped_c[:5])
                return False, msgs + [
                    f"ERROR: fail-closed bracket-coverage guard found {len(unmapped_c)} unmapped citation-like bracket(s) "
                    f"in companion {cp.name}: {details}; aborting to prevent silently desyncing {cp.name}."
                ], {}
        c_ids = {n for _, _, ns in c_matches for n in ns}
        unmapped = sorted(n for n in c_ids if n not in full_perm)
        if unmapped:
            if not is_arch:
                return False, msgs + [
                    f"ERROR: companion {cp.name} shares the main bibliography but cites unmapped/missing citation ID(s) "
                    f"{unmapped}; aborting to prevent silently desyncing {cp.name} from renumbered references."
                ], {}
            msgs.append(
                f"  WARNING: SKIPPED citation sync for archive {cp.name}: citation ID(s) {unmapped} "
                f"were removed from live references (skipping rewrite prevents ID collision; original IDs preserved)."
            )
            continue
        c_new = _rewrite_citations_in_text(c_txt, full_perm, exclude_span=c_excl, max_ref=old_max_ref)
        if c_new != c_txt:
            pending_map[cp.resolve()] = c_new
            msgs.append(f"  {'Archive' if is_arch else 'Companion'} synced: {cp.name}")

    if commit:
        if dry_run:
            msgs.append("  [DRY-RUN] No files written.")
        else:
            _write_utf8_batch(list(pending_map.items()))
            msgs.append(f"  APPLIED citation renumbering cleanly across {len(pending_map)} file(s).")
    return True, msgs, pending_map


# ---------------------------------------------------------------------------
# Supplementary Note Renumbering (guarded via check_integrity XREF matchers)
# ---------------------------------------------------------------------------

def _is_supp_note_xref(prefix: str, nums_spec: str) -> bool:
    canon = ci.canonical_xref_prefix(prefix)
    if canon == "Supplementary Note":
        return True
    return canon == "Note" and nums_spec.lstrip().startswith(("S", "s"))


def _iter_supp_note_xref_matches(
    text: str,
    exclude_span: tuple[int, int] | None = None,
    skip_yaml: bool = True,
    unparsed_out: list[str] | None = None,
) -> list[tuple[int, int, str, str, list[tuple[str, int]]]]:
    """
    Find guarded Supplementary Note / Supp. Note / Note S1 mentions using check_integrity's
    XREF_PLURAL_RE and XREF_SINGULAR_RE (never matching unrelated trailing numbers like `12,400 samples`).
    Returns list of (start, end, prefix_str, nums_spec_str, [(s_flag, num), ...]).
    When `unparsed_out` is provided, records any unparseable Note spans (e.g. lettered `Note 2a`) so callers fail closed.
    """
    protected = _protected_spans(text, skip_yaml=skip_yaml)
    if exclude_span is not None:
        protected = _merge_spans(protected + [exclude_span])

    raw_hits: list[tuple[int, int, str, str, list[tuple[str, int]]]] = []
    occupied: list[tuple[int, int]] = []

    for pat in (ci.XREF_PLURAL_RE, ci.XREF_SINGULAR_RE):
        for m in pat.finditer(text):
            if _in_spans(m.start(), protected):
                continue
            prefix, nums_spec = ci._xref_match_parts(m)
            if not _is_supp_note_xref(prefix, nums_spec):
                continue
            # Avoid double-matching singular inside an already-matched plural span
            if any(st <= m.start() < en for st, en in occupied):
                continue
            # Expand `(s_flag, num)` pairs preserving optional `S` prefix (sticky across `S1, 2, and 3`).
            # Record unparseable spans (e.g. lettered `2a`, reversed `3–1`) so caller fails closed instead of silently desyncing!
            pairs: list[tuple[str, int]] = []
            sticky_s = ""
            parse_ok = True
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
                        parse_ok = False
                        break
                else:
                    m_one = re.match(r"^(S?)(\d+)$", part)
                    if m_one:
                        if m_one.group(1):
                            sticky_s = m_one.group(1)
                        pairs.append((m_one.group(1) or sticky_s, int(m_one.group(2))))
                    else:
                        parse_ok = False
                        break
            if parse_ok and pairs:
                occupied.append((m.start(), m.end()))
                raw_hits.append((m.start(), m.end(), prefix, nums_spec, pairs))
            elif unparsed_out is not None:
                occupied.append((m.start(), m.end()))
                unparsed_out.append(m.group(0))

    raw_hits.sort(key=lambda x: x[0])
    return raw_hits


def _match_raw_supp_note_heading(raw_no_eol: str) -> re.Match[str] | None:
    """Match a Supplementary Note (or `Note S1`) heading on a raw line while preserving leading/inline HTML comments."""
    m = re.match(
        r"^(?P<pre>(?:(?:(?!<!--).)*?-->[ \t]*)?(?:[ \t]*<!--.*?-->[ \t]*)*"
        r"#{2,3}[ \t]+(?:<!--.*?-->[ \t]*)*(?:\*{1,2}|_{1,2})?"
        r"(?i:(?:(?:Supplementary|Supporting|Supp\.?)\s+)?Note\s+))"
        r"(?P<sflag>S?)(?P<num>\d+)\b(?P<rest>.*)$",
        raw_no_eol,
    )
    if m and not m.group("sflag") and not re.search(r"(?:Supplementary|Supporting|Supp\.?)\s+Note\s+$", m.group("pre"), re.IGNORECASE):
        return None
    return m


def _match_clean_supp_note_heading(s: str) -> re.Match[str] | None:
    """Match a Supplementary Note (or `Note S1`) heading on a comment-stripped line."""
    m = SUPP_NOTE_HEADING_RE.match(s)
    if m and not m.group("sflag") and not re.match(r"(?:Supplementary|Supporting|Supp\.?)\s+", m.group("prefix"), re.IGNORECASE):
        return None
    return m


def _extract_supp_note_headings(supp_text: str) -> tuple[dict[tuple[str, int], str], list[tuple[str, int]]]:
    """Return `({(s_flag, num): normalized_heading_rest_and_body}, duplicate_keys)` for H2/H3 Supplementary Note blocks."""
    lines = supp_text.splitlines(keepends=True)
    blocks: list[tuple[int, int, str, int, str]] = []  # (line_idx, level, s_flag, num, raw_rest)
    all_headings: list[tuple[int, int]] = []  # (line_idx, level) outside YAML/fences/HTML comments

    for idx, raw, s in ps.iter_markdown_lines(lines, ci._fence_toggle, skip_yaml=True):
        mh = re.match(r"^(#{1,6})\s+", s)
        if mh:
            all_headings.append((idx, len(mh.group(1))))
        m_n = _match_clean_supp_note_heading(s)
        if m_n:
            lvl = len(m_n.group("hashes").strip())
            raw_no_eol = raw.rstrip("\r\n")
            if idx == 0:
                raw_no_eol = raw_no_eol.lstrip("\ufeff")
            m_raw = _match_raw_supp_note_heading(raw_no_eol)
            # Keep raw trailing text (including any unclosed `<!-- ...` opener) so body bijection stays comment-balanced
            rest_txt = m_raw.group("rest").strip() if m_raw else m_n.group("rest").strip()
            blocks.append((idx, lvl, m_n.group("sflag"), int(m_n.group("num")), rest_txt))

    out: dict[tuple[str, int], str] = {}
    dups: list[tuple[str, int]] = []
    for st, lvl, sf, num, rest in blocks:
        en = len(lines)
        for h_idx, h_lvl in all_headings:
            if h_idx > st and h_lvl <= lvl:
                en = h_idx
                break
        body_tail = "".join(lines[st + 1 : en]).strip()
        key = (sf, num)
        if key in out:
            dups.append(key)
        else:
            out[key] = f"{rest}\n{body_tail}".strip()
    return out, dups


def _format_note_list(pairs: list[tuple[str, int]], orig_spec: str) -> str:
    # Deduplicate & sort by numeric value while keeping s_flag
    uniq = sorted(set(pairs), key=lambda x: x[1])
    if len(uniq) == 1:
        return f"{uniq[0][0]}{uniq[0][1]}"
    dash = "-" if ("-" in orig_spec and "–" not in orig_spec) else "–"
    has_and = bool(re.search(r"\band\b", orig_spec))
    was_range = ("–" in orig_spec) or ("-" in orig_spec)
    if len(uniq) == 2 and has_and and "," not in orig_spec:
        return f"{uniq[0][0]}{uniq[0][1]} and {uniq[1][0]}{uniq[1][1]}"
    # Compress consecutive runs of 3+
    runs: list[str] = []

    def flush_note_run(st_sf: str, st_n: int, prev_sf: str, prev_n: int) -> None:
        if prev_n - st_n >= 2:
            runs.append(f"{st_sf}{st_n}{dash}{prev_sf}{prev_n}")
        elif prev_n == st_n + 1:
            runs.append(f"{st_sf}{st_n}")
            runs.append(f"{prev_sf}{prev_n}")
        else:
            runs.append(f"{st_sf}{st_n}")

    st_sf, st_n = uniq[0]
    prev_sf, prev_n = uniq[0]
    for sf, n in uniq[1:]:
        if n == prev_n + 1 and sf == prev_sf:
            prev_sf, prev_n = sf, n
        else:
            flush_note_run(st_sf, st_n, prev_sf, prev_n)
            st_sf, st_n = sf, n
            prev_sf, prev_n = sf, n
    flush_note_run(st_sf, st_n, prev_sf, prev_n)

    if len(runs) == 1:
        return runs[0]
    if has_and or was_range:
        if len(runs) == 2:
            return f"{runs[0]} and {runs[1]}"
        return ", ".join(runs[:-1]) + f", and {runs[-1]}"
    return ", ".join(runs)


def _replace_note_spec(
    orig_full: str,
    spec: str,
    pairs: list[tuple[str, int]],
    perm: dict[tuple[str, int], tuple[str, int]],
) -> str:
    new_spec = _format_note_list([perm.get(p, p) for p in pairs], spec)
    spec_pos = orig_full.rfind(spec)
    return orig_full if spec_pos == -1 else (orig_full[:spec_pos] + new_spec + orig_full[spec_pos + len(spec) :])


def _rewrite_supp_notes_in_text(
    text: str,
    perm: dict[tuple[str, int], tuple[str, int]],
    exclude_span: tuple[int, int] | None = None,
    skip_yaml: bool = True,
) -> str:
    hits = _iter_supp_note_xref_matches(text, exclude_span=exclude_span, skip_yaml=skip_yaml)
    if not hits:
        return text
    parts: list[str] = []
    last = 0
    for st, en, _prefix, spec, pairs in hits:
        parts.append(text[last:st])
        parts.append(_replace_note_spec(text[st:en], spec, pairs, perm))
        last = en
    parts.append(text[last:])
    return "".join(parts)


def _rewrite_and_reorder_supp_note_blocks(
    supp_text: str,
    perm: dict[tuple[str, int], tuple[str, int]],
) -> str:
    """Rewrite Supplementary Note H2/H3 headings & inline mentions, then reorder contiguous Note blocks (preserving leading BOM once)."""
    has_bom = supp_text.startswith("\ufeff")
    work_text = supp_text[1:] if has_bom else supp_text
    eol = ps.detect_eol(work_text)
    double_eol = eol + eol

    # First rewrite Supplementary Note headings (including Supporting Note / case variants)
    # AND inline mentions in a single non-overlapping offset pass.
    raw_lines = work_text.splitlines(keepends=True)
    line_offsets: list[int] = []
    cur = 0
    for rln in raw_lines:
        line_offsets.append(cur)
        cur += len(rln)

    heading_repls: list[tuple[int, int, str]] = []
    heading_spans: list[tuple[int, int]] = []
    for idx, raw, s in ps.iter_markdown_lines(raw_lines, ci._fence_toggle, skip_yaml=True):
        m_n = _match_clean_supp_note_heading(s)
        if m_n:
            raw_no_eol = raw.rstrip("\r\n")
            line_eol = raw[len(raw_no_eol) :]
            old_k = (m_n.group("sflag"), int(m_n.group("num")))
            new_sf, new_num = perm.get(old_k, old_k)
            # Splice on the raw line (preserving closing `-->`, leading/inline/trailing HTML comments intact!)
            m_raw = _match_raw_supp_note_heading(raw_no_eol)
            if m_raw:
                new_rest = _rewrite_supp_notes_in_text(m_raw.group("rest"), perm, skip_yaml=False)
                new_line = f"{m_raw.group('pre')}{new_sf}{new_num}{new_rest}{line_eol}"
            else:
                new_rest = _rewrite_supp_notes_in_text(m_n.group("rest"), perm, skip_yaml=False)
                new_line = (
                    f"{m_n.group('hashes')}{m_n.group('emph')}"
                    f"{m_n.group('prefix')}{new_sf}{new_num}{new_rest}{line_eol}"
                )
            st_off = line_offsets[idx]
            en_off = st_off + len(raw)
            heading_spans.append((st_off, en_off))
            heading_repls.append((st_off, en_off, new_line))

    body_hits = _iter_supp_note_xref_matches(work_text)
    all_repls: list[tuple[int, int, str]] = list(heading_repls)
    for st, en, _prefix, spec, pairs in body_hits:
        if any(hst <= st < hen for hst, hen in heading_spans):
            continue
        all_repls.append((st, en, _replace_note_spec(work_text[st:en], spec, pairs, perm)))

    all_repls.sort(key=lambda x: x[0])
    if all_repls:
        parts: list[str] = []
        last = 0
        for st, en, repl in all_repls:
            parts.append(work_text[last:st])
            parts.append(repl)
            last = en
        parts.append(work_text[last:])
        rewritten = "".join(parts)
    else:
        rewritten = work_text

    # Now reorder Note blocks at each heading level (H2 or H3) while preserving clean `\n\n` boundaries
    lines = rewritten.splitlines(keepends=True)

    for target_lvl in (2, 3):
        heading_starts: list[tuple[int, int, int | None]] = []  # (idx, lvl, note_num_or_None)
        for idx, _raw, s in ps.iter_markdown_lines(lines, ci._fence_toggle, skip_yaml=True):
            mh = re.match(r"^(#{1,6})\s+", s)
            if mh:
                lvl = len(mh.group(1))
                if lvl <= target_lvl:
                    m_n = _match_clean_supp_note_heading(s) if lvl == target_lvl else None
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

    return ("\ufeff" + rewritten) if has_bom else rewritten


def renumber_supp_notes(
    draft_path: Path,
    supp_paths: list[Path],
    dry_run: bool,
    archive_paths: list[Path] | None = None,
    staged_texts: dict[Path, str] | None = None,
    commit: bool = True,
    allow_no_supp_file: bool = False,
) -> tuple[bool, list[str], dict[Path, str]]:
    msgs: list[str] = []
    cache = staged_texts or {}

    def _get(p: Path) -> str:
        rp = p.resolve()
        return cache[rp] if rp in cache else ps.read_utf8_exact(p)

    # Deduplicate supp_paths and archive_paths against draft_path and each other
    seen_paths: set[Path] = {draft_path.resolve()}
    uniq_supp_paths: list[Path] = []
    for sp in supp_paths:
        rp = sp.resolve()
        if rp not in seen_paths:
            seen_paths.add(rp)
            uniq_supp_paths.append(sp)
    uniq_arch_paths: list[Path] = []
    for apath in (archive_paths or []):
        rp = apath.resolve()
        if rp not in seen_paths:
            seen_paths.add(rp)
            uniq_arch_paths.append(apath)

    draft_text = _get(draft_path)
    emb_refs = _find_embedded_refs_span(draft_text)

    unparsed_notes: list[str] = []
    draft_hits = _iter_supp_note_xref_matches(draft_text, exclude_span=emb_refs, unparsed_out=unparsed_notes)

    first_order: list[tuple[str, int]] = []
    seen: set[tuple[str, int]] = set()
    for _, _, _, _, pairs in draft_hits:
        for p in pairs:
            if p not in seen:
                seen.add(p)
                first_order.append(p)

    if not first_order and not unparsed_notes:
        return True, ["SUPP NOTES: no Supplementary Note references found in draft."], {}

    if not uniq_supp_paths and not allow_no_supp_file:
        return False, [
            "ERROR: --renumber-supp-notes requires at least one --supp file so Supplementary Note headings stay synchronized "
            "(pass --allow-no-supp-file only if intentionally renumbering draft-only mentions)."
        ], {}

    # Discover all Note headings defined across --supp files (fail closed on intra- or cross-file duplicates)
    old_note_bodies: dict[tuple[str, int], str] = {}
    defined_order: list[tuple[str, int]] = []
    for sp in uniq_supp_paths:
        bodies, intra_dups = _extract_supp_note_headings(_get(sp))
        if intra_dups:
            dup_s = ", ".join(f"{k[0]}{k[1]}" for k in intra_dups)
            return False, [f"ERROR: duplicate Supplementary Note heading(s) in {sp.name}: {dup_s}."], {}
        for k, v in bodies.items():
            if k in old_note_bodies:
                return False, [f"ERROR: duplicate Supplementary Note heading {k[0]}{k[1]} across --supp files."], {}
            old_note_bodies[k] = v
            defined_order.append(k)

    # Fail closed on any unparseable/lettered Note cross-refs (e.g. `Supplementary Note 2a`) so they never desync silently!
    if unparsed_notes:
        return False, [
            f"ERROR: draft contains unparseable/lettered Supplementary Note reference(s) that cannot be safely renumbered: "
            f"{unparsed_notes[:8]}. Normalize or resolve manually before renumbering."
        ], {}
    for sp in uniq_supp_paths:
        supp_unparsed: list[str] = []
        _iter_supp_note_xref_matches(_get(sp), unparsed_out=supp_unparsed)
        if supp_unparsed:
            return False, [
                f"ERROR: {sp.name} contains unparseable/lettered Supplementary Note reference(s): {supp_unparsed[:8]}."
            ], {}

    # Fail closed if --supp was supplied but 0 H2/H3 Note headings were parsed (preventing silent draft/supp desync!)
    if uniq_supp_paths and not old_note_bodies and not allow_no_supp_file:
        return False, [
            "ERROR: failed to parse any H2/H3 Supplementary Note headings in --supp file(s) "
            "(refusing to desync draft vs supplement; ensure headings use `##`/`### Supplementary Note N` or `Note SN`, "
            "or pass --allow-no-supp-file only if intentional)."
        ], {}

    # Fail closed if draft cites Notes missing from --supp definitions (e.g. mixed `Note 1` vs `Note S1`!)
    if old_note_bodies:
        missing_defs = [f"{k[0]}{k[1]}" for k in first_order if k not in old_note_bodies]
        if missing_defs:
            defined_s = ", ".join(f"{k[0]}{k[1]}" for k in defined_order[:10])
            return False, [
                f"ERROR: draft cites Supplementary Note(s) not defined in --supp (check missing notes or S-prefix mismatch): "
                f"missing={missing_defs}; defined=[{defined_s}]."
            ], {}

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
        return True, [f"SUPP NOTES: all {len(perm)} Supplementary Notes already in sequential order."], {}

    msgs.append(f"SUPP NOTES: renumbering {len(changed)}/{len(perm)} Supplementary Notes: {changed}")

    new_draft = _rewrite_supp_notes_in_text(draft_text, perm, exclude_span=emb_refs)
    pending_map: dict[Path, str] = {draft_path.resolve(): new_draft}

    new_note_bodies: dict[tuple[str, int], str] = {}
    for sp in uniq_supp_paths:
        s_old = _get(sp)
        s_lines = s_old.splitlines(keepends=True)
        first_h2_idx = next(
            (idx for idx, _r, s in ps.iter_markdown_lines(s_lines, ci._fence_toggle, skip_yaml=True) if re.match(r"^##\s+", s)),
            None,
        )
        if first_h2_idx is not None:
            pre_txt = "".join(s_lines[:first_h2_idx])
            if _iter_supp_note_xref_matches(pre_txt):
                msgs.append(
                    f"  ADVISORY [{sp.name}]: preamble/TOC references Supplementary Note(s); "
                    f"labels were updated, please verify TOC bullet order matches reordered sections."
                )
        s_new = _rewrite_and_reorder_supp_note_blocks(s_old, perm)
        pending_map[sp.resolve()] = s_new
        bodies_new, dups_new = _extract_supp_note_headings(s_new)
        if dups_new:
            return False, msgs + [f"ERROR: Supplementary Note collision produced duplicate Note {dups_new}; aborting."], {}
        for k, v in bodies_new.items():
            if k in new_note_bodies:
                return False, msgs + [f"ERROR: Supplementary Note collision produced duplicate Note {k[0]}{k[1]}; aborting."], {}
            new_note_bodies[k] = v

    # Sync inline Supplementary Note xrefs inside --archive files (never treating archive headings as live Note definitions)
    for apath in uniq_arch_paths:
        a_old = _get(apath)
        arch_hits = _iter_supp_note_xref_matches(a_old)
        arch_keys = {p for _, _, _, _, pairs in arch_hits for p in pairs}
        unmapped_notes = sorted((f"{sf}{num}" for sf, num in arch_keys if (sf, num) not in perm))
        if unmapped_notes:
            msgs.append(
                f"  WARNING: SKIPPED Note sync for archive {apath.name}: archived Note(s) {unmapped_notes} "
                f"were removed from live Supplement (skipping rewrite prevents Note ID collision)."
            )
            continue
        a_new = _rewrite_supp_notes_in_text(a_old, perm)
        if a_new != a_old:
            pending_map[apath.resolve()] = a_new
            msgs.append(f"  Archive inline Note refs synced: {apath.name}")

    # Mandatory Note-body bijection self-test!
    if old_note_bodies:
        new_draft_hits = _iter_supp_note_xref_matches(new_draft, exclude_span=_find_embedded_refs_span(new_draft))
        if len(new_draft_hits) != len(draft_hits):
            return False, msgs + [
                f"ERROR: Supplementary Note mention count changed ({len(draft_hits)} -> {len(new_draft_hits)}); aborting."
            ], {}
        for old_h, new_h in zip(draft_hits, new_draft_hits):
            exp_pairs = {perm.get(p, p) for p in old_h[4]}
            got_pairs = set(new_h[4])
            if exp_pairs != got_pairs:
                return False, msgs + [
                    f"ERROR: Supplementary Note mention bijection mismatch ({sorted(exp_pairs)} != {sorted(got_pairs)}); aborting."
                ], {}
        for old_k, new_k in perm.items():
            if old_k in old_note_bodies:
                if new_k not in new_note_bodies:
                    return False, msgs + [f"ERROR: Supplementary Note {old_k} -> {new_k} vanished from Supplement; aborting."], {}
                expected_body = _rewrite_supp_notes_in_text(old_note_bodies[old_k], perm, skip_yaml=False)
                if expected_body != new_note_bodies[new_k]:
                    return False, msgs + [f"ERROR: Supplementary Note {old_k} -> {new_k} body mismatch; aborting."], {}
        msgs.append(f"  NOTE BIJECTION VERIFIED: all {len(old_note_bodies)} Note definition(s) and {len(draft_hits)} draft mention(s) match 1-to-1.")

    if commit:
        if dry_run:
            msgs.append("  [DRY-RUN] No files written.")
        else:
            _write_utf8_batch(list(pending_map.items()))
            msgs.append(f"  APPLIED Supplementary Note renumbering cleanly across {len(pending_map)} file(s).")
    return True, msgs, pending_map


def main() -> int:
    ps.configure_utf8_stdio()
    ap = argparse.ArgumentParser(description="Deterministic, bijection-verified sequential renumberer for paper-architect.")
    ap.add_argument("--draft", required=True, help="Main manuscript draft path")
    ap.add_argument("--refs", default=None, help="External REFERENCES.md path (omit if references are embedded in draft)")
    ap.add_argument("--supp", action="append", default=[], help="Companion supplementary file(s)")
    ap.add_argument("--archive", action="append", default=[], help="Optional non-submitted archive file(s) (e.g. CUT_FINDINGS.md) whose inline citations/Note refs should stay synced")
    ap.add_argument("--renumber-citations", action="store_true", help="Renumber numeric citations [1]..[N] + reference list")
    ap.add_argument("--renumber-supp-notes", action="store_true", help="Renumber Supplementary Note 1..N in Main-Text order")
    ap.add_argument("--flatten-ref-headings", action="store_true", help="Allow flattening thematic H2/H3 subheadings inside REFERENCES.md")
    ap.add_argument("--allow-no-refs-file", action="store_true", help="Allow citation renumbering without an external or embedded reference list")
    ap.add_argument("--allow-no-supp-file", action="store_true", help="Allow Supplementary Note renumbering without a --supp file")
    ap.add_argument("--dry-run", action="store_true", help="Preview permutation and verify bijection without editing files")
    args = ap.parse_args()

    if not args.renumber_citations and not args.renumber_supp_notes:
        ap.error("Specify at least one of --renumber-citations or --renumber-supp-notes")

    draft_path = Path(args.draft).resolve()
    refs_path = Path(args.refs).resolve() if args.refs else None
    supp_paths = [Path(p).resolve() for p in args.supp]
    archive_paths = [Path(p).resolve() for p in args.archive]

    input_checks: list[tuple[str, Path]] = [("draft", draft_path)]
    if refs_path is not None:
        input_checks.append(("refs", refs_path))
    input_checks.extend(("supplement", p) for p in supp_paths)
    input_checks.extend(("archive", p) for p in archive_paths)
    for label, path in input_checks:
        if not path.is_file():
            print(f"ERROR: {label} file not found: {path}", file=sys.stderr)
            return 1

    # Compute & validate ALL requested passes in memory BEFORE writing anything atomically!
    combined_writes: dict[Path, str] = {}
    if args.renumber_citations:
        ok, msgs, c_writes = renumber_citations(
            draft_path,
            refs_path,
            supp_paths,
            dry_run=args.dry_run,
            flatten_ref_headings=args.flatten_ref_headings,
            allow_no_refs_file=args.allow_no_refs_file,
            archive_paths=archive_paths,
            staged_texts=combined_writes,
            commit=False,
        )
        for m in msgs:
            print(m)
        if not ok:
            return 1
        combined_writes.update(c_writes)

    if args.renumber_supp_notes:
        ok, msgs, n_writes = renumber_supp_notes(
            draft_path,
            supp_paths,
            dry_run=args.dry_run,
            archive_paths=archive_paths,
            staged_texts=combined_writes,
            commit=False,
            allow_no_supp_file=args.allow_no_supp_file,
        )
        for m in msgs:
            print(m)
        if not ok:
            return 1
        combined_writes.update(n_writes)

    if combined_writes:
        if args.dry_run:
            print(f"  [DRY-RUN] Verified {len(combined_writes)} file update(s); no files written.")
        else:
            _write_utf8_batch(list(combined_writes.items()))
            print(f"  APPLIED renumbering atomically across {len(combined_writes)} file(s).")

    return 0


if __name__ == "__main__":
    sys.exit(main())
