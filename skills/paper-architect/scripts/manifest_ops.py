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

All mutations use `fcntl.flock` + atomic `os.replace()`.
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
import split_manuscript as sm


def _manifest_lock(run_dir: Path):
    return ps.file_lock(run_dir / ".manifest.lock", exclusive=True)


def _load_manifest(run_dir: Path) -> dict:
    p = run_dir / "manifest.json"
    if not p.is_file():
        raise FileNotFoundError(f"manifest.json not found in {run_dir}")
    return ps.load_json(p)


def _unique_sec_fname(base_fname: str, existing_files: set[str]) -> str:
    fname = base_fname
    n = 2
    while fname in existing_files:
        fname = f"{Path(base_fname).stem}_{n:02d}.md"
        n += 1
    return fname


def _save_manifest(run_dir: Path, manifest: dict) -> None:
    # Keep figure_pairing & unassigned_legends synchronized after reorders / section additions
    pairing, unassigned = sm.build_figure_pairing(
        manifest.get("sections", []),
        manifest.get("figure_spec_slices", {}),
    )
    manifest["figure_pairing"] = pairing
    manifest["unassigned_legends"] = unassigned

    ps.save_json_atomic(run_dir / "manifest.json", manifest)

    # Keep context/manuscript_map.md synchronized after every structural mutation
    ctx_dir = run_dir / "context"
    if ctx_dir.is_dir():
        ps.atomic_write_bytes(ctx_dir / "manuscript_map.md", sm.render_manuscript_map(manifest).encode("utf-8"))


def cmd_reorder(run_dir: Path, source_id: str, ordered_ids: list[str]) -> int:
    if not ordered_ids:
        print("ERROR: --ids must specify at least one section ID.", file=sys.stderr)
        return 1
    with _manifest_lock(run_dir):
        manifest = _load_manifest(run_dir)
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
        manifest = _load_manifest(run_dir)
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

        existing_files = {Path(s["file"]).name for s in secs}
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
        ps.atomic_write_bytes(sec_path, body.encode("utf-8"))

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
        _save_manifest(run_dir, manifest)
        print(f"ADDED SECTION [{source_id}]: {sec_id} -> sections/{fname}")
        return 0


def cmd_add_source(run_dir: Path, kind: str, target_path: Path, title: str | None) -> int:
    with _manifest_lock(run_dir):
        manifest = _load_manifest(run_dir)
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

        # Create empty baseline sentinel so audit_numbers.py --old-supp / --old-archive works cleanly
        ps.atomic_write_bytes(run_dir / base_file, b"")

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
        existing_files = {Path(s["file"]).name for s in manifest["sections"]}
        fname = _unique_sec_fname(init_fname, existing_files)
        ps.atomic_write_bytes(run_dir / "sections" / fname, init_body.encode("utf-8"))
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

        _save_manifest(run_dir, manifest)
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
        manifest = _load_manifest(run_dir)
        secs = manifest.get("sections", [])
        by_id = {s["id"]: s for s in secs}
        missing_ids = [sid for sid in req_ids if sid not in by_id]
        if missing_ids:
            print(f"ERROR: unknown section ID(s): {', '.join(missing_ids)}.", file=sys.stderr)
            return 1

        matched: list[dict] = []
        matched_ids: set[str] = set()
        for sec in secs:
            if sec["id"] in seen_req or sec.get("role") in canon_roles:
                matched.append(sec)
                matched_ids.add(sec["id"])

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
        manifest = _load_manifest(run_dir)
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

        # Guard against breaking approved Transfer Ledger transfers under a single exclusive lock (no TOCTOU window)
        incoming: list[dict] = []
        outgoing: list[dict] = []
        ledger_p = run_dir / "transfer_ledger.json"

        def _do_revert_and_clear(ledger: dict | None = None) -> None:
            raw_bytes = bsec_path.read_bytes()
            sec_path = run_dir / sec["file"]
            ps.atomic_write_bytes(sec_path, raw_bytes)
            text = raw_bytes.decode("utf-8")
            sec["metrics"] = sm.section_metrics(text, sec["role"])
            sec["preview"] = sm.first_prose_preview(text)
            _save_manifest(run_dir, manifest)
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
                    tl.save_ledger(run_dir, ledger)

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
        if (run_dir / "passport.json").is_file():
            import passport as pp
            with pp._passport_lock(run_dir, exclusive=True):
                pdata = pp.load_passport(run_dir)
                pdata.get("completed_sections", {}).pop(sec_id, None)
                pp.save_passport(run_dir, pdata)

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

    return 0


if __name__ == "__main__":
    sys.exit(main())
