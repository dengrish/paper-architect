#!/usr/bin/env python3
"""
Deterministic, fence-aware Markdown manuscript splitter for `paper-architect`.

Splits a computational biology manuscript bundle (`--draft`, repeatable `--supp`,
optional `--refs`, and read-only `--figure-spec`) into individually owned
section files under `<out>/sections/`, builds `<out>/manifest.json` and a
compact `<out>/context/manuscript_map.md`, slices `--figure-spec` read-only by
figure number, snapshots immutable baselines into `<out>/baseline/`, and runs
an automatic SHA-256 byte-exact round-trip check via `assemble_manuscript.py`.

Hard guarantees:
  - Preserves exact raw bytes and line endings (LF or CRLF) for SHA-256 round-trip.
  - Skips YAML frontmatter, fenced code blocks, inline code, and HTML comments.
  - Enforces globally unique section IDs and filenames across all splits.
  - Assigns each Main/Extended Data Figure Legend to at most ONE exclusive
    Results owner (`owned_legend_sections`), placing secondary citers in
    `readonly_legend_sections` to eliminate parallel write races.
  - Separates Extended Data Tables as read-only chunks and splits H3-structured
    Supplementary Notes/Tables inside unnumbered H2 containers.
"""
from __future__ import annotations

import argparse
import re
import shutil
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import _pa_shared as ps
import check_integrity as ci

H2_RE = re.compile(r"^##\s+(.+?)\s*$")
H3_RE = re.compile(r"^###\s+(.+?)\s*$")

VALID_MODES = ("architecture", "surgical", "audit-only", "auto")
AUTO_SURGICAL_MAX_WORDS = 4500

# Matches Main/ED Figure and Extended Data Table starts inside legend blocks
# Supports: ### / #### heading (with optional bold/italic), **bold**, ***bold-italic***, *italic*, __bold__, ![img](...), or plain
LEGEND_ITEM_START_RE = re.compile(
    r"^(?:[-*+]\s+)?"
    r"(?:"
    r"#{3,4}\s+(?:\*{1,3}|_{1,2})?(?:(Extended\s+Data|ED)\s+)?(Fig(?:ure)?\.?|Table)\s+(\d+)\b"
    r"|(\*{1,3}|_{1,2})(?:(Extended\s+Data|ED)\s+)?(Fig(?:ure)?\.?|Table)\s+(\d+)\b(?:\*{1,3}|_{1,2})?(?:\s*[.:|—–-])"
    r"|!\[(?:(Extended\s+Data|ED)\s+)?(Fig(?:ure)?\.?|Table)\s+(\d+)\b[^\]]*\]\("
    r"|(?:(Extended\s+Data|ED)\s+)?(Fig(?:ure)?\.?|Table)\s+(\d+)\s*[.:|—–-]"
    r")",
    re.IGNORECASE,
)

SUPP_ID_RE = re.compile(
    r"^(?:\*{1,2}|_{1,2})?(?:"
    r"(?:Supplementary|Supporting|Supp\.?)\s+(Table|Note|Fig(?:ure)?\.?|Methods?|Text|Data|Information)\s*(S?\d+)"
    r"|(Table|Note|Fig(?:ure)?\.?)\s+(S\d+)"
    r")\b",
    re.IGNORECASE,
)

SUPP_CONTAINER_H2_RE = re.compile(
    r"^(?:\d+(?:\.\d+)*\.?\s+)?"
    r"(?:Supplementary|Supporting)\s+(?:Tables?|Notes?|Figures?|Figs?\.?|Methods?|Information|Materials?|Text|Data)"
    r"(?:\s*(?:[:—–-].*|\([^)\n]*\)))?\s*$",
    re.IGNORECASE,
)

FIGSPEC_MAIN_RE = re.compile(r"^#{2,4}\s+(?:\*{1,3}|_{1,2})?(?:Main\s+)?(?:Fig(?:ure)?\.?)\s+(\d+)\b", re.IGNORECASE)
FIGSPEC_ED_LINE_RE = re.compile(
    r"^(?:[-*+]\s+(?:\*{1,2})?|#{2,4}\s+(?:\*{1,3}|_{1,2})?|\*{2})(?:Extended\s+Data|ED)\s+(?:Fig(?:ure)?\.?)\s+(\d+)\b",
    re.IGNORECASE,
)
INLINE_TABLE_H3_RE = re.compile(
    r"^(?:(Extended\s+Data|ED)\s+)?Table\s+(\d+)\b",
    re.IGNORECASE,
)


def _match_inline_table_h3(h3_title: str) -> tuple[bool, int, str] | None:
    """Match an inline `### Table K | ...` or `### Extended Data Table K | ...` heading -> `(is_ed, num, table_key)`."""
    clean = ci._clean_heading_text(ps.strip_closing_atx(h3_title))
    m = INLINE_TABLE_H3_RE.match(clean)
    if not m:
        return None
    is_ed = bool(m.group(1))
    num = int(m.group(2))
    table_key = f"Extended Data Table {num}" if is_ed else f"Table {num}"
    return is_ed, num, table_key


def slugify(text: str, max_len: int = 36) -> str:
    cleaned = re.sub(r"[`*_~\[\](){}<>]", "", text).lower()
    cleaned = re.sub(r"[^a-z0-9]+", "_", cleaned).strip("_")
    if not cleaned:
        cleaned = "section"
    return cleaned[:max_len].rstrip("_") or "section"


def classify_h2(heading: str) -> str:
    raw = ps.strip_closing_atx(heading)
    h = ci._clean_heading_text(raw)
    h = re.sub(r"^\d+(?:\.\d+)*\.?\s+", "", h).strip()
    hl = h.lower()
    if re.match(r"^(?:abstract|lay\s+summary|executive\s+summary|summary(?:\s+paragraph)?(?:\s*$|\s*[:—–-]))", hl):
        return "abstract"
    if re.match(r"^(?:introduction|background)\b", hl):
        return "intro"
    if re.match(r"^(?:results(?:\s+(?:and|&)\s+discussion)?|findings)\b", hl):
        return "results"
    if re.match(r"^(?:discussion(?:\s+(?:and|&)\s+conclusions?)?|conclusions?|summary\s+(?:and|&)\s+conclusions?)\b", hl):
        return "discussion"
    if re.match(r"^(?:online\s+|star\s*[★*]?\s*|materials\s+(?:and|&)\s+|experimental\s+)?methods\b|^experimental\s+procedures\b", hl):
        return "methods"
    if re.match(r"^extended\s+data\s+tables?\b", hl):
        return "tables_ed"
    if re.match(r"^extended\s+data(?:\s+(?:(?:figure\s+)?legends?|figures?)\b|\s*$)", hl):
        return "figure_legends_ed"
    if re.match(r"^(?:main\s+)?figure\s+legends?\b|^(?:main\s+)?figures?$", hl):
        return "figure_legends_main"
    if re.match(r"^(?:main\s+)?tables?\b|^key\s+resources\s+table\b", hl):
        return "tables"
    if re.match(r"^(?:references|bibliography)\b", hl):
        return "references"
    if re.match(
        r"^(?:data|code|software|materials|resource)(?:(?:,\s*and\s+|,\s*|\s+and\s+)(?:data|code|software|materials|resource))*\s+availability\b"
        r"|^availability\s+of\s+(?:data|code|materials)\b"
        r"|^acknowledg(?:e?ments?)?\b"
        r"|^author\s+contributions?\b"
        r"|^competing\s+(?:financial\s+)?interests?\b"
        r"|^conflicts?\s+of\s+interests?\b"
        r"|^declaration\s+of\s+(?:competing\s+)?interests?\b"
        r"|^additional\s+information\b"
        r"|^supplementary\s+(?:information|materials?)\b"
        r"|^supporting\s+information\b"
        r"|^peer\s+review\s+information\b"
        r"|^reprints\s+and\s+permissions\b"
        r"|^open\s+access\b"
        r"|^materials\s+and\s+correspondence\b"
        r"|^publisher['’]?s?\s+note\b"
        r"|^use\s+of\s+(?:large\s+language\s+models?|llms?|generative\s+ai|ai|artificial\s+intelligence)\b"
        r"|^(?:generative\s+ai|ai(?:/llm)?|llm)\s+(?:disclosure|statement|use|usage|assistance|declaration)\b"
        r"|^declaration\s+of\s+generative\s+ai\b"
        r"|^funding\b"
        r"|^(?:inclusion\s+and\s+)?ethics\b"
        r"|^reporting\s+summary\b"
        r"|^correspondence\b",
        hl,
    ):
        return "backmatter"
    return "other"


def scan_headings(lines: list[str], level: int, skip_yaml: bool = False) -> list[tuple[int, str]]:
    """Return list of (0-based line_idx, heading_text) for headings of exact `level`, skipping YAML, fences, and HTML comments."""
    pat = H2_RE if level == 2 else H3_RE
    results: list[tuple[int, str]] = []
    for idx, _raw, s in ps.iter_markdown_lines(lines, ci._fence_toggle, skip_yaml=skip_yaml):
        m_h = pat.match(s)
        if m_h:
            results.append((idx, ps.strip_closing_atx(m_h.group(1))))
    return results


def _parse_legend_marker(line_no_eol: str, default_ed: bool) -> tuple[str, bool, str] | None:
    """Return `(canonical_key, is_table, marker_kind)` where marker_kind is heading|bold|italic|image|plain."""
    m = LEGEND_ITEM_START_RE.match(line_no_eol)
    if not m:
        return None
    arms = (
        (1, "heading"),
        (5, "emph"),
        (8, "image"),
        (11, "plain"),
    )
    for grp_base, kind in arms:
        kind_tok = m.group(grp_base + 1)
        if kind_tok:
            ed_tok = m.group(grp_base)
            num = m.group(grp_base + 2)
            is_table = kind_tok.lower().startswith("table")
            is_ed = bool(ed_tok) or default_ed
            if kind == "emph":
                emph_tok = m.group(4) or ""
                marker_kind = "italic" if len(emph_tok) == 1 else "bold"
            else:
                marker_kind = kind
            if is_table:
                key = f"Extended Data Table {num}" if is_ed else f"Table {num}"
            else:
                key = f"Extended Data Fig. {num}" if is_ed else f"Fig. {num}"
            return key, is_table, marker_kind
    return None


def split_legend_block(
    lines: list[str],
    default_ed: bool,
) -> list[tuple[int, int, str, str | None, bool]]:
    """
    Split a Figure Legends / Extended Data block into header + per-figure/table chunks.
    Returns list of (rel_start, rel_end, label, item_key, is_table).
    Groups adjacent `![Fig. K](...)` and `**Fig. K.**` referring to the exact same item_key.
    Plain-text and single-italic markers only split at paragraph/H2 boundaries (preventing mid-sentence splits).
    """
    raw_starts: list[tuple[int, str, bool, str]] = []
    for idx, _raw, s in ps.iter_markdown_lines(lines, ci._fence_toggle, skip_yaml=False):
        parsed = _parse_legend_marker(s, default_ed=default_ed)
        if parsed:
            item_key, is_table, marker_kind = parsed
            if marker_kind in ("plain", "italic") and idx > 0:
                prev_s = lines[idx - 1].strip()
                if prev_s and not H2_RE.match(prev_s):
                    continue
            raw_starts.append((idx, item_key, is_table, marker_kind))

    has_structured = any(mk != "plain" for _, _, _, mk in raw_starts)
    starts: list[tuple[int, str, bool]] = []
    for idx, item_key, is_table, marker_kind in raw_starts:
        if has_structured and marker_kind == "plain":
            continue
        if starts and starts[-1][1] == item_key:
            continue
        starts.append((idx, item_key, is_table))

    if len(starts) < 2:
        item_key = starts[0][1] if starts else None
        is_table = starts[0][2] if starts else False
        heading = lines[0].lstrip("#").strip() if lines else "Figure Legends"
        return [(0, len(lines), heading, item_key, is_table)]

    chunks: list[tuple[int, int, str, str | None, bool]] = []
    if starts[0][0] > 0:
        hdr = lines[0].lstrip("#").strip() if lines else "Figure Legends"
        chunks.append((0, starts[0][0], f"{hdr} (header)", None, False))
    for k, (st_idx, item_key, is_table) in enumerate(starts):
        end_idx = starts[k + 1][0] if k + 1 < len(starts) else len(lines)
        chunks.append((st_idx, end_idx, item_key, item_key, is_table))
    return chunks


NON_PROSE_ROLES = frozenset({
    "references",
    "tables",
    "tables_header",
    "tables_ed",
    "tables_ed_header",
})


def raw_prose_stats(text: str, role: str = "") -> dict:
    """Compute YAML/fence/comment-safe word, sentence, >60w (count_words & whitespace), parenthetical, and number stats for non-body sections."""
    raw_lines = text.splitlines()
    paras: list[str] = []
    table_cell_texts: list[str] = []
    buf: list[str] = []

    def flush() -> None:
        if buf:
            paras.append(re.sub(r"\s+", " ", " ".join(buf)).strip())
            buf.clear()

    prev_idx: int | None = None
    for idx, _raw, s_clean in ps.iter_markdown_lines(raw_lines, ci._fence_toggle, skip_yaml=True):
        if prev_idx is not None and idx != prev_idx + 1:
            flush()
        prev_idx = idx
        s = s_clean.strip()
        if not s or s.startswith("#") or ci._HR_RE.match(s):
            flush()
            continue
        if s.startswith("|") and s.endswith("|"):
            flush()
            if not ci._GFM_SEP_RE.match(s):
                table_cell_texts.append(s.replace("|", " "))
            continue
        if ci.LIST_ITEM_RE.match(s_clean):
            flush()
            buf.append(s)
            continue
        buf.append(s)
    flush()

    joined = " ".join(paras)
    words = ci.count_words(joined) + ci.count_words(" ".join(table_cell_texts))
    track_prose_metrics = role not in NON_PROSE_ROLES
    sents = 0
    nums = 0
    content_parens = 0
    max_w = 0
    gt60 = 0
    ws_max_w = 0
    ws_gt60 = 0
    for para in paras:
        clean_p = ci.BARE_URL_RE.sub(" ", ci.MD_LINK_TEXT_RE.sub(r"\1", para))
        for s in ci.split_sentences(clean_p):
            w = ci.count_words(s)
            ws_w = len(s.split())
            if w > 0:
                sents += 1
                nums += ci._count_inline_numbers(s)
                if track_prose_metrics:
                    all_p = re.findall(r"\(([^)]*)\)", s)
                    content_parens += sum(1 for inner in all_p if not ci.is_structural_paren(inner))
                    if w > max_w:
                        max_w = w
                    if w > 60:
                        gt60 += 1
                    if ws_w > ws_max_w:
                        ws_max_w = ws_w
                    if ws_w > 60:
                        ws_gt60 += 1
    return {
        "words": words,
        "sentences": sents,
        "max_sentence_words": max_w,
        "sentences_gt_60w": gt60,
        "ws_max_sentence_words": ws_max_w,
        "ws_sentences_gt_60w": ws_gt60,
        "numbers": nums,
        "numbers_per_sentence": round(nums / max(sents, 1), 2) if sents else 0.0,
        "content_parens": content_parens if track_prose_metrics else 0,
        "parens_per_sentence": (round(content_parens / max(sents, 1), 2) if sents else 0.0) if track_prose_metrics else None,
    }


def _safe_body_density(text: str, role: str) -> dict:
    """Run compute_density without letting body H3s (e.g. `### Ethics considerations`, `### Methods comparison`) trigger NON_BODY_HEADING_RE."""
    if role in ("abstract", "intro", "results", "discussion"):
        lines = text.splitlines(keepends=True)
        changed = False
        for idx, raw, s in ps.iter_markdown_lines(lines, ci._fence_toggle, skip_yaml=True):
            m_h3 = H3_RE.match(s)
            if m_h3:
                title = ci._clean_heading_text(ps.strip_closing_atx(m_h3.group(1)))
                if ci.NON_BODY_HEADING_RE.match(title):
                    m_raw_h3 = re.match(
                        r"^(?P<pre>(?:(?:(?!<!--).)*?-->[ \t]*)?(?:[ \t]*<!--.*?-->[ \t]*)*###[ \t]+)"
                        r"(?P<title>(?:(?!-->|<!--).)*?)(?P<tail>(?:<!--.*)?)(?P<eol>\r?\n?)$",
                        raw,
                    )
                    if m_raw_h3:
                        lines[idx] = f"{m_raw_h3.group('pre')}Section subsection{m_raw_h3.group('tail')}{m_raw_h3.group('eol')}"
                    else:
                        lines[idx] = "### Section subsection\n"
                    changed = True
        if changed:
            text = "".join(lines)
    return ci.compute_density(text)


def _strip_blockquotes_and_fences(text: str) -> str:
    """Return text with YAML frontmatter, code fences, HTML comments, and Markdown `>` blockquotes removed."""
    lines = text.splitlines(keepends=True)
    kept: list[str] = []
    for _idx, _raw, s in ps.iter_markdown_lines(lines, ci._fence_toggle, skip_yaml=True):
        if s.strip().startswith(">"):
            continue
        kept.append(s + "\n")
    return "".join(kept)


def _extract_xref_counts_no_quotes(text: str) -> dict[str, int]:
    """Count display-item mentions per canonical key (`Fig. 1`, `Extended Data Fig. 3`, ...) excluding `>` blockquotes & comments."""
    clean = ps.normalize_ed_xrefs(_strip_blockquotes_and_fences(text))
    counts: dict[str, int] = {}
    for chunk in ci._split_heading_isolated_chunks(clean):
        ordered = ci._extract_ordered_xrefs_from_text(chunk, already_cleaned=True)
        for pref, nums in ordered.items():
            for num in nums:
                key = f"{pref} {num}"
                counts[key] = counts.get(key, 0) + 1
    return counts


def _detect_sibling_template(draft_path: Path) -> str | None:
    """If `--draft` is a rendered `.md`, detect a matching `*.template.md` source (same dir or sibling `src/` tree)."""
    if draft_path.name.endswith(".template.md"):
        return None
    tpl_name = f"{draft_path.stem}.template.md"
    candidates = [draft_path.with_name(tpl_name)]
    # Check `.../docs/<study>/<stem>.md` -> `.../src/<study>/<stem>.template.md`
    parts = list(draft_path.parts)
    for idx in range(len(parts) - 1, -1, -1):
        if parts[idx] == "docs":
            src_parts = parts[:idx] + ["src"] + parts[idx + 1 : -1] + [tpl_name]
            candidates.append(Path(*src_parts))
            break
    candidates.append(draft_path.parent.parent / "src" / tpl_name)
    for cand in candidates:
        if cand.is_file():
            return str(cand.resolve())
    return None


def _detect_sibling_archive(draft_path: Path, archive_paths: list[Path]) -> str | None:
    """Detect a pre-existing sibling CUT_FINDINGS.md not yet passed via --archive."""
    loaded = {p.resolve() for p in archive_paths}
    for cand in (draft_path.parent / "CUT_FINDINGS.md", draft_path.parent / "cut_findings.md"):
        if cand.is_file() and cand.resolve() not in loaded:
            return str(cand.resolve())
    return None


def section_metrics(text: str, role: str) -> dict:
    cites = sorted(set(ci.parse_citations(text)))
    xref_counts = _extract_xref_counts_no_quotes(text)
    xrefs = sorted(xref_counts.keys())
    acros = sorted(ci.extract_defined_acronyms(text).keys())
    tpl_tokens = sum(ci.extract_template_tokens(text).values())
    ws_words = len(text.split())
    if role in ("abstract", "intro", "results", "discussion"):
        d = _safe_body_density(text, role)
        paras = _extract_prose_paragraphs(text)
        max_para_w = max((ci.count_words(p) for p in paras), default=0)
        ws_max_w = 0
        ws_gt60 = 0
        for p in paras:
            clean_p = ci.BARE_URL_RE.sub(" ", ci.MD_LINK_TEXT_RE.sub(r"\1", p))
            for s in ci.split_sentences(clean_p):
                if ci.count_words(s) > 0:
                    ws_w = len(s.split())
                    if ws_w > ws_max_w:
                        ws_max_w = ws_w
                    if ws_w > 60:
                        ws_gt60 += 1
        crowded = (
            role != "abstract"
            and d["body_sentences"] >= 5
            and d["numbers_per_sentence"] > 4.5
        )
        return {
            "words": d["body_words"],
            "ws_words": ws_words,
            "paragraphs": len(paras),
            "max_paragraph_words": max_para_w,
            "sentences": d["body_sentences"],
            "mean_sentence_words": d["mean_sentence_words"],
            "max_sentence_words": d["body_max_sentence_words"],
            "sentences_gt_60w": len(d["body_sentences_gt_60w"]),
            "ws_max_sentence_words": ws_max_w,
            "ws_sentences_gt_60w": ws_gt60,
            "numbers": d["body_numbers"],
            "numbers_per_sentence": d["numbers_per_sentence"],
            "content_parens": d["content_parens"],
            "parens_per_sentence": d["parens_per_sentence"],
            "dense_triggers": len(d["dense_trigger_sentences"]),
            "crowded": crowded,
            "template_tokens": tpl_tokens,
            "citations": cites,
            "xrefs": xrefs,
            "xref_counts": xref_counts,
            "acronyms_defined": acros,
        }
    rs = raw_prose_stats(text, role=role)
    return {
        "words": rs["words"],
        "ws_words": ws_words,
        "paragraphs": 0,
        "max_paragraph_words": 0,
        "sentences": rs["sentences"],
        "mean_sentence_words": round(rs["words"] / max(rs["sentences"], 1), 1) if rs["sentences"] else 0.0,
        "max_sentence_words": rs["max_sentence_words"],
        "sentences_gt_60w": rs["sentences_gt_60w"],
        "ws_max_sentence_words": rs["ws_max_sentence_words"],
        "ws_sentences_gt_60w": rs["ws_sentences_gt_60w"],
        "numbers": rs["numbers"],
        "numbers_per_sentence": rs["numbers_per_sentence"],
        "content_parens": rs["content_parens"],
        "parens_per_sentence": rs["parens_per_sentence"],
        "dense_triggers": 0,
        "crowded": False,
        "template_tokens": tpl_tokens,
        "citations": cites,
        "xrefs": xrefs,
        "xref_counts": xref_counts,
        "acronyms_defined": acros,
    }


def first_prose_preview(text: str, max_chars: int = 200) -> str:
    lines = text.splitlines()
    for _idx, _raw, s_line in ps.iter_markdown_lines(lines, ci._fence_toggle, skip_yaml=True):
        s = s_line.strip()
        if not s or s.startswith("#") or s.startswith("|") or ci._HR_RE.match(s):
            continue
        s = re.sub(r"\s+", " ", s)
        return (s[:max_chars] + "...") if len(s) > max_chars else s
    return ""


def slice_figure_spec(spec_path: Path, ctx_dir: Path) -> dict[str, str]:
    """Slice FIGURE_SPEC.md read-only by figure key ('Fig. 1', 'Extended Data Fig. 2', etc.)."""
    lines = ps.read_utf8_exact(spec_path).splitlines(keepends=True)
    ctx_dir.mkdir(parents=True, exist_ok=True)
    fig_map: dict[str, str] = {}

    markers: list[tuple[int, str]] = []
    h2_lines: list[int] = []
    for idx, _raw, s in ps.iter_markdown_lines(lines, ci._fence_toggle, skip_yaml=False):
        if H2_RE.match(s):
            h2_lines.append(idx)
        m_main = FIGSPEC_MAIN_RE.match(s)
        if m_main:
            markers.append((idx, f"Fig. {m_main.group(1)}"))
            continue
        m_ed = FIGSPEC_ED_LINE_RE.match(s)
        if m_ed:
            markers.append((idx, f"Extended Data Fig. {m_ed.group(1)}"))
            continue

    if not markers:
        out_p = ctx_dir / "figure_spec_full.md"
        ps.write_utf8_exact(out_p, "".join(lines))
        return {"*": out_p.relative_to(ctx_dir.parent).as_posix()}

    for k, (st, fkey) in enumerate(markers):
        end = markers[k + 1][0] if k + 1 < len(markers) else len(lines)
        # Stop before any H2 divider (`## Extended Data Figures`) and any intro prose under it
        for h2_i in h2_lines:
            if st < h2_i < end:
                end = h2_i
                break
        while end > st + 1 and (not lines[end - 1].strip() or ci._HR_RE.match(lines[end - 1].strip())):
            end -= 1
        fname = f"figure_spec_{slugify(fkey, 28)}.md"
        out_p = ctx_dir / fname
        chunk_txt = "".join(lines[st:end])
        if fkey in fig_map and out_p.exists():
            ps.write_utf8_exact(out_p, ps.read_utf8_exact(out_p) + "\n" + chunk_txt)
        else:
            ps.write_utf8_exact(out_p, chunk_txt)
        fig_map[fkey] = out_p.relative_to(ctx_dir.parent).as_posix()
    return fig_map


class _UniqueAllocator:
    def __init__(self) -> None:
        self.ids: set[str] = set()
        self.files: set[str] = set()

    def alloc_id(self, base: str) -> str:
        if base not in self.ids:
            self.ids.add(base)
            return base
        n = 2
        while f"{base}_{n:02d}" in self.ids:
            n += 1
        cand = f"{base}_{n:02d}"
        self.ids.add(cand)
        return cand

    def alloc_file(self, base_name: str) -> str:
        if base_name not in self.files:
            self.files.add(base_name)
            return base_name
        stem = Path(base_name).stem
        suf = Path(base_name).suffix
        n = 2
        while f"{stem}_{n:02d}{suf}" in self.files:
            n += 1
        cand = f"{stem}_{n:02d}{suf}"
        self.files.add(cand)
        return cand


def _has_prose_lines(block_lines: list[str]) -> bool:
    """Return True if block_lines contains non-heading, non-HR prose outside code fences and HTML comments."""
    return any(
        s.strip() and not s.strip().startswith("#") and not ci._HR_RE.match(s.strip())
        for _, _, s in ps.iter_markdown_lines(block_lines, ci._fence_toggle, skip_yaml=False)
    )


def _emit_section(
    records: list[dict],
    alloc: _UniqueAllocator,
    sec_dir: Path,
    source_id: str,
    sec_id: str,
    filename: str,
    role: str,
    heading: str,
    start_idx: int,
    end_idx: int,
    chunk_text: str,
    editable: bool = True,
    extra: dict | None = None,
) -> None:
    u_id = alloc.alloc_id(sec_id)
    u_file = alloc.alloc_file(filename)
    ps.write_utf8_exact(sec_dir / u_file, chunk_text)
    rec = {
        "id": u_id,
        "source_id": source_id,
        "file": f"sections/{u_file}",
        "role": role,
        "heading": heading,
        "start_line": start_idx + 1,
        "end_line": end_idx,
        "editable": editable,
        "metrics": section_metrics(chunk_text, role),
        "preview": first_prose_preview(chunk_text),
    }
    if extra:
        rec.update(extra)
    records.append(rec)


def split_draft_file(
    draft_path: Path,
    sec_dir: Path,
    alloc: _UniqueAllocator,
    lock_backmatter: bool = False,
) -> list[dict]:
    raw_text = ps.read_utf8_exact(draft_path)
    lines = raw_text.splitlines(keepends=True)
    h2s = scan_headings(lines, level=2, skip_yaml=True)
    records: list[dict] = []

    def add_sec(
        sec_id: str,
        filename: str,
        role: str,
        heading: str,
        start_idx: int,
        end_idx: int,
        editable: bool = True,
        extra: dict | None = None,
    ) -> None:
        _emit_section(
            records, alloc, sec_dir, "draft", sec_id, filename, role, heading,
            start_idx, end_idx, "".join(lines[start_idx:end_idx]), editable, extra,
        )

    if not h2s:
        add_sec("draft_full", "01_draft_full.md", "other", draft_path.stem, 0, len(lines), True)
        return records

    if h2s[0][0] > 0:
        first_h1 = _extract_h1_title("".join(lines[: h2s[0][0]])) or "Frontmatter"
        add_sec("frontmatter", "00_frontmatter.md", "frontmatter", first_h1, 0, h2s[0][0], True)

    role_counters: dict[str, int] = {}
    results_sub_counter = 0
    methods_sub_counter = 0

    def _emit_inline_table_sec(
        h3_title: str,
        start_idx: int,
        end_idx: int,
        tbl_info: tuple[bool, int, str],
    ) -> None:
        is_ed_tbl, t_num, t_key = tbl_info
        tag = f"{t_num:02d}"
        t_sec_id = f"table_ed_{tag}" if is_ed_tbl else f"table_main_{tag}"
        t_fname = f"07_table_ed_{tag}.md" if is_ed_tbl else f"07_table_main_{tag}.md"
        t_role = "tables_ed" if is_ed_tbl else "tables"
        add_sec(
            t_sec_id,
            t_fname,
            t_role,
            h3_title,
            start_idx,
            end_idx,
            editable=False,
            extra={"table_key": t_key},
        )

    def _split_narrative_with_inline_tables(
        base_id: str,
        base_file: str,
        sec_role: str,
        h2_title: str,
        h2_idx: int,
        block_end: int,
        block_lines: list[str],
    ) -> None:
        h3s = scan_headings(block_lines, level=3)
        tbl_h3_indices: list[tuple[int, int, str, tuple[bool, int, str]]] = []
        for idx_i, (h3_rel, h3_title) in enumerate(h3s):
            tbl_info = _match_inline_table_h3(h3_title)
            if tbl_info is not None:
                tbl_h3_indices.append((idx_i, h3_rel, h3_title, tbl_info))
        if not tbl_h3_indices:
            add_sec(base_id, base_file, sec_role, h2_title, h2_idx, block_end, True)
            return

        cursor = 0
        cont_num = 1
        first_chunk = True
        stem = Path(base_file).stem
        for idx_i, h3_rel, h3_title, tbl_info in tbl_h3_indices:
            if h3_rel > cursor:
                if first_chunk:
                    add_sec(base_id, base_file, sec_role, h2_title, h2_idx + cursor, h2_idx + h3_rel, True)
                    first_chunk = False
                else:
                    cont_num += 1
                    cont_h = next((t for r, t in h3s if r == cursor), h2_title)
                    add_sec(
                        f"{base_id}_{cont_num:02d}",
                        f"{stem}_{cont_num:02d}_{slugify(cont_h)}.md",
                        sec_role,
                        cont_h,
                        h2_idx + cursor,
                        h2_idx + h3_rel,
                        True,
                    )
            t_end_rel = h3s[idx_i + 1][0] if idx_i + 1 < len(h3s) else len(block_lines)
            _emit_inline_table_sec(h3_title, h2_idx + h3_rel, h2_idx + t_end_rel, tbl_info)
            cursor = t_end_rel
        if cursor < len(block_lines):
            if first_chunk:
                add_sec(base_id, base_file, sec_role, h2_title, h2_idx + cursor, block_end, True)
            else:
                cont_num += 1
                cont_h = next((t for r, t in h3s if r == cursor), h2_title)
                add_sec(
                    f"{base_id}_{cont_num:02d}",
                    f"{stem}_{cont_num:02d}_{slugify(cont_h)}.md",
                    sec_role,
                    cont_h,
                    h2_idx + cursor,
                    block_end,
                    True,
                )

    for i, (h2_idx, h2_title) in enumerate(h2s):
        block_end = h2s[i + 1][0] if i + 1 < len(h2s) else len(lines)
        role = classify_h2(h2_title)
        block_lines = lines[h2_idx:block_end]

        if role == "abstract":
            add_sec("abstract", "01_abstract.md", "abstract", h2_title, h2_idx, block_end, True)
        elif role == "intro":
            _split_narrative_with_inline_tables("intro", "02_introduction.md", "intro", h2_title, h2_idx, block_end, block_lines)
        elif role in ("results", "methods"):
            is_results = role == "results"
            is_combined = is_results and bool(re.search(r"results\s+(?:and|&)\s+discussion", h2_title, re.IGNORECASE))
            extra_flag = {"combined_results_discussion": True} if is_combined else None
            file_pfx = "03_results" if is_results else "05_methods"
            h3s = scan_headings(block_lines, level=3)
            if not h3s:
                if is_results:
                    results_sub_counter += 1
                    sub_n = results_sub_counter
                else:
                    methods_sub_counter += 1
                    sub_n = methods_sub_counter
                add_sec(
                    f"{role}_{sub_n:02d}",
                    f"{file_pfx}_{sub_n:02d}_{slugify(h2_title)}.md",
                    role,
                    h2_title,
                    h2_idx,
                    block_end,
                    True,
                    extra=extra_flag,
                )
            else:
                pre_lines = block_lines[: h3s[0][0]]
                has_pre_prose = _has_prose_lines(pre_lines)
                add_sec(
                    f"{role}_00_header",
                    f"{file_pfx}_00_header.md",
                    f"{role}_header",
                    f"{h2_title} (header)",
                    h2_idx,
                    h2_idx + h3s[0][0],
                    editable=has_pre_prose,
                )
                for k, (h3_rel, h3_title) in enumerate(h3s, start=1):
                    h3_end_rel = h3s[k][0] if k < len(h3s) else len(block_lines)
                    tbl_info = _match_inline_table_h3(h3_title)
                    if tbl_info is not None:
                        _emit_inline_table_sec(h3_title, h2_idx + h3_rel, h2_idx + h3_end_rel, tbl_info)
                        continue
                    if not is_results and classify_h2(h3_title) == "backmatter":
                        bm_cnt = role_counters.get("backmatter", 0) + 1
                        role_counters["backmatter"] = bm_cnt
                        add_sec(
                            f"backmatter_{bm_cnt:02d}",
                            f"06_backmatter_{bm_cnt:02d}_{slugify(h3_title)}.md",
                            "backmatter",
                            h3_title,
                            h2_idx + h3_rel,
                            h2_idx + h3_end_rel,
                            editable=(not lock_backmatter),
                            extra={"lock_mode": "locked" if lock_backmatter else "backmatter_lock"},
                        )
                        continue
                    if is_results:
                        results_sub_counter += 1
                        sub_n = results_sub_counter
                    else:
                        methods_sub_counter += 1
                        sub_n = methods_sub_counter
                    add_sec(
                        f"{role}_{sub_n:02d}",
                        f"{file_pfx}_{sub_n:02d}_{slugify(h3_title)}.md",
                        role,
                        h3_title,
                        h2_idx + h3_rel,
                        h2_idx + h3_end_rel,
                        True,
                        extra=extra_flag,
                    )
        elif role == "discussion":
            _split_narrative_with_inline_tables("discussion", "04_discussion.md", "discussion", h2_title, h2_idx, block_end, block_lines)
        elif role in ("figure_legends_main", "figure_legends_ed"):
            default_ed = role == "figure_legends_ed"
            chunks = split_legend_block(block_lines, default_ed=default_ed)
            for c_idx, (c_st, c_end, label, item_key, is_table) in enumerate(chunks):
                if item_key is None:
                    prefix = "legend_ed" if default_ed else "legend_main"
                    fpref = "07_legend_ed" if default_ed else "07_legend_main"
                    add_sec(f"{prefix}_00_header", f"{fpref}_00_header.md", role, label, h2_idx + c_st, h2_idx + c_end, editable=False)
                elif is_table:
                    is_ed_item = item_key.startswith("Extended Data ")
                    m_num = re.search(r"(\d+)$", item_key)
                    tag = f"{int(m_num.group(1)):02d}" if m_num else f"{c_idx:02d}"
                    sec_id = f"table_ed_{tag}" if is_ed_item else f"table_main_{tag}"
                    fname = f"07_table_ed_{tag}.md" if is_ed_item else f"07_table_main_{tag}.md"
                    t_role = "tables_ed" if is_ed_item else "tables"
                    add_sec(
                        sec_id,
                        fname,
                        t_role,
                        label,
                        h2_idx + c_st,
                        h2_idx + c_end,
                        editable=False,
                        extra={"table_key": item_key},
                    )
                else:
                    is_ed_item = item_key.startswith("Extended Data ")
                    m_num = re.search(r"(\d+)$", item_key)
                    tag = f"{int(m_num.group(1)):02d}" if m_num else f"{c_idx:02d}"
                    sec_id = f"legend_ed_{tag}" if is_ed_item else f"legend_main_{tag}"
                    fname = f"07_legend_ed_{tag}.md" if is_ed_item else f"07_legend_main_{tag}.md"
                    l_role = "figure_legends_ed" if is_ed_item else "figure_legends_main"
                    add_sec(
                        sec_id,
                        fname,
                        l_role,
                        label,
                        h2_idx + c_st,
                        h2_idx + c_end,
                        editable=True,
                        extra={"figure_key": item_key},
                    )
        elif role in ("tables", "tables_ed"):
            is_ed = role == "tables_ed"
            pref = "table_ed" if is_ed else "tables"
            fpref = "07_table_ed" if is_ed else "07_tables"
            h3s = scan_headings(block_lines, level=3)
            if not h3s:
                add_sec(f"{pref}_01", f"{fpref}_01_{slugify(h2_title)}.md", role, h2_title, h2_idx, block_end, False)
            else:
                add_sec(
                    f"{pref}_00_header",
                    f"{fpref}_00_header.md",
                    f"{role}_header",
                    f"{h2_title} (header)",
                    h2_idx,
                    h2_idx + h3s[0][0],
                    editable=False,
                )
                for k, (h3_rel, h3_title) in enumerate(h3s, start=1):
                    h3_end_rel = h3s[k][0] if k < len(h3s) else len(block_lines)
                    m_t = re.search(r"\b(?:Extended\s+Data\s+)?Table\s+(\d+)\b", h3_title, re.IGNORECASE)
                    tkey = (
                        (f"Extended Data Table {m_t.group(1)}" if is_ed else f"Table {m_t.group(1)}")
                        if m_t
                        else None
                    )
                    add_sec(
                        f"{pref}_{k:02d}",
                        f"{fpref}_{k:02d}_{slugify(h3_title)}.md",
                        role,
                        h3_title,
                        h2_idx + h3_rel,
                        h2_idx + h3_end_rel,
                        editable=False,
                        extra={"table_key": tkey} if tkey else None,
                    )
        elif role == "references":
            add_sec("references", "09_references.md", "references", h2_title, h2_idx, block_end, True)
        else:
            cnt = role_counters.get(role, 0) + 1
            role_counters[role] = cnt
            slug = slugify(h2_title)
            is_bm = role == "backmatter"
            num_pref = "06_backmatter" if is_bm else "06_other"
            bm_extra = {"lock_mode": "locked" if lock_backmatter else "backmatter_lock"} if is_bm else None
            add_sec(
                f"{role}_{cnt:02d}",
                f"{num_pref}_{cnt:02d}_{slug}.md",
                role,
                h2_title,
                h2_idx,
                block_end,
                editable=(not lock_backmatter) if is_bm else True,
                extra=bm_extra,
            )

    # Detect unheaded Nature-style Introduction sitting inside ## Abstract
    has_intro = any(r["role"] == "intro" for r in records)
    for r in records:
        if r["role"] == "abstract" and not has_intro:
            paras = _extract_prose_paragraphs(ps.read_utf8_exact(sec_dir / Path(r["file"]).name))
            if len(paras) >= 2:
                r["has_unheaded_intro"] = True
                r["paragraph_count"] = len(paras)
                intro_tail = " ".join(paras[1:])
                r["metrics"]["unheaded_intro_words"] = ci.count_words(intro_tail)
                r["metrics"]["unheaded_intro_ws_words"] = len(ci.HTML_INLINE_TAG_RE.sub("", intro_tail).split())

    return records


def _parse_supp_label(heading: str) -> tuple[str, str | None]:
    clean = re.sub(r"^\d+(?:\.\d+)*\.?\s+", "", ci._clean_heading_text(heading.strip()))
    m = SUPP_ID_RE.match(clean)
    if not m:
        return "section", None
    raw_kind = (m.group(1) or m.group(3)).lower().rstrip(".")
    num = m.group(2) or m.group(4)
    if raw_kind.startswith("fig"):
        return "figure", f"Supplementary Fig. {num}"
    if raw_kind.startswith("table"):
        return "table", f"Supplementary Table {num}"
    if raw_kind.startswith("note"):
        return "note", f"Supplementary Note {num}"
    if raw_kind.startswith("method"):
        return "methods", f"Supplementary Methods {num}"
    return raw_kind, f"Supplementary {raw_kind.title()} {num}"


def split_supp_file(supp_path: Path, supp_idx: int, sec_dir: Path, alloc: _UniqueAllocator) -> list[dict]:
    raw_text = ps.read_utf8_exact(supp_path)
    lines = raw_text.splitlines(keepends=True)
    h2s = scan_headings(lines, level=2, skip_yaml=True)
    src_id = f"supp_{supp_idx:02d}"
    records: list[dict] = []
    item_counter = 0

    def add_supp(sec_id: str, filename: str, role: str, heading: str, st: int, end: int, editable: bool, extra: dict | None = None) -> None:
        _emit_section(
            records, alloc, sec_dir, src_id, sec_id, filename, role, heading,
            st, end, "".join(lines[st:end]), editable, extra,
        )

    if not h2s:
        add_supp(f"{src_id}_01", f"08_{src_id}_01_full.md", "supplement", supp_path.stem, 0, len(lines), True)
        return records

    if h2s[0][0] > 0:
        add_supp(
            f"{src_id}_00_preamble",
            f"08_{src_id}_00_preamble.md",
            "supplement_preamble",
            f"{supp_path.name} (preamble/TOC)",
            0,
            h2s[0][0],
            True,
        )

    for k, (h2_idx, h2_title) in enumerate(h2s, start=1):
        end_idx = h2s[k][0] if k < len(h2s) else len(lines)
        block_lines = lines[h2_idx:end_idx]
        supp_kind, supp_label = _parse_supp_label(h2_title)

        # If this H2 is an unnumbered container (e.g. `## Supplementary Notes` or `## Supplementary Tables`)
        # holding numbered H3 items (`### Supplementary Note S1`, `### Supplementary Table S1`), split H3 children!
        h3s = scan_headings(block_lines, level=3) if (supp_label is None and SUPP_CONTAINER_H2_RE.match(ci._clean_heading_text(h2_title))) else []
        matching_h3s = [h for h in h3s if _parse_supp_label(h[1])[1] is not None]
        if matching_h3s:
            pre_lines = block_lines[: h3s[0][0]]
            has_pre_prose = _has_prose_lines(pre_lines)
            add_supp(
                f"{src_id}_h2_{k:02d}_header",
                f"08_{src_id}_h2_{k:02d}_header.md",
                "supplement_header",
                f"{h2_title} (header)",
                h2_idx,
                h2_idx + h3s[0][0],
                editable=has_pre_prose,
            )
            for j, (h3_rel, h3_title) in enumerate(h3s):
                h3_end_rel = h3s[j + 1][0] if j + 1 < len(h3s) else len(block_lines)
                item_counter += 1
                ckind, clabel = _parse_supp_label(h3_title)
                add_supp(
                    f"{src_id}_{item_counter:02d}",
                    f"08_{src_id}_{item_counter:02d}_{slugify(h3_title, 32)}.md",
                    "supplement",
                    h3_title,
                    h2_idx + h3_rel,
                    h2_idx + h3_end_rel,
                    True,
                    extra={"supp_kind": ckind, "supp_label": clabel},
                )
        else:
            item_counter += 1
            add_supp(
                f"{src_id}_{item_counter:02d}",
                f"08_{src_id}_{item_counter:02d}_{slugify(h2_title, 32)}.md",
                "supplement",
                h2_title,
                h2_idx,
                end_idx,
                True,
                extra={"supp_kind": supp_kind, "supp_label": supp_label},
            )
    return records


def build_figure_pairing(sections: list[dict], figspec_map: dict[str, str]) -> tuple[dict[str, dict], list[dict]]:
    """
    Map each Results subsection ID to:
      - `owned_legend_sections`: DISJOINT write ownership (each legend assigned ONLY to the Results
        section with the highest non-blockquote mention count; ties broken by first appearance)
      - `readonly_legend_sections`: secondary cited legends (read-only; request edits from owner)
      - `readonly_table_sections`: cited Main/Extended Data Tables (always read-only context)
      - `figure_spec_slices`: read-only FIGURE_SPEC.md slices
    Also returns `unassigned_legends`: any figure legend in `sections` not cited by any Results subsection.
    """
    legend_by_fig: dict[str, str] = {}
    table_by_key: dict[str, str] = {}
    for s in sections:
        if s.get("figure_key"):
            legend_by_fig.setdefault(s["figure_key"], s["id"])
        if s.get("table_key"):
            table_by_key.setdefault(s["table_key"], s["id"])

    results_secs = [s for s in sections if s["role"] == "results" or s.get("combined_results_discussion")]
    results_ids = {s["id"] for s in results_secs}
    fallback_secs = (
        [s for s in sections if s["role"] == "abstract" and s.get("has_unheaded_intro")]
        + [s for s in sections if s["role"] == "intro"]
        + [s for s in sections if s["role"] == "discussion" and s["id"] not in results_ids]
        + [s for s in sections if s["role"] == "methods"]
    )

    # Determine exclusive legend owner by highest mention count in Results (fallback: Intro -> Methods for
    # legends not cited in Results, e.g. Intro/Methods-only Extended Data overview figures).
    owner_by_legend: dict[str, str] = {}
    for fkey, lid in legend_by_fig.items():
        best_rid: str | None = None
        best_cnt = 0
        for s in results_secs:
            cnt = s["metrics"].get("xref_counts", {}).get(fkey, 0)
            if cnt > best_cnt:
                best_cnt = cnt
                best_rid = s["id"]
        if best_rid is None:
            for s in fallback_secs:
                cnt = s["metrics"].get("xref_counts", {}).get(fkey, 0)
                if cnt > best_cnt:
                    best_cnt = cnt
                    best_rid = s["id"]
        if best_rid is not None:
            owner_by_legend[lid] = best_rid

    paired_secs = list(results_secs) + [s for s in fallback_secs if s["id"] in set(owner_by_legend.values())]
    pairing: dict[str, dict] = {}
    for s in paired_secs:
        xrefs = s["metrics"]["xrefs"]
        cited_main = sorted(
            {x for x in xrefs if x.startswith("Fig. ")},
            key=lambda z: int(re.search(r"\d+", z).group(0)),
        )
        cited_ed = sorted(
            {x for x in xrefs if x.startswith("Extended Data Fig. ")},
            key=lambda z: int(re.search(r"\d+", z).group(0)),
        )
        cited_tables = sorted(
            {x for x in xrefs if x.startswith("Table ") or x.startswith("Extended Data Table ")},
        )
        cited_supp = sorted({x for x in xrefs if x.startswith("Supplementary ")})

        owned_legends: list[str] = []
        readonly_legends: list[str] = []
        for f in cited_main + cited_ed:
            lid = legend_by_fig.get(f)
            if not lid:
                continue
            if owner_by_legend.get(lid) == s["id"]:
                owned_legends.append(lid)
            else:
                readonly_legends.append(lid)

        readonly_tables = [table_by_key[t] for t in cited_tables if t in table_by_key]
        spec_files = [figspec_map[f] for f in cited_main + cited_ed if f in figspec_map]
        if "*" in figspec_map and (cited_main or cited_ed):
            spec_files = [figspec_map["*"]]

        pairing[s["id"]] = {
            "main_figures": cited_main,
            "extended_data_figures": cited_ed,
            "cited_tables": cited_tables,
            "supp_refs": cited_supp,
            "owned_legend_sections": owned_legends,
            "readonly_legend_sections": readonly_legends,
            "readonly_table_sections": readonly_tables,
            "figure_spec_slices": spec_files,
        }

    unassigned = [
        {"id": lid, "figure_key": fkey}
        for fkey, lid in legend_by_fig.items()
        if lid not in owner_by_legend
    ]
    return pairing, unassigned


def _has_inline_figure_marker(text: str) -> bool:
    for _, _, clean in ps.iter_markdown_lines(text.splitlines(), ci._fence_toggle, skip_yaml=True):
        cs = clean.strip()
        if (
            re.search(r"!\[[^\]]*(?:Fig|Figure)\b", clean, re.IGNORECASE)
            or ps.STRUCTURAL_PLACEHOLDER_RE.fullmatch(cs)
            or ps.INLINE_CAPTION_LINE_RE.match(cs)
        ):
            return True
    return False


def _make_heading_index_entry(
    source_id: str,
    file_ref: str,
    level: int,
    role: str,
    heading: str,
    start_idx: int,
    end_idx: int,
    chunk_text: str,
    extra: dict | None = None,
) -> dict:
    m = section_metrics(chunk_text, role)
    paras = _extract_prose_paragraphs(chunk_text)
    para_count = m["paragraphs"] if m.get("paragraphs") else len(paras)
    max_para_w = m["max_paragraph_words"] if m.get("max_paragraph_words") else max((ci.count_words(p) for p in paras), default=0)
    entry = {
        "source_id": source_id,
        "file": file_ref,
        "level": level,
        "role": role,
        "heading": heading,
        "start_line": start_idx + 1,
        "end_line": end_idx,
        "words": m["words"],
        "ws_words": m["ws_words"],
        "paragraphs": para_count,
        "max_paragraph_words": max_para_w,
        "sentences": m["sentences"],
        "numbers_per_sentence": m["numbers_per_sentence"],
        "parens_per_sentence": m["parens_per_sentence"],
        "sentences_gt_60w": m["sentences_gt_60w"],
        "ws_sentences_gt_60w": m["ws_sentences_gt_60w"],
        "crowded": m["crowded"],
        "template_tokens": m["template_tokens"],
        "xrefs": m["xrefs"],
        "preview": first_prose_preview(chunk_text),
    }
    if extra:
        entry.update(extra)
    return entry


def _build_draft_heading_index(
    draft_text: str,
    draft_stem: str,
    file_ref: str,
) -> tuple[list[dict], int, int, bool]:
    """
    Build a lightweight heading/line/word/paragraph index for the main draft WITHOUT writing
    any section files. Returns `(entries, main_prose_words, main_ws_words, inline_figs_in_results)`.
    """
    lines = draft_text.splitlines(keepends=True)
    h2s = scan_headings(lines, level=2, skip_yaml=True)
    entries: list[dict] = []
    inline_figs = False

    def add_idx(level: int, role: str, heading: str, st: int, en: int, extra: dict | None = None) -> None:
        chunk = "".join(lines[st:en])
        entries.append(_make_heading_index_entry("draft", file_ref, level, role, heading, st, en, chunk, extra=extra))

    if not h2s:
        title = _extract_h1_title(draft_text) or draft_stem
        add_idx(1, "other", title, 0, len(lines))
        return entries, entries[0]["words"], entries[0]["ws_words"], False

    if h2s[0][0] > 0:
        first_h1 = _extract_h1_title("".join(lines[: h2s[0][0]])) or "Frontmatter"
        add_idx(1, "frontmatter", first_h1, 0, h2s[0][0])

    for i, (h2_idx, h2_title) in enumerate(h2s):
        block_end = h2s[i + 1][0] if i + 1 < len(h2s) else len(lines)
        role = classify_h2(h2_title)
        block_lines = lines[h2_idx:block_end]

        if role in ("results", "methods"):
            is_results = role == "results"
            is_combined = is_results and bool(re.search(r"results\s+(?:and|&)\s+discussion", h2_title, re.IGNORECASE))
            extra_flag = {"combined_results_discussion": True} if is_combined else None
            if is_results and not inline_figs and _has_inline_figure_marker("".join(block_lines)):
                inline_figs = True
            h3s = scan_headings(block_lines, level=3)
            if not h3s:
                add_idx(2, role, h2_title, h2_idx, block_end, extra=extra_flag)
            else:
                if _has_prose_lines(block_lines[: h3s[0][0]]):
                    add_idx(2, role, f"{h2_title} (header)", h2_idx, h2_idx + h3s[0][0], extra=extra_flag)
                for k, (h3_rel, h3_title) in enumerate(h3s, start=1):
                    h3_end_rel = h3s[k][0] if k < len(h3s) else len(block_lines)
                    tbl_info = _match_inline_table_h3(h3_title)
                    if tbl_info is not None:
                        t_role = "tables_ed" if tbl_info[0] else "tables"
                        add_idx(3, t_role, h3_title, h2_idx + h3_rel, h2_idx + h3_end_rel, extra={"table_key": tbl_info[2]})
                        continue
                    if not is_results and classify_h2(h3_title) == "backmatter":
                        add_idx(3, "backmatter", h3_title, h2_idx + h3_rel, h2_idx + h3_end_rel)
                        continue
                    add_idx(3, role, h3_title, h2_idx + h3_rel, h2_idx + h3_end_rel, extra=extra_flag)
        elif role in ("intro", "discussion"):
            h3s = scan_headings(block_lines, level=3)
            tbl_h3s = [
                (idx_i, h3_rel, h3_title, tbl_info)
                for idx_i, (h3_rel, h3_title) in enumerate(h3s)
                if (tbl_info := _match_inline_table_h3(h3_title)) is not None
            ]
            if not tbl_h3s:
                add_idx(2, role, h2_title, h2_idx, block_end)
            else:
                cursor = 0
                first_chunk = True
                for idx_i, h3_rel, h3_title, tbl_info in tbl_h3s:
                    if h3_rel > cursor:
                        cont_h = h2_title if first_chunk else next((t for r, t in h3s if r == cursor), h2_title)
                        add_idx(2 if first_chunk else 3, role, cont_h, h2_idx + cursor, h2_idx + h3_rel)
                        first_chunk = False
                    t_end_rel = h3s[idx_i + 1][0] if idx_i + 1 < len(h3s) else len(block_lines)
                    t_role = "tables_ed" if tbl_info[0] else "tables"
                    add_idx(3, t_role, h3_title, h2_idx + h3_rel, h2_idx + t_end_rel, extra={"table_key": tbl_info[2]})
                    cursor = t_end_rel
                if cursor < len(block_lines):
                    cont_h = h2_title if first_chunk else next((t for r, t in h3s if r == cursor), h2_title)
                    add_idx(2 if first_chunk else 3, role, cont_h, h2_idx + cursor, block_end)
        else:
            add_idx(2, role, h2_title, h2_idx, block_end)

    has_intro = any(e["role"] == "intro" for e in entries)
    for e in entries:
        if e["role"] == "abstract" and not has_intro:
            abs_chunk = "".join(lines[e["start_line"] - 1 : e["end_line"]])
            paras = _extract_prose_paragraphs(abs_chunk)
            if len(paras) >= 2:
                intro_tail = " ".join(paras[1:])
                e["has_unheaded_intro"] = True
                e["unheaded_intro_words"] = ci.count_words(intro_tail)
                e["unheaded_intro_ws_words"] = len(ci.HTML_INLINE_TAG_RE.sub("", intro_tail).split())

    main_prose_w = sum(e["words"] for e in entries if e["role"] in ("intro", "results", "discussion"))
    main_ws_w = sum(e["ws_words"] for e in entries if e["role"] in ("intro", "results", "discussion"))
    for e in entries:
        if e["role"] == "abstract" and e.get("has_unheaded_intro"):
            main_prose_w += e.get("unheaded_intro_words", 0)
            main_ws_w += e.get("unheaded_intro_ws_words", e.get("unheaded_intro_words", 0))
    if main_prose_w == 0 and not any(e["role"] in ("abstract", "intro", "results", "discussion") for e in entries):
        main_prose_w = sum(e["words"] for e in entries if e["role"] == "other")
        main_ws_w = sum(e["ws_words"] for e in entries if e["role"] == "other")
    return entries, main_prose_w, main_ws_w, inline_figs


def _build_supp_heading_index(supp_text: str, supp_idx: int, supp_name: str, file_ref: str) -> list[dict]:
    lines = supp_text.splitlines(keepends=True)
    h2s = scan_headings(lines, level=2, skip_yaml=True)
    src_id = f"supp_{supp_idx:02d}"
    entries: list[dict] = []

    if not h2s:
        entries.append(_make_heading_index_entry(src_id, file_ref, 1, "supplement", Path(supp_name).stem, 0, len(lines), supp_text))
        return entries

    if h2s[0][0] > 0:
        entries.append(
            _make_heading_index_entry(
                src_id, file_ref, 1, "supplement_preamble", f"{supp_name} (preamble/TOC)",
                0, h2s[0][0], "".join(lines[: h2s[0][0]]),
            )
        )
    for k, (h2_idx, h2_title) in enumerate(h2s, start=1):
        end_idx = h2s[k][0] if k < len(h2s) else len(lines)
        block_lines = lines[h2_idx:end_idx]
        supp_kind, supp_label = _parse_supp_label(h2_title)
        h3s = scan_headings(block_lines, level=3) if (supp_label is None and SUPP_CONTAINER_H2_RE.match(ci._clean_heading_text(h2_title))) else []
        matching_h3s = [h for h in h3s if _parse_supp_label(h[1])[1] is not None]
        if matching_h3s:
            for j, (h3_rel, h3_title) in enumerate(h3s):
                h3_end_rel = h3s[j + 1][0] if j + 1 < len(h3s) else len(block_lines)
                ckind, clabel = _parse_supp_label(h3_title)
                entries.append(
                    _make_heading_index_entry(
                        src_id, file_ref, 3, "supplement", h3_title,
                        h2_idx + h3_rel, h2_idx + h3_end_rel, "".join(block_lines[h3_rel:h3_end_rel]),
                        extra={"supp_kind": ckind, "supp_label": clabel},
                    )
                )
        else:
            entries.append(
                _make_heading_index_entry(
                    src_id, file_ref, 2, "supplement", h2_title,
                    h2_idx, end_idx, "".join(block_lines),
                    extra={"supp_kind": supp_kind, "supp_label": supp_label},
                )
            )
    return entries


def _build_archive_heading_index(arch_text: str, src_id: str, arch_name: str, file_ref: str) -> list[dict]:
    lines = arch_text.splitlines(keepends=True)
    h2s = scan_headings(lines, level=2, skip_yaml=True)
    entries: list[dict] = []
    if not h2s:
        entries.append(
            _make_heading_index_entry(
                src_id, file_ref, 1, "archive_preamble", f"{arch_name} (cut/reserved archive)",
                0, len(lines), arch_text,
            )
        )
        return entries
    if h2s[0][0] > 0:
        entries.append(
            _make_heading_index_entry(
                src_id, file_ref, 1, "archive_preamble", f"{arch_name} (cut/reserved archive)",
                0, h2s[0][0], "".join(lines[: h2s[0][0]]),
            )
        )
    for hi, (st, h_title) in enumerate(h2s):
        en = h2s[hi + 1][0] if hi + 1 < len(h2s) else len(lines)
        entries.append(_make_heading_index_entry(src_id, file_ref, 2, "archive", h_title, st, en, "".join(lines[st:en])))
    return entries


def _render_non_architecture_map(manifest: dict, run_mode: str) -> str:
    lines: list[str] = [
        "# Manuscript Architectural Map (Shared Orientation)",
        "",
        "## Run Mode",
        f"- **Run mode:** `{run_mode}` (requested: `{manifest.get('requested_mode', run_mode)}`) — {manifest.get('mode_reason', 'explicit')}",
    ]
    if run_mode == "surgical":
        lines.append(
            "- **Workflow:** Holistic whole-file surgical editing in `staged/` (ZERO section shattering). "
            "Every edit MUST trace to an approved `D-ID` in `defect_register.json` (enforced by `defect_register.py check-scope` & `assemble_manuscript.py --check-scope`)."
        )
    else:
        lines.append(
            "- **Workflow:** Strictly read-only audit (`baseline/` only; NO `staged/`, NO `sections/`, zero file modifications). "
            "Log diagnostic findings in `defect_register.json`."
        )
    lines.extend(["", "## Source Bundle"])
    for src in manifest["sources"]:
        sha_disp = f"{src['baseline_sha256'][:12]}..." if src.get("baseline_sha256") else "NEW"
        work_ref = src.get("staged_file") or src.get("baseline_file")
        work_lbl = "staged" if src.get("staged_file") else "baseline (read-only)"
        lines.append(f"- `{src['id']}`: `{src['original_path']}` (sha256: `{sha_disp}`) -> {work_lbl}: `{work_ref}`")
    if manifest.get("figure_spec_path"):
        lines.append(f"- `figure_spec` (read-only): `{manifest['figure_spec_path']}`")
    if manifest.get("detected_template_source"):
        lines.append(
            f"- **WARNING — Template source detected:** `{manifest['detected_template_source']}` "
            f"(confirm at Gate 1 whether to run `/paper-architect` on the `.template.md` source instead of the rendered draft!)"
        )
    if manifest.get("detected_archive_source"):
        lines.append(
            f"- **NOTICE — Pre-existing archive detected:** `{manifest['detected_archive_source']}` "
            f"(pass `--archive \"{manifest['detected_archive_source']}\"` to `split_manuscript.py` if adding cuts or restoring findings!)"
        )
    lines.append("")

    hidx = manifest.get("heading_index", [])
    main_prose_w = manifest.get("main_prose_words", 0)
    main_ws_w = sum(e.get("ws_words", e.get("words", 0)) for e in hidx if e.get("source_id") == "draft" and e.get("role") in ("intro", "results", "discussion"))
    for e in hidx:
        if e.get("source_id") == "draft" and e.get("role") == "abstract" and e.get("has_unheaded_intro"):
            main_ws_w += e.get("unheaded_intro_ws_words", e.get("unheaded_intro_words", 0))
    crowded = [e["heading"] for e in hidx if e.get("crowded")]
    monoliths = [e["heading"] for e in hidx if e.get("max_paragraph_words", 0) > 200]
    flags = manifest.get("layout_flags", {})
    flag_notes = []
    if flags.get("has_unheaded_intro"):
        flag_notes.append("unheaded Intro inside `## Abstract` (apply Abstract rubric to ¶1, CARS Intro rubric to ¶2..N)")
    if flags.get("combined_results_discussion"):
        flag_notes.append("combined `## Results and Discussion` (no separate Discussion section)")
    if flags.get("inline_figures_in_results"):
        flag_notes.append("inline figures/captions (`![Fig. ...]` / `{{compfig:...}}` / `**Fig. K | ...**`) inside Results (preserve image links, template macros & captions)")
    if flags.get("has_template_tokens"):
        flag_notes.append("template placeholders (`{{key}}`) active — 100% zero-drop/zero-typo conservation enforced by `check_integrity.py`")

    lines.append(
        f"**Headings indexed:** {len(hidx)} across {len(manifest['sources'])} file(s) | "
        f"**Main body (Intro+Res+Disc):** {main_prose_w:,} prose w ({main_ws_w:,} whitespace w) | "
        f"**Crowded (>4.5 nums/sent, human-only diagnostic):** {', '.join(crowded[:6]) if crowded else 'none'} | "
        f"**Monolith ¶ (>200w):** {', '.join(monoliths[:6]) if monoliths else 'none'}"
    )
    if flag_notes:
        lines.append(f"**Layout flags:** {'; '.join(flag_notes)}")
    one_offs = manifest.get("one_off_acronyms", [])
    if one_offs:
        oo_s = ", ".join(f"{x['acronym']} ({x['uses']}x)" for x in one_offs[:12])
        if len(one_offs) > 12:
            oo_s += f" (+{len(one_offs) - 12} more)"
        lines.append(f"**One-off/rare defined acronyms (<3 uses):** {oo_s}")
    undef_acrs = manifest.get("undefined_acronyms", [])
    if undef_acrs:
        ud_s = ", ".join(f"{x['acronym']} ({x['uses']}x)" for x in undef_acrs[:12])
        if len(undef_acrs) > 12:
            ud_s += f" (+{len(undef_acrs) - 12} more)"
        lines.append(f"**Undefined bare uppercase acronyms (advisory):** {ud_s}")

    lines.extend([
        "",
        "## Heading Index & Density Telemetry (Human-Only Diagnostics)",
        "",
        "| Source | Role | Heading | Lines | Words | ¶s | Max ¶w | Nums/Sent | >60w | File |",
        "|---|---|---|---:|---:|---:|---:|---:|---:|---|",
    ])
    for e in hidx:
        h_short = str(e.get("heading", "")).replace("|", "\\|")[:55]
        l_range = f"L{e.get('start_line', 1)}-L{e.get('end_line', 1)}"
        p_disp = str(e["paragraphs"]) if e.get("paragraphs") else "—"
        mp_disp = str(e["max_paragraph_words"]) if e.get("max_paragraph_words") else "—"
        gt60_cw = e.get("sentences_gt_60w", 0)
        gt60_ws = e.get("ws_sentences_gt_60w", gt60_cw)
        gt60_disp = f"{gt60_cw} (ws:{gt60_ws})" if gt60_ws > gt60_cw else str(gt60_cw)
        lines.append(
            f"| `{e['source_id']}` | {e['role']} | {h_short} | {l_range} | {e.get('words', 0)} | {p_disp} | {mp_disp} | "
            f"{e.get('numbers_per_sentence', 0.0):.2f} | {gt60_disp} | `{e['file']}` |"
        )

    lines.extend(["", "## Core Narrative Previews", ""])
    for e in hidx:
        if e.get("source_id") == "draft" and e.get("role") in ("frontmatter", "abstract", "intro", "results", "discussion"):
            lines.append(f"- **`{e['heading']}` (L{e['start_line']}-L{e['end_line']}):** {e.get('preview', '')}")

    supp_entries = [e for e in hidx if e.get("role") == "supplement"]
    if supp_entries:
        lines.extend(["", "## Supplementary Sections Index", ""])
        for e in supp_entries:
            lines.append(f"- **`{e['source_id']}` (L{e['start_line']}-L{e['end_line']}, {e.get('words', 0)}w):** {e['heading']}")

    lines.append("")
    return "\n".join(lines)


def render_manuscript_map(manifest: dict) -> str:
    run_mode = manifest.get("run_mode", "architecture")
    if run_mode != "architecture":
        return _render_non_architecture_map(manifest, run_mode)

    lines: list[str] = [
        "# Manuscript Architectural Map (Shared Orientation)",
        "",
        "## Source Bundle",
    ]
    for src in manifest["sources"]:
        sha_disp = f"{src['baseline_sha256'][:12]}..." if src.get("baseline_sha256") else "NEW"
        lines.append(f"- `{src['id']}`: `{src['original_path']}` (sha256: `{sha_disp}`)")
    if manifest.get("figure_spec_path"):
        lines.append(f"- `figure_spec` (read-only): `{manifest['figure_spec_path']}`")
    if manifest.get("detected_template_source"):
        lines.append(
            f"- **WARNING — Template source detected:** `{manifest['detected_template_source']}` "
            f"(confirm at Gate 1 whether to run `/paper-architect` on the `.template.md` source instead of the rendered draft!)"
        )
    if manifest.get("detected_archive_source"):
        lines.append(
            f"- **NOTICE — Pre-existing archive detected:** `{manifest['detected_archive_source']}` "
            f"(pass `--archive \"{manifest['detected_archive_source']}\"` to `split_manuscript.py` if adding cuts or restoring findings!)"
        )
    lines.append("")

    secs = manifest["sections"]
    editable_secs = [s for s in secs if s["editable"]]
    n_res = sum(1 for s in secs if s["role"] == "results")
    n_meth = sum(1 for s in secs if s["role"] == "methods")
    n_bm = sum(1 for s in secs if s["role"] == "backmatter")
    n_supp = sum(1 for s in secs if s["role"] == "supplement")
    n_arch = sum(1 for s in secs if s["role"] == "archive")
    main_body_secs = [s for s in secs if s["role"] in ("intro", "results", "discussion")]
    main_prose_w = sum(s["metrics"].get("words", 0) for s in main_body_secs)
    main_ws_w = sum(s["metrics"].get("ws_words", s["metrics"].get("words", 0)) for s in main_body_secs)
    for s in secs:
        if s["role"] == "abstract" and s.get("has_unheaded_intro"):
            main_prose_w += s["metrics"].get("unheaded_intro_words", 0)
            main_ws_w += s["metrics"].get("unheaded_intro_ws_words", s["metrics"].get("unheaded_intro_words", 0))
    crowded = [s["id"] for s in secs if s["metrics"].get("crowded")]
    monoliths = [s["id"] for s in secs if s["metrics"].get("max_paragraph_words", 0) > 200]
    flags = manifest.get("layout_flags", {})
    flag_notes = []
    if flags.get("has_unheaded_intro"):
        flag_notes.append("unheaded Intro inside `## Abstract` (apply Abstract rubric to ¶1, CARS Intro rubric to ¶2..N)")
    if flags.get("combined_results_discussion"):
        flag_notes.append("combined `## Results and Discussion` (no separate Discussion section)")
    if flags.get("inline_figures_in_results"):
        flag_notes.append("inline figures/captions (`![Fig. ...]` / `{{compfig:...}}` / `**Fig. K | ...**`) inside Results (preserve image links, template macros & captions)")
    if flags.get("has_template_tokens"):
        flag_notes.append("template placeholders (`{{key}}`) active — 100% zero-drop/zero-typo conservation enforced by `check_integrity.py` & `transfer_ledger.py`")

    arch_part = f", {n_arch} Archive" if n_arch else ""
    w2_total = n_meth + n_bm + n_supp + n_arch
    lines.append(
        f"**Sections:** {len(editable_secs)} editable ({n_res} Results, {n_meth} Methods, {n_supp} Supplement{arch_part}) | "
        f"**Main body (Intro+Res+Disc):** {main_prose_w:,} prose w ({main_ws_w:,} whitespace w) | "
        f"**Wave-2 pool trigger (`methods+backmatter+supp+archive > 10`):** {'POOLED (max 6 concurrent)' if w2_total > 10 else 'DIRECT (1 per section)'} | "
        f"**Crowded (>4.5 nums/sent):** {', '.join(crowded) if crowded else 'none'} | "
        f"**Monolith ¶ (>200w):** {', '.join(monoliths) if monoliths else 'none'}"
    )
    if flag_notes:
        lines.append(f"**Layout flags:** {'; '.join(flag_notes)}")
    bm_locked = [s["id"] for s in secs if s.get("lock_mode") == "backmatter_lock" and s.get("editable")]
    if bm_locked:
        lines.append(
            f"**Backmatter lock (`backmatter_lock`):** {', '.join(f'`{x}`' for x in bm_locked)} "
            f"(editable for prose/splits/spelling; protect URLs, DOIs, paths, accessions & placeholders)"
        )
    one_offs = manifest.get("one_off_acronyms", [])
    if one_offs:
        oo_s = ", ".join(f"{x['acronym']} ({x['uses']}x)" for x in one_offs[:12])
        if len(one_offs) > 12:
            oo_s += f" (+{len(one_offs) - 12} more)"
        lines.append(f"**One-off/rare defined acronyms (<3 uses):** {oo_s}")
    undef_acrs = manifest.get("undefined_acronyms", [])
    if undef_acrs:
        ud_s = ", ".join(f"{x['acronym']} ({x['uses']}x)" for x in undef_acrs[:12])
        if len(undef_acrs) > 12:
            ud_s += f" (+{len(undef_acrs) - 12} more)"
        lines.append(f"**Undefined bare uppercase acronyms (advisory):** {ud_s}")
    lines.extend([
        "",
        "## Section Inventory & Density Telemetry",
        "",
        "| ID | Role | Heading | Words | ¶s | Max ¶w | Nums/Sent | Parens/Sent | >60w | Crowded | Key XRefs | File |",
        "|---|---|---|---:|---:|---:|---:|---:|---:|---|---|---|",
    ])
    for s in secs:
        m = s["metrics"]
        xref_str = ", ".join(m["xrefs"][:4]) + (f" (+{len(m['xrefs']) - 4})" if len(m["xrefs"]) > 4 else "")
        h_short = s["heading"].replace("|", "\\|")[:55]
        p_disp = str(m["paragraphs"]) if m.get("paragraphs") else "—"
        mp_disp = str(m["max_paragraph_words"]) if m.get("max_paragraph_words") else "—"
        pps_val = m.get("parens_per_sentence")
        pps_disp = "—" if pps_val is None else f"{pps_val:.2f}"
        gt60_cw = m["sentences_gt_60w"]
        gt60_ws = m.get("ws_sentences_gt_60w", gt60_cw)
        gt60_disp = f"{gt60_cw} (ws:{gt60_ws})" if gt60_ws > gt60_cw else str(gt60_cw)
        lines.append(
            f"| `{s['id']}` | {s['role']} | {h_short} | {m['words']} | {p_disp} | {mp_disp} | "
            f"{m['numbers_per_sentence']:.2f} | {pps_disp} | "
            f"{gt60_disp} | {'YES' if m['crowded'] else 'no'} | {xref_str} | `{s['file']}` |"
        )

    lines.extend(["", "## Results <-> Figure, Legend & Table Pairing (Disjoint Ownership)", ""])
    for rid, p in manifest["figure_pairing"].items():
        figs = ", ".join(p["main_figures"] + p["extended_data_figures"]) or "(none cited)"
        own = ", ".join(f"`{x}`" for x in p["owned_legend_sections"]) or "(none)"
        ro_l = ", ".join(f"`{x}`" for x in p["readonly_legend_sections"]) or "(none)"
        ro_t = ", ".join(f"`{x}`" for x in p["readonly_table_sections"]) or "(none)"
        specs = ", ".join(f"`{x}`" for x in p["figure_spec_slices"]) or "(none)"
        lines.append(
            f"- **`{rid}`**: Figures: {figs} | Owned legends: {own} | Read-only legends: {ro_l} | "
            f"Read-only tables: {ro_t} | Figure Spec: {specs}"
        )
    unassigned = manifest.get("unassigned_legends", [])
    if unassigned:
        ua_s = ", ".join(f"`{u['id']}` ({u['figure_key']})" for u in unassigned)
        lines.append(f"- **Unassigned / Orphan Legends (uncited in Results/Intro/Discussion/Methods):** {ua_s}")

    lines.extend(["", "## Core Narrative Previews", ""])
    for s in secs:
        if s["role"] in ("frontmatter", "abstract", "intro", "results", "discussion"):
            lines.append(f"- **`{s['id']}` ({s['heading']}):** {s['preview']}")

    if n_supp > 0:
        lines.extend(["", "## Supplementary Sections Index", ""])
        for s in secs:
            if s["role"] == "supplement":
                lines.append(f"- **`{s['id']}`** ({s['metrics']['words']}w): {s['heading']}")

    lines.append("")
    return "\n".join(lines)


def _extract_outline_blocks(text: str) -> list[tuple[str, str]]:
    """
    Extract ordered `(kind, text)` blocks where `kind` is `'para'` or `'blockquote'`,
    delegating to `_pa_shared.parse_section_blocks` so paragraph numbering matches
    `transfer_ledger.py` and `manifest_ops.py` 100% (skipping YAML, code fences, HTML comments,
    headings, tables, table footnotes, images, `{{compfig:...}}`, and inline captions).
    """
    body = text[1:] if text.startswith("\ufeff") else text
    norm = body.replace("\r\n", "\n")
    raw_blocks = ps.parse_section_blocks(
        norm,
        ci._fence_toggle,
        ci._HR_RE,
        include_blockquotes=True,
        include_fences=False,
        strip_comments_from_text=True,
    )
    out: list[tuple[str, str]] = []
    for kind, _st, _en, blk_txt in raw_blocks:
        if kind == "blockquote":
            out.append((kind, re.sub(r"\s+", " ", blk_txt).strip()))
        else:
            blk_lines = [ln.strip() for ln in blk_txt.splitlines() if ln.strip()]
            list_line_cnt = sum(1 for ln in blk_lines if ci.LIST_ITEM_RE.match(ln))
            if list_line_cnt >= 2:
                joined = "\n".join(re.sub(r"\s+", " ", ln).strip() for ln in blk_lines)
            else:
                joined = re.sub(r"\s+", " ", " ".join(blk_lines)).strip()
            if joined:
                out.append((kind, joined))
    return out


def _extract_prose_paragraphs(text: str) -> list[str]:
    """Extract clean prose paragraphs (excluding blockquotes, captions, images, template macros, tables, and fences)."""
    return [body for kind, body in _extract_outline_blocks(text) if kind == "para"]


def _extract_h1_title(text: str) -> str | None:
    for _idx, _raw, s in ps.iter_markdown_lines(text.splitlines(), ci._fence_toggle, skip_yaml=True):
        m = re.match(r"^#\s+(.+?)\s*$", s)
        if m:
            return ps.strip_closing_atx(m.group(1))
    return None


def _extract_first_heading(text: str) -> str | None:
    """Return the first Markdown heading text (`#`..`######`) outside YAML, fences, and HTML comments."""
    for _, _, clean in ps.iter_markdown_lines(text.splitlines(keepends=True), ci._fence_toggle):
        m = re.match(r"^[ \t]{0,3}#{1,6}[ \t]+(.+?)$", clean)
        if m:
            return ps.strip_closing_atx(m.group(1))
    return None


def _format_outline_blocks(blocks: list[tuple[str, str]]) -> list[str]:
    """Render `(kind, text)` blocks from `_extract_outline_blocks` into reverse-outline bullet lines."""
    if not blocks:
        return ["- _(no body prose paragraphs)_"]
    out: list[str] = []
    p_idx = 0
    for kind, body in blocks:
        w = ci.count_words(body)
        if kind == "blockquote":
            prev = (body[:177].rstrip() + "...") if len(body) > 180 else body
            out.append(f"- _[Blockquote / Note, {w}w]_ {prev}")
            continue
        p_idx += 1
        cleaned_for_sents = ci.BARE_URL_RE.sub(" ", ci.MD_LINK_TEXT_RE.sub(r"\1", body))
        body_lines = [ln.strip() for ln in cleaned_for_sents.splitlines() if ln.strip()]
        if len(body_lines) >= 2 and sum(1 for ln in body_lines if ci.LIST_ITEM_RE.match(ln)) >= 2:
            sents = []
            for bln in body_lines:
                lm = re.match(r"^((?:[-*+]|\d+\.)\s+)", bln)
                sub_b = bln[len(lm.group(1)):] if lm else bln
                sents.extend(x.strip() for x in ci.split_sentences(sub_b) if ci.count_words(x) > 0)
            n_s = len(sents)
            opening = re.sub(r"\s+", " ", " ".join(body_lines)).strip()
        else:
            list_prefix_m = re.match(r"^((?:[-*+]|\d+\.)\s+)", cleaned_for_sents)
            list_prefix = list_prefix_m.group(1) if list_prefix_m else ""
            body_for_sents = cleaned_for_sents[len(list_prefix):]
            sents = [x.strip() for x in ci.split_sentences(body_for_sents) if ci.count_words(x) > 0]
            n_s = len(sents)
            opening = (list_prefix + sents[0]) if sents else body
            opening = re.sub(r"\s+", " ", opening).strip()
        if len(opening) > 220:
            opening = opening[:217].rstrip() + "..."
        flags: list[str] = []
        if w > 200 or n_s >= 9:
            flags.append("MONOLITH >200w" if w > 200 else f"MONOLITH {n_s}s")
        elif n_s == 1 and w > 50:
            flags.append("1-SENT WALL")
        flag_s = f" — {', '.join(flags)}" if flags else ""
        out.append(f"- **[¶{p_idx}, {w}w, {n_s}s{flag_s}]** {opening}")
    return out


def extract_reverse_outline_from_file(draft_path: Path) -> str:
    """
    Build a paragraph-level Reverse Outline directly from a whole-file draft (used in
    `surgical` and `audit-only` modes without section splitting).
    """
    out: list[str] = [
        "# Paragraph-Level Reverse Outline",
        "",
        "_Auto-extracted topic sentences and paragraph sizes across main narrative sections. "
        "Use to audit logical progression, one-message-per-paragraph discipline, and narrative arc._",
        "",
    ]
    if not draft_path.is_file():
        return "\n".join(out)
    raw_text = ps.read_utf8_exact(draft_path)
    lines = raw_text.splitlines(keepends=True)
    title = _extract_h1_title(raw_text)
    if title:
        out.append(f"**Title:** {title}")
        out.append("")

    h2s = scan_headings(lines, level=2, skip_yaml=True)
    if not h2s:
        blocks = _extract_outline_blocks(raw_text)
        n_paras = sum(1 for k, _ in blocks if k == "para")
        out.append(f"## `draft` — {title or draft_path.stem} ({n_paras} ¶)")
        out.extend(_format_outline_blocks(blocks))
        out.append("")
        return "\n".join(out)

    for i, (h2_idx, h2_title) in enumerate(h2s):
        role = classify_h2(h2_title)
        if role not in ("abstract", "intro", "results", "discussion"):
            continue
        block_end = h2s[i + 1][0] if i + 1 < len(h2s) else len(lines)
        block_lines = lines[h2_idx:block_end]
        if role == "results":
            h3s = scan_headings(block_lines, level=3)
            if not h3s:
                blocks = _extract_outline_blocks("".join(block_lines))
                n_paras = sum(1 for k, _ in blocks if k == "para")
                out.append(f"## `{role}` — {h2_title} ({n_paras} ¶)")
                out.extend(_format_outline_blocks(blocks))
                out.append("")
            else:
                pre_lines = block_lines[: h3s[0][0]]
                if _has_prose_lines(pre_lines):
                    blocks = _extract_outline_blocks("".join(pre_lines))
                    n_paras = sum(1 for k, _ in blocks if k == "para")
                    out.append(f"## `{role}` — {h2_title} (header) ({n_paras} ¶)")
                    out.extend(_format_outline_blocks(blocks))
                    out.append("")
                for k, (h3_rel, h3_title) in enumerate(h3s, start=1):
                    if _match_inline_table_h3(h3_title) is not None:
                        continue
                    h3_end_rel = h3s[k][0] if k < len(h3s) else len(block_lines)
                    blocks = _extract_outline_blocks("".join(block_lines[h3_rel:h3_end_rel]))
                    n_paras = sum(1 for k_b, _ in blocks if k_b == "para")
                    out.append(f"## `{role}` — {h3_title} ({n_paras} ¶)")
                    out.extend(_format_outline_blocks(blocks))
                    out.append("")
        else:
            # Strip inline table H3 sub-blocks cleanly if present inside intro/discussion
            if role in ("intro", "discussion"):
                h3s = scan_headings(block_lines, level=3)
                tbl_ranges: list[tuple[int, int]] = []
                for idx_i, (h3_rel, h3_title) in enumerate(h3s):
                    if _match_inline_table_h3(h3_title) is not None:
                        t_end_rel = h3s[idx_i + 1][0] if idx_i + 1 < len(h3s) else len(block_lines)
                        tbl_ranges.append((h3_rel, t_end_rel))
                if tbl_ranges:
                    kept_lines: list[str] = []
                    cur = 0
                    for ts, te in tbl_ranges:
                        kept_lines.extend(block_lines[cur:ts])
                        cur = te
                    kept_lines.extend(block_lines[cur:])
                    chunk_txt = "".join(kept_lines)
                else:
                    chunk_txt = "".join(block_lines)
            else:
                chunk_txt = "".join(block_lines)
            blocks = _extract_outline_blocks(chunk_txt)
            n_paras = sum(1 for k_b, _ in blocks if k_b == "para")
            out.append(f"## `{role}` — {h2_title} ({n_paras} ¶)")
            out.extend(_format_outline_blocks(blocks))
            out.append("")
    return "\n".join(out)


def extract_reverse_outline(sections: list[dict], run_dir: Path) -> str:
    """
    Build a paragraph-level Reverse Outline across the main narrative sections
    (frontmatter title, abstract, intro, results, discussion).
    Each paragraph lists its word count, sentence count, and opening topic sentence.
    """
    out: list[str] = [
        "# Paragraph-Level Reverse Outline",
        "",
        "_Auto-extracted topic sentences and paragraph sizes across main narrative sections. "
        "Use to audit logical progression, one-message-per-paragraph discipline, and narrative arc._",
        "",
    ]
    for s in sections:
        role = s.get("role", "")
        is_full_draft = s.get("id") == "draft_full"
        if role not in ("frontmatter", "abstract", "intro", "results", "discussion") and not is_full_draft:
            continue
        sec_path = run_dir / s["file"]
        if not sec_path.is_file():
            continue
        txt = ps.read_utf8_exact(sec_path)
        if role == "frontmatter":
            title = _extract_h1_title(txt)
            if title:
                out.append(f"**Title:** {title}")
                out.append("")
            continue
        if is_full_draft:
            title = _extract_h1_title(txt)
            if title:
                out.append(f"**Title:** {title}")
                out.append("")
        blocks = _extract_outline_blocks(txt)
        n_paras = sum(1 for k, _ in blocks if k == "para")
        live_heading = s["heading"] if is_full_draft else (_extract_first_heading(txt) or s["heading"])
        out.append(f"## `{s['id']}` — {live_heading} ({n_paras} ¶)")
        out.extend(_format_outline_blocks(blocks))
        out.append("")
    return "\n".join(out)


def main() -> int:
    ps.configure_utf8_stdio()
    ap = argparse.ArgumentParser(description="Deterministic Markdown manuscript splitter for paper-architect.")
    ap.add_argument("--draft", required=True, help="Path to main manuscript Markdown file")
    ap.add_argument("--supp", action="append", default=[], help="Companion supplementary Markdown file(s)")
    ap.add_argument("--refs", default=None, help="Optional external REFERENCES.md file")
    ap.add_argument("--archive", action="append", default=[], help="Optional existing non-submitted cut/reserved findings archive file(s) (e.g. CUT_FINDINGS.md)")
    ap.add_argument("--figure-spec", default=None, help="Optional read-only FIGURE_SPEC.md file")
    ap.add_argument("--out", required=True, help="Output run directory (created if missing)")
    ap.add_argument(
        "--mode",
        default="architecture",
        choices=VALID_MODES,
        help=(
            "Workflow run mode: architecture (default; full section split), "
            "surgical (whole-file staged/ with zero section shattering), "
            "audit-only (strictly read-only baseline + diagnostics), "
            "or auto (surgical if main_prose_words <= 4500 else architecture)"
        ),
    )
    ap.add_argument("--overwrite", action="store_true", help="Clean and overwrite an existing run directory containing manifest.json")
    ap.add_argument(
        "--lock-backmatter",
        action="store_true",
        help="Hard-lock backmatter sections (editable=False) instead of default editable backmatter_lock mode",
    )
    ap.add_argument("--no-verify", action="store_true", help="Skip automatic SHA-256 round-trip check")
    args = ap.parse_args()

    draft_path = Path(args.draft).resolve()
    if not draft_path.is_file():
        print(f"ERROR: draft file not found: {draft_path}", file=sys.stderr)
        return 2

    # Reject duplicate resolved source paths
    seen_paths: set[Path] = {draft_path}
    supp_paths: list[Path] = []
    for sp in args.supp:
        p = Path(sp).resolve()
        if not p.is_file():
            print(f"ERROR: supplement file not found: {p}", file=sys.stderr)
            return 2
        if p in seen_paths:
            print(f"ERROR: duplicate source path supplied: {p}", file=sys.stderr)
            return 2
        seen_paths.add(p)
        supp_paths.append(p)

    refs_path: Path | None = None
    if args.refs:
        refs_path = Path(args.refs).resolve()
        if not refs_path.is_file():
            print(f"ERROR: refs file not found: {refs_path}", file=sys.stderr)
            return 2
        if refs_path in seen_paths:
            print(f"ERROR: duplicate source path supplied for --refs: {refs_path}", file=sys.stderr)
            return 2
        seen_paths.add(refs_path)

    archive_paths: list[Path] = []
    for apath in args.archive:
        p = Path(apath).resolve()
        if not p.is_file():
            print(f"ERROR: archive file not found: {p}", file=sys.stderr)
            return 2
        if p in seen_paths:
            print(f"ERROR: duplicate source path supplied for --archive: {p}", file=sys.stderr)
            return 2
        seen_paths.add(p)
        archive_paths.append(p)

    figspec_path: Path | None = None
    if args.figure_spec:
        figspec_path = Path(args.figure_spec).resolve()
        if not figspec_path.is_file():
            print(f"ERROR: figure spec file not found: {figspec_path}", file=sys.stderr)
            return 2

    out_dir = Path(args.out).resolve()
    all_inputs = list(seen_paths) + ([figspec_path] if figspec_path is not None else [])
    for inp in all_inputs:
        if ps.is_rel_path(inp, out_dir):
            print(
                f"ERROR: refusing --out because input file resides inside --out directory: {inp}",
                file=sys.stderr,
            )
            return 2
    if (out_dir / "manifest.json").exists():
        if not args.overwrite:
            print(
                f"ERROR: run directory already contains manifest.json: {out_dir}. "
                f"Use a fresh --out directory or pass --overwrite to replace it cleanly.",
                file=sys.stderr,
            )
            return 2
        for sub in ("baseline", "baseline_sections", "sections", "assembled", "staged", "context", "verify_shadow"):
            sp_sub = out_dir / sub
            if sp_sub.is_dir():
                shutil.rmtree(sp_sub)
        for stale_f in (
            "manifest.json",
            "transfer_ledger.json",
            "defect_register.json",
            ".defect_register.lock",
            "passport.json",
            "assembled_audit.sha256.json",
            "FINAL_REVIEW.md",
            "REVISION_DIFF.md",
            "MASTER_BLUEPRINT.md",
        ):
            (out_dir / stale_f).unlink(missing_ok=True)

    draft_full_text = ps.read_utf8_exact(draft_path)
    requested_mode = args.mode
    preview_draft_idx, draft_main_prose_w, _draft_main_ws_w, preview_inline_figs = _build_draft_heading_index(
        draft_full_text, draft_path.stem, f"baseline/00_{draft_path.name}"
    )
    if requested_mode == "auto":
        if draft_main_prose_w <= AUTO_SURGICAL_MAX_WORDS:
            run_mode = "surgical"
            mode_reason = f"auto: main_prose_words={draft_main_prose_w} <= {AUTO_SURGICAL_MAX_WORDS}"
        else:
            run_mode = "architecture"
            mode_reason = f"auto: main_prose_words={draft_main_prose_w} > {AUTO_SURGICAL_MAX_WORDS}"
    else:
        run_mode = requested_mode
        mode_reason = f"explicit --mode {requested_mode}"

    base_dir = out_dir / "baseline"
    ctx_dir = out_dir / "context"
    base_dir.mkdir(parents=True, exist_ok=True)
    ctx_dir.mkdir(parents=True, exist_ok=True)

    detected_template_src = _detect_sibling_template(draft_path)
    detected_archive_src = _detect_sibling_archive(draft_path, archive_paths)
    draft_defs = ci.extract_defined_acronyms(draft_full_text)
    one_off_acronyms = ci.extract_one_off_acronyms(draft_full_text, draft_defs)
    undefined_acronyms = ci.extract_undefined_acronyms(draft_full_text, draft_defs)

    if run_mode in ("surgical", "audit-only"):
        is_surgical = run_mode == "surgical"
        staged_dir = out_dir / "staged"
        if is_surgical:
            staged_dir.mkdir(parents=True, exist_ok=True)

        sources: list[dict] = []
        heading_index: list[dict] = []

        def _register_whole_source(src_id: str, kind: str, src_path: Path, pref_name: str) -> tuple[str, str | None]:
            base_p = base_dir / pref_name
            shutil.copy2(src_path, base_p)
            st_rel: str | None = None
            if is_surgical:
                shutil.copy2(src_path, staged_dir / pref_name)
                st_rel = f"staged/{pref_name}"
            sources.append({
                "id": src_id,
                "kind": kind,
                "original_path": str(src_path),
                "basename": src_path.name,
                "baseline_file": f"baseline/{pref_name}",
                "staged_file": st_rel,
                "assembled_file": st_rel,
                "baseline_sha256": ps.sha256_file(src_path),
                "is_new": False,
            })
            return f"baseline/{pref_name}", st_rel

        # 1. Draft
        draft_base_rel, draft_st_rel = _register_whole_source("draft", "draft", draft_path, f"00_{draft_path.name}")
        draft_work_ref = draft_st_rel or draft_base_rel
        for entry in preview_draft_idx:
            e_copy = dict(entry)
            e_copy["file"] = draft_work_ref
            heading_index.append(e_copy)

        # 2. Supplements
        for idx, supp_path in enumerate(supp_paths, start=1):
            s_base_rel, s_st_rel = _register_whole_source(f"supp_{idx:02d}", "supplement", supp_path, f"{idx:02d}_{supp_path.name}")
            s_work_ref = s_st_rel or s_base_rel
            heading_index.extend(
                _build_supp_heading_index(ps.read_utf8_exact(supp_path), idx, supp_path.name, s_work_ref)
            )

        # 3. External References
        if refs_path is not None:
            r_base_rel, r_st_rel = _register_whole_source("refs", "references", refs_path, f"99_{refs_path.name}")
            r_work_ref = r_st_rel or r_base_rel
            refs_text = ps.read_utf8_exact(refs_path)
            heading_index.append(
                _make_heading_index_entry(
                    "refs", r_work_ref, 1, "references", refs_path.name,
                    0, len(refs_text.splitlines()), refs_text,
                )
            )

        # 3b. Existing Cut/Reserved Findings Archive(s)
        for a_idx, arch_path in enumerate(archive_paths, start=1):
            arch_src_id = "archive" if a_idx == 1 else f"archive_{a_idx:02d}"
            arch_pref = f"98_{arch_path.name}" if a_idx == 1 else f"98_{a_idx:02d}_{arch_path.name}"
            a_base_rel, a_st_rel = _register_whole_source(arch_src_id, "archive", arch_path, arch_pref)
            a_work_ref = a_st_rel or a_base_rel
            heading_index.extend(
                _build_archive_heading_index(ps.read_utf8_exact(arch_path), arch_src_id, arch_path.name, a_work_ref)
            )

        # 4. Read-only FIGURE_SPEC slicing
        figspec_map: dict[str, str] = {}
        figspec_resolved = None
        if figspec_path is not None:
            figspec_resolved = str(figspec_path)
            figspec_map = slice_figure_spec(figspec_path, ctx_dir)

        layout_flags = {
            "has_unheaded_intro": any(e.get("has_unheaded_intro") for e in heading_index if e["source_id"] == "draft"),
            "has_separate_discussion": any(e["role"] == "discussion" for e in heading_index if e["source_id"] == "draft"),
            "combined_results_discussion": any(e.get("combined_results_discussion") for e in heading_index if e["source_id"] == "draft"),
            "inline_figures_in_results": preview_inline_figs,
            "has_template_tokens": any(e.get("template_tokens", 0) > 0 for e in heading_index),
        }

        manifest = {
            "version": 3,
            "run_dir": str(out_dir),
            "requested_mode": requested_mode,
            "run_mode": run_mode,
            "mode_reason": mode_reason,
            "main_prose_words": draft_main_prose_w,
            "layout_flags": layout_flags,
            "detected_template_source": detected_template_src,
            "detected_archive_source": detected_archive_src,
            "sources": sources,
            "figure_spec_path": figspec_resolved,
            "figure_spec_slices": figspec_map,
            "figure_pairing": {},
            "unassigned_legends": [],
            "one_off_acronyms": one_off_acronyms,
            "undefined_acronyms": undefined_acronyms,
            "heading_index": heading_index,
            "sections": [],
        }
        ps.save_json_atomic(out_dir / "manifest.json", manifest)
        ps.write_utf8_exact(ctx_dir / "manuscript_map.md", render_manuscript_map(manifest))
        ps.write_utf8_exact(
            ctx_dir / "reverse_outline_baseline.md",
            extract_reverse_outline_from_file(out_dir / draft_base_rel),
        )

        import defect_register as dr
        dr.init_register(out_dir, overwrite=args.overwrite)

        passport_path = out_dir / "passport.json"
        if args.overwrite or not passport_path.exists():
            import passport as pp
            pp.init_passport(out_dir, overwrite=args.overwrite, run_mode=run_mode)

        if is_surgical and not args.no_verify:
            import assemble_manuscript as am
            ok, msgs = am.assemble_and_verify(out_dir, verify_roundtrip=True, check_ledger=False)
            for m in msgs:
                print(m)
            if not ok:
                print("ERROR: surgical baseline/staged byte verification FAILED!", file=sys.stderr)
                return 1

        print(
            f"Initialized {run_mode} workspace ({mode_reason}): "
            f"{len(heading_index)} heading(s) indexed across {len(sources)} source file(s)."
        )
        print(f"Manifest:        {out_dir / 'manifest.json'}")
        print(f"Map:             {ctx_dir / 'manuscript_map.md'}")
        print(f"Reverse outline: {ctx_dir / 'reverse_outline_baseline.md'}")
        print(f"Defect register: {out_dir / 'defect_register.json'}")
        print(f"Passport:        {passport_path}")
        if detected_template_src:
            print(f"WARNING: sibling template source detected: {detected_template_src}")
        if detected_archive_src:
            print(f"NOTICE: pre-existing archive detected (pass --archive if editing/restoring): {detected_archive_src}")
        return 0

    sec_dir = out_dir / "sections"
    sec_dir.mkdir(parents=True, exist_ok=True)

    alloc = _UniqueAllocator()
    sources: list[dict] = []
    all_sections: list[dict] = []

    # 1. Draft
    draft_base = base_dir / f"00_{draft_path.name}"
    shutil.copy2(draft_path, draft_base)
    sources.append({
        "id": "draft",
        "kind": "draft",
        "original_path": str(draft_path),
        "basename": draft_path.name,
        "baseline_file": f"baseline/{draft_base.name}",
        "assembled_file": f"assembled/00_{draft_path.name}",
        "baseline_sha256": ps.sha256_file(draft_path),
        "is_new": False,
    })
    all_sections.extend(split_draft_file(draft_path, sec_dir, alloc, lock_backmatter=args.lock_backmatter))

    # 2. Supplements
    for idx, supp_path in enumerate(supp_paths, start=1):
        supp_base = base_dir / f"{idx:02d}_{supp_path.name}"
        shutil.copy2(supp_path, supp_base)
        sources.append({
            "id": f"supp_{idx:02d}",
            "kind": "supplement",
            "original_path": str(supp_path),
            "basename": supp_path.name,
            "baseline_file": f"baseline/{supp_base.name}",
            "assembled_file": f"assembled/{idx:02d}_{supp_path.name}",
            "baseline_sha256": ps.sha256_file(supp_path),
            "is_new": False,
        })
        all_sections.extend(split_supp_file(supp_path, idx, sec_dir, alloc))

    # 3. External References
    if refs_path is not None:
        refs_base = base_dir / f"99_{refs_path.name}"
        shutil.copy2(refs_path, refs_base)
        sources.append({
            "id": "refs",
            "kind": "references",
            "original_path": str(refs_path),
            "basename": refs_path.name,
            "baseline_file": f"baseline/{refs_base.name}",
            "assembled_file": f"assembled/99_{refs_path.name}",
            "baseline_sha256": ps.sha256_file(refs_path),
            "is_new": False,
        })
        refs_text = ps.read_utf8_exact(refs_path)
        _emit_section(
            all_sections, alloc, sec_dir, "refs", "references_ext", "09_references_ext.md",
            "references", refs_path.name, 0, len(refs_text.splitlines()), refs_text, editable=True,
        )

    # 3b. Existing Cut/Reserved Findings Archive(s) (non-submitted)
    for a_idx, arch_path in enumerate(archive_paths, start=1):
        arch_src_id = "archive" if a_idx == 1 else f"archive_{a_idx:02d}"
        arch_base_name = f"98_{arch_path.name}" if a_idx == 1 else f"98_{a_idx:02d}_{arch_path.name}"
        arch_base = base_dir / arch_base_name
        shutil.copy2(arch_path, arch_base)
        sources.append({
            "id": arch_src_id,
            "kind": "archive",
            "original_path": str(arch_path),
            "basename": arch_path.name,
            "baseline_file": f"baseline/{arch_base_name}",
            "assembled_file": f"assembled/{arch_base_name}",
            "baseline_sha256": ps.sha256_file(arch_path),
            "is_new": False,
        })
        arch_text = ps.read_utf8_exact(arch_path)
        arch_lines = arch_text.splitlines(keepends=True)
        h2_pos = scan_headings(arch_lines, level=2, skip_yaml=True)

        def add_arch(sec_id_base: str, fname_base: str, role: str, heading: str, st: int, en: int, txt: str) -> None:
            _emit_section(
                all_sections, alloc, sec_dir, arch_src_id, sec_id_base, fname_base,
                role, heading, st, en, txt, editable=True,
            )

        if not h2_pos:
            add_arch(f"{arch_src_id}_00_preamble", f"10_{arch_src_id}_00_preamble.md", "archive_preamble", f"{arch_path.name} (cut/reserved archive)", 0, len(arch_lines), arch_text)
        else:
            if h2_pos[0][0] > 0:
                add_arch(f"{arch_src_id}_00_preamble", f"10_{arch_src_id}_00_preamble.md", "archive_preamble", f"{arch_path.name} (cut/reserved archive)", 0, h2_pos[0][0], "".join(arch_lines[: h2_pos[0][0]]))
            for hi, (st, h_title) in enumerate(h2_pos):
                en = h2_pos[hi + 1][0] if hi + 1 < len(h2_pos) else len(arch_lines)
                sid_base = f"{arch_src_id}_{hi + 1:02d}"
                add_arch(sid_base, f"10_{sid_base}_{slugify(h_title, 28)}.md", "archive", h_title, st, en, "".join(arch_lines[st:en]))

    # 4. Snapshot immutable per-section baselines for safe Phase-4 section revert (`manifest_ops.py revert-section`)
    base_sec_dir = out_dir / "baseline_sections"
    base_sec_dir.mkdir(parents=True, exist_ok=True)
    for s in all_sections:
        sec_src = out_dir / s["file"]
        bsec_name = Path(s["file"]).name
        shutil.copy2(sec_src, base_sec_dir / bsec_name)
        s["baseline_section_file"] = f"baseline_sections/{bsec_name}"

    # 5. Read-only FIGURE_SPEC slicing
    figspec_map: dict[str, str] = {}
    figspec_resolved = None
    if figspec_path is not None:
        figspec_resolved = str(figspec_path)
        figspec_map = slice_figure_spec(figspec_path, ctx_dir)

    pairing, unassigned_legends = build_figure_pairing(all_sections, figspec_map)

    inline_figs = False
    for s in all_sections:
        if s["role"] != "results":
            continue
        r_txt = ps.read_utf8_exact(out_dir / s["file"])
        for _, _, clean in ps.iter_markdown_lines(r_txt.splitlines(), ci._fence_toggle, skip_yaml=True):
            cs = clean.strip()
            if (
                re.search(r"!\[[^\]]*(?:Fig|Figure)\b", clean, re.IGNORECASE)
                or ps.STRUCTURAL_PLACEHOLDER_RE.fullmatch(cs)
                or ps.INLINE_CAPTION_LINE_RE.match(cs)
            ):
                inline_figs = True
                break
        if inline_figs:
            break

    has_template_tokens = any(s["metrics"].get("template_tokens", 0) > 0 for s in all_sections)

    layout_flags = {
        "has_unheaded_intro": any(s.get("has_unheaded_intro") for s in all_sections),
        "has_separate_discussion": any(s["role"] == "discussion" for s in all_sections),
        "combined_results_discussion": any(s.get("combined_results_discussion") for s in all_sections),
        "inline_figures_in_results": inline_figs,
        "has_template_tokens": has_template_tokens,
    }

    manifest = {
        "version": 3,
        "run_dir": str(out_dir),
        "requested_mode": requested_mode,
        "run_mode": run_mode,
        "mode_reason": mode_reason,
        "main_prose_words": draft_main_prose_w,
        "layout_flags": layout_flags,
        "detected_template_source": detected_template_src,
        "detected_archive_source": detected_archive_src,
        "sources": sources,
        "figure_spec_path": figspec_resolved,
        "figure_spec_slices": figspec_map,
        "figure_pairing": pairing,
        "unassigned_legends": unassigned_legends,
        "one_off_acronyms": one_off_acronyms,
        "undefined_acronyms": undefined_acronyms,
        "sections": all_sections,
    }
    ps.save_json_atomic(out_dir / "manifest.json", manifest)
    ps.write_utf8_exact(ctx_dir / "manuscript_map.md", render_manuscript_map(manifest))
    ps.write_utf8_exact(ctx_dir / "reverse_outline_baseline.md", extract_reverse_outline(all_sections, out_dir))

    ledger_path = out_dir / "transfer_ledger.json"
    if not ledger_path.exists():
        ps.save_json_atomic(ledger_path, {"version": 2, "transfers": []})

    import defect_register as dr
    dr.init_register(out_dir, overwrite=args.overwrite)

    passport_path = out_dir / "passport.json"
    if args.overwrite or not passport_path.exists():
        import passport as pp
        pp.init_passport(out_dir, overwrite=args.overwrite, run_mode=run_mode)

    if not args.no_verify:
        import assemble_manuscript as am
        ok, msgs = am.assemble_and_verify(out_dir, verify_roundtrip=True, check_ledger=False)
        for m in msgs:
            print(m)
        if not ok:
            print("ERROR: round-trip byte verification FAILED!", file=sys.stderr)
            return 1

    n_edit = sum(1 for s in all_sections if s["editable"])
    print(f"Split complete: {len(all_sections)} chunks ({n_edit} editable) across {len(sources)} source file(s).")
    print(f"Manifest:        {out_dir / 'manifest.json'}")
    print(f"Map:             {ctx_dir / 'manuscript_map.md'}")
    print(f"Reverse outline: {ctx_dir / 'reverse_outline_baseline.md'}")
    print(f"Passport:        {passport_path}")
    if detected_template_src:
        print(f"WARNING: sibling template source detected: {detected_template_src}")
    if detected_archive_src:
        print(f"NOTICE: pre-existing archive detected (pass --archive if editing/restoring): {detected_archive_src}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
