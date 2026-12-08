#!/usr/bin/env python3
"""
Resumable Material Passport / Checkpoint State CLI (`passport.json`) for `paper-architect`.

Tracks current phase, venue/archetype/spelling/restructuring locks, Blueprint SHA-256,
completed section IDs (with agent & file SHA-256), renumbering status, and
Phase 4 audit verdict so interrupted or multi-session runs can resume cleanly
from the exact last completed step.

Uses `fcntl.flock` + atomic `os.replace()` for concurrency safety.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import _pa_shared as ps

VALID_RUN_MODES = (
    "architecture",
    "surgical",
    "audit-only",
)

VALID_PHASES = (
    "phase_0_split_done",
    "audit_complete",
    "surgical_defects_logged",
    "surgical_gate_approved",
    "surgical_edits_done",
    "gate_1_confirmed",
    "phase_1_blueprint_ready",
    "gate_2_approved",
    "phase_2_wave1a_done",
    "phase_2_wave1b_done",
    "phase_2_wave2_done",
    "phase_3_coherence_done",
    "phase_3_staged_locked",
    "applied",
)

VALID_RESTRUCTURE_MODES = (
    "spine-locked",
    "merge-and-demote",
    "full-rearchitecture",
)

VALID_FIGURE_RENUMBER_POLICIES = (
    "locked",
    "allowed",
)

NEXT_STEP_HINTS = {
    "phase_0_split_done": "Present Gate 1 (manuscript_map.md + reverse_outline_baseline.md) to user.",
    "audit_complete": "Read-only audit complete. Share Defect Register & diagnostics with user (zero files modified).",
    "surgical_defects_logged": "Present ranked Defect Register (Gate 2) to user, record decisions via defect_register.py decide, and lock via --phase surgical_gate_approved --lock-approved-defects.",
    "surgical_gate_approved": "Launch surgical-editor on staged/ for approved D-IDs only (Unified Surgical + Phrasing Pass), then verify scope via defect_register.py check-scope.",
    "surgical_edits_done": "Run defect_register.py check-scope, optional renumber_manuscript.py, assemble_manuscript.py --write-audit-hashes, and --stage-verify-shadow.",
    "gate_1_confirmed": "Launch Phase 1 Wave 1 Diagnosis & Peer Negotiation.",
    "phase_1_blueprint_ready": "Present Gate 2 (MASTER_BLUEPRINT.md + Transfer Ledger) to user.",
    "gate_2_approved": "Run Wave 1A (Results sections; skip sections already in completed_sections).",
    "phase_2_wave1a_done": "Run Wave 1B (Abstract, Intro, Discussion).",
    "phase_2_wave1b_done": "Run Wave 2 (Methods, Supplement, References; skip completed_sections).",
    "phase_2_wave2_done": "Assemble staged files and wake chief-editor for Phase 3 coherence + Reverse Outline diff.",
    "phase_3_coherence_done": "Run approved renumber_manuscript.py (if any), --write-audit-hashes, and stage verify_shadow/.",
    "phase_3_staged_locked": "Spawn Phase 4 read-only integrity-auditor (Layers A/B/C), then apply staged outputs.",
    "applied": "Completed! Proceed to /paper-polish using the Final Editorial Report Handoff Block.",
}


def _next_step_hint(run_mode: str, phase: str) -> str:
    if run_mode == "audit-only":
        if phase == "phase_0_split_done":
            return "Run holistic read-only audit, register findings via defect_register.py add, and set --phase audit_complete."
    elif run_mode == "surgical":
        if phase == "phase_0_split_done":
            return "Present Gate 1 (manuscript_map.md + reverse_outline_baseline.md) and launch holistic defect-auditor."
        if phase == "gate_1_confirmed":
            return "Launch holistic defect-auditor to log ranked D-IDs in defect_register.py."
        if phase == "phase_3_staged_locked":
            return "Run read-only integrity-auditor (Hard Invariants + audit_numbers + defect_register.py verify --mark-verified), then apply staged/ outputs."
        if phase == "applied":
            return "Completed! Unified Surgical + Phrasing Pass applied (no redundant /paper-polish needed unless targeting untouched paragraphs)."
    return NEXT_STEP_HINTS.get(phase, "Inspect manifest.json and resume.")


def _passport_lock(run_dir: Path, exclusive: bool):
    return ps.file_lock(run_dir / ".passport.lock", exclusive=exclusive)


def default_passport(run_dir: Path, run_mode: str = "architecture") -> dict:
    if run_mode not in VALID_RUN_MODES:
        raise ValueError(f"Invalid run_mode {run_mode!r}; expected one of {VALID_RUN_MODES}.")
    ts = ps.now_iso()
    return {
        "version": 1,
        "run_dir": str(run_dir),
        "run_mode": run_mode,
        "phase": "phase_0_split_done",
        "venue": None,
        "archetype": None,
        "spelling": None,
        "renumber_policy": None,
        "restructure_mode": None,
        "figure_renumber_policy": None,
        "blueprint_file": None,
        "blueprint_sha256": None,
        "approved_defect_ids": [],
        "completed_sections": {},
        "renumbered": False,
        "audit_verdict": None,
        "applied": False,
        "backup_dir": None,
        "backup_history": [],
        "created_at": ts,
        "updated_at": ts,
    }


def load_passport(run_dir: Path) -> dict:
    p = run_dir / "passport.json"
    if not p.is_file():
        return default_passport(run_dir)
    return ps.load_json(p)


def save_passport(run_dir: Path, data: dict) -> None:
    data["updated_at"] = ps.now_iso()
    ps.save_json_atomic(run_dir / "passport.json", data)


def init_passport(run_dir: Path, overwrite: bool = False, run_mode: str = "architecture") -> dict:
    with _passport_lock(run_dir, exclusive=True):
        p = run_dir / "passport.json"
        if p.exists() and not overwrite:
            raise FileExistsError(f"passport.json already exists in {run_dir} (pass --overwrite to reset).")
        data = default_passport(run_dir, run_mode=run_mode)
        save_passport(run_dir, data)
        return data


def _summarize_defects(run_dir: Path) -> dict[str, int] | None:
    reg_p = run_dir / "defect_register.json"
    if not reg_p.is_file():
        return None
    try:
        import defect_register as dr
        reg = dr.load_register(run_dir)
    except Exception:
        try:
            reg = ps.load_json(reg_p)
        except Exception:
            return None
    counts = {
        "total": 0,
        "proposed": 0,
        "approved": 0,
        "rejected": 0,
        "fixed": 0,
        "verified": 0,
    }
    for d in reg.get("defects", []):
        counts["total"] += 1
        st = str(d.get("status", "proposed"))
        if st in counts:
            counts[st] += 1
    return counts


def _active_approved_defect_ids(run_dir: Path) -> list[str]:
    """Return all defect IDs currently in Gate-approved states (`approved`, `fixed`, `verified`)."""
    import defect_register as dr
    reg = dr.load_register(run_dir)
    ids: list[str] = []
    seen: set[str] = set()
    for d in reg.get("defects", []):
        if d.get("status") in ("approved", "fixed", "verified"):
            did = str(d.get("id", ""))
            if did and did not in seen:
                seen.add(did)
                ids.append(did)
    return ids


def cmd_status(run_dir: Path, as_json: bool) -> int:
    if not (run_dir / "passport.json").is_file():
        print(f"ERROR: passport.json not found in {run_dir} (run `passport.py init --run-dir ...` first).", file=sys.stderr)
        return 1
    with _passport_lock(run_dir, exclusive=False):
        data = load_passport(run_dir)
        manifest_p = run_dir / "manifest.json"
        manifest: dict | None = None
        editable_ids: list[str] = []
        if manifest_p.is_file():
            manifest = ps.load_json(manifest_p)
            editable_ids = [s["id"] for s in manifest.get("sections", []) if s.get("editable")]

    run_mode = data.get("run_mode") or (manifest.get("run_mode") if manifest else None) or "architecture"
    approved_ids = list(data.get("approved_defect_ids") or [])
    defect_counts = _summarize_defects(run_dir)

    completed = data.get("completed_sections", {})
    completed_editable = [sid for sid in editable_ids if sid in completed] if editable_ids else list(completed)
    pending = [sid for sid in editable_ids if sid not in completed]
    staged_total = 0
    staged_present = 0
    if manifest is not None and run_mode == "surgical":
        for src in manifest.get("sources", []):
            st_rel = src.get("staged_file") or src.get("assembled_file")
            if st_rel:
                staged_total += 1
                if (run_dir / st_rel).is_file():
                    staged_present += 1

    summary = {
        **data,
        "run_mode": run_mode,
        "approved_defect_ids": approved_ids,
        "defect_counts": defect_counts,
        "restructure_mode": data.get("restructure_mode"),
        "figure_renumber_policy": data.get("figure_renumber_policy"),
        "editable_total": len(editable_ids),
        "completed_count": len(completed_editable),
        "pending_sections": pending,
        "next_step": _next_step_hint(run_mode, data.get("phase", "")),
    }
    if run_mode == "surgical":
        summary["staged_total"] = staged_total
        summary["staged_present"] = staged_present

    if as_json:
        print(json.dumps(summary, indent=2))
    else:
        print(f"=== Paper Architect Passport ({run_dir.name}) ===")
        print(f"Mode:       {run_mode}")
        print(f"Phase:      {data['phase']}")
        print(
            f"Profile:    venue={data.get('venue') or 'unset'} | archetype={data.get('archetype') or 'unset'} "
            f"| spelling={data.get('spelling') or 'unset'} | renumber={data.get('renumber_policy') or 'unset'}"
        )
        if run_mode == "architecture":
            print(
                f"Structure:  restructure_mode={data.get('restructure_mode') or 'unset'} "
                f"| figure_renumber_policy={data.get('figure_renumber_policy') or 'unset'}"
            )
            bp_sha = data.get("blueprint_sha256")
            print(f"Blueprint:  {bp_sha[:12] + '...' if bp_sha else 'not locked yet'}")
            print(f"Sections:   {len(completed_editable)}/{len(editable_ids)} editable completed | pending={len(pending)}")
            if pending and len(pending) <= 15:
                print(f"  Pending:  {', '.join(pending)}")
            elif pending:
                print(f"  Pending:  {', '.join(pending[:12])} (+{len(pending) - 12} more)")
        elif run_mode == "surgical":
            print(f"Staged:     {staged_present}/{staged_total} whole-file staged/ copy(ies) present")
        else:
            print("Staged:     none (audit-only read-only mode)")
        if defect_counts is not None or approved_ids:
            dc = defect_counts or {"total": 0, "proposed": 0, "approved": 0, "rejected": 0, "fixed": 0, "verified": 0}
            locked_disp = ", ".join(approved_ids) if approved_ids else ("locked (0)" if data.get("approved_defects_locked") else "not locked")
            print(
                f"Defects:    total={dc['total']} (proposed={dc['proposed']}, approved={dc['approved']}, "
                f"fixed={dc['fixed']}, verified={dc['verified']}, rejected={dc['rejected']}) | locked={locked_disp}"
            )
        print(f"Audit:      {data.get('audit_verdict') or 'not run'} | renumbered={data.get('renumbered')} | applied={data.get('applied')}")
        if data.get("backup_dir"):
            hist = data.get("backup_history") or []
            extra_bk = f" (+{len(hist) - 1} earlier)" if len(hist) > 1 else ""
            print(f"Backup:     {data['backup_dir']}{extra_bk}")
        print(f"Next step:  {summary['next_step']}")
    return 0


def cmd_verify_resume(run_dir: Path) -> int:
    passport_p = run_dir / "passport.json"
    if not passport_p.is_file():
        print(f"RESUME FAIL: passport.json missing in {run_dir}", file=sys.stderr)
        return 1
    with _passport_lock(run_dir, exclusive=False):
        data = load_passport(run_dir)
    manifest_p = run_dir / "manifest.json"
    if not manifest_p.is_file():
        print(f"RESUME FAIL: manifest.json missing in {run_dir}", file=sys.stderr)
        return 1
    manifest = ps.load_json(manifest_p)

    issues: list[str] = []
    manifest_mode = manifest.get("run_mode", "architecture")
    passport_mode = data.get("run_mode")
    if passport_mode and manifest.get("run_mode") and passport_mode != manifest_mode:
        issues.append(
            f"Mode mismatch: passport.json run_mode='{passport_mode}' != manifest.json run_mode='{manifest_mode}'."
        )
    run_mode = passport_mode or manifest_mode
    if run_mode not in VALID_RUN_MODES:
        issues.append(f"Invalid run_mode '{run_mode}' in passport/manifest.")

    # Check live source files still match baseline (unless already applied)
    if not data.get("applied"):
        for src in manifest.get("sources", []):
            target = Path(src["original_path"])
            if src.get("is_new"):
                if target.exists():
                    issues.append(f"New source target already exists on disk: {target}")
            elif target.is_file():
                cur = ps.sha256_file(target)
                if cur != src.get("baseline_sha256"):
                    issues.append(
                        f"Live file modified externally since Phase 0: {target} "
                        f"(baseline {str(src.get('baseline_sha256'))[:12]}..., current {cur[:12]}...)"
                    )
            elif target.exists():
                issues.append(f"Live source path is not a regular file: {target}")
            else:
                issues.append(f"Live source file missing on disk: {target}")

    # Verify locked approved_defect_ids (enforced whenever defects were locked via --lock-approved-defects)
    locked_ids = list(data.get("approved_defect_ids") or [])
    defects_locked = bool(locked_ids) or bool(data.get("approved_defects_locked"))
    reg_p = run_dir / "defect_register.json"
    if defects_locked or run_mode in ("surgical", "audit-only"):
        if not reg_p.is_file():
            issues.append(f"defect_register.json missing in {run_dir} (required for run_mode='{run_mode}' / locked defects).")
        else:
            try:
                active_approved = _active_approved_defect_ids(run_dir)
                if defects_locked:
                    locked_set = set(locked_ids)
                    active_set = set(active_approved)
                    unauth = sorted(active_set - locked_set)
                    missing = sorted(locked_set - active_set)
                    if unauth:
                        issues.append(
                            f"Unauthorized defect(s) approved/fixed/verified after Gate lock: {', '.join(unauth)} "
                            f"(re-confirm with user and re-lock via --lock-approved-defects)."
                        )
                    if missing:
                        issues.append(
                            f"Locked approved defect(s) missing or unapproved in defect_register.json: {', '.join(missing)}."
                        )
            except Exception as exc:
                issues.append(f"Failed to read defect_register.json: {exc}")

    if run_mode == "audit-only":
        for src in manifest.get("sources", []):
            b_rel = src.get("baseline_file")
            if not b_rel or not (run_dir / b_rel).is_file():
                issues.append(f"Baseline snapshot missing in audit-only mode: {run_dir / str(b_rel)}")
        if issues:
            for iss in issues:
                print(f"RESUME BLOCKED: {iss}", file=sys.stderr)
            return 1
        dc = _summarize_defects(run_dir) or {"total": 0}
        print(f"RESUME OK: mode=audit-only | phase={data['phase']} | {dc['total']} defect(s) logged | live baselines intact.")
        return 0

    if run_mode == "surgical":
        missing_staged = False
        for src in manifest.get("sources", []):
            st_rel = src.get("staged_file") or src.get("assembled_file")
            if not st_rel:
                issues.append(f"Source '{src.get('id')}' has no staged_file in manifest.json.")
                missing_staged = True
                continue
            st_p = run_dir / st_rel
            if not st_p.is_file():
                issues.append(f"Staged file missing on disk: {st_p}")
                missing_staged = True
        if data.get("phase") == "phase_3_staged_locked" and not data.get("applied") and not missing_staged:
            import assemble_manuscript as am
            h_ok, h_err = am._verify_audit_hashes_if_present(run_dir, manifest, force=False)
            if not h_ok and h_err:
                issues.append(h_err)
        if issues:
            for iss in issues:
                print(f"RESUME BLOCKED: {iss}", file=sys.stderr)
            return 1
        print(
            f"RESUME OK: mode=surgical | phase={data['phase']} | "
            f"{len(locked_ids)} locked defect(s) | staged files & live baselines intact."
        )
        return 0

    # Architecture mode checks (unchanged)
    # Check approved Blueprint hasn't silently drifted
    bp_sha = data.get("blueprint_sha256")
    bp_stored = data.get("blueprint_file")
    bp_p = Path(bp_stored) if bp_stored else (run_dir / "MASTER_BLUEPRINT.md")
    if not bp_p.is_absolute():
        bp_p = run_dir / bp_p
    if bp_sha:
        if not bp_p.is_file():
            issues.append(f"Locked blueprint file is missing: {bp_p.name}")
        elif ps.sha256_file(bp_p) != bp_sha:
            issues.append(f"{bp_p.name} changed since Gate 2 lock; re-confirm with user before resuming.")

    # Verify checkpointed section files still exist (and match recorded SHA-256 prior to Phase 3/apply)
    check_section_hashes = (
        not data.get("applied")
        and data.get("phase") not in ("phase_3_coherence_done", "phase_3_staged_locked", "applied")
    )
    sec_by_id = {s["id"]: s for s in manifest.get("sections", [])}
    for sid, rec in sorted(data.get("completed_sections", {}).items()):
        s_meta = sec_by_id.get(sid)
        if s_meta is None:
            issues.append(f"Checkpointed section '{sid}' is no longer present in manifest.json.")
            continue
        sp = run_dir / s_meta["file"]
        if not sp.is_file():
            issues.append(f"Checkpointed section file missing on disk: {sp}")
        elif check_section_hashes and rec.get("sha256") and ps.sha256_file(sp) != rec["sha256"]:
            issues.append(
                f"Checkpointed section '{sid}' modified after mark-section "
                f"(recorded {rec['sha256'][:12]}..., current {ps.sha256_file(sp)[:12]}...)."
            )

    # In phase_3_staged_locked, verify staged assembled/ files exist AND match assembled_audit.sha256.json if present
    if data.get("phase") == "phase_3_staged_locked" and not data.get("applied"):
        import assemble_manuscript as am
        missing_asm = False
        for src in manifest.get("sources", []):
            asm_p = run_dir / src["assembled_file"]
            if not asm_p.is_file():
                issues.append(f"Staged assembled file missing in phase_3_staged_locked: {asm_p}")
                missing_asm = True
        if not missing_asm:
            h_ok, h_err = am._verify_audit_hashes_if_present(run_dir, manifest, force=False)
            if not h_ok and h_err:
                issues.append(h_err)

    if issues:
        for iss in issues:
            print(f"RESUME BLOCKED: {iss}", file=sys.stderr)
        return 1

    print(f"RESUME OK: phase={data['phase']} | {len(data.get('completed_sections', {}))} section(s) checkpointed | live baselines intact.")
    return 0


def main() -> int:
    ps.configure_utf8_stdio()
    ap = argparse.ArgumentParser(description="Resumable checkpoint passport CLI for paper-architect.")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_init = sub.add_parser("init", help="Initialize passport.json")
    p_init.add_argument("--run-dir", required=True)
    p_init.add_argument("--overwrite", action="store_true", help="Reset an existing passport.json")
    p_init.add_argument(
        "--run-mode",
        default=None,
        choices=VALID_RUN_MODES,
        help="Workflow run mode (architecture|surgical|audit-only; default: manifest run_mode or architecture)",
    )

    p_st = sub.add_parser("status", help="Show current checkpoint phase and remaining sections")
    p_st.add_argument("--run-dir", required=True)
    p_st.add_argument("--json", action="store_true")

    p_vr = sub.add_parser("verify-resume", help="Verify live baselines & Blueprint integrity before resuming")
    p_vr.add_argument("--run-dir", required=True)

    p_sp = sub.add_parser("set-phase", help="Advance phase checkpoint and update metadata locks")
    p_sp.add_argument("--run-dir", required=True)
    p_sp.add_argument("--phase", required=True, choices=VALID_PHASES)
    p_sp.add_argument(
        "--run-mode",
        default=None,
        choices=VALID_RUN_MODES,
        help="Set or update workflow run mode (architecture|surgical|audit-only)",
    )
    p_sp.add_argument("--venue", default=None)
    p_sp.add_argument("--archetype", default=None)
    p_sp.add_argument("--spelling", default=None)
    p_sp.add_argument("--renumber-policy", default=None)
    p_sp.add_argument(
        "--restructure-mode",
        default=None,
        choices=VALID_RESTRUCTURE_MODES,
        help="Gate-1 structural restructuring mode (spine-locked|merge-and-demote|full-rearchitecture)",
    )
    p_sp.add_argument(
        "--figure-renumber-policy",
        default=None,
        choices=VALID_FIGURE_RENUMBER_POLICIES,
        help="Gate-1 Main/ED Figure renumbering policy (locked|allowed)",
    )
    p_sp.add_argument("--blueprint-path", default=None, help="Hash and lock MASTER_BLUEPRINT.md")
    p_sp.add_argument(
        "--lock-approved-defects",
        action="store_true",
        help="Snapshot approved defect IDs from defect_register.json into passport.json for Gate-2 tamper detection",
    )
    p_sp.add_argument("--renumbered", action="store_true")
    p_sp.add_argument("--audit-verdict", default=None, choices=("PASS", "FAIL"))

    p_ms = sub.add_parser("mark-section", help="Checkpoint one or more completed sections")
    p_ms.add_argument("--run-dir", required=True)
    p_ms.add_argument("--section", required=True, help="Section ID (or comma-separated IDs) from manifest.json")
    p_ms.add_argument("--agent", required=True)

    args = ap.parse_args()
    run_dir = Path(args.run_dir).resolve()

    if args.cmd == "init":
        run_mode = args.run_mode
        if run_mode is None:
            manifest_p = run_dir / "manifest.json"
            if manifest_p.is_file():
                try:
                    m_mode = ps.load_json(manifest_p).get("run_mode")
                    if m_mode in VALID_RUN_MODES:
                        run_mode = m_mode
                except Exception:
                    pass
            if run_mode is None:
                run_mode = "architecture"
        try:
            init_passport(run_dir, overwrite=args.overwrite, run_mode=run_mode)
        except FileExistsError as exc:
            print(f"ERROR: {exc}", file=sys.stderr)
            return 1
        print(f"Initialized {run_dir / 'passport.json'} (run_mode={run_mode})")
        return 0

    if args.cmd == "status":
        return cmd_status(run_dir, as_json=args.json)

    if args.cmd == "verify-resume":
        return cmd_verify_resume(run_dir)

    if args.cmd == "set-phase":
        locked_defect_ids: list[str] | None = None
        if args.lock_approved_defects:
            reg_p = run_dir / "defect_register.json"
            if not reg_p.is_file():
                print(
                    f"ERROR: --lock-approved-defects requires defect_register.json in {run_dir}.",
                    file=sys.stderr,
                )
                return 1
            import defect_register as dr
            try:
                raw_ids = dr.get_approved_defect_ids(run_dir)
            except Exception as exc:
                print(f"ERROR: failed to read approved defect IDs from defect_register.json: {exc}", file=sys.stderr)
                return 1
            locked_defect_ids = list(dict.fromkeys(str(x) for x in raw_ids if str(x)))

        with _passport_lock(run_dir, exclusive=True):
            data = load_passport(run_dir)
            data["phase"] = args.phase
            if args.run_mode is not None:
                data["run_mode"] = args.run_mode
            elif "run_mode" not in data:
                data["run_mode"] = "architecture"
            if args.venue is not None:
                data["venue"] = args.venue
            if args.archetype is not None:
                data["archetype"] = args.archetype
            if args.spelling is not None:
                data["spelling"] = args.spelling
            if args.renumber_policy is not None:
                data["renumber_policy"] = args.renumber_policy
            if args.restructure_mode is not None:
                data["restructure_mode"] = args.restructure_mode
            if args.figure_renumber_policy is not None:
                data["figure_renumber_policy"] = args.figure_renumber_policy
            if args.blueprint_path:
                bp = Path(args.blueprint_path).resolve()
                if not bp.is_file():
                    print(f"ERROR: blueprint file not found: {bp}", file=sys.stderr)
                    return 1
                try:
                    data["blueprint_file"] = bp.relative_to(run_dir).as_posix()
                except ValueError:
                    data["blueprint_file"] = str(bp)
                data["blueprint_sha256"] = ps.sha256_file(bp)
            if locked_defect_ids is not None:
                data["approved_defect_ids"] = locked_defect_ids
                if not locked_defect_ids:
                    data["approved_defects_locked"] = True
                else:
                    data.pop("approved_defects_locked", None)
            if args.renumbered:
                data["renumbered"] = True
            if args.audit_verdict is not None:
                data["audit_verdict"] = args.audit_verdict
            data["applied"] = (args.phase == "applied")
            save_passport(run_dir, data)
        lock_note = f" | locked_defects={len(locked_defect_ids)}" if locked_defect_ids is not None else ""
        print(f"PASSPORT UPDATED: phase={args.phase}{lock_note}")
        return 0

    if args.cmd == "mark-section":
        sec_ids = [x.strip() for x in args.section.split(",") if x.strip()]
        if not sec_ids:
            print("ERROR: --section must specify at least one section ID.", file=sys.stderr)
            return 1
        manifest_p = run_dir / "manifest.json"
        if not manifest_p.is_file():
            print(f"ERROR: manifest.json missing in {run_dir}.", file=sys.stderr)
            return 1
        manifest = ps.load_json(manifest_p)
        m_mode = manifest.get("run_mode", "architecture")
        if m_mode != "architecture":
            print(
                f"ERROR: mark-section is only valid in 'architecture' mode (current run_mode='{m_mode}'). "
                f"In surgical mode, track defects with defect_register.py decide.",
                file=sys.stderr,
            )
            return 1
        sec_by_id = {s["id"]: s for s in manifest.get("sections", [])}
        sec_shas: dict[str, str] = {}
        for sid in sec_ids:
            match = sec_by_id.get(sid)
            if match is None:
                print(f"ERROR: unknown section ID '{sid}' (not in manifest.json).", file=sys.stderr)
                return 1
            sp = run_dir / match["file"]
            if not sp.is_file():
                print(f"ERROR: section file missing on disk for '{sid}': {sp}", file=sys.stderr)
                return 1
            sec_shas[sid] = ps.sha256_file(sp)
        with _passport_lock(run_dir, exclusive=True):
            data = load_passport(run_dir)
            ts = ps.now_iso()
            for sid in sec_ids:
                data.setdefault("completed_sections", {})[sid] = {
                    "agent": args.agent,
                    "sha256": sec_shas[sid],
                    "updated_at": ts,
                }
            save_passport(run_dir, data)
        print(f"CHECKPOINTED SECTION(S): {', '.join(sec_ids)} (agent={args.agent})")
        return 0

    return 0


if __name__ == "__main__":
    sys.exit(main())
