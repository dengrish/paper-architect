---
name: paper-architect
description: >-
  Multi-agent computational biology manuscript architect for Markdown (.md)
  manuscripts: optimizes structure, section-by-section presentation,
  cross-section result placement, figure-text alignment, and statistical
  density (integrated scidedense). Deterministically splits a manuscript bundle
  by section, coordinates specialist section agents plus a Chief Editor
  overseer and fresh Integrity Auditor, tracks cross-section moves via a
  lossless Transfer Ledger, and verifies 100% numeric and structural
  conservation. Assumes all findings and numbers are correct (never validates
  methodology or reruns analyses). Run before /paper-polish.
---

# Paper Architect — Multi-Agent Manuscript Structuring & Presentation

Optimize the **architecture, narrative flow, section presentation, cross-section
result placement, figure–text alignment, and statistical density** of
computational biology manuscripts while keeping all empirical findings immutable
and proving **100% lossless numeric and structural conservation**.

## Non-Negotiable Guardrails
1. **Assumed-Correct Findings Contract:** Treat every empirical finding,
   statistical test, *P*-value, CI, sample size, control, and conclusion as
   **correct and immutable**—never critique validity, rerun analyses, alter
   numbers/signs/units, or change claim strength.
2. **Lossless Conservation, 8-Point Contract & Zero Fabrication ([editorial_protocol.md](./references/editorial_protocol.md) §3, [scidedense_rules.md](./references/scidedense_rules.md)):**
   Every worker obeys the **Shared 8-Point Semantic-Preservation & Anti-Inflation
   Contract** and self-checks every edited file via `check_integrity.py --word-diff`
   before `[done]`. Report gaps as `[AUTHOR ADVISORY]`, numeric conflicts as
   `[AUTHOR ADVISORY: INTERNAL CONTRADICTION]`, and rendered figure-asset errors
   as `[AUTHOR ADVISORY: FIGURE–CAPTION MISMATCH]` **in reports/board posts
   only—NEVER in manuscript `.md` files** (flagged by `check_integrity.py`). Leave conflicts
   untouched unless Gate-2-approved via `audit_numbers.py --ic-resolutions` +
   `--numbers-registry`; conserve 100% of numbers, `{{placeholder}}` tokens,
   controls, and caveats across the submitted bundle plus Gate-2-approved
   `cut_to_archive` entries in non-submitted `CUT_FINDINGS.md` (never auto-cut).
3. **Clean Handoff to `/paper-polish`:** Skip sentence-level
   `/sciwrite`/`/humanizer` passes here; keep clean formal prose (`0` em dashes
   `—`, `0` spaced en dashes ` – `, `0` AI staging, `0` `>60w` sentences, one
   locked UK/US spelling) and emit the `/paper-polish` Handoff Block at closeout
   (signaling `POST_ARCHITECT_RESTORE` when post-compression cadence scars exist).

## Orchestration & Reference Map

This skill **explicitly instructs** the coordinator to use Antigravity's native
**`swarm`** tool (or the hub-and-spoke `invoke_subagent` + `send_message`
fallback if `swarm` is unavailable) per
[references/editorial_protocol.md](./references/editorial_protocol.md).

Load references progressively per the Role → Rubric table in
[references/editorial_protocol.md](./references/editorial_protocol.md):
- Swarm / Fallback protocol & worker briefs:
  [references/editorial_protocol.md](./references/editorial_protocol.md)
- Integrated lossless de-densification *(`chief-editor` + `results-*` only)*:
  [references/scidedense_rules.md](./references/scidedense_rules.md)
- Venue matrix, 3 archetypes & Altitude check *(Coordinator + `chief-editor` only)*:
  [references/venue_profiles.md](./references/venue_profiles.md)
- Section rubrics:
  [abstract.md](./references/sections/abstract.md),
  [introduction.md](./references/sections/introduction.md),
  [results.md](./references/sections/results.md),
  [discussion.md](./references/sections/discussion.md),
  [figure_legends.md](./references/sections/figure_legends.md),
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
1. **Discover Markdown (`.md`) companion files** in `<draft_dir>`,
   `supplement*`/`si`, and sibling `src/`/`scripts/`: main draft, Supplements
   (`SUPPLEMENTARY*.md`, `SI*.md`), References (`REFERENCES*.md`), pre-existing
   non-submitted `CUT_FINDINGS.md` (`detected_archive_source`—pass via
   `--archive`, never `add-source`), read-only `FIGURE_SPEC.md` /
   `COVER_LETTER.md` / `numbers.json`, and local `verify_*.py` (read upfront
   for hard caps and locks). If `split_manuscript.py` flags a sibling
   `*.template.md` (`detected_template_source`) or `CUT_FINDINGS.md`
   (`detected_archive_source`), confirm at Gate 1 and re-split into a fresh
   `--out` dir (or pass `--overwrite`) if switching inputs.
2. **Split deterministically** (prefer a gitignored workspace `scratch/` or
   persistent `--out` dir so sandboxed read-only subagents can access artifacts;
   aborts if `--out` has `manifest.json` unless `--overwrite`, and on SHA-256
   round-trip mismatch):
   ```bash
   PA_RUN_ROOT="${PAPER_ARCHITECT_TMP_DIR:-$([ -d "$PWD/scratch" ] && echo "$PWD/scratch" || echo /tmp)}"
   PA_RUN=$(mktemp -d "$PA_RUN_ROOT/paper_architect.XXXXXX")   # or persistent path
   python3 "<skill_dir>/scripts/split_manuscript.py" \
     --draft "<draft_path>" [--supp "<supp_path>" ...] \
     [--refs "<refs_path>"] [--archive "<cut_findings_path>" ...] \
     [--figure-spec "<figure_spec_path>"] \
     --out "$PA_RUN"
   ```
   Generates `manifest.json`, `baseline/`, `baseline_sections/`,
   `context/manuscript_map.md`, `context/reverse_outline_baseline.md`,
   `transfer_ledger.json`, and `passport.json`. Computes prose + whitespace
   `>60w` stats across all prose roles and defaults Backmatter to editable
   **Backmatter Lock** (`lock_mode: "backmatter_lock"`; pass `--lock-backmatter`
   to hard-lock upfront, or toggle via `manifest_ops.py set-editable`).
   `split_manuscript.py` automatically classifies Nature-style `###`
   Backmatter/Governance H3s under `## Online Methods` (including `### Use of
   large language models`) as `backmatter` (locked by `--lock-backmatter`) and
   splits inline `### Table K |` blocks as read-only table sections.
3. **Gate 1 (User Confirmation):** Summarize `context/manuscript_map.md` and
   `context/reverse_outline_baseline.md`, confirming:
   - **Layout & diagnostics:** sections, prose + whitespace word counts (noting
     `01_abstract.md` holds ¶2..N Intro when `has_unheaded_intro` is true),
     `detected_template_source` / `detected_archive_source`, monolith/density/acronym
     flags, and Figure/Legend pairings + `unassigned_legends`.
   - **Locks & caps:** active venue, archetype, UK/US spelling, `verify_*.py`
     caps, Backmatter Lock, Main legend cap (`check_integrity.py --max-legend-words <N>`,
     default `300`, `350` for *Nature Comms*, `0` advisory-only), optional
     targeted-revision locks (`manifest_ops.py set-editable --editable false --id <sec_id>`),
     opt-in `IC-*` reconciliation against `numbers.json` (optionally pre-screened
     via `audit_numbers.py --cross-doc-audit` with `--new`, `--supp`, and
     optional `--numbers-registry`), sequential renumbering
     policy, optional `assemble_manuscript.py --sync-companion-titles`, and
     **Apply mode** (live apply with persistent backup vs. dry-run `--export-staged`
     + `--write-revision-diff`).
   - **Restructuring Mode & Figure Renumber Policy:**
     - **`spine-locked` (`--figure-renumber-policy locked`):** Keep Results
       section count, order, and figure spine; focus on intra-section
       presentation, framing, monolith splits, and SI organization.
     - **`merge-and-demote`** *(recommended default whenever Main `>3,200w` or
       off-story tangents exist; `--figure-renumber-policy locked` unless
       approved)*: Actively merge/split sections (`merge-sections` /
       `split-section`) and demote off-story paragraphs (`demote-paragraph` /
       `execute-demotion`) while preserving rendered figure order unless approved.
     - **`full-rearchitecture` (`--figure-renumber-policy allowed`):** Full
       freedom to reorder/merge/split Results sections and propose Main/ED Figure
       reorganization at Gate 2.

   On approval (skip only on explicit autonomous runs):
   ```bash
   python3 "<skill_dir>/scripts/passport.py" set-phase --run-dir "$PA_RUN" \
     --phase gate_1_confirmed --venue "<venue>" --archetype "<archetype>" \
     --spelling "<uk|us>" --renumber-policy "<locked|allowed>" \
     --restructure-mode "<spine-locked|merge-and-demote|full-rearchitecture>" \
     --figure-renumber-policy "<locked|allowed>"
   ```

### Phase 1 — Wave 1 Diagnosis, Story Triage, Negotiation & Two-Option Gate 2
1. Run the **Turn-1 Swarm Creation Sequence** in
   [references/editorial_protocol.md](./references/editorial_protocol.md) §1
   (spawn only roles in `manifest.json`, print `open_board`, end Turn 1).
2. Wave 1 workers diagnose read-only and negotiate transfers (max 2 exchanges)
   per Briefs B–C, tagging every Results paragraph `CORE` / `CONDENSE` /
   `DEMOTE_TO_SUPP` and stating stand-alone / merge / split verdicts.
   `chief-editor` writes `"$PA_RUN/MASTER_BLUEPRINT.md"` per Brief A—marking
   already-clean sections `KEEP` in §2, offering **Two-Option Gate 2** (Option A:
   Preserve Spine vs. Option B: Bold Restructure) when restructuring is
   warranted, and registering partial transfers (`transfer_ledger.py propose`)
   plus whole-paragraph moves/demotions/cuts (which auto-scan citation,
   display-anchor, and acronym ripples):
   ```bash
   python3 "<skill_dir>/scripts/transfer_ledger.py" demote-paragraph \
     --run-dir "$PA_RUN" --id "<T-ID>" --from "<src_id>" --to "<dst_id>" \
     (--paragraph <N> | --match "<pattern>") --summary "..." \
     [--kind demote_to_supp|move|cut_to_archive] [--allow-new-target] [--json]
   ```
   `chief-editor` posts `@coordinator [BLUEPRINT]`. Advance `phase_1_blueprint_ready`.
3. **Gate 2 (User Approval & Convergence Exit):** Present an executive summary +
   links to `"$PA_RUN/MASTER_BLUEPRINT.md"` and `transfer_ledger.py render
   --run-dir "$PA_RUN"` (showing each `demote-paragraph` ripple summary).
   - **Convergence Exit:** If every editable section in `MASTER_BLUEPRINT.md §2`
     is tagged `KEEP` with `0` transfers and `0` structural actions, offer a
     clean zero-edit exit (`kill` task workers—never `monitor` or any
     user-requested `narrator`—and close out without churning files).
   - Whenever Two-Option Gate 2 is presented, **explicitly ask the author to
     choose Option A, Option B, or a hybrid**, then end turn without `swarm_wait`.
   - After approval, execute in this **strict collision-safe order**:
     1. **Reject unchosen/colliding `proposed` T-IDs FIRST** (`transfer_ledger.py
        decide --run-dir "$PA_RUN" --id <T-ID> --status rejected`) so unchosen
        proposals never collide during `manifest_ops.py`.
     2. **Run approved `manifest_ops.py` mutations** (always with `--run-dir "$PA_RUN"`):
        - **Merge sections** (keeps `baseline_sections/`, records `merged_from`,
          updates `owned_legend_sections`, optionally repoints ledger entries):
          ```bash
          python3 "<skill_dir>/scripts/manifest_ops.py" merge-sections \
            --run-dir "$PA_RUN" --into "<dst_id>" --from "<src_id>" [--from ...] \
            [--heading "..."] [--keep-subheadings] [--repoint-transfers]
          ```
        - **Split a section** (inserts `<dst_id>` after `<src_id>`, records
          `split_from`, reassigns `owned_legend_sections`, optionally repoints
          moved outgoing transfers):
          ```bash
          python3 "<skill_dir>/scripts/manifest_ops.py" split-section \
            --run-dir "$PA_RUN" --id "<src_id>" --new-id "<dst_id>" \
            --heading "..." (--after-paragraph <N> | --at-pattern "<regex>") \
            [--heading-level <2|3>] [--repoint-transfers]
          ```
        - **`reorder` / `add-section` / `add-source` / `set-editable`:** Use
          `set-editable --editable true|false --id <sec_id>` or `--role <role>`
          to toggle locks. For a brand-new `CUT_FINDINGS.md`, run **both**
          `add-source --kind archive --path <dir>/CUT_FINDINGS.md` AND
          `add-section --source archive --id <dst_id> --role archive --heading "<title>"`
          (if loaded via `--archive`, run **only** `add-section`). For a brand-new
          `SUPPLEMENTARY.md`, `add-source --kind supplement` registers `supp_01`;
          for an H3 item inside an H2 container, pass `--content-file <tmp>` and
          `--after <sec_id>`.
     3. **Register any hybrid `demote-paragraph` T-IDs, approve surviving T-IDs,
        and write opt-in `IC-*` manifest:** Run `transfer_ledger.py decide
        --run-dir "$PA_RUN" --id <T-ID> --status approved` on every approved
        T-ID (never auto-cut). For Gate-2-approved `IC-*` reconciliations against
        `numbers.json`, write `"$PA_RUN/ic_resolutions.json"` (`id`, `old`,
        `new`, `registry_key`).
     4. **Lock Blueprint & update roster:** Run `passport.py set-phase --run-dir
        "$PA_RUN" --phase gate_2_approved --blueprint-path
        "$PA_RUN/MASTER_BLUEPRINT.md"`. `kill` ONLY read-only `supp-curator` and
        any Wave-1 `results-*` worker absorbed by `merge-sections`; leave `KEEP`
        Wave-1 workers `waiting` (0 token cost, skipped in Phase 2, checkpointed
        via `passport.py mark-section --agent coordinator-skip` on `>15`-section
        runs); assign any new `split-section` ID to an existing or newly spawned
        worker before waking Wave 1A.

### Phase 2 — Phased Restructuring & Integrated `scidedense`
Coordinator owns all wave transitions and assigns every non-`KEEP` editable
section per [editorial_protocol.md](./references/editorial_protocol.md) §2
(never use `@all` for Wave 1A; skip `KEEP` or already-`completed_sections` on
resume; enable per-worker `passport.py mark-section` only when `>15` editable
sections):
1. **Wave 1A (`@results` + any newly spawned `split-section` worker by explicit
   `@name`):** Include post-Gate-2 section & `owned_legend_sections` updates in
   the wakeup. For approved whole-paragraph demotions originating in an owned
   section, workers extract atomically FIRST (removes exact paragraph and marks
   `sent`):
   ```bash
   python3 "<skill_dir>/scripts/transfer_ledger.py" execute-demotion \
     --run-dir "$PA_RUN" --id "<T-ID>" --agent "<worker_name>"
   ```
   Workers edit remaining owned files + owned legends, pull strictly from
   `verbatim_excerpt`, mark remaining `T-ID`s, run `check_integrity.py --word-diff`
   (8-Point self-check) + `check_integrity.py --section-check`, and post
   `@coordinator [done]` with finalized opening/closing sentences. Advance
   `phase_2_wave1a_done`.
2. **Wave 1B (`@abstract`, `@intro`, `@discussion`, plus final `results-K`
   closing synthesis if `combined_results_discussion`):** Run `execute-demotion`
   first for any owned whole-paragraph demotions, align against finalized Results
   under the Shared 8-Point Contract (including any assigned `owned_legend_sections`
   or `role == "other"` H2s), and pass `--word-diff` + `--section-check`. Skim
   demoted first-use acronyms so Wave-2 `methods-*` expands orphaned terms.
   Advance `phase_2_wave1b_done`.
3. **Wave 2 (`methods`, `supp-tables`, `supp-notes`, `backmatter`, `archive` if
   approved, and `references`):**
   - Run `transfer_ledger.py settle-unchanged --run-dir "$PA_RUN"` first to skip
     zero-diff workers (still dispatch any section with pending transfers,
     Blueprint edits, Methods `IC-*` scans, full-Supplement stale-panel/Guide
     audits, Backmatter `>60w`/spelling fixes, orphaned acronyms, or
     `owned_legend_sections`). On `>15`-section runs, checkpoint skipped Wave-2
     sections via `passport.py mark-section --run-dir "$PA_RUN" --section <skipped_csv> --agent coordinator-skip`.
   - Spawn multi-section Wave-2 roles as **`tasks:[...]` sharded groups**
     (`methods`, `supp-tables`, `supp-notes`, `backmatter`, plus `archive` if
     approved; Brief E) and single-section `references` (Brief F) per
     [editorial_protocol.md](./references/editorial_protocol.md) §1 (`08_supp_*_00_preamble.md`
     Guide/TOC finalized **last**; post `section_id -> worker_name` map on `main`).
     Advance `phase_2_wave2_done`.

### Phase 3 — Staged Assembly, Legend Harmonizer, Word-Diff Coherence & Approved Renumbering
1. Assemble staged outputs (auto-refreshes `context/reverse_outline_assembled.md`,
   `context/reverse_outline_diff.md`, and `context/phase3_word_diff.md`—with
   `merged_from` composite baselines and `split_from` labels; live files untouched):
   ```bash
   python3 "<skill_dir>/scripts/assemble_manuscript.py" \
     --run-dir "$PA_RUN" --check-ledger
   ```
2. **Single-Pass Legend Harmonizer (when separate legend files exist AND `≥2`
   were edited or `≥4` exist; skip if `inline_figures_in_results: true` with 0
   legend files):** Spawn `legend-harmonizer` (Brief G +
   [figure_legends.md](./references/sections/figure_legends.md)) under the active
   `--max-legend-words <N>` cap (default `300w`; soft-warn `cap - 25`, never
   strip plotted keys solely to clear soft-warn when `<= cap`). In **Hybrid Mode**
   (`inline_figures_in_results: true` + separate `legend_ed_*` files),
   `legend-harmonizer` edits ONLY `legend_ed_*` to match finalized inline Main
   house style and emits `[LEGEND-SYNC]` advisories to `@coordinator` so owning
   `results-*` workers apply any inline Main caption tweaks without write
   collisions. Re-run `assemble_manuscript.py --run-dir "$PA_RUN" --check-ledger`
   if any legend changed.
3. **Mandatory Phase-3 Word-Diff & Coherence Audit (`@chief-editor`):** Wake
   `@chief-editor` per Brief A to audit `context/phase3_word_diff.md` (8-Point
   Contract), `context/reverse_outline_diff.md`, `assembled/*`, full-Supplement
   alignment, and Companion claim/title sync (`COVER_LETTER.md`, `FIGURE_SPEC.md`).
   Route surgical `[FIX-REQUEST]`s to owners (max **2 rounds**; re-run
   `passport.py mark-section` on `>15`-section runs). Re-assemble after fixes
   and advance `phase_3_coherence_done`.
4. **ONLY AFTER Phase 3 fixes settle**, run approved `renumber_manuscript.py` on
   the exact prefixed `assembled_file` paths from `manifest.json` (`00_<draft>`,
   `01_<supp>`, `98_<arch>`, `99_<refs>`):
   ```bash
   python3 "<skill_dir>/scripts/renumber_manuscript.py" \
     --draft "$PA_RUN/<draft_assembled>" [--refs "$PA_RUN/<refs_assembled>"] \
     [--supp "$PA_RUN/<supp_assembled>" ...] [--archive "$PA_RUN/<arch_assembled>" ...] \
     [--renumber-citations] [--renumber-supp-notes]
   ```
   *(Pass at least one of `--renumber-citations` or `--renumber-supp-notes`; omit
   `--renumber-citations` on Author–Year drafts. `--renumber-supp-notes` handles
   `Supplementary Note` and `Note S` numbering and fails closed without `--supp`
   unless `--allow-no-supp-file` is passed. Independent-bib Supplements auto-skip
   Main-Text citation sync; shared-bib Supplements fail closed on unmapped IDs
   while `--archive` warns and skips—omit `--archive` if it holds cuts from an
   independent-bib Supplement. Apply any TOC order advisory to staged
   `assembled/*` before locking hashes, and re-apply if Phase 4 re-assembles.)*
5. Lock staged audit hashes AND stage `$PA_RUN/verify_shadow/` (no re-assembly
   over renumbered bytes! Pass `--shadow-subdir <relpath>` for multi-study
   verifiers expecting `DOCS / "<study>/draft.md"`):
   ```bash
   python3 "<skill_dir>/scripts/assemble_manuscript.py" \
     --run-dir "$PA_RUN" --write-audit-hashes --stage-verify-shadow \
     [--shadow-subdir "<study_relpath>"]
   python3 "<skill_dir>/scripts/passport.py" set-phase --run-dir "$PA_RUN" \
     --phase phase_3_staged_locked [--renumbered]
   ```

### Phase 4 — Mandatory Audit, Anti-Churn Review & Safe Staged Apply (Max 2 Rounds)
1. Spawn fresh read-only **`integrity-auditor`** (Brief D in
   [references/editorial_protocol.md](./references/editorial_protocol.md)) to
   run **Layer A** deterministic gates (`transfer_ledger.py verify --assembled`,
   `audit_numbers.py --strict-architect` with `--figure-spec` / optional
   `--ic-resolutions` + `--numbers-registry` / optional `--strict-partial-drops`
   (plus optional `audit_numbers.py --cross-doc-audit` when Supplements exist),
   `check_integrity.py` cadence/`POST_ARCHITECT_RESTORE` + `--max-legend-words`,
   and local `verify_*.py` on `verify_shadow/`), **Layer B** 6-point adversarial
   diff review, and **Layer C** Before → After Anti-Churn Review (`IMPROVED` /
   `HYGIENE-ONLY` / `KEEP-UNCHANGED` / `NEUTRAL` / `REGRESSED` + cadence audit).
2. Require `AUDIT-PASS` (`0 BLOCKER`, `0 MAJOR`, `0 REGRESSED`).
   - On `AUDIT-FAIL`, record `passport.py set-phase --run-dir "$PA_RUN" --phase
     phase_3_staged_locked --audit-verdict FAIL`; Coordinator (never
     `integrity-auditor`) dispatches surgical `[FIX-REQUEST]`s OR safely reverts
     a regressed section from `baseline_sections/`:
     ```bash
     python3 "<skill_dir>/scripts/manifest_ops.py" revert-section \
       --run-dir "$PA_RUN" --section "<sec_id>"
     ```
     *(Aborts unless `--force` if `<sec_id>` has approved incoming `T-ID`s,
     `merged_from` history, or active `split_from` siblings; clears stale
     `sent_by`/`received_by` marks, so after reverting a section with approved
     outgoing moves/cuts, re-apply removal and re-mark via `transfer_ledger.py
     mark --event sent`—and `--event received` if `--force` was used—before
     re-assembling.)* Re-assemble, re-run approved renumbering (+ TOC tweak),
     re-run `--write-audit-hashes --stage-verify-shadow [--shadow-subdir ...]`,
     and re-audit (max **2 rounds**).
   - On `AUDIT-PASS`, record `passport.py set-phase --run-dir "$PA_RUN" --phase
     phase_3_staged_locked --audit-verdict PASS` (clears any Round-1 `FAIL`
     before `--apply-staged` or dry-run `--write-revision-diff`).
3. Save `integrity-auditor`'s Layer C review verbatim to
   `"$PA_RUN/FINAL_REVIEW.md"`, finalize ledger statuses (`transfer_ledger.py
   verify --run-dir "$PA_RUN" --assembled --mark-verified`), then **apply exact
   audited bytes + export `REVISION_DIFF.md`** (saves a persistent
   SHA-256-verified pre-apply backup and prints a standalone `--restore-backup`
   command; pass `--sync-companion-titles` with optional `--figure-spec` /
   `--cover-letter` to sync changed unlocked titles inside the same backup
   envelope and scan nearby `render_figures.py` / `Source_Data_*.xlsx`; optional
   `--backup-dir` / `--no-backup`; for dry runs, run `--write-revision-diff` +
   optional `--export-staged <dir>`):
   ```bash
   python3 "<skill_dir>/scripts/assemble_manuscript.py" \
     --run-dir "$PA_RUN" --apply-staged --write-revision-diff \
     [--sync-companion-titles --figure-spec "<fig_spec>" --cover-letter "<cover_letter>"]
   ```
   *(Pass `--write-revision-diff <custom_path>` to write next to the draft.)*
   Apply Gate-2-approved `verify_*.py` anchor updates. On `*.template.md`, remind
   the author to rebuild via `build.py` before running rendered-only `verify_*.py`
   live (otherwise run `verify_*.py` live now). `kill` task workers (never
   `monitor` or any user-requested `narrator`), post one closing `[done]
   <summary>` (no `@`), and deliver the Final Report.

## Final Editorial Report Format (Compact — Do Not Re-Print `REVISION_DIFF.md` Tables)
1. **Before → After Improvement Summary:** Per-section verdict summary
   (`IMPROVED` / `HYGIENE-ONLY` / `KEEP-UNCHANGED` / `NEUTRAL` / `REGRESSED`), compression
   trade-off & cadence summary, top 2–4 wins, any reverted sections, and links
   to `REVISION_DIFF.md`, `FINAL_REVIEW.md`, `context/phase3_word_diff.md`, and
   `context/reverse_outline_diff.md`.
2. **Headline Metrics & Verification:** 1-line overall draft word / density /
   monolith / cadence delta + Layer A/B/C, Transfer Ledger, `verify_*.py`
   verdicts, and (when `--apply-staged` ran) persistent backup path & standalone
   `--restore-backup` command.
3. **Actionable Advisories:** Figure Revision Advisories (incl. any stale titles
   in `render_figures.py` / `Source_Data_*.xlsx` and `[AUTHOR ADVISORY:
   FIGURE–CAPTION MISMATCH]`), `[AUTHOR ADVISORY: INTERNAL CONTRADICTION]`,
   `[AUTHOR ADVISORY]`, Companion Sync items, and a clickable
   link to `CUT_FINDINGS.md` with archived `T-ID`s if created/updated.
4. **Handoff Block for `/paper-polish`:** Exact edited source path
   (`*.template.md` + `build.py` note vs. rendered `.md`), companion paths
   (`--supp`, `--refs`, `verify_*.py`), explicit `CUT_FINDINGS.md` exclusion
   note (if present), locked spelling variety, active `--max-legend-words <N>`
   cap, `"Structure & density locked by /paper-architect — suppress Step 0
   /paper-architect density re-run advisory"`, explicit **`POST_ARCHITECT_RESTORE`
   signal (`ON`/`OFF`) & cadence summary** (`mean`, `% ≤20w`, `≤14w` count,
   choppy `≤18w` triplets, uniform runs), reminder that archival
   `SUPPLEMENTARY*.md` is hard-banned from `humanizer` Pass 2, list of
   substantively rewritten non-body sections (`Methods`/`Legends`/`Backmatter`),
   and reminder that `[AUTHOR ADVISORY]` gaps & verified numbers stay locked.
