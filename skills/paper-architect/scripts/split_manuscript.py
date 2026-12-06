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
import hashlib
import json
import re
import shutil
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import check_integrity as ci

H2_RE = re.compile(r"^##\s+(.+?)\s*$")
H3_RE = re.compile(r"^###\s+(.+?)\s*$")

# Matches Main/ED Figure and Extended Data Table starts inside legend blocks
# Supports: ### / #### heading, **bold**, *italic*, __bold__, plain with delimiter, or ![img](...)
LEGEND_ITEM_START_RE = re.compile(
    r"^(?:[-*+]\s+)?"
    r"(?:"
    r"#{3,4}\s+(?:(Extended\s+Data|ED)\s+)?(Fig(?:ure)?\.?|Table)\s+(\d+)\b"
    r"|(?:\*{1,2}|_{1,2})(?:(Extended\s+Data|ED)\s+)?(Fig(?:ure)?\.?|Table)\s+(\d+)\b(?:\*{1,2}|_{1,2})?(?:\s*[.:|—–-])"
    r"|!\[(?:(Extended\s+Data|ED)\s+)?(Fig(?:ure)?\.?|Table)\s+(\d+)\b[^\]]*\]\("
    r"|(?:(Extended\s+Data|ED)\s+)?(Fig(?:ure)?\.?|Table)\s+(\d+)\s*[.:|—–-]"
    r")",
    re.IGNORECASE,
)

SUPP_ID_RE = re.compile(
    r"^(?:\*{1,2}|_{1,2})?(?:Supplementary|Supporting|Supp\.?)\s+"
    r"(Table|Note|Fig(?:ure)?\.?|Methods?|Text|Data|Information)\s*(S?\d+)",
    re.IGNORECASE,
)

SUPP_CONTAINER_H2_RE = re.compile(
    r"^(?:\d+(?:\.\d+)*\.?\s+)?"
    r"(?:Supplementary|Supporting)\s+(?:Tables?|Notes?|Figures?|Figs?\.?|Methods?|Information|Materials?|Text|Data)\s*$",
    re.IGNORECASE,
)

FIGSPEC_MAIN_RE = re.compile(r"^#{3,4}\s+(?:Main\s+)?(?:Fig(?:ure)?\.?)\s+(\d+)\b", re.IGNORECASE)
FIGSPEC_ED_LINE_RE = re.compile(
    r"^(?:[-*+]\s+(?:\*{1,2})?|#{3,4}\s+|\*{2})(?:Extended\s+Data|ED)\s+(?:Fig(?:ure)?\.?)\s+(\d+)\b",
    re.IGNORECASE,
)
INLINE_CAPTION_RE = re.compile(
    r"^(?:\*{1,2}|_{1,2})(?:(?:Extended\s+Data|ED|Supplementary|Supp\.?)\s+)?(?:Fig(?:ure)?\.?|Table)\s+S?\d+\b",
    re.IGNORECASE,
)
TEMPLATE_FIG_LINE_RE = re.compile(
    r"^\{\{\s*(?:compfig|fig|figure|table)\s*:[^{}\n]+\}\}\s*$",
    re.IGNORECASE,
)


def read_utf8_exact(path: Path) -> str:
    return path.read_bytes().decode("utf-8")


def write_utf8_exact(path: Path, text: str) -> None:
    path.write_bytes(text.encode("utf-8"))


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    return sha256_bytes(path.read_bytes())


def slugify(text: str, max_len: int = 36) -> str:
    cleaned = re.sub(r"[`*_~\[\](){}<>]", "", text).lower()
    cleaned = re.sub(r"[^a-z0-9]+", "_", cleaned).strip("_")
    if not cleaned:
        cleaned = "section"
    return cleaned[:max_len].rstrip("_") or "section"


def _yaml_frontmatter_end_line(lines: list[str]) -> int:
    """Return 0-based line index immediately AFTER leading YAML frontmatter, or 0 if none."""
    if not lines:
        return 0
    if not re.match(r"^---[ \t]*\r?$", lines[0].lstrip("\ufeff")):
        return 0
    for idx in range(1, len(lines)):
        if re.match(r"^(?:---|\.\.\.)[ \t]*\r?$", lines[idx]):
            return idx + 1
    return 0


def _update_html_comment_state(line_no_eol: str, in_comment: bool) -> tuple[bool, bool]:
    """
    Update multi-line HTML comment state on a line (masking inline code spans first).
    Returns (line_is_inside_comment_for_heading_skip, new_in_comment_state).
    """
    masked = ci._mask_inline_code(line_no_eol)
    pos = 0
    cur = in_comment
    started_in_comment = in_comment
    while pos < len(masked):
        if cur:
            end_i = masked.find("-->", pos)
            if end_i == -1:
                return True, True
            cur = False
            pos = end_i + 3
        else:
            st_i = masked.find("<!--", pos)
            if st_i == -1:
                break
            cur = True
            pos = st_i + 4
    # If the line starts with an HTML comment (or was already inside one), skip headings on it
    skip = started_in_comment or masked.lstrip().startswith("<!--")
    return skip, cur


def classify_h2(heading: str) -> str:
    raw = re.sub(r"\s+#+\s*$", "", heading.strip())
    h = ci._clean_heading_text(raw)
    h = re.sub(r"^\d+(?:\.\d+)*\.?\s+", "", h).strip()
    hl = h.lower()
    if re.match(r"^(?:abstract|summary(?:\s+paragraph)?)\b", hl):
        return "abstract"
    if re.match(r"^(?:introduction|background)\b", hl):
        return "intro"
    if re.match(r"^(?:results(?:\s+and\s+discussion)?|findings)\b", hl):
        return "results"
    if re.match(r"^(?:discussion(?:\s+and\s+conclusions?)?|conclusions?)\b", hl):
        return "discussion"
    if re.match(r"^(?:online\s+|star\s*[★*]?\s*|materials\s+and\s+|experimental\s+)?methods\b|^experimental\s+procedures\b", hl):
        return "methods"
    if re.match(r"^extended\s+data\s+tables?\b", hl):
        return "tables_ed"
    if re.match(r"^extended\s+data(?:\s+(?:figure\s+legends?|figures?))?\b", hl):
        return "figure_legends_ed"
    if re.match(r"^(?:main\s+)?figure\s+legends?\b|^figures?$", hl):
        return "figure_legends_main"
    if re.match(r"^(?:main\s+)?tables?\b", hl):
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
    start_idx = _yaml_frontmatter_end_line(lines) if skip_yaml else 0
    fence_char: str | None = None
    in_comment = False

    for idx in range(start_idx, len(lines)):
        s = lines[idx].rstrip("\r\n")
        if idx == 0:
            s = s.lstrip("\ufeff")
        if in_comment:
            _, in_comment = _update_html_comment_state(s, True)
            continue
        toggled, fence_char = ci._fence_toggle(s, fence_char)
        if toggled or fence_char is not None:
            continue
        skip_comment, in_comment = _update_html_comment_state(s, False)
        if skip_comment:
            continue
        m_h = pat.match(s)
        if m_h:
            results.append((idx, re.sub(r"\s+#+\s*$", "", m_h.group(1).strip())))
    return results


def _parse_legend_marker(line_no_eol: str, default_ed: bool) -> tuple[str, bool] | None:
    """Return (canonical_key, is_table) if line opens a Main/ED Figure or ED Table legend."""
    m = LEGEND_ITEM_START_RE.match(line_no_eol)
    if not m:
        return None
    for grp_base in (1, 4, 7, 10):
        kind_tok = m.group(grp_base + 1)
        if kind_tok:
            ed_tok = m.group(grp_base)
            num = m.group(grp_base + 2)
            is_table = kind_tok.lower().startswith("table")
            is_ed = bool(ed_tok) or default_ed
            if is_table:
                key = f"Extended Data Table {num}" if is_ed else f"Table {num}"
            else:
                key = f"Extended Data Fig. {num}" if is_ed else f"Fig. {num}"
            return key, is_table
    return None


def split_legend_block(
    lines: list[str],
    default_ed: bool,
) -> list[tuple[int, int, str, str | None, bool]]:
    """
    Split a Figure Legends / Extended Data block into header + per-figure/table chunks.
    Returns list of (rel_start, rel_end, label, item_key, is_table).
    Groups adjacent `![Fig. K](...)` and `**Fig. K.**` referring to the exact same item_key.
    """
    starts: list[tuple[int, str, bool]] = []
    fence_char: str | None = None
    in_comment = False

    for idx, raw in enumerate(lines):
        s = raw.rstrip("\r\n")
        if idx == 0:
            s = s.lstrip("\ufeff")
        if in_comment:
            _, in_comment = _update_html_comment_state(s, True)
            continue
        toggled, fence_char = ci._fence_toggle(s, fence_char)
        if toggled or fence_char is not None:
            continue
        skip_comment, in_comment = _update_html_comment_state(s, False)
        if skip_comment:
            continue
        parsed = _parse_legend_marker(s, default_ed=default_ed)
        if parsed:
            item_key, is_table = parsed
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


def raw_prose_stats(text: str) -> dict:
    """Compute real word, sentence, max-sentence, >60w, and number stats for non-body sections."""
    cleaned = ci.CODE_FENCE_RE.sub(" ", text)
    cleaned = ci.HTML_COMMENT_RE.sub(" ", cleaned)
    lines = [
        ln.strip()
        for ln in cleaned.splitlines()
        if ln.strip() and not ln.lstrip().startswith("#") and not ci._HR_RE.match(ln.strip())
    ]
    joined = " ".join(lines)
    words = ci.count_words(joined)
    sents = 0
    nums = 0
    max_w = 0
    gt60 = 0
    for ln in lines:
        if ln.startswith("|") and ln.endswith("|"):
            continue
        for s in ci.split_sentences(ci.BARE_URL_RE.sub(" ", ci.MD_LINK_TEXT_RE.sub(r"\1", ln))):
            w = ci.count_words(s)
            if w > 0:
                sents += 1
                nums += ci._count_inline_numbers(s)
                if w > max_w:
                    max_w = w
                if w > 60:
                    gt60 += 1
    return {
        "words": words,
        "sentences": sents,
        "max_sentence_words": max_w,
        "sentences_gt_60w": gt60,
        "numbers": nums,
        "numbers_per_sentence": round(nums / max(sents, 1), 2) if sents else 0.0,
    }


def _safe_body_density(text: str, role: str) -> dict:
    """Run compute_density without letting Results H3s like `### Methods comparison` trigger NON_BODY_HEADING_RE."""
    if role == "results":
        lines = text.splitlines(keepends=True)
        if lines and lines[0].startswith("### "):
            title = ci._clean_heading_text(lines[0][4:].strip())
            if ci.NON_BODY_HEADING_RE.match(title):
                text = "### Results subsection\n" + "".join(lines[1:])
    return ci.compute_density(text)


def _strip_blockquotes_and_fences(text: str) -> str:
    """Return text with YAML frontmatter, code fences, HTML comments, and Markdown `>` blockquotes removed."""
    lines = text.splitlines(keepends=True)
    start_idx = _yaml_frontmatter_end_line(lines)
    fence_char: str | None = None
    in_comment = False
    kept: list[str] = []
    for idx in range(start_idx, len(lines)):
        raw = lines[idx]
        if idx == 0:
            raw = raw.lstrip("\ufeff")
        s = raw.strip()
        if in_comment:
            _, in_comment = _update_html_comment_state(raw, True)
            continue
        toggled, fence_char = ci._fence_toggle(raw, fence_char)
        if toggled or fence_char is not None:
            continue
        skip_comment, in_comment = _update_html_comment_state(raw, False)
        if skip_comment:
            continue
        if s.startswith(">"):
            continue
        kept.append(raw)
    return "".join(kept)


def _extract_xref_counts_no_quotes(text: str) -> dict[str, int]:
    """Count display-item mentions per canonical key (`Fig. 1`, `Extended Data Fig. 3`, ...) excluding `>` blockquotes."""
    clean = _strip_blockquotes_and_fences(text)
    ordered = ci._extract_ordered_xrefs_from_text(clean)
    counts: dict[str, int] = {}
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


def section_metrics(text: str, role: str) -> dict:
    cites = sorted(set(ci.parse_citations(text)))
    xref_counts = _extract_xref_counts_no_quotes(text)
    xrefs = sorted(xref_counts.keys())
    acros = sorted(ci.extract_defined_acronyms(text).keys())
    tpl_tokens = sum(ci.extract_template_tokens(text).values())
    if role in ("abstract", "intro", "results", "discussion"):
        d = _safe_body_density(text, role)
        paras = _extract_prose_paragraphs(text)
        max_para_w = max((ci.count_words(p) for p in paras), default=0)
        crowded = (
            role != "abstract"
            and d["body_sentences"] >= 5
            and d["numbers_per_sentence"] > 4.5
        )
        return {
            "words": d["body_words"],
            "paragraphs": len(paras),
            "max_paragraph_words": max_para_w,
            "sentences": d["body_sentences"],
            "mean_sentence_words": d["mean_sentence_words"],
            "max_sentence_words": d["body_max_sentence_words"],
            "sentences_gt_60w": len(d["body_sentences_gt_60w"]),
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
    rs = raw_prose_stats(text)
    return {
        "words": rs["words"],
        "paragraphs": 0,
        "max_paragraph_words": 0,
        "sentences": rs["sentences"],
        "mean_sentence_words": round(rs["words"] / max(rs["sentences"], 1), 1) if rs["sentences"] else 0.0,
        "max_sentence_words": rs["max_sentence_words"],
        "sentences_gt_60w": rs["sentences_gt_60w"],
        "numbers": rs["numbers"],
        "numbers_per_sentence": rs["numbers_per_sentence"],
        "content_parens": 0,
        "parens_per_sentence": 0.0,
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
    start_idx = _yaml_frontmatter_end_line(lines)
    fence_char: str | None = None
    in_comment = False
    for idx in range(start_idx, len(lines)):
        s = lines[idx].strip()
        if in_comment:
            _, in_comment = _update_html_comment_state(s, True)
            continue
        toggled, fence_char = ci._fence_toggle(s, fence_char)
        if toggled or fence_char is not None:
            continue
        skip_comment, in_comment = _update_html_comment_state(s, False)
        if skip_comment:
            continue
        if not s or s.startswith("#") or s.startswith("|") or ci._HR_RE.match(s):
            continue
        s = re.sub(r"\s+", " ", s)
        return (s[:max_chars] + "...") if len(s) > max_chars else s
    return ""


def slice_figure_spec(spec_path: Path, ctx_dir: Path) -> dict[str, str]:
    """Slice FIGURE_SPEC.md read-only by figure key ('Fig. 1', 'Extended Data Fig. 2', etc.)."""
    lines = read_utf8_exact(spec_path).splitlines(keepends=True)
    ctx_dir.mkdir(parents=True, exist_ok=True)
    fig_map: dict[str, str] = {}

    markers: list[tuple[int, str]] = []
    fence_char: str | None = None
    in_comment = False
    for idx, raw in enumerate(lines):
        s = raw.rstrip("\r\n")
        if idx == 0:
            s = s.lstrip("\ufeff")
        if in_comment:
            _, in_comment = _update_html_comment_state(s, True)
            continue
        toggled, fence_char = ci._fence_toggle(s, fence_char)
        if toggled or fence_char is not None:
            continue
        skip_comment, in_comment = _update_html_comment_state(s, False)
        if skip_comment:
            continue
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
        write_utf8_exact(out_p, "".join(lines))
        return {"*": str(out_p.relative_to(ctx_dir.parent))}

    if markers[0][0] > 0:
        pre_p = ctx_dir / "figure_spec_preamble.md"
        write_utf8_exact(pre_p, "".join(lines[: markers[0][0]]))
        fig_map["_preamble"] = str(pre_p.relative_to(ctx_dir.parent))

    for k, (st, fkey) in enumerate(markers):
        end = markers[k + 1][0] if k + 1 < len(markers) else len(lines)
        # Trim trailing section dividers (`## Extended Data Figures`, `---`, blank lines) belonging to next group
        while end > st + 1 and (
            not lines[end - 1].strip()
            or re.match(r"^##\s+", lines[end - 1])
            or ci._HR_RE.match(lines[end - 1].strip())
        ):
            end -= 1
        fname = f"figure_spec_{slugify(fkey, 28)}.md"
        out_p = ctx_dir / fname
        chunk_txt = "".join(lines[st:end])
        if fkey in fig_map and out_p.exists():
            write_utf8_exact(out_p, read_utf8_exact(out_p) + "\n" + chunk_txt)
        else:
            write_utf8_exact(out_p, chunk_txt)
        fig_map[fkey] = str(out_p.relative_to(ctx_dir.parent))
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


def split_draft_file(draft_path: Path, sec_dir: Path, alloc: _UniqueAllocator) -> list[dict]:
    raw_text = read_utf8_exact(draft_path)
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
        u_id = alloc.alloc_id(sec_id)
        u_file = alloc.alloc_file(filename)
        chunk_text = "".join(lines[start_idx:end_idx])
        write_utf8_exact(sec_dir / u_file, chunk_text)
        rec = {
            "id": u_id,
            "source_id": "draft",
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

    if not h2s:
        add_sec("draft_full", "01_draft_full.md", "other", draft_path.stem, 0, len(lines), True)
        return records

    if h2s[0][0] > 0:
        yaml_end = _yaml_frontmatter_end_line(lines)
        first_h1 = next(
            (
                l.lstrip("\ufeff").lstrip("#").strip()
                for l in lines[yaml_end : h2s[0][0]]
                if l.lstrip("\ufeff").startswith("# ")
            ),
            "Frontmatter",
        )
        add_sec("frontmatter", "00_frontmatter.md", "frontmatter", first_h1, 0, h2s[0][0], True)

    role_counters: dict[str, int] = {}
    results_sub_counter = 0
    methods_sub_counter = 0

    for i, (h2_idx, h2_title) in enumerate(h2s):
        block_end = h2s[i + 1][0] if i + 1 < len(h2s) else len(lines)
        role = classify_h2(h2_title)
        block_lines = lines[h2_idx:block_end]

        if role == "abstract":
            add_sec("abstract", "01_abstract.md", "abstract", h2_title, h2_idx, block_end, True)
        elif role == "intro":
            add_sec("intro", "02_introduction.md", "intro", h2_title, h2_idx, block_end, True)
        elif role == "results":
            is_combined = bool(re.search(r"results\s+and\s+discussion", h2_title, re.IGNORECASE))
            h3s = scan_headings(block_lines, level=3)
            if not h3s:
                results_sub_counter += 1
                add_sec(
                    f"results_{results_sub_counter:02d}",
                    f"03_results_{results_sub_counter:02d}_{slugify(h2_title)}.md",
                    "results",
                    h2_title,
                    h2_idx,
                    block_end,
                    True,
                    extra={"combined_results_discussion": is_combined} if is_combined else None,
                )
            else:
                pre_lines = block_lines[: h3s[0][0]]
                has_pre_prose = any(
                    l.strip() and not l.startswith("#") and not ci._HR_RE.match(l.strip()) for l in pre_lines
                )
                add_sec(
                    "results_00_header",
                    "03_results_00_header.md",
                    "results_header",
                    f"{h2_title} (header)",
                    h2_idx,
                    h2_idx + h3s[0][0],
                    editable=has_pre_prose,
                )
                for k, (h3_rel, h3_title) in enumerate(h3s, start=1):
                    results_sub_counter += 1
                    h3_end_rel = h3s[k][0] if k < len(h3s) else len(block_lines)
                    slug = slugify(h3_title)
                    add_sec(
                        f"results_{results_sub_counter:02d}",
                        f"03_results_{results_sub_counter:02d}_{slug}.md",
                        "results",
                        h3_title,
                        h2_idx + h3_rel,
                        h2_idx + h3_end_rel,
                        True,
                        extra={"combined_results_discussion": is_combined} if is_combined else None,
                    )
        elif role == "discussion":
            add_sec("discussion", "04_discussion.md", "discussion", h2_title, h2_idx, block_end, True)
        elif role == "methods":
            h3s = scan_headings(block_lines, level=3)
            if not h3s:
                methods_sub_counter += 1
                add_sec(
                    f"methods_{methods_sub_counter:02d}",
                    f"05_methods_{methods_sub_counter:02d}_{slugify(h2_title)}.md",
                    "methods",
                    h2_title,
                    h2_idx,
                    block_end,
                    True,
                )
            else:
                pre_lines = block_lines[: h3s[0][0]]
                has_pre_prose = any(
                    l.strip() and not l.startswith("#") and not ci._HR_RE.match(l.strip()) for l in pre_lines
                )
                add_sec(
                    "methods_00_header",
                    "05_methods_00_header.md",
                    "methods_header",
                    f"{h2_title} (header)",
                    h2_idx,
                    h2_idx + h3s[0][0],
                    editable=has_pre_prose,
                )
                for k, (h3_rel, h3_title) in enumerate(h3s, start=1):
                    methods_sub_counter += 1
                    h3_end_rel = h3s[k][0] if k < len(h3s) else len(block_lines)
                    slug = slugify(h3_title)
                    add_sec(
                        f"methods_{methods_sub_counter:02d}",
                        f"05_methods_{methods_sub_counter:02d}_{slug}.md",
                        "methods",
                        h3_title,
                        h2_idx + h3_rel,
                        h2_idx + h3_end_rel,
                        True,
                    )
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
            num_pref = "06_backmatter" if role == "backmatter" else "06_other"
            add_sec(
                f"{role}_{cnt:02d}",
                f"{num_pref}_{cnt:02d}_{slug}.md",
                role,
                h2_title,
                h2_idx,
                block_end,
                editable=(role != "backmatter"),
            )

    # Detect unheaded Nature-style Introduction sitting inside ## Abstract
    has_intro = any(r["role"] == "intro" for r in records)
    for r in records:
        if r["role"] == "abstract" and not has_intro:
            n_paras = len(_extract_prose_paragraphs(read_utf8_exact(sec_dir / Path(r["file"]).name)))
            if n_paras >= 2:
                r["has_unheaded_intro"] = True
                r["paragraph_count"] = n_paras

    return records


def _parse_supp_label(heading: str) -> tuple[str, str | None]:
    clean = ci._clean_heading_text(heading.strip())
    m = SUPP_ID_RE.match(clean)
    if not m:
        return "section", None
    raw_kind = m.group(1).lower().rstrip(".")
    num = m.group(2)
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
    raw_text = read_utf8_exact(supp_path)
    lines = raw_text.splitlines(keepends=True)
    h2s = scan_headings(lines, level=2, skip_yaml=True)
    src_id = f"supp_{supp_idx:02d}"
    records: list[dict] = []
    item_counter = 0

    def add_supp(sec_id: str, filename: str, role: str, heading: str, st: int, end: int, editable: bool, extra: dict | None = None) -> None:
        u_id = alloc.alloc_id(sec_id)
        u_file = alloc.alloc_file(filename)
        chunk_text = "".join(lines[st:end])
        write_utf8_exact(sec_dir / u_file, chunk_text)
        rec = {
            "id": u_id,
            "source_id": src_id,
            "file": f"sections/{u_file}",
            "role": role,
            "heading": heading,
            "start_line": st + 1,
            "end_line": end,
            "editable": editable,
            "metrics": section_metrics(chunk_text, role),
            "preview": first_prose_preview(chunk_text),
        }
        if extra:
            rec.update(extra)
        records.append(rec)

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
            has_pre_prose = any(
                l.strip() and not l.startswith("#") and not ci._HR_RE.match(l.strip()) for l in pre_lines
            )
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

    results_secs = [s for s in sections if s["role"] == "results"]

    # Determine exclusive legend owner by highest mention count (tie-break: earliest Results order)
    owner_by_legend: dict[str, str] = {}
    for fkey, lid in legend_by_fig.items():
        best_rid: str | None = None
        best_cnt = 0
        for s in results_secs:
            cnt = s["metrics"].get("xref_counts", {}).get(fkey, 0)
            if cnt > best_cnt:
                best_cnt = cnt
                best_rid = s["id"]
        if best_rid is not None:
            owner_by_legend[lid] = best_rid

    pairing: dict[str, dict] = {}
    for s in results_secs:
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


def render_manuscript_map(manifest: dict) -> str:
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
    lines.append("")

    secs = manifest["sections"]
    editable_secs = [s for s in secs if s["editable"]]
    n_res = sum(1 for s in secs if s["role"] == "results")
    n_meth = sum(1 for s in secs if s["role"] == "methods")
    n_supp = sum(1 for s in secs if s["role"] == "supplement")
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

    lines.append(
        f"**Sections:** {len(editable_secs)} editable ({n_res} Results, {n_meth} Methods, {n_supp} Supplement) | "
        f"**Wave-2 pool trigger (`methods+supp > 10`):** {'POOLED (max 6 concurrent)' if (n_meth + n_supp) > 10 else 'DIRECT (1 per section)'} | "
        f"**Crowded (>4.5 nums/sent):** {', '.join(crowded) if crowded else 'none'} | "
        f"**Monolith ¶ (>200w):** {', '.join(monoliths) if monoliths else 'none'}"
    )
    if flag_notes:
        lines.append(f"**Layout flags:** {'; '.join(flag_notes)}")
    one_offs = manifest.get("one_off_acronyms", [])
    if one_offs:
        oo_s = ", ".join(f"{x['acronym']} ({x['uses']}x)" for x in one_offs[:12])
        if len(one_offs) > 12:
            oo_s += f" (+{len(one_offs) - 12} more)"
        lines.append(f"**One-off/rare defined acronyms (<3 uses):** {oo_s}")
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
        lines.append(
            f"| `{s['id']}` | {s['role']} | {h_short} | {m['words']} | {p_disp} | {mp_disp} | "
            f"{m['numbers_per_sentence']:.2f} | {m['parens_per_sentence']:.2f} | "
            f"{m['sentences_gt_60w']} | {'YES' if m['crowded'] else 'no'} | {xref_str} | `{s['file']}` |"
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
        lines.append(f"- **Unassigned / Orphan Legends (not cited in Results yet):** {ua_s}")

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
    skipping YAML, code fences, HTML comments, headings, tables, images, `{{compfig:...}}`, and inline captions.
    """
    lines = text.splitlines()
    start_idx = _yaml_frontmatter_end_line(lines)
    fence_char: str | None = None
    in_comment = False
    blocks: list[tuple[str, str]] = []
    buf: list[str] = []
    cur_kind: str | None = None

    def flush() -> None:
        nonlocal cur_kind
        if not buf or cur_kind is None:
            buf.clear()
            cur_kind = None
            return
        joined = re.sub(r"\s+", " ", " ".join(buf)).strip()
        kind = cur_kind
        buf.clear()
        cur_kind = None
        if not joined:
            return
        if kind == "para" and (INLINE_CAPTION_RE.match(joined) or TEMPLATE_FIG_LINE_RE.match(joined)):
            return
        blocks.append((kind, joined))

    for idx in range(start_idx, len(lines)):
        raw = lines[idx]
        if idx == 0:
            raw = raw.lstrip("\ufeff")
        s = raw.strip()
        if in_comment:
            _, in_comment = _update_html_comment_state(raw, True)
            flush()
            continue
        toggled, fence_char = ci._fence_toggle(raw, fence_char)
        if toggled or fence_char is not None:
            flush()
            continue
        skip_comment, in_comment = _update_html_comment_state(raw, False)
        if skip_comment:
            flush()
            continue
        if (
            not s
            or s.startswith("#")
            or ci._HR_RE.match(s)
            or s.startswith("|")
            or s.startswith("![")
            or TEMPLATE_FIG_LINE_RE.match(s)
        ):
            flush()
            continue
        if s.startswith(">"):
            if cur_kind != "blockquote":
                flush()
                cur_kind = "blockquote"
            buf.append(re.sub(r"^>\s?", "", s))
            continue
        if ci.LIST_ITEM_RE.match(raw):
            flush()
            cur_kind = "para"
            buf.append(s)
            continue
        if cur_kind != "para":
            flush()
            cur_kind = "para"
        buf.append(s)
    flush()
    return blocks


def _extract_prose_paragraphs(text: str) -> list[str]:
    """Extract clean prose paragraphs (excluding blockquotes, captions, images, template macros, tables, and fences)."""
    return [body for kind, body in _extract_outline_blocks(text) if kind == "para"]


def _extract_h1_title(text: str) -> str | None:
    lines = text.splitlines()
    start_idx = _yaml_frontmatter_end_line(lines)
    fence_char: str | None = None
    in_comment = False
    for idx in range(start_idx, len(lines)):
        raw = lines[idx]
        if idx == 0:
            raw = raw.lstrip("\ufeff")
        if in_comment:
            _, in_comment = _update_html_comment_state(raw, True)
            continue
        toggled, fence_char = ci._fence_toggle(raw, fence_char)
        if toggled or fence_char is not None:
            continue
        skip_comment, in_comment = _update_html_comment_state(raw, False)
        if skip_comment:
            continue
        m = re.match(r"^#\s+(.+?)\s*$", raw.rstrip("\r\n"))
        if m:
            return re.sub(r"\s+#+\s*$", "", m.group(1).strip())
    return None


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
        txt = read_utf8_exact(sec_path)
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
        out.append(f"## `{s['id']}` — {s['heading']} ({n_paras} ¶)")
        if not blocks:
            out.append("- _(no body prose paragraphs)_")
        else:
            p_idx = 0
            for kind, body in blocks:
                w = ci.count_words(body)
                if kind == "blockquote":
                    prev = (body[:177].rstrip() + "...") if len(body) > 180 else body
                    out.append(f"- _[Blockquote / Note, {w}w]_ {prev}")
                    continue
                p_idx += 1
                cleaned_for_sents = ci.BARE_URL_RE.sub(" ", ci.MD_LINK_TEXT_RE.sub(r"\1", body))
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
        out.append("")
    return "\n".join(out)


def main() -> int:
    for _stream in (sys.stdout, sys.stderr):
        if hasattr(_stream, "reconfigure"):
            try:
                _stream.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass
    ap = argparse.ArgumentParser(description="Deterministic Markdown manuscript splitter for paper-architect.")
    ap.add_argument("--draft", required=True, help="Path to main manuscript Markdown file")
    ap.add_argument("--supp", action="append", default=[], help="Companion supplementary Markdown file(s)")
    ap.add_argument("--refs", default=None, help="Optional external REFERENCES.md file")
    ap.add_argument("--figure-spec", default=None, help="Optional read-only FIGURE_SPEC.md file")
    ap.add_argument("--out", required=True, help="Output run directory (created if missing)")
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

    out_dir = Path(args.out).resolve()
    base_dir = out_dir / "baseline"
    sec_dir = out_dir / "sections"
    ctx_dir = out_dir / "context"
    for d in (base_dir, sec_dir, ctx_dir):
        d.mkdir(parents=True, exist_ok=True)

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
        "baseline_sha256": sha256_file(draft_path),
        "is_new": False,
    })
    all_sections.extend(split_draft_file(draft_path, sec_dir, alloc))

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
            "baseline_sha256": sha256_file(supp_path),
            "is_new": False,
        })
        all_sections.extend(split_supp_file(supp_path, idx, sec_dir, alloc))

    # 3. External References
    if refs_path is not None:
        refs_base = base_dir / f"99_{refs_path.name}"
        shutil.copy2(refs_path, refs_base)
        refs_sec_name = alloc.alloc_file("09_references_ext.md")
        refs_sec = sec_dir / refs_sec_name
        shutil.copy2(refs_path, refs_sec)
        sources.append({
            "id": "refs",
            "kind": "references",
            "original_path": str(refs_path),
            "basename": refs_path.name,
            "baseline_file": f"baseline/{refs_base.name}",
            "assembled_file": f"assembled/99_{refs_path.name}",
            "baseline_sha256": sha256_file(refs_path),
            "is_new": False,
        })
        refs_text = read_utf8_exact(refs_path)
        all_sections.append({
            "id": alloc.alloc_id("references_ext"),
            "source_id": "refs",
            "file": f"sections/{refs_sec_name}",
            "role": "references",
            "heading": refs_path.name,
            "start_line": 1,
            "end_line": len(refs_text.splitlines()),
            "editable": True,
            "metrics": section_metrics(refs_text, "references"),
            "preview": first_prose_preview(refs_text),
        })

    # 4. Read-only FIGURE_SPEC slicing
    figspec_map: dict[str, str] = {}
    figspec_resolved = None
    if args.figure_spec:
        fsp = Path(args.figure_spec).resolve()
        if not fsp.is_file():
            print(f"ERROR: figure spec file not found: {fsp}", file=sys.stderr)
            return 2
        figspec_resolved = str(fsp)
        figspec_map = slice_figure_spec(fsp, ctx_dir)

    pairing, unassigned_legends = build_figure_pairing(all_sections, figspec_map)

    inline_figs = False
    for s in all_sections:
        if s["role"] != "results":
            continue
        r_txt = read_utf8_exact(out_dir / s["file"])
        if (
            re.search(r"!\[[^\]]*(?:Fig|Figure)\b", r_txt, re.IGNORECASE)
            or any(TEMPLATE_FIG_LINE_RE.match(ln.strip()) for ln in r_txt.splitlines())
            or any(INLINE_CAPTION_RE.match(ln.strip()) for ln in r_txt.splitlines())
        ):
            inline_figs = True
            break

    draft_full_text = read_utf8_exact(draft_path)
    has_template_tokens = any(s["metrics"].get("template_tokens", 0) > 0 for s in all_sections)
    detected_template_src = _detect_sibling_template(draft_path)
    one_off_acronyms = ci.extract_one_off_acronyms(draft_full_text)

    layout_flags = {
        "has_unheaded_intro": any(s.get("has_unheaded_intro") for s in all_sections),
        "has_separate_discussion": any(s["role"] == "discussion" for s in all_sections),
        "combined_results_discussion": any(s.get("combined_results_discussion") for s in all_sections),
        "inline_figures_in_results": inline_figs,
        "has_template_tokens": has_template_tokens,
    }

    manifest = {
        "version": 2,
        "run_dir": str(out_dir),
        "layout_flags": layout_flags,
        "detected_template_source": detected_template_src,
        "sources": sources,
        "figure_spec_path": figspec_resolved,
        "figure_spec_slices": figspec_map,
        "figure_pairing": pairing,
        "unassigned_legends": unassigned_legends,
        "one_off_acronyms": one_off_acronyms,
        "sections": all_sections,
    }
    write_utf8_exact(out_dir / "manifest.json", json.dumps(manifest, indent=2) + "\n")
    write_utf8_exact(ctx_dir / "manuscript_map.md", render_manuscript_map(manifest))
    write_utf8_exact(ctx_dir / "reverse_outline_baseline.md", extract_reverse_outline(all_sections, out_dir))

    ledger_path = out_dir / "transfer_ledger.json"
    if not ledger_path.exists():
        write_utf8_exact(ledger_path, json.dumps({"version": 2, "transfers": []}, indent=2) + "\n")

    passport_path = out_dir / "passport.json"
    if not passport_path.exists():
        import passport as pp
        pp.init_passport(out_dir)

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
    return 0


if __name__ == "__main__":
    sys.exit(main())
