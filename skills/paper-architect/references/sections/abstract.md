# Rubric: Title & Abstract / Summary Paragraph

The Title and Abstract must deliver a **complete, self-contained miniature story** accessible outside the narrow subspecialty, honoring the active venue cap and altitude pasted into `MASTER_BLUEPRINT.md` §1.

> **Frontmatter Lock:** On `00_frontmatter.md`, edit **ONLY** the Title (`# Title` and matching YAML `title:` if approved in `MASTER_BLUEPRINT.md`)—never author names, affiliations, footnotes, or other YAML fields.

---

## 1. Title
- Communicate the **single central biological or methodological contribution** matching baseline claim strength strictly (never upgrade correlative findings into a causal title).
- Respect the active venue character cap in `MASTER_BLUEPRINT.md` §1 (and local `verify_*.py`).
- Avoid colons, throat-clearing lead-ins (*"A study of..."*, *"Computational analysis of..."*), and undefined acronyms.

## 2. Abstract / Summary Paragraph (Venue-Calibrated Move Funnel)
Deliver required moves **in exact sequence**, matching the compression tier in `MASTER_BLUEPRINT.md` §1:

| # | Move | Expanded (~200–300w: *Nature* / *PLOS*) | Compact (≤ 125–150w: *Science* / *Cell* / *Nat. Sisters/Methods/Comms*) | Purpose |
|---|---|---|---|---|
| 1 | **Broad field context** | 1–2 sents | Merge Moves 1+2 into **1–2 sents total** | Accessible across biology & computation |
| 2 | **Specific domain background** | 1–2 sents | *(merged above)* | Narrows to biological system / regime |
| 3 | **Knowledge gap / bottleneck** | 1 sent | 1 sent | Sharp `"However, ..."` naming missing mechanism or failure mode |
| 4 | **Core contribution / finding** | 1 sent | 1 sent | Explicit active marker (`"Here we show..."`, `"Here we develop..."`) stating what was done AND found |
| 5 | **Key supporting evidence & contrast** | 2–3 sents | 1–2 sents | Summarizes the 2–3 decisive finalized Wave 1A Results vs. prior belief or SOTA |
| 6 | **Mechanistic / practical implication** | 1–2 sents | 1 sent | States what changes conceptually or practically |
| 7 | **Broader outlook** | 0–2 sents (optional) | **Omit** | Grounded macro horizon (zero hype) |

- **Anti-bloat check:** Cut `"In this study, we..."` / `"This paper presents..."`. Keep Moves 1–2 under 40% of total words so Moves 4–6 get >50% of the budget.

## 3. Unheaded *Nature* Intro (`has_unheaded_intro: true`)
When `manifest.json` flags `has_unheaded_intro: true` (`01_abstract.md` holds ¶1 Summary Paragraph followed immediately by ¶2–¶4 unheaded Introduction):
- **Preserve the multi-paragraph layout** (never delete ¶2–¶4 as Abstract bloat).
- Apply **this rubric to ¶1** and **`sections/introduction.md` to ¶2..N**.

## 4. Computational Biology Specifics & Transfers
- Distinguish in silico discovery from external/wet-lab validation cleanly.
- **Pre-Trim Conservation (`scidedense_rules.md` §4):** Keep headline scale and primary effect sizes; never drop an Abstract-unique number in Wave 1B unless already verified in Results/Tables/Methods/Supplement or approved as a Phase 1 `move` (`-> intro` / `results_XX` / `methods_XX` / `supp_XX`).
- **Acronym austerity:** Include an acronym in the Abstract ONLY if universal (`DNA`, `RNA`, `CRISPR`, `AI`) OR reused ≥ 2 times inside the Abstract. Before removing a single-use acronym, verify Main Text still expands it on first use.
- **Pull IN (Wave 1B):** Newly promoted Wave 1A Core Headline Results needed for Abstract–Results alignment.
