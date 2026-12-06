#!/usr/bin/env python3
"""
Concurrency-safe, section-verified Transfer Ledger CLI for `paper-architect`.

Tracks every cross-section result transfer (`move`, `demote_to_supp`,
`promote_to_main`, `copy_promote`, `cut_to_archive`) by immutable `T-ID`:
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
import re
import sys
from collections import Counter
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import _pa_shared as ps
import audit_numbers as an
import check_integrity as ci

VALID_KINDS = ("move", "demote_to_supp", "promote_to_main", "copy_promote", "cut_to_archive")


def _ledger_lock(run_dir: Path, exclusive: bool):
    return ps.file_lock(run_dir / ".transfer_ledger.lock", exclusive=exclusive)


def load_ledger(run_dir: Path) -> dict:
    p = run_dir / "transfer_ledger.json"
    if not p.is_file():
        return {"version": 2, "transfers": []}
    return ps.load_json(p)


def save_ledger(run_dir: Path, data: dict) -> None:
    ps.save_json_atomic(run_dir / "transfer_ledger.json", data)


def extract_excerpt_counts(excerpt: str) -> dict[str, int]:
    if not excerpt.strip():
        return {}
    by_tok = an.extract_numbers_with_context(excerpt)
    return {tok: len(ctxs) for tok, ctxs in sorted(by_tok.items())}


def extract_excerpt_template_counts(excerpt: str) -> dict[str, int]:
    if not excerpt.strip():
        return {}
    return dict(sorted(ci.extract_template_tokens(excerpt).items()))


def _req_number_counts(t: dict) -> dict[str, int]:
    """Return required numeric token multiplicity map (backwards-compatible with v1 extracted_numbers list)."""
    return t.get("extracted_number_counts") or {tok: 1 for tok in t.get("extracted_numbers", [])}


def _validate_transfer_endpoints(
    kind: str,
    src_sec: str,
    dst_sec: str,
    sec_by_id: dict[str, dict],
    src_by_id: dict[str, dict],
    allow_new_target: bool = False,
    check_source: bool = True,
) -> str | None:
    """Validate transfer endpoints, editability, and archive-kind compatibility. Returns error message or None."""
    if src_sec == dst_sec:
        return f"self-transfer rejected (--from and --to are both '{src_sec}')."
    if check_source and src_sec not in sec_by_id:
        return f"unknown source section ID '{src_sec}' (not in manifest.json)."
    if dst_sec not in sec_by_id:
        if allow_new_target:
            return None
        return (
            f"unknown target section ID '{dst_sec}' (not in manifest.json; "
            f"run manifest_ops.py add-source / add-section first or pass --allow-new-target on propose)."
        )
    dst_meta = sec_by_id[dst_sec]
    if dst_meta.get("editable") is False:
        return f"target section '{dst_sec}' is read-only (editable=False) and cannot receive transfers."
    dst_kind = src_by_id.get(dst_meta["source_id"], {}).get("kind", "unknown")
    if kind == "cut_to_archive" and dst_kind != "archive":
        return f"cut_to_archive target '{dst_sec}' must belong to an archive source (kind='archive'), not '{dst_kind}'."
    if kind != "cut_to_archive" and dst_kind == "archive":
        return f"non-cut transfer kind '{kind}' cannot target archive section '{dst_sec}' (use cut_to_archive)."
    return None


def _build_file_pool(file_path: Path, is_archive: bool = False) -> tuple[Counter, Counter, dict, Counter]:
    txt = ps.read_utf8_exact(file_path)
    if is_archive:
        txt = an._ARCHIVE_DATE_META_RE.sub(" ", txt)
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
    # Group requirements by format-invariant relaxed_key so `84.2%` + `84.20%` demands 2 occurrences,
    # and sum disjoint higher-precision matches (e.g. `84.2%` once + `84.21%` once = 2 occurrences).
    req_by_rk: Counter = Counter()
    rk_rep_toks: dict[str, list[str]] = {}
    for tok, need in req_counts.items():
        rk = an.relaxed_key(tok)
        req_by_rk[rk] += need
        rk_rep_toks.setdefault(rk, []).append(tok)

    missing: list[str] = []
    for rk, need in req_by_rk.items():
        reps = rk_rep_toks[rk]
        have = relaxed_cnt.get(rk, 0)
        if have < need:
            hp_seen: set[str] = set()
            for tok in reps:
                for m in an.find_higher_precision_supp_matches(tok, rounding_idx):
                    if an.relaxed_key(m) != rk:
                        hp_seen.add(m)
            have += sum(exact_cnt.get(m, 0) for m in hp_seen)
        if have < need:
            missing.append(f"{reps[0]} (need {need}, found {have})")
    return missing


def _missing_from_pool(
    pool: tuple[Counter, Counter, dict, Counter],
    req_counts: dict[str, int],
    req_tpl: dict[str, int],
) -> list[str]:
    ex_c, rel_c, rnd_idx, tpl_c = pool
    missing = _missing_tokens_for_counts(req_counts, ex_c, rel_c, rnd_idx) if req_counts else []
    if req_tpl:
        missing.extend(_missing_tpl_tokens(req_tpl, tpl_c))
    return missing


_SETTLE_STOPWORDS = frozenset({
    "that", "this", "with", "from", "were", "have", "been", "into", "over", "than",
    "then", "when", "where", "which", "while", "also", "more", "most", "each", "both",
    "across", "after", "before", "between", "under", "within", "without", "using",
    "used", "show", "shown", "shows", "results", "result", "table", "note", "supplementary",
})
_SETTLE_STAT_ACRS = frozenset({
    "AUC", "CI", "FDR", "SD", "SE", "SEM", "OR", "RR", "HR", "IQR", "ROC", "PRC",
    "MSE", "MAE", "CV", "DF", "NS", "NA", "ND", "NR", "BH", "OLS", "GLM", "LMM",
    "MLE", "AIC", "BIC", "VIF", "ICC", "MAD", "STD", "VAR", "AVG", "MIN", "MAX",
    "SUM", "LOG", "EXP", "FIG", "TAB", "SUP", "REF", "EQ",
})


def _excerpt_lexical_overlap(excerpt: str, target_text: str) -> float:
    ex_clean = ci.TEMPLATE_TOKEN_RE.sub(" ", excerpt)
    tgt_clean = ci.TEMPLATE_TOKEN_RE.sub(" ", target_text)
    ex_words = {
        w for w in re.findall(r"[a-z]{4,}", ex_clean.lower())
        if w not in _SETTLE_STOPWORDS
    } | {a for a in re.findall(r"\b[A-Z]{2,3}\b", ex_clean) if a not in _SETTLE_STAT_ACRS}
    if not ex_words:
        # Fail safe on stat-only excerpts (e.g. `AUC = 0.87 (95% CI: 0.84–0.90)`): require Wave-2 worker review
        return 0.0
    tgt_words = set(re.findall(r"[a-z]{4,}", tgt_clean.lower())) | {
        a for a in re.findall(r"\b[A-Z]{2,3}\b", tgt_clean) if a not in _SETTLE_STAT_ACRS
    }
    return len(ex_words & tgt_words) / len(ex_words)


def settle_unchanged_transfers(run_dir: Path) -> tuple[list[str], list[str]]:
    """
    Deterministically settle Wave-2 bookkeeping that needs zero file edits:
      - `copy_promote` source (`sent`): auto-marked if source section still holds all copied tokens.
      - `demote_to_supp` target (`received`): auto-marked ONLY if the target section ALREADY holds
        all cumulative required numeric & template tokens, includes at least one non-trivial stat or
        template token, AND has >=50% lexical content-word overlap with `verbatim_excerpt` (preventing
        false auto-settlement on coincidental generic numbers like `2`, `3`, `0.05` or stat-only excerpts).
    Returns `(settled_messages, pending_wave2_sections)` including BOTH unreceived targets AND unsent
    Wave-2 sources (`promote_to_main` / `move` / `cut_to_archive`).
    """
    with _ledger_lock(run_dir, exclusive=True):
        manifest_p = run_dir / "manifest.json"
        if not manifest_p.is_file():
            raise FileNotFoundError(f"manifest.json missing in {run_dir}")
        manifest = ps.load_json(manifest_p)
        sec_by_id = {s["id"]: s for s in manifest["sections"]}
        src_by_id = {s["id"]: s for s in manifest["sources"]}
        pool_cache: dict[tuple[str, bool], tuple[Counter, Counter, dict, Counter]] = {}
        text_cache: dict[str, str] = {}
        ledger = load_ledger(run_dir)

        def get_pool(file_path: Path, is_archive: bool = False) -> tuple[Counter, Counter, dict, Counter]:
            key = (str(file_path), is_archive)
            if key not in pool_cache:
                pool_cache[key] = _build_file_pool(file_path, is_archive=is_archive)
            return pool_cache[key]

        def get_text(file_path: Path) -> str:
            key = str(file_path)
            if key not in text_cache:
                text_cache[key] = ps.read_utf8_exact(file_path)
            return text_cache[key]

        settled: list[str] = []
        pending_w2: list[str] = []
        changed = False
        ts = ps.now_iso()
        w2_roles = (
            "supplement", "supplement_preamble", "supplement_header",
            "methods", "methods_header", "references", "archive", "archive_preamble",
        )

        # Track cumulative required tokens per target section (pre-seeded with already-received transfers
        # so repeat settle-unchanged calls remain idempotent and two demotions cannot share 1 pre-existing number)
        cum_req_nums: dict[str, Counter] = {}
        cum_req_tpl: dict[str, Counter] = {}
        for t in ledger.get("transfers", []):
            if t.get("status") in ("approved", "verified") and t.get("received_by"):
                dst_s = t["target_section"]
                cum_req_nums.setdefault(dst_s, Counter()).update(_req_number_counts(t))
                cum_req_tpl.setdefault(dst_s, Counter()).update(t.get("extracted_template_tokens") or {})

        for t in ledger.get("transfers", []):
            if t.get("status") not in ("approved", "verified"):
                continue
            tid = t["id"]
            kind = t["kind"]
            src_sec = t["source_section"]
            dst_sec = t["target_section"]
            req_counts = _req_number_counts(t)
            req_tpl: dict[str, int] = t.get("extracted_template_tokens") or {}

            if kind == "copy_promote" and not t.get("sent_by") and src_sec in sec_by_id:
                src_p = run_dir / sec_by_id[src_sec]["file"]
                src_is_arch = src_by_id.get(sec_by_id[src_sec]["source_id"], {}).get("kind") == "archive"
                if src_p.is_file() and not _missing_from_pool(get_pool(src_p, is_archive=src_is_arch), req_counts, req_tpl):
                    t["sent_by"] = "auto-copy-promote"
                    t["sent_at"] = ts
                    changed = True
                    settled.append(f"SETTLED [{tid}]: copy_promote source '{src_sec}' intact -> marked SENT (auto-copy-promote)")

            if kind == "demote_to_supp" and not t.get("received_by") and (req_counts or req_tpl) and dst_sec in sec_by_id:
                dst_p = run_dir / sec_by_id[dst_sec]["file"]
                has_nontrivial = bool(req_tpl) or any(an._is_nontrivial_stat_token(tok) for tok in req_counts)
                if dst_p.is_file() and has_nontrivial:
                    trial_nums = Counter(cum_req_nums.get(dst_sec, Counter()))
                    trial_nums.update(req_counts)
                    trial_tpl = Counter(cum_req_tpl.get(dst_sec, Counter()))
                    trial_tpl.update(req_tpl)
                    overlap = _excerpt_lexical_overlap(t.get("verbatim_excerpt", ""), get_text(dst_p))
                    if not _missing_from_pool(get_pool(dst_p), dict(trial_nums), dict(trial_tpl)) and overlap >= 0.50:
                        cum_req_nums[dst_sec] = trial_nums
                        cum_req_tpl[dst_sec] = trial_tpl
                        t["received_by"] = "auto-verified-target"
                        t["received_at"] = ts
                        changed = True
                        settled.append(
                            f"SETTLED [{tid}]: demote_to_supp target '{dst_sec}' already holds 100% of tokens "
                            f"(overlap={overlap:.0%}) -> marked RECEIVED (auto-verified-target)"
                        )

            if not t.get("received_by") and dst_sec in sec_by_id and sec_by_id[dst_sec].get("role") in w2_roles:
                if dst_sec not in pending_w2:
                    pending_w2.append(dst_sec)
            if kind != "copy_promote" and not t.get("sent_by") and src_sec in sec_by_id and sec_by_id[src_sec].get("role") in w2_roles:
                if src_sec not in pending_w2:
                    pending_w2.append(src_sec)

        if changed:
            save_ledger(run_dir, ledger)
        return settled, pending_w2


def verify_ledger(
    run_dir: Path,
    use_assembled: bool = False,
    mark_verified: bool = False,
) -> tuple[bool, list[str]]:
    with _ledger_lock(run_dir, exclusive=mark_verified):
        ledger = load_ledger(run_dir)
        manifest_p = run_dir / "manifest.json"
        if not manifest_p.is_file():
            return False, [f"ERROR: manifest.json missing in {run_dir}"]
        manifest = ps.load_json(manifest_p)
        sec_by_id = {s["id"]: s for s in manifest["sections"]}
        src_by_id = {s["id"]: s for s in manifest["sources"]}

        transfers = ledger.get("transfers", [])
        proposed = [t for t in transfers if t.get("status") == "proposed"]
        approved = [t for t in transfers if t.get("status") in ("approved", "verified")]

        msgs: list[str] = []
        ok = True

        if proposed:
            ok = False
            ids_s = ", ".join(t["id"] for t in proposed)
            msgs.append(f"LEDGER FAIL: {len(proposed)} undecided 'proposed' transfer(s) remain ({ids_s}); approve or reject all before verifying.")

        if not approved:
            if ok:
                msgs.append("LEDGER OK: 0 approved transfers to verify.")
            return ok, msgs

        pool_cache: dict[tuple[str, bool], tuple[Counter, Counter, dict, Counter]] = {}

        def get_pool(file_path: Path, is_archive: bool = False) -> tuple[Counter, Counter, dict, Counter]:
            key = (str(file_path), is_archive)
            if key not in pool_cache:
                pool_cache[key] = _build_file_pool(file_path, is_archive=is_archive)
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

            # 2. Target section existence, editability & archive-kind guard (always required, even for 0-number transfers)
            ep_err = _validate_transfer_endpoints(kind, src_sec, dst_sec, sec_by_id, src_by_id, check_source=False)
            if ep_err:
                ok = t_ok = False
                msgs.append(f"LEDGER FAIL [{tid}]: {ep_err}")
                continue
            dst_sec_path = run_dir / sec_by_id[dst_sec]["file"]
            if not dst_sec_path.is_file():
                ok = t_ok = False
                msgs.append(f"LEDGER FAIL [{tid}]: target section file missing on disk: {dst_sec_path}")
                continue
            dst_is_arch = src_by_id.get(sec_by_id[dst_sec]["source_id"], {}).get("kind") == "archive"

            req_counts = _req_number_counts(t)
            req_tpl: dict[str, int] = t.get("extracted_template_tokens") or {}

            # 3. Verify arrival strictly inside target section file
            if req_counts or req_tpl:
                missing_sec = _missing_from_pool(get_pool(dst_sec_path, is_archive=dst_is_arch), req_counts, req_tpl)
                if missing_sec:
                    ok = t_ok = False
                    msgs.append(
                        f"LEDGER FAIL [{tid}]: {len(missing_sec)} transferred numeric/template token(s) missing in "
                        f"target section '{dst_sec}' ({dst_sec_path.name}): {missing_sec}"
                    )

            # Always check assembled target existence when --assembled is set (and tokens if any)
            if use_assembled:
                dst_src_id = sec_by_id[dst_sec]["source_id"]
                asm_path = run_dir / src_by_id[dst_src_id]["assembled_file"]
                if not asm_path.is_file():
                    ok = t_ok = False
                    msgs.append(f"LEDGER FAIL [{tid}]: assembled target file missing: {asm_path}")
                elif req_counts or req_tpl:
                    missing_asm = _missing_from_pool(get_pool(asm_path, is_archive=dst_is_arch), req_counts, req_tpl)
                    if missing_asm:
                        ok = t_ok = False
                        msgs.append(
                            f"LEDGER FAIL [{tid}]: {len(missing_asm)} transferred numeric/template token(s) missing in "
                            f"assembled file '{asm_path.name}': {missing_asm}"
                        )

            # 4. For copy_promote, always verify source exists (and retained copied provenance intact)
            if kind == "copy_promote":
                if src_sec not in sec_by_id:
                    ok = t_ok = False
                    msgs.append(f"LEDGER FAIL [{tid}]: copy_promote source section '{src_sec}' not in manifest.json.")
                else:
                    src_sec_path = run_dir / sec_by_id[src_sec]["file"]
                    src_is_arch = src_by_id.get(sec_by_id[src_sec]["source_id"], {}).get("kind") == "archive"
                    if not src_sec_path.is_file():
                        ok = t_ok = False
                        msgs.append(f"LEDGER FAIL [{tid}]: copy_promote source section file missing: {src_sec_path}")
                    elif req_counts or req_tpl:
                        missing_src = _missing_from_pool(get_pool(src_sec_path, is_archive=src_is_arch), req_counts, req_tpl)
                        if missing_src:
                            ok = t_ok = False
                            msgs.append(
                                f"LEDGER FAIL [{tid}]: copy_promote deleted provenance from source '{src_sec}': {missing_src}"
                            )

            if t_ok:
                tpl_note = f", {len(req_tpl)} template token(s)" if req_tpl else ""
                msgs.append(
                    f"LEDGER OK [{tid}]: {kind} {src_sec} -> {dst_sec} "
                    f"({sum(req_counts.values())} numeric occurrence(s) across {len(req_counts)} unique number(s){tpl_note} verified, "
                    f"sent={t.get('sent_by')}, received={t.get('received_by')})"
                )

        if ok and mark_verified:
            ts = ps.now_iso()
            for t in approved:
                t["status"] = "verified"
                t["verified_at"] = ts
            save_ledger(run_dir, ledger)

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
        n_tpl = len(t.get("extracted_template_tokens") or {})
        tok_col = f"{n_nums} (+{n_tpl} tpl)" if n_tpl else f"{n_nums}"
        lines.append(
            f"| `{t['id']}` | `{t['kind']}` | `{t['source_section']}` | `{t['target_section']}` | "
            f"**{t['status']}** | {t.get('sent_by') or '—'} | {t.get('received_by') or '—'} | "
            f"{tok_col} | {summary_esc} |"
        )
    return "\n".join(lines) + "\n"


def main() -> int:
    ps.configure_utf8_stdio()
    ap = argparse.ArgumentParser(description="Concurrency-safe Transfer Ledger CLI for paper-architect.")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_init = sub.add_parser("init", help="Initialize empty transfer_ledger.json")
    p_init.add_argument("--run-dir", required=True)
    p_init.add_argument("--overwrite", action="store_true", help="Reset an existing transfer_ledger.json")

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

    p_dec = sub.add_parser("decide", help="Approve or reject a proposed transfer")
    p_dec.add_argument("--run-dir", required=True)
    p_dec.add_argument("--id", required=True)
    p_dec.add_argument("--status", required=True, choices=("approved", "rejected"))

    p_mark = sub.add_parser("mark", help="Record SENT or RECEIVED handoff confirmation")
    p_mark.add_argument("--run-dir", required=True)
    p_mark.add_argument("--id", required=True)
    p_mark.add_argument("--event", required=True, choices=("sent", "received"))
    p_mark.add_argument("--agent", required=True)

    p_ver = sub.add_parser("verify", help="Verify all approved transfers completed losslessly in target sections")
    p_ver.add_argument("--run-dir", required=True)
    p_ver.add_argument("--assembled", action="store_true", help="Also verify arrival in staged assembled/ files")
    p_ver.add_argument("--mark-verified", action="store_true", help="Update verified approved transfers to status='verified' when all pass")

    p_set = sub.add_parser("settle-unchanged", help="Auto-mark unchanged copy_promote sources & already-satisfied demote_to_supp targets before Wave 2")
    p_set.add_argument("--run-dir", required=True)

    p_ren = sub.add_parser("render", help="Render Transfer Ledger as a Markdown table")
    p_ren.add_argument("--run-dir", required=True)

    args = ap.parse_args()
    run_dir = Path(args.run_dir).resolve()

    if args.cmd == "init":
        with _ledger_lock(run_dir, exclusive=True):
            lp = run_dir / "transfer_ledger.json"
            if lp.exists() and not args.overwrite:
                print(f"ERROR: transfer_ledger.json already exists in {run_dir} (pass --overwrite to reset).", file=sys.stderr)
                return 1
            save_ledger(run_dir, {"version": 2, "transfers": []})
        print(f"Initialized {run_dir / 'transfer_ledger.json'}")
        return 0

    if args.cmd == "propose":
        excerpt = ""
        if args.excerpt_file:
            excerpt = ps.read_utf8_exact(Path(args.excerpt_file))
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
            if not manifest_p.is_file():
                print(f"ERROR: manifest.json missing in {run_dir}.", file=sys.stderr)
                return 1
            manifest = ps.load_json(manifest_p)
            sec_by_id = {s["id"]: s for s in manifest["sections"]}
            src_by_id = {s["id"]: s for s in manifest["sources"]}
            ep_err = _validate_transfer_endpoints(
                args.kind,
                args.source_section,
                args.target_section,
                sec_by_id,
                src_by_id,
                allow_new_target=args.allow_new_target,
                check_source=True,
            )
            if ep_err:
                print(f"ERROR: {ep_err}", file=sys.stderr)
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
                "status": "proposed",
                "verbatim_excerpt": excerpt,
                "extracted_numbers": sorted(num_counts.keys()),
                "extracted_number_counts": num_counts,
                "extracted_template_tokens": tpl_counts,
                "sent_by": None,
                "sent_at": None,
                "received_by": None,
                "received_at": None,
                "created_at": ps.now_iso(),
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
                        if not manifest_p.is_file():
                            print(f"ERROR: manifest.json missing in {run_dir}.", file=sys.stderr)
                            return 1
                        manifest = ps.load_json(manifest_p)
                        sec_by_id = {s["id"]: s for s in manifest["sections"]}
                        src_by_id = {s["id"]: s for s in manifest["sources"]}
                        ep_err = _validate_transfer_endpoints(
                            t.get("kind", ""),
                            t["source_section"],
                            t["target_section"],
                            sec_by_id,
                            src_by_id,
                            allow_new_target=False,
                            check_source=True,
                        )
                        if ep_err:
                            print(f"ERROR: cannot approve transfer '{args.id}': {ep_err}", file=sys.stderr)
                            return 1
                    warn_handoff = (
                        args.status == "rejected"
                        and (t.get("sent_by") or t.get("received_by"))
                    )
                    t["status"] = args.status
                    t.pop("verified_at", None)
                    save_ledger(run_dir, ledger)
                    print(f"Transfer {args.id} marked {args.status}.")
                    if warn_handoff:
                        print(
                            f"WARNING: rejected transfer '{args.id}' already recorded handoff marks "
                            f"(sent_by={t.get('sent_by')}, received_by={t.get('received_by')}); "
                            f"verify source/target sections were not left partially edited."
                        )
                    return 0
        print(f"ERROR: transfer ID '{args.id}' not found.", file=sys.stderr)
        return 1

    if args.cmd == "mark":
        with _ledger_lock(run_dir, exclusive=True):
            ledger = load_ledger(run_dir)
            for t in ledger["transfers"]:
                if t["id"] == args.id:
                    if t["status"] not in ("approved", "verified"):
                        print(f"ERROR: transfer '{args.id}' has status '{t['status']}', expected 'approved' or 'verified'.", file=sys.stderr)
                        return 1
                    if t["status"] == "verified":
                        t["status"] = "approved"
                        t.pop("verified_at", None)
                    if args.event == "sent":
                        t["sent_by"] = args.agent
                        t["sent_at"] = ps.now_iso()
                    else:
                        t["received_by"] = args.agent
                        t["received_at"] = ps.now_iso()
                    save_ledger(run_dir, ledger)
                    print(f"Transfer {args.id} marked {args.event.upper()} by {args.agent}.")
                    return 0
        print(f"ERROR: transfer ID '{args.id}' not found.", file=sys.stderr)
        return 1

    if args.cmd == "verify":
        ok, msgs = verify_ledger(run_dir, use_assembled=args.assembled, mark_verified=args.mark_verified)
        for m in msgs:
            print(m)
        return 0 if ok else 1

    if args.cmd == "settle-unchanged":
        settled, pending_w2 = settle_unchanged_transfers(run_dir)
        for m in settled:
            print(m)
        if not settled:
            print("SETTLE: 0 transfers auto-settled.")
        if pending_w2:
            print(f"WAVE-2 SECTIONS WITH PENDING TRANSFERS: {', '.join(pending_w2)}")
        else:
            print("WAVE-2 SECTIONS WITH PENDING TRANSFERS: none")
        return 0

    if args.cmd == "render":
        print(render_markdown(run_dir), end="")
        return 0

    return 0


if __name__ == "__main__":
    sys.exit(main())
