#!/usr/bin/env python3
"""
Concurrency-safe, section-verified Transfer Ledger CLI for `paper-architect`.

Tracks every cross-section result transfer (`move`, `demote_to_supp`,
`promote_to_main`, `copy_promote`) by immutable `T-ID`:
  - Uses `fcntl.flock` (`LOCK_EX` for writes, `LOCK_SH` for reads) and atomic
    `tempfile` + `os.fsync` + `os.replace` so parallel swarm workers calling
    `mark` simultaneously never lose updates or corrupt JSON.
  - Requires a non-empty verbatim `--excerpt` / `--excerpt-file` on `propose`
    (unless `--allow-empty-numbers` is explicitly passed for pure conceptual
    moves), validating `--from` and `--to` against `manifest.json`.
  - Records exact `Counter` multiplicities of numeric tokens from the excerpt.
  - Verifies arrival strictly inside the SPECIFIC target section file
    (`sections/<dst_sec>`), checking multiplicity counts (plus relaxed/higher-
    precision matches), verifying source retention for `copy_promote`, failing
    on undecided `proposed` transfers, and (when `--assembled` is passed) also
    verifying presence in the staged assembled target file.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
import time
from collections import Counter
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

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import audit_numbers as an
import check_integrity as ci

VALID_KINDS = ("move", "demote_to_supp", "promote_to_main", "copy_promote")


def now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


@contextmanager
def _ledger_lock(run_dir: Path, exclusive: bool):
    run_dir.mkdir(parents=True, exist_ok=True)
    lock_path = run_dir / ".transfer_ledger.lock"
    with open(lock_path, "a+b") as lf:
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


def load_ledger(run_dir: Path) -> dict:
    p = run_dir / "transfer_ledger.json"
    if not p.is_file():
        return {"version": 2, "transfers": []}
    return json.loads(p.read_bytes().decode("utf-8"))


def save_ledger(run_dir: Path, data: dict) -> None:
    run_dir.mkdir(parents=True, exist_ok=True)
    p = run_dir / "transfer_ledger.json"
    fd, tmp_name = tempfile.mkstemp(dir=run_dir, prefix=".transfer_ledger_", suffix=".tmp")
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


def extract_excerpt_counts(excerpt: str) -> dict[str, int]:
    if not excerpt.strip():
        return {}
    by_tok = an.extract_numbers_with_context(excerpt)
    return {tok: len(ctxs) for tok, ctxs in sorted(by_tok.items())}


def extract_excerpt_template_counts(excerpt: str) -> dict[str, int]:
    if not excerpt.strip():
        return {}
    return dict(sorted(ci.extract_template_tokens(excerpt).items()))


def _build_file_pool(file_path: Path) -> tuple[Counter, Counter, dict, Counter]:
    txt = file_path.read_bytes().decode("utf-8")
    by_tok = an.extract_numbers_with_context(txt)
    exact_cnt: Counter = Counter({t: len(ctxs) for t, ctxs in by_tok.items()})
    relaxed_cnt: Counter = Counter()
    for t, c in exact_cnt.items():
        relaxed_cnt[an.relaxed_key(t)] += c
    rounding_idx = an.build_supp_rounding_index(set(exact_cnt.keys()))
    tpl_cnt = ci.extract_template_tokens(txt)
    return exact_cnt, relaxed_cnt, rounding_idx, tpl_cnt


def _missing_tpl_tokens(req_tpl: dict[str, int], have_tpl: Counter) -> list[str]:
    missing: list[str] = []
    for tok, need in req_tpl.items():
        have = have_tpl.get(tok, 0)
        if have < need:
            missing.append(f"{tok} (need {need}, found {have})")
    return missing


def _missing_tokens_for_counts(
    req_counts: dict[str, int],
    exact_cnt: Counter,
    relaxed_cnt: Counter,
    rounding_idx: dict,
) -> list[str]:
    missing: list[str] = []
    for tok, need in req_counts.items():
        have = max(exact_cnt.get(tok, 0), relaxed_cnt.get(an.relaxed_key(tok), 0))
        if have < need:
            hp_matches = an.find_higher_precision_supp_matches(tok, rounding_idx)
            hp_total = sum(exact_cnt.get(m, 0) for m in hp_matches)
            have = max(have, hp_total)
        if have < need:
            missing.append(f"{tok} (need {need}, found {have})")
    return missing


def verify_ledger(
    run_dir: Path,
    use_assembled: bool = False,
    ignore_proposed: bool = False,
) -> tuple[bool, list[str]]:
    with _ledger_lock(run_dir, exclusive=False):
        ledger = load_ledger(run_dir)
        manifest_p = run_dir / "manifest.json"
        if not manifest_p.is_file():
            return False, [f"ERROR: manifest.json missing in {run_dir}"]
        manifest = json.loads(manifest_p.read_bytes().decode("utf-8"))
        sec_by_id = {s["id"]: s for s in manifest["sections"]}
        src_by_id = {s["id"]: s for s in manifest["sources"]}

        transfers = ledger.get("transfers", [])
        proposed = [t for t in transfers if t.get("status") == "proposed"]
        approved = [t for t in transfers if t.get("status") == "approved"]

        msgs: list[str] = []
        ok = True

        if proposed and not ignore_proposed:
            ok = False
            ids_s = ", ".join(t["id"] for t in proposed)
            msgs.append(f"LEDGER FAIL: {len(proposed)} undecided 'proposed' transfer(s) remain ({ids_s}); approve or reject all before verifying.")

        if not approved:
            if ok:
                msgs.append("LEDGER OK: 0 approved transfers to verify.")
            return ok, msgs

        pool_cache: dict[str, tuple[Counter, Counter, dict, Counter]] = {}

        def get_pool(file_path: Path) -> tuple[Counter, Counter, dict, Counter]:
            key = str(file_path)
            if key not in pool_cache:
                pool_cache[key] = _build_file_pool(file_path)
            return pool_cache[key]

        for t in approved:
            tid = t["id"]
            kind = t["kind"]
            src_sec = t["source_section"]
            dst_sec = t["target_section"]
            t_ok = True

            # 1. Handoff confirmation checks
            if kind != "copy_promote" and not t.get("sent_by"):
                ok = t_ok = False
                msgs.append(f"LEDGER FAIL [{tid}]: approved {kind} ({src_sec} -> {dst_sec}) NOT marked SENT.")
            if not t.get("received_by"):
                ok = t_ok = False
                msgs.append(f"LEDGER FAIL [{tid}]: approved {kind} ({src_sec} -> {dst_sec}) NOT marked RECEIVED.")

            # 2. Target section existence check (always required, even for 0-number conceptual transfers)
            if dst_sec not in sec_by_id:
                ok = t_ok = False
                msgs.append(f"LEDGER FAIL [{tid}]: target section ID '{dst_sec}' does not exist in manifest.json.")
                continue
            dst_sec_path = run_dir / sec_by_id[dst_sec]["file"]
            if not dst_sec_path.is_file():
                ok = t_ok = False
                msgs.append(f"LEDGER FAIL [{tid}]: target section file missing on disk: {dst_sec_path}")
                continue

            # Build required token counts (backwards-compatible with v1 extracted_numbers list)
            req_counts: dict[str, int] = t.get("extracted_number_counts") or {
                tok: 1 for tok in t.get("extracted_numbers", [])
            }
            req_tpl: dict[str, int] = t.get("extracted_template_tokens") or {}

            # 3. Verify arrival strictly inside target section file
            if req_counts or req_tpl:
                d_ex, d_rel, d_idx, d_tpl = get_pool(dst_sec_path)
                missing_sec = _missing_tokens_for_counts(req_counts, d_ex, d_rel, d_idx) if req_counts else []
                missing_sec.extend(_missing_tpl_tokens(req_tpl, d_tpl) if req_tpl else [])
                if missing_sec:
                    ok = t_ok = False
                    msgs.append(
                        f"LEDGER FAIL [{tid}]: {len(missing_sec)} transferred numeric/template token(s) missing in "
                        f"target section '{dst_sec}' ({dst_sec_path.name}): {missing_sec}"
                    )

                # If --assembled, ALSO verify presence in the assembled file containing dst_sec
                if use_assembled:
                    dst_src_id = sec_by_id[dst_sec]["source_id"]
                    asm_path = run_dir / src_by_id[dst_src_id]["assembled_file"]
                    if not asm_path.is_file():
                        ok = t_ok = False
                        msgs.append(f"LEDGER FAIL [{tid}]: assembled target file missing: {asm_path}")
                    else:
                        a_ex, a_rel, a_idx, a_tpl = get_pool(asm_path)
                        missing_asm = _missing_tokens_for_counts(req_counts, a_ex, a_rel, a_idx) if req_counts else []
                        missing_asm.extend(_missing_tpl_tokens(req_tpl, a_tpl) if req_tpl else [])
                        if missing_asm:
                            ok = t_ok = False
                            msgs.append(
                                f"LEDGER FAIL [{tid}]: {len(missing_asm)} transferred numeric/template token(s) missing in "
                                f"assembled file '{asm_path.name}': {missing_asm}"
                            )

                # 4. For copy_promote, verify source section retained copied provenance intact
                if kind == "copy_promote":
                    if src_sec in sec_by_id:
                        src_sec_path = run_dir / sec_by_id[src_sec]["file"]
                        if src_sec_path.is_file():
                            s_ex, s_rel, s_idx, s_tpl = get_pool(src_sec_path)
                            missing_src = _missing_tokens_for_counts(req_counts, s_ex, s_rel, s_idx) if req_counts else []
                            missing_src.extend(_missing_tpl_tokens(req_tpl, s_tpl) if req_tpl else [])
                            if missing_src:
                                ok = t_ok = False
                                msgs.append(
                                    f"LEDGER FAIL [{tid}]: copy_promote deleted provenance from source '{src_sec}': {missing_src}"
                                )

            if t_ok:
                msgs.append(
                    f"LEDGER OK [{tid}]: {kind} {src_sec} -> {dst_sec} "
                    f"({sum(req_counts.values())} token occurrence(s) across {len(req_counts)} unique number(s) verified, "
                    f"sent={t.get('sent_by')}, received={t.get('received_by')})"
                )

        return ok, msgs


def render_markdown(run_dir: Path) -> str:
    with _ledger_lock(run_dir, exclusive=False):
        ledger = load_ledger(run_dir)
    transfers = ledger.get("transfers", [])
    if not transfers:
        return "_No cross-section transfers recorded._\n"
    lines = [
        "| T-ID | Kind | Source | Target | Status | Sent By | Received By | Numbers | Summary |",
        "|---|---|---|---|---|---|---|---:|---|",
    ]
    for t in transfers:
        summary_esc = " ".join(t["summary"].splitlines()).replace("|", "\\|")
        n_nums = len(t.get("extracted_number_counts") or t.get("extracted_numbers", []))
        lines.append(
            f"| `{t['id']}` | `{t['kind']}` | `{t['source_section']}` | `{t['target_section']}` | "
            f"**{t['status']}** | {t.get('sent_by') or '—'} | {t.get('received_by') or '—'} | "
            f"{n_nums} | {summary_esc} |"
        )
    return "\n".join(lines) + "\n"


def main() -> int:
    for _stream in (sys.stdout, sys.stderr):
        if hasattr(_stream, "reconfigure"):
            try:
                _stream.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass
    ap = argparse.ArgumentParser(description="Concurrency-safe Transfer Ledger CLI for paper-architect.")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_init = sub.add_parser("init", help="Initialize empty transfer_ledger.json")
    p_init.add_argument("--run-dir", required=True)

    p_prop = sub.add_parser("propose", help="Propose a cross-section transfer")
    p_prop.add_argument("--run-dir", required=True)
    p_prop.add_argument("--id", required=True, help="Unique transfer ID, e.g. T01")
    p_prop.add_argument("--kind", required=True, choices=VALID_KINDS)
    p_prop.add_argument("--from", dest="source_section", required=True)
    p_prop.add_argument("--to", dest="target_section", required=True)
    p_prop.add_argument("--summary", required=True)
    p_prop.add_argument("--excerpt", default=None, help="Verbatim source text being transferred")
    p_prop.add_argument("--excerpt-file", default=None, help="Path to file containing verbatim excerpt")
    p_prop.add_argument("--allow-empty-numbers", action="store_true", help="Explicitly allow empty/0-number conceptual transfers")
    p_prop.add_argument(
        "--allow-new-target",
        action="store_true",
        help="Allow --to to reference a planned new section ID not yet in manifest.json (must be created via manifest_ops.py before approval)",
    )
    p_prop.add_argument("--display-items", default="", help="Comma-separated affected display items (optional)")
    p_prop.add_argument("--proposer", default="chief-editor")

    p_dec = sub.add_parser("decide", help="Approve or reject a proposed transfer")
    p_dec.add_argument("--run-dir", required=True)
    p_dec.add_argument("--id", required=True)
    p_dec.add_argument("--status", required=True, choices=("approved", "rejected"))
    p_dec.add_argument("--note", default="")

    p_mark = sub.add_parser("mark", help="Record SENT or RECEIVED handoff confirmation")
    p_mark.add_argument("--run-dir", required=True)
    p_mark.add_argument("--id", required=True)
    p_mark.add_argument("--event", required=True, choices=("sent", "received"))
    p_mark.add_argument("--agent", required=True)

    p_ver = sub.add_parser("verify", help="Verify all approved transfers completed losslessly in target sections")
    p_ver.add_argument("--run-dir", required=True)
    p_ver.add_argument("--assembled", action="store_true", help="Also verify arrival in staged assembled/ files")
    p_ver.add_argument("--ignore-proposed", action="store_true", help="Do not fail on undecided 'proposed' entries")

    p_ren = sub.add_parser("render", help="Render Transfer Ledger as a Markdown table")
    p_ren.add_argument("--run-dir", required=True)

    args = ap.parse_args()
    run_dir = Path(args.run_dir).resolve()

    if args.cmd == "init":
        with _ledger_lock(run_dir, exclusive=True):
            save_ledger(run_dir, {"version": 2, "transfers": []})
        print(f"Initialized {run_dir / 'transfer_ledger.json'}")
        return 0

    if args.cmd == "propose":
        excerpt = ""
        if args.excerpt_file:
            excerpt = Path(args.excerpt_file).read_bytes().decode("utf-8")
        elif args.excerpt is not None:
            excerpt = args.excerpt
        if not excerpt.strip() and not args.allow_empty_numbers:
            print(
                "ERROR: --excerpt or --excerpt-file is required (pass --allow-empty-numbers only for pure conceptual moves).",
                file=sys.stderr,
            )
            return 1

        with _ledger_lock(run_dir, exclusive=True):
            manifest_p = run_dir / "manifest.json"
            if manifest_p.is_file():
                manifest = json.loads(manifest_p.read_bytes().decode("utf-8"))
                valid_ids = {s["id"] for s in manifest["sections"]}
                if args.source_section not in valid_ids:
                    print(f"ERROR: unknown --from section ID '{args.source_section}' (not in manifest.json).", file=sys.stderr)
                    return 1
                if args.target_section not in valid_ids and not args.allow_new_target:
                    print(
                        f"ERROR: unknown --to section ID '{args.target_section}' (not in manifest.json; "
                        f"pass --allow-new-target if this section will be created via manifest_ops.py at Gate 2).",
                        file=sys.stderr,
                    )
                    return 1

            ledger = load_ledger(run_dir)
            if any(t["id"] == args.id for t in ledger["transfers"]):
                print(f"ERROR: transfer ID '{args.id}' already exists.", file=sys.stderr)
                return 1
            num_counts = extract_excerpt_counts(excerpt)
            tpl_counts = extract_excerpt_template_counts(excerpt)
            rec = {
                "id": args.id,
                "kind": args.kind,
                "source_section": args.source_section,
                "target_section": args.target_section,
                "summary": args.summary,
                "proposer": args.proposer,
                "status": "proposed",
                "decision_note": "",
                "display_items": [x.strip() for x in args.display_items.split(",") if x.strip()],
                "verbatim_excerpt": excerpt,
                "extracted_numbers": sorted(num_counts.keys()),
                "extracted_number_counts": num_counts,
                "extracted_template_tokens": tpl_counts,
                "sent_by": None,
                "sent_at": None,
                "received_by": None,
                "received_at": None,
                "created_at": now_iso(),
            }
            ledger["transfers"].append(rec)
            save_ledger(run_dir, ledger)
        print(
            f"Proposed {args.id} ({args.kind}: {args.source_section} -> {args.target_section}; "
            f"{len(num_counts)} unique numeric token(s), {sum(num_counts.values())} occurrence(s))"
        )
        return 0

    if args.cmd == "decide":
        with _ledger_lock(run_dir, exclusive=True):
            ledger = load_ledger(run_dir)
            for t in ledger["transfers"]:
                if t["id"] == args.id:
                    if args.status == "approved":
                        manifest_p = run_dir / "manifest.json"
                        if manifest_p.is_file():
                            manifest = json.loads(manifest_p.read_bytes().decode("utf-8"))
                            valid_ids = {s["id"] for s in manifest["sections"]}
                            if t["source_section"] not in valid_ids:
                                print(
                                    f"ERROR: cannot approve transfer '{args.id}': source section '{t['source_section']}' "
                                    f"is not in manifest.json.",
                                    file=sys.stderr,
                                )
                                return 1
                            if t["target_section"] not in valid_ids:
                                print(
                                    f"ERROR: cannot approve transfer '{args.id}': target section '{t['target_section']}' "
                                    f"is not in manifest.json yet. Run manifest_ops.py add-source / add-section first.",
                                    file=sys.stderr,
                                )
                                return 1
                    t["status"] = args.status
                    t["decision_note"] = args.note
                    save_ledger(run_dir, ledger)
                    print(f"Transfer {args.id} marked {args.status}.")
                    return 0
        print(f"ERROR: transfer ID '{args.id}' not found.", file=sys.stderr)
        return 1

    if args.cmd == "mark":
        with _ledger_lock(run_dir, exclusive=True):
            ledger = load_ledger(run_dir)
            for t in ledger["transfers"]:
                if t["id"] == args.id:
                    if t["status"] != "approved":
                        print(f"ERROR: transfer '{args.id}' has status '{t['status']}', expected 'approved'.", file=sys.stderr)
                        return 1
                    if args.event == "sent":
                        t["sent_by"] = args.agent
                        t["sent_at"] = now_iso()
                    else:
                        t["received_by"] = args.agent
                        t["received_at"] = now_iso()
                    save_ledger(run_dir, ledger)
                    print(f"Transfer {args.id} marked {args.event.upper()} by {args.agent}.")
                    return 0
        print(f"ERROR: transfer ID '{args.id}' not found.", file=sys.stderr)
        return 1

    if args.cmd == "verify":
        ok, msgs = verify_ledger(
            run_dir,
            use_assembled=args.assembled,
            ignore_proposed=args.ignore_proposed,
        )
        for m in msgs:
            print(m)
        return 0 if ok else 1

    if args.cmd == "render":
        print(render_markdown(run_dir), end="")
        return 0

    return 0


if __name__ == "__main__":
    sys.exit(main())
