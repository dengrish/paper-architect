"""
Shared stdlib-only utilities for `paper-architect` workflow scripts.

Kept separate from `audit_numbers.py` and `check_integrity.py` so those two
verification scripts remain cleanly portable as a standalone pair (shared directly by `skills/paper-polish/`).
"""
from __future__ import annotations

from contextlib import contextmanager
from datetime import datetime, timezone
import hashlib
import json
import os
import re
import shutil
import sys
import tempfile
import time
from pathlib import Path
from typing import Callable, Iterator

if os.name == "nt":
    import msvcrt  # type: ignore[import-not-found]
else:
    import fcntl


def configure_utf8_stdio() -> None:
    """Guard stdout/stderr against Windows cp1252 crashes on Unicode scientific symbols."""
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    return sha256_bytes(path.read_bytes())


def now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def read_utf8_exact(path: Path, errors: str = "strict") -> str:
    return path.read_bytes().decode("utf-8", errors=errors)


def strip_closing_atx(text: str) -> str:
    """Strip CommonMark optional closing ATX hashes (` ###`) without damaging trailing `C#`."""
    return re.sub(r"(?:[ \t]+#+)?[ \t]*$", "", text.strip())


def detect_eol(text: str) -> str:
    """Return CRLF if present in `text`, else LF."""
    return "\r\n" if "\r\n" in text else "\n"


ED_XREF_NORM_RE = re.compile(r"\bED\s+(Figs?\.?|Figures?|Tables?)\b")

# Inline figure/table caption opening lines (bold/italic `**Fig. 1 | ...**`, `**Extended Data Fig. 2.**`, `**Fig. 1 - ...**`)
INLINE_CAPTION_LINE_RE = re.compile(
    r"^(?:\*{1,3}|_{1,3})\s*(?:Extended\s+Data\s+|ED\s+|Supplementary\s+|Supporting\s+|Supp\.?\s*)?"
    r"(?:Figure|Fig\.?|Table)\s+S?\d+[A-Za-z]?(?:\*{1,3}|_{1,3})?(?:\s*[.:|—–]|\s+-\s+)",
    re.IGNORECASE,
)

# Structural figure/table template macros (`{{compfig:...}}`, `{{fig:...}}`, `{{table:...}}`)
STRUCTURAL_PLACEHOLDER_RE = re.compile(
    r"\{\{\s*(?:compfig|fig|figure|table)\s*:[^{}\n]+\}\}",
    re.IGNORECASE,
)

TABLE_FOOTNOTE_CUE_RE = re.compile(
    r"^(?:\*{1,2}|_{1,2})?(?:Abbreviations|Notes?|Footnotes?|Table\s+notes?|Legend|Source\s+Data)\s*[:.]"
    r"|\b(?:Abbreviations|Table\s+notes?)\s*:",
    re.IGNORECASE,
)

_ATX_HEADING_LINE_RE = re.compile(r"^[ \t]{0,3}#{1,6}(?:[ \t]+|$)")


def is_table_footnote_para(text: str) -> bool:
    """Return True if a paragraph immediately following a pipe table is an italic/Abbreviations/Note table footnote."""
    st = text.strip()
    if not st:
        return False
    if len(st) >= 3 and (
        (st.startswith("*") and not st.startswith(("**", "* ")) and st.endswith("*") and not st.endswith("**"))
        or (st.startswith("_") and not st.startswith(("__", "_ ")) and st.endswith("_") and not st.endswith("__"))
    ):
        return True
    return bool(TABLE_FOOTNOTE_CUE_RE.search(st))


def is_inline_display_block(block: str) -> bool:
    """Return True if a raw Markdown block is an inline image (`![...]`), structural macro, or inline figure/table caption."""
    s = block.strip()
    if not s:
        return False
    return (
        s.startswith("![")
        or bool(STRUCTURAL_PLACEHOLDER_RE.fullmatch(s))
        or bool(INLINE_CAPTION_LINE_RE.match(s))
    )


def parse_section_blocks(
    norm_text: str,
    fence_toggle_fn: Callable[[str, str | None], tuple[bool, str | None]],
    hr_re: re.Pattern[str],
    *,
    include_blockquotes: bool = False,
    include_fences: bool = False,
    strip_comments_from_text: bool = False,
) -> list[tuple[str, int, int, str]]:
    """
    Unified blank-line-delimited section block parser shared by `split_manuscript.py` and
    `transfer_ledger.py` so reverse-outline `¶1..¶N` numbering and `--paragraph N` indexing
    agree 100%.

    Accepts LF-normalized text (without BOM) and returns `[(kind, start_char, end_char, text), ...]`
    where `kind` is `'para'` or `'blockquote'`. Contiguous bullet/numbered lists stay one `'para'`
    block; YAML frontmatter, ATX headings, horizontal rules, standalone HTML comments, pipe tables,
    immediately following table footnotes, inline images (`![...]`), structural macros, and inline
    figure/table captions are excluded from `'para'` counts.
    """
    lines = norm_text.splitlines(keepends=True)
    if not lines:
        return []

    offsets: list[int] = []
    pos = 0
    for ln in lines:
        offsets.append(pos)
        pos += len(ln)

    start_idx = yaml_frontmatter_end_line(lines)
    blocks: list[tuple[str, int, int, str]] = []
    blk_start: int | None = None
    blk_end = 0
    cur_kind: str | None = None
    blk_is_fence = False
    fence_char: str | None = None
    in_comment = False
    just_after_table = False

    def _clean_block_comments(raw_blk: str) -> str:
        out_lines: list[str] = []
        ic = False
        for rln in raw_blk.splitlines():
            cln, ic = _strip_line_html_comments(rln, ic)
            if cln.strip():
                out_lines.append(cln.strip())
        return "\n".join(out_lines)

    def flush(reset_table: bool = False) -> None:
        nonlocal blk_start, blk_end, cur_kind, blk_is_fence, just_after_table
        if blk_start is not None and cur_kind is not None:
            raw_blk = norm_text[blk_start:blk_end].rstrip("\n")
            kind = cur_kind
            was_fence = blk_is_fence
            blk_start = None
            blk_end = 0
            cur_kind = None
            blk_is_fence = False
            if kind == "blockquote":
                if include_blockquotes:
                    bq_lines = [
                        re.sub(r"^>\s?", "", ln_b.strip())
                        for ln_b in raw_blk.splitlines()
                        if ln_b.strip()
                    ]
                    joined_bq = re.sub(r"\s+", " ", " ".join(bq_lines)).strip()
                    if strip_comments_from_text:
                        joined_bq = re.sub(r"\s+", " ", _clean_block_comments(joined_bq)).strip()
                    if joined_bq:
                        blocks.append(("blockquote", offsets_start, offsets_start + len(raw_blk), joined_bq))
            else:
                text_out = _clean_block_comments(raw_blk) if (strip_comments_from_text and not was_fence) else raw_blk
                s_blk = text_out.strip()
                is_tbl_fn = (not was_fence) and just_after_table and is_table_footnote_para(s_blk)
                is_non_prose = (
                    not s_blk
                    or (not was_fence and (
                        bool(hr_re.match(s_blk))
                        or is_only_html_comments(raw_blk)
                        or s_blk.startswith(("![", "|", ">"))
                        or bool(STRUCTURAL_PLACEHOLDER_RE.fullmatch(s_blk))
                        or bool(INLINE_CAPTION_LINE_RE.match(s_blk))
                        or is_tbl_fn
                    ))
                )
                if not is_non_prose:
                    blocks.append(("para", offsets_start, offsets_start + len(raw_blk), text_out))
                    just_after_table = False
                elif not is_tbl_fn:
                    just_after_table = False
        else:
            blk_start = None
            blk_end = 0
            cur_kind = None
            blk_is_fence = False
        if reset_table:
            just_after_table = False

    offsets_start = 0

    def _start_block(kind: str, st: int, en: int, is_fence_blk: bool = False) -> None:
        nonlocal blk_start, blk_end, cur_kind, blk_is_fence, offsets_start
        blk_start = st
        offsets_start = st
        blk_end = en
        cur_kind = kind
        blk_is_fence = is_fence_blk

    for idx in range(start_idx, len(lines)):
        ln = lines[idx]
        ln_no_eol = ln.rstrip("\n")
        ln_s = ln_no_eol.strip()
        line_st = offsets[idx]
        line_en = line_st + len(ln)

        if in_comment:
            end_c = ln_no_eol.find("-->")
            if end_c != -1:
                in_comment = False
                tail = ln_no_eol[end_c + 3 :].strip()
                if tail and not _ATX_HEADING_LINE_RE.match(tail) and not hr_re.match(tail):
                    if blk_start is None:
                        _start_block("para", line_st, line_en)
                    else:
                        blk_end = line_en
            continue

        is_fence, next_fence = fence_toggle_fn(ln_no_eol, fence_char)
        if fence_char is not None:
            if include_fences:
                if blk_start is None:
                    _start_block("para", line_st, line_en, is_fence_blk=True)
                else:
                    blk_end = line_en
            fence_char = next_fence
            if fence_char is None and not include_fences:
                just_after_table = False
            continue
        if is_fence:
            if include_fences:
                if blk_start is not None and not blk_is_fence:
                    flush(reset_table=True)
                if blk_start is None:
                    _start_block("para", line_st, line_en, is_fence_blk=True)
                else:
                    blk_end = line_en
            else:
                flush(reset_table=True)
            fence_char = next_fence
            continue

        if not ln_s:
            flush()
            continue

        if ln_s.startswith("<!--"):
            end_c = ln_s.find("-->", 4)
            if end_c == -1:
                flush()
                in_comment = True
                continue
            if not ln_s[end_c + 3 :].strip():
                flush()
                continue

        if _ATX_HEADING_LINE_RE.match(ln_no_eol) or hr_re.match(ln_s):
            flush(reset_table=True)
            continue

        if ln_s.startswith("|"):
            flush()
            just_after_table = True
            continue

        if ln_s.startswith("![") or STRUCTURAL_PLACEHOLDER_RE.fullmatch(ln_s):
            flush(reset_table=True)
            continue

        if ln_s.startswith(">"):
            if cur_kind != "blockquote":
                flush(reset_table=True)
                _start_block("blockquote", line_st, line_en)
            else:
                blk_end = line_en
            continue

        if cur_kind == "blockquote":
            flush()

        if blk_start is None:
            _start_block("para", line_st, line_en)
        else:
            blk_end = line_en

    flush()
    return blocks


def normalize_ed_xrefs(text: str) -> str:
    """Normalize shorthand `ED Fig.` / `ED Table` to canonical `Extended Data ...`."""
    return ED_XREF_NORM_RE.sub(r"Extended Data \1", text)


def write_utf8_exact(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(text.encode("utf-8"))


class BatchRollbackError(RuntimeError):
    """Raised by `atomic_write_batch` when a write fails AND rollback of earlier writes also fails."""

    def __init__(self, original_error: Exception, rollback_errors: list[tuple[Path, Exception]]) -> None:
        self.original_error = original_error
        self.rollback_errors = rollback_errors
        failed_paths = ", ".join(str(p) for p, _ in rollback_errors)
        super().__init__(
            f"Batch write failed ({original_error}) and rollback failed for {len(rollback_errors)} file(s): {failed_paths}"
        )


def is_rel_path(path: Path, parent: Path) -> bool:
    """Return True if resolved `path` is equal to or inside resolved `parent`."""
    try:
        path.resolve().relative_to(parent.resolve())
        return True
    except ValueError:
        return False


def encode_json(data: dict) -> bytes:
    return (json.dumps(data, indent=2) + "\n").encode("utf-8")


def load_json(path: Path) -> dict:
    return json.loads(path.read_bytes().decode("utf-8"))


def save_json_atomic(
    path: Path,
    data: dict,
    preserve_mode: bool = True,
    mode: int | None = None,
) -> None:
    atomic_write_bytes(
        path,
        encode_json(data),
        preserve_mode=preserve_mode,
        mode=mode,
    )


def atomic_write_bytes(
    path: Path,
    data: bytes,
    preserve_mode: bool = True,
    mode: int | None = None,
) -> None:
    """Atomically write bytes to `path` via temp file + fsync + os.replace with explicit/preserved permissions."""
    path.parent.mkdir(parents=True, exist_ok=True)
    existed = path.exists()
    fd, tmp_name = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
    tmp_p = Path(tmp_name)
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        if mode is not None:
            if os.name != "nt":
                os.chmod(tmp_p, mode)
        elif existed and preserve_mode:
            shutil.copymode(path, tmp_p)
        elif os.name != "nt":
            os.chmod(tmp_p, 0o644)
        os.replace(tmp_p, path)
    except Exception:
        tmp_p.unlink(missing_ok=True)
        raise


def atomic_write_batch(writes: list[tuple[Path, bytes]], preserve_mode: bool = True) -> None:
    """Write multiple files atomically with full rollback; raises BatchRollbackError if rollback itself fails."""
    applied: list[tuple[Path, bytes | None]] = []
    try:
        for target, data in writes:
            prev = target.read_bytes() if target.exists() else None
            atomic_write_bytes(target, data, preserve_mode=preserve_mode)
            applied.append((target, prev))
    except Exception as orig_exc:
        rb_errors: list[tuple[Path, Exception]] = []
        for target, prev in reversed(applied):
            try:
                if prev is None:
                    target.unlink(missing_ok=True)
                else:
                    atomic_write_bytes(target, prev, preserve_mode=preserve_mode)
            except Exception as rb_exc:
                rb_errors.append((target, rb_exc))
        if rb_errors:
            raise BatchRollbackError(orig_exc, rb_errors) from orig_exc
        raise


@contextmanager
def file_lock(lock_path: Path, exclusive: bool = True) -> Iterator[None]:
    """Cross-platform (POSIX fcntl / Windows msvcrt) advisory file lock."""
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    with open(lock_path, "a+b") as lf:
        if os.name == "nt":
            lf.seek(0, os.SEEK_END)
            if lf.tell() == 0:
                lf.write(b"0")
                lf.flush()
            lf.seek(0)
            deadline = time.monotonic() + 30.0
            while True:
                try:
                    msvcrt.locking(lf.fileno(), msvcrt.LK_NBLCK, 1)
                    break
                except OSError:
                    if time.monotonic() >= deadline:
                        raise
                    time.sleep(0.02)
            try:
                yield
            finally:
                lf.seek(0)
                try:
                    msvcrt.locking(lf.fileno(), msvcrt.LK_UNLCK, 1)
                except OSError:
                    pass
        else:
            fcntl.flock(lf.fileno(), fcntl.LOCK_EX if exclusive else fcntl.LOCK_SH)
            try:
                yield
            finally:
                fcntl.flock(lf.fileno(), fcntl.LOCK_UN)


def yaml_frontmatter_end_line(lines: list[str]) -> int:
    """Return 0-based line index immediately AFTER leading YAML frontmatter, or 0 if none."""
    if not lines:
        return 0
    if not re.match(r"^---[ \t]*\r?$", lines[0].lstrip("\ufeff")):
        return 0
    for idx in range(1, len(lines)):
        if re.match(r"^(?:---|\.\.\.)[ \t]*\r?$", lines[idx]):
            return idx + 1
    return 0


def find_line_html_comment_spans(
    line_no_eol: str,
    in_comment: bool,
) -> tuple[list[tuple[int, int]], bool]:
    """
    Find `(start, end)` character spans of HTML comments on one line in a single left-to-right pass
    (respecting CommonMark inline code spans without letting unmatched backticks inside comments
    corrupt comment boundaries). Returns `(spans, new_in_comment)`.
    """
    if in_comment:
        end_i = line_no_eol.find("-->")
        if end_i == -1:
            return ([(0, len(line_no_eol))] if line_no_eol else []), True
        close_end = end_i + 3
        rest = line_no_eol[close_end:]
        if "<!--" not in rest:
            return [(0, close_end)], False
        rest_spans, cur = find_line_html_comment_spans(rest, False)
        return [(0, close_end)] + [(a + close_end, b + close_end) for a, b in rest_spans], cur

    if "<!--" not in line_no_eol:
        return [], False

    spans: list[tuple[int, int]] = []
    i = 0
    n = len(line_no_eol)
    no_close_lens: set[int] = set()

    while i < n:
        if line_no_eol.startswith("<!--", i):
            end_i = line_no_eol.find("-->", i + 4)
            if end_i == -1:
                spans.append((i, n))
                return spans, True
            spans.append((i, end_i + 3))
            i = end_i + 3
            continue

        if line_no_eol[i] == "`":
            bs = 0
            b = i - 1
            while b >= 0 and line_no_eol[b] == "\\":
                bs += 1
                b -= 1
            escaped = (bs % 2 == 1)
            j = i
            while j < n and line_no_eol[j] == "`":
                j += 1
            rlen = j - i
            if escaped and rlen == 1:
                i = j
                continue
            eff_rlen = (rlen - 1) if escaped else rlen
            if eff_rlen not in no_close_lens:
                k = j
                closed = -1
                while k < n:
                    if line_no_eol[k] == "`":
                        k2 = k
                        while k2 < n and line_no_eol[k2] == "`":
                            k2 += 1
                        if (k2 - k) == eff_rlen:
                            closed = k2
                            break
                        k = k2
                    else:
                        k += 1
                if closed != -1:
                    i = closed
                    continue
                no_close_lens.add(eff_rlen)
            i = j
            continue

        i += 1

    return spans, False


def _strip_line_html_comments(
    line_no_eol: str,
    in_comment: bool,
) -> tuple[str, bool]:
    """Strip HTML comment segments on one line using `find_line_html_comment_spans`."""
    spans, new_in_comment = find_line_html_comment_spans(line_no_eol, in_comment)
    if not spans:
        return line_no_eol, new_in_comment
    out: list[str] = []
    pos = 0
    for a, b in spans:
        if a > pos:
            out.append(line_no_eol[pos:a])
        pos = b
    if pos < len(line_no_eol):
        out.append(line_no_eol[pos:])
    joined = "".join(out)
    if in_comment or line_no_eol.lstrip(" \t").startswith("<!--"):
        joined = joined.lstrip(" \t")
    return joined, new_in_comment


def is_only_html_comments(text: str) -> bool:
    """Return True if `text` contains only whitespace and closed HTML comments (never matching prose between two comments)."""
    in_comment = False
    for raw in text.splitlines():
        clean, in_comment = _strip_line_html_comments(raw, in_comment)
        if clean.strip():
            return False
    return not in_comment


def iter_markdown_lines(
    lines: list[str],
    fence_toggle_fn: Callable[[str, str | None], tuple[bool, str | None]],
    skip_yaml: bool = True,
) -> Iterator[tuple[int, str, str]]:
    """
    Yield `(idx, raw_line, clean_line_no_eol_no_bom)` for every Markdown line outside
    YAML frontmatter, fenced code blocks, and HTML comments.
    """
    start_idx = yaml_frontmatter_end_line(lines) if skip_yaml else 0
    fence_char: str | None = None
    in_comment = False
    for idx in range(start_idx, len(lines)):
        raw = lines[idx]
        s = raw.rstrip("\r\n")
        if idx == 0:
            s = s.lstrip("\ufeff")
        if in_comment:
            s, in_comment = _strip_line_html_comments(s, True)
            if not s.strip():
                continue
            # A comment-closing line (`--> ...`) has already stripped any trailing comments
            # and cannot start a CommonMark fenced code block.
            yield idx, raw, s
            continue
        toggled, fence_char = fence_toggle_fn(s, fence_char)
        if toggled or fence_char is not None:
            continue
        if "<!--" in s:
            s, in_comment = _strip_line_html_comments(s, False)
            if not s.strip():
                continue
        yield idx, raw, s
