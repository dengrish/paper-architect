# Paper Architect

[![CI](https://github.com/dengrish/paper-architect/actions/workflows/ci.yml/badge.svg)](https://github.com/dengrish/paper-architect/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-3776AB.svg)](https://www.python.org/)

**Computational biology manuscript suite (v2.0)** for Antigravity (and Agent Skills–compatible coding agents), bundling two complementary slash commands in one plugin:

- **`/paper-architect`** — **3-mode manuscript architecture & surgical revision engine** (`audit-only`, scope-locked holistic **`surgical`** default for mature `<=4,500w` drafts, and multi-agent **`architecture`** for early/large rewrites) with deterministic `defect_register.py` scope locks, separated **Hard Invariants vs. Human-Only Style Diagnostics**, figure–text alignment, and lossless `scidedense` statistical conservation for Markdown manuscripts targeting *Nature*, *Science*, *Cell*, *PNAS*, *Nature Methods*, *Nature Biotechnology*, *Nature Communications*, *PLOS Computational Biology*, *Bioinformatics*, and *bioRxiv*.
- **`/paper-polish`** — **3-pass idempotent, defect-anchored phrasing and voice polish** (Pre-Flight → clarity/consistency → natural scientific voice → deterministic + fresh-context diff audit) ideal as a standalone phrasing/voice pass or as an optional follow-up after `architecture` mode (`POST_ARCHITECT_RESTORE` cadence restoration, archival `SUPPLEMENTARY*.md` Pass-2 protection, strict zero-number-mutation lock, and persistent pre-edit backups).

Both skills treat all empirical findings and numbers as **assumed correct** and share one canonical pair of standalone zero-dependency verification scripts (`skills/paper-architect/scripts/audit_numbers.py` and `skills/paper-architect/scripts/check_integrity.py`).

---

## 3-Mode Architecture (`/paper-architect`)

`split_manuscript.py --mode <audit-only|surgical|architecture|auto>` routes every manuscript to the lightest workflow that fits (`--mode auto` selects `surgical` when Main prose is `<=4,500w`, and `architecture` when `>4,500w`):

| Mode | Best for | Working layout | Deterministic scope lock | Passes & `/paper-polish` handoff |
|---|---|---|---|---|
| **`audit-only`** | Read-only pre-submission review & cross-doc audit | `baseline/` + `context/` + `defect_register.json` (zero edits) | Read-only (`assemble_manuscript.py` refuses writes) | Holistic `DEFECT_REGISTER.md` + `audit_numbers.py --cross-doc-audit` + PNG/`Source_Data` check |
| **`surgical`** *(Default for mature `<=4,500w` drafts)* | Mature / `spine-locked` drafts needing targeted fixes + clean prose | Whole-file `baseline/` + `staged/` (zero section shattering) | `defect_register.py check-scope` auto-enforced on `--write-audit-hashes` & `--apply-staged` | Single **Unified Surgical + Phrasing Pass** → emits `SURGICAL_UNIFIED_PASS: COMPLETE` (no second `/paper-polish` sweep needed) |
| **`architecture`** | Early/messy drafts `>4,500w`, `merge-and-demote`, or `full-rearchitecture` | Section-sharded `baseline_sections/` + `sections/` + `assembled/` | `defect_register.py check-scope` unions approved `D-ID`s, `T-ID`s & Gate-2 lineage (`KEEP` locked) | 5-phase multi-agent waves; optional `/paper-polish` follow-up (`POST_ARCHITECT_RESTORE` if needed) |

### 1. Audit-Only Mode (`--mode audit-only`)
Strictly read-only holistic diagnostic pass. Snapshots immutable `baseline/` copies, extracts `context/manuscript_map.md` and `context/reverse_outline_baseline.md`, runs `check_integrity.py --preflight` (Hard Invariants + Human-Only Style Diagnostics), `audit_numbers.py --cross-doc-audit`, and visual figure/PNG/`Source_Data` parity checks, and logs ranked `D-ID` defects via `defect_register.py add` into `DEFECT_REGISTER.md` with **zero file mutations**.

### 2. Holistic Surgical Mode (`--mode surgical` — Recommended Default for `<=4,500w`)
Eliminates unnecessary section shattering and two-pass prose churn on mature manuscripts:
1. **Whole-File Snapshot & Preflight:** `split_manuscript.py --mode surgical` writes immutable `baseline/` and untouched `staged/` working copies (`manifest.json` v3 with heading index, zero section splitting) plus `defect_register.json` and `passport.json`.
2. **Holistic Defect Audit & Single Gate:** One `defect-auditor` reads the full Main Text, Supplement(s), and figure artifacts in context and registers concrete `D-ID` defects via `defect_register.py add` (`--paragraph-index`, `--anchor-regex`, `--heading-scope`, or `--whole-file`). The author approves exact `D-ID`s via `defect_register.py decide` and locks the approved set with `passport.py set-phase --lock-approved-defects`.
3. **Unified Surgical + Phrasing Pass:** One holistic `surgical-editor` fixes approved structural, factual/cross-ref, clarity, and voice defects in a single pass—touching ONLY approved `D-ID` paragraphs while leaving every other sentence verbatim.
4. **Deterministic Scope Lock & Independent Audit:** `defect_register.py check-scope` (also auto-enforced by `assemble_manuscript.py --check-scope`, `--write-audit-hashes`, `--export-staged`, and `--apply-staged`) fails closed (`SCOPE-CREEP`, exit `1`) if any unregistered paragraph was modified. A fresh read-only `integrity-auditor` runs Hard-Invariants `check_integrity.py`, `audit_numbers.py --strict-architect`, `defect_register.py verify --mark-verified`, and adversarial word-diff review before `--apply-staged --write-revision-diff` applies exact audited bytes with a persistent SHA-256 backup and emits `SURGICAL_UNIFIED_PASS: COMPLETE`.

### 3. Multi-Agent Architecture Mode (`--mode architecture` — 5 Phases, 2 Human Gates)
Preserves the full multi-agent restructuring pipeline for `>4,500w` or macro-rearchitecture drafts, upgraded with v2.0 **No-Edit-Unless-Defect-Named** discipline and Hard-Invariants-Only worker self-checks:
1. **Phase 0 — Discovery, Deterministic Split & Gate 1:** Discovers the manuscript bundle (`draft.md`, `SUPPLEMENTARY*.md`, `REFERENCES*.md`, `CUT_FINDINGS.md`, `FIGURE_SPEC.md`, `COVER_LETTER.md`, `numbers.json`, local `verify_*.py`, sibling `*.template.md`), splits into disjointly owned sections with **byte-exact SHA-256 round-trip verification** and immutable `baseline_sections/` (classifying Nature-style `###` Backmatter/Governance H3s under `## Online Methods`, including `### Use of large language models`, and isolating read-only inline `### Table K |` blocks via `split_manuscript.py --lock-backmatter`), initializes `defect_register.json`, and locks Gate-1 `--restructure-mode` (`spine-locked|merge-and-demote|full-rearchitecture`), `--figure-renumber-policy` (`locked|allowed`), and active venue hard word caps in `passport.json` and `MASTER_BLUEPRINT.md §1`.
2. **Phase 1 — Read-Only Diagnosis, Story Triage, Negotiation & Gate 2:** Specialist agents (`abstract`, `intro`, `results-1..K`, `discussion`, read-only `supp-curator`) tag Results paragraphs `CORE` / `CONDENSE` / `DEMOTE_TO_SUPP` (`KEEP` on clean sections), log named `D-ID`s, and propose transfers. `chief-editor` writes `MASTER_BLUEPRINT.md` with Canonical Glossary, claim-strength ceilings, Paragraph-Level Story Triage, and a **Two-Option Gate 2** backed by `transfer_ledger.py demote-paragraph` ripple scans.
3. **Phase 2 — Gate-2 Structural Mutations & Phased Waves:** Runs approved structural mutations (`manifest_ops.py merge-sections` / `split-section` / `reorder` / `add-section`) and narrative waves (`Wave 1A: Results` → `Wave 1B: Abstract / Intro / Discussion` → `Wave 2: sharded methods / supp-tables / supp-notes / backmatter / archive + references`, auto-settling untouched targets via `transfer_ledger.py settle-unchanged`). Approved whole-paragraph demotions extract atomically (`transfer_ledger.py execute-demotion`), `KEEP` sections stay untouched, every non-`KEEP` edit traces to approved `D-ID`s/`T-ID`s under the **Shared 8-Point Semantic-Preservation & Anti-Inflation Contract**, and workers self-check via Hard-Invariants-Only `check_integrity.py --section-check` + `check_integrity.py --word-diff`.
4. **Phase 3 — Staged Assembly, Legend Harmonizer, Word-Diff Coherence & Renumbering:** Reassembles `assembled/`, emits `reverse_outline_diff.md` and `phase3_word_diff.md` (with `merged_from` composite baselines and `split_from` labels), runs a single-pass **Legend Harmonizer** (including **Hybrid Mode** for inline Main + separate `legend_ed_*` plus resolved-PNG/`Source_Data_*.xlsx` parity), runs `chief-editor`'s coherence audit, optional fail-closed renumbering (`renumber_manuscript.py`), and `verify_shadow/` staging.
5. **Phase 4 — Independent Audit, Anti-Churn Review & Safe Staged Apply:** A fresh read-only `integrity-auditor` runs **Layer A** deterministic gates (`audit_numbers.py --strict-architect`, `check_integrity.py`, `defect_register.py check-scope`, `transfer_ledger.py verify --assembled`, local `verify_*.py`), **Layer B** 6-point adversarial diff audit, and **Layer C** Before → After Anti-Churn Review (`IMPROVED` / `HYGIENE-ONLY` / `KEEP-UNCHANGED` / `NEUTRAL` / `REGRESSED` + `manifest_ops.py revert-section` rollback). Only after `AUDIT-PASS` does `assemble_manuscript.py --apply-staged --write-revision-diff` save a SHA-256 pre-apply backup, apply audited bytes, export `REVISION_DIFF.md` + `FINAL_REVIEW.md`, and emit the `/paper-polish` Handoff Block.

---

## Core Guarantees (v2.0)

- **Hard Invariants vs. Human-Only Style Diagnostics (`check_integrity.py`):**
  - **`HARD_INVARIANTS` (gating / exit `1` on blockers):** Citation and cross-ref conservation, `{{placeholder}}` conservation, structural markup & GFM table integrity, acronym integrity, UK/US spelling consistency, `[AUTHOR ADVISORY]` prose leak detection, and active hard word caps (`--max-main-words`, `--max-abstract-words`, `--max-legend-words`, `--max-ed-legend-words`). `check_integrity.py --section-check` defaults to **Hard Invariants ONLY** (zero soft style noise emitted to editing workers); pass `check_integrity.py --hard-only` to strip style diagnostics in any mode.
  - **`STYLE_DIAGNOSTICS` (human-only, strictly non-blocking):** Statistical density (`nums/sent`, `>=3`-paren sentences), cadence (`<=18w` triplets, `% <=20w`, uniform runs, `POST_ARCHITECT_RESTORE`), `cap - 25` legend soft-warnings, prose em/spaced-en dashes, regex AI tells, and one-off/undefined acronyms. Shown in Gate-1 `--preflight` and full audits (or opted into via `check_integrity.py --section-check --include-style-diagnostics`) so human authors can triage without agents Goodharting prose metrics.
- **Deterministic Scope Lock (`defect_register.py`):** Every edited paragraph traces to an approved `D-ID` (plus approved `T-ID`s and Gate-2 `merged_from`/`split_from` lineage in `architecture` mode). `defect_register.py check-scope` fails closed (`SCOPE-CREEP`) on any unregistered modification and reports untouched-block conservation; `passport.py set-phase --lock-approved-defects` prevents unauthorized post-Gate defect injection.
- **Assumed-Correct Findings & 100% Lossless Conservation:** Never critiques statistical validity, reruns analyses, or alters empirical numbers, signs, tests, or claim strength. Cross-section numeric conflicts stay untouched as `[AUTHOR ADVISORY: INTERNAL CONTRADICTION]` unless reconciled against `numbers.json` (`audit_numbers.py --ic-resolutions`). Every `move`, `demote_to_supp`, `promote_to_main`, `copy_promote`, or approved `cut_to_archive` is tracked by `T-ID` (`SENT` + `RECEIVED`); approved reserves stay verbatim in non-submitted `CUT_FINDINGS.md`.
- **Standalone Zero-Dependency Verifiers & Template Lock:** Pure Python 3.10+ stdlib (`_pa_shared.py` for cross-platform locks, atomic `os.replace()` writes, and BOM/YAML/fence-safe scanning). `audit_numbers.py` and `check_integrity.py` stay **100% standalone** with zero `_pa_shared.py` or `defect_register.py` imports. Detects sibling `*.template.md` sources and enforces 100% `{{placeholder}}` conservation. Tested on Linux, macOS, and Windows.
- **Resumable Runs & Persistent Backups:** Mode-aware `passport.py verify-resume` + `passport.py status`, plus SHA-256-verified pre-apply backups in `~/.paper_architect_backups/` (`--backup-dir` / `PAPER_ARCHITECT_BACKUP_DIR`) with one-command rollback (`assemble_manuscript.py --restore-backup <backup_dir>`).

---

## Choosing Between `/paper-architect` and `/paper-polish`

- **Mature draft (`<=4,500w`) needing targeted fixes + clean prose:** Run `/paper-architect` in default **`surgical`** mode. Its **Unified Surgical + Phrasing Pass** fixes approved structural and prose defects together and emits `SURGICAL_UNIFIED_PASS: COMPLETE`—no second `/paper-polish` pass is needed (if invoked, `/paper-polish` defaults to **Convergence Exit** or strictly untouched-paragraph scope).
- **Early or large draft (`>4,500w`) needing macro-restructuring or de-densification:** Run `/paper-architect` in **`architecture`** mode, then optionally run `/paper-polish` (consuming the Handoff Block and activating `POST_ARCHITECT_RESTORE` only if cadence scars remain, while hard-banning Pass-2 edits on archival `SUPPLEMENTARY*.md`).
- **Already-structured draft needing phrasing & natural scientific voice only:** Run `/paper-polish` standalone (defect-anchored edits leaving clean prose verbatim, strict `audit_numbers.py --strict-no-add` lock, full `check_integrity.py` inspection, and persistent backups in `~/.local/share/paper-polish/backups/`).

---

## Installation

### Google Antigravity Plugin (Recommended)
```bash
git clone https://github.com/dengrish/paper-architect.git ~/.gemini/config/plugins/paper-architect
```
Reload plugins in Antigravity, then invoke `/paper-architect` and/or `/paper-polish` on any manuscript bundle.

### Standalone Agent Skills (Claude Code / Codex / Cursor / Gemini CLI)
Copy or symlink both `skills/paper-architect` and `skills/paper-polish` into your agent's skills directory (e.g., `~/.claude/skills/` or `~/.codex/skills/`) so `/paper-polish` resolves its shared sibling scripts at `../paper-architect/scripts/`. Without native `swarm`, `/paper-architect` falls back to its hub-and-spoke subagent protocol ([editorial_protocol.md](skills/paper-architect/references/editorial_protocol.md) §4).

### Optional Companion Skills for `/paper-polish`
When installed, `/paper-polish` delegates Pass 1 to [`sciwrite`](https://github.com/labarba/sciwrite) and Pass 2 to an installed `humanizer` skill under scientific-register overrides; if absent, it runs its built-in defect-anchored clarity and anti-AI-tell sweeps directly.

---

## Repository Structure

```text
paper-architect/
├── plugin.json                                # Antigravity plugin manifest (v2.0.0: /paper-architect + /paper-polish)
├── assets/logo.svg                            # Plugin icon
├── .github/workflows/ci.yml                   # Python 3.10–3.13 regression CI (Linux, macOS, Windows)
└── skills/
    ├── paper-architect/
    │   ├── SKILL.md                           # 3-mode Coordinator runbook (audit-only, surgical, architecture)
    │   ├── references/
    │   │   ├── editorial_protocol.md          # Holistic Surgical/Audit-Only & Architecture protocols, 8-Point Contract, Briefs A–G
    │   │   ├── scidedense_rules.md            # Human-only density/cadence diagnostics, Anti-Inflation & Anti-Wall rules
    │   │   ├── venue_profiles.md              # Venue matrix, hard word-cap flags, 3 comp-bio archetypes & Altitude check
    │   │   └── sections/                      # Comp-bio rubrics (Mensh & Kording, Swales CARS, Gopen & Swan, Schimel, Rougier)
    │   │       ├── abstract.md
    │   │       ├── introduction.md
    │   │       ├── results.md
    │   │       ├── discussion.md
    │   │       ├── figure_legends.md          # Hard legend caps, 1-use acronym ban & Phase-3 Legend Harmonizer
    │   │       ├── methods.md
    │   │       ├── supplement.md
    │   │       ├── references.md
    │   │       └── tables_backmatter.md       # Data-Cell Immutability Lock & Backmatter Lock
    │   ├── scripts/                           # Stdlib-only deterministic Python CLI suite
    │   │   ├── _pa_shared.py                  # Shared locks, atomic I/O & BOM/YAML/fence line scanner
    │   │   ├── split_manuscript.py            # 3-mode splitter (--mode auto|surgical|audit-only|architecture), Methods H3 & inline Table locks
    │   │   ├── defect_register.py             # Lock-safe D-ID register (init/add/decide/render/check-scope/verify) & SCOPE-CREEP guard
    │   │   ├── assemble_manuscript.py         # Direct staged/ & section assembly, --check-scope, verify_shadow, diffs & backups
    │   │   ├── manifest_ops.py                # Atomic merge-sections / split-section / reorder / add-section / set-editable / revert-section
    │   │   ├── transfer_ledger.py             # Lock-safe T-ID tracker, demote-paragraph ripple scanner, execute-demotion & verifier
    │   │   ├── passport.py                    # Mode-aware resumable checkpoint state, --lock-approved-defects & external-tamper guard
    │   │   ├── renumber_manuscript.py         # Fail-closed bijection-verified citation & Supp Note renumberer
    │   │   ├── audit_numbers.py               # Standalone numeric conservation (--figure-spec, --ic-resolutions, --cross-doc-audit)
    │   │   └── check_integrity.py             # Standalone Hard Invariants vs Style Diagnostics, hard word caps & --word-diff
    │   └── tests/
    │       └── test_paper_architect_scripts.py # Automated regression & packaging test suite (both skills)
    └── paper-polish/
        └── SKILL.md                           # 3-pass defect-anchored phrasing, SURGICAL_UNIFIED_PASS handoff & voice orchestrator
```

---

## Running Tests

```bash
python3 -m unittest discover -s skills/paper-architect/tests -v
```

Requires only Python 3.10+ (and `git` for optional git word-diff output, with automatic `difflib` fallback).

## License

[MIT](LICENSE)
