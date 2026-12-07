# Paper Architect

[![CI](https://github.com/dengrish/paper-architect/actions/workflows/ci.yml/badge.svg)](https://github.com/dengrish/paper-architect/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-3776AB.svg)](https://www.python.org/)

**Two-stage computational biology manuscript suite** for Antigravity (and Agent Skills–compatible coding agents), bundling two complementary slash commands in one plugin:

- **`/paper-architect`** — Multi-agent **macro-structure, section-by-section presentation, cross-section result placement, figure–text alignment, and lossless `scidedense` statistical density** for computational biology Markdown manuscripts targeting *Nature*, *Science*, *Cell*, *PNAS*, *Nature Methods*, *Nature Biotechnology*, *Nature Communications*, *PLOS Computational Biology*, *Bioinformatics*, and *bioRxiv*.
- **`/paper-polish`** — **3-pass idempotent sentence-level phrasing and voice polish** (Pre-Flight → clarity/consistency → natural scientific voice → deterministic + fresh-context sentence-cropped diff audit) with **`POST_ARCHITECT_RESTORE`** post-compression cadence restoration, archival `SUPPLEMENTARY*.md` Pass-2 protection, a **strict zero-number-mutation lock**, and persistent pre-edit backups.

Both skills treat all empirical findings and numbers as **assumed correct** and share one canonical pair of zero-dependency verification scripts (`skills/paper-architect/scripts/audit_numbers.py` and `skills/paper-architect/scripts/check_integrity.py`).

---

## How It Works (5 Phases, 2 Human Gates)

1. **Phase 0 — Discovery, Deterministic Split & Gate 1:** Discovers the manuscript bundle (`draft.md`, `SUPPLEMENTARY*.md`, `REFERENCES*.md`, pre-existing `CUT_FINDINGS.md`, `FIGURE_SPEC.md`, `COVER_LETTER.md`, `numbers.json`, local `verify_*.py`, sibling `*.template.md`), splits into individually owned section files with **byte-exact SHA-256 round-trip verification** and immutable baselines (`baseline_sections/`), computes prose + whitespace `>60w` stats, extracts a **Paragraph-Level Reverse Outline** (`MONOLITH >200w`, `MONOLITH 9s+`, `1-SENT WALL`) and acronym diagnostics, assigns disjoint legend ownership, defaults Backmatter to `editable: true` under **Backmatter Lock**, and locks Gate-1 `--restructure-mode` (`spine-locked|merge-and-demote|full-rearchitecture`), `--figure-renumber-policy` (`locked|allowed`), and any venue `--max-legend-words <N>` cap in `passport.json`.
2. **Phase 1 — Read-Only Diagnosis, Story Triage, Peer Negotiation & Gate 2:** Specialist agents (`abstract`, `intro`, `results-1..K`, `discussion`, read-only `supp-curator`) diagnose sections against comp-bio rubrics—tagging every Results paragraph `CORE` / `CONDENSE` / `DEMOTE_TO_SUPP` (`KEEP` when already clean)—and propose cross-section transfers. `chief-editor` writes a 4-section `MASTER_BLUEPRINT.md` with Canonical Glossary, claim-strength ceilings, Paragraph-Level Story Triage, and a **Two-Option Gate 2** (Option A: Preserve Spine vs. Option B: Bold Restructure when warranted, backed by `transfer_ledger.py demote-paragraph` ripple scans and optional Gate-2 `--ic-resolutions`).
3. **Phase 2 — Gate-2 Structural Mutations, Phased Restructuring & `scidedense`:** After Gate 2, Coordinator executes approved structural mutations (`manifest_ops.py merge-sections` / `split-section` with `--repoint-transfers` / `reorder` / `add-section`) and runs narrative waves (`Wave 1A: Results` → `Wave 1B: Abstract / Intro / Discussion` → `Wave 2: sharded methods / supp-tables / supp-notes / backmatter / archive / references`, auto-settling untouched targets via `settle-unchanged`). Approved whole-paragraph demotions extract atomically (`transfer_ledger.py execute-demotion`), and every worker audits its changes against the **Shared 8-Point Semantic-Preservation & Anti-Inflation Contract** before posting `[done]`.
4. **Phase 3 — Staged Assembly, Legend Harmonizer, Word-Diff Coherence & Renumbering:** Reassembles into staged `assembled/` files, emits `reverse_outline_diff.md` and `phase3_word_diff.md` (with `merged_from` composite baselines and `split_from` labels), runs a single-pass **Legend Harmonizer** (when separate legend files exist), runs `chief-editor`'s 8-point word-diff & full-Supplement/Companion coherence audit, runs optional fail-closed citation & Supplementary Note renumbering (`renumber_manuscript.py`, supporting `Supplementary Note`/`Note S` and `--allow-no-supp-file`), and stages `verify_shadow/`.
5. **Phase 4 — Independent Audit, Anti-Churn Review & Safe Staged Apply:** A fresh read-only `integrity-auditor` runs **Layer A** deterministic gates (`audit_numbers.py --strict-architect`, `check_integrity.py [--max-legend-words <N>]`, `transfer_ledger.py verify --assembled`, local `verify_*.py`), **Layer B** 6-point adversarial diff audit, and **Layer C** Before → After Anti-Churn Review (`IMPROVED` / `HYGIENE-ONLY` / `NEUTRAL` / `REGRESSED` + cadence audit + `revert-section` rollback). Only after `AUDIT-PASS` does `assemble_manuscript.py --apply-staged --write-revision-diff` save a SHA-256-verified pre-apply backup (`~/.paper_architect_backups/`), apply the exact audited bytes, export `REVISION_DIFF.md` with `FINAL_REVIEW.md`, and emit the `/paper-polish` Handoff Block (`POST_ARCHITECT_RESTORE` signal).

---

## Core Guarantees

- **Assumed-Correct Findings Contract:** Never critiques statistical validity, reruns analyses, invents missing parameters/citations, or alters empirical numbers, signs, tests, or claim strength. Genuine cross-section numeric conflicts are left untouched and logged as `[AUTHOR ADVISORY: INTERNAL CONTRADICTION]`.
- **Zero-Dependency Cross-Platform Python Tooling:** All scripts in `skills/paper-architect/scripts/` use only the Python 3.10+ standard library (shared `_pa_shared.py` for POSIX `fcntl` / Windows `msvcrt` locks, atomic `os.replace()` writes, and BOM/YAML/fence-safe Markdown scanning; `audit_numbers.py` & `check_integrity.py` paired as standalone verification scripts). Tested on Linux, macOS, and Windows.
- **100% Lossless Transfer Ledger & Cut/Reserve Archive:** Every `move`, `demote_to_supp`, `promote_to_main`, `copy_promote`, or Gate-2-approved `cut_to_archive` is tracked by `T-ID` (`SENT` + `RECEIVED`) with exact target-section numeric & `{{placeholder}}` multiplicity verification. Approved cuts or findings held back for peer-review revisions are saved verbatim in a non-submitted `CUT_FINDINGS.md` archive (never auto-cut; excluded from `verify_shadow/`; restorable in later runs via `--archive` / `--old-archive`).
- **Template-Generated Manuscript Support:** Detects sibling `*.template.md` sources and enforces 100% `{{placeholder}}` conservation (zero dropped, typo'd, fabricated, or unclosed tokens).
- **Resumable Multi-Session Runs & Persistent Pre-Apply Backups:** Interrupt and resume large 20–50+ section manuscripts via `passport.py verify-resume` + `passport.py status`, detecting any external edits to live files or `MASTER_BLUEPRINT.md`. Before `--apply-staged` modifies any live file, it automatically saves a persistent SHA-256-verified backup snapshot to `~/.paper_architect_backups/` (outside `/tmp` and outside your repository, configurable via `--backup-dir` / `PAPER_ARCHITECT_BACKUP_DIR`) with standalone one-command rollback (`assemble_manuscript.py --restore-backup <backup_dir>`).

---

## Installation

### Google Antigravity Plugin (Recommended)
Clone directly into your Antigravity plugins directory:

```bash
git clone https://github.com/dengrish/paper-architect.git ~/.gemini/config/plugins/paper-architect
```

Restart or reload plugins in Antigravity, then invoke `/paper-architect` (macro-structure & density) and/or `/paper-polish` (sentence-level polish) on any manuscript bundle.

### Standalone Agent Skills (Claude Code / Codex / Cursor / Gemini CLI)
Copy or symlink both `skills/paper-architect` and `skills/paper-polish` into your agent's skills directory (for example `~/.claude/skills/` or `~/.codex/skills/`) so `/paper-polish` resolves its shared sibling scripts at `../paper-architect/scripts/`. When native `swarm` orchestration is unavailable, `/paper-architect` automatically falls back to its hub-and-spoke subagent protocol ([editorial_protocol.md](skills/paper-architect/references/editorial_protocol.md) §4).

### Optional Companion Skills for `/paper-polish`
When installed, `/paper-polish` delegates Pass 1 to [`sciwrite`](https://github.com/labarba/sciwrite) and Pass 2 to an installed `humanizer` skill under explicit scientific-register overrides. If either companion skill is absent, `/paper-polish` automatically applies its built-in clarity and anti-AI-tell sweeps directly.

---

## Recommended 2-Stage Workflow (Both Bundled)

1. **`/paper-architect`** — Macro-structure, section presentation, cross-section result transfer, figure–text & legend alignment, and lossless `scidedense` statistical density rebalancing under the Shared 8-Point Semantic-Preservation & Anti-Inflation Contract.
2. **`/paper-polish`** — Consumes `/paper-architect`'s Final Editorial Report Handoff Block (triggering **`POST_ARCHITECT_RESTORE`** on Main Body whenever post-compression cadence scars exist, while hard-banning `humanizer` Pass 2 on archival `SUPPLEMENTARY*.md`), or runs standalone on an already-structured draft, to polish sentence rhythm, consistency, and natural scientific voice using shared sibling scripts (`../paper-architect/scripts/`), sentence-cropped Layer B diffs, a strict zero-number-mutation lock, and persistent backups (`~/.local/share/paper-polish/backups/`).

---

## Repository Structure

```text
paper-architect/
├── plugin.json                                # Antigravity plugin manifest (exposes /paper-architect + /paper-polish)
├── assets/logo.svg                            # Plugin icon
├── .github/workflows/ci.yml                   # Python 3.10–3.13 regression CI (Linux, macOS, Windows)
└── skills/
    ├── paper-architect/
    │   ├── SKILL.md                           # 5-phase Coordinator runbook
    │   ├── references/
    │   │   ├── editorial_protocol.md          # Swarm Turn-1, 8-Point Shared Contract, Wave-2 sharding, Briefs A–G & fallback
    │   │   ├── scidedense_rules.md            # Lossless density governance, Anti-Inflation & Anti-Wall rules
    │   │   ├── venue_profiles.md              # Nature/Science/Cell/PLOS caps, 3 archetypes & Altitude check
    │   │   └── sections/                      # Gold-standard comp-bio rubrics (Mensh & Kording,
    │   │       ├── abstract.md                #   Swales CARS, Gopen & Swan, Schimel, Rougier)
    │   │       ├── introduction.md
    │   │       ├── results.md
    │   │       ├── discussion.md
    │   │       ├── figure_legends.md          # 200–255w Main discipline, 1-use acronym ban & Phase-3 Legend Harmonizer
    │   │       ├── methods.md
    │   │       ├── supplement.md
    │   │       ├── references.md
    │   │       └── tables_backmatter.md       # Data-Cell Immutability Lock & default-editable Backmatter Lock
    │   ├── scripts/                           # Stdlib-only deterministic Python CLI suite
    │   │   ├── _pa_shared.py                  # Shared locks, atomic I/O & BOM/YAML/fence line scanner
    │   │   ├── split_manuscript.py            # Fence/YAML/blockquote-safe splitter, all-role >60w & Backmatter Lock
    │   │   ├── assemble_manuscript.py         # phase3_word_diff.md (incl. merged_from/split_from diffs), verify_shadow, --sync-companion-titles & backups
    │   │   ├── manifest_ops.py                # Atomic merge-sections / split-section / reorder / add-section / add-source / set-editable / revert-section
    │   │   ├── transfer_ledger.py             # Lock-safe transfer tracker, demote-paragraph ripple scanner, execute-demotion & verifier
    │   │   ├── passport.py                    # Resumable checkpoint state, restructure/figure policies & external-tamper guard
    │   │   ├── renumber_manuscript.py         # Fail-closed bijection-verified citation & Supp Note (`Supplementary Note`/`Note S`) renumberer
    │   │   ├── audit_numbers.py               # Shared numeric conservation (--figure-spec, --ic-resolutions, collision warnings)
    │   │   └── check_integrity.py             # Shared citations, xrefs, cadence/POST_ARCHITECT_RESTORE, --max-legend-words & --word-diff
    │   └── tests/
    │       └── test_paper_architect_scripts.py # Automated regression & packaging test suite (both skills)
    └── paper-polish/
        └── SKILL.md                           # 3-pass idempotent phrasing, POST_ARCHITECT_RESTORE & voice orchestrator (shared scripts)
```

---

## Running Tests

```bash
python3 -m unittest discover -s skills/paper-architect/tests -v
```

Requires only Python 3.10+ (and `git` for word-diff output, with automatic `difflib` fallback).

## License

[MIT](LICENSE)
