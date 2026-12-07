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
import json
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
DEMOTE_VALID_KINDS = ("demote_to_supp", "move", "cut_to_archive")

_HEADING_LINE_RE = re.compile(r"^[ \t]{0,3}#{1,6}[ \t]+\S")
_INLINE_CAPTION_LINE_RE = re.compile(
    r"^[ \t]{0,3}(?:\*{1,2}|_{1,2})(?:(?:Extended\s+Data|ED|Supplementary|Supporting|Supp\.?)\s+)?"
    r"(?:Fig(?:ure)?\.?|Table)\s+S?\d+[A-Za-z]?(?:\*{1,2}|_{1,2})?\s*[.:|—–]",
    re.IGNORECASE,
)
_NON_ANCHOR_ROLES = frozenset({
    "figure_legends_main",
    "figure_legends_ed",
    "tables",
    "tables_header",
    "tables_ed",
    "tables_ed_header",
    "references",
})
_ACR_SKIP_SHORT = frozenset({"IN", "ON", "AT", "TO", "OF", "BY", "IS", "IT", "AS", "NO", "AM", "PM"})
_ED_SHORT_RE = re.compile(r"\bED\s+(Fig(?:ure)?s?\.?|Tables?)\b", re.IGNORECASE)
_FALLBACK_XREF_RE = re.compile(
    r"\b((?:Extended\s+Data\s+|Supplementary\s+|Supporting\s+|Supp\.?\s*)?"
    r"(?:Figs?\.?|Figures?|Tables?|Notes?))\s+(S?\d+)\b",
    re.IGNORECASE,
)
_FALLBACK_CITE_RE = re.compile(r"\[(\d+(?:\s*[,–\-]\s*\d+)*)\](?!\()")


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


def _format_ripple_brief(ripples: dict) -> str:
    """Format a compact one-line summary of citation, display-anchor, and acronym ripples."""
    parts: list[str] = []
    uniq_c = ripples.get("unique_citations") or []
    if uniq_c:
        parts.append(f"unique cites: [{', '.join(str(c) for c in uniq_c)}]")
    sole_d = ripples.get("sole_display_anchors") or []
    if sole_d:
        parts.append(f"sole anchors: {', '.join(sole_d)}")
    first_only = [x for x in (ripples.get("first_display_anchors") or []) if x not in sole_d]
    if first_only:
        parts.append(f"first anchors: {', '.join(first_only)}")
    orph_a = ripples.get("orphaned_acronyms") or []
    if orph_a:
        parts.append(f"orphaned acronyms: {', '.join(orph_a)}")
    if not parts:
        return "no citation, display-anchor, or acronym ripples"
    return " | ".join(parts)


def _display_sort_key(label: str) -> tuple[str, int, str]:
    m = re.match(r"^(.*\S)\s+(\d+)$", label)
    if m:
        return (m.group(1), int(m.group(2)), label)
    return (label, 0, label)


def _parse_body_paragraphs(norm_text: str) -> list[tuple[int, int, str]]:
    """
    Parse LF-normalized section text (without leading BOM) into blank-line-separated body
    paragraphs `[(start_char, end_char, para_text), ...]`, separating leading/internal Markdown
    ATX headings (`^#{1,6}\\s+...`), YAML frontmatter, standalone HTML comment blocks, and
    horizontal rules while keeping fenced code blocks and tables intact.
    """
    lines = norm_text.splitlines(keepends=True)
    if not lines:
        return []

    offsets: list[int] = []
    pos = 0
    for ln in lines:
        offsets.append(pos)
        pos += len(ln)

    start_idx = ps.yaml_frontmatter_end_line(lines)
    paragraphs: list[tuple[int, int, str]] = []
    blk_start: int | None = None
    blk_end: int = 0
    fence_char: str | None = None
    in_comment = False

    def flush() -> None:
        nonlocal blk_start, blk_end
        if blk_start is not None:
            raw_blk = norm_text[blk_start:blk_end].rstrip("\n")
            if raw_blk.strip() and not ci._HR_RE.match(raw_blk.strip()):
                if not re.fullmatch(r"\s*<!--[\s\S]*?-->\s*", raw_blk):
                    paragraphs.append((blk_start, blk_start + len(raw_blk), raw_blk))
            blk_start = None
            blk_end = 0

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
                if tail and not _HEADING_LINE_RE.match(tail) and not ci._HR_RE.match(tail):
                    if blk_start is None:
                        blk_start = line_st
                    blk_end = line_en
            continue

        is_fence, next_fence = ci._fence_toggle(ln_no_eol, fence_char)
        if fence_char is not None:
            if blk_start is None:
                blk_start = line_st
            blk_end = line_en
            fence_char = next_fence
            continue
        if is_fence:
            if blk_start is None:
                blk_start = line_st
            blk_end = line_en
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

        if _HEADING_LINE_RE.match(ln_no_eol) or ci._HR_RE.match(ln_s):
            flush()
            continue

        if blk_start is None:
            blk_start = line_st
        blk_end = line_en

    flush()
    return paragraphs


def _select_paragraph(
    paragraphs: list[tuple[int, int, str]],
    paragraph_num: int | None,
    match_pattern: str | None,
) -> tuple[int, int, int, str]:
    """Select exactly one 1-based body paragraph by index or unique regex/substring match."""
    if not paragraphs:
        raise ValueError("source section contains 0 body paragraphs.")

    if paragraph_num is not None:
        if paragraph_num < 1 or paragraph_num > len(paragraphs):
            raise ValueError(
                f"--paragraph {paragraph_num} is out of range (source section has {len(paragraphs)} body paragraph(s): 1..{len(paragraphs)})."
            )
        st, en, txt = paragraphs[paragraph_num - 1]
        return paragraph_num, st, en, txt

    if match_pattern is None or not match_pattern:
        raise ValueError("--match pattern must be non-empty.")

    hits: list[int] = []
    try:
        rx = re.compile(match_pattern)
    except re.error:
        rx = None

    if rx is not None:
        hits = [i for i, (_, _, txt) in enumerate(paragraphs) if rx.search(txt)]
    if not hits:
        # Fallback to exact literal substring match (handles unescaped brackets/parens like `95% CI [82%, 86%]`)
        hits = [i for i, (_, _, txt) in enumerate(paragraphs) if match_pattern in txt]

    if len(hits) == 0:
        raise ValueError(
            f"--match {match_pattern!r} matched 0 of {len(paragraphs)} body paragraph(s)."
        )
    if len(hits) > 1:
        matched_nums = ", ".join(f"¶{i + 1}" for i in hits)
        raise ValueError(
            f"--match {match_pattern!r} matched {len(hits)} paragraphs ({matched_nums}); refine pattern to uniquely select 1 paragraph."
        )
    idx = hits[0]
    st, en, txt = paragraphs[idx]
    return idx + 1, st, en, txt


def _extract_citations_safe(text: str, ref_def_tail: str = "") -> list[int]:
    """Extract numeric citation IDs using check_integrity.parse_citations (with safe regex fallback)."""
    probe = f"{text}\n\n{ref_def_tail}" if ref_def_tail else text
    if hasattr(ci, "parse_citations"):
        return ci.parse_citations(probe)
    out: list[int] = []
    for m in _FALLBACK_CITE_RE.finditer(text):
        for part in re.split(r"\s*,\s*", m.group(1).strip()):
            rng = re.split(r"\s*[–\-]\s*", part)
            if len(rng) == 2 and rng[0].isdigit() and rng[1].isdigit():
                a, b = int(rng[0]), int(rng[1])
                if 0 < a < b <= 500 and (b - a) <= 50:
                    out.extend(range(a, b + 1))
            elif len(rng) == 1 and rng[0].isdigit():
                n = int(rng[0])
                if 0 < n <= 500:
                    out.append(n)
    return out


def _strip_inline_caption_lines(text: str) -> str:
    """Mask inline figure/table caption paragraphs (`**Fig. 1 | ...**`) so they don't hide orphaned display anchors."""
    kept: list[str] = []
    for ln in text.splitlines(keepends=True):
        if _INLINE_CAPTION_LINE_RE.match(ln):
            kept.append("\n" if ln.endswith("\n") else "")
        else:
            kept.append(ln)
    return "".join(kept)


def _extract_display_mentions(text: str, strip_inline_captions: bool = False) -> list[str]:
    """Extract canonical display-item mentions (Fig. K, Extended Data Fig. K, Supplementary Table/Fig./Note K, etc.)."""
    work = _strip_inline_caption_lines(text) if strip_inline_captions else text
    work = _ED_SHORT_RE.sub(r"Extended Data \1", work)
    if hasattr(ci, "extract_xref_bases"):
        bases = ci.extract_xref_bases(work)
    else:
        bases = set()
        for m in _FALLBACK_XREF_RE.finditer(work):
            pref = ci.canonical_xref_prefix(m.group(1)) if hasattr(ci, "canonical_xref_prefix") else m.group(1).strip()
            num_raw = m.group(2)
            if num_raw.startswith(("S", "s")):
                num = int(num_raw[1:])
                if pref == "Fig.":
                    pref = "Supplementary Fig."
                elif pref == "Table":
                    pref = "Supplementary Table"
                elif pref == "Note":
                    pref = "Supplementary Note"
            else:
                num = int(num_raw)
            bases.add(f"{pref} {num}")
    return sorted(bases, key=_display_sort_key)


def _mask_text_for_acronym_usage(text: str) -> str:
    """Clean and mask code, math, template tokens, HTML tags, and advisories while preserving character offsets."""
    clean = ci._clean_for_acronyms(text)
    cm_spans = ci._code_and_math_spans(clean)
    if cm_spans:
        buf = list(clean)
        for cs, ce in cm_spans:
            for k in range(cs, ce):
                if buf[k] != "\n":
                    buf[k] = " "
        clean = "".join(buf)
    return ci._mask_non_acronym_markup(clean, preserve_len=True)


def _scan_paragraph_ripples(
    run_dir: Path,
    manifest: dict,
    src_sec_id: str,
    src_norm_text: str,
    para_start: int,
    para_end: int,
    para_text: str,
) -> dict:
    """
    Run the 3-way structural ripple scan across all sections of the same source in `manifest['sections']`:
      1. Citation ripple (`all_citations`, `unique_citations`)
      2. Display-item ripple (`all_display_mentions`, `sole_display_anchors`, `first_display_anchors`)
      3. Acronym ripple (`orphaned_acronyms`)
    """
    sec_by_id = {s["id"]: s for s in manifest.get("sections", [])}
    src_meta = sec_by_id[src_sec_id]
    source_id = src_meta["source_id"]
    src_role = src_meta.get("role", "")
    same_source_secs = [s for s in manifest.get("sections", []) if s.get("source_id") == source_id]
    src_idx = next(i for i, s in enumerate(same_source_secs) if s["id"] == src_sec_id)

    # Split same-source sections into strictly earlier vs strictly later lists
    earlier_secs = same_source_secs[:src_idx]
    later_secs = same_source_secs[src_idx + 1 :]

    def _read_sec(s: dict) -> str:
        p = run_dir / s["file"]
        if not p.is_file():
            return ""
        raw = ps.read_utf8_exact(p)
        if raw.startswith("\ufeff"):
            raw = raw[1:]
        return raw.replace("\r\n", "\n")

    earlier_texts: list[tuple[dict, str]] = [(s, _read_sec(s)) for s in earlier_secs]
    later_texts: list[tuple[dict, str]] = [(s, _read_sec(s)) for s in later_secs]

    # Preserve Markdown reference-link definitions `[N]: <url>` from across the source so reference links
    # aren't miscounted as numeric citations when scanning individual sections or the isolated paragraph.
    ref_def_lines: list[str] = []
    if hasattr(ci, "MD_REF_DEF_RE"):
        for txt in [src_norm_text] + [t for _, t in earlier_texts + later_texts if t]:
            for ln in txt.splitlines():
                if ci.MD_REF_DEF_RE.match(ln):
                    ref_def_lines.append(ln)
    ref_def_tail = "\n".join(ref_def_lines)

    src_before = src_norm_text[:para_start]
    src_after = src_norm_text[para_end:]
    src_remaining = src_before + "\n\n" + src_after

    # 1. Citation ripple
    para_cites = _extract_citations_safe(para_text, ref_def_tail=ref_def_tail)
    all_citations = sorted(set(para_cites))
    other_cites: set[int] = set(_extract_citations_safe(src_remaining, ref_def_tail=ref_def_tail))
    for s, txt in earlier_texts + later_texts:
        if s.get("role") == "references" or not txt:
            continue
        other_cites.update(_extract_citations_safe(txt, ref_def_tail=ref_def_tail))
    unique_citations = [c for c in all_citations if c not in other_cites]

    # 2. Display-item ripple (exclude figure legends, tables, and references as anchors when demoting from prose)
    strip_caps = src_role not in _NON_ANCHOR_ROLES
    all_display_mentions = _extract_display_mentions(para_text, strip_inline_captions=False)
    before_xrefs: set[str] = set()
    after_xrefs: set[str] = set()
    if all_display_mentions:
        before_xrefs.update(_extract_display_mentions(src_before, strip_inline_captions=strip_caps))
        after_xrefs.update(_extract_display_mentions(src_after, strip_inline_captions=strip_caps))
        for s, txt in earlier_texts:
            if not txt:
                continue
            if strip_caps and s.get("role") in _NON_ANCHOR_ROLES:
                continue
            if s.get("role") == "references":
                continue
            before_xrefs.update(_extract_display_mentions(txt, strip_inline_captions=strip_caps))
        for s, txt in later_texts:
            if not txt:
                continue
            if strip_caps and s.get("role") in _NON_ANCHOR_ROLES:
                continue
            if s.get("role") == "references":
                continue
            after_xrefs.update(_extract_display_mentions(txt, strip_inline_captions=strip_caps))

    sole_display_anchors = [x for x in all_display_mentions if x not in before_xrefs and x not in after_xrefs]
    first_display_anchors = [x for x in all_display_mentions if x not in before_xrefs]

    # 3. Acronym ripple: definitions inside para whose acronym is used downstream without an earlier definition
    para_defs = ci.extract_defined_acronyms(para_text) if hasattr(ci, "extract_defined_acronyms") else {}
    orphaned_acronyms: list[str] = []
    if para_defs:
        before_non_ref = "\n\n".join(
            [txt for s, txt in earlier_texts if s.get("role") != "references" and txt] + [src_before]
        )
        later_non_ref = "\n\n".join(
            [src_after] + [txt for s, txt in later_texts if s.get("role") != "references" and txt]
        )
        earlier_defs = ci.extract_defined_acronyms(before_non_ref) if before_non_ref.strip() else {}
        later_defs = ci.extract_defined_acronyms(later_non_ref) if later_non_ref.strip() else {}
        later_masked = _mask_text_for_acronym_usage(later_non_ref) if later_non_ref.strip() else ""

        for acr in sorted(para_defs.keys()):
            variants = ci.acr_usage_variants(acr) if hasattr(ci, "acr_usage_variants") else [acr]
            if any(v in _ACR_SKIP_SHORT for v in (ci.acr_variants(acr) if hasattr(ci, "acr_variants") else [acr])):
                continue
            if any(v in earlier_defs for v in variants):
                continue
            if not later_masked:
                continue
            later_redef_pos = min((later_defs[v] for v in variants if v in later_defs), default=None)
            pat = re.compile(rf"(?<![A-Za-z0-9_])(?:{'|'.join(re.escape(v) for v in variants)})(?![A-Za-z0-9_])")
            used_bare_later = False
            for m in pat.finditer(later_masked):
                if m.start() > 0 and later_masked[m.start() - 1] == "-":
                    if re.search(r"[A-Z][A-Za-z0-9]*-$", later_masked[max(0, m.start() - 30) : m.start()]):
                        continue
                if later_redef_pos is not None:
                    if m.start() + 5 >= later_redef_pos:
                        continue
                    between = later_masked[m.end() : later_redef_pos]
                    if (later_redef_pos - m.start()) <= 45 and not re.search(r"[.!?;:]|\n[ \t]*\n", between):
                        continue
                used_bare_later = True
                break
            if used_bare_later:
                orphaned_acronyms.append(acr)

    word_count = ci.count_words(para_text) if hasattr(ci, "count_words") else len(para_text.split())
    return {
        "word_count": word_count,
        "all_citations": all_citations,
        "unique_citations": unique_citations,
        "all_display_mentions": all_display_mentions,
        "sole_display_anchors": sole_display_anchors,
        "first_display_anchors": first_display_anchors,
        "orphaned_acronyms": orphaned_acronyms,
    }


def demote_paragraph(
    run_dir: Path,
    tid: str,
    source_section: str,
    target_section: str,
    summary: str,
    kind: str = "demote_to_supp",
    paragraph_num: int | None = None,
    match_pattern: str | None = None,
    allow_new_target: bool = False,
) -> tuple[bool, dict | None, list[str]]:
    """
    Select an exact body paragraph from `source_section` (without mutating the file), run the
    3-way structural ripple scan across the source, and register the transfer in `transfer_ledger.json`.
    """
    if kind not in DEMOTE_VALID_KINDS:
        return False, None, [f"ERROR: invalid --kind '{kind}'; expected one of: {', '.join(DEMOTE_VALID_KINDS)}."]

    with _ledger_lock(run_dir, exclusive=True):
        manifest_p = run_dir / "manifest.json"
        if not manifest_p.is_file():
            return False, None, [f"ERROR: manifest.json missing in {run_dir}."]
        manifest = ps.load_json(manifest_p)
        sec_by_id = {s["id"]: s for s in manifest["sections"]}
        src_by_id = {s["id"]: s for s in manifest["sources"]}

        ep_err = _validate_transfer_endpoints(
            kind,
            source_section,
            target_section,
            sec_by_id,
            src_by_id,
            allow_new_target=allow_new_target,
            check_source=True,
        )
        if ep_err:
            return False, None, [f"ERROR: {ep_err}"]

        src_meta = sec_by_id[source_section]
        if src_meta.get("editable") is False:
            return False, None, [
                f"ERROR: source section '{source_section}' is read-only (editable=False) and cannot be demoted from."
            ]

        src_path = run_dir / src_meta["file"]
        if not src_path.is_file():
            return False, None, [f"ERROR: source section file missing on disk: {src_path}"]

        ledger = load_ledger(run_dir)
        if any(t["id"] == tid for t in ledger["transfers"]):
            return False, None, [f"ERROR: transfer ID '{tid}' already exists."]

        raw_src = ps.read_utf8_exact(src_path)
        src_no_bom = raw_src[1:] if raw_src.startswith("\ufeff") else raw_src
        src_norm = src_no_bom.replace("\r\n", "\n")

        paragraphs = _parse_body_paragraphs(src_norm)
        try:
            para_idx, p_st, p_en, excerpt = _select_paragraph(paragraphs, paragraph_num, match_pattern)
        except ValueError as exc:
            return False, None, [f"ERROR: {exc}"]

        ripples = _scan_paragraph_ripples(
            run_dir,
            manifest,
            source_section,
            src_norm,
            p_st,
            p_en,
            excerpt,
        )
        num_counts = extract_excerpt_counts(excerpt)
        tpl_counts = extract_excerpt_template_counts(excerpt)

        rec = {
            "id": tid,
            "kind": kind,
            "source_section": source_section,
            "target_section": target_section,
            "paragraph_index": para_idx,
            "summary": summary,
            "status": "proposed",
            "verbatim_excerpt": excerpt,
            "extracted_numbers": sorted(num_counts.keys()),
            "extracted_number_counts": num_counts,
            "extracted_template_tokens": tpl_counts,
            "ripples": ripples,
            "sent_by": None,
            "sent_at": None,
            "received_by": None,
            "received_at": None,
            "created_at": ps.now_iso(),
        }
        ledger["transfers"].append(rec)
        save_ledger(run_dir, ledger)

    msgs = [
        f"Proposed demotion {tid} ({kind}: {source_section} ¶{para_idx} -> {target_section}; "
        f"-{ripples['word_count']}w, {len(num_counts)} unique number(s), {sum(num_counts.values())} occurrence(s))",
        f"  Citations:       all={ripples['all_citations']} | unique_to_paragraph={ripples['unique_citations']}",
        f"  Display anchors: all={ripples['all_display_mentions']} | sole={ripples['sole_display_anchors']} | first={ripples['first_display_anchors']}",
        f"  Orphan acronyms: {ripples['orphaned_acronyms']}",
    ]
    return True, rec, msgs


def _is_valid_boundary_before(before: str) -> bool:
    if not before:
        return True
    if not before.endswith("\n"):
        return False
    if before.endswith("\n\n"):
        return True
    prev_line = before[:-1].rsplit("\n", 1)[-1]
    ps_trim = prev_line.strip()
    return (
        not ps_trim
        or bool(_HEADING_LINE_RE.match(prev_line))
        or bool(ci._HR_RE.match(ps_trim))
        or ps_trim.endswith("-->")
        or ps_trim in ("---", "...")
    )


def _is_valid_boundary_after(after: str) -> bool:
    if not after or after == "\n":
        return True
    if not after.startswith("\n"):
        return False
    if after.startswith("\n\n"):
        return True
    next_line = after[1:].split("\n", 1)[0]
    ns_trim = next_line.strip()
    return (
        not ns_trim
        or bool(_HEADING_LINE_RE.match(next_line))
        or bool(ci._HR_RE.match(ns_trim))
        or ns_trim.startswith("<!--")
    )


def _remove_unique_paragraph(raw_text: str, excerpt: str) -> tuple[bool, str, str]:
    """
    Atomically remove the unique exact paragraph `excerpt` from `raw_text`, cleaning double blank lines
    without touching headings, other paragraphs, BOM, or CRLF/LF line endings.
    Returns `(ok, updated_text, error_or_status)`.
    """
    has_bom = raw_text.startswith("\ufeff")
    body = raw_text[1:] if has_bom else raw_text
    eol = "\r\n" if "\r\n" in body else "\n"
    norm_text = body.replace("\r\n", "\n")
    excerpt_norm = excerpt.replace("\r\n", "\n").strip("\n")

    if not excerpt_norm.strip():
        return False, raw_text, "transfer has an empty verbatim_excerpt."

    first_ln = excerpt_norm.split("\n", 1)[0]
    if _HEADING_LINE_RE.match(first_ln):
        return False, raw_text, "refusing to remove a Markdown heading line via execute-demotion."

    count = norm_text.count(excerpt_norm)
    if count == 0:
        return False, raw_text, "exact verbatim_excerpt was not found in source section working file."
    if count > 1:
        return False, raw_text, f"exact verbatim_excerpt matched {count} locations in source section (must be unique)."

    st = norm_text.find(excerpt_norm)
    en = st + len(excerpt_norm)
    before = norm_text[:st]
    after = norm_text[en:]

    if not (_is_valid_boundary_before(before) and _is_valid_boundary_after(after)):
        return False, raw_text, "verbatim_excerpt does not align cleanly to whole paragraph boundaries in source section."

    if not before.strip():
        new_norm = after.lstrip("\n")
    elif not after.strip():
        new_norm = before.rstrip("\n") + "\n"
    else:
        new_norm = before.rstrip("\n") + "\n\n" + after.lstrip("\n")

    new_body = new_norm.replace("\n", eol)
    updated = ("\ufeff" + new_body) if has_bom else new_body
    return True, updated, "ok"


def execute_demotion(run_dir: Path, tid: str, agent: str) -> tuple[bool, list[str]]:
    """
    Post-Gate-2 execution helper: verify transfer is `approved` and not yet `sent`, verify exact
    `verbatim_excerpt` appears uniquely at paragraph boundaries in `source_section`, atomically
    remove that paragraph from `sections/<source_section>`, and mark the transfer `sent`.
    """
    with _ledger_lock(run_dir, exclusive=True):
        manifest_p = run_dir / "manifest.json"
        if not manifest_p.is_file():
            return False, [f"ERROR: manifest.json missing in {run_dir}."]
        manifest = ps.load_json(manifest_p)
        sec_by_id = {s["id"]: s for s in manifest["sections"]}

        ledger = load_ledger(run_dir)
        rec = next((t for t in ledger.get("transfers", []) if t["id"] == tid), None)
        if rec is None:
            return False, [f"ERROR: transfer ID '{tid}' not found."]
        if rec.get("status") != "approved":
            return False, [
                f"ERROR: transfer '{tid}' has status '{rec.get('status')}', expected 'approved' (Gate-2 approval required)."
            ]
        if rec.get("sent_by"):
            return False, [
                f"ERROR: transfer '{tid}' is already marked SENT by '{rec.get('sent_by')}'."
            ]
        if rec.get("kind") == "copy_promote":
            return False, [
                f"ERROR: transfer '{tid}' has kind 'copy_promote'; execute-demotion cannot remove source provenance."
            ]

        src_sec = rec["source_section"]
        if src_sec not in sec_by_id:
            return False, [f"ERROR: source section '{src_sec}' not found in manifest.json."]
        src_meta = sec_by_id[src_sec]
        if src_meta.get("editable") is False:
            return False, [
                f"ERROR: source section '{src_sec}' is read-only (editable=False) and cannot be mutated."
            ]
        src_path = run_dir / src_meta["file"]
        if not src_path.is_file():
            return False, [f"ERROR: source section file missing on disk: {src_path}"]

        raw_src = ps.read_utf8_exact(src_path)
        excerpt = rec.get("verbatim_excerpt", "")
        ok, updated_text, reason = _remove_unique_paragraph(raw_src, excerpt)
        if not ok:
            return False, [f"ERROR: cannot execute demotion '{tid}' on '{src_sec}': {reason}"]

        ps.atomic_write_bytes(src_path, updated_text.encode("utf-8"))
        rec["sent_by"] = agent
        rec["sent_at"] = ps.now_iso()
        save_ledger(run_dir, ledger)

    w_cnt = (rec.get("ripples") or {}).get("word_count")
    if w_cnt is None:
        w_cnt = ci.count_words(excerpt) if hasattr(ci, "count_words") else len(excerpt.split())
    return True, [
        f"Executed demotion {tid}: removed paragraph (-{w_cnt}w) from '{src_sec}' and marked SENT by {agent} "
        f"(target '{rec['target_section']}' still awaits landing + mark --event received)."
    ]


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
    ripple_lines: list[str] = []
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
        ripples = t.get("ripples")
        if isinstance(ripples, dict):
            wc = ripples.get("word_count", 0)
            ripple_lines.append(
                f"- **`{t['id']}`** (`{t['source_section']}` -> `{t['target_section']}`, -{wc}w): "
                f"{_format_ripple_brief(ripples)}"
            )
    if ripple_lines:
        lines.extend(["", "**Demotion Ripple Summary:**", *ripple_lines])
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

    p_dem = sub.add_parser(
        "demote-paragraph",
        help="Propose a paragraph demotion with automatic 3-way citation, display-anchor, and acronym ripple scan",
    )
    p_dem.add_argument("--run-dir", required=True)
    p_dem.add_argument("--id", required=True, help="Unique transfer ID, e.g. T01")
    p_dem.add_argument("--from", dest="source_section", required=True)
    p_dem.add_argument("--to", dest="target_section", required=True)
    sel_grp = p_dem.add_mutually_exclusive_group(required=True)
    sel_grp.add_argument("--paragraph", type=int, default=None, help="1-based body paragraph index in source section")
    sel_grp.add_argument("--match", dest="match_pattern", default=None, help="Regex or literal substring uniquely matching 1 body paragraph")
    p_dem.add_argument("--summary", required=True)
    p_dem.add_argument("--kind", default="demote_to_supp", choices=DEMOTE_VALID_KINDS)
    p_dem.add_argument(
        "--allow-new-target",
        action="store_true",
        help="Allow --to to reference a planned new section ID not yet in manifest.json",
    )
    p_dem.add_argument("--json", dest="as_json", action="store_true", help="Print structured JSON summary including ripples")

    p_exec = sub.add_parser(
        "execute-demotion",
        help="Post-Gate-2 execution helper: atomically remove an approved transfer's paragraph from source_section and mark SENT",
    )
    p_exec.add_argument("--run-dir", required=True)
    p_exec.add_argument("--id", required=True)
    p_exec.add_argument("--agent", required=True)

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

    if args.cmd == "demote-paragraph":
        ok, rec, msgs = demote_paragraph(
            run_dir=run_dir,
            tid=args.id,
            source_section=args.source_section,
            target_section=args.target_section,
            summary=args.summary,
            kind=args.kind,
            paragraph_num=args.paragraph,
            match_pattern=args.match_pattern,
            allow_new_target=args.allow_new_target,
        )
        if not ok or rec is None:
            for m in msgs:
                print(m, file=sys.stderr)
            return 1
        if args.as_json:
            payload = {
                "id": rec["id"],
                "kind": rec["kind"],
                "source_section": rec["source_section"],
                "target_section": rec["target_section"],
                "paragraph_index": rec["paragraph_index"],
                "summary": rec["summary"],
                "status": rec["status"],
                "word_count": rec["ripples"]["word_count"],
                "extracted_numbers": rec["extracted_numbers"],
                "extracted_number_counts": rec["extracted_number_counts"],
                "extracted_template_tokens": rec["extracted_template_tokens"],
                "ripples": rec["ripples"],
            }
            print(json.dumps(payload, indent=2))
        else:
            for m in msgs:
                print(m)
        return 0

    if args.cmd == "execute-demotion":
        ok, msgs = execute_demotion(run_dir=run_dir, tid=args.id, agent=args.agent)
        stream = sys.stdout if ok else sys.stderr
        for m in msgs:
            print(m, file=stream)
        return 0 if ok else 1

    return 0


if __name__ == "__main__":
    sys.exit(main())
