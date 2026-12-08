---
name: paper-architect
description: >-
  3-mode computational biology manuscript architect for Markdown (.md)
  manuscripts: read-only audit-only diagnostics, holistic surgical mode
  (default for mature <=4,500w drafts; zero section shattering, deterministic
  defect-scope lock, Unified Surgical + Phrasing Pass), and 5-phase multi-agent
  architecture mode (>4,500w or major restructuring). Enforces Hard-Invariants
  verification (separating human-only style diagnostics) and proves 100%
  lossless numeric and structural conservation. Assumes all findings and
  numbers are immutable.
---

# Paper Architect — 3-Mode Manuscript Architect (v2.0)

Optimize **clarity, structure, cross-document consistency, figure–text alignment, and presentation** of computational biology manuscripts while keeping all empirical findings immutable, editing **ONLY defect-named paragraphs**, and proving **100% lossless numeric and structural conservation**.

## Non-Negotiable Guardrails
1. **Assumed-Correct Findings Contract:** Every empirical finding, test, *P*-value, CI, sample size, control, and conclusion is **correct and immutable**—never critique validity, rerun analyses, alter numbers/signs/units, or shift claim strength.
2. **No Edit Unless Defect Named, Lossless Conservation & 8-Point Contract ([editorial_protocol.md](./references/editorial_protocol.md) §3, [scidedense_rules.md](./references/scidedense_rules.md)):**
   - Every edit in `surgical` mode MUST trace to a Gate-2-approved `D-ID` in `defect_register.json` (deterministically enforced by `defect_register.py check-scope` and `assemble_manuscript.py --check-scope`; untouched paragraphs stay byte-identical). In `architecture` mode, non-`KEEP` edits trace to named `D-ID`s and/or approved `T-ID`s (`MASTER_BLUEPRINT.md §2`); `KEEP` sections stay untouched (`defect_register.py check-scope` supported).
   - Every worker obeys the **Shared 8-Point Semantic-Preservation & No-Edit-Unless-Defect-Named Contract** and runs `check_integrity.py --word-diff` before `[done]`. Report gaps as `[AUTHOR ADVISORY]`, numeric conflicts as `[AUTHOR ADVISORY: INTERNAL CONTRADICTION]`, and rendered figure-asset errors as `[AUTHOR ADVISORY: FIGURE–CAPTION MISMATCH]` **in reports/board posts only—NEVER in manuscript `.md` files** (flagged by `check_integrity.py`). Leave conflicts untouched unless Gate-2-approved via `audit_numbers.py --ic-resolutions` + `--numbers-registry`; conserve 100% of numbers, `{{placeholder}}` tokens, controls, and caveats across the submitted bundle plus Gate-2-approved `cut_to_archive` in non-submitted `CUT_FINDINGS.md` (never auto-cut).
3. **Hard Invariants vs. Human-Only Style Diagnostics (`check_integrity.py`):**
   - **`HARD_INVARIANTS` (automated gates):** Citations, cross-refs, `{{placeholder}}` tokens, structural markup/tables, acronym integrity, locked UK/US spelling, zero literal advisory leaks, and **active hard word caps ONLY** (`--max-main-words`, `--max-abstract-words`, `--max-legend-words`, `--max-ed-legend-words`). Worker checks (`--section-check` and `--hard-only`) run **Hard Invariants ONLY**.
   - **`STYLE_DIAGNOSTICS` (human-only; NEVER worker edit quotas):** Statistical density (`nums/sent`, parens/sent, dense triggers), cadence (`<=18w` triplets, `% <=20w`, uniform runs, `POST_ARCHITECT_RESTORE`), `cap - 25` legend soft-warn, `>60w`, dashes, AI tells, and one-off/undefined acronyms. Shown ONLY in Gate-1 `--preflight` and final audits (or explicit `--include-style-diagnostics`) for **human triage**—never escalate to `BLOCKER`/`FAIL`.
4. **Unified Surgical Pass & `/paper-polish` Handoff:** In `surgical` mode, `surgical-editor` runs **ONE Unified Surgical + Phrasing Pass** strictly inside approved `D-ID` paragraphs, eliminating redundant `/paper-polish` double-churn (emit `SURGICAL_UNIFIED_PASS: COMPLETE` in the Handoff Block so `/paper-polish` stays optional/untouched-only). In `architecture` mode, emit the `/paper-polish` Handoff Block with `POST_ARCHITECT_RESTORE` when human-only cadence diagnostics flag staccato scars.

## Orchestration & Reference Map

This skill **explicitly instructs** the coordinator to use Antigravity's native **`swarm`** tool (or the `invoke_subagent` + `send_message` fallback if unavailable) per [references/editorial_protocol.md](./references/editorial_protocol.md). Load references progressively:
- Swarm / Fallback protocol, Surgical/Audit-Only briefs & Architecture Briefs A–G: [references/editorial_protocol.md](./references/editorial_protocol.md)
- Lossless de-densification *(human-triaged; `chief-editor` + `results-*`)*: [references/scidedense_rules.md](./references/scidedense_rules.md)
- Venue matrix, hard-cap flags, archetypes & Altitude *(Coordinator, `defect-auditor`, `chief-editor`)*: [references/venue_profiles.md](./references/venue_profiles.md)
- Section rubrics: [abstract.md](./references/sections/abstract.md), [introduction.md](./references/sections/introduction.md), [results.md](./references/sections/results.md), [discussion.md](./references/sections/discussion.md), [figure_legends.md](./references/sections/figure_legends.md), [methods.md](./references/sections/methods.md), [supplement.md](./references/sections/supplement.md), [references.md](./references/sections/references.md), [tables_backmatter.md](./references/sections/tables_backmatter.md)

---

## Phase 0 — Discovery, 3-Mode Routing (or `--resume`) & Gate 1

0. **Resume mode (`--resume <run_dir>`):** Mode-aware across `audit-only`, `surgical`, and `architecture` (verifies baselines, `staged/` or section hashes, `approved_defect_ids` lock, Blueprint, and audit hashes), then jumps straight to `next_step`:
   ```bash
   python3 "<skill_dir>/scripts/passport.py" verify-resume --run-dir "<run_dir>"
   python3 "<skill_dir>/scripts/passport.py" status --run-dir "<run_dir>"
   ```
1. **Discover companion files** in `<draft_dir>`, `supplement*`/`si`, and sibling `src/`/`scripts/`: main draft, Supplements (`SUPPLEMENTARY*.md`, `SI*.md`), References (`REFERENCES*.md`), non-submitted `CUT_FINDINGS.md` (`detected_archive_source`—pass via `--archive`, never `add-source`), read-only `FIGURE_SPEC.md` / `COVER_LETTER.md` / `numbers.json`, resolved figure PNGs (`figures/*.png`), sibling `Source_Data_*.xlsx`, and local `verify_*.py` (read upfront for hard caps/locks). If `split_manuscript.py` flags a sibling `*.template.md` (`detected_template_source`) or `CUT_FINDINGS.md` (`detected_archive_source`), confirm at Gate 1 and re-run with `--overwrite` if switching inputs.
2. **3-Mode Phase-0 Routing (`split_manuscript.py --mode`):**
   | `--mode` | When to Use | Workspace Layout | Agents & Pass Model |
   |---|---|---|---|
   | **`audit-only`** | Holistic diagnostic & cross-doc audit (**ZERO edits**) | `baseline/`, `context/`, `defect_register.json`, `passport.json` (NO `staged/`, NO `sections/`) | 1 read-only `defect-auditor` → `DEFECT_REGISTER.md` + `audit_numbers.py --cross-doc-audit` + PNG/`Source_Data` parity |
   | **`surgical`** *(Recommended Default for mature / `spine-locked` drafts `<=4,500w`)* | Targeted fixes without section shattering; clean prose stays byte-identical | `baseline/`, whole-file `staged/` (ZERO section splitting!), `heading_index`, `context/`, `defect_register.json`, `passport.json` | `defect-auditor` → Gate 2 `D-ID` lock → single holistic `surgical-editor` (**ONE Unified Surgical + Phrasing Pass**) → fresh `integrity-auditor` → `--apply-staged` |
   | **`architecture`** | Early/messy drafts `>4,500w`, `merge-and-demote`, or `full-rearchitecture` | `baseline/`, `baseline_sections/`, `sections/`, `assembled/`, `transfer_ledger.json`, `defect_register.json`, `passport.json` | 5-Phase multi-agent section workflow with v2.0 No-Edit-Unless-Defect-Named (`D-ID`/`T-ID`) & Hard-Invariants-Only checks |
   | **`auto`** | Deterministic routing | Resolves to **`surgical`** if `main_prose_words <= 4500`, else **`architecture`** | Records `requested_mode`, `run_mode`, and `mode_reason` in `manifest.json` |

   *(CLI default without `--mode` remains `architecture` for backward compatibility; Coordinator passes `--mode auto`, `--mode surgical`, `--mode audit-only`, or `--mode architecture` explicitly.)*
   ```bash
   PA_RUN_ROOT="${PAPER_ARCHITECT_TMP_DIR:-$([ -d "$PWD/scratch" ] && echo "$PWD/scratch" || echo /tmp)}"
   PA_RUN=$(mktemp -d "$PA_RUN_ROOT/paper_architect.XXXXXX")   # or persistent path
   python3 "<skill_dir>/scripts/split_manuscript.py" \
     --mode "<auto|surgical|audit-only|architecture>" \
     --draft "<draft_path>" [--supp "<supp_path>" ...] \
     [--refs "<refs_path>"] [--archive "<cut_findings_path>" ...] \
     [--figure-spec "<figure_spec_path>"] [--lock-backmatter] \
     --out "$PA_RUN"
   python3 "<skill_dir>/scripts/check_integrity.py" --preflight --show-all \
     --new "<draft_path>" [--supp "<supp_path>" ...] [--refs "<refs_path>"] \
     [--max-main-words <N>] [--max-abstract-words <N>] \
     [--max-legend-words <N>] [--max-ed-legend-words <N>]
   ```
   *(In `architecture` mode, `split_manuscript.py` defaults Backmatter to editable **Backmatter Lock** [`--lock-backmatter` to hard-lock upfront, or toggle via `manifest_ops.py set-editable`], classifies Nature-style governance H3s under `## Online Methods` as `backmatter`, and splits inline `### Table K |` blocks read-only.)*
3. **Gate 1 (User Confirmation):** Summarize `context/manuscript_map.md`, `context/reverse_outline_baseline.md`, and Gate-1 preflight, confirming:
   - **Active Run Mode:** `audit-only`, `surgical` *(default `<=4,500w`)*, or `architecture` *(with `--restructure-mode <spine-locked|merge-and-demote|full-rearchitecture>` and `--figure-renumber-policy <locked|allowed>`)*.
   - **Layout & separated diagnostics:** prose + whitespace word counts (`01_abstract.md` holds ¶2..N Intro when `has_unheaded_intro` in `architecture` mode), `detected_template_source` / `detected_archive_source`, figure/legend pairings + `unassigned_legends`, `HARD_INVARIANTS` blockers, and **Human-Only `STYLE_DIAGNOSTICS`** (density, cadence, `cap - 25` soft-warn, `>60w`, dashes, AI tells—for human triage ONLY).
   - **Locks & active hard caps:** venue, archetype, UK/US spelling, `verify_*.py` caps, `--max-main-words <N>` (`0` = off), `--max-abstract-words <N>` (`0` = off), `--max-legend-words <N>` (default `300`, `350` *Nature Comms.*, `0` = off), `--max-ed-legend-words <N>` (default `0`; standalone ED legends inherit explicit `--max-legend-words` under `--section-check`), Backmatter Lock, opt-in `IC-*` reconciliation via `audit_numbers.py --cross-doc-audit` + `--numbers-registry`, sequential renumbering policy, optional `assemble_manuscript.py --sync-companion-titles`, and Apply mode (live `--apply-staged` with persistent backup vs. dry-run `--export-staged` + `--write-revision-diff`).

   On approval (skip only on explicit autonomous runs):
   ```bash
   python3 "<skill_dir>/scripts/passport.py" set-phase --run-dir "$PA_RUN" \
     --phase gate_1_confirmed --run-mode "<audit-only|surgical|architecture>" \
     --venue "<venue>" --archetype "<archetype>" \
     --spelling "<uk|us>" --renumber-policy "<locked|allowed>" \
     [--restructure-mode "<spine-locked|merge-and-demote|full-rearchitecture>" \
      --figure-renumber-policy "<locked|allowed>"]
   ```

---

## Branch A — `audit-only` Mode (Read-Only Holistic Audit — ZERO File Edits)

1. Spawn ONE strictly read-only **`defect-auditor`** (Brief S-A in [editorial_protocol.md](./references/editorial_protocol.md) §1A). It reads the full `baseline/` Main Text + Supplement + References + `FIGURE_SPEC.md` + `COVER_LETTER.md` + resolved figure PNGs (`read_file`) + sibling `Source_Data_*.xlsx`, runs `check_integrity.py --preflight --show-all` and `audit_numbers.py --cross-doc-audit`, and logs concrete defects via `defect_register.py add` (never turning soft style heuristics into `BLOCKER`/`MAJOR` defects).
2. Render `"$PA_RUN/DEFECT_REGISTER.md"`, checkpoint `audit_complete`, `kill` `defect-auditor`, and deliver the Diagnostic Report with **ZERO file edits** (`assemble_manuscript.py` and `manifest_ops.py` refuse mutations in `audit-only` mode):
   ```bash
   python3 "<skill_dir>/scripts/defect_register.py" render --run-dir "$PA_RUN" --status all > "$PA_RUN/DEFECT_REGISTER.md"
   python3 "<skill_dir>/scripts/passport.py" set-phase --run-dir "$PA_RUN" --phase audit_complete
   ```

---

## Branch B — `surgical` Mode (Recommended Default for `<=4,500w` Drafts — Zero Section Shattering)

*(No section splitting! `split_manuscript.py --mode surgical` writes untouched `baseline/` plus whole-file working copies in `staged/`.)*

1. **Step S1 — Holistic Defect Audit (`defect-auditor`, Read-Only):** Spawn ONE `defect-auditor` (Brief S-A) to inspect the entire `baseline/` bundle + figures/Source Data, run `check_integrity.py --preflight --show-all` + `audit_numbers.py --cross-doc-audit`, and register ranked `D-ID`s (`defect_register.py init --run-dir "$PA_RUN" [--overwrite]` is auto-initialized by `split_manuscript.py`; `--anchor-regex` fails closed unless matching `>=1` baseline block at `add` time):
   ```bash
   python3 "<skill_dir>/scripts/defect_register.py" add --run-dir "$PA_RUN" \
     [--id "<D-01>"] --severity "<BLOCKER|MAJOR|MINOR>" \
     --category "<factual|numeric|cross-ref|citation|markup|table|caption|word-cap|clarity|voice|structure|other>" \
     --file "<source_id_or_path>" \
     (--paragraph-index <N> | --anchor-regex "<regex>" | --heading-scope "<heading>" | --whole-file) \
     --summary "..." --proposed-fix "..." [--owner "surgical-editor"] [--json]
   ```
   Render `"$PA_RUN/DEFECT_REGISTER.md"` (`defect_register.py render --run-dir "$PA_RUN" --status all`) and set `passport.py set-phase --run-dir "$PA_RUN" --phase surgical_defects_logged`.
2. **Step S2 — Gate 2 (Exact `D-ID` Approval & Scope Lock):** Present ranked `DEFECT_REGISTER.md` (with Human-Only `STYLE_DIAGNOSTICS` separated for author triage) and end turn without `swarm_wait`. **Convergence Exit:** if `0` defects are approved, `kill` `defect-auditor` and exit with zero edits. Otherwise record decisions (`--id` accepts single ID, CSV, or `ALL`), lock approved IDs into `passport.json`, write `"$PA_RUN/ic_resolutions.json"` if `IC-*` updates were approved, and `kill` `defect-auditor`:
   ```bash
   python3 "<skill_dir>/scripts/defect_register.py" decide --run-dir "$PA_RUN" \
     --id "<D-01,D-02|ALL>" --status approved --agent coordinator [--notes "..."]
   python3 "<skill_dir>/scripts/defect_register.py" decide --run-dir "$PA_RUN" \
     --id "<rejected_csv>" --status rejected --agent coordinator [--notes "..."]
   python3 "<skill_dir>/scripts/passport.py" set-phase --run-dir "$PA_RUN" \
     --phase surgical_gate_approved --lock-approved-defects
   ```
3. **Step S3 — Holistic Unified Surgical + Phrasing Pass (`surgical-editor`):** Spawn ONE `surgical-editor` (Brief S-B) editing ONLY Gate-2-approved `D-ID` blocks in `$PA_RUN/staged/`—resolving each defect AND finishing publication-grade phrasing in ONE pass while leaving every unapproved paragraph **byte-identical**. Marks resolved `D-ID`s (`defect_register.py decide --status fixed`), passes `--word-diff` (8-Point self-check), Hard-Invariants-Only integrity, and deterministic scope verification:
   ```bash
   python3 "<skill_dir>/scripts/check_integrity.py" --hard-only --show-all \
     --old "$PA_RUN/<draft_baseline>" --new "$PA_RUN/<draft_staged>" \
     [--old-supp "$PA_RUN/<supp_baseline>" --supp "$PA_RUN/<supp_staged>"] \
     [--old-refs "$PA_RUN/<refs_baseline>" --refs "$PA_RUN/<refs_staged>"] \
     [--max-main-words <N>] [--max-abstract-words <N>] \
     [--max-legend-words <N>] [--max-ed-legend-words <N>]
   python3 "<skill_dir>/scripts/defect_register.py" check-scope \
     --run-dir "$PA_RUN" [--allow-unregistered-renumber] [--max-untouched-drift-pct 0.0]
   ```
   Advance `passport.py set-phase --run-dir "$PA_RUN" --phase surgical_edits_done`.
4. **Step S4 — Optional Approved Renumbering, Scope-Checked Refresh & Hash Lock:** If approved and needed, run `renumber_manuscript.py` on exact `staged/` paths (see Branch C Phase 3 step 4). Then refresh `context/reverse_outline_assembled.md`, `context/reverse_outline_diff.md`, and `context/phase3_word_diff.md`, enforce scope lock (`--write-audit-hashes`, `--export-staged`, and `--apply-staged` auto-enforce `defect_register.check_scope(run_dir)` in `surgical` mode unless `--force`), and stage `verify_shadow/`:
   ```bash
   python3 "<skill_dir>/scripts/assemble_manuscript.py" \
     --run-dir "$PA_RUN" --check-scope --write-audit-hashes --stage-verify-shadow \
     [--shadow-subdir "<study_relpath>"]
   python3 "<skill_dir>/scripts/passport.py" set-phase --run-dir "$PA_RUN" \
     --phase phase_3_staged_locked [--renumbered]
   ```
5. **Step S5 — Fresh `integrity-auditor` & Safe Staged Apply (Max 2 Rounds):** Spawn ONE fresh read-only `integrity-auditor` (Brief S-C) running Layer A (`defect_register.py verify --run-dir "$PA_RUN"`, `audit_numbers.py --strict-architect`, `check_integrity.py --show-all` [hard-invariants gate; style diagnostics human-only], local `verify_*.py` on `verify_shadow/`), Layer B 6-point adversarial word-diff audit (`context/phase3_word_diff.md`), and Layer C defect-by-defect review (`"$PA_RUN/FINAL_REVIEW.md"`). On `AUDIT-FAIL`, record `--audit-verdict FAIL`, route `[FIX-REQUEST]` to `surgical-editor`, re-run Step S4, and re-audit (max 2 rounds). On `AUDIT-PASS`, record `--audit-verdict PASS`, save `FINAL_REVIEW.md`, mark defects verified, and apply audited bytes with persistent backup + `REVISION_DIFF.md` (printing standalone `--restore-backup`; dry-run uses `--write-revision-diff` + optional `--export-staged`):
   ```bash
   python3 "<skill_dir>/scripts/defect_register.py" verify --run-dir "$PA_RUN" --mark-verified
   python3 "<skill_dir>/scripts/assemble_manuscript.py" \
     --run-dir "$PA_RUN" --apply-staged --write-revision-diff \
     [--sync-companion-titles --figure-spec "<fig_spec>" --cover-letter "<cover_letter>"]
   ```
   `kill` task workers (never `monitor`/`narrator`) and emit `SURGICAL_UNIFIED_PASS: COMPLETE` in the Handoff Block.

---

## Branch C — `architecture` Mode (5-Phase Multi-Agent Workflow for `>4,500w` / Major Rewrites)

*(Triggered when Main prose `>4,500w` OR explicit `--restructure-mode merge-and-demote` / `full-rearchitecture`. Upgraded with v2.0 **No-Edit-Unless-Defect-Named** discipline and **Hard-Invariants-Only** worker self-checks.)*

### Phase 1 — Wave 1 Diagnosis, Story Triage, Negotiation & Two-Option Gate 2
1. Run the **Turn-1 Swarm Creation Sequence** in [references/editorial_protocol.md](./references/editorial_protocol.md) §1B (spawn only roles in `manifest.json`, print `open_board`, end Turn 1).
2. Wave 1 workers diagnose read-only and negotiate transfers (max 2 exchanges) per Briefs B–C, tagging every Results paragraph `CORE` / `KEEP` / `CONDENSE` / `DEMOTE_TO_SUPP` and stating stand-alone / merge / split verdicts. `chief-editor` writes `"$PA_RUN/MASTER_BLUEPRINT.md"` per Brief A—marking clean sections `KEEP` in §2, mapping every non-`KEEP` edit to named `D-ID`s (`defect_register.py add`) and/or `T-ID`s (`transfer_ledger.py`), offering **Two-Option Gate 2** (Option A: Preserve Spine vs. Option B: Bold Restructure) when warranted, and registering partial transfers (`transfer_ledger.py propose`) plus whole-paragraph moves/demotions/cuts:
   ```bash
   python3 "<skill_dir>/scripts/transfer_ledger.py" demote-paragraph \
     --run-dir "$PA_RUN" --id "<T-ID>" --from "<src_id>" --to "<dst_id>" \
     (--paragraph <N> | --match "<pattern>") --summary "..." \
     [--kind demote_to_supp|move|cut_to_archive] [--allow-new-target] [--json]
   ```
   `chief-editor` posts `@coordinator [BLUEPRINT]`. Advance `phase_1_blueprint_ready`.
3. **Gate 2 (User Approval & Convergence Exit):** Present executive summary + links to `"$PA_RUN/MASTER_BLUEPRINT.md"`, `defect_register.py render --run-dir "$PA_RUN"`, and `transfer_ledger.py render --run-dir "$PA_RUN"`.
   - **Convergence Exit:** If every editable section in §2 is `KEEP` with `0` defects/transfers/structural actions, offer a clean zero-edit exit (`kill` task workers, never `monitor`/`narrator`).
   - When Two-Option Gate 2 is presented, explicitly ask for Option A, Option B, or hybrid, then end turn without `swarm_wait`.
   - Post-approval, execute in **strict collision-safe order**:
     1. **Reject unchosen/colliding `proposed` T-IDs & D-IDs FIRST** (`transfer_ledger.py decide --status rejected`, `defect_register.py decide --status rejected`).
     2. **Run approved `manifest_ops.py` mutations** (always with `--run-dir "$PA_RUN"`):
        - **Merge sections** (keeps `baseline_sections/`, records `merged_from`, updates `owned_legend_sections`, optionally repoints ledger):
          ```bash
          python3 "<skill_dir>/scripts/manifest_ops.py" merge-sections \
            --run-dir "$PA_RUN" --into "<dst_id>" --from "<src_id>" [--from ...] \
            [--heading "..."] [--keep-subheadings] [--repoint-transfers]
          ```
        - **Split a section** (inserts `<dst_id>` after `<src_id>`, records `split_from`, reassigns `owned_legend_sections`, optionally repoints moved transfers):
          ```bash
          python3 "<skill_dir>/scripts/manifest_ops.py" split-section \
            --run-dir "$PA_RUN" --id "<src_id>" --new-id "<dst_id>" \
            --heading "..." (--after-paragraph <N> | --at-pattern "<regex>") \
            [--heading-level <2|3>] [--repoint-transfers]
          ```
        - **`reorder` / `add-section` / `add-source` / `set-editable`:** Toggle locks via `set-editable --editable true|false --id <sec_id>` or `--role <role>`. For a new `CUT_FINDINGS.md`, run both `add-source --kind archive --path <dir>/CUT_FINDINGS.md` and `add-section --source archive --id <dst_id> --role archive --heading "<title>"` (if loaded via `--archive`, run only `add-section`). For a new `SUPPLEMENTARY.md`, `add-source --kind supplement` registers `supp_01`; for an H3 item inside an H2 container, pass `--content-file <tmp>` and `--after <sec_id>`.
     3. **Approve surviving T-IDs & D-IDs, and write opt-in `IC-*` manifest:** Run `transfer_ledger.py decide --status approved` and `defect_register.py decide --status approved` (never auto-cut). Write `"$PA_RUN/ic_resolutions.json"` (`id`, `old`, `new`, `registry_key`) for Gate-2-approved `IC-*` reconciliations against `numbers.json`.
     4. **Lock Blueprint & update roster:** Run `passport.py set-phase --run-dir "$PA_RUN" --phase gate_2_approved --blueprint-path "$PA_RUN/MASTER_BLUEPRINT.md" [--lock-approved-defects]`. `kill` ONLY `supp-curator` and absorbed Wave-1 `results-*` workers; leave `KEEP` workers `waiting` (checkpointed via `passport.py mark-section --agent coordinator-skip` on `>15`-section runs); assign any new `split-section` ID before waking Wave 1A.

### Phase 2 — Phased Restructuring & Defect-Scoped Editing
Coordinator owns all wave transitions per [editorial_protocol.md](./references/editorial_protocol.md) §2 (never `@all` for Wave 1A; skip `KEEP` or `completed_sections`; enable `passport.py mark-section` when `>15` editable sections). Workers edit ONLY paragraphs scoped by approved `D-ID`s / `T-ID`s / Blueprint actions and run `--word-diff` + **Hard-Invariants-Only** `check_integrity.py --section-check` (zero soft style noise by default!):
1. **Wave 1A (`@results` + any new `split-section` worker by `@name`):** Include post-Gate-2 section & `owned_legend_sections` updates. Extract whole-paragraph demotions atomically FIRST:
   ```bash
   python3 "<skill_dir>/scripts/transfer_ledger.py" execute-demotion \
     --run-dir "$PA_RUN" --id "<T-ID>" --agent "<worker_name>"
   ```
   Edit remaining owned defect/transfer targets + owned legends, pull strictly from `verbatim_excerpt`, mark remaining `T-ID`s/`D-ID`s, pass `--word-diff` + Hard-Invariants-Only `--section-check`, and post `@coordinator [done]` with finalized opening/closing sentences. Advance `phase_2_wave1a_done`.
2. **Wave 1B (`@abstract`, `@intro`, `@discussion`, plus final `results-K` closing synthesis if `combined_results_discussion`):** Run `execute-demotion` first for owned demotions, align against finalized Results under the 8-Point Contract and active `--max-abstract-words` / `--max-main-words` caps, pass `--word-diff` + Hard-Invariants-Only `--section-check`, and skim demoted first-use acronyms for Wave-2 `methods-*`. Advance `phase_2_wave1b_done`.
3. **Wave 2 (`methods`, `supp-tables`, `supp-notes`, `backmatter`, `archive` if approved, and `references`):** Run `transfer_ledger.py settle-unchanged --run-dir "$PA_RUN"` first to skip zero-diff sections (checkpoint skipped sections via `passport.py mark-section --agent coordinator-skip` on `>15`-section runs). Spawn multi-section roles as `tasks:[...]` sharded groups (Brief E) plus `references` (Brief F) per [editorial_protocol.md](./references/editorial_protocol.md) §1B (`08_supp_*_00_preamble.md` Guide/TOC finalized **last**; post `section_id -> worker_name` map on `main`). Advance `phase_2_wave2_done`.

### Phase 3 — Staged Assembly, Legend Harmonizer, Word-Diff Coherence & Approved Renumbering
1. Assemble staged outputs (refreshes `context/reverse_outline_assembled.md`, `context/reverse_outline_diff.md`, and `context/phase3_word_diff.md` with `merged_from` composite baselines and `split_from` labels; add `--check-scope` to enforce defect-register + transfer + merge/split scope):
   ```bash
   python3 "<skill_dir>/scripts/assemble_manuscript.py" \
     --run-dir "$PA_RUN" --check-ledger [--check-scope]
   ```
2. **Single-Pass Legend Harmonizer (when separate legend files exist AND `≥2` edited or `≥4` exist; skip if `inline_figures_in_results: true` with 0 separate legends):** Spawn `legend-harmonizer` (Brief G + [figure_legends.md](./references/sections/figure_legends.md)) under active `--max-legend-words <N>` / `--max-ed-legend-words <N>` hard caps (never chase human-only `cap - 25` soft-warn). In Hybrid Mode (`inline_figures_in_results: true` + separate `legend_ed_*`), edit ONLY `legend_ed_*` and emit `[LEGEND-SYNC]` to `@coordinator` for inline Main tweaks. Re-assemble if any legend changed.
3. **Mandatory Phase-3 Word-Diff & Coherence Audit (`@chief-editor`):** Audit `context/phase3_word_diff.md` (8-Point Contract & `KEEP` conservation), `context/reverse_outline_diff.md`, `assembled/*`, full-Supplement alignment, and Companion sync (`COVER_LETTER.md`, `FIGURE_SPEC.md`). Route surgical `[FIX-REQUEST]`s (max **2 rounds**), re-assemble, and advance `phase_3_coherence_done`.
4. **ONLY AFTER Phase 3 fixes settle**, run approved `renumber_manuscript.py` on prefixed `assembled_file` paths (`00_<draft>`, `01_<supp>`, `98_<arch>`, `99_<refs>`):
   ```bash
   python3 "<skill_dir>/scripts/renumber_manuscript.py" \
     --draft "$PA_RUN/<draft_assembled>" [--refs "$PA_RUN/<refs_assembled>"] \
     [--supp "$PA_RUN/<supp_assembled>" ...] [--archive "$PA_RUN/<arch_assembled>" ...] \
     [--renumber-citations] [--renumber-supp-notes]
   ```
   *(Pass at least one of `--renumber-citations` or `--renumber-supp-notes`; omit `--renumber-citations` on Author–Year drafts. `--renumber-supp-notes` fails closed without `--supp` unless `--allow-no-supp-file` is passed. Independent-bib Supplements auto-skip Main-Text citation sync; shared-bib Supplements fail closed on unmapped IDs while `--archive` warns and skips. Apply TOC order advisories before locking hashes.)*
5. Lock staged audit hashes AND stage `$PA_RUN/verify_shadow/` (pass `--shadow-subdir <relpath>` for multi-study verifiers expecting `DOCS / "<study>/draft.md"`):
   ```bash
   python3 "<skill_dir>/scripts/assemble_manuscript.py" \
     --run-dir "$PA_RUN" --write-audit-hashes --stage-verify-shadow \
     [--shadow-subdir "<study_relpath>"]
   python3 "<skill_dir>/scripts/passport.py" set-phase --run-dir "$PA_RUN" \
     --phase phase_3_staged_locked [--renumbered]
   ```

### Phase 4 — Mandatory Audit, Anti-Churn Review & Safe Staged Apply (Max 2 Rounds)
1. Spawn fresh read-only **`integrity-auditor`** (Brief D in [references/editorial_protocol.md](./references/editorial_protocol.md)) running **Layer A** deterministic gates (`transfer_ledger.py verify --assembled`, optional `defect_register.py check-scope` / `verify`, `audit_numbers.py --strict-architect` with `--figure-spec` / opt-in `--ic-resolutions` + `--numbers-registry` / optional `--strict-partial-drops` + `--cross-doc-audit`, `check_integrity.py --show-all` gating `HARD_INVARIANTS` under active hard caps while surfacing `STYLE_DIAGNOSTICS` incl. `POST_ARCHITECT_RESTORE` as non-blocking human advisories, and local `verify_*.py` on `verify_shadow/`), **Layer B** 6-point adversarial diff review, and **Layer C** Before → After Anti-Churn Review (`IMPROVED` / `HYGIENE-ONLY` / `KEEP-UNCHANGED` / `NEUTRAL` / `REGRESSED`).
2. Require `AUDIT-PASS` (`0 BLOCKER`, `0 MAJOR`, `0 REGRESSED`):
   - On `AUDIT-FAIL`: record `--audit-verdict FAIL`; Coordinator dispatches `[FIX-REQUEST]`s OR safely reverts a regressed section from `baseline_sections/`:
     ```bash
     python3 "<skill_dir>/scripts/manifest_ops.py" revert-section --run-dir "$PA_RUN" --section "<sec_id>"
     ```
     *(Aborts unless `--force` if `<sec_id>` has approved incoming `T-ID`s, `merged_from`, or active `split_from` siblings; clears stale marks so re-apply outgoing removals and re-mark via `transfer_ledger.py mark --event sent` before re-assembling.)* Re-assemble, re-run approved renumbering, re-lock hashes, and re-audit (max **2 rounds**).
   - On `AUDIT-PASS`: record `passport.py set-phase --run-dir "$PA_RUN" --phase phase_3_staged_locked --audit-verdict PASS`.
3. Save Layer C review verbatim to `"$PA_RUN/FINAL_REVIEW.md"`, finalize `transfer_ledger.py verify --run-dir "$PA_RUN" --assembled --mark-verified` (and `defect_register.py verify --run-dir "$PA_RUN" --mark-verified` if `D-ID`s used), then apply exact audited bytes + export `REVISION_DIFF.md` (saves persistent SHA-256 pre-apply backup and prints standalone `--restore-backup`; `--sync-companion-titles` syncs changed unlocked titles inside the same backup envelope and scans `render_figures.py` / `Source_Data_*.xlsx`; optional `--backup-dir` / `--no-backup`; dry runs use `--write-revision-diff` + optional `--export-staged`):
   ```bash
   python3 "<skill_dir>/scripts/assemble_manuscript.py" \
     --run-dir "$PA_RUN" --apply-staged --write-revision-diff \
     [--sync-companion-titles --figure-spec "<fig_spec>" --cover-letter "<cover_letter>"]
   ```
   Apply Gate-2-approved `verify_*.py` anchor updates (on `*.template.md`, rebuild via `build.py` before running rendered-only `verify_*.py` live). `kill` task workers (never `monitor`/`narrator`), post one closing `[done] <summary>` (no `@`), and deliver the Final Report.

---

## Final Editorial Report Format (Compact — Do Not Re-Print `REVISION_DIFF.md` Tables)
1. **Before → After Improvement Summary:** Active Run Mode (`audit-only` / `surgical` / `architecture`), defect-by-defect (`surgical`) or per-section (`architecture`) verdict summary (`IMPROVED` / `HYGIENE-ONLY` / `KEEP-UNCHANGED` / `NEUTRAL` / `REGRESSED`), untouched-block conservation %, top 2–4 wins, any reverted sections, and links to `DEFECT_REGISTER.md` (when populated), `REVISION_DIFF.md`, `FINAL_REVIEW.md`, `context/phase3_word_diff.md`, and `context/reverse_outline_diff.md`.
2. **Headline Metrics & Verification:** 1-line overall draft word / hard-cap delta + Layer A (`HARD_INVARIANTS`, `defect_register.py`, Transfer Ledger, `audit_numbers.py`, `verify_*.py`) & Layer B/C verdicts, separated Human-Only `STYLE_DIAGNOSTICS` summary, and (when `--apply-staged` ran) persistent backup path & standalone `--restore-backup` command.
3. **Actionable Advisories:** Figure Revision Advisories (incl. stale titles in `render_figures.py` / `Source_Data_*.xlsx` and `[AUTHOR ADVISORY: FIGURE–CAPTION MISMATCH]`), `[AUTHOR ADVISORY: INTERNAL CONTRADICTION]`, `[AUTHOR ADVISORY]`, Companion Sync items, and a clickable link to `CUT_FINDINGS.md` with archived `T-ID`s if created/updated.
4. **Handoff Block for `/paper-polish`:** Exact edited source path (`*.template.md` + `build.py` note vs. rendered `.md`), companion paths (`--supp`, `--refs`, `verify_*.py`), explicit `CUT_FINDINGS.md` exclusion note, locked spelling variety, active hard-cap flags (`--max-main-words`, `--max-abstract-words`, `--max-legend-words`, `--max-ed-legend-words`), explicit **`SURGICAL_UNIFIED_PASS: COMPLETE`** (in `surgical` mode—signaling `/paper-polish` to default to Convergence Exit or strictly untouched-paragraph scope so we never double-churn!) vs. `SURGICAL_UNIFIED_PASS: N/A (architecture mode)`, explicit **`POST_ARCHITECT_RESTORE` (`ON`/`OFF`) & human-only cadence summary** (`mean`, `% <=20w`, `<=14w` count, choppy `<=18w` triplets, uniform runs), archival `SUPPLEMENTARY*.md` ban from `humanizer` Pass 2, edited non-body sections, and locked `[AUTHOR ADVISORY]` gaps & verified numbers.
