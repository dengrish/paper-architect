# Paper Architect

[![CI](https://github.com/dengrish/paper-architect/actions/workflows/ci.yml/badge.svg)](https://github.com/dengrish/paper-architect/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-3776AB.svg)](https://www.python.org/)

**Two-stage computational biology manuscript suite** for Antigravity (and Agent Skills–compatible coding agents), bundling two complementary slash commands in one plugin:

- **`/paper-architect`** — Multi-agent **macro-structure, section-by-section presentation, cross-section result placement, figure–text alignment, and lossless `scidedense` statistical density** for computational biology Markdown manuscripts targeting *Nature*, *Science*, *Cell*, *PNAS*, *Nature Methods*, *Nature Biotechnology*, *Nature Communications*, *PLOS Computational Biology*, *Bioinformatics*, and *bioRxiv*.
- **`/paper-polish`** — **3-pass idempotent sentence-level phrasing and voice polish** (Pre-Flight → clarity/consistency → natural scientific voice → deterministic + fresh-context diff audit) under a **strict zero-number-mutation lock** with persistent pre-edit backups.

Both skills treat all empirical findings and numbers as **assumed correct** and share one canonical pair of zero-dependency verification scripts (`audit_numbers.py` and `check_integrity.py`).

---

## How It Works (5 Phases, 2 Human Gates)

1. **Phase 0 — Discovery, Deterministic Split & Gate 1:** Discovers the manuscript bundle (`draft.md`, `SUPPLEMENTARY*.md`, `REFERENCES*.md`, pre-existing `CUT_FINDINGS.md`, `FIGURE_SPEC.md`, `COVER_LETTER.md`, local `verify_*.py`, and sibling `*.template.md`), splits into individually owned section files with **byte-exact SHA-256 round-trip verification** and immutable per-section baselines (`baseline_sections/`), extracts a **Paragraph-Level Reverse Outline** (`MONOLITH >200w`, `MONOLITH 9s+`, `1-SENT WALL`) plus one-off/undefined acronym diagnostics, assigns disjoint Figure Legend ownership, and initializes a resumable **Material Passport** (`passport.json`).
2. **Phase 1 — Read-Only Diagnosis, Peer Negotiation & Gate 2:** Specialist section agents (`abstract`, `intro`, `results-1..K`, `discussion`, read-only `supp-curator`) diagnose their sections against computational biology rubrics and propose cross-section moves/promotions/demotions/cuts. `chief-editor` synthesizes a lean 4-section `MASTER_BLUEPRINT.md` (active venue row & altitude, word budgets & subheading spine, Canonical Glossary & claim ceilings, and Transfer Ledger).
3. **Phase 2 — Phased Restructuring & Integrated `scidedense`:** Executes approved edits in strict narrative dependency waves (`Wave 1A: Results` → `Wave 1B: Abstract / Intro / Discussion` → `Wave 2: Methods / Supplement / Archive / References`, auto-settling unchanged targets via `transfer_ledger.py settle-unchanged`), pulling cross-section transfers strictly from immutable verbatim excerpts.
4. **Phase 3 — Staged Assembly, Overseer Coherence & Approved Renumbering:** Reassembles into staged `assembled/` files (never touching live files yet), refreshes `reverse_outline_diff.md`, runs `chief-editor` coherence, runs optional bijection-verified citation & Supplementary Note renumbering (`renumber_manuscript.py`, syncing `--supp` & `--archive` while auto-skipping independent SI bibliographies), and locks staged audit hashes + `verify_shadow/`.
5. **Phase 4 — Independent Audit, Anti-Churn Review & Safe Staged Apply:** A fresh read-only `integrity-auditor` runs **Layer A** deterministic gates (`audit_numbers.py --strict-architect`, `check_integrity.py`, `transfer_ledger.py verify --assembled`, local `verify_*.py`), **Layer B** adversarial mistake audit, and **Layer C** Before → After Anti-Churn & Improvement Review (with transfer-safe `revert-section` rollback). Only after `AUDIT-PASS` does `assemble_manuscript.py --apply-staged --write-revision-diff` write a private SHA-256-verified pre-apply backup (`~/.paper_architect_backups/`), atomically apply the exact audited bytes, print a standalone `--restore-backup` command (`--remove-created` / `--force` supported), and export **`REVISION_DIFF.md`** (section-scoped diffs, with automatic whole-file fallback after renumbering) with `FINAL_REVIEW.md` and Companion Sync Check embedded.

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
Copy or symlink both `skills/paper-architect` and `skills/paper-polish` into your agent's skills directory (for example `~/.claude/skills/` or `~/.codex/skills/`) so `/paper-polish` resolves its shared sibling scripts at `../paper-architect/scripts/`. When native `swarm` orchestration is unavailable, `/paper-architect` automatically falls back to its hub-and-spoke subagent protocol (`references/editorial_protocol.md` §4).

### Optional Companion Skills for `/paper-polish`
When installed, `/paper-polish` delegates Pass 1 to [`sciwrite`](https://github.com/labarba/sciwrite) and Pass 2 to `humanizer` under explicit scientific-register overrides. If either companion skill is absent, `/paper-polish` automatically applies its built-in clarity and anti-AI-tell sweeps directly.

---

## Recommended 2-Stage Workflow (Both Bundled)

1. **`/paper-architect`** — Macro-structure, section presentation, cross-section result transfer, figure–text alignment, and lossless `scidedense` statistical density rebalancing.
2. **`/paper-polish`** — Uses `/paper-architect`'s Final Editorial Report Handoff Block (or runs standalone on an already-structured draft) to polish sentence rhythm, consistency, and natural scientific voice under a strict zero-number-mutation lock and persistent backup (`~/.local/share/paper-polish/backups/`).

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
    │   │   ├── editorial_protocol.md          # Swarm Turn-1 checklist, Role→Rubric ownership map, briefs & fallback
    │   │   ├── scidedense_rules.md            # Lossless density governance & Hard Invariants
    │   │   ├── venue_profiles.md              # Nature/Science/Cell/PLOS caps, 3 archetypes & Altitude check
    │   │   └── sections/                      # Gold-standard comp-bio rubrics (Mensh & Kording,
    │   │       ├── abstract.md                #   Swales CARS, Gopen & Swan, Schimel, Rougier)
    │   │       ├── introduction.md
    │   │       ├── results.md
    │   │       ├── discussion.md
    │   │       ├── methods.md
    │   │       ├── supplement.md
    │   │       ├── references.md
    │   │       └── tables_backmatter.md
    │   ├── scripts/                           # Stdlib-only deterministic Python CLI suite
    │   │   ├── _pa_shared.py                  # Shared locks, atomic I/O & BOM/YAML/fence line scanner
    │   │   ├── split_manuscript.py            # Fence/YAML/blockquote-safe splitter + Reverse Outline
    │   │   ├── assemble_manuscript.py         # Staged apply, persistent backups/restore, verify_shadow & REVISION_DIFF.md
    │   │   ├── manifest_ops.py                # Atomic reorder / add-section / add-source / revert-section
    │   │   ├── transfer_ledger.py             # Lock-safe cross-section transfer tracker & verifier
    │   │   ├── passport.py                    # Resumable checkpoint state & external-tamper guard
    │   │   ├── renumber_manuscript.py         # Bijection-verified citation & Supplementary Note renumberer
    │   │   ├── audit_numbers.py               # Shared numeric conservation & --strict-architect / --strict-no-add blocker
    │   │   └── check_integrity.py             # Shared citations, xrefs, markup, tables, {{placeholders}} & hygiene
    │   └── tests/
    │       └── test_paper_architect_scripts.py # Automated regression & packaging test suite (both skills)
    └── paper-polish/
        └── SKILL.md                           # 3-pass idempotent phrasing & voice orchestrator (uses shared scripts)
```

---

## Running Tests

```bash
python3 -m unittest discover -s skills/paper-architect/tests -v
```

Requires only Python 3.10+ (and `git` for word-diff output, with automatic `difflib` fallback).

## License

[MIT](LICENSE)
