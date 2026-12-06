#!/usr/bin/env python3
"""
Resumable Material Passport / Checkpoint State CLI (`passport.json`) for `paper-architect`.

Tracks current phase, venue/archetype/spelling locks, Blueprint SHA-256,
completed section IDs (with agent & file SHA-256), renumbering status, and
Phase 4 audit verdict so interrupted or multi-session runs can resume cleanly
from the exact last completed step.

Uses `fcntl.flock` + atomic `os.replace()` for concurrency safety.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import tempfile
import time
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

try:
    import fcntl  # type: ignore
except ImportError:
    fcntl = None  # type: ignore
try:
    import msvcrt  # type: ignore
except ImportError:
    msvcrt = None  # type: ignore

VALID_PHASES = (
    "phase_0_split_done",
    "gate_1_confirmed",
    "phase_1_blueprint_ready",
    "gate_2_approved",
    "phase_2_wave1a_done",
    "phase_2_wave1b_done",
    "phase_2_wave2_done",
    "phase_3_coherence_done",
    "phase_3_staged_locked",
    "phase_4_audit_passed",
    "applied",
)

NEXT_STEP_HINTS = {
    "phase_0_split_done": "Present Gate 1 (manuscript_map.md + reverse_outline_baseline.md) to user.",
    "gate_1_confirmed": "Launch Phase 1 Wave 1 Diagnosis & Peer Negotiation.",
    "phase_1_blueprint_ready": "Present Gate 2 (MASTER_BLUEPRINT.md + Transfer Ledger) to user.",
    "gate_2_approved": "Run Wave 1A (Results sections; skip sections already in completed_sections).",
    "phase_2_wave1a_done": "Run Wave 1B (Abstract, Intro, Discussion).",
    "phase_2_wave1b_done": "Run Wave 2 (Methods, Supplement, References; skip completed_sections).",
    "phase_2_wave2_done": "Assemble staged files and wake chief-editor for Phase 3 coherence + Reverse Outline diff.",
    "phase_3_coherence_done": "Run approved renumber_manuscript.py (if any), --write-audit-hashes, and stage verify_shadow/.",
    "phase_3_staged_locked": "Spawn Phase 4 read-only integrity-auditor.",
    "phase_4_audit_passed": "Run assemble_manuscript.py --apply-staged and generate REVISION_DIFF.md + Final Editorial Report.",
    "applied": "Completed! Proceed to /paper-polish using the Final Editorial Report Handoff Block.",
}


def now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


@contextmanager
def _passport_lock(run_dir: Path, exclusive: bool):
    run_dir.mkdir(parents=True, exist_ok=True)
    lock_p = run_dir / ".passport.lock"
    with open(lock_p, "a+b") as lf:
        if fcntl is not None:
            fcntl.flock(lf.fileno(), fcntl.LOCK_EX if exclusive else fcntl.LOCK_SH)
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


def default_passport(run_dir: Path) -> dict:
    ts = now_iso()
    return {
        "version": 1,
        "run_dir": str(run_dir),
        "phase": "phase_0_split_done",
        "venue": None,
        "archetype": None,
        "spelling": None,
        "renumber_policy": None,
        "blueprint_sha256": None,
        "completed_sections": {},
        "renumbered": False,
        "audit_verdict": None,
        "applied": False,
        "created_at": ts,
        "updated_at": ts,
    }


def load_passport(run_dir: Path) -> dict:
    p = run_dir / "passport.json"
    if not p.is_file():
        return default_passport(run_dir)
    return json.loads(p.read_bytes().decode("utf-8"))


def save_passport(run_dir: Path, data: dict) -> None:
    data["updated_at"] = now_iso()
    p = run_dir / "passport.json"
    fd, tmp_name = tempfile.mkstemp(dir=run_dir, prefix=".passport_", suffix=".tmp")
    tmp_p = Path(tmp_name)
    try:
        with os.fdopen(fd, "wb") as f:
            f.write((json.dumps(data, indent=2) + "\n").encode("utf-8"))
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp_p, p)
    except Exception:
        tmp_p.unlink(missing_ok=True)
        raise


def init_passport(run_dir: Path) -> dict:
    with _passport_lock(run_dir, exclusive=True):
        data = default_passport(run_dir)
        save_passport(run_dir, data)
        return data


def cmd_status(run_dir: Path, as_json: bool) -> int:
    with _passport_lock(run_dir, exclusive=False):
        data = load_passport(run_dir)
        manifest_p = run_dir / "manifest.json"
        editable_ids: list[str] = []
        if manifest_p.is_file():
            manifest = json.loads(manifest_p.read_bytes().decode("utf-8"))
            editable_ids = [s["id"] for s in manifest.get("sections", []) if s.get("editable")]

    completed = data.get("completed_sections", {})
    pending = [sid for sid in editable_ids if sid not in completed]
    summary = {
        **data,
        "editable_total": len(editable_ids),
        "completed_count": len(completed),
        "pending_sections": pending,
        "next_step": NEXT_STEP_HINTS.get(data.get("phase", ""), "Inspect manifest.json and resume."),
    }
    if as_json:
        print(json.dumps(summary, indent=2))
    else:
        print(f"=== Paper Architect Passport ({run_dir.name}) ===")
        print(f"Phase:      {data['phase']}")
        print(f"Profile:    venue={data.get('venue') or 'unset'} | archetype={data.get('archetype') or 'unset'} | spelling={data.get('spelling') or 'unset'}")
        bp_sha = data.get("blueprint_sha256")
        print(f"Blueprint:  {bp_sha[:12] + '...' if bp_sha else 'not locked yet'}")
        print(f"Sections:   {len(completed)}/{len(editable_ids)} editable completed | pending={len(pending)}")
        if pending and len(pending) <= 15:
            print(f"  Pending:  {', '.join(pending)}")
        elif pending:
            print(f"  Pending:  {', '.join(pending[:12])} (+{len(pending) - 12} more)")
        print(f"Audit:      {data.get('audit_verdict') or 'not run'} | renumbered={data.get('renumbered')} | applied={data.get('applied')}")
        print(f"Next step:  {summary['next_step']}")
    return 0


def cmd_verify_resume(run_dir: Path) -> int:
    with _passport_lock(run_dir, exclusive=False):
        data = load_passport(run_dir)
    manifest_p = run_dir / "manifest.json"
    if not manifest_p.is_file():
        print(f"RESUME FAIL: manifest.json missing in {run_dir}", file=sys.stderr)
        return 1
    manifest = json.loads(manifest_p.read_bytes().decode("utf-8"))

    issues: list[str] = []
    # Check live source files still match baseline (unless already applied)
    if not data.get("applied"):
        for src in manifest.get("sources", []):
            target = Path(src["original_path"])
            if src.get("is_new"):
                if target.exists():
                    issues.append(f"New source target already exists on disk: {target}")
            elif target.exists():
                cur = sha256_file(target)
                if cur != src.get("baseline_sha256"):
                    issues.append(
                        f"Live file modified externally since Phase 0: {target} "
                        f"(baseline {str(src.get('baseline_sha256'))[:12]}..., current {cur[:12]}...)"
                    )
            else:
                issues.append(f"Live source file missing on disk: {target}")

    # Check approved Blueprint hasn't silently drifted
    bp_sha = data.get("blueprint_sha256")
    bp_p = run_dir / "MASTER_BLUEPRINT.md"
    if bp_sha:
        if not bp_p.is_file():
            issues.append("Locked MASTER_BLUEPRINT.md is missing.")
        elif sha256_file(bp_p) != bp_sha:
            issues.append("MASTER_BLUEPRINT.md changed since Gate 2 lock; re-confirm with user before resuming.")

    if issues:
        for iss in issues:
            print(f"RESUME BLOCKED: {iss}", file=sys.stderr)
        return 1

    print(f"RESUME OK: phase={data['phase']} | {len(data.get('completed_sections', {}))} section(s) checkpointed | live baselines intact.")
    return 0


def main() -> int:
    for _stream in (sys.stdout, sys.stderr):
        if hasattr(_stream, "reconfigure"):
            try:
                _stream.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass
    ap = argparse.ArgumentParser(description="Resumable checkpoint passport CLI for paper-architect.")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_init = sub.add_parser("init", help="Initialize passport.json")
    p_init.add_argument("--run-dir", required=True)

    p_st = sub.add_parser("status", help="Show current checkpoint phase and remaining sections")
    p_st.add_argument("--run-dir", required=True)
    p_st.add_argument("--json", action="store_true")

    p_vr = sub.add_parser("verify-resume", help="Verify live baselines & Blueprint integrity before resuming")
    p_vr.add_argument("--run-dir", required=True)

    p_sp = sub.add_parser("set-phase", help="Advance phase checkpoint and update metadata locks")
    p_sp.add_argument("--run-dir", required=True)
    p_sp.add_argument("--phase", required=True, choices=VALID_PHASES)
    p_sp.add_argument("--venue", default=None)
    p_sp.add_argument("--archetype", default=None)
    p_sp.add_argument("--spelling", default=None)
    p_sp.add_argument("--renumber-policy", default=None)
    p_sp.add_argument("--blueprint-path", default=None, help="Hash and lock MASTER_BLUEPRINT.md")
    p_sp.add_argument("--renumbered", action="store_true")
    p_sp.add_argument("--audit-verdict", default=None, choices=("PASS", "FAIL"))

    p_ms = sub.add_parser("mark-section", help="Checkpoint one completed section")
    p_ms.add_argument("--run-dir", required=True)
    p_ms.add_argument("--section", required=True, help="Section ID from manifest.json")
    p_ms.add_argument("--agent", required=True)

    args = ap.parse_args()
    run_dir = Path(args.run_dir).resolve()

    if args.cmd == "init":
        init_passport(run_dir)
        print(f"Initialized {run_dir / 'passport.json'}")
        return 0

    if args.cmd == "status":
        return cmd_status(run_dir, as_json=args.json)

    if args.cmd == "verify-resume":
        return cmd_verify_resume(run_dir)

    if args.cmd == "set-phase":
        with _passport_lock(run_dir, exclusive=True):
            data = load_passport(run_dir)
            data["phase"] = args.phase
            if args.venue is not None:
                data["venue"] = args.venue
            if args.archetype is not None:
                data["archetype"] = args.archetype
            if args.spelling is not None:
                data["spelling"] = args.spelling
            if args.renumber_policy is not None:
                data["renumber_policy"] = args.renumber_policy
            if args.blueprint_path:
                bp = Path(args.blueprint_path).resolve()
                if not bp.is_file():
                    print(f"ERROR: blueprint file not found: {bp}", file=sys.stderr)
                    return 1
                data["blueprint_sha256"] = sha256_file(bp)
            if args.renumbered:
                data["renumbered"] = True
            if args.audit_verdict is not None:
                data["audit_verdict"] = args.audit_verdict
            if args.phase == "applied":
                data["applied"] = True
            save_passport(run_dir, data)
        print(f"PASSPORT UPDATED: phase={args.phase}")
        return 0

    if args.cmd == "mark-section":
        manifest_p = run_dir / "manifest.json"
        sec_sha = None
        if manifest_p.is_file():
            manifest = json.loads(manifest_p.read_bytes().decode("utf-8"))
            match = next((s for s in manifest.get("sections", []) if s["id"] == args.section), None)
            if match is None:
                print(f"ERROR: unknown section ID '{args.section}' (not in manifest.json).", file=sys.stderr)
                return 1
            sp = run_dir / match["file"]
            if sp.is_file():
                sec_sha = sha256_file(sp)
        with _passport_lock(run_dir, exclusive=True):
            data = load_passport(run_dir)
            data.setdefault("completed_sections", {})[args.section] = {
                "agent": args.agent,
                "sha256": sec_sha,
                "updated_at": now_iso(),
            }
            save_passport(run_dir, data)
        print(f"CHECKPOINTED SECTION: {args.section} (agent={args.agent})")
        return 0

    return 0


if __name__ == "__main__":
    sys.exit(main())
