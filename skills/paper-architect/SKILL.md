---
name: paper-architect
description: >-
  Multi-agent computational biology manuscript architect that optimizes
  manuscript structure, section-by-section presentation, cross-section result
  placement, figure-text alignment, and statistical density (integrated
  scidedense). Deterministically splits a manuscript bundle by section,
  coordinates specialist section agents plus a Chief Editor overseer and fresh
  Integrity Auditor, tracks cross-section moves via a lossless Transfer Ledger,
  and verifies 100% numeric and structural conservation. Assumes all findings
  and numbers are correct (never validates methodology or reruns analyses).
  Run before /paper-polish.
---

# Paper Architect — Multi-Agent Manuscript Structuring & Presentation

Optimize the **architecture, narrative flow, section presentation, cross-section
result placement, figure–text alignment, and statistical density** of
computational biology manuscripts while keeping all empirical findings immutable
and proving **100% lossless numeric and structural conservation**.

## Non-Negotiable Guardrails
1. **Assumed-Correct Findings Contract:** Treat every empirical finding,
   statistical test, *P*-value, CI, sample size, control, and conclusion as
   **correct and immutable**. Never critique validity, rerun analyses, alter
   numbers/signs/units, or change claim strength.
2. **Canonical Invariants ([scidedense_rules.md](./references/scidedense_rules.md)):**
   Zero fabrication (log gaps as `[AUTHOR ADVISORY]`); preserve genuine numeric
   conflicts untouched and log `[AUTHOR ADVISORY: INTERNAL CONTRADICTION]`; 100%
   lossless conservation of numbers, `{{placeholder}}` template tokens,
   controls, `NS` flags, and caveats across the submitted bundle plus any
   Gate-2-approved `cut_to_archive` entries in non-submitted `CUT_FINDINGS.md`
   (never auto-cut; verified by `audit_numbers.py --strict-architect`,
   `check_integrity.py`, `transfer_ledger.py verify`).
3. **Clean Handoff to `/paper-polish`:** Do not run sentence-by-sentence
   `/sciwrite`/`/humanizer` passes here—maintain clean formal prose (`0` prose
   em dashes `—`, `0` spaced en dashes ` – `, `0` AI staging, `0` `>60w`
   sentences, one locked UK/US spelling) and emit a `/paper-polish` Handoff
   Block at closeout.

## Orchestration & Reference Map

This skill **explicitly instructs** the coordinator to use Antigravity's native
**`swarm`** tool (or the hub-and-spoke `invoke_subagent` + `send_message`
fallback if `swarm` is unavailable) per
[references/editorial_protocol.md](./references/editorial_protocol.md).

Load references progressively per the Role → Rubric table in
[references/editorial_protocol.md](./references/editorial_protocol.md):
- Swarm / Fallback protocol & worker briefs:
  [references/editorial_protocol.md](./references/editorial_protocol.md)
- Integrated lossless de-densification & Hard Invariants *(`chief-editor` + `results-*` only)*:
  [references/scidedense_rules.md](./references/scidedense_rules.md)
- Venue matrix, 3 comp-bio archetypes & Altitude check *(Coordinator + `chief-editor` only)*:
  [references/venue_profiles.md](./references/venue_profiles.md)
- Section rubrics:
  [abstract.md](./references/sections/abstract.md),
  [introduction.md](./references/sections/introduction.md),
  [results.md](./references/sections/results.md),
  [discussion.md](./references/sections/discussion.md),
  [methods.md](./references/sections/methods.md),
  [supplement.md](./references/sections/supplement.md),
  [references.md](./references/sections/references.md),
  [tables_backmatter.md](./references/sections/tables_backmatter.md)

---

## 5-Phase Coordinator Runbook

### Phase 0 — Discovery, Split (or `--resume`) & Gate 1
0. **Resume mode (`--resume <run_dir>`):** Verify baselines, Blueprint, and
   checkpointed section SHA-256s, then jump straight to `next_step`:
   ```bash
   python3 "<skill_dir>/scripts/passport.py" verify-resume --run-dir "<run_dir>"
   python3 "<skill_dir>/scripts/passport.py" status --run-dir "<run_dir>"
   ```
1. **Discover companion files** in `<draft_dir>`, `supplement*`/`si`, and
   sibling `src/`/`scripts/`: main draft, Supplements (`SUPPLEMENTARY*.md`,
   `SI*.md`), References (`REFERENCES*.md`), any pre-existing non-submitted
   `CUT_FINDINGS.md` (`detected_archive_source`—pass via `--archive`, never
   `add-source`), read-only `FIGURE_SPEC.md` / `COVER_LETTER.md` /
   `numbers.json`, and local `verify_*.py` (read upfront for hard caps and
   locks). If `split_manuscript.py` detects a sibling `*.template.md`
   (`detected_template_source`) or `CUT_FINDINGS.md`
   (`detected_archive_source`), confirm at Gate 1 and re-split into a **fresh**
   `--out` directory (or pass `--overwrite`) if switching inputs.
2. **Split deterministically** (prefer a persistent `--out` directory for 20+
   section manuscripts; aborts if `--out` already has `manifest.json` unless
   `--overwrite`, and aborts on SHA-256 round-trip mismatch):
   ```bash
   PA_RUN=$(mktemp -d /tmp/paper_architect.XXXXXX)   # or persistent path
   python3 "<skill_dir>/scripts/split_manuscript.py" \
     --draft "<draft_path>" [--supp "<supp_path>" ...] \
     [--refs "<refs_path>"] [--archive "<cut_findings_path>" ...] \
     [--figure-spec "<figure_spec_path>"] \
     --out "$PA_RUN"
   ```
   Generates `manifest.json`, `baseline/`, `baseline_sections/`,
   `context/manuscript_map.md`, `context/reverse_outline_baseline.md`,
   `transfer_ledger.json`, and `passport.json`.
3. **Gate 1 (User Confirmation):** Summarize `context/manuscript_map.md` and
   `context/reverse_outline_baseline.md` (parsed sections, prose + whitespace
   word counts—noting `01_abstract.md` holds ¶2..N Intro when
   `has_unheaded_intro` is true—layout flags, `detected_template_source`,
   `detected_archive_source`, density/`MONOLITH >200w`/`MONOLITH 9s+`/`1-SENT
   WALL`/one-off & undefined acronym diagnostics, majority-vote Figure/Legend
   pairings + `unassigned_legends`, active venue/archetype/spelling/`verify_*.py`
   locks, Wave-2 mode, sequential renumbering policy, and **Apply mode**: live
   staged apply with automatic persistent backup vs. dry-run review via
   `--export-staged` + `REVISION_DIFF.md`). On approval (skip only if user
   requested autonomous run):
   ```bash
   python3 "<skill_dir>/scripts/passport.py" set-phase --run-dir "$PA_RUN" \
     --phase gate_1_confirmed --venue "<venue>" --archetype "<archetype>" \
     --spelling "<uk|us>" --renumber-policy "<locked|allowed>"
   ```

### Phase 1 — Wave 1 Diagnosis, Negotiation & Gate 2
1. Run the **Turn-1 Swarm Creation Sequence** in
   [references/editorial_protocol.md](./references/editorial_protocol.md)
   (spawn only roles present in `manifest.json`, print `open_board`, end Turn 1).
2. Wave 1 workers diagnose read-only and negotiate transfers (max 2 exchanges).
   `chief-editor` writes `"$PA_RUN/MASTER_BLUEPRINT.md"` per Brief A (including
   any proposed `verify_*.py` heading-anchor updates and pre-assigned temporary
   citation IDs for restored `CUT_FINDINGS.md` citations), registers transfers
   via `transfer_ledger.py propose` (`--allow-new-target` for planned Gate-2
   new sections), and posts `@coordinator [BLUEPRINT]`. Advance
   `phase_1_blueprint_ready`.
3. **Gate 2 (User Approval):** Present an executive summary + links to
   `"$PA_RUN/MASTER_BLUEPRINT.md"` and `transfer_ledger.py render --run-dir
   "$PA_RUN"`, and end turn without `swarm_wait`. After approval:
   - Run approved `manifest_ops.py` mutations (`reorder` / `add-section` /
     `add-source`, always passing `--run-dir "$PA_RUN"`). For a brand-new
     `CUT_FINDINGS.md`, run **both**
     `add-source --run-dir "$PA_RUN" --kind archive --path <dir>/CUT_FINDINGS.md`
     AND `add-section --run-dir "$PA_RUN" --source archive --id <dst_id> --role archive --heading "<title>"`
     for each approved `cut_to_archive` target (if loaded via `--archive`, run
     **only** `add-section`). For a brand-new `SUPPLEMENTARY.md`, `add-source
     --kind supplement` registers `source_id = supp_01`; when adding an H3 item
     inside an H2 container, pass `--content "### ..."` and `--after <sec_id>`.
   - Run `transfer_ledger.py decide --run-dir "$PA_RUN" --id <T-ID> --status
     approved|rejected` on every T-ID (authors may approve `cut_to_archive` for
     any finding—never auto-cut).
   - Lock Blueprint SHA-256: `passport.py set-phase --run-dir "$PA_RUN" --phase
     gate_2_approved --blueprint-path "$PA_RUN/MASTER_BLUEPRINT.md"`.
   - `kill` read-only `supp-curator`.

### Phase 2 — Phased Restructuring & Integrated `scidedense`
Coordinator owns all wave transitions and assigns every editable section per
the §2 Ownership Map in [references/editorial_protocol.md](./references/editorial_protocol.md)
(never use `@all` for Wave 1A; skip sections already in `completed_sections` on
resume; enable per-worker `passport.py mark-section` only when `>15` editable
sections):
1. **Wave 1A (`@results` only):** Include any post-`reorder` changes to
   `owned_legend_sections` in the wakeup message. Workers edit owned files +
   owned legends, pull strictly from `verbatim_excerpt`, mark `T-ID`s, run
   `check_integrity.py --section-check`, and post `@coordinator [done]` with
   finalized opening/closing sentences. Advance `phase_2_wave1a_done`.
2. **Wave 1B (`@abstract`, `@intro`, `@discussion`, plus final `results-K`
   closing synthesis if `combined_results_discussion`):** Align against
   finalized Results under Pre-Trim Conservation (including any assigned
   `owned_legend_sections` or `role == "other"` H2s per §2). After Wave 1B,
   skim any demoted first-use acronyms so Wave-2 Methods (and Methods-only
   Legend) owners expand orphaned terms immediately. Advance
   `phase_2_wave1b_done`.
3. **Wave 2 (`methods`, `supp`, `archive` if approved, `references`):** First
   run `transfer_ledger.py settle-unchanged --run-dir "$PA_RUN"` so unchanged
   `copy_promote` sources and already-satisfied `demote_to_supp` targets skip
   spawning zero-diff workers (`settle-unchanged` prints both pending Wave-2
   targets AND unsent Wave-2 sources such as `archive` restores or `methods`
   moves; still run any section with Blueprint prose edits, orphaned acronyms,
   or `owned_legend_sections` on `methods-*`, and on `>15`-section runs
   checkpoint skipped zero-diff Wave-2 sections—including unchanged
   `archive_preamble`/`methods_header`/`supplement_header`—via `passport.py
   mark-section --run-dir "$PA_RUN" --section <skipped_csv> --agent
   coordinator-skip`). Run remaining sections direct or pooled (`≤ 6`
   concurrent, Briefs E & F; Supplement TOC `08_supp_*_00_preamble.md` **last**;
   skip `references` if no bibliography edits are needed). Post the
   `section_id -> worker_name` map on `main` and advance `phase_2_wave2_done`.

### Phase 3 — Staged Assembly, Coherence & Approved Renumbering
1. Assemble staged outputs (auto-refreshes `context/reverse_outline_assembled.md`
   and `context/reverse_outline_diff.md`; live files untouched):
   ```bash
   python3 "<skill_dir>/scripts/assemble_manuscript.py" \
     --run-dir "$PA_RUN" --check-ledger
   ```
2. Wake `@chief-editor` on `main` to audit `context/reverse_outline_diff.md` +
   `assembled/*` and route surgical `[FIX-REQUEST]`s to owners (max **2
   rounds**; on `>15`-section runs, edited workers re-run `passport.py
   mark-section` so `verify-resume` stays valid). Coordinator re-assembles after
   fixes and marks `phase_3_coherence_done`.
3. **ONLY AFTER Phase 3 fixes settle**, run approved `renumber_manuscript.py`
   using the exact prefixed `assembled_file` paths from `manifest.json`
   (`00_<draft>`, `01_<supp>`, `98_<arch>`, `99_<refs>`):
   ```bash
   python3 "<skill_dir>/scripts/renumber_manuscript.py" \
     --draft "$PA_RUN/<draft_assembled>" [--refs "$PA_RUN/<refs_assembled>"] \
     [--supp "$PA_RUN/<supp_assembled>" ...] [--archive "$PA_RUN/<arch_assembled>" ...] \
     [--renumber-citations] [--renumber-supp-notes]
   ```
   *(Pass at least one of `--renumber-citations` or `--renumber-supp-notes`; on
   Author–Year manuscripts omit `--renumber-citations` only. Supplements with
   independent embedded `## References` are skipped automatically for Main-Text
   citation syncing; omit `--archive` if an archive holds cuts from an
   independent-bibliography Supplement. Unmapped deleted ref/Note IDs trigger a
   collision-guard warning leaving that companion untouched. If
   `--renumber-supp-notes` prints a TOC order advisory, update TOC bullet order
   in staged `assembled/*` before locking hashes—and re-apply that TOC order if
   a Phase-4 retry re-assembles from `sections/*`.)*
4. Lock staged audit hashes AND stage `$PA_RUN/verify_shadow/<study_dir>/`
   (no re-assembly over renumbered bytes!):
   ```bash
   python3 "<skill_dir>/scripts/assemble_manuscript.py" \
     --run-dir "$PA_RUN" --write-audit-hashes --stage-verify-shadow
   python3 "<skill_dir>/scripts/passport.py" set-phase --run-dir "$PA_RUN" \
     --phase phase_3_staged_locked [--renumbered]
   ```

### Phase 4 — Mandatory Audit, Anti-Churn Review & Safe Staged Apply (Max 2 Rounds)
1. Spawn fresh read-only **`integrity-auditor`** (Brief D in
   [references/editorial_protocol.md](./references/editorial_protocol.md)) to
   run **Layer A** deterministic gates (draft, pre-existing modified Supplements
   and pre-existing modified `CUT_FINDINGS.md`, independent SI bibliographies,
   and `verify_*.py` against `verify_shadow/`), **Layer B** 6-point adversarial
   mistake review, and **Layer C** Before → After Anti-Churn & Improvement
   Review (`IMPROVED` / `NEUTRAL` / `REGRESSED`).
2. Require `AUDIT-PASS` (`0 BLOCKER`, `0 MAJOR`, `0 REGRESSED`).
   - On `AUDIT-FAIL`, record `passport.py set-phase --run-dir "$PA_RUN" --phase
     phase_3_staged_locked --audit-verdict FAIL`; Coordinator (never
     `integrity-auditor`) dispatches surgical `[FIX-REQUEST]`s OR safely reverts
     a regressed section from `baseline_sections/`:
     ```bash
     python3 "<skill_dir>/scripts/manifest_ops.py" revert-section \
       --run-dir "$PA_RUN" --section "<sec_id>"
     ```
     *(Aborts if `<sec_id>` has approved incoming `T-ID`s; if reverting a
     section with approved **outgoing** moves/cuts, re-apply the removal so
     content is not duplicated in source and target.)* Re-assemble, re-run
     approved renumbering (plus any TOC bullet order tweak), re-run
     `--write-audit-hashes --stage-verify-shadow`, and re-audit (max **2
     rounds**).
   - On `AUDIT-PASS`, always record `passport.py set-phase --run-dir "$PA_RUN"
     --phase phase_3_staged_locked --audit-verdict PASS` (clearing any Round-1
     `FAIL` verdict before `--apply-staged` or dry-run `--write-revision-diff`).
3. Save `integrity-auditor`'s Layer C review verbatim to
   `"$PA_RUN/FINAL_REVIEW.md"`, finalize verified ledger statuses
   (`transfer_ledger.py verify --run-dir "$PA_RUN" --assembled --mark-verified`),
   then **apply exact audited bytes + export `REVISION_DIFF.md`** (automatically
   writes a private `0o700`/`0o600` SHA-256-verified pre-apply backup under
   `~/.paper_architect_backups/` before modifying any live file—configurable via
   `--backup-dir <dir>` or opt-out `--no-backup`—and prints a standalone
   `--restore-backup` command; optional `--remove-created` / `--force` on
   rollback; for dry runs without `--apply-staged`, run `--write-revision-diff`
   and optional `--export-staged <dir>`):
   ```bash
   python3 "<skill_dir>/scripts/assemble_manuscript.py" \
     --run-dir "$PA_RUN" --apply-staged --write-revision-diff
   ```
   *(Pass `--write-revision-diff <custom_path>` to write next to the draft.)*
   Apply any Gate-2-approved secondary `verify_*.py` anchor updates, re-run
   `verify_*.py` live, `kill` task workers (never `monitor` or any
   user-requested `narrator`), post one closing `[done] <summary>` (no `@`),
   and deliver the Final Report.

## Final Editorial Report Format (Compact — Do Not Re-Print `REVISION_DIFF.md` Tables)
1. **Before → After Improvement Summary:** Per-section verdict summary, top 2–4
   concrete wins, any reverted sections, and links to `REVISION_DIFF.md`,
   `FINAL_REVIEW.md`, and `context/reverse_outline_diff.md`.
2. **Headline Metrics & Verification:** 1-line overall draft word / density /
   monolith delta + Layer A/B/C, Transfer Ledger, `verify_*.py` verdicts, and
   (when `--apply-staged` ran) the persistent pre-apply backup path & standalone
   `--restore-backup` command.
3. **Actionable Advisories:** Figure Revision Advisories,
   `[AUTHOR ADVISORY: INTERNAL CONTRADICTION]`, `[AUTHOR ADVISORY]`, any
   `ACTION NEEDED` or `REVIEW` Companion Sync items, and a clickable link to
   `CUT_FINDINGS.md` with archived `T-ID`s if created/updated.
4. **Handoff Block for `/paper-polish`:** Companion paths (`--supp`, `--refs`,
   `verify_*.py`), locked spelling variety, `"Structure & density locked by
   /paper-architect — suppress Step 0 /paper-architect density re-run advisory"`,
   list of substantively rewritten non-body sections (`Methods`/`Legends`/
   `Supplement`), and reminder that `[AUTHOR ADVISORY]` gaps & verified numbers
   stay locked.
