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
2. **Lossless Conservation, 8-Point Anti-Inflation Contract & Zero Fabrication ([editorial_protocol.md](./references/editorial_protocol.md) §3, [scidedense_rules.md](./references/scidedense_rules.md)):**
   Every worker obeys the **Shared 8-Point Semantic-Preservation & Anti-Inflation Contract** (`editorial_protocol.md` §3) and runs a word-diff self-check against `baseline_sections/` before `[done]`. Log missing facts/citations as `[AUTHOR ADVISORY]` and genuine numeric conflicts as `[AUTHOR ADVISORY: INTERNAL CONTRADICTION]` **in reports/board posts only—NEVER write literal `[AUTHOR ADVISORY...]` strings into manuscript `.md` files** (flagged by `check_integrity.py`). Leave numeric conflicts untouched unless explicitly approved at Gate 2 via `--ic-resolutions` verified against `--numbers-registry <numbers.json>`; conserve 100% of numbers, `{{placeholder}}` tokens, controls, `NS` flags, and caveats across the submitted bundle plus Gate-2-approved `cut_to_archive` entries in non-submitted `CUT_FINDINGS.md` (never auto-cut; enforced by `audit_numbers.py --strict-architect`, `check_integrity.py`, and `transfer_ledger.py verify`).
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
- Integrated lossless de-densification & Hard Invariants *(`chief-editor` + `results-*` only)*:
  [references/scidedense_rules.md](./references/scidedense_rules.md)
- Venue matrix, 3 comp-bio archetypes & Altitude check *(Coordinator + `chief-editor` only)*:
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
   (`SUPPLEMENTARY*.md`, `SI*.md`), References (`REFERENCES*.md`), any
   pre-existing non-submitted `CUT_FINDINGS.md` (`detected_archive_source`—pass
   via `--archive`, never `add-source`), read-only `FIGURE_SPEC.md` /
   `COVER_LETTER.md` / `numbers.json`, and local `verify_*.py` (read upfront
   for hard caps and locks). If `split_manuscript.py` detects a sibling
   `*.template.md` (`detected_template_source`) or `CUT_FINDINGS.md`
   (`detected_archive_source`), confirm at Gate 1 and re-split into a **fresh**
   `--out` directory (or pass `--overwrite`) if switching inputs.
2. **Split deterministically** (prefer a gitignored workspace `scratch/` or persistent `--out` directory so sandboxed read-only subagents can access run artifacts cleanly; aborts if `--out` already has `manifest.json` unless `--overwrite`, and aborts on SHA-256 round-trip mismatch):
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
   `transfer_ledger.json`, and `passport.json`. `split_manuscript.py` computes
   both `count_words` (`max_sentence_words`/`sentences_gt_60w`) and whitespace
   (`ws_max_sentence_words`/`ws_sentences_gt_60w`) stats across **all** prose
   roles (including `backmatter` and `supplement`) and defaults Backmatter
   sections (`role == "backmatter"`) to `editable: true` under **Backmatter
   Lock** (`lock_mode: "backmatter_lock"`; pass `--lock-backmatter` to hard-lock
   upfront, or toggle later via `manifest_ops.py set-editable`).
3. **Gate 1 (User Confirmation):** Summarize `context/manuscript_map.md` and
   `context/reverse_outline_baseline.md` (sections, prose + whitespace word
   counts—noting `01_abstract.md` holds ¶2..N Intro when `has_unheaded_intro`
   is true—layout flags, `detected_template_source`, `detected_archive_source`,
   density/monolith/acronym diagnostics across body, Backmatter, and Supplement,
   Figure/Legend pairings + `unassigned_legends`, active venue/archetype/spelling/
   `verify_*.py`/Backmatter Lock/legend-cap (`--max-legend-words <N>`, default
   `300`, `350` for *Nature Comms*, `0` advisory-only) settings, optional
   targeted-revision section lock (`manifest_ops.py set-editable --editable
   false --id <sec_id>` on untouched sections), Wave-2 sharding mode, opt-in
   `IC-*` reconciliation policy against `numbers.json`, sequential renumbering
   policy, optional `--sync-companion-titles`, **Apply mode** [live staged apply
   with automatic persistent backup vs. dry-run `--export-staged` +
   `REVISION_DIFF.md`], and the explicit **Restructuring Mode & Figure Renumber
   Policy**):
   - **`spine-locked` (`--figure-renumber-policy locked`):** Keep current Results
     section count, order, and figure spine; focus on intra-section
     presentation, framing, monolith splits, and SI organization.
   - **`merge-and-demote`** *(recommended default whenever Main `>3,200w` or
     draft contains off-story tangents; `--figure-renumber-policy locked` unless
     approved)*: Actively merge thin/overlapping sections
     (`manifest_ops.py merge-sections`), split overloaded sections
     (`manifest_ops.py split-section`), and demote off-story paragraphs to
     Supplement/Extended Data (`transfer_ledger.py demote-paragraph` /
     `execute-demotion`) while keeping rendered Main Figure order intact unless
     approved.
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
   [references/editorial_protocol.md](./references/editorial_protocol.md)
   (spawn only roles present in `manifest.json`, print `open_board`, end Turn 1).
2. Wave 1 workers diagnose read-only and negotiate transfers (max 2 exchanges).
   Under the **anti-turf-inertia mandate** (Brief B), every `results-1..K`
   worker tags **every** paragraph in its section as `CORE`, `CONDENSE`, or
   `DEMOTE_TO_SUPP` and explicitly states whether its section should stand
   alone, merge into an adjacent section, or split into two. `chief-editor`
   writes `"$PA_RUN/MASTER_BLUEPRINT.md"` per Brief A—including the
   **Paragraph-Level Story Triage** table for Main Results & Discussion (tagging
   already-clean sections `KEEP` in §2 so repeat runs converge cleanly without
   churn), **Two-Option Gate 2** (**Option A — Preserve Section/Figure Spine**
   vs. **Option B — Bold Restructure**, offered whenever `--restructure-mode` is
   `merge-and-demote` or `full-rearchitecture` AND genuine structural
   opportunities exist; never force artificial splits/merges on a clean spine),
   any proposed `verify_*.py` heading-anchor updates, and pre-assigned temporary
   citation IDs for restored `CUT_FINDINGS.md` citations—registers partial moves
   via `transfer_ledger.py propose` and whole-paragraph demotions/moves/cuts via
   `transfer_ledger.py demote-paragraph` (which runs an automatic citation,
   display-anchor, and acronym ripple scan; pass `--allow-new-target` for
   planned Gate-2 new sections):
   ```bash
   python3 "<skill_dir>/scripts/transfer_ledger.py" demote-paragraph \
     --run-dir "$PA_RUN" --id "<T-ID>" --from "<src_id>" --to "<dst_id>" \
     (--paragraph <N> | --match "<pattern>") --summary "..." \
     [--kind demote_to_supp|move|cut_to_archive] [--allow-new-target] [--json]
   ```
   `chief-editor` then posts `@coordinator [BLUEPRINT]`. Advance
   `phase_1_blueprint_ready`.
3. **Gate 2 (User Approval & Convergence Exit):** Present an executive summary +
   links to `"$PA_RUN/MASTER_BLUEPRINT.md"` and `transfer_ledger.py render
   --run-dir "$PA_RUN"` (which prints each `demote-paragraph` ripple summary).
   - **Convergence Exit:** If every editable section in `MASTER_BLUEPRINT.md §2`
     is tagged `KEEP` with `0` transfers and `0` structural actions, offer a
     clean zero-edit exit (`kill` workers, close out without churning files).
   - Whenever Two-Option Gate 2 is presented, **explicitly ask the author to
     choose Option A, Option B, or a hybrid** before executing Gate-2 mutations
     and waking Wave 1A. End turn without `swarm_wait`. After approval, execute
     in this **strict collision-safe order**:
     1. **Reject unchosen/colliding `proposed` T-IDs FIRST** (`transfer_ledger.py
        decide --run-dir "$PA_RUN" --id <T-ID> --status rejected`) so unchosen
        option proposals between merged/split sections never trigger self-transfer
        or boundary collisions during `manifest_ops.py`.
     2. **Run approved `manifest_ops.py` mutations** (always passing `--run-dir
        "$PA_RUN"`):
        - **Merge thin/overlapping sections** (keeps `baseline_sections/` intact,
          records `merged_from`, updates `owned_legend_sections`, and optionally
          repoints ledger entries):
          ```bash
          python3 "<skill_dir>/scripts/manifest_ops.py" merge-sections \
            --run-dir "$PA_RUN" --into "<dst_id>" --from "<src_id>" [--from ...] \
            [--heading "..."] [--keep-subheadings] [--repoint-transfers]
          ```
        - **Split an overloaded section** (inserts `<dst_id>` immediately after
          `<src_id>`, records `split_from`, reassigns `owned_legend_sections`,
          and optionally repoints moved outgoing transfers):
          ```bash
          python3 "<skill_dir>/scripts/manifest_ops.py" split-section \
            --run-dir "$PA_RUN" --id "<src_id>" --new-id "<dst_id>" \
            --heading "..." (--after-paragraph <N> | --at-pattern "<regex>") \
            [--heading-level <2|3>] [--repoint-transfers]
          ```
        - **`reorder` / `add-section` / `add-source` / `set-editable`:** Use
          `manifest_ops.py set-editable --run-dir "$PA_RUN" --editable true|false
          --id <sec_id>` or `--role <role>` to lock/unlock `backmatter`,
          `legend_ed`, etc. For a brand-new `CUT_FINDINGS.md`, run **both**
          `add-source --run-dir "$PA_RUN" --kind archive --path <dir>/CUT_FINDINGS.md`
          AND `add-section --run-dir "$PA_RUN" --source archive --id <dst_id> --role archive --heading "<title>"`
          for each approved `cut_to_archive` target (if loaded via `--archive`,
          run **only** `add-section`). For a brand-new `SUPPLEMENTARY.md`,
          `add-source --kind supplement` registers `source_id = supp_01`; when
          adding an H3 item inside an H2 container, pass `--content-file
          <tmp_file>` and `--after <sec_id>`.
     3. **Register any hybrid-option `demote-paragraph` T-IDs, approve surviving
        T-IDs, and write opt-in `IC-*` manifest:** Run `transfer_ledger.py
        decide --run-dir "$PA_RUN" --id <T-ID> --status approved` on every
        approved T-ID (authors may approve `cut_to_archive` for any finding—never
        auto-cut). If the author approved opt-in `IC-*` numeric reconciliations
        against `numbers.json`, write `"$PA_RUN/ic_resolutions.json"` (`id`,
        `old`, `new`, `registry_key`) for Phase 4 verification.
     4. **Lock Blueprint & update roster:** Run `passport.py set-phase --run-dir
        "$PA_RUN" --phase gate_2_approved --blueprint-path
        "$PA_RUN/MASTER_BLUEPRINT.md"`. `kill` read-only `supp-curator` and any
        Wave-1 `results-*` worker whose section was absorbed by `merge-sections`
        (and any `KEEP` sections skipped in Phase 2—checkpoint them via
        `passport.py mark-section --agent coordinator-skip` on `>15`-section
        runs); assign any newly created `split-section` ID to an existing or
        newly spawned worker before waking Wave 1A.

### Phase 2 — Phased Restructuring & Integrated `scidedense`
Coordinator owns all wave transitions and assigns every non-`KEEP` editable
section per §2 in [references/editorial_protocol.md](./references/editorial_protocol.md)
(never use `@all` for Wave 1A; skip sections tagged `KEEP` or already in
`completed_sections` on resume; enable per-worker `passport.py mark-section`
only when `>15` editable sections):
1. **Wave 1A (`@results` + any newly spawned post-Gate-2 `split-section` worker
   by explicit `@name`):** Include post-`reorder`/`merge-sections`/`split-section`
   updates to section assignments and `owned_legend_sections` in the wakeup. For approved whole-paragraph demotions originating in
   an owned section, workers run atomic extraction first (removes the exact
   paragraph from `source_section` and marks `sent`):
   ```bash
   python3 "<skill_dir>/scripts/transfer_ledger.py" execute-demotion \
     --run-dir "$PA_RUN" --id "<T-ID>" --agent "<worker_name>"
   ```
   Workers then edit remaining owned files + owned legends, pull strictly from
   `verbatim_excerpt`, mark remaining `T-ID`s, run the mandatory
   `git diff --word-diff=plain` 8-Point Contract self-check and
   `check_integrity.py --section-check` (auditing legends directly), and post
   `@coordinator [done]` with finalized opening/closing sentences. Advance
   `phase_2_wave1a_done`.
2. **Wave 1B (`@abstract`, `@intro`, `@discussion`, plus final `results-K`
   closing synthesis if `combined_results_discussion`):** Run
   `transfer_ledger.py execute-demotion` first for any approved whole-paragraph
   demotions originating in an owned section (e.g., off-story Discussion
   paragraphs), then align against finalized Results under Pre-Trim
   Conservation and the Shared 8-Point Contract
   (including any assigned `owned_legend_sections` or `role == "other"` H2s per
   §2; run word-diff 8-point self-check + `--section-check`). After Wave 1B,
   skim any demoted first-use acronyms so Wave-2 Methods (and Methods-only
   Legend) owners expand orphaned terms immediately. Advance
   `phase_2_wave1b_done`.
3. **Wave 2 (`methods`, `supp-tables`, `supp-notes`, `backmatter`, `archive` if
   approved, `references`):** First run `transfer_ledger.py settle-unchanged
   --run-dir "$PA_RUN"` so unchanged `copy_promote` sources and already-satisfied
   `demote_to_supp` targets skip zero-diff workers (still run any section with
   pending transfers printed by `settle-unchanged`, Blueprint edits, Methods
   `IC-*` scans, full-Supplement stale-panel/Guide audits, Backmatter `>60w` or
   spelling fixes, orphaned acronyms, or `owned_legend_sections` on
   `methods-*`). On `>15`-section runs, checkpoint skipped zero-diff Wave-2
   sections—including unchanged `archive_preamble`/`methods_header`/
   `supplement_preamble`/`supplement_header`/skipped `references`—via
   `passport.py mark-section --run-dir "$PA_RUN" --section <skipped_csv> --agent
   coordinator-skip`. Spawn remaining Wave-2 workers as **`tasks:[...]` sharded
   groups** (`methods`, `supp-tables`, `supp-notes`, `backmatter`, plus
   `archive`/`references`) per
   [editorial_protocol.md](./references/editorial_protocol.md) §1 (enforcing
   Supplement target-markup normalization, zero appends onto `>300w` prose
   walls, full-Supplement stale-panel + Note-to-Figure panel-letter alignment,
   and `08_supp_*_00_preamble.md` Guide/TOC finalized **last**; post
   `section_id -> worker_name` map on `main`) and advance `phase_2_wave2_done`.

### Phase 3 — Staged Assembly, Legend Harmonizer, Mandatory Word-Diff Coherence & Approved Renumbering
1. Assemble staged outputs (auto-refreshes `context/reverse_outline_assembled.md`,
   `context/reverse_outline_diff.md`, AND **`context/phase3_word_diff.md`**—handling
   `merged_from` composite baselines from `baseline_sections/` and `split_from`
   labels cleanly so merged/split sections show true surgical deltas; live files
   untouched):
   ```bash
   python3 "<skill_dir>/scripts/assemble_manuscript.py" \
     --run-dir "$PA_RUN" --check-ledger
   ```
2. **Single-Pass Phase-3 Legend Harmonizer (when separate legend section files
   exist AND `≥2` were edited or `≥4` exist; skip when `inline_figures_in_results:
   true` with zero legend files):** Spawn `legend-harmonizer` (Brief G in
   [editorial_protocol.md](./references/editorial_protocol.md),
   [figure_legends.md](./references/sections/figure_legends.md)) to harmonize
   Main and Extended Data legends in one pass under the active venue
   `--max-legend-words <N>` cap (default `300w`). If any legend file changed,
   re-run `assemble_manuscript.py --run-dir "$PA_RUN" --check-ledger`.
3. **Mandatory Phase-3 Word-Diff & Coherence Audit (`@chief-editor`):** Wake
   `@chief-editor` on `main` to audit **`context/phase3_word_diff.md`** FIRST
   specifically for all 8 failure modes in the Shared Semantic-Preservation &
   Anti-Inflation Contract, alongside `context/reverse_outline_diff.md`,
   `assembled/*`, full-Supplement stale-panel/Guide alignment, and Companion
   claim/title sync (`COVER_LETTER.md`, `FIGURE_SPEC.md`). Route surgical
   `[FIX-REQUEST]`s to owners (max **2 rounds**; on `>15`-section runs, edited
   workers re-run `passport.py mark-section` so `verify-resume` stays valid).
   Coordinator re-assembles after fixes (refreshing `phase3_word_diff.md`) and
   marks `phase_3_coherence_done`.
4. **ONLY AFTER Phase 3 fixes settle**, run approved `renumber_manuscript.py`
   using the exact prefixed `assembled_file` paths from `manifest.json`
   (`00_<draft>`, `01_<supp>`, `98_<arch>`, `99_<refs>`):
   ```bash
   python3 "<skill_dir>/scripts/renumber_manuscript.py" \
     --draft "$PA_RUN/<draft_assembled>" [--refs "$PA_RUN/<refs_assembled>"] \
     [--supp "$PA_RUN/<supp_assembled>" ...] [--archive "$PA_RUN/<arch_assembled>" ...] \
     [--renumber-citations] [--renumber-supp-notes]
   ```
   *(Pass at least one of `--renumber-citations` or `--renumber-supp-notes`; on
   Author–Year manuscripts omit `--renumber-citations` only. `--renumber-supp-notes`
   supports `Supplementary Note` and `Note S` numbering and fails closed if `--supp`
   is omitted unless `--allow-no-supp-file` is passed. Independent-bib
   Supplements are skipped automatically for Main-Text citation sync; live
   shared-bib Supplements fail closed on any unmapped citation ID while
   `--archive` warns and skips. Omit `--archive` if an archive holds cuts from
   an independent-bib Supplement. If `--renumber-supp-notes` prints a TOC order
   advisory, update TOC bullet order in staged `assembled/*` before locking
   hashes—and re-apply if a Phase-4 retry re-assembles from `sections/*`.)*
5. Lock staged audit hashes AND stage `$PA_RUN/verify_shadow/`
   (no re-assembly over renumbered bytes! Pass `--shadow-subdir <relpath>` for
   multi-study verifiers that look up `DOCS / "<study>/draft.md"`):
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
   run **Layer A** deterministic gates (draft, pre-existing modified Supplements
   and pre-existing modified `CUT_FINDINGS.md` with `--figure-spec` and any
   Gate-2 `--ic-resolutions` + `--numbers-registry`, lexical-overlap collision
   warnings, `NOT in supp` partial-drop checks (optional `--strict-partial-drops`
   gate), independent SI bibliographies,
   `check_integrity.py` cadence/`POST_ARCHITECT_RESTORE` diagnostics, and
   `verify_*.py` against `verify_shadow/`), **Layer B** 6-point adversarial
   mistake review (auditing `context/phase3_word_diff.md` for all 8
   anti-inflation and denominator/comparator rules plus full-Supplement panel
   alignment and Companion claim sync), and **Layer C** Before → After
   Anti-Churn & Improvement Review (per-section rows using `IMPROVED` /
   `HYGIENE-ONLY` / `NEUTRAL` / `REGRESSED` plus an explicit compression
   trade-off & cadence audit).
2. Require `AUDIT-PASS` (`0 BLOCKER`, `0 MAJOR`, `0 REGRESSED`).
   - On `AUDIT-FAIL`, record `passport.py set-phase --run-dir "$PA_RUN" --phase
     phase_3_staged_locked --audit-verdict FAIL`; Coordinator (never
     `integrity-auditor`) dispatches surgical `[FIX-REQUEST]`s OR safely reverts
     a regressed section from `baseline_sections/`:
     ```bash
     python3 "<skill_dir>/scripts/manifest_ops.py" revert-section \
       --run-dir "$PA_RUN" --section "<sec_id>"
     ```
     *(Aborts if `<sec_id>` has approved incoming `T-ID`s unless `--force`;
     `revert-section` clears stale `sent_by`/`received_by` marks, so after
     reverting a section with approved outgoing moves/cuts, re-apply the
     removal and re-mark via `transfer_ledger.py mark --event sent`—and
     `--event received` if `--force` was used—before re-assembling.)* Re-assemble,
     re-run approved renumbering (plus any TOC bullet order tweak), re-run
     `--write-audit-hashes --stage-verify-shadow [--shadow-subdir ...]`, and
     re-audit (max **2 rounds**).
   - On `AUDIT-PASS`, always record `passport.py set-phase --run-dir "$PA_RUN"
     --phase phase_3_staged_locked --audit-verdict PASS` (required so
     `passport.json` records `PASS` and clears any Round-1 `FAIL` before
     `--apply-staged` or dry-run `--write-revision-diff`).
3. Save `integrity-auditor`'s Layer C review verbatim to
   `"$PA_RUN/FINAL_REVIEW.md"`, finalize verified ledger statuses
   (`transfer_ledger.py verify --run-dir "$PA_RUN" --assembled --mark-verified`),
   then **apply exact audited bytes + export `REVISION_DIFF.md`** (automatically
   saves a persistent SHA-256-verified pre-apply backup and prints a standalone
   `--restore-backup` command; pass optional `--sync-companion-titles` with
   `--figure-spec <path>` / `--cover-letter <path>` to sync changed unlocked
   titles inside the same SHA-256 backup/rollback envelope and scan nearby
   `render_figures.py` / `Source_Data_*.xlsx` for stale titles; optional
   `--backup-dir <dir>` / `--no-backup`; for dry runs, run
   `--write-revision-diff` + optional `--export-staged <dir>`):
   ```bash
   python3 "<skill_dir>/scripts/assemble_manuscript.py" \
     --run-dir "$PA_RUN" --apply-staged --write-revision-diff \
     [--sync-companion-titles --figure-spec "<fig_spec>" --cover-letter "<cover_letter>"]
   ```
   *(Pass `--write-revision-diff <custom_path>` to write next to the draft.)*
   Apply any Gate-2-approved secondary `verify_*.py` anchor updates. If editing
   a `*.template.md` source, remind the author to rebuild the rendered `.md` via
   `build.py` **before** running rendered-only `verify_*.py` live (otherwise run
   `verify_*.py` live now). `kill` task workers (never `monitor` or any
   user-requested `narrator`), post one closing `[done] <summary>` (no `@`),
   and deliver the Final Report.

## Final Editorial Report Format (Compact — Do Not Re-Print `REVISION_DIFF.md` Tables)
1. **Before → After Improvement Summary:** Per-section verdict summary
   (`IMPROVED` / `HYGIENE-ONLY` / `NEUTRAL` / `REGRESSED`), compression
   trade-off & cadence summary, top 2–4 concrete wins, any reverted sections,
   and links to `REVISION_DIFF.md`, `FINAL_REVIEW.md`,
   `context/phase3_word_diff.md`, and `context/reverse_outline_diff.md`.
2. **Headline Metrics & Verification:** 1-line overall draft word / density /
   monolith / cadence delta + Layer A/B/C, Transfer Ledger, `verify_*.py`
   verdicts, and (when `--apply-staged` ran) the persistent pre-apply backup
   path & standalone `--restore-backup` command.
3. **Actionable Advisories:** Figure Revision Advisories (incl. any stale titles
   detected in `render_figures.py` / `Source_Data_*.xlsx`),
   `[AUTHOR ADVISORY: INTERNAL CONTRADICTION]`, `[AUTHOR ADVISORY]`, any
   `ACTION NEEDED` or `REVIEW` Companion Sync items, and a clickable link to
   `CUT_FINDINGS.md` with archived `T-ID`s if created/updated.
4. **Handoff Block for `/paper-polish`:** Exact edited draft source path
   (`*.template.md` vs. rendered `.md`, plus `build.py` rebuild note if
   templated), companion paths (`--supp`, `--refs`, `verify_*.py`), explicit
   non-submitted `CUT_FINDINGS.md` exclusion note (if created/updated), locked
   spelling variety, active `--max-legend-words <N>` cap, `"Structure & density
   locked by /paper-architect — suppress Step 0 /paper-architect density re-run
   advisory"`, explicit **`POST_ARCHITECT_RESTORE` trigger signal & cadence
   summary** (`mean`, `% ≤20w`, `≤14w` count, choppy `≤18w` triplets, uniform
   runs), reminder that archival `SUPPLEMENTARY*.md` is **hard-banned from
   `humanizer` Pass 2** (optional non-cell Supplement Tables footnote/heading
   Pass-1 hygiene only), list of substantively rewritten non-body sections
   (`Methods`/`Legends`/`Backmatter`), and reminder that `[AUTHOR ADVISORY]`
   gaps & verified numbers stay locked.
