#!/usr/bin/env python3
"""
Shared stdlib-only utilities for `paper-architect` workflow scripts.

Kept separate from `audit_numbers.py` and `check_integrity.py` so those two
verification scripts remain cleanly portable as a pair into `paper-polish/scripts/`.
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


def read_utf8_exact(path: Path) -> str:
    return path.read_bytes().decode("utf-8")


def write_utf8_exact(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(text.encode("utf-8"))


def load_json(path: Path) -> dict:
    return json.loads(path.read_bytes().decode("utf-8"))


def save_json_atomic(path: Path, data: dict) -> None:
    atomic_write_bytes(path, (json.dumps(data, indent=2) + "\n").encode("utf-8"))


def atomic_write_bytes(path: Path, data: bytes, preserve_mode: bool = True) -> None:
    """Atomically write bytes to `path` via temp file + fsync + os.replace with sane permissions."""
    path.parent.mkdir(parents=True, exist_ok=True)
    existed = path.exists()
    fd, tmp_name = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
    tmp_p = Path(tmp_name)
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        if existed and preserve_mode:
            shutil.copymode(path, tmp_p)
        elif os.name != "nt":
            os.chmod(tmp_p, 0o644)
        os.replace(tmp_p, path)
    except Exception:
        tmp_p.unlink(missing_ok=True)
        raise


def atomic_write_batch(writes: list[tuple[Path, bytes]], preserve_mode: bool = True) -> None:
    """Write multiple files atomically with full rollback (restoring bytes or unlinking newly created files)."""
    applied: list[tuple[Path, bytes | None]] = []
    try:
        for target, data in writes:
            prev = target.read_bytes() if target.exists() else None
            atomic_write_bytes(target, data, preserve_mode=preserve_mode)
            applied.append((target, prev))
    except Exception:
        for target, prev in reversed(applied):
            try:
                if prev is None:
                    target.unlink(missing_ok=True)
                else:
                    atomic_write_bytes(target, prev, preserve_mode=preserve_mode)
            except Exception:
                pass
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


def _strip_line_html_comments(
    line_no_eol: str,
    in_comment: bool,
    mask_inline_code_fn: Callable[[str], str],
) -> tuple[str, bool]:
    """Strip HTML comment segments on one line (respecting inline code spans); returns `(remaining_text, new_in_comment)`."""
    if in_comment:
        end_i = line_no_eol.find("-->")
        if end_i == -1:
            return "", True
        rest = line_no_eol[end_i + 3 :]
        if "<!--" not in rest:
            return rest.lstrip(" \t"), False
        rem, cur = _strip_line_html_comments(rest, False, mask_inline_code_fn)
        return rem.lstrip(" \t"), cur

    if "<!--" not in line_no_eol:
        return line_no_eol, False
    masked = mask_inline_code_fn(line_no_eol)
    out: list[str] = []
    pos = 0
    n = len(line_no_eol)
    while pos < n:
        st_i = masked.find("<!--", pos)
        if st_i == -1:
            out.append(line_no_eol[pos:])
            break
        out.append(line_no_eol[pos:st_i])
        # Scan raw line for `-->` so unmatched backticks inside comments cannot hide `-->`
        end_i = line_no_eol.find("-->", st_i + 4)
        if end_i == -1:
            return "".join(out), True
        pos = end_i + 3
    joined = "".join(out)
    # If a leading comment preceded a heading (`<!-- anchor --> ## Results`), trim leading spaces left by stripping
    if masked.lstrip(" \t").startswith("<!--"):
        joined = joined.lstrip(" \t")
    return joined, False


def iter_markdown_lines(
    lines: list[str],
    mask_inline_code_fn: Callable[[str], str],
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
            s, in_comment = _strip_line_html_comments(s, True, mask_inline_code_fn)
            if not s.strip():
                continue
        toggled, fence_char = fence_toggle_fn(s, fence_char)
        if toggled or fence_char is not None:
            continue
        if "<!--" in s:
            s, in_comment = _strip_line_html_comments(s, False, mask_inline_code_fn)
            if not s.strip():
                continue
        yield idx, raw, s
