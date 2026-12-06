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

All mutations use `fcntl.flock` + atomic `os.replace()`.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path

try:
    import fcntl  # type: ignore
except ImportError:
    fcntl = None  # type: ignore
try:
    import msvcrt  # type: ignore
except ImportError:
    msvcrt = None  # type: ignore

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import split_manuscript as sm


@contextmanager
def _manifest_lock(run_dir: Path):
    run_dir.mkdir(parents=True, exist_ok=True)
    lock_path = run_dir / ".manifest.lock"
    with open(lock_path, "a+b") as lf:
        if fcntl is not None:
            fcntl.flock(lf.fileno(), fcntl.LOCK_EX)
        elif msvcrt is not None:
            lf.seek(0, os.SEEK_END)
            if lf.tell() == 0:
                lf.write(b"\0")
                lf.flush()
            lf.seek(0)
            for _ in range(50):
                try:
                    msvcrt.locking(lf.fileno(), msvcrt.LK_NBLCK, 1)
                    break
                except OSError:
                    time.sleep(0.05)
            else:
                msvcrt.locking(lf.fileno(), msvcrt.LK_LOCK, 1)
        try:
            yield
        finally:
            if fcntl is not None:
                fcntl.flock(lf.fileno(), fcntl.LOCK_UN)
            elif msvcrt is not None:
                lf.seek(0)
                try:
                    msvcrt.locking(lf.fileno(), msvcrt.LK_UNLCK, 1)
                except OSError:
                    pass


def _load_manifest(run_dir: Path) -> dict:
    p = run_dir / "manifest.json"
    if not p.is_file():
        raise FileNotFoundError(f"manifest.json not found in {run_dir}")
    return json.loads(p.read_bytes().decode("utf-8"))


def _save_manifest(run_dir: Path, manifest: dict) -> None:
    # Keep figure_pairing & unassigned_legends synchronized after reorders / section additions
    pairing, unassigned = sm.build_figure_pairing(
        manifest.get("sections", []),
        manifest.get("figure_spec_slices", {}),
    )
    manifest["figure_pairing"] = pairing
    manifest["unassigned_legends"] = unassigned

    p = run_dir / "manifest.json"
    fd, tmp_name = tempfile.mkstemp(dir=run_dir, prefix=".manifest_", suffix=".tmp")
    os.close(fd)
    tmp_p = Path(tmp_name)
    try:
        tmp_p.write_bytes((json.dumps(manifest, indent=2) + "\n").encode("utf-8"))
        os.replace(tmp_p, p)
    except Exception:
        tmp_p.unlink(missing_ok=True)
        raise

    # Keep context/manuscript_map.md synchronized after every structural mutation
    ctx_dir = run_dir / "context"
    if ctx_dir.is_dir():
        map_p = ctx_dir / "manuscript_map.md"
        fd2, tmp_m = tempfile.mkstemp(dir=ctx_dir, prefix=".manuscript_map_", suffix=".tmp")
        os.close(fd2)
        tmp_mp = Path(tmp_m)
        try:
            tmp_mp.write_bytes(sm.render_manuscript_map(manifest).encode("utf-8"))
            os.replace(tmp_mp, map_p)
        except Exception:
            tmp_mp.unlink(missing_ok=True)
            raise


def cmd_reorder(run_dir: Path, source_id: str, ordered_ids: list[str]) -> int:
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
    with _manifest_lock(run_dir):
        manifest = _load_manifest(run_dir)
        src_ids = {s["id"] for s in manifest["sources"]}
        if source_id not in src_ids:
            print(f"ERROR: unknown source_id '{source_id}'.", file=sys.stderr)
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
        base_fname = f"08_{sec_id}_{sm.slugify(heading, 28)}.md" if role == "supplement" else f"06_{sec_id}_{sm.slugify(heading, 28)}.md"
        fname = base_fname
        n = 2
        while fname in existing_files:
            fname = f"{Path(base_fname).stem}_{n:02d}.md"
            n += 1

        sec_path = run_dir / "sections" / fname
        sec_path.parent.mkdir(parents=True, exist_ok=True)
        body = content if content.endswith("\n") else (content + "\n")
        sec_path.write_bytes(body.encode("utf-8"))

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
        if supp_kind:
            rec["supp_kind"] = supp_kind
        if supp_label:
            rec["supp_label"] = supp_label

        secs.insert(insert_idx, rec)
        manifest["sections"] = secs
        _save_manifest(run_dir, manifest)
        print(f"ADDED SECTION [{source_id}]: {sec_id} -> sections/{fname}")
        return 0


def cmd_add_source(run_dir: Path, kind: str, target_path: Path, title: str) -> int:
    with _manifest_lock(run_dir):
        manifest = _load_manifest(run_dir)
        resolved = target_path.resolve()
        if any(Path(s["original_path"]).resolve() == resolved for s in manifest["sources"]):
            print(f"ERROR: source already registered for path: {resolved}", file=sys.stderr)
            return 1
        if resolved.exists():
            print(
                f"ERROR: target path already exists on disk: {resolved}. "
                f"Pass existing companion files to split_manuscript.py (--supp / --refs) instead of add-source.",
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
            init_body = f"# {title}\n\n"

        # Create empty baseline sentinel so audit_numbers.py --old-supp works cleanly
        (run_dir / base_file).parent.mkdir(parents=True, exist_ok=True)
        (run_dir / base_file).write_bytes(b"")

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

        # Create initial section file
        existing_files = {Path(s["file"]).name for s in manifest["sections"]}
        fname = init_fname
        n = 2
        while fname in existing_files:
            fname = f"{Path(init_fname).stem}_{n:02d}.md"
            n += 1
        (run_dir / "sections" / fname).write_bytes(init_body.encode("utf-8"))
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


def main() -> int:
    for _stream in (sys.stdout, sys.stderr):
        if hasattr(_stream, "reconfigure"):
            try:
                _stream.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass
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

    p_src = sub.add_parser("add-source", help="Register a brand-new companion file (e.g. new SUPPLEMENTARY.md)")
    p_src.add_argument("--run-dir", required=True)
    p_src.add_argument("--kind", default="supplement", choices=("supplement", "references"))
    p_src.add_argument("--path", required=True, help="Target destination file path on disk")
    p_src.add_argument("--title", default="Supplementary Information")

    args = ap.parse_args()
    run_dir = Path(args.run_dir).resolve()

    if args.cmd == "reorder":
        ids = [x.strip() for x in args.ids.split(",") if x.strip()]
        return cmd_reorder(run_dir, args.source, ids)

    if args.cmd == "add-section":
        if args.content_file:
            content = Path(args.content_file).read_bytes().decode("utf-8")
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

    return 0


if __name__ == "__main__":
    sys.exit(main())
