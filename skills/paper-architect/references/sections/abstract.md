# Gold-Standard Rubric: Title & Abstract / Summary Paragraph

## Mission & Reader Mental Model
The Title and Abstract are the highest-leverage text in the paper (Mensh & Kording Rule 9): editors, reviewers, and interdisciplinary computational biologists decide whether to read—or desk-reject—the manuscript from these 125–250 words alone. The Abstract must tell a **complete, self-contained miniature story** (Mensh & Kording Rule 5) accessible outside the narrow subspecialty.

> **Frontmatter & Shared Invariants:** Obey `references/scidedense_rules.md` Hard Invariants (Assumed-Correct Findings, Internal Contradiction Protocol, Pre-Trim Conservation). On `00_frontmatter.md`, edit **ONLY** the Title (`# Title` and matching YAML `title:` if approved in `MASTER_BLUEPRINT.md`)—never author names, affiliations, footnotes, or other YAML fields.

---

## Gold-Standard Structural Blueprint

### 1. Title (Rule of One & Skim-Read Spine)
- Communicate the **single central biological or methodological contribution** (Mensh & Kording Rule 1).
- Match claim strength strictly (correlative results must NOT receive a causal title).
- Respect venue character caps (*Nature* ≤ 75c; *Nature Methods/Biotech* ≤ 66–75c; *Science* ≤ 96c; local `verify_*.py` wins).
- Avoid colons, redundant lead-ins (*"A study of..."*, *"Computational analysis of..."*), and undefined acronyms.

### 2. Abstract / Summary Paragraph (Venue-Calibrated Move Funnel)
Verify required moves appear **in exact sequence**, applying the right compression tier for the active venue:

| # | Move | *Nature* (~200w) / *PLOS* (~250w) | Compact (`≤ 125–150w`: *Science*, *Cell*, *Nat. Sisters/Methods/Comms*) | Purpose & Test |
|---|---|---|---|---|
| 1 | **Broad field context** | 1–2 sents | Merge Moves 1+2 into **1–2 crisp sents total** | Accessible across biology/computational science |
| 2 | **Specific domain background** | 1–2 sents | *(merged above)* | Narrows to biological system / computational regime |
| 3 | **Knowledge gap / bottleneck** | 1 sent | 1 sent | Sharp `"However, ..."` naming the missing mechanism or computational failure mode |
| 4 | **Core contribution / finding** | 1 sent | 1 sent | Explicit active marker (`"Here we show..."`, `"Here we develop..."`) naming what was done AND found |
| 5 | **Key supporting evidence & contrast** | 2–3 sents | 1–2 sents | Summarizes the 2–3 decisive results from finalized Wave 1A Results vs. prior belief or SOTA |
| 6 | **Mechanistic or practical implication** | 1–2 sents | 1 sent | States what changes conceptually or practically |
| 7 | **Broader outlook** | 0–2 sents (optional) | **Omit** (drop to stay ≤ 150w) | Venue-dependent macro horizon (zero hype) |

### 3. Special Layout: Unheaded *Nature* Intro Inside `## Abstract`
If `manifest.json` sets `has_unheaded_intro: true` (e.g., *Nature Microbiology* drafts where `## Abstract` holds ¶1 Summary Paragraph followed immediately by ¶2–¶4 unheaded Introduction before `## Results`):
- **Preserve the multi-paragraph layout** (do NOT delete ¶2–¶4 as Abstract bloat!).
- Apply **this rubric strictly to ¶1** (the Summary Paragraph), and apply **`references/sections/introduction.md` (Swales CARS funnel) to ¶2..N**!

## Computational Biology Specifics
- **Name the contribution archetype cleanly** (biological discovery vs. method/algorithm vs. atlas/resource) and distinguish in silico discovery from external/wet-lab validation.
- **Pre-Trim Conservation (`scidedense_rules.md` §4):** Keep headline scale and primary effect sizes that *are* the finding; never delete an Abstract-unique number in Wave 1B unless already verified in Results/Tables/Methods/Supplement or registered as a Gate-2 `move` in Phase 1A.
- **Acronym austerity:** Include an acronym in the Abstract ONLY if universal (`DNA`, `RNA`, `CRISPR`, `AI`) OR reused ≥ 2 times inside the Abstract. Before removing a single-use acronym from Abstract, verify that Main Text still expands it on first use!

## Cross-Section Transfer Triggers
- **Pull IN (Wave 1B from finalized Results):** Newly promoted Core Headline Results needed for Abstract–Results alignment.
- **Push OUT (Phase 1A proposal only!):** Abstract-unique Move 1–3 background stats (`-> intro`) or granular sub-metrics (`-> results_XX`/`methods_XX`/`supp_XX`).

## Anti-Patterns & Fixes
- **Missing Move 4:** Rewrite `"We analyzed X to investigate Y"` → `"Here we show that X governs Y across Z..."`.
- **Throat-clearing:** Delete `"In this study, we..."`, `"This paper presents..."`.
- **Move 1–2 bloat:** If >40% of words sit before `"However,"`, compress background so Moves 4–6 get >50% of the budget.

## Section Completion Checklist
- [ ] Title reflects the single central contribution, matches claim strength, and meets venue char cap (authors/affiliations untouched).
- [ ] Moves appear in exact sequence with explicit Move 4 active marker and venue-appropriate compression.
- [ ] Every headline claim matches finalized Wave 1A Results (identical terminology; valid precision rounding allowed; any contradiction flagged as `[AUTHOR ADVISORY: INTERNAL CONTRADICTION]`).
- [ ] Zero Abstract-unique numbers dropped without an approved Phase 1A Transfer Ledger `move`.
- [ ] Word count meets active venue ceiling & `verify_*.py`; zero prose em dashes (`—`), zero AI staging.
