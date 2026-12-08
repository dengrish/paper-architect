#!/usr/bin/env python3
"""
Coordinator-owned atomic structural mutations on `<run_dir>/manifest.json`
for `paper-architect` (invoked at Gate 2 after user approves MASTER_BLUEPRINT.md).

Subcommands:
  - `reorder`: reorder a subset of sections belonging to one source in `manifest.json`.
  - `add-section`: create a brand-new section file under `<run_dir>/sections/` and
    insert it into `manifest.json` (e.g., a new `Supplementary Note`).
  - `add-source`: register a brand-new companion file (e.g., creating a new
    `SUPPLEMENTARY.md` when none existed at Phase 0), creating an empty baseline
    sentinel so `audit_numbers.py` and `assemble_manuscript.py --apply-staged` work seamlessly.
  - `set-editable`: toggle `editable` (`true`/`false`) by `--id` (repeatable) and/or `--role`
    (e.g. `backmatter`, `legend_ed`, `figure_legends_ed`) with atomic write and validation.
  - `revert-section`: safely restore one section to its Phase-0 baseline bytes.
  - `merge-sections`: atomically merge one or more editable prose sections into a target
    section (`--into`), preserving baseline snapshots, updating legend ownership / stats /
    passport / manuscript_map, and guarding or repointing Transfer Ledger references.
  - `split-section`: atomically split an editable prose section into two sequential sections
    by paragraph count (`--after-paragraph`) or regex (`--at-pattern`), keeping fenced code
    and tables intact, reassigning legend ownership, and refreshing manifest / passport / map.

All mutations use `fcntl.flock` + atomic `os.replace()`.
"""
from __future__ import annotations

import argparse
from contextlib import nullcontext
import re
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import _pa_shared as ps
import check_integrity as ci
import split_manuscript as sm


def _manifest_lock(run_dir: Path):
    return ps.file_lock(run_dir / ".manifest.lock", exclusive=True)


def _load_manifest(run_dir: Path) -> dict:
    p = run_dir / "manifest.json"
    if not p.is_file():
        raise FileNotFoundError(f"manifest.json not found in {run_dir}")
    return ps.load_json(p)


def _load_manifest_or_err(run_dir: Path) -> dict | None:
    try:
        return _load_manifest(run_dir)
    except FileNotFoundError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return None


def _require_architecture_mode(manifest: dict, subcmd: str) -> bool:
    """Reject section-mutation subcommands when manifest run_mode is not 'architecture'."""
    run_mode = manifest.get("run_mode", "architecture")
    if run_mode != "architecture":
        print(
            f"ERROR: `manifest_ops.py {subcmd}` is only supported in 'architecture' mode "
            f"(current run_mode='{run_mode}'; section-level manifest mutations are disabled outside 'architecture' mode).",
            file=sys.stderr,
        )
        return False
    return True


def _existing_section_files(run_dir: Path, secs: list[dict]) -> set[str]:
    existing = {Path(s["file"]).name for s in secs}
    sec_dir = run_dir / "sections"
    if sec_dir.is_dir():
        existing |= {p.name for p in sec_dir.iterdir() if p.is_file()}
    return existing


def _unique_sec_fname(base_fname: str, existing_files: set[str]) -> str:
    fname = base_fname
    n = 2
    while fname in existing_files:
        fname = f"{Path(base_fname).stem}_{n:02d}.md"
        n += 1
    return fname


def _prepare_manifest_writes(run_dir: Path, manifest: dict) -> list[tuple[Path, bytes]]:
    """Refresh figure_pairing/unassigned_legends and return atomic write pairs for manifest.json (+ manuscript_map.md)."""
    pairing, unassigned = sm.build_figure_pairing(
        manifest.get("sections", []),
        manifest.get("figure_spec_slices", {}),
    )
    manifest["figure_pairing"] = pairing
    manifest["unassigned_legends"] = unassigned

    writes: list[tuple[Path, bytes]] = [
        (run_dir / "manifest.json", ps.encode_json(manifest)),
    ]
    ctx_dir = run_dir / "context"
    if ctx_dir.is_dir():
        writes.append((ctx_dir / "manuscript_map.md", sm.render_manuscript_map(manifest).encode("utf-8")))
    return writes


def _save_manifest(run_dir: Path, manifest: dict) -> None:
    ps.atomic_write_batch(_prepare_manifest_writes(run_dir, manifest))


def cmd_reorder(run_dir: Path, source_id: str, ordered_ids: list[str]) -> int:
    if not ordered_ids:
        print("ERROR: --ids must specify at least one section ID.", file=sys.stderr)
        return 1
    with _manifest_lock(run_dir):
        manifest = _load_manifest_or_err(run_dir)
        if manifest is None or not _require_architecture_mode(manifest, "reorder"):
            return 1
        secs = manifest["sections"]
        if len(ordered_ids) != len(set(ordered_ids)):
            print("ERROR: duplicate section IDs in --ids.", file=sys.stderr)
            return 1

        id_to_idx = {s["id"]: i for i, s in enumerate(secs)}
        positions: list[int] = []
        for sid in ordered_ids:
            if sid not in id_to_idx:
                print(f"ERROR: unknown section ID '{sid}'.", file=sys.stderr)
                return 1
            idx = id_to_idx[sid]
            if secs[idx]["source_id"] != source_id:
                print(
                    f"ERROR: section '{sid}' belongs to source '{secs[idx]['source_id']}', not '{source_id}'.",
                    file=sys.stderr,
                )
                return 1
            positions.append(idx)

        sorted_positions = sorted(positions)
        moved_records = [secs[id_to_idx[sid]] for sid in ordered_ids]
        for pos, rec in zip(sorted_positions, moved_records):
            secs[pos] = rec

        manifest["sections"] = secs
        _save_manifest(run_dir, manifest)
        print(f"REORDERED [{source_id}]: {', '.join(ordered_ids)}")
        return 0


VALID_ROLES = frozenset({
    "frontmatter", "abstract", "intro", "results", "results_header",
    "discussion", "methods", "methods_header",
    "figure_legends_main", "figure_legends_ed",
    "tables", "tables_header", "tables_ed", "tables_ed_header",
    "backmatter", "references",
    "supplement", "supplement_preamble", "supplement_header",
    "archive", "archive_preamble", "other",
})

ROLE_ALIASES: dict[str, str] = {
    "legend_ed": "figure_legends_ed",
    "legend_main": "figure_legends_main",
    "legends_ed": "figure_legends_ed",
    "legends_main": "figure_legends_main",
}

PROSE_BODY_ROLES = frozenset({
    "results", "methods", "discussion", "intro",
    "supplement", "archive", "other",
})

_OWNERSHIP_LIST_KEYS = (
    "owned_legend_sections",
    "readonly_legend_sections",
    "readonly_table_sections",
    "figure_spec_slices",
)

_ATX_HEADING_LINE_RE = re.compile(r"^([ \t]{0,3})(#{1,6})([ \t]+)(.+?)$")

_ROLE_FILE_PREFIX: dict[str, str] = {
    "intro": "02",
    "results": "03",
    "discussion": "04",
    "methods": "05",
    "supplement": "08",
    "archive": "10",
    "other": "06",
}


def _default_heading_level(role: str) -> int:
    return 3 if role in ("results", "methods", "supplement") else 2


def _replace_leading_heading(text: str, new_heading: str, default_level: int, eol: str) -> str:
    """Replace the leading ATX Markdown heading text while preserving its heading prefix (`## ` / `### `)."""
    has_bom = text.startswith("\ufeff")
    body = text[1:] if has_bom else text
    raw_lines = body.splitlines(keepends=True)
    first_idx = 0
    while first_idx < len(raw_lines) and not raw_lines[first_idx].strip():
        first_idx += 1
    if first_idx < len(raw_lines):
        ln = raw_lines[first_idx]
        m_h = _ATX_HEADING_LINE_RE.match(ln.rstrip("\r\n"))
        if m_h:
            line_eol = "\r\n" if ln.endswith("\r\n") else ("\n" if ln.endswith("\n") else "")
            raw_lines[first_idx] = f"{m_h.group(1)}{m_h.group(2)}{m_h.group(3)}{new_heading}{line_eol}"
            res = "".join(raw_lines)
            return ("\ufeff" + res) if has_bom else res
    prefix = "#" * default_level
    trimmed = body.lstrip("\r\n")
    res = f"{prefix} {new_heading}{eol}{eol}{trimmed}" if trimmed else f"{prefix} {new_heading}{eol}"
    return ("\ufeff" + res) if has_bom else res


def _strip_leading_heading(text: str) -> str:
    """Strip an optional leading Markdown heading line (`^#{1,6}\\s+.*$`) and immediate blank lines."""
    body = text.lstrip("\ufeff")
    raw_lines = body.splitlines(keepends=True)
    idx = 0
    while idx < len(raw_lines) and not raw_lines[idx].strip():
        idx += 1
    if idx < len(raw_lines) and _ATX_HEADING_LINE_RE.match(raw_lines[idx].rstrip("\r\n")):
        idx += 1
        while idx < len(raw_lines) and not raw_lines[idx].strip():
            idx += 1
    return "".join(raw_lines[idx:]).strip("\r\n")


def _split_heading_and_blocks(
    text: str,
) -> tuple[bool, str, str, str | None, int | None, list[str]]:
    """
    Separate optional UTF-8 BOM, leading ATX heading line (if present before body content),
    and blank-line-delimited body blocks while keeping fenced code blocks, Markdown tables,
    and multi-line HTML comments intact.
    """
    has_bom = text.startswith("\ufeff")
    body = text[1:] if has_bom else text
    eol = ps.detect_eol(body)
    raw_lines = body.splitlines(keepends=True)

    first_idx = 0
    while first_idx < len(raw_lines) and not raw_lines[first_idx].strip():
        first_idx += 1

    pre_heading = ""
    leading_heading_line: str | None = None
    leading_heading_level: int | None = None
    body_start = 0

    if first_idx < len(raw_lines):
        m_h = _ATX_HEADING_LINE_RE.match(raw_lines[first_idx].rstrip("\r\n"))
        if m_h:
            pre_heading = "".join(raw_lines[:first_idx])
            leading_heading_line = raw_lines[first_idx]
            leading_heading_level = len(m_h.group(2))
            body_start = first_idx + 1

    fence_char: str | None = None
    in_comment = False
    blocks: list[str] = []
    cur_lines: list[str] = []

    for ln in raw_lines[body_start:]:
        s = ln.rstrip("\r\n")
        if fence_char is not None:
            cur_lines.append(ln)
            _, fence_char = ci._fence_toggle(s, fence_char)
            continue
        if in_comment:
            cur_lines.append(ln)
            if "-->" in s:
                _, in_comment = ps._strip_line_html_comments(s, True)
            continue
        toggled, new_fence = ci._fence_toggle(s, None)
        if toggled:
            fence_char = new_fence
            cur_lines.append(ln)
            continue
        if not s.strip():
            if cur_lines:
                blocks.append("".join(cur_lines).rstrip("\r\n"))
                cur_lines = []
            continue
        if "<!--" in s:
            _, in_comment = ps._strip_line_html_comments(s, False)
        cur_lines.append(ln)

    if cur_lines:
        blocks.append("".join(cur_lines).rstrip("\r\n"))

    # Fold standalone trailing/interstitial non-content blocks (horizontal rules `---`, standalone
    # HTML comments `<!-- ... -->`) onto their adjacent content block so they never form bogus 0-word splits.
    def _is_non_content_blk(b: str) -> bool:
        s_b = b.strip()
        return not s_b or bool(ci._HR_RE.match(s_b)) or ps.is_only_html_comments(s_b)

    folded: list[str] = []
    pending_prefix: list[str] = []
    for blk in blocks:
        if _is_non_content_blk(blk):
            if folded:
                folded[-1] = folded[-1] + eol + eol + blk
            else:
                pending_prefix.append(blk)
        else:
            if pending_prefix:
                blk = (eol + eol).join([*pending_prefix, blk])
                pending_prefix = []
            folded.append(blk)
    if pending_prefix:
        folded.extend(pending_prefix)
    blocks = [b for b in folded if not _is_non_content_blk(b)] if any(not _is_non_content_blk(b) for b in folded) else []

    # Bind adjacent indivisible display pairs BEFORE paragraph indexing:
    #   (a) inline image / structural placeholder (`![Fig K]` / `{{compfig:...}}`) + following inline caption (`**Fig K | ...**`),
    #   (b) Markdown pipe table + immediately following table footnote (`*... Abbreviations: ...*` / `Note: ...`).
    def _strip_leading_comments(b: str) -> str:
        ic = False
        kept_l: list[str] = []
        for rln in b.splitlines():
            cln, ic = ps._strip_line_html_comments(rln, ic)
            if cln.strip():
                kept_l.append(cln.strip())
        return "\n".join(kept_l)

    def _is_img_or_macro(b: str) -> bool:
        s_b = _strip_leading_comments(b)
        return s_b.startswith("![") or bool(ps.STRUCTURAL_PLACEHOLDER_RE.fullmatch(s_b))

    def _is_inline_caption(b: str) -> bool:
        s_b = _strip_leading_comments(b)
        return bool(ps.INLINE_CAPTION_LINE_RE.match(s_b))

    def _is_pipe_table_blk(b: str) -> bool:
        s_b = _strip_leading_comments(b)
        return s_b.startswith("|")

    bound: list[str] = []
    bi = 0
    while bi < len(blocks):
        cur = blocks[bi]
        if bi + 1 < len(blocks):
            nxt = blocks[bi + 1]
            if _is_img_or_macro(cur) and _is_inline_caption(nxt):
                bound.append(cur + eol + eol + nxt)
                bi += 2
                continue
            if _is_pipe_table_blk(cur) and ps.is_table_footnote_para(_strip_leading_comments(nxt)):
                merged_tbl = cur + eol + eol + nxt
                bi += 2
                while bi < len(blocks) and ps.is_table_footnote_para(_strip_leading_comments(blocks[bi])):
                    merged_tbl = merged_tbl + eol + eol + blocks[bi]
                    bi += 1
                bound.append(merged_tbl)
                continue
        bound.append(cur)
        bi += 1

    # Attach inline figure/caption display units (`![Fig K]` + `**Fig K | ...**`, standalone images/captions/macros)
    # onto the preceding paragraph block (or following paragraph if leading) so `--after-paragraph N` aligns with
    # prose paragraph numbering (`split_manuscript.py` & `transfer_ledger.py`) and NEVER splits a figure from its caption.
    def _is_display_unit(b: str) -> bool:
        return ps.is_inline_display_block(_strip_leading_comments(b))

    if any(not _is_display_unit(b) for b in bound):
        attached: list[str] = []
        leading_disp: list[str] = []
        for blk in bound:
            if _is_display_unit(blk):
                if attached:
                    attached[-1] = attached[-1] + eol + eol + blk
                else:
                    leading_disp.append(blk)
            else:
                if leading_disp:
                    blk = (eol + eol).join([*leading_disp, blk])
                    leading_disp = []
                attached.append(blk)
        if leading_disp:
            attached.extend(leading_disp)
        blocks = attached
    else:
        blocks = bound

    return has_bom, eol, pre_heading, leading_heading_line, leading_heading_level, blocks


def _refresh_layout_flags(manifest: dict) -> None:
    flags = manifest.get("layout_flags")
    if not isinstance(flags, dict):
        return
    secs = manifest.get("sections", [])
    flags["has_unheaded_intro"] = any(s.get("has_unheaded_intro") for s in secs)
    flags["has_separate_discussion"] = any(s.get("role") == "discussion" for s in secs)
    flags["combined_results_discussion"] = any(s.get("combined_results_discussion") for s in secs)
    flags["has_template_tokens"] = any(
        (s.get("metrics") or {}).get("template_tokens", 0) > 0 for s in secs
    )


def _invalidate_passport_sections(run_dir: Path, sec_ids: set[str]) -> None:
    """Remove absorbed or invalidated section IDs from passport.json checkpoints if present."""
    if not sec_ids or not (run_dir / "passport.json").is_file():
        return
    import passport as pp
    with pp._passport_lock(run_dir, exclusive=True):
        pdata = pp.load_passport(run_dir)
        changed = False
        comp = pdata.get("completed_sections")
        if isinstance(comp, dict):
            for sid in sec_ids:
                if sid in comp:
                    comp.pop(sid, None)
                    changed = True
        if changed:
            pp.save_passport(run_dir, pdata)


def cmd_add_section(
    run_dir: Path,
    source_id: str,
    sec_id: str,
    role: str,
    heading: str,
    after_id: str | None,
    content: str,
    supp_kind: str | None,
    supp_label: str | None,
) -> int:
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}", sec_id) or ".." in sec_id:
        print(
            f"ERROR: invalid section ID '{sec_id}'; must match [A-Za-z0-9][A-Za-z0-9_.-]{{0,63}} without '..'.",
            file=sys.stderr,
        )
        return 1
    if role not in VALID_ROLES:
        print(
            f"ERROR: invalid --role '{role}'; expected one of: {', '.join(sorted(VALID_ROLES))}.",
            file=sys.stderr,
        )
        return 1
    with _manifest_lock(run_dir):
        manifest = _load_manifest_or_err(run_dir)
        if manifest is None or not _require_architecture_mode(manifest, "add-section"):
            return 1
        src_by_id = {s["id"]: s for s in manifest["sources"]}
        if source_id not in src_by_id:
            print(f"ERROR: unknown source_id '{source_id}'.", file=sys.stderr)
            return 1
        src_kind = src_by_id[source_id].get("kind")
        if src_kind == "archive" and role not in ("archive", "archive_preamble"):
            print(
                f"ERROR: archive source '{source_id}' requires --role archive or archive_preamble, not '{role}'.",
                file=sys.stderr,
            )
            return 1
        if src_kind != "archive" and role in ("archive", "archive_preamble"):
            print(
                f"ERROR: --role '{role}' is only allowed on an archive source (kind='archive'), not '{src_kind}'.",
                file=sys.stderr,
            )
            return 1
        secs = manifest["sections"]
        if any(s["id"] == sec_id for s in secs):
            print(f"ERROR: section ID '{sec_id}' already exists.", file=sys.stderr)
            return 1

        if after_id:
            idx = next((i for i, s in enumerate(secs) if s["id"] == after_id), None)
            if idx is None:
                print(f"ERROR: --after section '{after_id}' not found.", file=sys.stderr)
                return 1
            if secs[idx]["source_id"] != source_id:
                print(f"ERROR: --after section '{after_id}' belongs to a different source.", file=sys.stderr)
                return 1
            insert_idx = idx + 1
        else:
            # Insert after last section of source_id (or at end)
            last_idx = max((i for i, s in enumerate(secs) if s["source_id"] == source_id), default=len(secs) - 1)
            insert_idx = last_idx + 1

        existing_files = _existing_section_files(run_dir, secs)
        if role == "supplement":
            prefix_num = "08"
        elif role in ("archive", "archive_preamble"):
            prefix_num = "10"
        else:
            prefix_num = "06"
        base_fname = f"{prefix_num}_{sec_id}_{sm.slugify(heading, 28)}.md"
        fname = _unique_sec_fname(base_fname, existing_files)

        sec_path = run_dir / "sections" / fname
        body = content if content.endswith("\n") else (content + "\n")

        rec = {
            "id": sec_id,
            "source_id": source_id,
            "file": f"sections/{fname}",
            "role": role,
            "heading": heading,
            "start_line": 0,
            "end_line": 0,
            "editable": True,
            "is_new": True,
            "metrics": sm.section_metrics(body, role),
            "preview": sm.first_prose_preview(body),
        }
        if role == "backmatter":
            rec["lock_mode"] = "backmatter_lock"
        if supp_kind:
            rec["supp_kind"] = supp_kind
        if supp_label:
            rec["supp_label"] = supp_label

        secs.insert(insert_idx, rec)
        manifest["sections"] = secs
        _refresh_layout_flags(manifest)
        ps.atomic_write_batch([
            (sec_path, body.encode("utf-8")),
            *_prepare_manifest_writes(run_dir, manifest),
        ])
        print(f"ADDED SECTION [{source_id}]: {sec_id} -> sections/{fname}")
        return 0


def cmd_add_source(run_dir: Path, kind: str, target_path: Path, title: str | None) -> int:
    with _manifest_lock(run_dir):
        manifest = _load_manifest_or_err(run_dir)
        if manifest is None or not _require_architecture_mode(manifest, "add-source"):
            return 1
        resolved = target_path.resolve()
        if any(Path(s["original_path"]).resolve() == resolved for s in manifest["sources"]):
            print(f"ERROR: source already registered for path: {resolved}", file=sys.stderr)
            return 1
        if resolved.exists():
            print(
                f"ERROR: target path already exists on disk: {resolved}. "
                f"Pass existing companion files to split_manuscript.py (--supp / --refs / --archive) instead of add-source.",
                file=sys.stderr,
            )
            return 1

        existing_ids = {s["id"] for s in manifest["sources"]}
        bname = resolved.name
        if kind == "references":
            if "refs" in existing_ids:
                print("ERROR: a references source ('refs') is already registered.", file=sys.stderr)
                return 1
            src_id = "refs"
            base_file = f"baseline/99_{bname}"
            asm_file = f"assembled/99_{bname}"
            init_sec_id = "references_ext"
            init_fname = "09_references_ext.md"
            init_role = "references"
            init_heading = bname
            init_body = f"# {title or 'References'}\n\n"
        elif kind == "archive":
            if "archive" not in existing_ids:
                src_id = "archive"
                base_file = f"baseline/98_{bname}"
                asm_file = f"assembled/98_{bname}"
            else:
                next_a = 2
                while f"archive_{next_a:02d}" in existing_ids:
                    next_a += 1
                src_id = f"archive_{next_a:02d}"
                base_file = f"baseline/98_{next_a:02d}_{bname}"
                asm_file = f"assembled/98_{next_a:02d}_{bname}"
            init_sec_id = f"{src_id}_00_preamble"
            init_fname = f"10_{src_id}_00_preamble.md"
            init_role = "archive_preamble"
            init_heading = f"{bname} (cut/reserved archive)"
            arch_title = title or "Cut & Reserved Findings Archive"
            init_body = (
                f"# {arch_title}\n\n"
                "> Non-submitted archive of Gate-2-approved findings cut or held back for revisions.\n"
                "> Each entry preserves verbatim prose, numbers, citations, and original location for easy restoration.\n\n"
            )
        else:
            next_idx = 1
            while f"supp_{next_idx:02d}" in existing_ids:
                next_idx += 1
            src_id = f"supp_{next_idx:02d}"
            base_file = f"baseline/{next_idx:02d}_{bname}"
            asm_file = f"assembled/{next_idx:02d}_{bname}"
            init_sec_id = f"{src_id}_00_preamble"
            init_fname = f"08_{src_id}_00_preamble.md"
            init_role = "supplement_preamble"
            init_heading = f"{bname} (preamble/TOC)"
            init_body = f"# {title or 'Supplementary Information'}\n\n"

        manifest["sources"].append({
            "id": src_id,
            "kind": kind,
            "original_path": str(resolved),
            "basename": bname,
            "baseline_file": base_file,
            "assembled_file": asm_file,
            "baseline_sha256": None,
            "is_new": True,
        })

        # Create initial section file (guarding against section-ID collision)
        existing_sec_ids = {s["id"] for s in manifest["sections"]}
        if init_sec_id in existing_sec_ids:
            n_col = 2
            while f"{init_sec_id}_{n_col:02d}" in existing_sec_ids:
                n_col += 1
            init_sec_id = f"{init_sec_id}_{n_col:02d}"
        existing_files = _existing_section_files(run_dir, manifest["sections"])
        fname = _unique_sec_fname(init_fname, existing_files)
        manifest["sections"].append({
            "id": init_sec_id,
            "source_id": src_id,
            "file": f"sections/{fname}",
            "role": init_role,
            "heading": init_heading,
            "start_line": 0,
            "end_line": 0,
            "editable": True,
            "is_new": True,
            "metrics": sm.section_metrics(init_body, init_role),
            "preview": sm.first_prose_preview(init_body),
        })

        # Write empty baseline sentinel + initial section + manifest atomically so partial failure leaves no orphans
        ps.atomic_write_batch([
            (run_dir / base_file, b""),
            (run_dir / "sections" / fname, init_body.encode("utf-8")),
            *_prepare_manifest_writes(run_dir, manifest),
        ])
        print(f"ADDED SOURCE [{src_id}]: {resolved} (is_new=True, initial_section={init_sec_id})")
        return 0


def cmd_set_editable(
    run_dir: Path,
    editable: bool,
    sec_ids: list[str],
    roles: list[str],
    lock_mode: str | None = None,
) -> int:
    """Atomically toggle `editable` (`True`/`False`) on sections matched by `--id` and/or `--role`."""
    if not sec_ids and not roles:
        print("ERROR: set-editable requires at least one --id or --role.", file=sys.stderr)
        return 1

    canon_roles: set[str] = set()
    for raw_r in roles:
        r_clean = raw_r.strip()
        resolved_r = ROLE_ALIASES.get(r_clean, r_clean)
        if resolved_r not in VALID_ROLES:
            valid_list = ", ".join(sorted(VALID_ROLES | set(ROLE_ALIASES)))
            print(
                f"ERROR: invalid --role '{raw_r}'; expected one of: {valid_list}.",
                file=sys.stderr,
            )
            return 1
        canon_roles.add(resolved_r)

    req_ids: list[str] = []
    seen_req: set[str] = set()
    for raw_id in sec_ids:
        sid = raw_id.strip()
        if not sid:
            print("ERROR: --id must be non-empty.", file=sys.stderr)
            return 1
        if sid not in seen_req:
            seen_req.add(sid)
            req_ids.append(sid)

    with _manifest_lock(run_dir):
        manifest = _load_manifest_or_err(run_dir)
        if manifest is None or not _require_architecture_mode(manifest, "set-editable"):
            return 1
        secs = manifest.get("sections", [])
        by_id = {s["id"]: s for s in secs}
        missing_ids = [sid for sid in req_ids if sid not in by_id]
        if missing_ids:
            print(f"ERROR: unknown section ID(s): {', '.join(missing_ids)}.", file=sys.stderr)
            return 1

        matched = [sec for sec in secs if sec["id"] in seen_req or sec.get("role") in canon_roles]

        if not matched:
            role_desc = ", ".join(sorted(canon_roles))
            print(f"ERROR: no sections matched --role ({role_desc}).", file=sys.stderr)
            return 1

        for sec in matched:
            sec["editable"] = editable
            if lock_mode is not None:
                lm = lock_mode.strip()
                if lm.lower() in ("", "none"):
                    sec.pop("lock_mode", None)
                else:
                    sec["lock_mode"] = lm
            elif sec.get("role") == "backmatter":
                sec["lock_mode"] = "backmatter_lock" if editable else "locked"

        manifest["sections"] = secs
        _save_manifest(run_dir, manifest)
        val_str = "true" if editable else "false"
        id_list = ", ".join(s["id"] for s in matched)
        print(f"SET EDITABLE [{val_str}]: {len(matched)} section(s) updated ({id_list})")
        return 0


def cmd_revert_section(run_dir: Path, sec_id: str, force: bool = False) -> int:
    """
    Safely restore one section file to its immutable Phase-0 `baseline_sections/` bytes.
    Guards against silently destroying approved incoming transfers (`transfer_ledger.json`).
    """
    with _manifest_lock(run_dir):
        manifest = _load_manifest_or_err(run_dir)
        if manifest is None or not _require_architecture_mode(manifest, "revert-section"):
            return 1
        sec = next((s for s in manifest.get("sections", []) if s["id"] == sec_id), None)
        if sec is None:
            print(f"ERROR: unknown section ID '{sec_id}'.", file=sys.stderr)
            return 1
        bsec_rel = sec.get("baseline_section_file")
        if sec.get("is_new") or not bsec_rel:
            print(
                f"ERROR: section '{sec_id}' has no Phase-0 baseline snapshot (new section); cannot revert.",
                file=sys.stderr,
            )
            return 1
        bsec_path = run_dir / bsec_rel
        if not bsec_path.is_file():
            print(f"ERROR: baseline section snapshot missing: {bsec_path}", file=sys.stderr)
            return 1

        merged_from = list(sec.get("merged_from") or [])
        if merged_from and not force:
            print(
                f"ABORT: section '{sec_id}' absorbed merged section(s) ({', '.join(merged_from)}). "
                f"Reverting to its single pre-merge baseline snapshot would silently delete those absorbed sections. "
                f"Restore from backup/re-split instead, or pass --force only if you intend to discard absorbed content.",
                file=sys.stderr,
            )
            return 1
        split_children = [s["id"] for s in manifest.get("sections", []) if s.get("split_from") == sec_id]
        if split_children and not force:
            print(
                f"ABORT: section '{sec_id}' was split into sibling section(s) ({', '.join(split_children)}). "
                f"Reverting '{sec_id}' to its full pre-split baseline while those sibling(s) remain in manifest.json "
                f"would silently duplicate prose. Remove or merge the split sibling(s) first, or pass --force.",
                file=sys.stderr,
            )
            return 1

        # Guard against breaking approved Transfer Ledger transfers under a single exclusive lock (no TOCTOU window)
        incoming: list[dict] = []
        outgoing: list[dict] = []
        ledger_p = run_dir / "transfer_ledger.json"

        def _do_revert_and_clear(ledger: dict | None = None) -> None:
            raw_bytes = bsec_path.read_bytes()
            sec_path = run_dir / sec["file"]
            text = raw_bytes.decode("utf-8")
            sec["metrics"] = sm.section_metrics(text, sec["role"])
            sec["preview"] = sm.first_prose_preview(text)
            if merged_from:
                sec.pop("merged_from", None)
                sec.pop("merged_from_files", None)
                if "baseline_heading" in sec:
                    sec["heading"] = sec.pop("baseline_heading")
                else:
                    restored_h = sm._extract_first_heading(text)
                    if restored_h:
                        sec["heading"] = restored_h
                if sec.get("combined_results_discussion") and not re.search(
                    r"results\s+(?:and|&)\s+discussion", sec.get("heading", ""), re.IGNORECASE
                ):
                    sec.pop("combined_results_discussion", None)
            _refresh_layout_flags(manifest)
            batch: list[tuple[Path, bytes]] = [(sec_path, raw_bytes)]
            if ledger is not None and (incoming or outgoing):
                led_changed = False
                for t in ledger.get("transfers", []):
                    if t.get("status") not in ("approved", "verified"):
                        continue
                    if t.get("target_section") == sec_id and t.get("received_by"):
                        t["received_by"] = None
                        t["received_at"] = None
                        t["status"] = "approved"
                        t.pop("verified_at", None)
                        led_changed = True
                    if t.get("source_section") == sec_id and t.get("kind") != "copy_promote" and t.get("sent_by"):
                        t["sent_by"] = None
                        t["sent_at"] = None
                        t["status"] = "approved"
                        t.pop("verified_at", None)
                        led_changed = True
                if led_changed:
                    batch.append((ledger_p, ps.encode_json(ledger)))
            batch.extend(_prepare_manifest_writes(run_dir, manifest))
            ps.atomic_write_batch(batch)

        if ledger_p.is_file():
            import transfer_ledger as tl
            with tl._ledger_lock(run_dir, exclusive=True):
                ledger = tl.load_ledger(run_dir)
                for t in ledger.get("transfers", []):
                    if t.get("status") not in ("approved", "verified"):
                        continue
                    if t.get("target_section") == sec_id:
                        incoming.append(t)
                    if t.get("source_section") == sec_id:
                        outgoing.append(t)
                if incoming and not force:
                    tids = ", ".join(t["id"] for t in incoming)
                    print(
                        f"ABORT: section '{sec_id}' is the target of approved incoming transfer(s) ({tids}). "
                        f"Blind revert would delete transferred statistics and fail audit_numbers / transfer_ledger. "
                        f"Restore baseline prose + re-insert incoming verbatim_excerpt(s), or pass --force to overwrite anyway.",
                        file=sys.stderr,
                    )
                    return 1
                _do_revert_and_clear(ledger)
        else:
            _do_revert_and_clear(None)

        # Clear stale passport checkpoint for this reverted section if present
        _invalidate_passport_sections(run_dir, {sec_id})

        print(f"REVERTED SECTION [{sec_id}]: restored exact baseline bytes from {bsec_rel}")
        if outgoing:
            tids = ", ".join(f"{t['id']} ({t['kind']} -> {t['target_section']})" for t in outgoing)
            print(
                f"  WARNING: '{sec_id}' had approved outgoing transfer(s): {tids}. "
                f"Re-apply outgoing removal(s), re-mark via `transfer_ledger.py mark --event sent`, "
                f"and verify no unintended duplication or spelling/glossary drift before re-assembling."
            )
        if incoming and force:
            tids = ", ".join(f"{t['id']} ({t['source_section']} -> {sec_id})" for t in incoming)
            print(
                f"  WARNING: '{sec_id}' was force-reverted with approved incoming transfer(s): {tids}. "
                f"Re-insert incoming excerpt(s) and re-mark via `transfer_ledger.py mark --event received`."
            )
        owned_leg = (manifest.get("figure_pairing", {}).get(sec_id) or {}).get("owned_legend_sections") or []
        if owned_leg:
            print(f"  NOTE: '{sec_id}' owns legend(s) {owned_leg}; confirm legend-text alignment still holds.")
        return 0


def cmd_merge_sections(
    run_dir: Path,
    into_id: str,
    from_ids: list[str],
    heading: str | None = None,
    keep_subheadings: bool = False,
    repoint_transfers: bool = False,
) -> int:
    """Atomically merge one or more editable prose sections into `<into_id>`."""
    into_clean = into_id.strip()
    if not into_clean:
        print("ERROR: --into must be a non-empty section ID.", file=sys.stderr)
        return 1
    cleaned_from: list[str] = []
    for raw_sid in from_ids:
        sid = raw_sid.strip()
        if not sid:
            print("ERROR: --from must specify non-empty section IDs.", file=sys.stderr)
            return 1
        cleaned_from.append(sid)
    if not cleaned_from:
        print("ERROR: merge-sections requires at least one --from section ID.", file=sys.stderr)
        return 1
    if len(cleaned_from) != len(set(cleaned_from)):
        print("ERROR: duplicate section IDs in --from.", file=sys.stderr)
        return 1
    if into_clean in cleaned_from:
        print(f"ERROR: --into section '{into_clean}' cannot also appear in --from.", file=sys.stderr)
        return 1
    new_heading: str | None = None
    if heading is not None:
        new_heading = heading.strip()
        if not new_heading:
            print("ERROR: --heading must be non-empty when provided.", file=sys.stderr)
            return 1

    from_set = set(cleaned_from)

    with _manifest_lock(run_dir):
        manifest = _load_manifest_or_err(run_dir)
        if manifest is None or not _require_architecture_mode(manifest, "merge-sections"):
            return 1

        secs = manifest.get("sections", [])
        by_id = {s["id"]: s for s in secs}

        if into_clean not in by_id:
            print(f"ERROR: unknown --into section ID '{into_clean}'.", file=sys.stderr)
            return 1
        missing_from = [sid for sid in cleaned_from if sid not in by_id]
        if missing_from:
            print(f"ERROR: unknown --from section ID(s): {', '.join(missing_from)}.", file=sys.stderr)
            return 1

        dst_sec = by_id[into_clean]
        src_secs = [by_id[sid] for sid in cleaned_from]
        all_involved = [dst_sec, *src_secs]

        dst_source = dst_sec.get("source_id")
        for s in src_secs:
            if s.get("source_id") != dst_source:
                print(
                    f"ERROR: section '{s['id']}' belongs to source '{s.get('source_id')}', "
                    f"which differs from --into '{into_clean}' source '{dst_source}'.",
                    file=sys.stderr,
                )
                return 1

        for s in all_involved:
            if not s.get("editable"):
                print(
                    f"ERROR: section '{s['id']}' is not editable (editable=False); cannot merge.",
                    file=sys.stderr,
                )
                return 1

        for s in all_involved:
            raw_role = s.get("role", "")
            if raw_role not in PROSE_BODY_ROLES:
                print(
                    f"ERROR: cannot merge section '{s['id']}' with non-body/structural role '{raw_role}'.",
                    file=sys.stderr,
                )
                return 1

        norm_roles = {s["role"] for s in all_involved}
        if len(norm_roles) > 1 and norm_roles != {"results", "discussion"}:
            print(
                f"ERROR: incompatible roles for merge ({', '.join(sorted(norm_roles))}); "
                f"only same-role merges or results+discussion are allowed.",
                file=sys.stderr,
            )
            return 1

        dst_path = run_dir / dst_sec["file"]
        src_paths: list[Path] = []
        if not dst_path.is_file():
            print(f"ERROR: section file missing on disk for '{into_clean}': {dst_path}", file=sys.stderr)
            return 1
        for s in src_secs:
            sp = run_dir / s["file"]
            if not sp.is_file():
                print(f"ERROR: section file missing on disk for '{s['id']}': {sp}", file=sys.stderr)
                return 1
            src_paths.append(sp)

        # Acquire ledger lock BEFORE reading section files so concurrent execute-demotion cannot race (no TOCTOU)
        repointed_ids: list[str] = []
        ledger_p = run_dir / "transfer_ledger.json"
        if ledger_p.is_file():
            import transfer_ledger as tl
            ledger_ctx = tl._ledger_lock(run_dir, exclusive=True)
        else:
            tl = None
            ledger_ctx = nullcontext()

        with ledger_ctx:
            ledger: dict | None = None
            ledger_changed = False
            if tl is not None:
                ledger = tl.load_ledger(run_dir)
                active_hits = [
                    t for t in ledger.get("transfers", [])
                    if t.get("status") != "rejected"
                    and (t.get("source_section") in from_set or t.get("target_section") in from_set)
                ]
                if active_hits and not repoint_transfers:
                    desc = ", ".join(
                        f"{t['id']} ({t.get('source_section')} -> {t.get('target_section')}, {t.get('status')})"
                        for t in active_hits
                    )
                    print(
                        f"ABORT: absorbed section(s) appear in transfer_ledger.json: {desc}. "
                        f"Pass --repoint-transfers to repoint them to '{into_clean}', or reject/resolve them first.",
                        file=sys.stderr,
                    )
                    return 1

                self_collisions: list[str] = []
                repoint_plan: list[tuple[dict, str, str]] = []
                if active_hits and repoint_transfers:
                    for t in active_hits:
                        old_src = t.get("source_section")
                        old_dst = t.get("target_section")
                        new_src = into_clean if old_src in from_set else old_src
                        new_dst = into_clean if old_dst in from_set else old_dst
                        if new_src == new_dst:
                            self_collisions.append(
                                f"{t['id']} ({old_src} -> {old_dst}, status={t.get('status')})"
                            )
                        else:
                            repoint_plan.append((t, new_src, new_dst))
                    if self_collisions:
                        print(
                            f"ABORT: repointing transfer(s) into '{into_clean}' would create active self-transfer "
                            f"collision(s): {', '.join(self_collisions)}. Reject or resolve before merging.",
                            file=sys.stderr,
                        )
                        return 1
                    for t, new_src, new_dst in repoint_plan:
                        t["source_section"] = new_src
                        t["target_section"] = new_dst
                        repointed_ids.append(t["id"])
                        ledger_changed = True

            # Build merged text inside both locks before mutating any state on disk
            dst_text = ps.read_utf8_exact(dst_path)
            has_bom = dst_text.startswith("\ufeff")
            dst_body_full = dst_text[1:] if has_bom else dst_text
            eol = ps.detect_eol(dst_body_full)

            if new_heading is not None:
                dst_body_full = _replace_leading_heading(
                    dst_body_full,
                    new_heading,
                    default_level=_default_heading_level(dst_sec["role"]),
                    eol=eol,
                )

            merged_body = dst_body_full.rstrip("\r\n")
            for sp in src_paths:
                src_text = ps.read_utf8_exact(sp)
                if keep_subheadings:
                    src_chunk = src_text.lstrip("\ufeff").strip("\r\n")
                else:
                    src_chunk = _strip_leading_heading(src_text)
                if src_chunk:
                    src_chunk = re.sub(r"\r\n|\n", eol, src_chunk)
                    merged_body = f"{merged_body}{eol}{eol}{src_chunk}" if merged_body else src_chunk

            merged_text = (("\ufeff" if has_bom else "") + merged_body + eol) if merged_body else ("\ufeff" if has_bom else "")

            if new_heading is not None:
                dst_sec.setdefault("baseline_heading", dst_sec["heading"])
                dst_sec["heading"] = new_heading

            merged_from: list[str] = list(dst_sec.get("merged_from") or [])
            merged_from_files: list[str] = list(dst_sec.get("merged_from_files") or [])
            for s in src_secs:
                sid = s["id"]
                if sid not in merged_from:
                    merged_from.append(sid)
                for prev_id in (s.get("merged_from") or []):
                    if prev_id not in merged_from:
                        merged_from.append(prev_id)
                b_rel = s.get("baseline_section_file")
                if b_rel and b_rel not in merged_from_files:
                    merged_from_files.append(b_rel)
                for prev_f in (s.get("merged_from_files") or []):
                    if prev_f and prev_f not in merged_from_files:
                        merged_from_files.append(prev_f)
            dst_sec["merged_from"] = merged_from
            dst_sec["merged_from_files"] = merged_from_files

            if norm_roles == {"results", "discussion"}:
                dst_sec["combined_results_discussion"] = True

            # Merge/deduplicate any direct per-section legend/context ownership fields if present
            for k in _OWNERSHIP_LIST_KEYS:
                if any(k in s for s in all_involved):
                    merged_vals: list[str] = []
                    for s in all_involved:
                        for item in (s.get(k) or []):
                            if item not in merged_vals:
                                merged_vals.append(item)
                    dst_sec[k] = merged_vals
            if "owned_legend_sections" in dst_sec and "readonly_legend_sections" in dst_sec:
                owned_s = set(dst_sec["owned_legend_sections"])
                dst_sec["readonly_legend_sections"] = [
                    x for x in dst_sec["readonly_legend_sections"] if x not in owned_s
                ]

            dst_sec["metrics"] = sm.section_metrics(merged_text, dst_sec["role"])
            dst_sec["preview"] = sm.first_prose_preview(merged_text)

            manifest["sections"] = [s for s in secs if s["id"] not in from_set]
            _refresh_layout_flags(manifest)

            batch: list[tuple[Path, bytes]] = [(dst_path, merged_text.encode("utf-8"))]
            if ledger is not None and ledger_changed:
                batch.append((ledger_p, ps.encode_json(ledger)))
            batch.extend(_prepare_manifest_writes(run_dir, manifest))
            ps.atomic_write_batch(batch)

            # Delete absorbed working files in sections/ ONLY (never touch baseline_sections/ or baseline/)
            sections_dir = (run_dir / "sections").resolve()
            dst_resolved = dst_path.resolve()
            for sp in src_paths:
                sp_res = sp.resolve()
                if ps.is_rel_path(sp_res, sections_dir) and sp_res != dst_resolved:
                    sp.unlink(missing_ok=True)

        # Update passport.json (drop absorbed sections and invalidate dst checkpoint)
        _invalidate_passport_sections(run_dir, from_set | {into_clean})

        repoint_note = f" | repointed transfers: {', '.join(repointed_ids)}" if repointed_ids else ""
        print(
            f"MERGED SECTIONS [{dst_source}]: {', '.join(cleaned_from)} -> {into_clean} "
            f"({dst_sec['metrics']['words']}w){repoint_note}"
        )
        return 0


def cmd_split_section(
    run_dir: Path,
    src_id: str,
    new_id: str,
    heading: str,
    after_paragraph: int | None = None,
    at_pattern: str | None = None,
    heading_level: int | None = None,
    repoint_transfers: bool = False,
) -> int:
    """Atomically split an editable prose section into `<src_id>` + `<new_id>`."""
    src_clean = src_id.strip()
    new_clean = new_id.strip()
    new_heading = heading.strip()
    if not src_clean:
        print("ERROR: --id must be a non-empty section ID.", file=sys.stderr)
        return 1
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", new_clean):
        print(
            f"ERROR: invalid --new-id '{new_id}'; must match [A-Za-z0-9_-]+ (1-128 chars).",
            file=sys.stderr,
        )
        return 1
    if not new_heading:
        print("ERROR: --heading must be non-empty.", file=sys.stderr)
        return 1
    if (after_paragraph is None) == (at_pattern is None):
        print("ERROR: split-section requires exactly one of --after-paragraph or --at-pattern.", file=sys.stderr)
        return 1
    if heading_level is not None and heading_level not in (2, 3):
        print(f"ERROR: --heading-level must be 2 or 3, got {heading_level}.", file=sys.stderr)
        return 1

    compiled_pat: re.Pattern[str] | None = None
    if at_pattern is not None:
        try:
            compiled_pat = re.compile(at_pattern)
        except re.error as exc:
            print(f"ERROR: invalid --at-pattern regex '{at_pattern}': {exc}", file=sys.stderr)
            return 1

    with _manifest_lock(run_dir):
        manifest = _load_manifest_or_err(run_dir)
        if manifest is None or not _require_architecture_mode(manifest, "split-section"):
            return 1

        secs = manifest.get("sections", [])
        src_idx = next((i for i, s in enumerate(secs) if s["id"] == src_clean), None)
        if src_idx is None:
            print(f"ERROR: unknown section ID '{src_clean}'.", file=sys.stderr)
            return 1
        if any(s["id"] == new_clean for s in secs):
            print(f"ERROR: --new-id '{new_clean}' already exists in manifest.json.", file=sys.stderr)
            return 1

        src_sec = secs[src_idx]
        if not src_sec.get("editable"):
            print(
                f"ERROR: section '{src_clean}' is not editable (editable=False); cannot split.",
                file=sys.stderr,
            )
            return 1
        raw_role = src_sec.get("role", "")
        if raw_role not in PROSE_BODY_ROLES:
            print(
                f"ERROR: section '{src_clean}' has non-splittable role '{raw_role}'.",
                file=sys.stderr,
            )
            return 1

        src_path = run_dir / src_sec["file"]
        if not src_path.is_file():
            print(f"ERROR: section file missing on disk for '{src_clean}': {src_path}", file=sys.stderr)
            return 1

        # Acquire ledger lock BEFORE reading src_path so concurrent execute-demotion cannot race (no TOCTOU)
        repointed_ids: list[str] = []
        ledger_p = run_dir / "transfer_ledger.json"
        if ledger_p.is_file():
            import transfer_ledger as tl
            ledger_ctx = tl._ledger_lock(run_dir, exclusive=True)
        else:
            tl = None
            ledger_ctx = nullcontext()

        with ledger_ctx:
            src_text = ps.read_utf8_exact(src_path)
            has_bom, eol, pre_heading, leading_heading_line, leading_heading_level, blocks = _split_heading_and_blocks(
                src_text
            )

            if len(blocks) < 2:
                print(
                    f"ERROR: section '{src_clean}' has only {len(blocks)} body paragraph/block(s); "
                    f"at least 2 are required to split.",
                    file=sys.stderr,
                )
                return 1

            if after_paragraph is not None:
                if after_paragraph < 1 or after_paragraph >= len(blocks):
                    print(
                        f"ERROR: --after-paragraph {after_paragraph} out of range for '{src_clean}' "
                        f"(must satisfy 1 <= N < {len(blocks)}).",
                        file=sys.stderr,
                    )
                    return 1
                split_idx = after_paragraph
            else:
                assert compiled_pat is not None
                match_indices = [i for i, blk in enumerate(blocks) if compiled_pat.search(blk)]
                if not match_indices:
                    print(
                        f"ERROR: --at-pattern '{at_pattern}' did not match any body paragraph in '{src_clean}'.",
                        file=sys.stderr,
                    )
                    return 1
                if match_indices[0] == 0:
                    print(
                        f"ERROR: --at-pattern '{at_pattern}' matched paragraph 0 (first paragraph) in '{src_clean}'; "
                        f"split requires match at index >= 1 so both halves are non-empty.",
                        file=sys.stderr,
                    )
                    return 1
                split_idx = match_indices[0]

            first_blocks = blocks[:split_idx]
            second_blocks = blocks[split_idx:]

            first_body = (eol + eol).join(first_blocks)
            if leading_heading_line is not None:
                first_text = pre_heading + leading_heading_line.rstrip("\r\n") + eol + eol + first_body + eol
            else:
                first_text = first_body + eol
            if has_bom:
                first_text = "\ufeff" + first_text

            if heading_level is not None:
                new_lvl = heading_level
            elif raw_role in ("results", "methods") and leading_heading_level == 2:
                # Splitting a flat `## Results` / `## Methods` section creates a `###` subsection, not a sibling `##`.
                new_lvl = _default_heading_level(raw_role)
            elif leading_heading_level is not None:
                new_lvl = leading_heading_level
            else:
                new_lvl = _default_heading_level(raw_role)

            second_body = (eol + eol).join(second_blocks)
            new_text = f"{'#' * new_lvl} {new_heading}{eol}{eol}{second_body}{eol}"

            first_norm = first_body.replace("\r\n", "\n")
            second_norm = second_body.replace("\r\n", "\n")

            ledger: dict | None = None
            ledger_changed = False
            if tl is not None:
                ledger = tl.load_ledger(run_dir)
                src_is_arch = any(
                    s["id"] == src_sec["source_id"] and s.get("kind") == "archive"
                    for s in manifest.get("sources", [])
                )
                first_pool = None
                second_pool = None
                moved_transfers: list[tuple[dict, str]] = []
                spanning_transfers: list[str] = []
                self_collisions: list[str] = []
                def _record_move(tr: dict, field: str) -> None:
                    other = "target_section" if field == "source_section" else "source_section"
                    if tr.get(other) == new_clean:
                        self_collisions.append(
                            f"{tr['id']} ({tr.get('source_section')} -> {tr.get('target_section')}, status={tr.get('status')})"
                        )
                    else:
                        moved_transfers.append((tr, field))

                for t in ledger.get("transfers", []):
                    if t.get("status") == "rejected":
                        continue
                    ex_norm = (t.get("verbatim_excerpt") or "").replace("\r\n", "\n").strip("\n")
                    if t.get("source_section") == src_clean:
                        if not ex_norm:
                            continue
                        in_first = ex_norm in first_norm
                        in_second = ex_norm in second_norm
                        if in_second and not in_first:
                            _record_move(t, "source_section")
                        elif not in_first and not in_second and (
                            not t.get("sent_by") or t.get("kind") == "copy_promote"
                        ):
                            spanning_transfers.append(f"{t['id']} ({t.get('status')})")
                    elif t.get("target_section") == src_clean and t.get("received_by"):
                        in_first = bool(ex_norm) and (ex_norm in first_norm)
                        in_second = bool(ex_norm) and (ex_norm in second_norm)
                        if in_second and not in_first:
                            _record_move(t, "target_section")
                        elif not in_first:
                            req_counts = tl._req_number_counts(t)
                            req_tpl = t.get("extracted_template_tokens") or {}
                            if req_counts or req_tpl:
                                if first_pool is None:
                                    first_pool = tl._build_text_pool(first_text, is_archive=src_is_arch)
                                    second_pool = tl._build_text_pool(new_text, is_archive=src_is_arch)
                                assert second_pool is not None
                                ok_first = not tl._missing_from_pool(first_pool, req_counts, req_tpl)
                                ok_second = not tl._missing_from_pool(second_pool, req_counts, req_tpl)
                                if ok_second and not ok_first:
                                    _record_move(t, "target_section")
                                elif not ok_first and not ok_second:
                                    spanning_transfers.append(f"{t['id']} (incoming, {t.get('status')})")

                if spanning_transfers:
                    print(
                        f"ABORT: split of '{src_clean}' cuts across active transfer excerpt(s): "
                        f"{', '.join(spanning_transfers)}. Adjust split point or reject/resolve transfer(s) first.",
                        file=sys.stderr,
                    )
                    return 1
                if self_collisions:
                    print(
                        f"ABORT: repointing transfer(s) into '{new_clean}' would create active self-transfer "
                        f"collision(s): {', '.join(self_collisions)}. Reject or resolve before splitting.",
                        file=sys.stderr,
                    )
                    return 1
                if moved_transfers and not repoint_transfers:
                    desc = ", ".join(
                        f"{t['id']} ({t.get('kind')}, {field}, {t.get('status')})"
                        for t, field in moved_transfers
                    )
                    print(
                        f"ABORT: split of '{src_clean}' moves paragraph(s) referenced by active transfer(s) "
                        f"into '{new_clean}': {desc}. Pass --repoint-transfers to repoint them "
                        f"to '{new_clean}', or reject/resolve them first.",
                        file=sys.stderr,
                    )
                    return 1
                for t, field in moved_transfers:
                    t[field] = new_clean
                    repointed_ids.append(t["id"])
                    ledger_changed = True

            existing_files = _existing_section_files(run_dir, secs)
            sec_dir = run_dir / "sections"
            m_pfx = re.match(r"^(\d{2})_", Path(src_sec["file"]).name)
            prefix_num = m_pfx.group(1) if m_pfx else _ROLE_FILE_PREFIX.get(raw_role, "06")
            base_fname = f"{prefix_num}_{new_clean}_{sm.slugify(new_heading, 28)}.md"
            fname = _unique_sec_fname(base_fname, existing_files)
            new_path = sec_dir / fname

            src_metrics = sm.section_metrics(first_text, raw_role)
            new_metrics = sm.section_metrics(new_text, raw_role)

            new_rec: dict = {
                "id": new_clean,
                "source_id": src_sec["source_id"],
                "file": f"sections/{fname}",
                "role": raw_role,
                "heading": new_heading,
                "start_line": 0,
                "end_line": 0,
                "editable": bool(src_sec.get("editable", True)),
                "is_new": True,
                "split_from": src_clean,
                "metrics": new_metrics,
                "preview": sm.first_prose_preview(new_text),
            }
            if "lock_mode" in src_sec:
                new_rec["lock_mode"] = src_sec["lock_mode"]
            if "combined_results_discussion" in src_sec:
                new_rec["combined_results_discussion"] = src_sec["combined_results_discussion"]
            if "supp_kind" in src_sec:
                new_rec["supp_kind"] = src_sec["supp_kind"]

            # If direct per-section owned_legend_sections is present on src_sec, partition it by figure citations
            if isinstance(src_sec.get("owned_legend_sections"), list):
                lid_to_fkey = {s["id"]: s["figure_key"] for s in secs if s.get("figure_key")}
                src_xc = src_metrics.get("xref_counts", {})
                new_xc = new_metrics.get("xref_counts", {})
                src_owned: list[str] = []
                new_owned: list[str] = []
                src_ro: list[str] = list(src_sec.get("readonly_legend_sections") or [])
                new_ro: list[str] = []
                for lid in src_sec["owned_legend_sections"]:
                    fkey = lid_to_fkey.get(lid)
                    c1 = src_xc.get(fkey, 0) if fkey else 0
                    c2 = new_xc.get(fkey, 0) if fkey else 0
                    if c2 > c1:
                        new_owned.append(lid)
                        if c1 > 0 and lid not in src_ro:
                            src_ro.append(lid)
                    else:
                        src_owned.append(lid)
                        if c2 > 0 and lid not in new_ro:
                            new_ro.append(lid)
                src_sec["owned_legend_sections"] = src_owned
                new_rec["owned_legend_sections"] = new_owned
                if "readonly_legend_sections" in src_sec:
                    src_sec["readonly_legend_sections"] = [x for x in src_ro if x not in set(src_owned)]
                    new_rec["readonly_legend_sections"] = [x for x in new_ro if x not in set(new_owned)]

            src_sec["metrics"] = src_metrics
            src_sec["preview"] = sm.first_prose_preview(first_text)
            secs.insert(src_idx + 1, new_rec)
            manifest["sections"] = secs
            _refresh_layout_flags(manifest)

            batch: list[tuple[Path, bytes]] = [
                (new_path, new_text.encode("utf-8")),
                (src_path, first_text.encode("utf-8")),
            ]
            if ledger is not None and ledger_changed:
                batch.append((ledger_p, ps.encode_json(ledger)))
            batch.extend(_prepare_manifest_writes(run_dir, manifest))
            ps.atomic_write_batch(batch)

        _invalidate_passport_sections(run_dir, {src_clean})

        repoint_note = f" | repointed transfers: {', '.join(repointed_ids)}" if repointed_ids else ""
        print(
            f"SPLIT SECTION [{src_sec['source_id']}]: {src_clean} ({len(first_blocks)} ¶, {src_metrics['words']}w) "
            f"-> {new_clean} ({len(second_blocks)} ¶, {new_metrics['words']}w, sections/{fname}){repoint_note}"
        )
        return 0


def main() -> int:
    ps.configure_utf8_stdio()
    ap = argparse.ArgumentParser(description="Safe atomic manifest.json mutations for paper-architect.")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_re = sub.add_parser("reorder", help="Reorder sections within one source in manifest.json")
    p_re.add_argument("--run-dir", required=True)
    p_re.add_argument("--source", required=True, help="source_id, e.g. draft or supp_01")
    p_re.add_argument("--ids", required=True, help="Comma-separated section IDs in their new desired order")

    p_as = sub.add_parser("add-section", help="Create and register a new section file")
    p_as.add_argument("--run-dir", required=True)
    p_as.add_argument("--source", required=True)
    p_as.add_argument("--id", required=True)
    p_as.add_argument("--role", required=True)
    p_as.add_argument("--heading", required=True)
    p_as.add_argument("--after", default=None, help="Insert immediately after this existing section ID")
    p_as.add_argument("--content", default=None)
    p_as.add_argument("--content-file", default=None)
    p_as.add_argument("--supp-kind", default=None)
    p_as.add_argument("--supp-label", default=None)

    p_src = sub.add_parser("add-source", help="Register a brand-new companion file (e.g. SUPPLEMENTARY.md or CUT_FINDINGS.md)")
    p_src.add_argument("--run-dir", required=True)
    p_src.add_argument("--kind", default="supplement", choices=("supplement", "references", "archive"))
    p_src.add_argument("--path", required=True, help="Target destination file path on disk")
    p_src.add_argument("--title", default=None)

    p_se = sub.add_parser("set-editable", help="Toggle editable flag on sections by --id and/or --role")
    p_se.add_argument("--run-dir", required=True)
    p_se.add_argument("--editable", required=True, type=str.lower, choices=("true", "false"), help="Target editable boolean (true|false)")
    p_se.add_argument("--id", dest="ids", action="append", default=[], help="Section ID to update (repeatable)")
    p_se.add_argument("--role", dest="roles", action="append", default=[], help="Section role (or alias such as legend_ed, legend_main) to update (repeatable)")
    p_se.add_argument("--lock-mode", default=None, help="Optional explicit lock_mode metadata value (or 'none' to clear)")

    p_rev = sub.add_parser("revert-section", help="Safely restore a section to its Phase-0 baseline bytes (transfer-guarded)")
    p_rev.add_argument("--run-dir", required=True)
    p_rev.add_argument("--section", required=True, help="Section ID from manifest.json")
    p_rev.add_argument("--force", action="store_true", help="Revert even if section has approved incoming transfers")

    p_mg = sub.add_parser("merge-sections", help="Atomically merge one or more prose sections into a target section")
    p_mg.add_argument("--run-dir", required=True)
    p_mg.add_argument("--into", dest="into_id", required=True, help="Destination section ID that absorbs --from sections")
    p_mg.add_argument("--from", dest="from_ids", action="append", required=True, help="Source section ID to merge into --into (repeatable)")
    p_mg.add_argument("--heading", default=None, help="Optional replacement heading text for --into (preserves ##/### prefix)")
    p_mg.add_argument("--keep-subheadings", action="store_true", help="Keep leading Markdown headings of absorbed --from sections instead of stripping")
    p_mg.add_argument("--repoint-transfers", action="store_true", help="Atomically repoint active transfer_ledger.json references from absorbed IDs to --into")

    p_sp = sub.add_parser("split-section", help="Atomically split a prose section into two sequential sections")
    p_sp.add_argument("--run-dir", required=True)
    p_sp.add_argument("--id", dest="src_id", required=True, help="Existing section ID to split")
    p_sp.add_argument("--new-id", dest="new_id", required=True, help="New section ID inserted immediately after --id")
    p_sp.add_argument("--heading", required=True, help="Heading text for the new second section")
    p_sp_mode = p_sp.add_mutually_exclusive_group(required=True)
    p_sp_mode.add_argument("--after-paragraph", type=int, default=None, help="1-based count of body paragraphs to keep in --id")
    p_sp_mode.add_argument("--at-pattern", default=None, help="Regex matching the first paragraph of the new section (must match index >= 1)")
    p_sp.add_argument("--heading-level", type=int, choices=(2, 3), default=None, help="Optional heading level (2 or 3) for the new section")
    p_sp.add_argument("--repoint-transfers", action="store_true", help="Atomically repoint active transfer_ledger.json source_section when a paragraph moves into --new-id")

    args = ap.parse_args()
    run_dir = Path(args.run_dir).resolve()

    if args.cmd == "reorder":
        ids = [x.strip() for x in args.ids.split(",") if x.strip()]
        return cmd_reorder(run_dir, args.source, ids)

    if args.cmd == "add-section":
        if args.content_file:
            content = ps.read_utf8_exact(Path(args.content_file))
        elif args.content is not None:
            content = args.content
        else:
            content = f"## {args.heading}\n\n"
        return cmd_add_section(
            run_dir,
            args.source,
            args.id,
            args.role,
            args.heading,
            args.after,
            content,
            args.supp_kind,
            args.supp_label,
        )

    if args.cmd == "add-source":
        return cmd_add_source(run_dir, args.kind, Path(args.path), args.title)

    if args.cmd == "set-editable":
        return cmd_set_editable(
            run_dir,
            editable=(args.editable == "true"),
            sec_ids=args.ids,
            roles=args.roles,
            lock_mode=args.lock_mode,
        )

    if args.cmd == "revert-section":
        return cmd_revert_section(run_dir, args.section, force=args.force)

    if args.cmd == "merge-sections":
        return cmd_merge_sections(
            run_dir,
            into_id=args.into_id,
            from_ids=args.from_ids,
            heading=args.heading,
            keep_subheadings=args.keep_subheadings,
            repoint_transfers=args.repoint_transfers,
        )

    if args.cmd == "split-section":
        return cmd_split_section(
            run_dir,
            src_id=args.src_id,
            new_id=args.new_id,
            heading=args.heading,
            after_paragraph=args.after_paragraph,
            at_pattern=args.at_pattern,
            heading_level=args.heading_level,
            repoint_transfers=args.repoint_transfers,
        )

    return 0


if __name__ == "__main__":
    sys.exit(main())
