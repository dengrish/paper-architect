# Paper Architect

[![CI](https://github.com/dengrish/paper-architect/actions/workflows/ci.yml/badge.svg)](https://github.com/dengrish/paper-architect/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-3776AB.svg)](https://www.python.org/)

**Two-stage computational biology manuscript suite** for Antigravity (and Agent Skills–compatible coding agents), bundling two complementary slash commands in one plugin:

- **`/paper-architect`** — Multi-agent **macro-structure, section presentation, cross-section result placement, figure–text alignment, and lossless `scidedense` statistical density** for Markdown manuscripts targeting *Nature*, *Science*, *Cell*, *PNAS*, *Nature Methods*, *Nature Biotechnology*, *Nature Communications*, *PLOS Computational Biology*, *Bioinformatics*, and *bioRxiv*.
- **`/paper-polish`** — **3-pass idempotent sentence-level phrasing and voice polish** (Pre-Flight → clarity/consistency → natural scientific voice → deterministic + fresh-context diff audit) with **`POST_ARCHITECT_RESTORE`** cadence restoration, archival `SUPPLEMENTARY*.md` Pass-2 protection, a **strict zero-number-mutation lock**, and persistent pre-edit backups.

Both skills treat all empirical findings and numbers as **assumed correct** and share one canonical pair of zero-dependency verification scripts (`skills/paper-architect/scripts/audit_numbers.py` and `skills/paper-architect/scripts/check_integrity.py`).

---

## How It Works (5 Phases, 2 Human Gates)

1. **Phase 0 — Discovery, Deterministic Split & Gate 1:** Discovers the manuscript bundle (`draft.md`, `SUPPLEMENTARY*.md`, `REFERENCES*.md`, `CUT_FINDINGS.md`, `FIGURE_SPEC.md`, `COVER_LETTER.md`, `numbers.json`, local `verify_*.py`, sibling `*.template.md`), splits into disjointly owned sections with **byte-exact SHA-256 round-trip verification** and immutable `baseline_sections/` (automatically classifying Nature-style `###` Backmatter/Governance H3s under `## Online Methods`, including `### Use of large language models`, and isolating read-only inline `### Table K |` blocks), extracts a **Paragraph-Level Reverse Outline** and acronym/density diagnostics, defaults Backmatter to editable **Backmatter Lock**, and locks Gate-1 `--restructure-mode` (`spine-locked|merge-and-demote|full-rearchitecture`) and `--figure-renumber-policy` (`locked|allowed`) in `passport.json` (recording any venue `--max-legend-words <N>` override in `MASTER_BLUEPRINT.md §1`).
2. **Phase 1 — Read-Only Diagnosis, Story Triage, Negotiation & Gate 2:** Specialist agents (`abstract`, `intro`, `results-1..K`, `discussion`, read-only `supp-curator`) audit sections—tagging every Results paragraph `CORE` / `CONDENSE` / `DEMOTE_TO_SUPP` (`KEEP` on clean sections)—and propose transfers. `chief-editor` writes a 4-section `MASTER_BLUEPRINT.md` with Canonical Glossary, claim-strength ceilings, Paragraph-Level Story Triage, and a **Two-Option Gate 2** (Option A: Preserve Spine vs. Option B: Bold Restructure when warranted, backed by `transfer_ledger.py demote-paragraph` ripple scans).
3. **Phase 2 — Gate-2 Structural Mutations, Phased Restructuring & `scidedense`:** After Gate 2, Coordinator runs approved mutations (`manifest_ops.py merge-sections` / `split-section` / `reorder` / `add-section`) and narrative waves (`Wave 1A: Results` → `Wave 1B: Abstract / Intro / Discussion` → `Wave 2: sharded methods / supp-tables / supp-notes / backmatter / archive + references`, auto-settling untouched targets via `settle-unchanged`). Approved whole-paragraph demotions extract atomically (`transfer_ledger.py execute-demotion`), and every worker audits its word diff against the **Shared 8-Point Semantic-Preservation & Anti-Inflation Contract**.
4. **Phase 3 — Staged Assembly, Legend Harmonizer, Word-Diff Coherence & Renumbering:** Reassembles staged `assembled/` outputs, emits `reverse_outline_diff.md` and `phase3_word_diff.md` (with `merged_from` composite baselines and `split_from` labels), runs a single-pass **Legend Harmonizer** when separate legend files exist (including **Hybrid Mode** for inline Main + separate `legend_ed_*` via `[LEGEND-SYNC]` advisories, plus resolved-PNG / `Source_Data_*.xlsx` visual caption parity), runs `chief-editor`'s word-diff & full-Supplement/Companion coherence audit, runs optional fail-closed citation & Supplementary Note renumbering (`renumber_manuscript.py`), and stages `verify_shadow/`.
5. **Phase 4 — Independent Audit, Anti-Churn Review & Safe Staged Apply:** A fresh read-only `integrity-auditor` runs **Layer A** deterministic gates (`audit_numbers.py --strict-architect`, optional `--cross-doc-audit`, `check_integrity.py`, `transfer_ledger.py verify --assembled`, local `verify_*.py`), **Layer B** 6-point adversarial diff audit, and **Layer C** Before → After Anti-Churn Review (`IMPROVED` / `HYGIENE-ONLY` / `KEEP-UNCHANGED` / `NEUTRAL` / `REGRESSED` + cadence audit + `revert-section` rollback). Only after `AUDIT-PASS` does `assemble_manuscript.py --apply-staged --write-revision-diff` save a SHA-256-verified pre-apply backup, apply exact audited bytes, export `REVISION_DIFF.md` + `FINAL_REVIEW.md`, and emit the `/paper-polish` Handoff Block.

---

## Core Guarantees

- **Assumed-Correct Findings Contract:** Never critiques statistical validity, reruns analyses, fabricates missing parameters/citations, or alters empirical numbers, signs, tests, or claim strength. Genuine cross-section numeric conflicts stay untouched as `[AUTHOR ADVISORY: INTERNAL CONTRADICTION]` unless explicitly reconciled at Gate 2 against `numbers.json`.
- **Zero-Dependency Cross-Platform Python Tooling:** All scripts use only the Python 3.10+ standard library (shared `_pa_shared.py` for POSIX/Windows locks, atomic `os.replace()` writes, and BOM/YAML/fence-safe Markdown scanning; `audit_numbers.py` and `check_integrity.py` stay standalone with zero `_pa_shared.py` dependency). Tested on Linux, macOS, and Windows.
- **100% Lossless Transfer Ledger & Cut/Reserve Archive:** Every `move`, `demote_to_supp`, `promote_to_main`, `copy_promote`, or Gate-2-approved `cut_to_archive` is tracked by `T-ID` (`SENT` + `RECEIVED`) with exact target-section numeric & `{{placeholder}}` multiplicity checks. Approved cuts or revision reserves are saved verbatim in non-submitted `CUT_FINDINGS.md` (never auto-cut; excluded from `verify_shadow/`; restorable via `--archive` / `--old-archive`).
- **Template-Generated Manuscripts:** Detects sibling `*.template.md` sources and enforces 100% `{{placeholder}}` conservation.
- **Resumable Runs & Persistent Backups:** Resume large 20–50+ section runs via `passport.py verify-resume` + `passport.py status`. Before `assemble_manuscript.py --apply-staged` edits live files, it saves a persistent SHA-256-verified snapshot to `~/.paper_architect_backups/` (`--backup-dir` / `PAPER_ARCHITECT_BACKUP_DIR`) with one-command rollback (`assemble_manuscript.py --restore-backup <backup_dir>`).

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
When installed, `/paper-polish` delegates Pass 1 to [`sciwrite`](https://github.com/labarba/sciwrite) and Pass 2 to an installed `humanizer` skill under scientific-register overrides; if absent, it runs its built-in clarity and anti-AI-tell sweeps directly.

---

## Recommended 2-Stage Workflow

1. **`/paper-architect`** — Macro-structure, section presentation, cross-section placement, figure–text & legend alignment, and lossless `scidedense` statistical density rebalancing.
2. **`/paper-polish`** — Consumes `/paper-architect`'s Handoff Block (activating **`POST_ARCHITECT_RESTORE`** on Main Body when cadence scars are flagged, while hard-banning `humanizer` Pass 2 on archival `SUPPLEMENTARY*.md`) or runs standalone to polish rhythm, consistency, and natural scientific voice under a strict zero-number-mutation lock with persistent backups (`~/.local/share/paper-polish/backups/`).

---

## Repository Structure

```text
paper-architect/
├── plugin.json                                # Antigravity plugin manifest (/paper-architect + /paper-polish)
├── assets/logo.svg                            # Plugin icon
├── .github/workflows/ci.yml                   # Python 3.10–3.13 regression CI (Linux, macOS, Windows)
└── skills/
    ├── paper-architect/
    │   ├── SKILL.md                           # 5-phase Coordinator runbook
    │   ├── references/
    │   │   ├── editorial_protocol.md          # Swarm Turn-1, 8-Point Shared Contract, Wave-2 sharding, Briefs A–G & fallback
    │   │   ├── scidedense_rules.md            # Lossless density governance, Anti-Inflation & Anti-Wall rules
    │   │   ├── venue_profiles.md              # Venue matrix, 3 comp-bio archetypes & Altitude check
    │   │   └── sections/                      # Comp-bio rubrics (Mensh & Kording, Swales CARS, Gopen & Swan, Schimel, Rougier)
    │   │       ├── abstract.md
    │   │       ├── introduction.md
    │   │       ├── results.md
    │   │       ├── discussion.md
    │   │       ├── figure_legends.md          # 200–255w Main discipline, 1-use acronym ban & Phase-3 Legend Harmonizer
    │   │       ├── methods.md
    │   │       ├── supplement.md
    │   │       ├── references.md
    │   │       └── tables_backmatter.md       # Data-Cell Immutability Lock & Backmatter Lock
    │   ├── scripts/                           # Stdlib-only deterministic Python CLI suite
    │   │   ├── _pa_shared.py                  # Shared locks, atomic I/O & BOM/YAML/fence line scanner
    │   │   ├── split_manuscript.py            # Fence/YAML/blockquote-safe splitter, >60w stats, Methods backmatter H3 & inline Table locks
    │   │   ├── assemble_manuscript.py         # phase3_word_diff.md, verify_shadow, --sync-companion-titles & backups
    │   │   ├── manifest_ops.py                # Atomic merge-sections / split-section / reorder / add-section / add-source / set-editable / revert-section
    │   │   ├── transfer_ledger.py             # Lock-safe transfer tracker, demote-paragraph ripple scanner, execute-demotion & verifier
    │   │   ├── passport.py                    # Resumable checkpoint state, restructure/figure policies & external-tamper guard
    │   │   ├── renumber_manuscript.py         # Fail-closed bijection-verified citation & Supp Note (`Supplementary Note`/`Note S`) renumberer
    │   │   ├── audit_numbers.py               # Standalone numeric conservation (--figure-spec, --ic-resolutions, --cross-doc-audit, collision warnings)
    │   │   └── check_integrity.py             # Standalone citations, xrefs, cadence/POST_ARCHITECT_RESTORE, Main/ED --max-legend-words & --word-diff
    │   └── tests/
    │       └── test_paper_architect_scripts.py # Automated regression & packaging test suite (both skills)
    └── paper-polish/
        └── SKILL.md                           # 3-pass idempotent phrasing, POST_ARCHITECT_RESTORE & voice orchestrator
```

---

## Running Tests

```bash
python3 -m unittest discover -s skills/paper-architect/tests -v
```

Requires only Python 3.10+ (and `git` for optional git word-diff output, with automatic `difflib` fallback).

## License

[MIT](LICENSE)
