#!/usr/bin/env python3
"""
Deterministic Layer-A integrity & pre-flight readiness checker for `paper-polish`
(and whole-manuscript integrity verification in `paper-architect`).

Two modes:
  1. Pre-flight mode (`--preflight --new draft.md [--supp ...] [--refs ...]`):
     Measures prose hygiene & density (mean sentence length, >60w sentences,
     parentheticals/sentence, stacked P-values, em-dashes, AI tells, mixed
     UK/US spelling, citation/cross-ref/acronym health), recommends FULL vs
     SURGICAL vs SKIP scopes for Pass 1 (`sciwrite`) and Pass 2 (`humanizer`),
     and emits a `/paper-architect` advisory when structural/density overload
     is detected.
  2. Post-polish audit mode (`--old <baseline> --new draft.md [--supp ...] [--refs ...]`):
     Audits citations, singular & plural Fig/Supp cross-references, markup
     balance (backticks, parens, brackets, bold `**`, italic `*`, display `$$`),
     and advisory prose checks (acronyms, citation order, em-dashes, >60w
     sentences, UK/US spelling, AI tells). Hard BLOCKERs (exit 1) cover strictly
     new mechanical regressions; NLP/prose heuristics report as advisory WARNINGs.

Usage:
  python3 check_integrity.py --preflight --new draft.md --supp SUPPLEMENTARY.md --refs REFERENCES.md
  python3 check_integrity.py --old git:HEAD:draft.md --new draft.md --supp SUPPLEMENTARY.md --refs REFERENCES.md
"""
from __future__ import annotations

import argparse
from bisect import bisect_right
from collections import Counter
import difflib
import json
import os
import re
import subprocess
import sys
from pathlib import Path

CODE_FENCE_RE = re.compile(
    r"^ {0,3}(`{3,})[^`\n]*\r?\n.*?(?:^ {0,3}\1`*[ \t]*\r?$|\Z)|^ {0,3}(~{3,})[^\n]*\r?\n.*?(?:^ {0,3}\2~*[ \t]*\r?$|\Z)",
    re.DOTALL | re.MULTILINE,
)
MD_IMAGE_RE = re.compile(r"!\[[^\[\]\n]*\]\((?:[^()\n]|\([^()\n]*\))*\)")
MD_LINK_RE = re.compile(r"\[[^\[\]\n]+\]\((?:[^()\n]|\([^()\n]*\))*\)")
MD_LINK_TEXT_RE = re.compile(r"\[([^\[\]\n]+)\]\((?:[^()\n]|\([^()\n]*\))*\)")
MD_REF_LINK_RE = re.compile(r"\[[\d \t,\-–]*[^\d\s,\-–\[\]\n][^\[\]\n]*\]\[\s*(\d+)\s*\]")
MD_REF_DEF_RE = re.compile(
    r"(?m)^[ \t]*\[(\d+)\]:[ \t]*(?:<[^>\n]+>|(?:https?://|mailto:|/|#|\./|\.\./)\S+|\S+\.[A-Za-z]{2,}\S*)(?:[ \t]+(?:\"[^\"\n]*\"|'[^'\n]*'|\([^)\n]*\)))?[ \t]*\r?$"
)
BARE_URL_RE = re.compile(r"""https?://[^\s<>)\]"']+""")
YAML_FRONTMATTER_RE = re.compile(r"\A\ufeff?---[ \t]*\r?\n.*?\r?\n(?:---|\.\.\.)[ \t]*(?:\r?\n|\Z)", re.DOTALL)
_HR_RE = re.compile(r"^(?:-{3,}|\*{3,}|_{3,})$")
TEMPLATE_TOKEN_RE = re.compile(r"\{\{[^{}\n]+\}\}")
_STRUCTURAL_TEMPLATE_TOKEN_RE = re.compile(
    r"^\{\{\s*(?:compfig|fig|figure|table|include|partial|section)\s*:|\{\{\s*[a-z0-9_]+_body\s*\}\}$",
    re.IGNORECASE,
)

# Universal biological/statistical/computational abbreviations exempt from one-off acronym bloat warnings
UNIVERSAL_COMPBIO_ACRONYMS = frozenset({
    "DNA", "RNA", "mRNA", "tRNA", "rRNA", "cDNA", "dsDNA", "ssDNA", "PCR", "qPCR",
    "HMM", "GPU", "CPU", "RAM", "AUC", "AUROC", "AUPRC", "CI", "IQR", "SD", "SEM",
    "FDR", "BH", "OR", "RR", "HR", "ML", "AI", "LLM", "NLP", "API", "CLI", "CSV",
    "TSV", "JSON", "PDF", "DOI", "URL", "NCBI", "GTDB", "PDB", "ORF", "SNP", "SNV",
    "GWAS", "CRISPR", "MAG", "SAG", "RBP", "PLM", "HGT", "GC", "WT", "KO", "KD",
    "QC", "QA", "OOD", "ECE", "PPV", "NPV", "TPR", "FPR", "FNR", "TNR", "RMSD",
    "TM", "ESM", "MSA", "BLAST", "UMAP", "PCA", "MDS", "FE", "OLS", "GLM", "GLMM",
    "LMM", "MCMC", "EM", "SGD", "CNN", "RNN", "GNN", "MLP", "VAE", "GAN", "RL",
    "3D", "2D", "UV", "US", "UK", "EU", "USA", "RM", "CARD", "VFDB", "CheckV",
})

# Numeric citation groups like [1], [1,2], [3–5], [1, 3-5, 12] (not followed by '(' for md links)
CITE_GROUP_RE = re.compile(r"\[(\s*\d+(?:\s*[,–\-]\s*\d+)*\s*)\](?!\()")

# Cross-references (singular & plural, incl. Extended Data, S-prefixed labels, subpanel lists, Oxford commas).
# `_XCOMMA_FOLLOW` and the strict allowlist `_XAND_FOLLOW` / `_XAND_PUNCT_ONLY` prevent coordinate clauses
# (`Tables 1–2, and 3 negative controls`, `Figs. 1–2, and 5/12 samples`, `Tables 1–2, 5–10%`) from chaining.
_XWS = r"(?:[ \t]+|[ \t]*\r?\n(?![ \t]*(?:\r?\n|#))[ \t]*)"
_XWS_OPT = r"(?:[ \t]*|[ \t]*\r?\n(?![ \t]*(?:\r?\n|#))[ \t]*)"
_SUBPANEL_SEP = (
    r"(?:[–\-][A-Za-z]|(?:,\s*and\s+|\s+and\s+|,\s*)[b-zB-Z]"
    r"(?![A-Za-z0-9_^⁻⁺⁰¹²³⁴⁵⁶⁷⁸⁹₀₁₂₃₄₅₆₇₈₉\*]|</?(?:sup|sub)\b|\s*[=<>≤≥≈~]))"
)
_XID_PANEL = rf"S?\d+[A-Za-z](?:{_SUBPANEL_SEP}+)?(?![0-9A-Za-z%×]|_{{1,3}}[A-Za-z0-9]|\.\d|,\d{{3}}(?!\d)|/\d|-(?!S\d)[A-Za-z])"
_XITEM_PANEL = rf"{_XID_PANEL}(?:[ \t]*[–\-][ \t]*{_XID_PANEL}|(?![ \t]*[–\-][ \t]*(?:S?\d|[−\-+]?(?:\d|\.\d))))"
_XID_PANEL_UNAMBIG = (
    rf"(?:S\d+[A-Za-z]|\d+[a-fA-FijlnopqrtuvwyzIJNOQRTUWYZ])"
    rf"(?:{_SUBPANEL_SEP}+)?(?![0-9A-Za-z%×]|_{{1,3}}[A-Za-z0-9]|\.\d|,\d{{3}}(?!\d)|/\d|-(?!S\d)[A-Za-z])"
)
_XITEM_PANEL_UNAMBIG = rf"{_XID_PANEL_UNAMBIG}(?:[ \t]*[–\-][ \t]*{_XID_PANEL}|(?![ \t]*[–\-][ \t]*(?:S?\d|[−\-+]?(?:\d|\.\d))))"
_XID = (
    rf"S?\d+(?:[A-Za-z](?:{_SUBPANEL_SEP}+)?(?![0-9A-Za-z%×]|_{{1,3}}[A-Za-z0-9]|\.\d|,\d{{3}}(?!\d)|/\d|-(?!S\d)[A-Za-z])"
    r"|(?![0-9A-Za-z%×]|_{1,3}[A-Za-z0-9]|\.\d|,\d{3}(?!\d)|/\d|-(?!S\d)[A-Za-z]))"
)
_XITEM = rf"{_XID}(?:[ \t]*[–\-][ \t]*{_XID}|(?![ \t]*[–\-][ \t]*(?:S?\d|[−\-+]?(?:\d|\.\d))))"
_XID_UNAMBIG = (
    rf"(?:S\d+(?:[A-Za-z](?:{_SUBPANEL_SEP}+)?)?|\d+[a-fA-FijlnopqrtuvwyzIJNOQRTUWYZ](?:{_SUBPANEL_SEP}+)?)"
    r"(?![0-9A-Za-z%×]|_{1,3}[A-Za-z0-9]|\.\d|,\d{3}(?!\d)|/\d|-(?!S\d)[A-Za-z])"
)
_XITEM_UNAMBIG = rf"{_XID_UNAMBIG}(?:[ \t]*[–\-][ \t]*{_XID}|(?![ \t]*[–\-][ \t]*(?:S?\d|[−\-+]?(?:\d|\.\d))))"
_XCOMMA_FOLLOW = (
    r"(?=[ \t]*(?:[,.;:\)\]\[\*_—–\"”'’?!]|$"
    r"|\r?\n(?=[ \t]*(?:\r?\n|$|[,.;:\)\]\[\*_—–\"”'’?!]|\band\b|\bor\b))"
    r"|\((?![\d±−\-+]|n\s*=)"
    r"|\band\b|\bor\b"
    r"|\bfor\b(?=\s+(?:details|comparison|summary|overview|full|extended|additional|complete|all)\b)"
    r"|\bin\b(?=\s+(?:the\s+(?:Supplement|Supplementary|Appendix|Methods|main)|Supplement|Methods)\b)))"
)
_XAND_VERBS = (
    r"show|shows|showed|shown|confirm|confirms|confirmed|reveal|reveals|revealed"
    r"|demonstrate|demonstrates|demonstrated|indicate|indicates|indicated|suggest|suggests|suggested"
    r"|illustrate|illustrates|illustrated|summarize|summarizes|summarized|summarise|summarises|summarised"
    r"|compare|compares|compared|provide|provides|provided|present|presents|presented"
    r"|contain|contains|contained|include|includes|included|capture|captures|captured"
    r"|depict|depicts|depicted|quantify|quantifies|quantified|establish|establishes|established"
    r"|validate|validates|validated|verify|verifies|verified|explain|explains|explained"
    r"|describe|describes|described|reproduce|reproduces|reproduced|corroborate|corroborates|corroborated"
    r"|refute|refutes|refuted|falsify|falsifies|falsified|evaluate|evaluates|evaluated"
    r"|assess|assesses|assessed|examine|examines|examined|explore|explores|explored"
    r"|identify|identifies|identified|detect|detects|detected|separate|separates|separated"
    r"|distinguish|distinguishes|distinguished|resolve|resolves|resolved|reconcile|reconciles|reconciled"
    r"|connect|connects|connected|remain|remains|remained|hold|holds|held|persist|persists|persisted"
    r"|differ|differs|differed|vary|varies|varied|exceed|exceeds|exceeded|outperform|outperforms|outperformed"
    r"|require|requires|required|allow|allows|allowed|enable|enables|enabled|produce|produces|produced"
    r"|generate|generates|generated|represent|represents|represented|reflect|reflects|reflected"
    r"|imply|implies|implied|prove|proves|proved|report|reports|reported|list|lists|listed"
    r"|track|tracks|tracked|span|spans|spanned|support|supports|supported|match|matches|matched"
    r"|plot|plots|plotted|map|maps|mapped|rank|ranks|ranked|test|tests|tested|tabulate|tabulates|tabulated"
    r"|document|documents|documented|highlight|highlights|highlighted|uncover|uncovers|uncovered"
    r"|clarify|clarifies|clarified|display|displays|displayed|motivate|motivates|motivated"
    r"|yield|yields|yielded|give|gives|gave|detail|detailed|outline|outlines|outlined"
    r"|compile|compiles|compiled|catalog|catalogs|catalogue|catalogues|aggregate|aggregates"
    r"|use|used|employ|employs|employed|measure|measured|estimate|estimated|compute|computes|computed"
    r"|calculate|calculates|calculated|combine|combines|combined|integrate|integrates|integrated"
    r"|stratify|stratifies|stratified|apply|applies|applied|align|aligns|aligned|agree|agrees|agreed"
    r"|diverge|diverges|diverged|converge|converges|converged|cover|covered|feature|featured"
    r"|restrict|restricts|restricted|reinforce|reinforces|reinforced|underscore|underscores|underscored"
    r"|characterize|characterizes|characterized|characterise|characterises|characterised"
    r"|benchmark|benchmarks|benchmarked|profile|profiles|profiled|contrast|contrasts|contrasted"
    r"|dissect|dissects|dissected|partition|partitions|partitioned|classify|classifies|classified"
    r"|correlate|correlates|correlated|offer|offers|offered"
    r"|extend|extends|complement|complements|address|addresses|exclude|excludes|omit|omits"
    r"|follow|follows|precede|precedes|underlie|underlies|correspond|corresponds|relate|relates"
    r"|reduce|reduces|improve|improves|strengthen|strengthens|weaken|weakens|depend|depends|rely|relies"
    r"|become|becomes|appear|appears|seem|seems|tend|tends|fail|fails|lack|lacks|avoid|avoids"
    r"|prevent|prevents|constrain|constrains|define|defines|determine|determines|govern|governs"
    r"|mediate|mediates|predict|predicts|recover|recovers|retain|retains|preserve|preserves"
    r"|maintain|maintains|achieve|achieves"
)
_XAND_PARTICIPLES = (
    r"showing|confirming|revealing|demonstrating|indicating|suggesting|illustrating|summarizing|summarising"
    r"|comparing|providing|presenting|containing|including|capturing|depicting|quantifying|listing|reporting"
    r"|describing|spanning|covering|stratifying|detailing|highlighting|plotting|mapping|ranking|testing"
    r"|tabulating|documenting|combining|integrating|separating|distinguishing|evaluating|assessing|examining"
    r"|exploring|supporting|matching|linking|outlining|using|regarding|concerning"
)
_XAND_OBJ_DET = r"(?:the|a|an|this|these|that|those|our|its|their|each|all|both|how|whether|why|what|when|where)\b"
_XAND_TRANS_VERB = (
    r"(?!(?:of|out|in|for|per|by|at|on|to|with|from|mg|ng|ug|pg|kg|ml|ul|dl|mm|nm|um|cm|km|hz|ms|min|hr|bp|kb|mb|gb|aa|nt|pp"
    r"|thousand|million|billion|mice|rats|taxa|loci|foci|bacteria|fungi|archaea|criteria|phenomena|spectra|data|people|children|women|men|percent)\b)"
    rf"(?:[a-z]{{3,}}(?<!s)|details|covers|features|measures|estimates|uses)(?=\s+{_XAND_OBJ_DET})"
)
_XAND_LY_ADV = (
    rf"[a-z]{{3,}}ly(?=\s+(?:{_XAND_VERBS}|is|are|was|were|have|has|had|do|does|did|can|could|may|might|will|would|should|must|not|only)\b)"
)
_XAND_FOLLOW_WORD = (
    rf"(?:{_XAND_VERBS}|{_XAND_PARTICIPLES}"
    r"|and|or|is|are|was|were|have|has|had|do|does|did|can|could|may|might|will|would|should|must"
    r"|that|which|where|when|while|whereas|each|not|only|respectively|separately|jointly|together|alone|also|still|further|specifically|collectively"
    r"|across|below|above|before|after|via|as|both|versus|vs|throughout|beyond|without"
    r"|in(?=\s+(?:the\s+(?:Supplement|Supplementary|Appendix|Methods|main|text|paper|manuscript|study)|Supplement|Supplementary|Appendix|Methods)\b)"
    r"|for(?=\s+(?:details|comparison|summary|overview|full|extended|additional|complete|all|each|both|the)\b)"
    r"|of(?=\s+(?:our|this|these|the\s+(?:study|paper|manuscript|text|article|work|supplement|supplementary|appendix|main|present|current))\b)"
    r"|from(?=\s+(?:our|this|the)\b))\b"
)
_XAND_UNIT_GUARDED_VERB = (
    rf"(?<!\d[kMBghdmsLVKxX])(?:[ \t]+|[ \t]*\r?\n[ \t]*)(?:{_XAND_TRANS_VERB}|{_XAND_LY_ADV})\b"
)
_XAND_UNIT_GUARDED_PREP = (
    r"(?<!\d[kMBghdmsLVKxX])[ \t]+(?:with|by|at|on|under|within|between|among|to|during)\b"
)
_XAND_TITLE_WORD = (
    r"(?<!\d[kMBghdmsLVKxX])[ \t]+(?:Overview|Summary|Comparison|Analysis|Details|Legends?|Captions?|Results|Methods|Data|Notes?|Tables?|Figs?\.?|Figures?|Supplementary|Extended)\b"
)
_XAND_PUNCT = r"(?:[,.;:\)\]\[\*_—–\"”'’?!]|$|\((?!\d+(?:\.\d+)?%\)))"
_XAND_PUNCT_STRICT = r"(?:[,.;:\)\]\[\*_—–\"”'’?!]|$|\((?![\d±−\-+]|n\s*=))"
_XAND_FOLLOW = (
    rf"(?=[ \t]*{_XAND_PUNCT}"
    rf"|[ \t]*\r?\n(?=[ \t]*(?:\r?\n|$|{_XAND_PUNCT}|{_XAND_FOLLOW_WORD}))"
    rf"|[ \t]+{_XAND_FOLLOW_WORD}"
    rf"|{_XAND_UNIT_GUARDED_VERB}"
    rf"|{_XAND_UNIT_GUARDED_PREP}"
    rf"|{_XAND_TITLE_WORD})"
)
_XAND_PUNCT_ONLY = (
    rf"(?=[ \t]*{_XAND_PUNCT_STRICT}"
    rf"|[ \t]*\r?\n(?=[ \t]*(?:\r?\n|$|{_XAND_PUNCT_STRICT})))"
)
_XPLURAL_TAIL = (
    rf"(?:(?:{_XWS_OPT},{_XWS_OPT}{_XITEM}{_XCOMMA_FOLLOW})+"
    rf"(?:{_XWS_OPT}(?:,{_XWS_OPT}and\b|\band\b){_XWS}(?:{_XITEM_UNAMBIG}|{_XITEM}{_XAND_FOLLOW}))?"
    rf"|{_XWS_OPT}\band\b{_XWS}(?:{_XITEM_UNAMBIG}|{_XITEM}{_XAND_FOLLOW})"
    rf"|{_XWS_OPT},{_XWS_OPT}and\b{_XWS}(?:{_XITEM_UNAMBIG}|{_XITEM}{_XAND_PUNCT_ONLY}))?"
)
_XSINGULAR_FIG_TAIL = (
    rf"(?:(?:{_XWS_OPT},{_XWS_OPT}{_XITEM_PANEL}{_XCOMMA_FOLLOW})+"
    rf"(?:{_XWS_OPT}(?:,{_XWS_OPT}and\b|\band\b){_XWS}(?:{_XITEM_PANEL_UNAMBIG}|{_XITEM_PANEL}{_XAND_FOLLOW}))?"
    rf"|{_XWS_OPT}\band\b{_XWS}(?:{_XITEM_PANEL_UNAMBIG}|{_XITEM_PANEL}{_XAND_FOLLOW})"
    rf"|{_XWS_OPT},{_XWS_OPT}and\b{_XWS}(?:{_XITEM_PANEL_UNAMBIG}|{_XITEM_PANEL}{_XAND_PUNCT_ONLY}))?"
)
_XREF_LEAD = r"(?<![A-Za-z0-9])(?<![A-Za-z0-9]_)(?<![A-Za-z0-9]__)(?<![A-Za-z0-9]___)"
XREF_PLURAL_RE = re.compile(
    rf"{_XREF_LEAD}("
    rf"Extended{_XWS}Data{_XWS}(?:Figs\.?|Figures|Tables)"
    rf"|(?:Supplementary|Supporting){_XWS}(?:Figs\.?|Figures|Tables|Notes)"
    rf"|Supp\.?{_XWS_OPT}(?:Figs\.?|Figures|Tables|Notes)"
    r"|Figs\.?|Figures|Tables|Notes(?=[ \t]+S\d)"
    rf"){_XWS_OPT}"
    rf"({_XITEM}{_XPLURAL_TAIL})"
)
XREF_SINGULAR_RE = re.compile(
    rf"{_XREF_LEAD}(?:"
    r"("
    rf"Extended{_XWS}Data{_XWS}(?:Fig\.?|Figure)"
    rf"|(?:Supplementary|Supporting){_XWS}(?:Fig\.?|Figure)"
    rf"|Supp\.?{_XWS_OPT}(?:Fig\.?|Figure)"
    r"|Fig\.?|Figure"
    rf"){_XWS_OPT}"
    rf"({_XITEM}{_XSINGULAR_FIG_TAIL})"
    r"|("
    rf"Extended{_XWS}Data{_XWS}Table"
    rf"|(?:Supplementary|Supporting){_XWS}(?:Table|Note)"
    rf"|Supp\.?{_XWS_OPT}(?:Table|Note)"
    r"|Table|Note(?=[ \t]+S\d)"
    rf"){_XWS_OPT}"
    rf"({_XITEM})"
    r")"
)

# Advisory parenthetical acronym detector (`(AUC)`, `(RNA-seq)`, `(FDR: 5%)`, `[O/E]`)
# Require explicit operator (`=`, `≤`, `≥`, `<`, `>`, `~`, `±`, `*`, `:`) or closing delim after `ACR`;
# disallow bare space + digits so database accessions like `(PHROG 37889)` never register as definitions.
ACR_DEF_RE = re.compile(
    r"[\(\[]([A-Za-z][A-Za-z0-9\-/]{1,12})(?=[\)\];,]|:(?!\d)|\s+(?:[≤≥=<>~±\*]|versus\b|vs\b))"
)

PVAL_RE = re.compile(
    r"(?:\*[Pp]\*|(?<![A-Za-z0-9])_[Pp]_|<(?:i|em)>[Pp]</(?:i|em)>|\*[Pp](?=<sub>)|(?<![A-Za-z0-9])_[Pp](?=<sub>)|(?<![</])\b[Pp])"
    r"(?:_(?:\{(?:[^{}\n]|\{[^{}\n]*\})+\}|[A-Za-z0-9\-]+)|<sub>[^<\n]+</sub>)?[\*_\$]?\s*"
    r"(?:[=>≤≥]|<(?![A-Za-z/])|\\(?:le|leq|ge|geq)\b)",
    re.IGNORECASE,
)

_POST_METHODS_NON_NARRATIVE_BODY = (
    r"(?:main\s+)?figure\s+legends?\b"
    r"|(?:main\s+)?tables?$"
    r"|extended\s+data\b"
    r"|supporting\s+information\b"
    r"|supplementary\s+(?:information|materials?)\b"
    r"|additional\s+information\b"
    r"|peer\s+review\s+information\b"
    r"|publisher['’]?s?\s+note\b"
    r"|reprints\s+and\s+permissions\b"
    r"|open\s+access\b"
    r"|materials\s+and\s+correspondence\b"
    r"|correspondence(?:\s+(?:and\s+(?:requests|materials)|to|information))?$"
    r"|references\b|bibliography\b"
    r"|acknowledg(?:e?ments?)?\b"
    r"|author\s+contributions?\b"
    r"|competing\s+(?:financial\s+)?interests?\b"
    r"|conflicts?\s+of\s+interests?\b"
    r"|declaration\s+of\s+(?:competing\s+)?interests?\b"
    r"|availability\s+of\s+(?:data|code|materials)\b"
    r"|(?:data|code|software|materials|resource)(?:(?:,\s*and\s+|,\s*|\s+and\s+)(?:data|code|software|materials|resource))*\s+availability\b"
    r"|reporting\s+summary\b"
    r"|funding\b"
    r"|(?:inclusion\s+and\s+)?ethics(?:\s+(?:statement|declarations?))?\b"
    r"|use\s+of\s+(?:large\s+language\s+models?|llms?|generative\s+ai|ai|artificial\s+intelligence)\b"
    r"|(?:generative\s+ai|ai(?:/llm)?|llm)\s+(?:disclosure|statement|use|usage|assistance|declaration)\b"
    r"|declaration\s+of\s+generative\s+ai\b"
)
_POST_METHODS_NON_NARRATIVE_RE = re.compile(
    rf"^(?:\d+(?:\.\d+)*\.?\s+)?(?:{_POST_METHODS_NON_NARRATIVE_BODY})",
    re.IGNORECASE,
)
NON_BODY_HEADING_RE = re.compile(
    r"^(?:\d+(?:\.\d+)*\.?\s+)?"
    r"(?:"
    r"(?:online\s+|star\s*[★*]?\s*|materials\s+and\s+|experimental\s+)?methods\b"
    rf"|{_POST_METHODS_NON_NARRATIVE_BODY}"
    r")",
    re.IGNORECASE,
)
REFERENCES_HEADING_RE = re.compile(r"^(?:\d+(?:\.\d+)*\.?\s+)?(?:references|bibliography)\b", re.IGNORECASE)

# UK vs US spelling families (grouped by stem so cross-inflection mixes like `tumour` + `tumors` are caught)
UK_US_FAMILIES: list[tuple[tuple[str, ...], tuple[str, ...]]] = [
    (("defence", "defences", "defenceome", "defenceomes"), ("defense", "defenses", "defenseome", "defenseomes")),
    (("analyse", "analysed", "analysing"), ("analyze", "analyzed", "analyzing")),
    (("catalogue", "catalogues"), ("catalog", "catalogs")),
    (("favour", "favoured", "favouring"), ("favor", "favored", "favoring")),
    (("behaviour", "behaviours"), ("behavior", "behaviors")),
    (("modelling", "modelled", "remodelling", "remodelled"), ("modeling", "modeled", "remodeling", "remodeled")),
    (("labelled", "unlabelled", "labelling"), ("labeled", "unlabeled", "labeling")),
    (("centre", "centred", "centring"), ("center", "centered", "centering")),
    (("colour", "colours"), ("color", "colors")),
    (("tumour", "tumours"), ("tumor", "tumors")),
    (("visualise", "visualised"), ("visualize", "visualized")),
    (("summarise", "summarised"), ("summarize", "summarized")),
    (("characterise", "characterised"), ("characterize", "characterized")),
    (("organise", "organised"), ("organize", "organized")),
    (("optimise", "optimised"), ("optimize", "optimized")),
    (("prioritise", "prioritised"), ("prioritize", "prioritized")),
    (("normalise", "normalised", "normalisation"), ("normalize", "normalized", "normalization")),
    (("generalise", "generalised", "generalisation"), ("generalize", "generalized", "generalization")),
    (("specialise", "specialised"), ("specialize", "specialized")),
    (("homologue", "homologues"), ("homolog", "homologs")),
    (("orthologue", "orthologues"), ("ortholog", "orthologs")),
    (("neighbour", "neighbours", "neighbouring"), ("neighbor", "neighbors", "neighboring")),
    (("artefact", "artefacts"), ("artifact", "artifacts")),
    (("titre", "titres"), ("titer", "titers")),
    (("fibre", "fibres"), ("fiber", "fibers")),
    (("harbour", "harbours", "harboured", "harbouring"), ("harbor", "harbors", "harbored", "harboring")),
    (("grey",), ("gray",)),
    (("catalyse", "catalysed", "catalysing"), ("catalyze", "catalyzed", "catalyzing")),
    (("localise", "localised"), ("localize", "localized")),
    (("recognise", "recognised"), ("recognize", "recognized")),
    (("minimise", "minimised"), ("minimize", "minimized")),
    (("maximise", "maximised"), ("maximize", "maximized")),
    (("stabilise", "stabilised"), ("stabilize", "stabilized")),
    (("standardise", "standardised"), ("standardize", "standardized")),
]

# High-signal AI tells worth flagging for inspection
AI_TELL_PATTERNS = [
    ("staged_opener", re.compile(r"\b(Strikingly|Remarkably|Importantly|Crucially|Notably|Fascinatingly|Intriguingly)\b,")),
    ("not_x_but_y", re.compile(r"\bnot\s+(?:just|only|merely)\b[^.?!]{1,120}\bbut\b", re.IGNORECASE)),
    ("neither_nor_but", re.compile(r"\bneither\b[^.?!]{1,100}\bnor\b[^.?!]{1,100}\bbut\b", re.IGNORECASE)),
    ("stock_ai_word", re.compile(r"\b(underscores?|showcases?|testament to|tapestry|delves?|pivotal|paramount|operates as|serves as)\b", re.IGNORECASE)),
    ("ai_filler", re.compile(r"\b(highlights? the importance of|sheds? light on|paves? the way|it is worth noting|plays? a (?:crucial|pivotal|key) role)\b", re.IGNORECASE)),
    ("saying_deep", re.compile(r"\b(at its core|the real question is|what really matters|in reality,)\b", re.IGNORECASE)),
]


def load_text(spec: str) -> str:
    if spec == "/dev/null" or spec.lower() == os.devnull.lower():
        return ""
    if spec.startswith("git:"):
        rest = spec[4:]
        if ":" not in rest:
            raise ValueError(f"Invalid git spec {spec!r}; expected git:<rev>:<path>")
        rev, path = rest.split(":", 1)
        if not rev or rev.startswith("-"):
            raise ValueError(f"Invalid git revision {rev!r} in {spec!r}")
        try:
            txt = subprocess.check_output(
                ["git", "show", f"{rev}:{path}"],
                text=True,
                encoding="utf-8",
                errors="replace",
                stderr=subprocess.DEVNULL,
            )
        except subprocess.CalledProcessError:
            if not path.startswith("./") and not path.startswith("/"):
                txt = subprocess.check_output(
                    ["git", "show", f"{rev}:./{path}"],
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                )
            else:
                raise
    else:
        txt = Path(spec).read_text(encoding="utf-8")
    return txt[1:] if txt.startswith("\ufeff") else txt


def _find_html_comment_spans_outside_code(text: str) -> list[tuple[int, int]]:
    """Return `(start, end)` spans of `<!-- ... -->` outside CommonMark inline code (caller masks code fences first).

    Scans strictly left-to-right so neither inline code containing `` `<!--` `` nor unmatched
    backticks inside an HTML comment (`<!-- note `foo -->`) can corrupt comment boundaries.
    """
    if "<!--" not in text:
        return []
    spans: list[tuple[int, int]] = []
    n = len(text)
    nxt = text.find("<!--")
    i = text.rfind("\n", 0, nxt) + 1
    line_end = text.find("\n", i)
    if line_end == -1:
        line_end = n
    no_close_lens: set[int] = set()

    while i < n:
        if i >= line_end:
            nxt = text.find("<!--", i)
            if nxt == -1:
                break
            i = text.rfind("\n", 0, nxt) + 1
            line_end = text.find("\n", i)
            if line_end == -1:
                line_end = n
            no_close_lens.clear()
            continue

        if text.startswith("<!--", i):
            end = text.find("-->", i + 4)
            if end == -1:
                break
            spans.append((i, end + 3))
            i = end + 3
            if i >= line_end:
                line_end = text.find("\n", i)
                if line_end == -1:
                    line_end = n
                no_close_lens.clear()
            if text.find("<!--", i, line_end) == -1:
                nxt = text.find("<!--", line_end)
                if nxt == -1:
                    break
                i = text.rfind("\n", 0, nxt) + 1
                line_end = text.find("\n", i)
                if line_end == -1:
                    line_end = n
                no_close_lens.clear()
            continue

        if text[i] == "`":
            bs = 0
            b = i - 1
            while b >= 0 and text[b] == "\\":
                bs += 1
                b -= 1
            escaped = (bs % 2 == 1)
            j = i
            while j < line_end and text[j] == "`":
                j += 1
            rlen = j - i
            if escaped and rlen == 1:
                i = j
                continue
            eff_rlen = (rlen - 1) if escaped else rlen
            if eff_rlen not in no_close_lens:
                k = j
                closed = -1
                while k < line_end:
                    if text[k] == "`":
                        k2 = k
                        while k2 < line_end and text[k2] == "`":
                            k2 += 1
                        if (k2 - k) == eff_rlen:
                            closed = k2
                            break
                        k = k2
                    else:
                        k += 1
                if closed != -1:
                    i = closed
                    continue
                no_close_lens.add(eff_rlen)
            i = j
            continue

        i += 1
    return spans


def strip_yaml_frontmatter(text: str) -> str:
    """Replace leading YAML frontmatter and HTML comments (outside code fences/inline code) with matching newlines so 1-based line numbers stay exact."""
    t = text[1:] if text.startswith("\ufeff") else text
    t = YAML_FRONTMATTER_RE.sub(lambda m: "\n" * m.group(0).count("\n"), t, count=1)
    if "<!--" not in t:
        return t
    scan = CODE_FENCE_RE.sub(lambda m: "".join("\n" if c == "\n" else " " for c in m.group(0)), t)
    spans = _find_html_comment_spans_outside_code(scan)
    if not spans:
        return t
    parts: list[str] = []
    last = 0
    for st, en in spans:
        parts.append(t[last:st])
        parts.append("\n" * t[st:en].count("\n"))
        last = en
    parts.append(t[last:])
    return "".join(parts)


def strip_non_prose(text: str) -> str:
    t = strip_yaml_frontmatter(text)
    t = CODE_FENCE_RE.sub(lambda m: "\n" * m.group(0).count("\n"), t)
    t = MD_LINK_TEXT_RE.sub(r"\1", t)
    return t


def _clean_heading_text(raw: str) -> str:
    return re.sub(r"[*_`]+", "", re.sub(r"[ \t]+#+[ \t]*$", "", raw)).strip()


def _fence_toggle(s: str, fence_char: str | None) -> tuple[bool, str | None]:
    """Track CommonMark ``` and ~~~ code fences (up to 3 leading spaces, trailing whitespace tolerated); returns (is_fence_line, new_fence_char)."""
    raw_no_eol = s.rstrip("\r\n")
    if raw_no_eol.startswith("\t") or (len(raw_no_eol) - len(raw_no_eol.lstrip(" "))) > 3:
        return (False, fence_char)
    st = raw_no_eol.strip()
    if fence_char is None:
        if st.startswith("```"):
            rest = st.lstrip("`")
            if "`" in rest:
                return (False, None)
            return (True, st[:len(st) - len(rest)])
        if st.startswith("~~~"):
            rest = st.lstrip("~")
            if "~~~" in rest:
                return (True, None)
            return (True, st[:len(st) - len(rest)])
        return (False, None)
    ch = fence_char[0]
    if st.startswith(fence_char) and not st.lstrip(ch):
        return (True, None)
    return (False, fence_char)


_POST_METHODS_EXACT_BODY = _POST_METHODS_NON_NARRATIVE_BODY.replace(r"\b", "")
_EXACT_NON_BODY_SECTION_RE = re.compile(
    r"^(?:\d+(?:\.\d+)*\.?\s+)?"
    r"(?:"
    r"(?:online\s+|star\s*[★*]?\s*|materials\s+and\s+|experimental\s+)?methods"
    r"|(?:main\s+|extended\s+data\s+|supplementary\s+|supporting\s+)?(?:figure\s+legends?|figures?|tables?)"
    r"|supplementary\s+(?:methods?|notes?|tables?|figures?)"
    rf"|{_POST_METHODS_EXACT_BODY}"
    r")$",
    re.IGNORECASE,
)


_DISPLAY_HEADING_RE = re.compile(
    r"^(?:Extended\s+Data\s+|ED\s+|Supplementary\s+|Supporting\s+|Supp\.?\s*)?(?:Table|Fig\.?|Figure)\s+S?\d+\b",
    re.IGNORECASE,
)


def _update_skip_level(ln: str, skip_level: int | None, skip_heading_re: re.Pattern[str]) -> tuple[bool, int | None]:
    """Check if `ln` is an H1–H3 heading and update non-body `skip_level`; returns (is_h1_to_h3, new_skip_level)."""
    m = re.match(r"^[ \t]{0,3}(#{1,3})\s+(.+?)\s*$", ln)
    if not m:
        return False, skip_level
    lvl = len(m.group(1))
    sec = _clean_heading_text(m.group(2))
    if skip_level is not None and lvl > skip_level:
        return True, skip_level
    matched_non_body = False
    if lvl == 2 and skip_heading_re.match(sec):
        matched_non_body = True
    elif lvl in (2, 3) and skip_heading_re is NON_BODY_HEADING_RE and _DISPLAY_HEADING_RE.match(sec):
        matched_non_body = True
    elif lvl in (1, 3) and skip_heading_re.match(sec) and _EXACT_NON_BODY_SECTION_RE.match(sec):
        # At H1 (Pandoc/Quarto drafts) and H3 (avoiding Results/Discussion prose subsections like
        # `### Methods comparison`, `### Ethics considerations`, `### Data availability bottlenecks`),
        # skip only exact standalone section titles.
        matched_non_body = True
    elif lvl == 1 and REFERENCES_HEADING_RE.match(sec):
        matched_non_body = True
    if matched_non_body:
        return True, lvl
    if skip_level is not None and lvl <= skip_level:
        return True, None
    return True, skip_level


def _scan_references_lines(text: str, stop_after_first: bool = False) -> list[tuple[str, bool]]:
    """Classify each line of `text` as `(line, in_references_section)` respecting CommonMark code fences."""
    tagged: list[tuple[str, bool]] = []
    ref_level: int | None = None
    fence_char: str | None = None
    for ln in text.splitlines(keepends=True):
        is_fence, fence_char = _fence_toggle(ln, fence_char)
        if not is_fence and fence_char is None:
            m = re.match(r"^[ \t]{0,3}(#{1,3})\s+(.+?)\s*$", ln)
            if m:
                lvl = len(m.group(1))
                sec = _clean_heading_text(m.group(2))
                if ref_level is not None and lvl <= ref_level:
                    if stop_after_first:
                        break
                    ref_level = None
                if ref_level is None and REFERENCES_HEADING_RE.match(sec):
                    ref_level = lvl
        tagged.append((ln, ref_level is not None))
    return tagged


def strip_references_section(text: str) -> str:
    """Mask embedded References / Bibliography sections (#/##/###) with empty lines to preserve 1-based line numbers."""
    return "".join(
        ("\n" if ln.endswith("\n") else "") if in_ref else ln
        for ln, in_ref in _scan_references_lines(text, stop_after_first=False)
    )


def _extract_embedded_refs_text(text: str) -> str | None:
    """Extract an embedded `#/##/### References` / `Bibliography` section if present, else None."""
    captured = [ln for ln, in_ref in _scan_references_lines(strip_yaml_frontmatter(text), stop_after_first=True) if in_ref]
    return "".join(captured) if captured else None


LIST_ITEM_RE = re.compile(r"^\s*(?:[-*+]|\d+\.)\s+")
FENCED_DIV_OPEN_RE = re.compile(r"^:{3,}\s*(?:\{[^}]*\}|[A-Za-z][\w-]*)")
FENCED_DIV_CLOSE_RE = re.compile(r"^:{3,}\s*$")
INLINE_NON_BODY_PARA_RE = re.compile(
    r"^(?:"
    r"!\[|"
    r"\{\{\s*(?:compfig|fig|figure|table)\s*:|"
    r"\*{1,2}(?:Extended\s+Data\s+|ED\s+|Supplementary\s+|Supporting\s+|Supp\.?\s*)?(?:Figure|Fig\.?|Table)\s+S?\d+[A-Za-z]?(?:\*{1,2}\s*[.:|—–]|\s*[.:|—–])|"
    r"\*(?:Abbreviations|Note|Notes)\s*[:.]|"
    r"(?:\\?\*)?[†‡]|"
    r"(?:Abbreviations|Note|Notes|Correspondence):|"
    r"(?:\\?\*{1,2})?Correspondence:|"
    r"(?:\\?\*|[†‡])?\s*e-mail:|"
    r"[¹²³⁴⁵⁶⁷⁸⁹][A-Z]|"
    r"\*\*[A-Z][a-z]+(?:\s+(?:[A-Z]\.|[A-Za-z\-]+))+\*\*[¹²³⁴⁵⁶⁷⁸⁹]"
    r")",
    re.IGNORECASE,
)

_TABLE_FOOTNOTE_CUE_RE = re.compile(
    r"^(?:\*{1,2}|_{1,2})?(?:Abbreviations|Notes?|Footnotes?|Table\s+notes?|Legend|Source\s+Data)\s*[:.]"
    r"|\b(?:Abbreviations|Table\s+notes?)\s*:",
    re.IGNORECASE,
)


def _is_table_footnote_para(para: str) -> bool:
    """Return True if a paragraph immediately following a pipe table is an italic/Abbreviations/Note table footnote."""
    st = para.strip()
    if not st:
        return False
    if len(st) >= 3 and (
        (st.startswith("*") and not st.startswith(("**", "* ")) and st.endswith("*") and not st.endswith("**"))
        or (st.startswith("_") and not st.startswith(("__", "_ ")) and st.endswith("_") and not st.endswith("__"))
    ):
        return True
    return bool(_TABLE_FOOTNOTE_CUE_RE.search(st))


_STRUCTURAL_INLINE_SKIP_RE = re.compile(
    r"^(?:!\[|\{\{\s*(?:compfig|fig|figure|table)\s*:)",
    re.IGNORECASE,
)


def _fenced_div_step(s: str, div_depth: int) -> tuple[bool, int]:
    """Track nested Pandoc fenced divs (`::::` containing `:::`). Returns `(is_div_line_or_inside, new_depth)`."""
    if FENCED_DIV_OPEN_RE.match(s):
        return True, div_depth + 1
    if div_depth > 0:
        if FENCED_DIV_CLOSE_RE.match(s):
            return True, div_depth - 1
        return True, div_depth
    return False, 0


def iter_paragraphs(
    text: str,
    body_only: bool = False,
    skip_heading_re: re.Pattern[str] = NON_BODY_HEADING_RE,
    section_check: bool = False,
) -> list[tuple[int, str]]:
    """
    Group consecutive prose lines into paragraphs, returning (start_line_1based, joined_text).
    Handles both unwrapped 1-line paragraphs and hard-wrapped (80-column) Markdown cleanly.
    When `body_only=True`, excludes sections matching `skip_heading_re` (default: Methods/Legends/
    Back-matter/References), Pandoc fenced figure divs (`:::figure ... :::`), standalone display
    math blocks (`$$...$$`), inline figure/table legends, table footnotes, and author affiliation lines.
    When `section_check=True`, bypasses non-body heading (except embedded `## References`) and
    inline legend/backmatter filters so Backmatter and Figure Legend chunks are audited accurately.
    """
    clean = strip_yaml_frontmatter(text)
    eff_skip_re = REFERENCES_HEADING_RE if (body_only and section_check) else skip_heading_re
    paras: list[tuple[int, str]] = []
    buf: list[str] = []
    start_line = 0
    skip_level: int | None = None
    fence_char: str | None = None
    div_depth = 0
    in_blockquote = False
    in_display_math = False
    just_after_table = False

    def flush(reset_table: bool = False) -> None:
        nonlocal buf, start_line, in_blockquote, in_display_math, just_after_table
        if buf:
            joined = " ".join(buf)
            is_tbl_fn = body_only and not section_check and just_after_table and _is_table_footnote_para(joined)
            skip_inline = (
                bool(_STRUCTURAL_INLINE_SKIP_RE.match(joined))
                if section_check
                else (bool(INLINE_NON_BODY_PARA_RE.match(joined)) or is_tbl_fn)
            )
            if not (body_only and skip_inline):
                paras.append((start_line, joined))
                if body_only:
                    just_after_table = False
            elif body_only and not is_tbl_fn:
                just_after_table = False
            buf = []
            start_line = 0
        if reset_table:
            just_after_table = False
        in_blockquote = False
        in_display_math = False

    for idx, ln in enumerate(clean.splitlines(), 1):
        s = ln.strip()
        is_fence, fence_char = _fence_toggle(ln, fence_char)
        if is_fence:
            flush(reset_table=True)
            continue
        if fence_char is not None:
            continue
        if body_only:
            in_div, div_depth = _fenced_div_step(s, div_depth)
            if in_div:
                flush(reset_table=True)
                continue
        elif FENCED_DIV_OPEN_RE.match(s) or FENCED_DIV_CLOSE_RE.match(s):
            flush(reset_table=True)
            continue
        if not s:
            flush()
            continue
        dd_count = _count_display_math_delims(s)
        if in_display_math:
            if not body_only:
                buf.append(s)
            if dd_count % 2 == 1:
                in_display_math = False
            continue
        if dd_count % 2 == 1 and not s.startswith("|"):
            if body_only:
                flush(reset_table=True)
            else:
                if not buf:
                    start_line = idx
                buf.append(s)
            in_display_math = True
            continue
        if body_only and dd_count >= 2 and s.startswith("$$") and s.endswith("$$") and len(s) >= 4:
            flush(reset_table=True)
            continue
        is_h, new_skip = _update_skip_level(ln, skip_level, eff_skip_re)
        if is_h:
            flush(reset_table=True)
            if body_only:
                skip_level = new_skip
            continue
        if s.startswith("#"):
            flush(reset_table=True)
            continue
        if body_only and skip_level is not None:
            continue
        if s.startswith("|"):
            flush()
            just_after_table = True
            continue
        if _HR_RE.match(s) or MD_REF_DEF_RE.match(ln):
            flush(reset_table=True)
            continue
        if body_only and s.startswith("!["):
            flush(reset_table=True)
            continue
        if s.startswith(">"):
            if not in_blockquote:
                flush(reset_table=True)
                in_blockquote = True
                start_line = idx
            buf.append(re.sub(r"^>\s?", "", s))
            continue
        if in_blockquote:
            flush()
        if LIST_ITEM_RE.match(ln):
            flush()
            start_line = idx
            buf.append(s)
            continue
        if not buf:
            start_line = idx
        buf.append(s)

    flush()
    return paras


def body_lines_with_numbers(
    text: str,
    section_check: bool = False,
) -> list[tuple[int, str]]:
    """Return (1-based start_line, paragraph_text) for body prose."""
    return iter_paragraphs(text, body_only=True, section_check=section_check)


HTML_INLINE_TAG_RE = re.compile(
    r"</?(?:sub|sup|em|strong|i|b|u|s|code|span|small|mark|del|ins|abbr|br|p|div|a|img|kbd|var|cite|q)"
    r"(?:\s+[A-Za-z_:][\w:.-]*\s*=\s*(?:\"[^\"]*\"|'[^']*'|[^\s\"'=<>`]+))*\s*/?>",
    re.IGNORECASE,
)
_HAS_WORD_CHAR_RE = re.compile(r"\w")


def count_words(s: str) -> int:
    """Count prose words without inflating on HTML tags (<sub>), decimals, slashes, or standalone operators."""
    plain = HTML_INLINE_TAG_RE.sub("", s).replace("—", " ")
    return sum(1 for tok in plain.split() if _HAS_WORD_CHAR_RE.search(tok))


_THOUSANDS_SINGLE_RE = re.compile(r"[1-9]\d{0,2}(?:,\d{3}){1,6}")
_THOUSANDS_RANGE_RE = re.compile(r"[1-9]\d{0,2}(?:,\d{3}){1,6}\s*[–\-]\s*[1-9]\d{0,2}(?:,\d{3}){1,6}")
_THOUSANDS_ITEM_RE = re.compile(r"^[1-9]\d{0,2}(?:,\d{3}){1,6}(?:\s*[–\-]\s*[1-9]\d{0,2}(?:,\d{3}){1,6})?$")
_WORD_ATTACHED_BEFORE_RE = re.compile(r"[A-Za-z0-9\*_\)\"'”’.,;:]$")
_COUNT_BRACKET_KEY_EQ_RE = re.compile(
    r"(?:^|[,;(:|\s])(`?)[\*_]?([A-Za-z][A-Za-z0-9_/\-]*)\1[\*_]?\s*=\s*([A-Za-z][^.=;()\n]{0,42})\s+$"
)
_COUNT_BRACKET_LEGEND_RE = re.compile(
    r"(?:^|[,;(:\s])(?i:Flags?|Keys?)\s*:\s*(?:[A-Za-z0-9_\-/]+\s+){0,2}"
    r"(?:LOPO|LOGO|LOSO|LOOCV|LOO|[A-Z0-9][A-Z0-9_\-/]{1,10})\s+$"
)
_COUNT_BRACKET_SLASH_ACR_RE = re.compile(
    r"(?:^|[=:(|;,]\s*)[A-Za-z][A-Za-z0-9\-]*/(?:LOPO|LOGO|LOSO|LOOCV|LOO)\s+$"
)
_COUNT_BRACKET_CV_TAG_RE = re.compile(
    r"(?:(?<=\|)\s*(?:[A-Za-z0-9\-/]+\s+){0,2}|[=:]\s*(?:[A-Za-z0-9\-/]+\s+){0,2})(?:LOPO|LOGO|LOSO|LOOCV|LOO)\s+$"
)
_CITE_CUE_BEFORE_RE = re.compile(
    r"\b(?:refs?\.?|et\s+al\.?|studies|papers|work|literature|reports?|reviewed|see|cf\.?)\s+$",
    re.IGNORECASE,
)


def _is_thousands_formatted_group(grp: str, before: str, max_ref: int | None = None) -> bool:
    """Return True if `grp` is a thousands-formatted integer, range, or array rather than a numeric citation list."""
    if "," not in grp:
        return False
    # (a) Any 3-digit chunk after a comma with a leading zero (`[1,005]`, `[10,000]`, `[1,000–2,000]`, `[1,000, 2,000]`)
    if re.search(r",\s*0\d{2}(?!\d)", grp):
        return True
    # Pure thousands range (`[1,200–1,450]`, `[1,100–102,200]`)
    if _THOUSANDS_RANGE_RE.fullmatch(grp):
        return True
    th_limit = max_ref if max_ref is not None else 500
    # Spaced comma array containing thousands-formatted elements (`[1,200, 1,450]`, `[500, 1,200]`)
    if re.search(r",\s+", grp) and re.search(r"(?<!\d)[1-9]\d{0,2}(?:,\d{3}){1,6}(?!\d)", grp):
        spaced_items = re.split(r",\s+", grp)
        if all(_THOUSANDS_ITEM_RE.match(it) for it in spaced_items):
            return True
        flat_vals = [int(x) for x in re.findall(r"\d+", grp)]
        if any(v > th_limit for v in flat_vals) or any(
            flat_vals[i] >= flat_vals[i + 1] for i in range(len(flat_vals) - 1)
        ):
            return True
    # Single unspaced thousands-shape bracket (`[1,234]`, `[234,100]`, `[39,101,102]`, `[141,142]`):
    # reject when any chunk exceeds `max_ref` (or 500), when standalone (`before` empty), when
    # space-preceded and non-ascending, or when `max_ref` is unknown and `[D,BBB]` has a huge gap
    # (e.g. `[1,234]`, `[2,500]`, `[1,499]`) without a citation cue (never rejecting `[39,101,102]` or `[141,142]`).
    if _THOUSANDS_SINGLE_RE.fullmatch(grp):
        vals = [int(c) for c in grp.split(",")]
        if any(v > th_limit for v in vals):
            return True
        if not before.strip():
            return True
        is_attached = bool(_WORD_ATTACHED_BEFORE_RE.search(before))
        is_ascending = all(vals[i] < vals[i + 1] for i in range(len(vals) - 1))
        if not is_attached and not is_ascending:
            return True
        if (
            max_ref is None
            and not is_attached
            and len(vals) == 2
            and vals[0] < 10
            and vals[1] - vals[0] >= 150
            and not _CITE_CUE_BEFORE_RE.search(before)
        ):
            return True
    return False


def _is_non_citation_bracket_context(grp: str, endpoints: list[int], before: str, after: str) -> bool:
    """Return True if surrounding context shows `[grp]` is a math span, CI/IQR/median interval, or count-label bracket."""
    if re.search(r"(?:\\in|∈|∉|⊂|⊆|\\times|[=≈~×+])\s*\$?\s*$", before) or (
        before.endswith("$") and after.startswith("$")
    ):
        return True
    if len(endpoints) == 1 and before and before[-1].isspace():
        n_str = str(endpoints[0])
        m_eq = _COUNT_BRACKET_KEY_EQ_RE.search(before)
        if m_eq:
            is_code_key, key_tok, rhs_lbl = bool(m_eq.group(1)), m_eq.group(2), m_eq.group(3).strip()
            if (
                bool(re.search(rf"(?<!\d){re.escape(n_str)}$", key_tok))
                or (
                    is_code_key
                    and bool(re.fullmatch(r"[A-Z][A-Z0-9_\-]*", key_tok))
                    and len(rhs_lbl.split()) <= 4
                    and bool(after and after[0] in ";|,)")
                    and not re.search(
                        r"\b(?:studies|papers|refs?\.?|et\s+al\.?|models?|methods?)\s*$",
                        rhs_lbl,
                        re.IGNORECASE,
                    )
                )
            ):
                return True
        if _COUNT_BRACKET_LEGEND_RE.search(before) and not re.search(
            r"\b(?:refs?\.?|et\s+al\.?|see|cf\.?)\s+$", before, re.IGNORECASE
        ):
            return True
        if _COUNT_BRACKET_SLASH_ACR_RE.search(before):
            return True
        m_cv = _COUNT_BRACKET_CV_TAG_RE.search(before)
        if m_cv:
            matched_prefix = m_cv.group(0).lstrip()
            if matched_prefix.startswith(("=", ":")) or (after and after.lstrip().startswith("|")):
                return True
    if "," in grp or "–" in grp or "-" in grp:
        if len(endpoints) == 2 and endpoints[0] <= endpoints[1]:
            if re.search(
                r"(?:(?<![A-Za-z0-9])(?<![A-Za-z0-9]_)(?<![A-Za-z0-9]__)[\*_]{0,2}(?:CI|CIs|IQR|PI|CrI|HDI|HPD)[\*_]{0,2}\s*[:=,]?"
                r"|(?<![A-Za-z0-9])(?<![A-Za-z0-9]_)(?<![A-Za-z0-9]__)[\*_]{0,2}(?:confidence|credible|prediction|posterior|tolerance|uncertainty|bootstrap|reference)\s+interval[\*_]{0,2}\s*[:=,]?"
                r"|(?<![A-Za-z0-9])(?<![A-Za-z0-9]_)(?<![A-Za-z0-9]__)[\*_]{0,2}interquartile\s+range[\*_]{0,2}\s*[:=,]?"
                r"|(?:^|[(\[,;:]\s*)[\*_]{0,2}(?:interval|range)[\*_]{0,2}\s*[:=,]?"
                r"|(?<![A-Za-z0-9])(?<![A-Za-z0-9]_)(?<![A-Za-z0-9]__)[\*_]{0,2}(?:interval|range)[\*_]{0,2}\s*[:=])\s*$",
                before,
                re.IGNORECASE,
            ):
                return True
            m_prev = re.search(
                r"(?<![A-Za-z0-9])(?<![A-Za-z0-9]_)(?<![A-Za-z0-9]__)[\*_`$]{0,2}(-?(?:[1-9]\d{0,2}(?:,\d{3}){1,6}|\d+)(?:\.\d+)?)(?:[A-Za-zµμ%°/]{1,6})?[\*_`$]{0,2}(?:\s*(?:±|\\pm)\s*\d+(?:\.\d+)?)?[\*_`$]{0,2}(?:\s+[A-Za-zµμ%°/]{1,12})?\s+$",
                before,
            )
            if m_prev and endpoints[0] <= float(m_prev.group(1).replace(",", "")) <= endpoints[1]:
                pre_num = before[: m_prev.start()]
                if re.search(
                    r"(?<![A-Za-z0-9])(?<![A-Za-z0-9]_)(?<![A-Za-z0-9]__)[\*_]{0,2}(?:median|mean|average|IQR|CI|CIs|PI|CrI|HDI|HPD)[\*_]{0,2}(?:\s*\([^)\n]{1,20}\))?(?:\s+[A-Za-z\-]+){0,3}\s*(?:[=:,~]\s*)?$",
                    pre_num,
                    re.IGNORECASE,
                ):
                    return True
    return False


def _parse_valid_cite_group(
    grp: str,
    before: str,
    after: str = "",
    max_ref: int | None = None,
) -> list[int] | None:
    """Validate and expand a numeric citation bracket group; return None for numeric intervals/thousands/count labels/padded brackets."""
    if not grp or grp[0].isspace() or grp[-1].isspace():
        return None
    if _is_thousands_formatted_group(grp, before, max_ref=max_ref):
        return None
    id_limit = max(500, max_ref) if max_ref is not None else 500
    parts = re.split(r"\s*,\s*", grp.strip())
    expanded: list[int] = []
    endpoints: list[int] = []
    for part in parts:
        rng = re.split(r"\s*[–\-]\s*", part)
        if len(rng) == 2 and rng[0].isdigit() and rng[1].isdigit():
            if len(rng[0]) > 4 or len(rng[1]) > 4 or (len(rng[0]) > 1 and rng[0].startswith("0")) or (len(rng[1]) > 1 and rng[1].startswith("0")):
                return None
            a, b = int(rng[0]), int(rng[1])
            if not (0 < a < b <= id_limit and (b - a) <= 50):
                return None
            expanded.extend(range(a, b + 1))
            endpoints.extend([a, b])
        elif len(rng) == 1 and rng[0].isdigit():
            if len(rng[0]) > 4 or (len(rng[0]) > 1 and rng[0].startswith("0")):
                return None
            n = int(rng[0])
            if not (0 < n <= id_limit):
                return None
            expanded.append(n)
            endpoints.append(n)
        else:
            return None
    if _is_non_citation_bracket_context(grp, endpoints, before, after):
        return None
    return expanded


def _strip_citations_preserving_intervals(text: str, max_ref: int | None = None) -> str:
    """Strip numeric citation brackets `[1]`, `[1, 2]`, `[3–5]`, `[39,101,102]`, `[4–7,49,105–132]` without stripping inline code, math brackets, `[0, 1]`, `[1,005]`, `[1,200, 1,450]`, `[1,000–2,000]`, `[001]`, `[1–100]`, `[2020–2024]`, `CI/PI/CrI: [12, 18]`, `Median 45 ms [32, 58]`, `LOPO [23]`, or padded `[ 1 ]`."""
    protected_spans = sorted(_code_and_math_spans(text))
    span_starts = [s for s, _ in protected_spans]

    def repl(m: re.Match) -> str:
        pos = m.start()
        idx = bisect_right(span_starts, pos) - 1
        if idx >= 0 and pos < protected_spans[idx][1]:
            return m.group(0)
        before = text[max(0, m.start() - 60):m.start()]
        after = text[m.end():m.end() + 24]
        return "" if _parse_valid_cite_group(m.group(1), before, after, max_ref=max_ref) is not None else m.group(0)
    return CITE_GROUP_RE.sub(repl, text)


def split_sentences(line: str) -> list[str]:
    clean = _strip_citations_preserving_intervals(line)
    sent_text = re.sub(
        r"\b(Fig|Figs|Supplementary|Supp|Extended|vs|Dr|Prof|No|Eq|Ref|Refs|ref|refs|Tab|Sec|vol|sp|spp|subsp|var|cf|ca|approx|min|max|p|pp|ed|eds|St)\.",
        r"\1<DOT>",
        clean,
    )
    # Protect `et al.` unless followed by a capitalized new sentence (keeping mid-sentence
    # italic species like `*E. coli*` and hyphenated/CamelCase terms like `Hi-C`, `PhageScope`)
    sent_text = re.sub(
        r"\bal\.(?=\s*(?:\[|\(|\d|,|;|:|[a-z]|\*[A-Z]\.|[A-Z][a-z]*-[A-Z]|[A-Z][a-z]+[A-Z]))",
        "al<DOT>",
        sent_text,
    )
    sent_text = re.sub(r"\b(i\.e|e\.g|s\.d|s\.e\.m|s\.e|n\.s|U\.S|U\.K)\.", lambda m: m.group(0).replace(".", "<DOT>"), sent_text, flags=re.IGNORECASE)
    sent_text = re.sub(r"([\*_][A-Z])\.([\*_]?\s+[\*_]?[a-z])", r"\1<DOT>\2", sent_text)
    sent_text = re.sub(r"(\d)\.(\d)", r"\1<DOT>\2", sent_text)
    raw = [
        s.strip()
        for s in re.split(r"(?:(?<=[.!?])|(?<=[.!?]\))|(?<=[.!?][\"”])|(?<=[.!?]\*\*)|(?<=[a-z][.!?]\*)|(?<=[.!?]__)|(?<=[a-z][.!?]_))\s+(?=[A-Z0-9`*_(\"“α-ωΑ-Ω$]|[a-z]{1,3}[A-Z])", sent_text)
        if s.strip()
    ]
    return [s.replace("<DOT>", ".") for s in raw]


_STRUCTURAL_ACR_RE = re.compile(
    r"^(?:`[A-Za-z0-9_+\-.]{1,18}`"
    r"|(?=[A-Za-z0-9\-+]*[A-Z][A-Za-z0-9\-+]*[A-Z])[A-Za-z][A-Za-z0-9\-+]{1,14}"
    r"|[A-Za-z]{1,3}\d[A-Za-z0-9\-+]{0,6}"
    r"|\d+-?[A-Z][A-Za-z0-9\-+]{0,8}"
    r"|aa|bp|nt|kb|Mb|Gb|pp|s\.d\.|s\.e\.|s\.e\.m\.)$"
)
_XREF_ID_ITEM = r"(?:S?\d+(?:\.\d+)?[a-z]?(?![a-z])|[a-z](?![a-z]))"
_XREF_HEAD_ITEM = r"S?\d+(?:\.\d+)?[a-z]?(?![a-z])"
_XREF_ID_LIST = (
    rf"{_XREF_HEAD_ITEM}(?:\s*[–\-]\s*{_XREF_ID_ITEM})?"
    rf"(?:(?:,\s*(?:and\s+)?|\s+and\s+){_XREF_ID_ITEM}(?:\s*[–\-]\s*{_XREF_ID_ITEM})?)*"
)
_STRUCTURAL_XREF_PART = (
    r"(?:see\s+)?(?:"
    rf"(?:Extended\s+Data\s+|Supplementary\s+|Supporting\s+|Supp\.?\s*)?"
    rf"(?:Figs?\.?|Figures?|Tables?|Notes?|Data|Methods|Section|Refs?\.?)\s+{_XREF_ID_LIST}"
    r"|(?:(?:Online|Supplementary|Supporting|Supp\.?)\s+)?Methods\b"
    r")"
)
_STRUCTURAL_XREF_RE = re.compile(
    rf"^{_STRUCTURAL_XREF_PART}(?:(?:[,;]\s*(?:and\s+)?|\s+and\s+){_STRUCTURAL_XREF_PART})*$",
    re.IGNORECASE,
)


def is_structural_paren(inner: str) -> bool:
    """Return True for pure acronym/symbol definitions `(RBS)`/`(`dLL`)` or pure Fig/Table/Note pointers `(Fig. 1a)`."""
    s = inner.strip()
    if not s or not re.search(r"[A-Za-z]", s):
        return False
    return bool(_STRUCTURAL_ACR_RE.match(s) or _STRUCTURAL_XREF_RE.match(s))


_INLINE_ASCII_SUB_BEFORE_SUP_RE = re.compile(
    r"(?:(?<=[A-Za-zα-ωΑ-Ω\*])|(?<=[A-Za-z]\}))_(?:\{(?:[^{}\n]|\{[^{}\n]*\})+\}|[A-Za-z0-9]+)(?=\^)"
)
_INLINE_SYMBOL_SUP_RE = re.compile(r"(?:(?<=[A-Za-zα-ωΑ-Ω\*])|(?<=[A-Za-z][\}_])|(?<=[A-Za-z]__))\^(?:\{(?:[−\-–+]?\d+|\d+[−\-–+])\}|\d+[−\-–+]|[−\-–+]?\d+)")
_HTML_TEN_SUP_RE = re.compile(r"(?:(?<![A-Za-z0-9])(?<![A-Za-z0-9]_)(?<![A-Za-z0-9]__)|(?<=\d[×xX]))10<sup>\s*([−\-–+]?\d+)\s*</sup>", re.IGNORECASE)
_HTML_SYMBOL_SUP_RE = re.compile(
    r"((?:[A-Za-zα-ωΑ-Ω\*]|[A-Za-z]_{1,2}|</(?:i|em|b|strong)>))<sup>\s*(?:[−\-–+]?\d+|\d+[−\-–+])\s*</sup>",
    re.IGNORECASE,
)
_HTML_SUB_SPAN_RE = re.compile(r"<sub>(?:(?!</?sub\b)[^\n])*?</sub>", re.IGNORECASE)
_INLINE_INT_PART = r"(?:[1-9]\d{0,2}(?:,\d{3}){1,6}(?!,\d{3}(?!\d))|0\d+(?!,\d{3}(?!\d))|0|\d{4,}|[1-9]\d{0,2}(?!,\d{3}(?!\d)))"
_INLINE_NUM_RE = re.compile(
    r"(?<![A-Za-z0-9.])(?<![A-Za-z0-9]_)(?<![A-Za-z0-9]__)(?:"
    r"10(?:\^\{\s*[−\-–+]?\d+\s*\}|\^[−\-–+]?\d+|[⁻⁺⁰¹²³⁴⁵⁶⁷⁸⁹]+)"
    rf"|(?:{_INLINE_INT_PART}(?:\.\d+)?|\.\d+)"
    r"(?:(?:\s*(?:[×xX·⋅]|\\times|\\cdot)\s*10(?:\^\{\s*[−\-–+]?\d+\s*\}|\^[−\-–+]?\d+|[⁻⁺⁰¹²³⁴⁵⁶⁷⁸⁹]+))|[eE][−\-–+]?\d+)?"
    r")(?!(?:\d|\.\d|\^\{\s*[−\-–+]?\d|\^[−\-–+]?\d|[eE][−\-–+]?\d|\s*(?:[×xX·⋅]|\\times|\\cdot)\s*10(?:\^\{\s*[−\-–+]?\d|\^[−\-–+]?\d|[⁻⁺⁰¹²³⁴⁵⁶⁷⁸⁹])|\}_{1,2}[A-Za-z0-9]|(?i:st|nd|rd|th)\b|(?<![A-Za-z])_{1,2}[A-Za-z0-9]))"
)
_INLINE_AUX_XREF_RE = re.compile(
    r"\b(?:(?:Supplementary|Supporting|Supp\.?)\s+Data|Sections?|Sec\.|Refs?\.|Eqs?\.)\s+S?\d+(?:\.\d+)?(?:\s*[–\-]\s*S?\d+(?:\.\d+)?)?(?![0-9A-Za-z%×]|\.\d)"
)


def _count_inline_numbers(s: str) -> int:
    """Count inline numeric tokens (plus non-structural `{{key}}` metric placeholders on templated drafts)."""
    plain_tpl = _strip_code_and_latex_braces_for_templates(s, strip_yaml_and_fences=False)
    real_tpls = [m.group(0) for m in TEMPLATE_TOKEN_RE.finditer(plain_tpl)]
    tpl_vals = sum(1 for tok in real_tpls if not _STRUCTURAL_TEMPLATE_TOKEN_RE.match(tok))
    plain = _mask_inline_code(s, " ")
    if real_tpls:
        real_tpl_set = set(real_tpls)
        plain = TEMPLATE_TOKEN_RE.sub(lambda m: " " if m.group(0) in real_tpl_set else m.group(0), plain)
    plain = _HTML_TEN_SUP_RE.sub(r"10^\1", plain)
    plain = _HTML_SUB_SPAN_RE.sub("", plain)
    plain = _HTML_SYMBOL_SUP_RE.sub(r"\1", plain)
    plain = HTML_INLINE_TAG_RE.sub("", plain)
    plain = XREF_PLURAL_RE.sub(" ", plain)
    plain = XREF_SINGULAR_RE.sub(" ", plain)
    plain = _INLINE_AUX_XREF_RE.sub(" ", plain)
    plain = _INLINE_ASCII_SUB_BEFORE_SUP_RE.sub("", plain)
    plain = _INLINE_SYMBOL_SUP_RE.sub("", plain)
    return len(_INLINE_NUM_RE.findall(plain)) + tpl_vals


def _heading_map(text: str) -> list[tuple[int, str]]:
    """Return sorted (1-based line, heading_title) pairs for H1-H3 section headings outside code fences."""
    clean = strip_yaml_frontmatter(text)
    out: list[tuple[int, str]] = []
    fence_char: str | None = None
    for idx, ln in enumerate(clean.splitlines(), 1):
        is_fence, fence_char = _fence_toggle(ln, fence_char)
        if is_fence or fence_char is not None:
            continue
        m = re.match(r"^[ \t]{0,3}(#{1,3})\s+(.+?)\s*$", ln)
        if m:
            title = _clean_heading_text(m.group(2))
            if not _DISPLAY_HEADING_RE.match(title):
                out.append((idx, title))
    return out


def compute_density(
    text: str,
    section_check: bool = False,
) -> dict:
    lines = body_lines_with_numbers(text, section_check=section_check)
    headings = _heading_map(text)
    total_words = 0
    total_sents = 0
    total_nums = 0
    total_parens = 0
    content_parens = 0
    max_len = 0
    max_pvals = 0
    gt60 = []
    dense_sents = []
    sents_3plus_parens = 0
    sents_4plus_parens = 0
    sents_3plus_pvals = 0
    short_le20_count = 0
    short_le14_count = 0
    choppy_le18_triplets = 0
    uniform_runs = 0
    heavy_total_paren_sents = 0
    sec_stats: dict[tuple[int, str], dict] = {}
    h_idx = 0

    for line_no, ln in lines:
        while h_idx + 1 < len(headings) and headings[h_idx + 1][0] <= line_no:
            h_idx += 1
        sec_key = headings[h_idx] if (headings and headings[h_idx][0] <= line_no) else (1, "(preamble)")
        st = sec_stats.setdefault(sec_key, {"words": 0, "sents": 0, "nums": 0, "parens": 0})
        clean_ln = BARE_URL_RE.sub(" ", MD_LINK_TEXT_RE.sub(r"\1", ln))
        para_lens: list[int] = []
        for s in split_sentences(clean_ln):
            w = count_words(s)
            if w == 0:
                continue
            total_sents += 1
            para_lens.append(w)
            n_cnt = _count_inline_numbers(s)
            all_p = re.findall(r"\(([^)]*)\)", s)
            p_all = len(all_p)
            p_cnt = sum(1 for inner in all_p if not is_structural_paren(inner))
            pv_cnt = len(PVAL_RE.findall(s))
            total_words += w
            total_nums += n_cnt
            total_parens += p_all
            content_parens += p_cnt
            st["words"] += w
            st["sents"] += 1
            st["nums"] += n_cnt
            st["parens"] += p_cnt
            if w <= 20:
                short_le20_count += 1
            if w <= 14:
                short_le14_count += 1
            if p_all >= 3:
                heavy_total_paren_sents += 1
            if w > max_len:
                max_len = w
            if pv_cnt > max_pvals:
                max_pvals = pv_cnt
            if w > 60:
                gt60.append({"line": line_no, "words": w, "preview": s[:110] + "..."})
            if p_cnt >= 3:
                sents_3plus_parens += 1
            if p_cnt >= 4:
                sents_4plus_parens += 1
            if pv_cnt >= 3:
                sents_3plus_pvals += 1
            if w > 60 or p_cnt >= 4 or pv_cnt >= 3:
                dense_sents.append({
                    "line": line_no,
                    "words": w,
                    "parens": p_cnt,
                    "total_parens": p_all,
                    "pvals": pv_cnt,
                    "preview": s[:95] + ("..." if len(s) > 95 else ""),
                })

        # Within-paragraph cadence diagnostics:
        # (a) maximal runs of >=3 consecutive sentences <=18w
        n_p = len(para_lens)
        i = 0
        while i < n_p:
            if para_lens[i] <= 18:
                j = i
                while j < n_p and para_lens[j] <= 18:
                    j += 1
                if j - i >= 3:
                    choppy_le18_triplets += 1
                i = j
            else:
                i += 1
        # (b) maximal non-overlapping runs of >=4 consecutive sentences within ±4w of each other (band <=8w)
        i = 0
        while i <= n_p - 4:
            if max(para_lens[i : i + 4]) - min(para_lens[i : i + 4]) <= 8:
                j = i + 4
                while j < n_p and max(para_lens[i : j + 1]) - min(para_lens[i : j + 1]) <= 8:
                    j += 1
                uniform_runs += 1
                i = j
            else:
                i += 1

    mean_w = round(total_words / max(total_sents, 1), 1)
    parens_per_s = round(content_parens / max(total_sents, 1), 2)
    nums_per_s = round(total_nums / max(total_sents, 1), 2)
    pct_short_le20 = round(100.0 * short_le20_count / total_sents, 1) if total_sents else 0.0
    crowded_sections = []
    for (s_line, s_title), st in sorted(sec_stats.items()):
        if st["sents"] >= 5 and not re.match(r"^(?:\d+(?:\.\d+)*\.?\s+)?(?:abstract|summary)\b", s_title, re.IGNORECASE):
            nps = round(st["nums"] / st["sents"], 2)
            pps = round(st["parens"] / st["sents"], 2)
            if nps > 4.5:
                crowded_sections.append({
                    "line": s_line,
                    "heading": s_title,
                    "words": st["words"],
                    "sentences": st["sents"],
                    "numbers": st["nums"],
                    "numbers_per_sentence": nps,
                    "parens_per_sentence": pps,
                })
    return {
        "body_words": total_words,
        "body_sentences": total_sents,
        "body_numbers": total_nums,
        "numbers_per_sentence": nums_per_s,
        "mean_sentence_words": mean_w,
        "body_max_sentence_words": max_len,
        "body_sentences_gt_60w": gt60,
        "total_parens": total_parens,
        "content_parens": content_parens,
        "parens_per_sentence": parens_per_s,
        "sents_3plus_parens": sents_3plus_parens,
        "sents_4plus_parens": sents_4plus_parens,
        "sents_3plus_pvals": sents_3plus_pvals,
        "max_pvals_in_sentence": max_pvals,
        "dense_trigger_sentences": dense_sents,
        "crowded_sections": crowded_sections,
        "pct_short_le20": pct_short_le20,
        "short_le14_count": short_le14_count,
        "choppy_le18_triplets": choppy_le18_triplets,
        "uniform_runs": uniform_runs,
        "heavy_total_paren_sents": heavy_total_paren_sents,
    }


def parse_citations(text: str, max_ref: int | None = None) -> list[int]:
    # Discover Markdown reference-link definitions `[N]: <url>` across the whole file
    # (including under ## References) before masking embedded ## References prose.
    no_yaml = strip_yaml_frontmatter(text)
    full_no_code = CODE_FENCE_RE.sub(" ", no_yaml)
    defined_ref_links = set(MD_REF_DEF_RE.findall(full_no_code))
    body_text = strip_references_section(no_yaml)
    raw_clean = strip_non_prose(body_text)
    clean = _mask_code_and_math(raw_clean, chars="[]")
    if defined_ref_links:
        clean = MD_REF_DEF_RE.sub(" ", clean)
        clean = MD_REF_LINK_RE.sub(
            lambda m: " " if m.group(1) in defined_ref_links else m.group(0),
            clean,
        )
    out: list[int] = []
    for m in CITE_GROUP_RE.finditer(clean):
        before = clean[max(0, m.start() - 60):m.start()]
        after = clean[m.end():m.end() + 24]
        expanded = _parse_valid_cite_group(m.group(1), before, after, max_ref=max_ref)
        if expanded is not None:
            out.extend(expanded)
    return out


def first_appearance_out_of_order(cites: list[int]) -> list[dict]:
    first_order = []
    seen = set()
    for n in cites:
        if n not in seen:
            seen.add(n)
            first_order.append(n)
    ooo = []
    max_so_far = 0
    for idx, n in enumerate(first_order):
        if n != max_so_far + 1:
            ooo.append({"position": idx + 1, "cited": n, "expected": max_so_far + 1})
        if n > max_so_far:
            max_so_far = n
    return ooo


_REF_ENTRY_START_RE = re.compile(
    r"^([ \t]*)(?:[-*]\s+)?(?:\*{0,2})(?:\[(\d+)\]\.?|(\d+)(?:\\\.|[.)]))(?:\*{0,2})\s+(.+)$"
)
_REF_DOI_RE = re.compile(r"\b(10\.\d{4,9}/[^\s,;>)\]]+)", re.IGNORECASE)
_REF_VENUE_NOISE = frozenset({
    "biorxiv", "medrxiv", "arxiv", "preprint", "nature", "science", "cell",
    "journal", "proc", "natl", "acad", "sci", "usa", "pnas", "biotechnol",
    "biotechnology", "methods", "commun", "communications", "biol", "biology",
    "comput", "computational", "plos", "bmc", "front", "frontiers", "vol",
    "pages", "doi", "https", "http", "org", "com", "www", "press", "rev",
    "review", "reviews", "lett", "letters", "res", "research", "genome",
    "nucleic", "acids", "bioinformatics", "oxford", "springer", "elsevier",
})


def _extract_ref_entry_map(refs_text: str) -> dict[int, str]:
    """Map numbered reference ID -> full normalized entry text (joining hard-wrapped continuation lines; setdefault protects against trailing note sublists)."""
    out: dict[int, str] = {}
    refs_clean = CODE_FENCE_RE.sub("", strip_yaml_frontmatter(refs_text))
    lines = refs_clean.splitlines()

    # Pass 1: find minimum entry indentation so wrapped year continuations (`   1953. Vol 171...`) stay attached
    raw_indents: list[int] = []
    for ln in lines:
        m = _REF_ENTRY_START_RE.match(ln)
        if m:
            rid_s = m.group(2) or m.group(3)
            if len(rid_s) <= 4 and 1 <= int(rid_s) <= 2000:
                raw_indents.append(len(m.group(1).expandtabs(4)))
    min_indent = min(raw_indents) if raw_indents else 0

    cur_rid: int | None = None
    cur_parts: list[str] = []
    cur_prefix_len = 0

    def _flush() -> None:
        nonlocal cur_rid, cur_parts
        if cur_rid is not None and cur_parts:
            out.setdefault(cur_rid, re.sub(r"\s+", " ", " ".join(cur_parts)).strip())
        cur_rid = None
        cur_parts = []

    for ln in lines:
        s = ln.strip()
        if not s or re.match(r"^[ \t]{0,3}#{1,6}\s+", ln) or _HR_RE.match(s):
            _flush()
            continue
        m = _REF_ENTRY_START_RE.match(ln)
        if m:
            rid_s = m.group(2) or m.group(3)
            rid = int(rid_s) if len(rid_s) <= 4 else 0
            indent_len = len(m.group(1).expandtabs(4))
            is_wrapped_cont = (
                cur_rid is not None
                and indent_len >= min_indent + 2
                and (rid >= 1900 or indent_len >= cur_prefix_len)
            )
            if 1 <= rid <= 2000 and not is_wrapped_cont:
                _flush()
                cur_rid = rid
                cur_parts = [m.group(4).strip()]
                cur_prefix_len = len(ln[: m.start(4)].expandtabs(4))
                continue
        if cur_rid is not None:
            cur_parts.append(s)
    _flush()
    return out


def check_citations(
    old_text: str,
    new_text: str,
    refs_text: str | None,
    old_refs_text: str | None = None,
    archive_text: str | None = None,
) -> dict:
    eff_old_refs = old_refs_text if old_refs_text is not None else _extract_embedded_refs_text(old_text)
    eff_new_refs = refs_text if refs_text is not None else _extract_embedded_refs_text(new_text)
    old_ref_map = _extract_ref_entry_map(eff_old_refs) if eff_old_refs else {}
    new_ref_map = _extract_ref_entry_map(eff_new_refs) if eff_new_refs else {}
    new_max_ref = max(new_ref_map.keys()) if new_ref_map else None
    old_max_ref = max(old_ref_map.keys()) if old_ref_map else new_max_ref

    old_c = parse_citations(old_text, max_ref=old_max_ref)
    new_c = parse_citations(new_text, max_ref=new_max_ref)

    old_seen = set(old_c)
    new_seen = set(new_c)

    old_ooo = first_appearance_out_of_order(old_c)
    new_ooo = first_appearance_out_of_order(new_c)

    raw_dropped = sorted(old_seen - new_seen)
    dropped = list(raw_dropped)
    added = sorted(new_seen - old_seen)
    renumbered_bijection_ok: bool | None = None

    def _norm_ref(body: str) -> str:
        return re.sub(r"[^a-z0-9]+", " ", body.lower()).strip()

    def _extract_doi(body: str) -> str | None:
        m = _REF_DOI_RE.search(body)
        return m.group(1).rstrip(".").lower() if m else None

    def _title_content_tokens(body: str) -> set[str]:
        """Extract post-author title/content tokens (excluding URLs, DOIs, and journal/preprint names)."""
        no_url = BARE_URL_RE.sub(" ", _REF_DOI_RE.sub(" ", body))
        tail = no_url
        m_etal = re.search(r"\bet\s+al\.?\s+", no_url)
        if m_etal:
            tail = no_url[m_etal.end() :]
        else:
            m_yr = re.search(r"\(\d{4}[a-z]?\)\.?\s+", no_url)
            if m_yr and m_yr.start() < len(no_url) * 0.7:
                tail = no_url[m_yr.end() :]
            else:
                # Surname-first initials author list ending in `, M. Title...` or `, F. H. C. Title...`
                m_init = re.search(r",\s+(?:[A-Z]\.(?:[- ]?[A-Z]\.)*)\s+(?=[A-Z][a-z]{2,}|[0-9\"'“])", no_url)
                if m_init:
                    # Take the last matching author-ending initial before a title word
                    for m_cand in re.finditer(r",\s+(?:[A-Z]\.(?:[- ]?[A-Z]\.)*)\s+(?=[A-Z][a-z]{2,}|[0-9\"'“])", no_url):
                        m_init = m_cand
                    tail = no_url[m_init.end() :]
                else:
                    parts = re.split(r"(?<![A-Z])\.\s+(?=[A-Z0-9\"'“])", no_url, maxsplit=1)
                    if len(parts) > 1:
                        tail = parts[1]
        toks = {t for t in re.findall(r"[a-z]{3,}", tail.lower()) if t not in _REF_VENUE_NOISE}
        if len(toks) < 3:
            toks = {t for t in re.findall(r"[a-z]{3,}", no_url.lower()) if t not in _REF_VENUE_NOISE}
        return toks

    def _ref_match_score(old_body: str, new_body: str) -> float:
        if old_body == new_body:
            return 1.0
        on, nn = _norm_ref(old_body), _norm_ref(new_body)
        if on == nn:
            return 0.99
        odoi, ndoi = _extract_doi(old_body), _extract_doi(new_body)
        if odoi and ndoi:
            return 0.98 if odoi == ndoi else 0.0
        o_stripped = _norm_ref(BARE_URL_RE.sub(" ", _REF_DOI_RE.sub(" ", old_body)))
        n_stripped = _norm_ref(BARE_URL_RE.sub(" ", _REF_DOI_RE.sub(" ", new_body)))
        if o_stripped and o_stripped == n_stripped:
            return 0.97
        ot = set(re.findall(r"[a-z0-9]{3,}", o_stripped))
        nt = set(re.findall(r"[a-z0-9]{3,}", n_stripped))
        ot_t = _title_content_tokens(old_body)
        nt_t = _title_content_tokens(new_body)
        # Guard against consortium false negatives: identical 10+ author block with a totally different title
        if len(ot_t) >= 4 and len(nt_t) >= 4:
            ti = len(ot_t & nt_t)
            if ti < 2 or ((ti / len(ot_t)) < 0.40 and (ti / len(nt_t)) < 0.40):
                return 0.0
        if len(ot) >= 4 and len(nt) >= 4:
            inter = len(ot & nt)
            if inter >= 3 and (inter / len(ot)) >= 0.60 and (inter / len(nt)) >= 0.45:
                return 0.50 + 0.45 * (inter / len(ot | nt))
        # Author-list expansion/compression (`et al.` <-> full authors) or preprint -> journal update anchored on title
        if len(ot_t) >= 4 and len(nt_t) >= 4:
            ti = len(ot_t & nt_t)
            if ti >= 3 and (ti / len(ot_t)) >= 0.70 and (ti / len(nt_t)) >= 0.60 and len(ot & nt) >= 4:
                return 0.40 + 0.40 * (ti / len(ot_t | nt_t))
        if len(ot) >= 2 and ot <= nt and len(nt) <= len(ot) + 3:
            return 0.50
        return 0.0

    def _ref_body_matches(old_body: str, new_body: str) -> bool:
        return _ref_match_score(old_body, new_body) > 0.0

    # Verify 1-to-1 reference-body bijection per-element across ALL old cited refs present in `old_ref_map`
    # using exact/DOI pre-passes + Kuhn's maximum-cardinality bipartite matching (prioritizing same-slot &
    # highest-similarity edges) so greedy slot stealing cannot cause false BLOCKERs while deleting one of
    # two closely related refs, compacting `[1, 3] -> [1, 2]`, or consortium title swaps still fail closed.
    if old_ref_map and new_ref_map:
        avail_new: list[int] = sorted(m for m in new_seen if m in new_ref_map)
        unmatched_old: list[int] = [n for n in sorted(old_seen) if n in old_ref_map]
        dropped_by_body: list[int] = [n for n in sorted(old_seen) if n not in old_ref_map and n not in new_seen]

        def _consume_exact(match_fn, same_slot_only: bool) -> None:
            nonlocal unmatched_old
            nxt: list[int] = []
            for n in unmatched_old:
                ob = old_ref_map[n]
                if same_slot_only:
                    if n in avail_new and match_fn(ob, new_ref_map[n]):
                        avail_new.remove(n)
                    else:
                        nxt.append(n)
                else:
                    hit = next((m for m in avail_new if match_fn(ob, new_ref_map[m])), None)
                    if hit is not None:
                        avail_new.remove(hit)
                    else:
                        nxt.append(n)
            unmatched_old = nxt

        _consume_exact(lambda ob, nb: ob == nb, same_slot_only=True)
        _consume_exact(lambda ob, nb: _norm_ref(ob) == _norm_ref(nb), same_slot_only=True)
        _consume_exact(lambda ob, nb: (_extract_doi(ob) is not None and _extract_doi(ob) == _extract_doi(nb)), same_slot_only=True)
        _consume_exact(lambda ob, nb: ob == nb, same_slot_only=False)
        _consume_exact(lambda ob, nb: _norm_ref(ob) == _norm_ref(nb), same_slot_only=False)
        _consume_exact(lambda ob, nb: (_extract_doi(ob) is not None and _extract_doi(ob) == _extract_doi(nb)), same_slot_only=False)

        if unmatched_old and avail_new:
            adj: dict[int, list[int]] = {}
            for u in unmatched_old:
                ob = old_ref_map[u]
                scored: list[tuple[float, int]] = []
                for v in avail_new:
                    sc = _ref_match_score(ob, new_ref_map[v])
                    if sc > 0.0:
                        scored.append((sc + (0.05 if v == u else 0.0), v))
                scored.sort(key=lambda x: (-x[0], x[1]))
                adj[u] = [v for _, v in scored]
            # Order most-constrained old refs first (fewest candidate edges) before Kuhn's augmenting paths
            match_to_old: dict[int, int] = {}
            matched_old: set[int] = set()

            def _kuhn(u: int, visited: set[int]) -> bool:
                for v in adj[u]:
                    if v in visited:
                        continue
                    visited.add(v)
                    if v not in match_to_old or _kuhn(match_to_old[v], visited):
                        match_to_old[v] = u
                        return True
                return False

            for u in sorted(unmatched_old, key=lambda x: (len(adj[x]), x)):
                if _kuhn(u, set()):
                    matched_old.add(u)
            unmatched_old = [u for u in unmatched_old if u not in matched_old]

        dropped_by_body.extend(unmatched_old)
        dropped_by_body.sort()
        dropped = dropped_by_body
        if raw_dropped or dropped_by_body:
            renumbered_bijection_ok = len(dropped_by_body) == 0

    archived_in_cut: list[int] = []
    if dropped and archive_text:
        arch_cites = set(parse_citations(archive_text, max_ref=new_max_ref or old_max_ref))
        arch_norm = _norm_ref(archive_text)
        arch_ref_map = _extract_ref_entry_map(archive_text)
        still_dropped: list[int] = []
        for n in dropped:
            in_arch = False
            if old_ref_map and new_ref_map and n in old_ref_map:
                obody = old_ref_map[n]
                ref_norm = _norm_ref(obody)
                # Match archived citation IDs strictly through `new_ref_map` bodies so a
                # renumbered archived citation (`1 -> 3`) can never falsely rescue an accidentally
                # dropped baseline citation (`3`).
                if any(_ref_body_matches(obody, new_ref_map[aid]) for aid in arch_cites if aid in new_ref_map):
                    in_arch = True
                elif any(_ref_body_matches(obody, abody) for abody in arch_ref_map.values()):
                    in_arch = True
                elif len(ref_norm) >= 16 and ref_norm in arch_norm:
                    in_arch = True
                elif n in arch_cites and n not in new_ref_map:
                    in_arch = True
            else:
                in_arch = n in arch_cites
                if not in_arch and n in old_ref_map:
                    ref_norm = _norm_ref(old_ref_map[n])
                    if len(ref_norm) >= 16 and ref_norm in arch_norm:
                        in_arch = True
            if in_arch:
                archived_in_cut.append(n)
            else:
                still_dropped.append(n)
        dropped = still_dropped

    ref_ids = set(new_ref_map.keys())
    uncited_refs = []
    old_unresolved = []
    new_unresolved = []
    if eff_new_refs and ref_ids:
        uncited_refs = sorted(ref_ids - new_seen)
        old_check_ids = set(old_ref_map.keys()) if old_ref_map else ref_ids
        old_unresolved = sorted(old_seen - old_check_ids)
        new_unresolved = sorted(new_seen - ref_ids)

    return {
        "old_unique": len(old_seen),
        "new_unique": len(new_seen),
        "new_total_mentions": len(new_c),
        "dropped_from_old": dropped,
        "archived_in_cut": archived_in_cut,
        "added_vs_old": added,
        "renumbered_bijection_ok": renumbered_bijection_ok,
        "old_out_of_order_count": len(old_ooo),
        "old_out_of_order_cited": sorted({x["cited"] for x in old_ooo}),
        "out_of_order_first_appearance": new_ooo,
        "refs_total": len(ref_ids) if (eff_new_refs and ref_ids) else None,
        "uncited_refs": uncited_refs,
        "old_unresolved_cites": old_unresolved,
        "unresolved_cites": new_unresolved,
    }


def canonical_xref_prefix(prefix: str) -> str:
    p = re.sub(r"\s+", " ", prefix.strip())
    low = p.lower()
    if low.startswith("extended data table"):
        return "Extended Data Table"
    if low.startswith("extended data"):
        return "Extended Data Fig."
    if low.startswith(("supplementary fig", "supporting fig")) or re.match(r"^supp\.?\s*fig", low):
        return "Supplementary Fig."
    if low.startswith(("supplementary table", "supporting table")) or re.match(r"^supp\.?\s*table", low):
        return "Supplementary Table"
    if low.startswith(("supplementary note", "supporting note")) or re.match(r"^supp\.?\s*note", low):
        return "Supplementary Note"
    if low.startswith("table"):
        return "Table"
    if low.startswith("note"):
        return "Note"
    return "Fig."


def _expand_xref_spec_ordered(prefix: str, nums_spec: str) -> list[tuple[str, int]]:
    def norm_pair(pref: str, s_flag: str, num: int) -> tuple[str, int]:
        if s_flag:
            if pref == "Table":
                pref = "Supplementary Table"
            elif pref == "Note":
                pref = "Supplementary Note"
            elif pref == "Fig.":
                pref = "Supplementary Fig."
        return pref, num

    items: list[tuple[str, int]] = []
    sticky_s = ""
    for part in re.split(r"\s*(?:,\s*and\b|,|\band\b)\s*", nums_spec):
        part = part.strip()
        if not part:
            continue
        rng = re.split(r"\s*[–\-]\s*(?=S?\d)", part)
        if len(rng) == 2:
            a_m = re.match(r"^(S?)(\d+)", rng[0])
            b_m = re.match(r"^(S?)(\d+)", rng[1])
            if a_m and b_m and len(a_m.group(2)) <= 9 and len(b_m.group(2)) <= 9:
                s_flag = a_m.group(1) or b_m.group(1) or sticky_s
                if a_m.group(1) or b_m.group(1):
                    sticky_s = "S"
                a, b = int(a_m.group(2)), int(b_m.group(2))
                if 0 < a <= b:
                    if (b - a) <= 50:
                        for k in range(a, b + 1):
                            items.append(norm_pair(prefix, s_flag, k))
                    else:
                        items.append(norm_pair(prefix, s_flag, a))
                        items.append(norm_pair(prefix, s_flag, b))
                    continue
                if a > b > 0:
                    items.append(norm_pair(prefix, s_flag, a))
                    items.append(norm_pair(prefix, s_flag, b))
                    continue
        num_m = re.match(r"^(S?)(\d+)", part)
        if num_m and len(num_m.group(2)) <= 9:
            num = int(num_m.group(2))
            if num <= 0:
                continue
            s_flag = num_m.group(1) or sticky_s
            if num_m.group(1):
                sticky_s = "S"
            items.append(norm_pair(prefix, s_flag, num))
    return items


def _add_xref_spec(bases: set[str], prefix: str, nums_spec: str) -> None:
    for pref, num in _expand_xref_spec_ordered(prefix, nums_spec):
        bases.add(f"{pref} {num}")


def _xref_match_parts(m: re.Match) -> tuple[str, str]:
    """Return (prefix, spec) for either XREF_PLURAL_RE or the 2-branch XREF_SINGULAR_RE."""
    if m.group(1) is not None:
        return m.group(1), m.group(2)
    return m.group(3), m.group(4)


def _extract_ordered_xrefs_from_text(
    clean_text: str,
    already_cleaned: bool = False,
    strip_inline_code: bool = True,
) -> dict[str, list[int]]:
    if already_cleaned:
        clean = clean_text
    else:
        clean = BARE_URL_RE.sub(" ", MD_LINK_TEXT_RE.sub(r"\1", clean_text))
        if strip_inline_code:
            clean = _mask_inline_code(clean, " ")
    matches: list[tuple[int, str, str]] = []
    occupied: list[tuple[int, int]] = []
    for m in XREF_PLURAL_RE.finditer(clean):
        occupied.append((m.start(), m.end()))
        pref, spec = _xref_match_parts(m)
        matches.append((m.start(), canonical_xref_prefix(pref), spec))
    occ_starts = [s for s, _ in occupied]
    for m in XREF_SINGULAR_RE.finditer(clean):
        idx = bisect_right(occ_starts, m.start()) - 1
        if idx >= 0 and m.start() < occupied[idx][1]:
            continue
        pref, spec = _xref_match_parts(m)
        matches.append((m.start(), canonical_xref_prefix(pref), spec))
    matches.sort(key=lambda x: x[0])
    by_prefix: dict[str, list[int]] = {}
    for _, pref, spec in matches:
        for norm_pref, num in _expand_xref_spec_ordered(pref, spec):
            by_prefix.setdefault(norm_pref, []).append(num)
    return by_prefix


_RESULTS_HEADING_RE = re.compile(r"^(?:\d+(?:\.\d+)*\.?\s+)?results\b", re.IGNORECASE)


def find_out_of_order_xrefs(
    text: str,
    paras: list[tuple[int, str]] | None = None,
) -> dict[str, list[dict]]:
    if paras is None:
        paras = iter_paragraphs(text, body_only=True, skip_heading_re=_POST_METHODS_NON_NARRATIVE_RE)
    full_ordered = _extract_ordered_xrefs_from_text("\n\n".join(p for _, p in paras))
    out: dict[str, list[dict]] = {}
    for pref, nums in sorted(full_ordered.items()):
        ooo = first_appearance_out_of_order(nums)
        if ooo:
            out[pref] = ooo

    # If Abstract/Introduction gives an overview range (`Figs. 1–3`, `Tables 1, S1, and S2`),
    # mask only those plural overview spans (keeping standalone Intro citations like `Fig. 1`)
    # so overview ranges don't mask real Results reorderings (`Fig. 1 -> Fig. 3 -> Fig. 2`).
    headings = _heading_map(text)
    res_line = next((ln for ln, title in headings if _RESULTS_HEADING_RE.match(title)), None)
    if res_line is not None:
        pre_res = "\n\n".join(p for ln, p in paras if ln < res_line)
        post_res = "\n\n".join(p for ln, p in paras if ln >= res_line)
        pre_clean = _mask_inline_code(BARE_URL_RE.sub(" ", MD_LINK_TEXT_RE.sub(r"\1", pre_res)), " ")
        pre_chars = list(pre_clean)
        overview_prefixes: set[str] = set()
        for m in XREF_PLURAL_RE.finditer(pre_clean):
            items = _expand_xref_spec_ordered(canonical_xref_prefix(m.group(1)), m.group(2))
            if len(items) >= 3:
                overview_prefixes.update(p for p, _ in items)
                for k in range(m.start(), m.end()):
                    if pre_chars[k] != "\n":
                        pre_chars[k] = " "
        if overview_prefixes:
            combined_ordered = _extract_ordered_xrefs_from_text("".join(pre_chars) + "\n\n" + post_res)
            for pref in sorted(overview_prefixes):
                if pref not in out and pref in combined_ordered:
                    seq = combined_ordered[pref]
                    first_order = list(dict.fromkeys(seq))
                    if 1 in first_order:
                        post_ooo = first_appearance_out_of_order(seq)
                    else:
                        post_ooo = []
                        max_so_far = 0
                        for idx, n in enumerate(first_order):
                            if n < max_so_far:
                                post_ooo.append({"position": idx + 1, "cited": n, "expected": max_so_far + 1})
                            else:
                                max_so_far = n
                    if post_ooo:
                        out[pref] = post_ooo
    return out


def _split_heading_isolated_chunks(text: str) -> list[str]:
    """Keep `#` heading lines isolated from adjacent lines so multi-line xref regexes never jump from a heading into body prose."""
    chunks: list[str] = []
    buf: list[str] = []
    for ln in text.splitlines(keepends=True):
        if ln.lstrip().startswith("#"):
            if buf:
                chunks.append("".join(buf))
                buf = []
            chunks.append(ln)
        else:
            buf.append(ln)
    if buf:
        chunks.append("".join(buf))
    return chunks


def extract_xref_bases(text: str, strip_inline_code: bool = True) -> set[str]:
    """Extract canonical base targets (ignoring YAML/HTML comments/code fences/## References, keeping link labels)."""
    no_refs = strip_references_section(strip_yaml_frontmatter(text))
    clean = BARE_URL_RE.sub(" ", MD_LINK_TEXT_RE.sub(r"\1", CODE_FENCE_RE.sub(" ", no_refs)))
    if strip_inline_code:
        clean = _mask_inline_code(clean, " ")
    bases: set[str] = set()
    for chunk in _split_heading_isolated_chunks(clean):
        for pref, nums in _extract_ordered_xrefs_from_text(chunk, already_cleaned=True).items():
            for num in nums:
                bases.add(f"{pref} {num}")
    return bases


def _extract_leading_xrefs(lead: str, require_delim: bool = False) -> set[str]:
    """Extract canonical xref bases anchored at the start of a heading or caption lead-in (committing only on a valid terminal delimiter when `require_delim=True`)."""
    out: set[str] = set()
    terminated = not require_delim
    pos = 0
    while pos < len(lead):
        sub = lead[pos:]
        m = XREF_PLURAL_RE.match(sub) or XREF_SINGULAR_RE.match(sub)
        if not m:
            break
        after = sub[m.end():]
        pref, spec = _xref_match_parts(m)
        if require_delim:
            is_term = bool(
                re.match(
                    r"^(?:\*{1,3}|_{1,3})?(?:\s*[.:|—–\-]|\s*\([^)\n]{1,60}\)(?:\*{1,3}|_{1,3})?\s*(?:[.:|—–\-]|$)|$)",
                    after,
                )
            )
            is_cont = bool(
                re.match(
                    r"^(?:\*{1,3}|_{1,3})?\s*(?:,\s*and|\band|,|;)\s+(?:\*{1,3}|_{1,3})?(?:Extended(?:\s+Data)?|Supplementary|Supporting|Supp\.?|Table|Fig\.?|Figure|Note)\b",
                    after,
                    re.IGNORECASE,
                )
            )
            if not (is_term or is_cont):
                return set()
            _add_xref_spec(out, canonical_xref_prefix(pref), spec)
            if is_term:
                terminated = True
        else:
            _add_xref_spec(out, canonical_xref_prefix(pref), spec)
        pos += m.end()
        m_sep = re.match(r"^(?:\*{1,3}|_{1,3})?\s*(?:,\s*and|\band|,|;)\s+(?:\*{1,3}|_{1,3})?", lead[pos:])
        if not m_sep:
            break
        if require_delim:
            terminated = False
        pos += m_sep.end()
    return out if terminated else set()


def _normalize_supp_def_lead(lead: str) -> str:
    """Normalize uppercase, `ED`, or Supporting/Extended-Data definition lead-ins (incl. paired `A and B` forms)."""
    sep = r"(^|(?:,\s*and|\band|,|;)\s+(?:\*{1,3}|_{1,3})?)"
    s = re.sub(
        rf"{sep}(?:Supplementary|Supporting|Supp\.?)\s+(Notes?|Tables?|Figs?\.?|Figures?)\b",
        lambda m: f"{m.group(1)}Supplementary {m.group(2).capitalize()}",
        lead,
        flags=re.IGNORECASE,
    )
    s = re.sub(
        rf"{sep}(?:Extended\s+Data|ED)\s+(Tables?|Figs?\.?|Figures?)\b",
        lambda m: f"{m.group(1)}Extended Data {m.group(2).capitalize()}",
        s,
        flags=re.IGNORECASE,
    )
    return re.sub(
        rf"{sep}(Tables?|Notes?|Figs?\.?|Figures?)(?=\s+S\d+\b)",
        lambda m: f"{m.group(1)}{m.group(2).capitalize()}",
        s,
        flags=re.IGNORECASE,
    )


_SUPP_TABLES_INDEX_HEADING_RE = re.compile(
    r"^(?:Supplementary|Supporting)\s+Tables?\s+(?:Index|List|Summary|Descriptions?|Legends?|Inventory|Overview|Captions?)\b",
    re.IGNORECASE,
)


def _extract_defined_supp_targets(supp_text: str) -> set[str]:
    """
    Extract Supplement targets actually defined by section headings (`#`–`######`),
    emphasis caption lead-ins (`**Supplementary Table 1.**`, `***Figure S1.***`, `_Table S1._`,
    `___Table S1.___`, `[**Table S1**](#t1).`, `> **Supplementary Table 1.**`), or itemized
    external-workbook `Supplementary Table` entries inside a `## Supplementary Tables Index`
    (or List/Summary/Descriptions/Legends/Inventory/Overview/Captions) section, ignoring prose
    overviews, `*`/`-` TOC bullets outside table-index sections, code fences, tables, and embedded
    References. Falls back to plain-text caption lead-ins (`Supplementary Table 1: ...`) ONLY when
    no `##`–`######` subheadings or emphasis/heading targets exist.
    """
    clean = strip_references_section(strip_yaml_frontmatter(supp_text))
    defined: set[str] = set()
    plain_defined: set[str] = set()
    has_sub_heading = False
    fence_char: str | None = None
    in_tables_index_sec = False
    tables_index_lvl = 0
    tables_index_itemized = False
    tables_index_heading_fallback: set[str] = set()

    def _flush_tables_index() -> None:
        nonlocal in_tables_index_sec, tables_index_lvl, tables_index_itemized, tables_index_heading_fallback
        if in_tables_index_sec and not tables_index_itemized and tables_index_heading_fallback:
            defined.update(tables_index_heading_fallback)
        in_tables_index_sec = False
        tables_index_lvl = 0
        tables_index_itemized = False
        tables_index_heading_fallback = set()

    for ln in clean.splitlines():
        s = ln.strip()
        is_fence, fence_char = _fence_toggle(ln, fence_char)
        if is_fence or fence_char is not None or not s:
            continue
        mh = re.match(r"^(#{1,6})\s+(.+?)\s*$", s)
        if mh:
            lvl = len(mh.group(1))
            if in_tables_index_sec and lvl <= tables_index_lvl:
                _flush_tables_index()
            if lvl >= 2:
                has_sub_heading = True
            hdr = MD_LINK_TEXT_RE.sub(r"\1", mh.group(2))
            lead = re.sub(r"^[/*_\s]+", "", hdr)
            lead = re.sub(r"^\d+(?:\.\d+)*\.?\s+", "", lead)
            lead = re.sub(r"^[*_\s]+", "", lead)
            defined.update(_extract_leading_xrefs(_normalize_supp_def_lead(lead), require_delim=False))
            if lvl in (2, 3) and _SUPP_TABLES_INDEX_HEADING_RE.match(lead):
                _flush_tables_index()
                in_tables_index_sec = True
                tables_index_lvl = lvl
                tables_index_itemized = False
                hdr_plain = re.sub(r"[`*_]", "", lead)
                hdr_norm = re.sub(
                    r"\b(?:Supplementary|Supporting|Supp\.?)\s+(Tables?)\b",
                    lambda m: f"Supplementary {m.group(1).capitalize()}",
                    hdr_plain,
                    flags=re.IGNORECASE,
                )
                tables_index_heading_fallback = {
                    x for x in extract_xref_bases(hdr_norm) if x.startswith("Supplementary Table ")
                }
            continue
        s_unq = re.sub(r"^(?:>\s*)+", "", s)
        if not s_unq:
            continue
        if in_tables_index_sec:
            if LIST_ITEM_RE.match(ln) or LIST_ITEM_RE.match(s_unq):
                item_txt = re.sub(r"^\s*(?:[-*+]|\d+\.)\s+", "", s_unq)
                item_txt = MD_LINK_TEXT_RE.sub(r"\1", item_txt)
                item_txt = re.sub(r"`", "", item_txt)
                item_txt = re.sub(r"^[*_\s]+", "", item_txt)
                tbl_hits = {
                    x
                    for x in _extract_leading_xrefs(_normalize_supp_def_lead(item_txt), require_delim=True)
                    if x.startswith("Supplementary Table ")
                }
                if tbl_hits:
                    defined.update(tbl_hits)
                    tables_index_itemized = True
                continue
            if s_unq.startswith("|"):
                if not _GFM_SEP_RE.match(s_unq):
                    cells = _split_unescaped_pipes(s_unq)
                    if cells:
                        col1 = MD_LINK_TEXT_RE.sub(r"\1", cells[0].strip())
                        col1 = re.sub(r"`", "", col1)
                        col1 = re.sub(r"^[*_\s]+", "", col1).rstrip("*_ \t")
                        tbl_hits = {
                            x
                            for x in _extract_leading_xrefs(_normalize_supp_def_lead(col1), require_delim=True)
                            if x.startswith("Supplementary Table ")
                        }
                        if tbl_hits:
                            defined.update(tbl_hits)
                            tables_index_itemized = True
                continue
        if s_unq.startswith("|") or LIST_ITEM_RE.match(ln) or LIST_ITEM_RE.match(s_unq):
            continue
        if re.match(r"^\[(?:\*{1,3}|_{1,3})(?!\s)", s_unq):
            s_unq = MD_LINK_TEXT_RE.sub(r"\1", s_unq)
        mb = re.match(r"^(?:\*{1,3}|_{1,3})(?!\s)(.+)$", s_unq)
        if mb:
            cap = MD_LINK_TEXT_RE.sub(r"\1", mb.group(1))
            defined.update(_extract_leading_xrefs(_normalize_supp_def_lead(cap), require_delim=True))
            continue
        if not has_sub_heading:
            plain_defined.update(_extract_leading_xrefs(_normalize_supp_def_lead(s_unq), require_delim=True))
    _flush_tables_index()
    return defined if (defined or has_sub_heading) else plain_defined


def _extract_defined_supp_targets_from_source(supp: list[tuple[str, str]] | str) -> set[str]:
    if isinstance(supp, str):
        return _extract_defined_supp_targets(supp)
    defined: set[str] = set()
    for _, txt in supp:
        defined.update(_extract_defined_supp_targets(txt))
    return defined


def find_missing_supp_targets(
    bases: set[str],
    supp_text: list[tuple[str, str]] | str | None,
    require_figs: bool = False,
    require_ed_figs: bool = False,
    require_ed_tables: bool = False,
    draft_defined: set[str] | None = None,
) -> list[str]:
    if supp_text is None:
        return []
    defined = _extract_defined_supp_targets_from_source(supp_text)
    supp_has_figs = require_figs or any(lbl.startswith("Supplementary Fig.") for lbl in defined)
    supp_has_ed_figs = require_ed_figs or any(lbl.startswith("Extended Data Fig.") for lbl in defined)
    supp_has_ed_tables = require_ed_tables or any(lbl.startswith("Extended Data Table") for lbl in defined)
    all_defined = defined | (draft_defined or set())
    missing = []
    for lbl in sorted(bases):
        is_supp_target = (
            lbl.startswith("Supplementary Table")
            or lbl.startswith("Supplementary Note")
            or (supp_has_figs and lbl.startswith("Supplementary Fig."))
            or (supp_has_ed_figs and lbl.startswith("Extended Data Fig."))
            or (supp_has_ed_tables and lbl.startswith("Extended Data Table"))
        )
        if is_supp_target and lbl not in all_defined:
            missing.append(lbl)
    return missing


_SUPP_NOTE_DEF_HEADING_RE = re.compile(
    r"^[ \t]{0,3}(#{1,4})\s+(?:\*{1,3}|_{1,3})?(?:\d+(?:\.\d+)*\.?\s+)?(?:\*{1,3}|_{1,3})?"
    r"(?i:(?:(?:Supplementary|Supporting|Supp\.?)\s+Note\s+S?|Note\s+S))(\d+)(?!\.\d)\b(.*)$"
)
_SUPP_NOTE_INLINE_NORM_RE = re.compile(
    r"\b(?:(?:Supplementary|Supporting|Supp\.?)\s+Notes?\s+S?|Notes?\s+S)\d+\b",
    re.IGNORECASE,
)


def _extract_supp_note_body_map(supp: list[tuple[str, str]] | str) -> dict[str, tuple[str, str]]:
    """Map canonical `Supplementary Note S?N` -> `(norm_title, norm_body)` across Supplement text(s)."""
    texts = [supp] if isinstance(supp, str) else [txt for _, txt in supp]
    out: dict[str, tuple[str, str]] = {}
    for txt in texts:
        clean = strip_yaml_frontmatter(txt)
        lines = clean.splitlines(keepends=True)
        fence_char: str | None = None
        all_headings: list[tuple[int, int]] = []
        note_blocks: list[tuple[int, int, str, str]] = []
        for idx, raw in enumerate(lines):
            s = raw.rstrip("\r\n")
            toggled, fence_char = _fence_toggle(s, fence_char)
            if toggled or fence_char is not None:
                continue
            mh = re.match(r"^[ \t]{0,3}(#{1,6})\s+", s)
            if mh:
                all_headings.append((idx, len(mh.group(1))))
            mn = _SUPP_NOTE_DEF_HEADING_RE.match(s)
            if mn:
                lvl = len(mn.group(1))
                # Canonicalize without S prefix or leading zeros to match extract_xref_bases() (`Supplementary Note 3`)
                label = f"Supplementary Note {int(mn.group(2))}"
                rest = mn.group(3).strip()
                note_blocks.append((idx, lvl, label, rest))
        for st, lvl, label, rest in note_blocks:
            en = len(lines)
            for h_idx, h_lvl in all_headings:
                if h_idx > st and h_lvl <= lvl:
                    en = h_idx
                    break
            title_clean = _clean_heading_text(re.sub(r"\s+#+\s*$", "", rest))
            norm_title = re.sub(r"\s+", " ", re.sub(r"^[\s:.\-—–|]+", "", title_clean)).strip().lower()
            raw_body = "".join(lines[st + 1 : en])
            norm_body = re.sub(r"\s+", " ", _SUPP_NOTE_INLINE_NORM_RE.sub("SUPP_NOTE_REF", raw_body)).strip().lower()
            out.setdefault(label, (norm_title, norm_body))
    return out


def _supp_note_fp_matches(old_fp: tuple[str, str], new_fp: tuple[str, str], level: int) -> bool:
    ot, ob = old_fp
    nt, nb = new_fp
    if level == 0:
        return bool(ob) and ob == nb
    if level == 1:
        return len(ot) >= 4 and ot == nt
    o_toks = set(re.findall(r"[a-z0-9]{3,}", f"{ot} {ob}"))
    n_toks = set(re.findall(r"[a-z0-9]{3,}", f"{nt} {nb}"))
    return len(o_toks) >= 5 and (len(o_toks & n_toks) / len(o_toks)) >= 0.60


def _dropped_xref_set_with_note_bijection(
    old_set: set[str],
    new_set: set[str],
    old_note_map: dict[str, tuple[str, str]],
    new_note_map: dict[str, tuple[str, str]],
) -> set[str]:
    old_notes = {x for x in old_set if x.startswith("Supplementary Note ")}
    new_notes = {x for x in new_set if x.startswith("Supplementary Note ")}
    dropped = (old_set - old_notes) - new_set
    if not old_notes:
        return dropped
    if not old_note_map or not new_note_map:
        return dropped | (old_notes - new_notes)

    same_unchanged: set[str] = set()
    for lbl in sorted(old_notes & new_notes):
        if lbl not in old_note_map or lbl not in new_note_map:
            same_unchanged.add(lbl)
        elif any(_supp_note_fp_matches(old_note_map[lbl], new_note_map[lbl], lvl) for lvl in (0, 1, 2)):
            same_unchanged.add(lbl)

    unmatched_old = [x for x in sorted(old_notes - same_unchanged) if x in old_note_map]
    avail_new = [x for x in sorted(new_notes - same_unchanged) if x in new_note_map]
    still_missing_from_map = [x for x in sorted(old_notes - same_unchanged) if x not in old_note_map and x not in new_notes]
    dropped.update(still_missing_from_map)

    consumed_new: set[str] = set()
    for lvl in (0, 1, 2):
        next_old: list[str] = []
        for o_lbl in unmatched_old:
            hit = next((n_lbl for n_lbl in avail_new if _supp_note_fp_matches(old_note_map[o_lbl], new_note_map[n_lbl], lvl)), None)
            if hit is not None:
                avail_new.remove(hit)
                consumed_new.add(hit)
            else:
                next_old.append(o_lbl)
        unmatched_old = next_old

    for o_lbl in unmatched_old:
        if o_lbl not in new_notes or o_lbl in consumed_new:
            dropped.add(o_lbl)
    return dropped


def check_xrefs(
    old_text: str,
    new_text: str,
    supp_text: list[tuple[str, str]] | str | None,
    old_supp_text: list[tuple[str, str]] | str | None = None,
    old_supp_is_new: bool = False,
    archive_text: str | None = None,
) -> dict:
    old_bases = extract_xref_bases(old_text)
    new_bases = extract_xref_bases(new_text)
    old_body_bases = extract_xref_bases("\n\n".join(p for _, p in body_lines_with_numbers(old_text)))
    new_body_bases = extract_xref_bases("\n\n".join(p for _, p in body_lines_with_numbers(new_text)))
    old_narr_paras = iter_paragraphs(old_text, body_only=True, skip_heading_re=_POST_METHODS_NON_NARRATIVE_RE)
    new_narr_paras = iter_paragraphs(new_text, body_only=True, skip_heading_re=_POST_METHODS_NON_NARRATIVE_RE)
    old_narr_bases = extract_xref_bases("\n\n".join(p for _, p in old_narr_paras))
    new_narr_bases = extract_xref_bases("\n\n".join(p for _, p in new_narr_paras))

    old_note_map = (
        _extract_supp_note_body_map(old_supp_text)
        if (old_supp_text is not None and supp_text is not None and not old_supp_is_new)
        else {}
    )
    new_note_map = (
        _extract_supp_note_body_map(supp_text)
        if (old_note_map and supp_text is not None)
        else {}
    )

    # Catch body-only drops masked by Methods/Legends, narrative+Methods drops masked by Legends, and full-file drops,
    # reconciling valid --renumber-supp-notes swaps/compactions via Note heading/body bijection when --old-supp + --supp are provided.
    dropped_bases = sorted(
        _dropped_xref_set_with_note_bijection(old_body_bases, new_body_bases, old_note_map, new_note_map)
        | _dropped_xref_set_with_note_bijection(old_narr_bases, new_narr_bases, old_note_map, new_note_map)
        | _dropped_xref_set_with_note_bijection(old_bases, new_bases, old_note_map, new_note_map)
    )
    archived_xrefs: list[str] = []
    if dropped_bases and archive_text:
        arch_bases = extract_xref_bases(archive_text)
        arch_note_map = _extract_supp_note_body_map(archive_text)
        still_dropped: list[str] = []
        for x in dropped_bases:
            if x.startswith("Supplementary Note ") and x in old_note_map and new_note_map:
                # Reconcile Supplementary Notes strictly by Note fingerprint against `new_note_map`
                # or pasted Note sections in `archive_text`, so renumbering Note 1 -> Note 3 in
                # `CUT_FINDINGS.md` can never falsely rescue an accidentally dropped old Note 3.
                in_arch = any(
                    ax in new_note_map and any(_supp_note_fp_matches(old_note_map[x], new_note_map[ax], lvl) for lvl in (0, 1, 2))
                    for ax in arch_bases
                    if ax.startswith("Supplementary Note ")
                )
                if not in_arch and arch_note_map:
                    in_arch = any(
                        any(_supp_note_fp_matches(old_note_map[x], afp, lvl) for lvl in (0, 1, 2))
                        for afp in arch_note_map.values()
                    )
                if not in_arch and x in arch_bases and x not in new_note_map:
                    in_arch = True
            else:
                in_arch = x in arch_bases
            if in_arch:
                archived_xrefs.append(x)
            else:
                still_dropped.append(x)
        dropped_bases = still_dropped
    old_draft_defined = _extract_defined_supp_targets(old_text) if supp_text is not None else set()
    new_draft_defined = _extract_defined_supp_targets(new_text) if supp_text is not None else set()
    if old_supp_is_new:
        old_missing = find_missing_supp_targets(old_bases, supp_text, draft_defined=old_draft_defined)
        old_had_figs = False
        old_had_ed_figs = False
        old_had_ed_tables = False
    else:
        old_supp_ref = old_supp_text if old_supp_text is not None else supp_text
        old_missing = find_missing_supp_targets(old_bases, old_supp_ref, draft_defined=old_draft_defined)
        old_def = _extract_defined_supp_targets_from_source(old_supp_ref) if old_supp_ref is not None else set()
        old_had_figs = any(lbl.startswith("Supplementary Fig.") for lbl in old_def)
        old_had_ed_figs = any(lbl.startswith("Extended Data Fig.") for lbl in old_def)
        old_had_ed_tables = any(lbl.startswith("Extended Data Table") for lbl in old_def)
    new_missing = find_missing_supp_targets(
        new_bases,
        supp_text,
        require_figs=old_had_figs,
        require_ed_figs=old_had_ed_figs,
        require_ed_tables=old_had_ed_tables,
        draft_defined=new_draft_defined,
    )
    old_ooo_xrefs = find_out_of_order_xrefs(old_text, paras=old_narr_paras)
    new_ooo_xrefs = find_out_of_order_xrefs(new_text, paras=new_narr_paras)

    return {
        "old_refs": len(old_bases),
        "new_refs": len(new_bases),
        "dropped_figure_or_supp_refs": dropped_bases,
        "archived_in_cut": archived_xrefs,
        "old_missing_supp_targets": old_missing,
        "missing_supp_targets": new_missing,
        "old_out_of_order_xrefs": old_ooo_xrefs,
        "out_of_order_xrefs": new_ooo_xrefs,
    }


def _clean_for_acronyms(text: str) -> str:
    """Strip YAML/comments/code fences/## References and mask images & inline code preserving offsets and line numbers."""
    t = strip_references_section(strip_yaml_frontmatter(text))
    t = CODE_FENCE_RE.sub(lambda m: "\n" * m.group(0).count("\n"), t)
    t = MD_IMAGE_RE.sub(lambda m: " " * len(m.group(0)), t)
    t = MD_LINK_TEXT_RE.sub(r"\1", t)
    return _mask_inline_code(t, " ", preserve_len=True)


_ACR_STOPWORDS = frozenset({
    "a", "an", "the", "of", "in", "on", "to", "for", "by", "with", "from", "at",
    "as", "and", "or", "is", "are", "was", "were", "be", "this", "that", "these",
    "those", "its", "their", "our", "each", "all", "into", "over", "via", "per",
    "we", "they", "it",
})


def _match_letter_seq(
    prev_words: list[str],
    base: str,
    letters: list[str],
    min_c_inits: int,
) -> bool:
    """Greedy left-to-right scan preferring word initials over internal letters."""
    span = max(len(letters) + 4, 8)
    for start_wi, sw in enumerate(prev_words):
        if len(prev_words) - start_wi > span or not sw.startswith(letters[0]):
            continue
        if sw in _ACR_STOPWORDS:
            is_the = sw == "the" and len(letters) >= 4
            is_latin_in = sw == "in" and start_wi + 1 < len(prev_words) and prev_words[start_wi + 1] in ("situ", "vitro", "vivo", "silico")
            if not (is_the or is_latin_in):
                continue
        wi, ci, c_inits, last_wi = start_wi, 0, 0, start_wi
        matched = True
        for li, ch in enumerate(letters):
            found = False
            for wj in range(wi + (1 if ci > 0 else 0), len(prev_words)):
                if prev_words[wj][0] == ch:
                    if prev_words[wj] not in _ACR_STOPWORDS:
                        c_inits += 1
                    wi, ci, last_wi, found = wj, 1, wj, True
                    break
            if not found and li > 0 and not (base.isupper() and len(letters) <= 2):
                pos = prev_words[wi].find(ch, ci)
                if pos != -1:
                    ci, last_wi, found = pos + 1, wi, True
            if not found:
                matched = False
                break
        if matched and c_inits >= min_c_inits and last_wi >= len(prev_words) - 2:
            return True
    return False


def _matches_expansion(
    prev_words: list[str],
    base: str,
    allow_transposition: bool = True,
    raw_prev_words: list[str] | None = None,
) -> bool:
    """Lightweight advisory check that `base` plausibly abbreviates the preceding phrase."""
    content = [w for w in prev_words if w not in _ACR_STOPWORDS]
    if not content:
        return False
    local = content[-6:]
    parts = [p.lower() for p in re.split(r"[-/]", base) if len(p) >= 2]
    # Allow compound sub-part matches (`Protenix-MSA` -> `protenix`) and strictly longer prefix expansions
    # (`probabilistic (PROB)`, plus pure-def 3-letter prefixes like `European (EUR)`, `African (AFR)`,
    # `alternate-allele (ALT)`), while rejecting verbatim exact-token echoes (`PHROG ... (PHROG)`).
    if len(parts) >= 2 and any(len(p) >= 4 and any(w.startswith(p) for w in local) for p in parts):
        return True
    base_low = base.lower()
    if len(base_low) >= 4 and any(w.startswith(base_low) and len(w) > len(base_low) for w in local):
        return True
    if (
        allow_transposition
        and len(base_low) == 3
        and base_low not in _ACR_STOPWORDS
        and any(w.startswith(base_low) and len(w) > 3 for w in local[-2:])
    ):
        return True
    base_letters = re.sub(r"([A-Z]{2,4})/\1$", r"\1", base)
    letters = [ch.lower() for ch in base_letters if ch.isalpha()]
    if not letters:
        return False
    if _match_letter_seq(prev_words, base, letters, min(len(letters), 2)):
        return True
    # Guarded pure-def 3-letter rules for:
    # (a) 2 consecutive content-word initials + implied 3rd suffix letter (`promoter-like (PLS)`), and
    # (b) capitalized single-word proper-noun demonym (`Yoruba (YRI)`).
    if allow_transposition and base.isupper() and len(letters) == 3:
        if len(content) >= 2 and content[-2][0] == letters[0] and content[-1][0] == letters[1]:
            return True
        if raw_prev_words:
            last_raw = raw_prev_words[-1]
            last_low = last_raw.lower()
            if (
                len(last_raw) >= 4
                and last_raw[0].isupper()
                and last_raw[1:].islower()
                and last_low not in _ACR_STOPWORDS
                and last_low[0] == letters[0]
                and letters[1] not in "aeiou"
                and letters[1] in last_low[1:]
            ):
                return True
    # Allow 1 adjacent-letter transposition for >=4-letter pure `(ACR)` definitions
    # (e.g., `Prokaryotic Virus Remote Homologous Groups (PHROG)` via `H`/`R` swap),
    # requiring high content-word-initial coverage (>=75%, min 3) so false positives stay blocked.
    if allow_transposition and len(letters) >= 4:
        strict_inits = max(3, (len(letters) * 3 + 3) // 4)
        for ti in range(len(letters) - 1):
            if letters[ti] == letters[ti + 1]:
                continue
            swapped = list(letters)
            swapped[ti], swapped[ti + 1] = swapped[ti + 1], swapped[ti]
            if _match_letter_seq(prev_words, base, swapped, strict_inits):
                return True
    return False


def extract_defined_acronyms(text: str) -> dict[str, int]:
    """Return acronym -> earliest character offset for advisory acronym checks."""
    clean = _clean_for_acronyms(text)
    defs: dict[str, int] = {}
    for m in ACR_DEF_RE.finditer(clean):
        acr = m.group(1)
        if len(acr) < 2:
            continue
        if sum(1 for c in acr if c.isupper()) < 2 and not re.search(r"[a-z]-?[A-Z]", acr):
            continue
        prefix = re.split(r"[.!?;\)\]]|\n[ \t]*\n", clean[max(0, m.start() - 130):m.start()])[-1]
        if not re.search(r"[A-Za-z]+(?:[\s\-]+\d+)?[*_\"'”’]*\s*$", prefix):
            continue
        if len(acr) >= 4:
            base = re.sub(r"(?:ases|s)$", "", acr)
        elif len(acr) == 3 and acr.endswith("s") and acr[-2].isupper():
            base = acr[:-1]
        else:
            base = acr
        echo_tokens = {acr, base}
        if sum(1 for c in base if c.isupper()) >= 2:
            echo_tokens.add(base + "s")
            if acr.endswith("s") and len(acr) >= 3:
                echo_tokens.add(acr[:-1])
        raw_prev_words = [
            part
            for tok in re.findall(r"[A-Za-z]+", prefix)
            if tok not in echo_tokens
            for part in re.split(r"(?<=[a-z])(?=[A-Z])", tok)
            if part
        ][-12:]
        prev_words = [w.lower() for w in raw_prev_words]
        is_pure_def = bool(re.match(r"[\)\]]", clean[m.end() :]))
        if prev_words and _matches_expansion(
            prev_words,
            base,
            allow_transposition=is_pure_def,
            raw_prev_words=raw_prev_words,
        ):
            defs.setdefault(acr, m.start())
    return defs


def acr_variants(acr: str) -> list[str]:
    out = [acr]
    if acr.endswith("s") and not acr.endswith("ss") and (len(acr) >= 4 or (len(acr) == 3 and acr[-2].isupper())):
        out.append(acr[:-1])
    return out


def acr_usage_variants(acr: str) -> list[str]:
    """Usage variants for bare-prose lookups: includes plural `ACRs` for singular-defined acronyms (`SNP` -> `SNPs`)."""
    out = acr_variants(acr)
    if not acr.endswith("s") and len(acr) >= 2 and acr[-1].isalnum():
        out.append(acr + "s")
    return out


_HTML_ANY_TAG_RE = re.compile(
    r"</?(?:a|abbr|b|blockquote|br|caption|cite|code|col|colgroup|dd|del|details|div|dl|dt|em|figcaption|figure|font|h[1-6]|hr|i|img|ins|kbd|li|mark|ol|p|pre|q|s|samp|section|small|span|strong|sub|summary|sup|table|tbody|td|tfoot|th|thead|tr|tt|u|ul|var)"
    r"(?:\s+[A-Za-z_:][A-Za-z0-9_.:-]*(?:\s*=\s*(?:\"[^\"\n]*\"|'[^'\n]*'|[^\s\"'=<>`\n]+))?)*\s*/?>",
    re.IGNORECASE,
)
_HTML_ENTITY_RE = re.compile(r"&(?:[A-Za-z][A-Za-z0-9]{1,12}|#\d{1,6}|#x[0-9A-Fa-f]{1,6});")
_AUTHOR_ADVISORY_RE = re.compile(r"\[AUTHOR\s+ADVISORY(?:[^\[\]]|\[[^\[\]]*\])*\]", re.IGNORECASE)
_EDITORIAL_PLACEHOLDER_RE = re.compile(
    r"\[(?:AUTHOR(?:\s+TO\s+[A-Z]+)?|TODO|TBD|FIXME|INSERT|PLACEHOLDER)\b(?:[^\[\]]|\[[^\[\]]*\])*\]",
    re.IGNORECASE,
)


def _mask_non_acronym_markup(text: str, preserve_len: bool = False) -> str:
    """Mask template tokens, HTML tags/entities, `[AUTHOR ADVISORY...]`, and editorial placeholders (optionally preserving char offsets)."""
    pats = (TEMPLATE_TOKEN_RE, _HTML_ANY_TAG_RE, _HTML_ENTITY_RE, _AUTHOR_ADVISORY_RE, _EDITORIAL_PLACEHOLDER_RE)
    if not preserve_len:
        out = text
        for pat in pats:
            out = pat.sub(" ", out)
        return out
    buf = list(text)
    for pat in pats:
        for m in pat.finditer(text):
            for k in range(m.start(), m.end()):
                if buf[k] != "\n":
                    buf[k] = " "
    return "".join(buf)


_LIST_DEF_CUE_RE = re.compile(
    r"\b(?:denotes?|stands?\s+for|abbreviates?|subscripts?|acronyms?|abbreviations?)\b",
    re.IGNORECASE,
)


def _acr_boundary_re(acr: str) -> re.Pattern[str]:
    pat_parts = [re.escape(v) for v in acr_usage_variants(acr)]
    return re.compile(rf"(?<![A-Za-z0-9_])(?:{'|'.join(pat_parts)})(?![A-Za-z0-9_])")


def find_used_before_defined(text: str, defs: dict[str, int]) -> list[dict]:
    """Flag acronyms used bare in prose earlier than their earliest parenthetical definition."""
    clean = _clean_for_acronyms(text)
    kept_lines = {i for i, _ in _iter_prose_lines(clean, body_only=True, skip_non_body_headings=False)}
    masked_lines = []
    for idx, ln in enumerate(clean.splitlines(keepends=True), 1):
        if idx in kept_lines:
            masked_lines.append(ln)
        else:
            eol = "\r\n" if ln.endswith("\r\n") else ("\n" if ln.endswith("\n") else "")
            masked_lines.append(" " * (len(ln) - len(eol)) + eol)
    masked = _mask_non_acronym_markup(_mask_code_and_math("".join(masked_lines)), preserve_len=True)

    skip_short = {
        "OR", "ID", "NO", "IN", "AT", "US", "AM", "PM", "IS", "IT", "AS", "TO",
        "OF", "ON", "BY", "AI", "ML", "DNA", "RNA", "GC", "TM", "3D", "SE", "SD", "CI",
    }
    issues = []
    for acr, def_pos in sorted(defs.items()):
        if any(v in skip_short for v in acr_variants(acr)):
            continue
        def_pos = min(defs[v] for v in acr_usage_variants(acr) if v in defs)
        pat = _acr_boundary_re(acr)
        for m in pat.finditer(masked):
            # Ignore acronym suffixes embedded inside capitalized proper tool names (e.g. `ToolX-MSA`)
            if m.start() > 0 and masked[m.start() - 1] == "-":
                if re.search(r"[A-Z][A-Za-z0-9]*-$", masked[max(0, m.start() - 30):m.start()]):
                    continue
            if m.start() + 5 < def_pos:
                # Ignore self-referencing expansion phrases immediately preceding `(ACR)`, e.g.
                # `the WASP2 allele-specific pipeline (WASP2)` (<=45 chars), or explicit list definitions
                # `Subscripts hf, CR1, ... denote cluster-robust (CR1)` (<=95 chars, same sentence only)
                between = clean[m.end():def_pos]
                span_len = def_pos - m.start()
                if not re.search(r"[.!?;:]|\n[ \t]*\n", between):
                    if span_len <= 45:
                        continue
                    pre_win = clean[max(0, m.start() - 30):m.start()]
                    sent_start_part = re.split(r"[.!?;:]|\n[ \t]*\n", pre_win)[-1]
                    sent_prefix = sent_start_part + clean[m.start():def_pos]
                    if span_len <= 95 and _LIST_DEF_CUE_RE.search(sent_prefix):
                        continue
                first_line = clean[:m.start()].count("\n") + 1
                def_line = clean[:def_pos].count("\n") + 1
                issues.append({"acronym": acr, "first_used_line": first_line, "defined_line": def_line})
            break
    return issues


def extract_one_off_acronyms(text: str, defs: dict[str, int] | None = None) -> list[dict]:
    """Return newly defined non-universal acronyms used < 3 times total in prose (cognitive-load bloat advisory)."""
    if defs is None:
        defs = extract_defined_acronyms(text)
    if not defs:
        return []
    clean = _clean_for_acronyms(text)
    one_offs: list[dict] = []
    for acr in sorted(defs.keys()):
        if any(v in UNIVERSAL_COMPBIO_ACRONYMS for v in acr_variants(acr)):
            continue
        uses = len(_acr_boundary_re(acr).findall(clean))
        if uses < 3:
            one_offs.append({"acronym": acr, "uses": uses})
    return one_offs


# Inside math spans ONLY: strip unspaced LaTeX macro double-brace args (`\hat{{y}}`, `\frac{{a}}{{b}}`, `\frac{1}{{n}}`, `\mathrm{{kg}}`)
# and 1-char / signed-int sub/superscripts (`x_{{i}}`, `10^{{-5}}`) while preserving spaced binary-op placeholders (`\approx {{val}}`,
# `\le {{p_cut}}`, `\pm {{sd}}`) and multi-char script placeholders (`10^{{exp}}`, `n_{{cohort}}`).
_LATEX_MATH_CMD_BRACE_RE = re.compile(
    r"\\[A-Za-z]+(?:\[[^\]\n]*\])?(?:\{\{[^{}\n]*\}\}|\{[^{}\n]*\})+"
)
_LATEX_MATH_SCRIPT_BRACE_RE = re.compile(
    r"[_^]\{\{(?:[A-Za-z]|[-+]?\d+)\}\}"
)


def _strip_code_and_latex_braces_for_templates(text: str, strip_yaml_and_fences: bool = True) -> str:
    """Mask fenced/inline code outside math and strip LaTeX double-brace syntax inside `$...$`/`$$...$$` math."""
    cleaned = CODE_FENCE_RE.sub(" ", strip_yaml_frontmatter(text)) if strip_yaml_and_fences else text
    events = _scan_code_and_math(cleaned)
    if not events:
        return cleaned
    out: list[str] = []
    pos = 0
    for st, en, kind in events:
        out.append(cleaned[pos:st])
        if kind == "code":
            out.append(" " * (en - st))
        else:
            seg = _LATEX_MATH_CMD_BRACE_RE.sub(" ", cleaned[st:en])
            out.append(_LATEX_MATH_SCRIPT_BRACE_RE.sub(" ", seg))
        pos = en
    out.append(cleaned[pos:])
    return "".join(out)


def extract_template_tokens(text: str) -> Counter[str]:
    """Extract all `{{placeholder}}` template tokens outside YAML, HTML comments, and fenced/inline code (keeping math-embedded placeholders like `$n = {{n_total}}$` while ignoring LaTeX `\\hat{{y}}` / `\\frac{{a}}{{b}}`)."""
    cleaned = _strip_code_and_latex_braces_for_templates(text, strip_yaml_and_fences=True)
    return Counter(m.group(0) for m in TEMPLATE_TOKEN_RE.finditer(cleaned))


def check_template_tokens(
    old_text: str,
    new_text: str,
    old_supp_files: list[tuple[str, str]] | None = None,
    supp_files: list[tuple[str, str]] | None = None,
    old_supp_is_new: bool = False,
    old_archive_files: list[tuple[str, str]] | None = None,
    archive_files: list[tuple[str, str]] | None = None,
) -> dict:
    """
    Verify zero dropped, mutated, or fabricated `{{placeholder}}` tokens.
    When `old_supp_files` is omitted (read-only `--supp`, e.g. paper-polish), compare draft tokens
    directly (including repeated occurrence counts) so deletions from `draft.template.md` cannot be
    masked by identical tokens in `--supp`. When `--old-supp` is provided (or `old_supp_is_new=True`),
    verify bundle-wide conservation, track partial occurrence drops, and ensure no structural macro
    (`{{compfig:...}}`) is dropped from the draft itself unless archived in `--archive`.
    """
    old_draft = extract_template_tokens(old_text)
    new_draft = extract_template_tokens(new_text)
    arch_toks = Counter()
    for _, txt in (archive_files or []):
        arch_toks.update(extract_template_tokens(txt))
    old_arch_toks = Counter()
    for _, txt in (old_archive_files or []):
        old_arch_toks.update(extract_template_tokens(txt))

    partial_dropped: list[dict] = []
    if old_supp_files is None and not old_supp_is_new:
        old_all = old_draft
        new_all = new_draft
        dropped = sorted(set(old_all.keys()) - set(new_all.keys()))
        for tok in sorted(old_all.keys()):
            if 0 < new_all[tok] < old_all[tok]:
                arch_gain = max(0, arch_toks[tok] - old_arch_toks[tok])
                if new_all[tok] + arch_gain < old_all[tok]:
                    partial_dropped.append({
                        "token": tok,
                        "old_count": old_all[tok],
                        "new_count": new_all[tok],
                        "draft_zeroed": False,
                    })
    else:
        old_all = Counter(old_draft)
        for _, txt in (old_supp_files or []):
            old_all.update(extract_template_tokens(txt))
        new_all = Counter(new_draft)
        for _, txt in (supp_files or []):
            new_all.update(extract_template_tokens(txt))
        dropped_set = set(old_all.keys()) - set(new_all.keys())
        # Never allow a structural macro (`{{compfig:...}}`, `{{fig:...}}`, `{{table:...}}`) to vanish from draft
        old_draft_struct = {t for t in old_draft if _STRUCTURAL_TEMPLATE_TOKEN_RE.match(t)}
        new_draft_struct = {t for t in new_draft if _STRUCTURAL_TEMPLATE_TOKEN_RE.match(t)}
        dropped = sorted(dropped_set | (old_draft_struct - new_draft_struct))
        dropped_all_set = set(dropped)
        for tok in sorted(old_all.keys()):
            if tok in dropped_all_set:
                continue
            if new_all[tok] < old_all[tok]:
                arch_gain = max(0, arch_toks[tok] - old_arch_toks[tok])
                if new_all[tok] + arch_gain < old_all[tok]:
                    partial_dropped.append({
                        "token": tok,
                        "old_count": old_all[tok],
                        "new_count": new_all[tok],
                        "draft_zeroed": bool(old_draft[tok] > 0 and new_draft[tok] == 0),
                    })

    allowed_old = set(old_all.keys()) | set(old_arch_toks.keys())
    novel = sorted((set(new_all.keys()) | set(arch_toks.keys())) - allowed_old)

    def _is_newly_archived(tok: str) -> bool:
        if old_archive_files is None:
            return tok in arch_toks
        return arch_toks[tok] > old_arch_toks[tok]

    archived_in_cut = [t for t in dropped if _is_newly_archived(t)]
    dropped = [t for t in dropped if not _is_newly_archived(t)]

    return {
        "has_template_tokens": bool(old_all or new_all or arch_toks),
        "old_unique": len(old_all),
        "new_unique": len(new_all),
        "old_total": sum(old_all.values()),
        "new_total": sum(new_all.values()),
        "dropped_tokens": dropped,
        "partial_dropped_tokens": partial_dropped,
        "archived_in_cut": archived_in_cut,
        "novel_tokens": novel,
    }


_UNDEF_ACR_ALLOWLIST = UNIVERSAL_COMPBIO_ACRONYMS | frozenset({
    "III", "VII", "VIII", "XII",
    "ATP", "ADP", "AMP", "GTP", "GDP", "GMP", "NAD", "NADH", "NADP", "FAD",
    "PBS", "EDTA", "SDS", "PAGE", "DMSO", "DTT", "BSA", "HEPES", "TRIS",
    "PFU", "CFU", "MOI", "ANI", "AAI", "CDS", "UTR", "PAM", "PAE", "IPTM", "PLDDT",
    "BWA", "MMSEQS", "ENCODE", "TCGA", "GTEX", "EGFR", "KRAS", "PTEN", "MYC", "TNF", "IFN",
    "EMBL", "EBI", "NIH", "NSF", "ERC", "DOE", "DARPA", "WHO", "FDA", "CDC",
    "GPL", "MIT", "BSD", "HTTP", "HTTPS", "SSH", "SQL", "XML", "HTML", "YAML",
    "ANOVA", "MANOVA", "AIC", "BIC", "MSE", "RMSE", "MAE", "MAP", "MLE", "MAPK", "NLL", "ELBO",
    "SVM", "KNN", "ICA", "SVD", "FFT", "ROC", "PRC", "MCC",
    "GFP", "RFP", "YFP", "CFP", "DAPI", "FITC", "HRP",
    "PFAM", "KEGG", "COG", "SRA", "GEO", "ENA",
    "TPU", "SSD", "HDD", "VRAM", "FLOP", "FLOPS", "POSIX",
    "JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC",
    "FIG", "FIGS", "SUPP", "REF", "REFS", "TAB", "EQS",
    "ALL", "ANY", "NOT", "AND", "THE", "FOR", "YES", "NEW", "OLD", "MAX", "MIN", "AVG", "STD", "SUM",
    "PASS", "FAIL", "WARN", "NOTE", "TODO", "TBD", "FIXME", "CHECK", "MAIN",
    "STAR", "CARS", "FAIR", "DOME", "PRISMA", "ARRIVE", "STROBE", "TRIPOD",
    "TEST", "DATA", "CODE", "FILE", "LINE", "SIZE", "TYPE", "NAME",
})


def extract_undefined_acronyms(text: str, defs: dict[str, int]) -> list[dict]:
    """Flag bare all-caps 3–6 letter acronyms in body prose never parenthetically defined (advisory only)."""
    def_variants: set[str] = set()
    for a in defs:
        def_variants.update(acr_usage_variants(a))
    body_text = "\n\n".join(p for _, p in body_lines_with_numbers(text))
    if not body_text:
        return []
    clean = _mask_code_and_math(BARE_URL_RE.sub(" ", MD_LINK_TEXT_RE.sub(r"\1", body_text)))
    # Exclude template placeholders (`{{BENCH}}`), HTML tags/entities (`<SUP>`, `&NBSP;`), and `[AUTHOR ADVISORY...]`
    clean = _mask_non_acronym_markup(clean, preserve_len=False)
    counts: Counter[str] = Counter()
    for m in re.finditer(r"(?<![A-Za-z0-9_\-])([A-Z]{3,6}s?)(?![A-Za-z0-9_\-])", clean):
        tok = m.group(1)
        base = tok[:-1] if (tok.endswith("s") and len(tok) >= 4) else tok
        if base in _UNDEF_ACR_ALLOWLIST or tok in _UNDEF_ACR_ALLOWLIST:
            continue
        if tok in def_variants or base in def_variants:
            continue
        counts[base] += 1
    return [{"acronym": acr, "uses": cnt} for acr, cnt in sorted(counts.items(), key=lambda x: (-x[1], x[0]))]


def check_acronyms(old_text: str, new_text: str) -> dict:
    old_defs = extract_defined_acronyms(old_text)
    new_defs = extract_defined_acronyms(new_text)
    new_def_variants = set()
    for a in new_defs:
        new_def_variants.update(acr_variants(a))
    new_clean = _clean_for_acronyms(new_text)

    lost_definitions = []
    for acr in sorted(set(old_defs) - set(new_defs)):
        if any(v in new_def_variants for v in acr_variants(acr)):
            continue
        if _acr_boundary_re(acr).search(new_clean):
            lost_definitions.append(acr)

    old_used_before = find_used_before_defined(old_text, old_defs)
    used_before = find_used_before_defined(new_text, new_defs)
    one_offs = extract_one_off_acronyms(new_text, new_defs)
    undef_acros = extract_undefined_acronyms(new_text, new_defs)

    return {
        "old_defined_count": len(old_defs),
        "new_defined_count": len(new_defs),
        "lost_definitions_still_used": lost_definitions,
        "old_used_before_defined": old_used_before,
        "used_before_defined": used_before,
        "one_off_acronyms": one_offs,
        "undefined_acronyms": undef_acros,
    }


_NON_MARKUP_STAR_RE = re.compile(
    r"(?:"
    r"(?:(?<=[¹²³⁴⁵⁶⁷⁸⁹%✓✗✔✘†‡])(\*{1,3})|(?<=\x00)(\*)|(?<!\*)\b(?:[A-Za-z]{1,2}\d+|\d+(?:\.\d+)?(?:[eE][-+]?\d+)?)(\*{1,3})|(?<![\w*])[A-Za-z](\*))(?=[\s,.;:)\]/=\-]|$)"
    r"|(?<=[A-Z0-9])(\*)(?=\d+(?![0-9*]))"
    r"|(?<![\w*])[A-Za-z](\*)(?=[A-Za-z][A-Za-z0-9]*(?=[\s);:\]]|$|\.(?!\w)))"
    r"|(?:^|(?<=[\(\s,;]))(\*{1,3})(?=[\)\s,;:]|$)"
    r")"
)


def _strip_non_markup_stars(text_s: str) -> str:
    """
    Linear-time parity-aware exemption for scientific stars (`Jones²*`, `0.42*`, `P < 0.01**`,
    `0.001***`, `1.2e5***`, `d2*`, `T2*`, `| *** |`, `0.0001 ***`, `x*`, `x*/y*`, `x*=0.5`,
    `HLA-B*27`, `CYP2D6*4`, `O(n*log n)`, `N*k`): strips a candidate star run ONLY when
    preceding bold/italic counts are even, so closing markup like `*Figure 1*`, `*P < 0.05*`,
    `**20%**`, `*R²*`, `**P < 0.01**`, `d*N/dS*`, `p*K_a*`, `K*d,app*`, `P*adj-BH*`, `n*log*`,
    and `A*27*` stays balanced.
    """
    out_parts: list[str] = []
    last = 0
    prior_bold = 0
    prior_italic = 0
    for m in _NON_MARKUP_STAR_RE.finditer(text_s):
        grp_idx = next(i for i in range(1, 8) if m.group(i) is not None)
        star_start, star_end = m.start(grp_idx), m.end(grp_idx)
        seg = text_s[last:star_start]
        for r in re.finditer(r"\*+", seg):
            rl = r.end() - r.start()
            prior_bold += rl // 2
            prior_italic += rl % 2
        k = star_end - star_start
        bold_add, italic_add = k // 2, k % 2
        if grp_idx == 7:
            ok = prior_bold % 2 == 0 and prior_italic % 2 == 0
        else:
            ok = (bold_add == 0 or prior_bold % 2 == 0) and (italic_add == 0 or prior_italic % 2 == 0)
        out_parts.append(seg)
        if not ok:
            out_parts.append(text_s[star_start:star_end])
            prior_bold += bold_add
            prior_italic += italic_add
        last = star_end
    out_parts.append(text_s[last:])
    return "".join(out_parts)


_CURRENCY_AT_RE = re.compile(
    r"\$(?:[1-9]\d{0,2}(?:,\d{3}){1,6}|\d+)(?:\.\d+)?(?!(?:\.\d|,\d{3}|\d))(?:[kKMBT])?"
    r"(?=[\s,.;:)\]\–\-—/\*+?!\"”'’]|$)"
)
_CURRENCY_PREV_OK_RE = re.compile(r"(?:^|[\s(\[—–\-+/≈~\"“'‘\*:<>≤≥]|(?:US|USD|CA|CAD|AU|AUD|NZ|HK|SG))$")
_MATH_BARE_FUNCS = frozenset({
    "sqrt", "log", "ln", "exp", "sin", "cos", "tan", "csc", "sec", "cot",
    "sinh", "cosh", "tanh", "asin", "acos", "atan", "atan2", "min", "max", "abs",
    "sign", "sgn", "norm", "rank", "mean", "var", "cov", "std", "corr", "prob",
    "logit", "expit", "argmax", "argmin", "softmax", "sigmoid", "inf", "sup", "lim",
    "mod", "det", "dim", "deg", "gcd", "arg", "tr",
    "alpha", "beta", "gamma", "delta", "epsilon", "zeta", "eta", "theta", "iota",
    "kappa", "lambda", "mu", "nu", "xi", "pi", "rho", "sigma", "tau", "phi", "chi", "psi", "omega",
})
_UNESCAPED_DOLLAR2_RE = re.compile(r"(?<!\\)(?:\\\\)*\$\$")
_DISPLAY_MATH_AT_RE = re.compile(r"\$\$[\s\S]+?(?<!\\)(?:\\\\)*\$\$")
_INLINE_SINGLE_CODE_RE = re.compile(r"(?<!`)`[^`\n]+`(?!`)")


def _inline_code_spans(text: str) -> list[tuple[int, int]]:
    """Return non-overlapping (start, end) spans of single-line CommonMark inline code spans in strict O(N) time."""
    if "`" not in text:
        return []
    spans: list[tuple[int, int]] = []
    runs_by_len: dict[int, list[tuple[int, int]]] = {}
    all_runs: list[tuple[int, int, int, bool]] = []

    def _flush_line() -> None:
        if not all_runs:
            return
        pos_idx: dict[int, int] = {k: 0 for k in runs_by_len}
        cursor = -1
        for rs, _, rlen, escaped in all_runs:
            if rs < cursor or escaped:
                continue
            lst = runs_by_len.get(rlen)
            if not lst:
                continue
            p = pos_idx.get(rlen, 0)
            while p < len(lst) and lst[p][0] <= rs:
                p += 1
            pos_idx[rlen] = p
            if p < len(lst):
                _, ce = lst[p]
                spans.append((rs, ce))
                cursor = ce
                pos_idx[rlen] = p + 1
        runs_by_len.clear()
        all_runs.clear()

    i = 0
    n = len(text)
    while i < n:
        ch = text[i]
        if ch == "\n":
            _flush_line()
            i += 1
            continue
        if ch == "`":
            bs = 0
            b = i - 1
            while b >= 0 and text[b] == "\\":
                bs += 1
                b -= 1
            escaped = (bs % 2 == 1)
            j = i
            while j < n and text[j] == "`":
                j += 1
            rlen = j - i
            runs_by_len.setdefault(rlen, []).append((i, j))
            if escaped and rlen >= 2:
                all_runs.append((i + 1, j, rlen - 1, False))
            else:
                all_runs.append((i, j, rlen, escaped))
            i = j
            continue
        i += 1
    _flush_line()
    return spans


def _mask_inline_code(text: str, repl: str = " ", preserve_len: bool = False) -> str:
    """Replace CommonMark inline code spans (single- and multi-backtick, honoring escaped `\\``) using O(N) `_inline_code_spans`."""
    spans = _inline_code_spans(text)
    if not spans:
        return text
    out: list[str] = []
    last = 0
    for cs, ce in spans:
        out.append(text[last:cs])
        out.append((repl * (ce - cs)) if preserve_len else repl)
        last = ce
    out.append(text[last:])
    return "".join(out)


def _count_display_math_delims(s: str) -> int:
    """Count unescaped `$$` display-math delimiters on one line outside inline code spans."""
    if "$$" not in s:
        return 0
    return len(_UNESCAPED_DOLLAR2_RE.findall(_mask_inline_code(s, " ", preserve_len=True)))


def _math_delims_balanced(inner: str) -> bool:
    """Return True if `()`/`[]` nesting in `inner` closes cleanly (allowing half-open math intervals `[0, 1)`)."""
    depth = 0
    i = 0
    n = len(inner)
    while i < n:
        ch = inner[i]
        if ch == "\\" and i + 1 < n:
            i += 2
            continue
        if ch in "([":
            depth += 1
        elif ch in ")]":
            depth -= 1
            if depth < 0:
                return False
        i += 1
    return depth == 0


def _looks_like_currency_prose(inner: str) -> bool:
    """Return True if a digit-starting `$inner$` contains non-math prose words (`$50–100 per genome ... 12.4$`)."""
    stripped = re.sub(r"\\[A-Za-z]+", " ", inner)
    for _ in range(2):
        stripped = re.sub(r"\{[^{}]*\}", " ", stripped)
    words = [w for w in re.findall(r"(?<![A-Za-z])[a-z]{2,}(?![A-Za-z])", stripped) if w not in _MATH_BARE_FUNCS]
    return len(words) >= 2 or any(len(w) >= 4 for w in words)


def _match_inline_dollar_at(s: str, i: int, line_end: int) -> tuple[int, str] | None:
    """At unescaped `$` `i`, return `(end, 'math'|'curr')` or None without crossing `line_end`."""
    j = i + 1
    while j < line_end:
        if s[j] == "\\" and j + 1 < line_end:
            j += 2
            continue
        if s[j] == "$":
            break
        j += 1
    if j < line_end and s[j] == "$" and j > i + 1:
        inner = s[i + 1 : j]
        starts_digit = inner[0].isdigit()
        next_is_digit = j + 1 < line_end and s[j + 1].isdigit()
        if (
            not inner[0].isspace()
            and not inner[-1].isspace()
            and _math_delims_balanced(inner)
            and not (starts_digit and next_is_digit)
            and not (starts_digit and inner[-1] in "—–,;:/|-*+")
            and not (starts_digit and _looks_like_currency_prose(inner))
            and not ("`" in inner and _INLINE_SINGLE_CODE_RE.search(inner))
        ):
            return j + 1, "math"
    m_curr = _CURRENCY_AT_RE.match(s, i)
    if m_curr and _CURRENCY_PREV_OK_RE.search(s[max(0, i - 4) : i]):
        return m_curr.end(), "curr"
    return None


def _line_backtick_runs(text: str, line_start: int, line_end: int) -> dict[int, list[tuple[int, int]]]:
    """Index raw backtick runs `(start, end)` on `text[line_start:line_end]` by length in O(L) time."""
    by_len: dict[int, list[tuple[int, int]]] = {}
    j = line_start
    while j < line_end:
        if text[j] == "`":
            k = j + 1
            while k < line_end and text[k] == "`":
                k += 1
            by_len.setdefault(k - j, []).append((j, k))
            j = k
        else:
            j += 1
    return by_len


def _scan_code_and_math(text: str, include_currency: bool = False) -> list[tuple[int, int, str]]:
    """Single left-to-right pass returning `(start, end, kind)` for `'code'`, `'display_math'`, `'inline_math'` (and optional `'curr'`)."""
    if "`" not in text and "$" not in text:
        return []
    events: list[tuple[int, int, str]] = []
    i = 0
    n = len(text)
    line_start = 0
    line_end = text.find("\n")
    if line_end == -1:
        line_end = n
    line_bt_runs: dict[int, list[tuple[int, int]]] | None = None
    line_bt_pos: dict[int, int] = {}

    def _reset_line(pos: int) -> None:
        nonlocal line_start, line_end, line_bt_runs, line_bt_pos
        line_start = text.rfind("\n", 0, pos) + 1
        le = text.find("\n", pos)
        line_end = n if le == -1 else le
        line_bt_runs = None
        line_bt_pos = {}

    while i < n:
        ch = text[i]
        if ch == "\n":
            i += 1
            line_start = i
            le = text.find("\n", i)
            line_end = n if le == -1 else le
            line_bt_runs = None
            line_bt_pos = {}
            continue
        if ch == "\\" and i + 1 < n:
            if text[i + 1] == "\n":
                i += 1
                continue
            i += 2
            continue
        if ch == "`":
            k = i + 1
            while k < line_end and text[k] == "`":
                k += 1
            rlen = k - i
            if line_bt_runs is None:
                line_bt_runs = _line_backtick_runs(text, line_start, line_end)
            lst = line_bt_runs.get(rlen)
            if lst:
                p = line_bt_pos.get(rlen, 0)
                while p < len(lst) and lst[p][0] < k:
                    p += 1
                line_bt_pos[rlen] = p
                if p < len(lst):
                    _, ce = lst[p]
                    events.append((i, ce, "code"))
                    line_bt_pos[rlen] = p + 1
                    i = ce
                    continue
            i = k
            continue
        if ch == "$":
            if text.startswith("$$", i):
                dm = _DISPLAY_MATH_AT_RE.match(text, i)
                if dm:
                    events.append((i, dm.end(), "display_math"))
                    i = dm.end()
                    if i > line_end:
                        _reset_line(i)
                    continue
                i += 2
                continue
            hit = _match_inline_dollar_at(text, i, line_end)
            if hit is not None:
                end_i, kind = hit
                if kind == "math":
                    events.append((i, end_i, "inline_math"))
                elif include_currency:
                    events.append((i, end_i, "curr"))
                i = end_i
                continue
        i += 1
    return events


def _code_and_math_spans(text: str) -> list[tuple[int, int]]:
    """Return non-overlapping (start, end) spans for inline code, display `$$...$$`, and inline `$...$` math (ignoring currency)."""
    return [(st, en) for st, en, _ in _scan_code_and_math(text)]


def _mask_code_and_math(text: str, chars: str | None = None) -> str:
    """Mask inline code, display `$$...$$`, and inline `$...$` spans with spaces (preserving line offsets)."""
    cm_spans = _code_and_math_spans(text)
    if not cm_spans:
        return text
    buf = list(text)
    if chars is None:
        for cs, ce in cm_spans:
            for k in range(cs, ce):
                if buf[k] != "\n":
                    buf[k] = " "
    else:
        for cs, ce in cm_spans:
            for k in range(cs, ce):
                if buf[k] in chars:
                    buf[k] = " "
    return "".join(buf)


_EP_UNIT = (
    r"(?:%|°[CF]|\s?(?:%|pp|PFU|CFU|rpm|IU|min|hrs?|days?|wks?|yrs?|k?Da|[kMG]?Hz|[kMG]?Pa"
    r"|kb|Mb|Gb|bp|nt|aa|[kcdmunpfµμ]?mol|[kcdmunpfµμ][gLlmMsV]|[kMGT]B|[gLmMsVhKd]|°[CF]|[kKMB])"
    r"(?:/[A-Za-zµμ]{1,5})?)"
)
_EP_NUM = (
    r"(?:10(?:\^\{?[-+−–]?\d+\}?|[⁻⁺⁰¹²³⁴⁵⁶⁷⁸⁹]+)"
    r"|(?:\d+(?:,\d{3}){0,6}(?:\.\d+)?|\.\d+)(?:\s*[×xX]\s*10(?:\^\{?[-+−–]?\d+\}?|[⁻⁺⁰¹²³⁴⁵⁶⁷⁸⁹]+)|[eE][-+]?\d+)?)"
    rf"{_EP_UNIT}?"
)
_EP_EXPR = rf"(?:[-+−–]?{_EP_NUM}|[-+−–]?math{_EP_UNIT}?|[-+−–]?(?:∞|inf|Inf|INF))"
_HALF_OPEN_INTERVAL_LO_RE = re.compile(rf"\[{_EP_EXPR},\s*{_EP_EXPR}\)")
_HALF_OPEN_INTERVAL_HI_RE = re.compile(rf"\({_EP_EXPR},\s*{_EP_EXPR}\]")


def _check_markup_issues_in_span(span: str) -> list[str]:
    """Return list of unbalanced markup issue strings for a prose paragraph or Markdown table cell."""
    found: list[str] = []
    events = _scan_code_and_math(span, include_currency=True)
    out: list[str] = []
    bad_ticks = False

    def _process_outside(seg: str) -> None:
        nonlocal bad_ticks
        if "`" not in seg:
            out.append(seg)
            return
        k, m_len = 0, len(seg)
        while k < m_len:
            if seg[k] == "\\" and k + 1 < m_len and seg[k + 1] in ("\\", "`"):
                out.append(seg[k : k + 2] if seg[k + 1] == "\\" else "c")
                k += 2
                continue
            if seg[k] == "`":
                bad_ticks = True
            out.append(seg[k])
            k += 1

    last = 0
    for st, en, kind in events:
        _process_outside(span[last:st])
        out.append("c\x00" if kind == "code" else ("curr" if kind == "curr" else "math"))
        last = en
    _process_outside(span[last:])
    if bad_ticks:
        found.append("odd_backticks")
    no_math = MD_LINK_RE.sub("link", MD_IMAGE_RE.sub("img", "".join(out)))
    if _UNESCAPED_DOLLAR2_RE.search(no_math):
        found.append("unbalanced_display_math")
    no_math_iv = _HTML_TEN_SUP_RE.sub(lambda m: "10^" + m.group(1).replace("–", "-"), no_math)
    no_intervals = _HALF_OPEN_INTERVAL_HI_RE.sub(" ", _HALF_OPEN_INTERVAL_LO_RE.sub(" ", no_math_iv))
    if no_intervals.count("(") != no_intervals.count(")"):
        found.append(f"unbalanced_parens ({no_intervals.count('(')} vs {no_intervals.count(')')})")
    if no_intervals.count("[") != no_intervals.count("]"):
        found.append(f"unbalanced_brackets ({no_intervals.count('[')} vs {no_intervals.count(']')})")
    if no_math.count("{{") != no_math.count("}}"):
        found.append(f"unbalanced_template_braces ({no_math.count('{{')} vs {no_math.count('}}')})")
    no_bullet = re.sub(r"^\s*\*\s+", "", no_math)
    no_esc = no_bullet.replace("\\\\", "bs").replace(r"\*", "")
    no_sig = re.sub(r"(?<=/)\*(?=\.[A-Za-z0-9]+|/|\s|$)|(?<=\s)\*(?=/)", "", no_esc)
    no_sig = _strip_non_markup_stars(no_sig)
    runs = [len(m.group(0)) for m in re.finditer(r"\*+", no_sig)]
    bold_cnt = sum(k // 2 for k in runs)
    italic_cnt = sum(k % 2 for k in runs)
    if bold_cnt % 2 != 0:
        found.append(f"odd_bold_markers ({bold_cnt})")
    if italic_cnt % 2 != 0:
        found.append(f"odd_italic_markers ({italic_cnt})")
    return found


def _is_emphasis_markup_issue(item: dict) -> bool:
    iss = item.get("issue", "")
    return "odd_bold_markers" in iss or "odd_italic_markers" in iss


_UNESCAPED_PIPE_RE = re.compile(r"(?<!\\)(?:\\\\)*\|")
_ENDS_UNESCAPED_PIPE_RE = re.compile(r"(?<!\\)(?:\\\\)*\|$")
_GFM_SEP_RE = re.compile(r"^\|(?:\s*:?-{1,}:?\s*\|)*\s*:?-{1,}:?\s*\|?\s*$")


def _count_unescaped_pipes(s: str) -> int:
    return len(_UNESCAPED_PIPE_RE.findall(s))


def _count_row_cols_raw_and_cm(row_s: str) -> tuple[bool, int, int]:
    """Return `(has_trailing_pipe, raw_cols, cm_cols)` where `cm_cols` ignores `|` inside balanced inline code/math."""
    trailing = bool(_ENDS_UNESCAPED_PIPE_RE.search(row_s))
    raw_cols = _count_unescaped_pipes(row_s) - (1 if trailing else 0)
    cm_s = _mask_code_and_math(row_s, chars="|")
    cm_trailing = bool(_ENDS_UNESCAPED_PIPE_RE.search(cm_s))
    cm_cols = _count_unescaped_pipes(cm_s) - (1 if cm_trailing else 0)
    return trailing, raw_cols, cm_cols


def _split_unescaped_pipes(s: str, code_math_aware: bool = False) -> list[str]:
    """Split a Markdown table row into cell strings on unescaped `|` delimiters (preserving truncated trailing cells)."""
    scan_s = _mask_code_and_math(s, chars="|") if code_math_aware else s
    positions = [m.end() - 1 for m in _UNESCAPED_PIPE_RE.finditer(scan_s)]
    if not positions:
        return []
    cells = [s[positions[i] + 1:positions[i + 1]] for i in range(len(positions) - 1)]
    if not _ENDS_UNESCAPED_PIPE_RE.search(scan_s):
        tail = s[positions[-1] + 1:]
        if tail.strip():
            cells.append(tail)
    return cells


def _resolve_gfm_table_exp_cols(
    hdr_s: str,
    sep_s: str,
    body_rows: list[tuple[int, str]],
) -> tuple[bool, bool, int, int, int, str]:
    """
    Determine `(hdr_trailing, sep_trailing, hdr_eff, sep_cols, exp_cols, mismatch_target)` for a
    confirmed GFM pipe table, accounting for `|` inside balanced inline code/math spans when
    `raw_cols > sep_cols and cm_cols == sep_cols` and comparing majority body-row column counts
    whenever header and separator widths still disagree (`mismatch_target` is `'none'|'sep'|'hdr'`).
    """
    hdr_trailing, hdr_raw, hdr_cm = _count_row_cols_raw_and_cm(hdr_s)
    sep_trailing = bool(_ENDS_UNESCAPED_PIPE_RE.search(sep_s))
    sep_cols = _count_unescaped_pipes(sep_s) - (1 if sep_trailing else 0)
    hdr_eff = hdr_cm if (hdr_trailing and sep_trailing and hdr_raw > sep_cols and hdr_cm == sep_cols) else hdr_raw

    mismatch_target = "none"
    if hdr_trailing and sep_trailing:
        if hdr_eff == sep_cols:
            exp_cols = hdr_eff
        else:
            body_sep = 0
            body_hdr = 0
            for _, row_s in body_rows:
                r_tr, r_raw, r_cm = _count_row_cols_raw_and_cm(row_s)
                if not r_tr:
                    continue
                if r_raw == sep_cols or (r_raw > sep_cols and r_cm == sep_cols):
                    body_sep += 1
                if r_raw == hdr_eff or (r_raw > hdr_eff and r_cm == hdr_eff):
                    body_hdr += 1
            if body_sep > body_hdr:
                exp_cols = sep_cols
                mismatch_target = "hdr"
            else:
                exp_cols = hdr_eff
                mismatch_target = "sep"
    elif not hdr_trailing and sep_trailing:
        exp_cols = sep_cols
    elif hdr_trailing and not sep_trailing:
        exp_cols = hdr_eff
    else:
        exp_cols = max(hdr_eff, sep_cols)
    return hdr_trailing, sep_trailing, hdr_eff, sep_cols, exp_cols, mismatch_target


def _iter_gfm_tables(text: str) -> list[tuple[tuple[int, str], tuple[int, str], list[tuple[int, str]]]]:
    """Return confirmed GFM pipe tables outside code fences & $$ math as (header, sep, body_rows)."""
    tables: list[tuple[tuple[int, str], tuple[int, str], list[tuple[int, str]]]] = []
    clean = strip_yaml_frontmatter(text)
    fence_char: str | None = None
    in_display_math = False
    pending_header: tuple[int, str] | None = None
    cur_header: tuple[int, str] | None = None
    cur_sep: tuple[int, str] | None = None
    cur_body: list[tuple[int, str]] = []

    def flush_tbl() -> None:
        nonlocal cur_header, cur_sep, cur_body
        if cur_header is not None and cur_sep is not None:
            tables.append((cur_header, cur_sep, cur_body))
        cur_header, cur_sep, cur_body = None, None, []

    for idx, ln in enumerate(clean.splitlines(), 1):
        s = ln.strip()
        is_fence, fence_char = _fence_toggle(ln, fence_char)
        if is_fence or fence_char is not None:
            flush_tbl()
            pending_header = None
            continue
        if not s:
            in_display_math = False
            flush_tbl()
            pending_header = None
            continue
        dd_count = _count_display_math_delims(s)
        if in_display_math:
            if dd_count % 2 == 1:
                in_display_math = False
            continue
        if dd_count % 2 == 1 and not s.startswith("|"):
            in_display_math = True
            flush_tbl()
            pending_header = None
            continue
        if cur_header is None:
            if pending_header is not None and _GFM_SEP_RE.match(s):
                cur_header = pending_header
                cur_sep = (idx, s)
                cur_body = []
                pending_header = None
            elif s.startswith("|") and not _GFM_SEP_RE.match(s):
                pending_header = (idx, s)
            else:
                pending_header = None
        else:
            if s.startswith("|"):
                cur_body.append((idx, s))
            else:
                flush_tbl()
                pending_header = None
    flush_tbl()
    return tables


def _find_unbalanced_markup_with_fp(
    text: str,
    file_label: str | None = None,
    check_table_cells: bool = False,
    malformed_tbl_pairs: list[tuple[dict, tuple[str, str]]] | None = None,
) -> list[tuple[dict, tuple[str, str]]]:
    """Check balanced backticks, parens, brackets, bold `**`, and italic `*` per paragraph (and optionally confirmed GFM table cells)."""
    unbalanced: list[tuple[dict, tuple[str, str]]] = []
    for line_no, para in iter_paragraphs(text, body_only=False):
        fp_prefix = para[:60]
        for issue in _check_markup_issues_in_span(para):
            item: dict = {"line": line_no, "issue": issue}
            if file_label is not None:
                item["file"] = file_label
            unbalanced.append((item, (issue, fp_prefix)))

    if check_table_cells:
        tbl_pairs = (
            malformed_tbl_pairs
            if malformed_tbl_pairs is not None
            else _find_malformed_md_tables_with_fp(text, file_label=file_label)
        )
        malformed_rows = {item["line"] for item, _ in tbl_pairs}
        for (hdr_idx, hdr_s), (_sep_idx, sep_s), body_rows in _iter_gfm_tables(text):
            _, _, _, _, exp_cols, _ = _resolve_gfm_table_exp_cols(hdr_s, sep_s, body_rows)
            for idx, row_s in [(hdr_idx, hdr_s), *body_rows]:
                if idx in malformed_rows:
                    continue
                r_tr, r_raw, r_cm = _count_row_cols_raw_and_cm(row_s)
                use_cm = r_tr and r_raw > exp_cols and r_cm == exp_cols
                for cell in _split_unescaped_pipes(row_s, code_math_aware=use_cm):
                    c_s = cell.strip()
                    if not c_s:
                        continue
                    for issue in _check_markup_issues_in_span(c_s):
                        item = {"line": idx, "issue": f"table_cell:{issue}"}
                        if file_label is not None:
                            item["file"] = file_label
                        unbalanced.append((item, (f"table_cell:{issue}", c_s[:60])))
    return unbalanced


def _find_malformed_md_tables_with_fp(
    text: str,
    file_label: str | None = None,
) -> list[tuple[dict, tuple[str, str]]]:
    """Check GFM Markdown pipe tables (confirmed by separator row, outside code fences & $$ math) for column/truncation errors."""
    issues: list[tuple[dict, tuple[str, str]]] = []

    def add_tbl_issue(line_no: int, msg: str, row_s: str) -> None:
        item: dict = {"line": line_no, "issue": msg}
        if file_label is not None:
            item["file"] = file_label
        issues.append((item, (msg, row_s[:60])))

    for (hdr_idx, hdr_s), (sep_idx, sep_s), body_rows in _iter_gfm_tables(text):
        hdr_trailing, sep_trailing, hdr_eff, sep_cols, exp_cols, mismatch_target = _resolve_gfm_table_exp_cols(
            hdr_s, sep_s, body_rows
        )
        if not hdr_trailing:
            add_tbl_issue(hdr_idx, "malformed_md_table (missing trailing |)", hdr_s)
        if not sep_trailing:
            add_tbl_issue(sep_idx, "malformed_md_table (missing trailing |)", sep_s)
        if mismatch_target == "sep":
            add_tbl_issue(sep_idx, f"malformed_md_table ({sep_cols} cols vs {exp_cols})", sep_s)
        elif mismatch_target == "hdr":
            add_tbl_issue(hdr_idx, f"malformed_md_table ({hdr_eff} cols vs {exp_cols})", hdr_s)
        for idx, row_s in body_rows:
            r_tr, r_raw, r_cm = _count_row_cols_raw_and_cm(row_s)
            if not r_tr:
                add_tbl_issue(idx, "malformed_md_table (missing trailing |)", row_s)
            else:
                cols = r_cm if (r_raw > exp_cols and r_cm == exp_cols) else r_raw
                if cols != exp_cols:
                    add_tbl_issue(idx, f"malformed_md_table ({cols} cols vs {exp_cols})", row_s)
    return issues


def _diff_new_by_fp(
    old_pairs: list[tuple[dict, tuple[str, str]]],
    new_pairs: list[tuple[dict, tuple[str, str]]],
) -> list[dict]:
    """Return items in `new_pairs` whose fingerprint multiplicity exceeds `old_pairs`."""
    rem = Counter(fp for _, fp in old_pairs)
    newly: list[dict] = []
    for item, fp in new_pairs:
        if rem[fp] > 0:
            rem[fp] -= 1
        else:
            newly.append(item)
    return newly


def check_supp_integrity(
    old_supp: list[tuple[str, str]] | str | None,
    supp: list[tuple[str, str]] | str,
) -> dict:
    """Audit companion supplementary file(s) individually for unbalanced markup (incl. table cells) and malformed Markdown tables."""
    supp_files: list[tuple[str | None, str]] = (
        [(None, supp)] if isinstance(supp, str) else [(name, txt) for name, txt in supp]
    )
    if not supp_files or all(not txt for _, txt in supp_files):
        return {
            "markup_unbalanced": [],
            "new_markup_unbalanced": [],
            "malformed_tables": [],
            "new_malformed_tables": [],
        }
    multi = len(supp_files) > 1
    new_unbal_pairs: list[tuple[dict, tuple[str, str]]] = []
    new_tbl_pairs: list[tuple[dict, tuple[str, str]]] = []
    for name, txt in supp_files:
        lbl = name if (multi and name) else None
        tbl_p = _find_malformed_md_tables_with_fp(txt, file_label=lbl)
        new_tbl_pairs.extend(tbl_p)
        new_unbal_pairs.extend(
            _find_unbalanced_markup_with_fp(txt, file_label=lbl, check_table_cells=True, malformed_tbl_pairs=tbl_p)
        )

    if old_supp is not None:
        old_files: list[tuple[str | None, str]] = (
            [(None, old_supp)] if isinstance(old_supp, str) else [(name, txt) for name, txt in old_supp]
        )
        old_unbal_pairs: list[tuple[dict, tuple[str, str]]] = []
        old_tbl_pairs: list[tuple[dict, tuple[str, str]]] = []
        for _, txt in old_files:
            tbl_p = _find_malformed_md_tables_with_fp(txt)
            old_tbl_pairs.extend(tbl_p)
            old_unbal_pairs.extend(_find_unbalanced_markup_with_fp(txt, check_table_cells=True, malformed_tbl_pairs=tbl_p))
        newly_unbal = _diff_new_by_fp(old_unbal_pairs, new_unbal_pairs)
        newly_tbl = _diff_new_by_fp(old_tbl_pairs, new_tbl_pairs)
    else:
        newly_unbal = []
        newly_tbl = []
    return {
        "markup_unbalanced": [item for item, _ in new_unbal_pairs],
        "new_markup_unbalanced": newly_unbal,
        "malformed_tables": [item for item, _ in new_tbl_pairs],
        "new_malformed_tables": newly_tbl,
    }


def count_prose_spelling(word: str, prose: str) -> int:
    """Count word occurrences while skipping Title-Case proper nouns/surnames (`National Center`, `Anti-Defense`, `Gray et al.`)."""
    count = 0
    for m in re.finditer(rf"\b{word}\b", prose, re.IGNORECASE):
        tok = m.group(0)
        if tok[0].isupper():
            before = prose[max(0, m.start() - 40):m.start()]
            after = prose[m.end():m.end() + 18]
            if re.search(r"\b(?:[A-Z]|[a-z]{1,3}[A-Z])[A-Za-z0-9\-]*[ \t]+$", before):
                continue
            if re.search(r"\b[A-Z][A-Za-z0-9]*-$", before):
                continue
            # Surname citations like `Gray et al.`, `Gray (2024)`, and `Gray[1]` / `(Gray, 2024)`
            if re.match(r"(?:['’]s)?[ \t]*(?:et\s+al\.|\(\d{4}[a-z]?\))", after):
                continue
            if word.lower() in {"gray", "grey"} and (
                re.match(r"(?:['’]s)?[ \t]*\[\d", after)
                or (before.rstrip().endswith("(") and re.match(r",\s*\d{4}[a-z]?\)", after))
            ):
                continue
            # Mid-sentence proper institution like `the Center for Genomics` (not sentence-initial `Modeling of ...`)
            if before.strip() and not re.search(r"[.!?]\s*$", before) and re.match(r"[ \t]+(?:of|for)\b", after):
                continue
        count += 1
    return count


def _iter_prose_lines(
    text: str,
    body_only: bool = False,
    section_check: bool = False,
    skip_non_body_headings: bool = True,
) -> list[tuple[int, str]]:
    """Yield `(1-based line_no, raw_line)` outside code fences, fenced divs, display math, tables, non-body sections, and inline captions."""
    out: list[tuple[int, str]] = []
    fence_char: str | None = None
    skip_level: int | None = None
    div_depth = 0
    in_inline_non_body = False
    in_para = False
    in_blockquote = False
    in_display_math = False
    just_after_table = False
    eff_skip_re = REFERENCES_HEADING_RE if (body_only and section_check) else NON_BODY_HEADING_RE

    def reset_para() -> None:
        nonlocal in_inline_non_body, in_para, in_blockquote
        in_inline_non_body = False
        in_para = False
        in_blockquote = False

    raw_lines = text.splitlines()
    for i, ln in enumerate(raw_lines, 1):
        s_strip = ln.strip()
        is_fence, fence_char = _fence_toggle(ln, fence_char)
        if is_fence or fence_char is not None:
            in_display_math = False
            just_after_table = False
            reset_para()
            continue
        if body_only:
            in_div, div_depth = _fenced_div_step(s_strip, div_depth)
            if in_div:
                in_display_math = False
                just_after_table = False
                reset_para()
                continue
        elif FENCED_DIV_OPEN_RE.match(s_strip) or FENCED_DIV_CLOSE_RE.match(s_strip):
            # Even when body_only=False, fenced-div boundaries reset any unclosed `$$` inside the div
            in_display_math = False
            just_after_table = False
            reset_para()
            continue
        if not s_strip:
            in_display_math = False
            reset_para()
            continue
        dd_count = _count_display_math_delims(s_strip)
        if in_display_math:
            if dd_count % 2 == 1:
                in_display_math = False
            continue
        if dd_count % 2 == 1 and not s_strip.startswith("|"):
            in_display_math = True
            just_after_table = False
            reset_para()
            continue
        if body_only and dd_count >= 2 and s_strip.startswith("$$") and s_strip.endswith("$$") and len(s_strip) >= 4:
            just_after_table = False
            reset_para()
            continue
        if ln.lstrip().startswith("|"):
            reset_para()
            just_after_table = True
            continue
        if body_only:
            if skip_non_body_headings:
                is_h, skip_level = _update_skip_level(ln, skip_level, eff_skip_re)
                if is_h or s_strip.startswith("#"):
                    reset_para()
                    just_after_table = False
                    continue
                if skip_level is not None:
                    continue
            elif s_strip.startswith("#"):
                reset_para()
                just_after_table = False
                continue
            if not s_strip or _HR_RE.match(s_strip) or MD_REF_DEF_RE.match(ln) or s_strip.startswith("!["):
                reset_para()
                just_after_table = False
                continue
            if s_strip.startswith(">"):
                if not in_blockquote:
                    reset_para()
                    just_after_table = False
                    in_blockquote = True
            elif in_blockquote:
                reset_para()
            if LIST_ITEM_RE.match(ln):
                in_inline_non_body = False
                in_para = False
            s_unquoted = re.sub(r"^>\s?", "", s_strip)
            if not section_check and not in_para:
                if INLINE_NON_BODY_PARA_RE.match(s_unquoted):
                    in_inline_non_body = True
                    in_para = True
                    just_after_table = False
                    continue
                if just_after_table:
                    para_parts = [s_unquoted]
                    for j in range(i, len(raw_lines)):
                        nxt = raw_lines[j]
                        ns = nxt.strip()
                        if (
                            not ns
                            or ns.startswith(("#", "|", "![", ">"))
                            or _HR_RE.match(ns)
                            or MD_REF_DEF_RE.match(nxt)
                            or LIST_ITEM_RE.match(nxt)
                            or FENCED_DIV_OPEN_RE.match(ns)
                            or FENCED_DIV_CLOSE_RE.match(ns)
                            or _fence_toggle(nxt, None)[0]
                        ):
                            break
                        para_parts.append(ns)
                    if _is_table_footnote_para(" ".join(para_parts)):
                        in_inline_non_body = True
                        in_para = True
                        continue
                    just_after_table = False
            if in_inline_non_body:
                continue
            in_para = True
        out.append((i, ln))
    return out


def count_em_dashes_prose(text: str, body_only: bool = False, section_check: bool = False) -> tuple[int, list[int]]:
    clean = strip_references_section(strip_yaml_frontmatter(text))
    total = 0
    lines: list[int] = []
    for i, ln in _iter_prose_lines(clean, body_only=body_only, section_check=section_check):
        c = _mask_inline_code(ln, "").count("—")
        if c:
            total += c
            lines.append(i)
    return total, lines


_MAIN_FIG_LEGEND_HEADING_RE = re.compile(
    r"^(?:\d+(?:\.\d+)*\.?\s+)?(?:main\s+)?figure\s+legends?\b",
    re.IGNORECASE,
)
_NON_MAIN_LEGEND_HEADING_RE = re.compile(
    r"^(?:\d+(?:\.\d+)*\.?\s+)?(?:extended\s+data|supplementary|supporting|references|bibliography)\b",
    re.IGNORECASE,
)
_MAIN_FIG_LEGEND_SUBHEAD_RE = re.compile(
    r"^(?:Figure|Fig\.?)\s+(\d+)(?:\s*[.:|—–]|\s+-\s+|\s*$)",
    re.IGNORECASE,
)
_MAIN_FIG_LEGEND_EMPH_RE = re.compile(
    r"^(?:\*{1,3}|_{1,3})(?:Figure|Fig\.?)\s+(\d+)(?:\*{1,3}|_{1,3})?(?:\s*[.:|—–]|\s+-\s+)",
    re.IGNORECASE,
)
_MAIN_FIG_LEGEND_PLAIN_RE = re.compile(
    r"^(?:Figure|Fig\.?)\s+(\d+)(?:\s*[.:|—–]|\s+-\s+)",
    re.IGNORECASE,
)
_OTHER_DISPLAY_LEGEND_RE = re.compile(
    r"^(?:\*{1,3}|_{1,3})?(?:Extended\s+Data|ED|Supplementary|Supporting|Supp\.?)\s+(?:Figure|Fig\.?|Table|Note)\s+S?\d+"
    r"|^(?:\*{1,3}|_{1,3})?(?:Table)\s+S?\d+(?:\*{1,3}|_{1,3})?(?:\s*[.:|—–]|\s+-\s+)",
    re.IGNORECASE,
)
_ED_FIG_LEGEND_HEADING_RE = re.compile(
    r"^(?:\d+(?:\.\d+)*\.?\s+)?(?:extended\s+data|ed)(?:\s+(?:(?:figure\s+)?legends?|figures?)\b|\s*$)",
    re.IGNORECASE,
)
_NON_ED_LEGEND_HEADING_RE = re.compile(
    r"^(?:\d+(?:\.\d+)*\.?\s+)?(?:extended\s+data\s+tables?|ed\s+tables?|supplementary|supporting|references|bibliography)\b",
    re.IGNORECASE,
)
_ED_FIG_LEGEND_SUBHEAD_RE = re.compile(
    r"^(?:Extended\s+Data|ED)\s+(?:Figure|Fig\.?)\s+(\d+)(?:\s*[.:|—–]|\s+-\s+|\s*$)",
    re.IGNORECASE,
)
_ED_FIG_LEGEND_EMPH_RE = re.compile(
    r"^(?:\*{1,3}|_{1,3})(?:Extended\s+Data|ED)\s+(?:Figure|Fig\.?)\s+(\d+)(?:\*{1,3}|_{1,3})?(?:\s*[.:|—–]|\s+-\s+)",
    re.IGNORECASE,
)
_ED_FIG_LEGEND_PLAIN_RE = re.compile(
    r"^(?:Extended\s+Data|ED)\s+(?:Figure|Fig\.?)\s+(\d+)(?:\s*[.:|—–]|\s+-\s+)",
    re.IGNORECASE,
)
_OTHER_DISPLAY_FOR_ED_LEGEND_RE = re.compile(
    r"^(?:\*{1,3}|_{1,3})?(?:Extended\s+Data|ED)\s+Table\s+S?\d+"
    r"|^(?:\*{1,3}|_{1,3})?(?:Supplementary|Supporting|Supp\.?)\s+(?:Figure|Fig\.?|Table|Note)\s+S?\d+"
    r"|^(?:\*{1,3}|_{1,3})?(?:Figure|Fig\.?|Table)\s+S?\d+(?:\*{1,3}|_{1,3})?(?:\s*[.:|—–]|\s+-\s+)",
    re.IGNORECASE,
)


def _is_bold_only_legend_title(para: str) -> bool:
    """Return True if an inline Main/ED figure legend paragraph is solely an emphasis-wrapped title line with no trailing body prose."""
    s = para.strip()
    for delim in ("***", "___", "**", "__", "*", "_"):
        dlen = len(delim)
        if len(s) > 2 * dlen and s.startswith(delim) and s.endswith(delim):
            inner = s[dlen:-dlen]
            if inner and not inner[0].isspace() and not inner[-1].isspace() and delim not in inner:
                return True
    return False


def _check_figure_legends_impl(
    text: str,
    max_legend_words: int = 300,
    section_check: bool = False,
    *,
    kind: str = "main",
) -> dict:
    """Shared Main / Extended Data figure-legend word-count auditor (whitespace-delimited; 0 = advisory-only >300w)."""
    is_ed = kind == "ed"
    heading_re = _ED_FIG_LEGEND_HEADING_RE if is_ed else _MAIN_FIG_LEGEND_HEADING_RE
    excluded_re = _NON_ED_LEGEND_HEADING_RE if is_ed else _NON_MAIN_LEGEND_HEADING_RE
    subhead_re = _ED_FIG_LEGEND_SUBHEAD_RE if is_ed else _MAIN_FIG_LEGEND_SUBHEAD_RE
    emph_re = _ED_FIG_LEGEND_EMPH_RE if is_ed else _MAIN_FIG_LEGEND_EMPH_RE
    plain_re = _ED_FIG_LEGEND_PLAIN_RE if is_ed else _MAIN_FIG_LEGEND_PLAIN_RE
    other_re = _OTHER_DISPLAY_FOR_ED_LEGEND_RE if is_ed else _OTHER_DISPLAY_LEGEND_RE
    label_prefix = "Extended Data Fig." if is_ed else "Fig."

    clean = strip_yaml_frontmatter(text)
    soft_warn = max(1, max_legend_words - 25) if max_legend_words > 0 else 300
    legends: list[dict] = []
    crowded: list[dict] = []
    over_cap: list[dict] = []
    fence_char: str | None = None
    in_legend_sec = False
    in_excluded_sec = False
    seen_non_legend_content = False
    buf: list[str] = []
    start_line = 0
    # Active multi-paragraph legend: [fig_num, line_no, parts, allow_more_paras, inline_title_only]
    active: list | None = None

    def commit_active() -> None:
        nonlocal active
        if active is None:
            return
        fig_num, ln_no, parts, _, _ = active
        active = None
        full_text = " ".join(parts)
        ws_words = len(HTML_INLINE_TAG_RE.sub("", full_text).split())
        entry = {"figure": f"{label_prefix} {fig_num}", "line": ln_no, "words": ws_words}
        legends.append(entry)
        if max_legend_words > 0:
            if ws_words > max_legend_words:
                over_cap.append(entry)
            elif ws_words > soft_warn:
                crowded.append(entry)
        elif ws_words > 300:
            crowded.append(entry)

    def flush_para() -> None:
        nonlocal buf, start_line, active, in_legend_sec, seen_non_legend_content
        if not buf:
            return
        para = " ".join(buf)
        buf = []
        ln_no = start_line
        start_line = 0
        if in_excluded_sec:
            commit_active()
            return
        if other_re.match(para):
            commit_active()
            seen_non_legend_content = True
            return
        m = emph_re.match(para)
        if not m and (in_legend_sec or (section_check and not seen_non_legend_content)):
            m = plain_re.match(para)
        if m:
            if section_check and not seen_non_legend_content:
                in_legend_sec = True
            commit_active()
            fig_num = int(m.group(1))
            if in_legend_sec:
                active = [fig_num, ln_no, [para], True, False]
            elif _is_bold_only_legend_title(para):
                active = [fig_num, ln_no, [para], False, True]
            else:
                active = [fig_num, ln_no, [para], False, False]
                commit_active()
            return
        if active is not None:
            if active[3]:  # Inside dedicated legend section or ### Fig. K heading
                active[2].append(para)
                return
            if active[4]:  # Bold-only inline title followed by its immediate body paragraph
                active[2].append(para)
                commit_active()
                return
        seen_non_legend_content = True

    for idx, ln in enumerate(clean.splitlines(), 1):
        s = ln.strip()
        is_fence, fence_char = _fence_toggle(ln, fence_char)
        if is_fence or fence_char is not None:
            flush_para()
            commit_active()
            continue
        if not s:
            flush_para()
            continue
        mh = re.match(r"^[ \t]{0,3}(#{1,4})\s+(.+?)\s*$", ln)
        if mh:
            flush_para()
            commit_active()
            lvl = len(mh.group(1))
            sec = _clean_heading_text(mh.group(2))
            if lvl <= 2:
                in_excluded_sec = bool(excluded_re.match(sec))
                in_legend_sec = (not in_excluded_sec) and bool(heading_re.match(sec))
                if not in_legend_sec:
                    seen_non_legend_content = True
            elif not in_excluded_sec:
                m_sub = subhead_re.match(sec)
                if m_sub:
                    active = [int(m_sub.group(1)), idx, [sec], True, False]
                else:
                    seen_non_legend_content = True
            continue
        if FENCED_DIV_OPEN_RE.match(s) or FENCED_DIV_CLOSE_RE.match(s):
            flush_para()
            if FENCED_DIV_CLOSE_RE.match(s) and not in_legend_sec:
                commit_active()
            continue
        if s.startswith("#") or s.startswith("|") or _HR_RE.match(s) or MD_REF_DEF_RE.match(ln) or s.startswith("!["):
            flush_para()
            if s.startswith("#") or s.startswith("|") or _HR_RE.match(s):
                commit_active()
            continue
        if s.startswith(">"):
            s = re.sub(r"^(?:>\s?)+", "", s).strip()
            if not s:
                flush_para()
                continue
        if not buf:
            start_line = idx
        buf.append(s)
    flush_para()
    commit_active()
    return {
        "legends": legends,
        "crowded_276_300w": crowded,
        "over_300w": over_cap,
        "crowded": crowded,
        "over_cap": over_cap,
        "max_legend_words": max_legend_words,
        "soft_warn_words": soft_warn,
        "hard_cap": max_legend_words,
        "soft_warn_threshold": soft_warn,
    }


def check_main_figure_legends(
    text: str,
    max_legend_words: int = 300,
    section_check: bool = False,
) -> dict:
    """Audit Main figure legend word counts (whitespace-delimited) against `max_legend_words` (0 = advisory-only >300w)."""
    return _check_figure_legends_impl(text, max_legend_words=max_legend_words, section_check=section_check, kind="main")


def check_extended_data_figure_legends(
    text: str,
    max_legend_words: int = 0,
    section_check: bool = False,
) -> dict:
    """Audit Extended Data figure legend word counts (whitespace-delimited) against `max_legend_words` (0 = advisory-only >300w)."""
    return _check_figure_legends_impl(text, max_legend_words=max_legend_words, section_check=section_check, kind="ed")


def _find_author_advisory_leaks(text: str) -> list[dict]:
    """Detect literal `[AUTHOR ADVISORY...]` annotations accidentally left inside manuscript prose (single- or multi-line)."""
    clean = strip_yaml_frontmatter(text)
    masked = CODE_FENCE_RE.sub(lambda m: "\n" * m.group(0).count("\n"), clean)
    masked = _mask_inline_code(masked, " ", preserve_len=True)
    return [
        {
            "line": masked[: m.start()].count("\n") + 1,
            "snippet": re.sub(r"\s+", " ", m.group(0))[:90],
        }
        for m in _AUTHOR_ADVISORY_RE.finditer(masked)
    ]


def _classify_wordcap_heading(raw_heading: str) -> str:
    """Classify a Markdown heading for hard word-cap accounting (`abstract`, `intro`, `results`, `discussion`, `non_body`, `other`)."""
    h = _clean_heading_text(raw_heading)
    h = re.sub(r"^\d+(?:\.\d+)*\.?\s+", "", h).strip()
    hl = h.lower()
    if re.match(r"^(?:abstract|lay\s+summary|executive\s+summary|summary(?:\s+paragraph)?(?:\s*$|\s*[:—–-]))", hl):
        return "abstract"
    if re.match(r"^(?:introduction|background)\b", hl):
        return "intro"
    if re.match(r"^(?:results(?:\s+(?:and|&)\s+discussion)?|findings)\b", hl):
        return "results"
    if re.match(r"^(?:discussion(?:\s+(?:and|&)\s+conclusions?)?|conclusions?|summary\s+(?:and|&)\s+conclusions?)\b", hl):
        return "discussion"
    if (
        NON_BODY_HEADING_RE.match(h)
        or _EXACT_NON_BODY_SECTION_RE.match(h)
        or _DISPLAY_HEADING_RE.match(h)
        or re.match(r"^(?:experimental\s+procedures|key\s+resources\s+table)\b", hl)
    ):
        return "non_body"
    return "other"


def compute_section_word_counts(text: str) -> dict:
    """
    Compute prose word counts (`count_words` and whitespace `ws_words`) for:
    - `main_body`: Introduction + Results + Discussion prose (including unheaded *Nature* Intro ¶2..N inside Abstract)
    - `abstract`: Abstract/Summary prose (¶1 only when unheaded *Nature* Intro exists)
    """
    clean = strip_yaml_frontmatter(text)
    paras = iter_paragraphs(text, body_only=True, section_check=False)

    raw_headings: list[tuple[int, int, str, str]] = []
    fence_char: str | None = None
    for idx, ln in enumerate(clean.splitlines(), 1):
        is_fence, fence_char = _fence_toggle(ln, fence_char)
        if is_fence or fence_char is not None:
            continue
        m = re.match(r"^[ \t]{0,3}(#{1,3})\s+(.+?)\s*$", ln)
        if m:
            lvl = len(m.group(1))
            title = _clean_heading_text(m.group(2))
            raw_headings.append((idx, lvl, title, _classify_wordcap_heading(title)))

    has_h2 = any(lvl == 2 for _, lvl, _, _ in raw_headings)
    has_recognized_h1 = any(
        lvl == 1 and role in ("abstract", "intro", "results", "discussion", "non_body")
        for _, lvl, _, role in raw_headings
    )
    default_role = "frontmatter" if (has_h2 or has_recognized_h1) else "other"

    timeline: list[tuple[int, str]] = []
    seen_roles: set[str] = set()
    cur_sec_level: int | None = None
    cur_sec_role: str = default_role

    for line_no, lvl, title, role in raw_headings:
        if lvl == 1:
            if role in ("abstract", "intro", "results", "discussion", "non_body"):
                cur_sec_level = 1
                cur_sec_role = role
                seen_roles.add(role)
                timeline.append((line_no, role))
            else:
                cur_sec_level = None
                cur_sec_role = default_role
                timeline.append((line_no, cur_sec_role))
        elif lvl == 2:
            if cur_sec_level == 1 and _DISPLAY_HEADING_RE.match(title):
                timeline.append((line_no, "non_body"))
            elif cur_sec_level == 1 and role == "other":
                timeline.append((line_no, cur_sec_role))
            else:
                cur_sec_level = 2
                cur_sec_role = role
                seen_roles.add(role)
                timeline.append((line_no, role))
        else:  # lvl == 3
            if _DISPLAY_HEADING_RE.match(title) or _EXACT_NON_BODY_SECTION_RE.match(title):
                timeline.append((line_no, "non_body"))
            elif cur_sec_level is not None:
                timeline.append((line_no, cur_sec_role))
            elif role == "non_body":
                # Standalone prose subsection (e.g. `### Methods comparison of embeddings`)
                timeline.append((line_no, "other"))
            else:
                if role in ("abstract", "intro", "results", "discussion"):
                    seen_roles.add(role)
                timeline.append((line_no, role))

    abstract_paras: list[str] = []
    main_paras: list[str] = []
    other_paras: list[str] = []

    t_idx = 0
    for line_no, para in paras:
        while t_idx + 1 < len(timeline) and timeline[t_idx + 1][0] <= line_no:
            t_idx += 1
        p_role = timeline[t_idx][1] if (timeline and timeline[t_idx][0] <= line_no) else default_role
        if p_role == "abstract":
            abstract_paras.append(para)
        elif p_role in ("intro", "results", "discussion"):
            main_paras.append(para)
        elif p_role == "other":
            other_paras.append(para)

    has_intro = "intro" in seen_roles
    has_unheaded_intro = False
    if abstract_paras and not has_intro and len(abstract_paras) >= 2:
        has_unheaded_intro = True
        eff_abstract = [abstract_paras[0]]
        eff_main = abstract_paras[1:] + main_paras
    else:
        eff_abstract = abstract_paras
        eff_main = main_paras

    if not eff_main and not any(r in ("abstract", "intro", "results", "discussion") for r in seen_roles):
        eff_main = other_paras

    def _sum_counts(plist: list[str]) -> tuple[int, int]:
        cw = 0
        ws = 0
        for p in plist:
            clean_p = BARE_URL_RE.sub(" ", MD_LINK_TEXT_RE.sub(r"\1", p))
            cw += count_words(clean_p)
            ws += len(HTML_INLINE_TAG_RE.sub("", p).split())
        return cw, ws

    main_words, main_ws_words = _sum_counts(eff_main)
    abs_words, abs_ws_words = _sum_counts(eff_abstract)
    return {
        "main_words": main_words,
        "main_ws_words": main_ws_words,
        "abstract_words": abs_words,
        "abstract_ws_words": abs_ws_words,
        "has_unheaded_intro": has_unheaded_intro,
    }


def _build_word_caps(
    old_text: str,
    new_text: str,
    *,
    is_single_file_mode: bool,
    max_main_words: int,
    max_abstract_words: int,
    main_legends: dict,
    ed_legends: dict,
) -> dict:
    """Build structured hard word-cap status for Main body, Abstract, Main legends, and ED legends."""
    new_wc = compute_section_word_counts(new_text)
    old_wc = new_wc if is_single_file_mode else compute_section_word_counts(old_text)

    def _cap_entry(new_w: int, new_ws: int, old_w: int, cap: int, extra: dict | None = None) -> dict:
        over = bool(cap > 0 and new_w > cap)
        if not over:
            new_over = False
        elif is_single_file_mode:
            new_over = True
        else:
            new_over = bool(old_w <= cap or new_w > old_w)
        out: dict = {
            "words": new_w,
            "ws_words": new_ws,
            "cap": cap,
            "over_cap": over,
            "old_words": old_w,
            "new_over_cap": new_over,
        }
        if extra:
            out.update(extra)
        return out

    return {
        "main_body": _cap_entry(
            new_wc["main_words"],
            new_wc["main_ws_words"],
            old_wc["main_words"],
            max_main_words,
            {"has_unheaded_intro": new_wc["has_unheaded_intro"]},
        ),
        "abstract": _cap_entry(
            new_wc["abstract_words"],
            new_wc["abstract_ws_words"],
            old_wc["abstract_words"],
            max_abstract_words,
            {"has_unheaded_intro": new_wc["has_unheaded_intro"]},
        ),
        "main_legends": {
            "cap": main_legends.get("hard_cap", main_legends.get("max_legend_words", 0)),
            "over_cap": main_legends.get("over_cap", main_legends.get("over_300w", [])),
            "new_over_cap": main_legends.get("new_over_cap", main_legends.get("new_over_300w", [])),
        },
        "ed_legends": {
            "cap": ed_legends.get("hard_cap", ed_legends.get("max_legend_words", 0)),
            "over_cap": ed_legends.get("over_cap", ed_legends.get("over_300w", [])),
            "new_over_cap": ed_legends.get("new_over_cap", ed_legends.get("new_over_300w", [])),
        },
    }


def check_hygiene(
    old_text: str,
    new_text: str,
    is_preflight: bool = False,
    section_check: bool = False,
    max_legend_words: int = 300,
    max_ed_legend_words: int | None = None,
) -> dict:
    old_em, _ = count_em_dashes_prose(old_text, body_only=False)
    new_em, new_em_lines = count_em_dashes_prose(new_text, body_only=False)
    old_body_em, _ = count_em_dashes_prose(old_text, body_only=True, section_check=section_check)
    new_body_em, new_body_em_lines = count_em_dashes_prose(new_text, body_only=True, section_check=section_check)

    density = compute_density(new_text, section_check=section_check)
    old_density = density if is_preflight else compute_density(old_text, section_check=section_check)

    new_no_yaml = strip_yaml_frontmatter(new_text)
    base_prose = _mask_code_and_math(strip_non_prose(strip_references_section(new_no_yaml)))
    prose_only = BARE_URL_RE.sub(" ", _HTML_ANY_TAG_RE.sub(" ", base_prose))
    mixed_spelling = []
    for uk_forms, us_forms in UK_US_FAMILIES:
        uk_hits = [(w, count_prose_spelling(w, prose_only)) for w in uk_forms]
        us_hits = [(w, count_prose_spelling(w, prose_only)) for w in us_forms]
        n_uk = sum(c for _, c in uk_hits)
        n_us = sum(c for _, c in us_hits)
        if n_uk > 0 and n_us > 0:
            uk_lbl = "/".join(w for w, c in uk_hits if c > 0)
            us_lbl = "/".join(w for w, c in us_hits if c > 0)
            mixed_spelling.append({"uk": uk_lbl, "uk_count": n_uk, "us": us_lbl, "us_count": n_us})

    ai_hits = []
    spaced_en_cnt = 0
    spaced_en_lines: list[int] = []
    # Phrase-level AI tells & spaced en-dashes across joined body paragraphs (catches wrapped patterns without flagging
    # Methods/Legends/Refs or standard Markdown `---` section horizontal rules; audits full section prose when `section_check=True`).
    for line_no, para in iter_paragraphs(new_text, body_only=True, section_check=section_check):
        clean_p = _mask_inline_code(MD_LINK_RE.sub(" ", para), " ")
        for kind, pat in AI_TELL_PATTERNS:
            for m in pat.finditer(clean_p):
                ai_hits.append({"line": line_no, "kind": kind, "match": m.group(0)[:60]})
        c_en = _mask_inline_code(para, "code").count(" – ")
        if c_en:
            spaced_en_cnt += c_en
            spaced_en_lines.append(line_no)
    ai_hits.sort(key=lambda x: x["line"])

    old_tbl_pairs = _find_malformed_md_tables_with_fp(old_text)
    new_tbl_pairs = _find_malformed_md_tables_with_fp(new_text)
    old_unbal_pairs = _find_unbalanced_markup_with_fp(old_text, check_table_cells=True, malformed_tbl_pairs=old_tbl_pairs)
    new_unbal_pairs = _find_unbalanced_markup_with_fp(new_text, check_table_cells=True, malformed_tbl_pairs=new_tbl_pairs)
    new_unbal = [item for item, _ in new_unbal_pairs]
    newly_unbal = _diff_new_by_fp(old_unbal_pairs, new_unbal_pairs)
    new_tbl = [item for item, _ in new_tbl_pairs]
    newly_tbl = _diff_new_by_fp(old_tbl_pairs, new_tbl_pairs)

    def _build_legend_summary(
        new_l: dict,
        old_l: dict,
    ) -> dict:
        old_over_map = {x["figure"]: x["words"] for x in old_l["over_300w"]}
        new_over = [
            x for x in new_l["over_300w"]
            if x["figure"] not in old_over_map or x["words"] > old_over_map[x["figure"]]
        ]
        return {
            "legends": new_l["legends"],
            "crowded_276_300w": new_l["crowded_276_300w"],
            "over_300w": new_l["over_300w"],
            "new_over_300w": new_over,
            "crowded": new_l["crowded_276_300w"],
            "over_cap": new_l["over_300w"],
            "new_over_cap": new_over,
            "max_legend_words": new_l["max_legend_words"],
            "soft_warn_words": new_l["soft_warn_words"],
            "hard_cap": new_l["max_legend_words"],
            "soft_warn_threshold": new_l["soft_warn_words"],
        }

    new_leg = check_main_figure_legends(new_text, max_legend_words=max_legend_words, section_check=section_check)
    old_leg = (
        new_leg
        if is_preflight
        else check_main_figure_legends(old_text, max_legend_words=max_legend_words, section_check=section_check)
    )
    main_legends = _build_legend_summary(new_leg, old_leg)

    eff_ed_cap = (
        max_ed_legend_words
        if max_ed_legend_words is not None
        else 0
    )
    new_ed_leg = check_extended_data_figure_legends(new_text, max_legend_words=eff_ed_cap, section_check=section_check)
    old_ed_leg = (
        new_ed_leg
        if is_preflight
        else check_extended_data_figure_legends(old_text, max_legend_words=eff_ed_cap, section_check=section_check)
    )
    ed_legends = _build_legend_summary(new_ed_leg, old_ed_leg)
    advisory_leaks = _find_author_advisory_leaks(new_text)

    return {
        "em_dashes_old": old_em,
        "em_dashes_new": new_em,
        "em_dash_lines": new_em_lines,
        "em_dashes_body_old": old_body_em,
        "em_dashes_body_new": new_body_em,
        "em_dash_body_lines": new_body_em_lines,
        "spaced_en_dashes_body": spaced_en_cnt,
        "spaced_en_dash_body_lines": spaced_en_lines,
        "old_density": old_density,
        "density": density,
        "body_max_sentence_words": density["body_max_sentence_words"],
        "body_sentences_gt_60w": density["body_sentences_gt_60w"],
        "mixed_uk_us_spelling": mixed_spelling,
        "ai_tell_hits": ai_hits,
        "old_markup_unbalanced_count": len(old_unbal_pairs),
        "markup_unbalanced": new_unbal,
        "new_markup_unbalanced": newly_unbal,
        "malformed_tables": new_tbl,
        "new_malformed_tables": newly_tbl,
        "main_figure_legends": main_legends,
        "extended_data_figure_legends": ed_legends,
        "author_advisory_leaks": advisory_leaks,
    }


def preflight_recommendations(hyg: dict, has_supp: bool, first_heading: str = "") -> dict:
    d = hyg["density"]
    n_gt60 = len(d["body_sentences_gt_60w"])
    n_trig = len(d["dense_trigger_sentences"])

    crowded = d.get("crowded_sections", [])
    is_standalone_abstract = bool(first_heading and re.match(r"^(?:\d+(?:\.\d+)*\.?\s+)?(?:abstract|summary)\b", first_heading, re.IGNORECASE))
    high_density = (
        (d["body_sentences"] >= 5 and not is_standalone_abstract and d.get("numbers_per_sentence", 0.0) > 4.5)
        or bool(crowded)
        or (d["body_sentences"] >= 5 and d["parens_per_sentence"] > 1.50)
        or d["sents_4plus_parens"] >= 12
        or d["sents_3plus_pvals"] >= 12
    )

    pct_le20 = d.get("pct_short_le20", 0.0)
    choppy_triplets = d.get("choppy_le18_triplets", 0)
    unif_runs = d.get("uniform_runs", 0)
    heavy_tot_p = d.get("heavy_total_paren_sents", 0)
    post_architect_restore = (
        not high_density
        and d["body_sentences"] >= 5
        and not is_standalone_abstract
        and (
            (d["mean_sentence_words"] < 25.0 and pct_le20 >= 40.0)
            or choppy_triplets >= 2
            or unif_runs >= 2
        )
    )
    restore_summary = (
        f"mean {d['mean_sentence_words']}w, {pct_le20}% <=20w, {d.get('short_le14_count', 0)} <=14w, "
        f"{choppy_triplets} choppy <=18w triplet(s), {unif_runs} uniform run(s), {heavy_tot_p} >=3-paren sent(s)"
    )

    if d["mean_sentence_words"] > 36.0 or n_gt60 >= 3:
        p1 = f"FULL (mean {d['mean_sentence_words']}w, {n_gt60} sentence(s) >60w)"
    elif post_architect_restore:
        sp_note = f"; also fix {len(hyg['mixed_uk_us_spelling'])} mixed UK/US spelling pair(s)" if hyg["mixed_uk_us_spelling"] else ""
        p1 = (
            f"POST_ARCHITECT_RESTORE ({restore_summary}; target Main Body cadence restoration, "
            f"compression-scar repair, and framing-repeat audit without re-running full /paper-architect splitting{sp_note})"
        )
    elif hyg["mixed_uk_us_spelling"]:
        p1 = f"SURGICAL (mechanically lean; fix {len(hyg['mixed_uk_us_spelling'])} mixed UK/US spelling pair(s) & concrete defects; zero lateral rewrites)"
    else:
        p1 = "SURGICAL (draft appears mechanically clean; fix only concrete defects & cross-doc consistency; zero lateral rewrites)"

    body_em = hyg.get("em_dashes_body_new", hyg["em_dashes_new"])
    body_spaced_en = hyg.get("spaced_en_dashes_body", 0)
    if body_em > 0 or body_spaced_en >= 3 or len(hyg["ai_tell_hits"]) >= 3:
        en_note = f", {body_spaced_en} spaced en-dashes" if body_spaced_en > 0 else ""
        p2 = f"FULL ({body_em} body em-dashes{en_note}, {len(hyg['ai_tell_hits'])} AI-tell hits)"
    elif post_architect_restore:
        extra = []
        if body_spaced_en > 0:
            extra.append(f"{body_spaced_en} spaced en-dash(es)")
        if hyg["ai_tell_hits"]:
            extra.append(f"{len(hyg['ai_tell_hits'])} AI-tell hit(s)")
        ex_note = f"; also fix {', '.join(extra)}" if extra else ""
        p2 = (
            f"POST_ARCHITECT_RESTORE ({restore_summary}; Main Body cadence restoration, compression-scar repair, "
            f"and framing-repeat audit only — skip archival Supplement{ex_note})"
        )
    elif body_spaced_en > 0 or len(hyg["ai_tell_hits"]) > 0:
        parts = []
        if body_spaced_en > 0:
            parts.append(f"{body_spaced_en} spaced en-dash(es)")
        if hyg["ai_tell_hits"]:
            parts.append(f"{len(hyg['ai_tell_hits'])} AI-tell hit(s)")
        p2 = f"SURGICAL ({', '.join(parts)}; scan body for structural tells on first polish, or flagged lines + Pass 1 touched paragraphs on repeat runs)"
    else:
        non_body_em = hyg["em_dashes_new"] - body_em
        nb_note = f"; {non_body_em} in Methods/Legends" if non_body_em > 0 else ""
        p2 = f"SURGICAL_OR_SKIP (0 body em/spaced-en dashes{nb_note}, 0 regex AI-tell hits; scan body for structural tells on first polish, or touched paragraphs only on repeat runs)"

    if high_density:
        supp_note = "" if has_supp else " (no companion Supplement detected yet)"
        arch_adv = (
            f"CONSIDER /paper-architect before /paper-polish ({d['numbers_per_sentence']} nums/sent overall, "
            f"{len(crowded)} crowded section(s) >4.5 nums/sent, {d['parens_per_sentence']} content parens/sent, "
            f"{n_trig} dense trigger sentence(s){supp_note})"
        )
    else:
        arch_adv = None

    cadence_adv = (
        f"POST_ARCHITECT_RESTORE ({restore_summary}; Main Body cadence restoration, compression-scar repair, "
        f"and framing-repeat audit without re-running full /paper-architect splitting)"
        if post_architect_restore
        else None
    )

    return {
        "pass1_sciwrite": p1,
        "pass2_humanizer": p2,
        "structure_density_advisory": arch_adv,
        "cadence_restore_advisory": cadence_adv,
    }


def _configure_utf8_stdio() -> None:
    """Guard stdout/stderr against Windows cp1252 crashes on Unicode scientific symbols."""
    for _stream in (sys.stdout, sys.stderr):
        if hasattr(_stream, "reconfigure"):
            try:
                _stream.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass


def format_word_diff(old_text: str, new_text: str) -> str:
    """Emit a compact line-numbered word-level diff (`[-old-]{+new+}`) for Layer-B review (no git required)."""
    a_lines = old_text.splitlines()
    b_lines = new_text.splitlines()
    sm = difflib.SequenceMatcher(None, a_lines, b_lines, autojunk=False)
    out: list[str] = []
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == "equal":
            continue
        if tag == "replace":
            n_pair = min(i2 - i1, j2 - j1)
            for k in range(n_pair):
                old_ln, new_ln = a_lines[i1 + k], b_lines[j1 + k]
                wt_a = re.findall(r"\S+|\s+", old_ln)
                wt_b = re.findall(r"\S+|\s+", new_ln)
                parts: list[str] = []
                for wtag, wi1, wi2, wj1, wj2 in difflib.SequenceMatcher(None, wt_a, wt_b, autojunk=False).get_opcodes():
                    if wtag == "equal":
                        parts.append("".join(wt_a[wi1:wi2]))
                    elif wtag == "delete":
                        parts.append(f"[-{''.join(wt_a[wi1:wi2])}-]")
                    elif wtag == "insert":
                        parts.append(f"{{+{''.join(wt_b[wj1:wj2])}+}}")
                    else:
                        parts.append(f"[-{''.join(wt_a[wi1:wi2])}-]{{+{''.join(wt_b[wj1:wj2])}+}}")
                out.append(f"L{j1 + k + 1}: {''.join(parts)}")
            for idx in range(i1 + n_pair, i2):
                out.append(f"L{idx + 1} (del): [-{a_lines[idx]}-]")
            for idx in range(j1 + n_pair, j2):
                out.append(f"L{idx + 1} (add): {{+{b_lines[idx]}+}}")
        elif tag == "delete":
            for idx in range(i1, i2):
                out.append(f"L{idx + 1} (del): [-{a_lines[idx]}-]")
        elif tag == "insert":
            for idx in range(j1, j2):
                out.append(f"L{idx + 1} (add): {{+{b_lines[idx]}+}}")
    return "\n".join(out) if out else "(no differences)"


def main() -> int:
    _configure_utf8_stdio()
    ap = argparse.ArgumentParser(description="Pre-flight readiness & Layer-A integrity checker for paper-polish and paper-architect.")
    ap.add_argument("--preflight", action="store_true", help="Pre-flight readiness mode (no --old required)")
    ap.add_argument("--section-check", action="store_true", help="Single-section local check mode (fails on unbalanced markup/tables; suppresses global citation-order noise)")
    ap.add_argument("--word-diff", action="store_true", help="Emit compact line-numbered word-level diff ([-old-]{+new+}) between --old and --new and exit 0")
    ap.add_argument("--old", default=None, help="Baseline file path or git:<rev>:<path> (required unless --preflight or --section-check)")
    ap.add_argument("--new", required=True, help="Draft file path or git:<rev>:<path>")
    ap.add_argument("--supp", action="append", default=[], help="Companion supplementary file(s)")
    ap.add_argument("--old-supp", action="append", default=[], help="Optional baseline supplementary file(s) to detect new markup/table regressions in --supp")
    ap.add_argument("--archive", action="append", default=[], help="Optional non-submitted archive file(s) holding approved cut/reserved findings (e.g. CUT_FINDINGS.md)")
    ap.add_argument("--old-archive", action="append", default=[], help="Optional baseline archive file(s) if CUT_FINDINGS.md existed before this run")
    ap.add_argument("--refs", default=None, help="Optional REFERENCES.md file")
    ap.add_argument("--old-refs", default=None, help="Optional baseline REFERENCES.md file (enables bijection-aware citation checks after approved renumbering)")
    ap.add_argument(
        "--max-legend-words",
        type=int,
        default=None,
        help="Hard word-count cap for Main figure legends (default: 300, soft warn >275w; set 0 for advisory-only >300w). Soft warning triggers above cap - 25. When passed explicitly with --section-check (and --max-ed-legend-words is omitted), also caps standalone Extended Data legend files",
    )
    ap.add_argument(
        "--max-ed-legend-words",
        type=int,
        default=None,
        help="Optional hard word-count cap for Extended Data figure legends (default: advisory-only >300w, or inherits explicit --max-legend-words on standalone ED legend files under --section-check; soft warning triggers above cap - 25; set 0 for advisory-only >300w)",
    )
    ap.add_argument(
        "--max-main-words",
        type=int,
        default=0,
        help="Optional hard word-count cap for Main body prose (Introduction + Results + Discussion, including unheaded Nature Intro; 0 = off)",
    )
    ap.add_argument(
        "--max-abstract-words",
        type=int,
        default=0,
        help="Optional hard word-count cap for Abstract/Summary prose (paragraph 1 only when unheaded Intro exists; 0 = off)",
    )
    ap.add_argument(
        "--hard-only",
        action="store_true",
        help="Compute and report Hard Invariants only (suppress human-only style diagnostics)",
    )
    ap.add_argument(
        "--include-style-diagnostics",
        action="store_true",
        help="Include human-only style diagnostics (density, cadence, legend soft-warn, AI tells, em-dashes) even in --section-check mode",
    )
    ap.add_argument("--show-all", action="store_true", help="Print all dense trigger sentences and warnings without truncation")
    ap.add_argument("--json", action="store_true", help="Emit JSON output")
    args = ap.parse_args()

    if args.hard_only and args.include_style_diagnostics:
        ap.error("--hard-only and --include-style-diagnostics are mutually exclusive")
    if args.max_main_words < 0:
        ap.error("--max-main-words must be >= 0")
    if args.max_abstract_words < 0:
        ap.error("--max-abstract-words must be >= 0")

    max_legend_explicit = args.max_legend_words is not None
    eff_main_legend_words = args.max_legend_words if max_legend_explicit else 300
    if eff_main_legend_words < 0:
        ap.error("--max-legend-words must be >= 0")
    if args.max_ed_legend_words is not None and args.max_ed_legend_words < 0:
        ap.error("--max-ed-legend-words must be >= 0")
    eff_ed_legend_words = (
        args.max_ed_legend_words
        if args.max_ed_legend_words is not None
        else (eff_main_legend_words if (args.section_check and max_legend_explicit) else 0)
    )
    include_style = bool(args.include_style_diagnostics) if args.section_check else (not args.hard_only)

    if args.word_diff:
        if not args.old:
            ap.error("--old is required with --word-diff")
        print(format_word_diff(load_text(args.old), load_text(args.new)))
        return 0

    is_single_file_mode = args.preflight or args.section_check
    if not is_single_file_mode and not args.old:
        ap.error("--old is required unless --preflight or --section-check is set")

    def _unique_file_labels(paths: list[str]) -> list[str]:
        parts_list: list[tuple[bool, tuple[str, ...], str]] = []
        for p in paths:
            if p.startswith("git:"):
                git_parts = p.split(":", 2)
                rev = git_parts[1] if len(git_parts) > 1 else ""
                gpath = git_parts[2] if len(git_parts) > 2 else p
                parts_list.append((True, Path(gpath).parts or (gpath,), rev))
            else:
                parts_list.append((False, Path(p).parts or (p,), ""))
        depths = [1] * len(paths)
        labels = [pts[-1] for _, pts, _ in parts_list]
        for _ in range(12):
            counts = Counter(labels)
            if all(c == 1 for c in counts.values()):
                break
            progressed = False
            for i, (is_git, pts, rev) in enumerate(parts_list):
                if counts[labels[i]] > 1:
                    if depths[i] < len(pts):
                        depths[i] += 1
                        labels[i] = "/".join(pts[-depths[i]:])
                        progressed = True
                    elif is_git and rev and not labels[i].startswith(f"{rev}:"):
                        labels[i] = f"{rev}:{labels[i]}"
                        progressed = True
            if not progressed:
                break
        return labels

    new_text = load_text(args.new)
    old_text = new_text if is_single_file_mode else load_text(args.old)
    supp_files = list(zip(_unique_file_labels(args.supp), [load_text(p) for p in args.supp]))
    old_supp_files = (
        None
        if (is_single_file_mode or not args.old_supp)
        else list(zip(_unique_file_labels(args.old_supp), [load_text(p) for p in args.old_supp]))
    )
    supp_source = supp_files if args.supp else None
    is_brand_new_supp = bool(old_supp_files) and (
        all(p in ("/dev/null", os.devnull) for p in args.old_supp)
        or all(not txt.strip() for _, txt in old_supp_files)
    )
    old_supp_source = None if (old_supp_files is None or is_brand_new_supp) else old_supp_files
    archive_files = list(zip(_unique_file_labels(args.archive), [load_text(p) for p in args.archive]))
    old_archive_files = (
        None
        if (is_single_file_mode or not args.old_archive)
        else list(zip(_unique_file_labels(args.old_archive), [load_text(p) for p in args.old_archive]))
    )
    archive_joined = "\n\n".join(txt for _, txt in archive_files) if archive_files else None
    refs_text = load_text(args.refs) if args.refs else None
    old_refs_text = load_text(args.old_refs) if args.old_refs else None

    cites = check_citations(old_text, new_text, refs_text, old_refs_text=old_refs_text, archive_text=archive_joined)
    xrefs = check_xrefs(
        old_text, new_text, supp_source, old_supp_text=old_supp_source, old_supp_is_new=is_brand_new_supp, archive_text=archive_joined
    )
    acros = check_acronyms(old_text, new_text)
    tpl_chk = check_template_tokens(
        old_text,
        new_text,
        old_supp_files=old_supp_source,
        supp_files=supp_files,
        old_supp_is_new=is_brand_new_supp,
        old_archive_files=old_archive_files,
        archive_files=archive_files,
    )
    hyg = check_hygiene(
        old_text,
        new_text,
        is_preflight=is_single_file_mode,
        section_check=args.section_check,
        max_legend_words=eff_main_legend_words,
        max_ed_legend_words=eff_ed_legend_words,
    )
    _hmap = _heading_map(new_text)
    first_heading = _hmap[0][1] if (len(_hmap) == 1) else ""
    supp_chk = check_supp_integrity(old_supp_files, supp_files)
    arch_baseline_files = (old_archive_files or []) + [("old_draft", old_text)] + (old_supp_source or [])
    archive_chk = check_supp_integrity(arch_baseline_files, archive_files) if archive_files else None
    recs = preflight_recommendations(hyg, has_supp=bool(args.supp), first_heading=first_heading)
    word_caps = _build_word_caps(
        old_text,
        new_text,
        is_single_file_mode=is_single_file_mode,
        max_main_words=args.max_main_words,
        max_abstract_words=args.max_abstract_words,
        main_legends=hyg.get("main_figure_legends", {}),
        ed_legends=hyg.get("extended_data_figure_legends", {}),
    )

    hard_blockers: list[str] = []
    hard_preexisting: list[str] = []
    hard_warnings: list[str] = []
    style_advisories: list[str] = []

    if cites["dropped_from_old"]:
        hard_blockers.append(f"Dropped citations vs baseline: {cites['dropped_from_old']}")
    if cites.get("archived_in_cut"):
        hard_warnings.append(f"Citations moved to --archive (non-blocking): {cites['archived_in_cut']}")

    if not is_single_file_mode and tpl_chk["dropped_tokens"]:
        hard_blockers.append(f"Dropped template placeholder(s) vs baseline: {tpl_chk['dropped_tokens']}")
    if not is_single_file_mode and tpl_chk.get("partial_dropped_tokens"):
        pd_toks = tpl_chk["partial_dropped_tokens"]
        if old_supp_source is None and not is_brand_new_supp:
            hard_blockers.append(f"Reduced template placeholder occurrence count(s) vs baseline: {pd_toks}")
        else:
            hard_warnings.append(f"Reduced template placeholder occurrence count(s) (advisory — verify in Layer B): {pd_toks}")
    if not is_single_file_mode and tpl_chk.get("archived_in_cut"):
        hard_warnings.append(f"Template placeholder(s) moved to --archive (non-blocking): {tpl_chk['archived_in_cut']}")
    if not is_single_file_mode and tpl_chk["novel_tokens"]:
        hard_blockers.append(f"Unknown/mutated template placeholder(s) not in baseline: {tpl_chk['novel_tokens']}")

    if cites["out_of_order_first_appearance"] and not args.section_check:
        old_ooo_cited = set(cites["old_out_of_order_cited"])
        new_ooo_only = [x for x in cites["out_of_order_first_appearance"] if x["cited"] not in old_ooo_cited]
        if is_single_file_mode or not new_ooo_only:
            ooo_slice = cites["out_of_order_first_appearance"] if args.show_all else cites["out_of_order_first_appearance"][:5]
            hard_warnings.append(f"Out-of-order first-appearance citations (pre-existing): {ooo_slice}")
        else:
            ooo_slice = new_ooo_only if args.show_all else new_ooo_only[:5]
            hard_warnings.append(f"Out-of-order first-appearance citations (advisory — verify in Layer B): {ooo_slice}")

    def _record_regression(all_items: list, new_items: list, label: str, preex_label: str | None = None) -> None:
        if not all_items:
            return
        if args.section_check:
            hard_blockers.append(f"{label}: {all_items}")
        elif args.preflight or not new_items:
            hard_preexisting.append(f"{preex_label or label} (pre-existing): {all_items}")
        else:
            hard_blockers.append(f"{label}: {new_items}")

    _record_regression(
        cites["unresolved_cites"],
        sorted(set(cites["unresolved_cites"]) - set(cites["old_unresolved_cites"])),
        "Unresolved citation numbers not in REFERENCES",
        "Unresolved citation numbers",
    )

    if cites["uncited_refs"] and not args.section_check:
        hard_warnings.append(f"Uncited entries in REFERENCES: {cites['uncited_refs']}")

    if xrefs["dropped_figure_or_supp_refs"]:
        hard_blockers.append(f"Dropped Figure/Supplementary cross-refs: {xrefs['dropped_figure_or_supp_refs']}")
    if xrefs.get("archived_in_cut"):
        hard_warnings.append(f"Figure/Supplementary cross-refs moved to --archive (non-blocking): {xrefs['archived_in_cut']}")

    _record_regression(
        xrefs["missing_supp_targets"],
        sorted(set(xrefs["missing_supp_targets"]) - set(xrefs["old_missing_supp_targets"])),
        "Cited Supplementary targets missing from --supp",
    )

    if xrefs["out_of_order_xrefs"] and not args.section_check:
        old_ooo_map = {k: {x["cited"] for x in v} for k, v in xrefs["old_out_of_order_xrefs"].items()}
        new_ooo_xrefs = {
            k: [x for x in v if x["cited"] not in old_ooo_map.get(k, set())]
            for k, v in xrefs["out_of_order_xrefs"].items()
        }
        new_ooo_xrefs = {k: v for k, v in new_ooo_xrefs.items() if v}
        if is_single_file_mode or not new_ooo_xrefs:
            hard_warnings.append(f"Out-of-order display-item first appearances (pre-existing): {xrefs['out_of_order_xrefs']}")
        else:
            hard_warnings.append(f"Out-of-order display-item first appearances (advisory — verify in Layer B): {new_ooo_xrefs}")

    struct_unbal = [x for x in hyg["markup_unbalanced"] if not _is_emphasis_markup_issue(x)]
    new_struct_unbal = [x for x in hyg["new_markup_unbalanced"] if not _is_emphasis_markup_issue(x)]
    emph_unbal = [x for x in hyg["markup_unbalanced"] if _is_emphasis_markup_issue(x)]
    new_emph_unbal = [x for x in hyg["new_markup_unbalanced"] if _is_emphasis_markup_issue(x)]
    _record_regression(struct_unbal, new_struct_unbal, "Unbalanced structural delimiters on lines", "Unbalanced structural delimiters")
    if emph_unbal:
        if is_single_file_mode or not new_emph_unbal:
            hard_warnings.append(f"Potential unbalanced emphasis markers (* / **, pre-existing): {emph_unbal}")
        else:
            hard_warnings.append(f"Potential unbalanced emphasis markers (* / **; advisory — verify in Layer B): {new_emph_unbal}")

    _record_regression(hyg["malformed_tables"], hyg["new_malformed_tables"], "Malformed Markdown table rows on lines", "Malformed Markdown table rows")

    def _report_companion_integrity(chk: dict, label: str, strict_new_only: bool) -> None:
        c_struct = [x for x in chk["markup_unbalanced"] if not _is_emphasis_markup_issue(x)]
        c_new_struct = [x for x in chk["new_markup_unbalanced"] if not _is_emphasis_markup_issue(x)]
        c_emph = [x for x in chk["markup_unbalanced"] if _is_emphasis_markup_issue(x)]
        c_new_emph = [x for x in chk["new_markup_unbalanced"] if _is_emphasis_markup_issue(x)]
        if c_struct:
            if not args.preflight and c_new_struct:
                hard_blockers.append(f"New unbalanced structural delimiters in {label}: {c_new_struct}")
            else:
                hard_preexisting.append(f"Unbalanced structural delimiters in {label} (pre-existing): {c_struct}")
        if c_emph and not strict_new_only:
            if not args.preflight and c_new_emph:
                hard_warnings.append(f"Potential unbalanced emphasis markers in {label} (* / **; advisory — verify in Layer B): {c_new_emph}")
            else:
                hard_warnings.append(f"Potential unbalanced emphasis markers in {label} (* / **, pre-existing): {c_emph}")
        if chk["malformed_tables"]:
            if not args.preflight and chk["new_malformed_tables"]:
                hard_blockers.append(f"Malformed Markdown table rows in {label}: {chk['new_malformed_tables']}")
            else:
                hard_preexisting.append(f"Malformed Markdown table rows in {label} (pre-existing): {chk['malformed_tables']}")

    _report_companion_integrity(supp_chk, "--supp", strict_new_only=False)
    if archive_chk is not None:
        _report_companion_integrity(archive_chk, "--archive", strict_new_only=True)

    if acros["lost_definitions_still_used"]:
        hard_warnings.append(f"Acronyms defined in baseline but possibly undefined in final (advisory — verify in Layer B): {acros['lost_definitions_still_used']}")

    if acros["used_before_defined"]:
        old_ubd_acrs = {x["acronym"] for x in acros.get("old_used_before_defined", [])}
        new_ubd_only = [x for x in acros["used_before_defined"] if x["acronym"] not in old_ubd_acrs]
        if is_single_file_mode or not new_ubd_only:
            ubd = acros["used_before_defined"] if args.show_all else acros["used_before_defined"][:8]
            tag = "" if is_single_file_mode else " (pre-existing)"
            hard_warnings.append(f"Acronyms used bare before earliest definition{tag}: {ubd}")
        else:
            ubd = new_ubd_only if args.show_all else new_ubd_only[:8]
            hard_warnings.append(f"Acronyms used bare before earliest definition (advisory — verify in Layer B): {ubd}")
    if hyg["mixed_uk_us_spelling"]:
        hard_warnings.append(f"Mixed UK/US spelling pairs: {hyg['mixed_uk_us_spelling']}")
    if hyg.get("author_advisory_leaks"):
        adv_locs = [f"L{x['line']}: {x['snippet']}" for x in hyg["author_advisory_leaks"]]
        hard_warnings.append(
            f"Literal [AUTHOR ADVISORY] note(s) left in manuscript text ({len(adv_locs)}; keep advisories in reports, not prose): "
            f"{adv_locs if args.show_all else adv_locs[:5]}"
        )

    def _report_prose_word_cap(cap_dict: dict, label: str, flag: str) -> None:
        cap_w = cap_dict["cap"]
        if cap_w <= 0 or not cap_dict["over_cap"]:
            return
        w_new = cap_dict["words"]
        ws_new = cap_dict["ws_words"]
        w_old = cap_dict["old_words"]
        if args.section_check or args.preflight:
            hard_blockers.append(f"{label} exceeds {flag} {cap_w}w hard cap: {w_new}w (whitespace: {ws_new}w)")
        elif cap_dict["new_over_cap"]:
            hard_blockers.append(f"{label} exceeds {flag} {cap_w}w hard cap: {w_old}w -> {w_new}w (whitespace: {ws_new}w)")
        else:
            hard_preexisting.append(f"{label} exceeds {flag} {cap_w}w hard cap (pre-existing): {w_new}w (whitespace: {ws_new}w)")

    _report_prose_word_cap(word_caps["main_body"], "Main body prose", "--max-main-words")
    _report_prose_word_cap(word_caps["abstract"], "Abstract prose", "--max-abstract-words")

    def _report_legend_limits(leg_dict: dict, label: str, default_cap: int, adv_flag: str) -> None:
        cap_w = leg_dict.get("hard_cap", leg_dict.get("max_legend_words", default_cap))
        soft_w = leg_dict.get("soft_warn_threshold", leg_dict.get("soft_warn_words", 275))
        over_items = leg_dict.get("over_cap", leg_dict.get("over_300w", []))
        new_over = leg_dict.get("new_over_cap", leg_dict.get("new_over_300w", []))
        crowded_items = leg_dict.get("crowded", leg_dict.get("crowded_276_300w", []))
        if over_items and cap_w > 0:
            over_fmt = ", ".join(f"{x['figure']} (L{x['line']}: {x['words']}w)" for x in over_items)
            if args.section_check or args.preflight:
                hard_blockers.append(f"{label} exceed {cap_w}w hard cap: {over_fmt}")
            elif new_over:
                new_over_fmt = ", ".join(f"{x['figure']} (L{x['line']}: {x['words']}w)" for x in new_over)
                hard_blockers.append(f"{label} exceed {cap_w}w hard cap: {new_over_fmt}")
            else:
                hard_preexisting.append(f"{label} exceed {cap_w}w hard cap (pre-existing): {over_fmt}")
        if include_style and crowded_items:
            crowd_fmt = ", ".join(f"{x['figure']} (L{x['line']}: {x['words']}w)" for x in crowded_items)
            if cap_w == 0:
                style_advisories.append(f"{label} >300w (advisory only; {adv_flag} 0): {crowd_fmt}")
            else:
                style_advisories.append(f"{label} crowded ({soft_w + 1}–{cap_w}w; >{soft_w}w warning, {cap_w}w hard cap): {crowd_fmt}")

    _report_legend_limits(
        hyg.get("main_figure_legends", {}),
        "Main figure legend(s)",
        eff_main_legend_words,
        "--max-legend-words",
    )
    _report_legend_limits(
        hyg.get("extended_data_figure_legends", {}),
        "Extended Data figure legend(s)",
        eff_ed_legend_words,
        "--max-ed-legend-words",
    )

    if include_style:
        if acros.get("one_off_acronyms") and not args.section_check:
            oo_slice = acros["one_off_acronyms"] if args.show_all else acros["one_off_acronyms"][:10]
            style_advisories.append(
                f"One-off/rare defined acronyms (<3 uses; consider spelling out to reduce cognitive load): {oo_slice}"
            )
        if acros.get("undefined_acronyms") and not args.section_check:
            ud_slice = acros["undefined_acronyms"] if args.show_all else acros["undefined_acronyms"][:10]
            style_advisories.append(
                f"Bare uppercase acronyms without parenthetical definition in body prose (advisory): {ud_slice}"
            )
        if hyg["em_dashes_new"] > 0 or hyg["em_dashes_body_new"] > 0:
            em_tot = max(hyg["em_dashes_new"], hyg["em_dashes_body_new"])
            non_body_em = max(0, em_tot - hyg["em_dashes_body_new"])
            em_detail = f"{em_tot} total; {hyg['em_dashes_body_new']} body, {non_body_em} Methods/Legends" if non_body_em > 0 else f"{em_tot}"
            em_lines = hyg["em_dash_lines"] or hyg.get("em_dash_body_lines", [])
            style_advisories.append(f"Em-dashes remaining ({em_detail}) on lines: {em_lines}")
        if hyg["spaced_en_dashes_body"] > 0:
            style_advisories.append(f"Spaced en-dashes (' – ') in body prose ({hyg['spaced_en_dashes_body']}) on lines: {hyg['spaced_en_dash_body_lines']}")
        if hyg["body_sentences_gt_60w"]:
            gt60_locs = [f"L{x['line']}({x['words']}w)" for x in hyg["body_sentences_gt_60w"]]
            gt60_slice = gt60_locs if args.show_all else gt60_locs[:10]
            suffix = "" if len(gt60_slice) == len(gt60_locs) else ", ..."
            style_advisories.append(
                f"Body sentences >60 words ({len(gt60_locs)}; max {hyg['body_max_sentence_words']}w): "
                f"{', '.join(gt60_slice)}{suffix}"
            )
        if hyg["ai_tell_hits"]:
            ai_slice = hyg["ai_tell_hits"] if args.show_all else hyg["ai_tell_hits"][:8]
            style_advisories.append(f"Potential AI tells/rules ({len(hyg['ai_tell_hits'])}): {ai_slice}")

    d = hyg["density"]
    od = hyg["old_density"]
    hard_verdict = (
        "FAIL"
        if hard_blockers
        else ("PASS_WITH_WARNINGS" if (hard_warnings or hard_preexisting) else "PASS")
    )
    hard_invariants = {
        "verdict": hard_verdict,
        "blockers": hard_blockers,
        "preexisting": hard_preexisting,
        "warnings": hard_warnings,
        "word_caps": word_caps,
    }
    if include_style:
        style_diagnostics: dict | None = {
            "advisories": style_advisories,
            "density": {
                "body_words": d["body_words"],
                "body_sentences": d["body_sentences"],
                "body_numbers": d["body_numbers"],
                "numbers_per_sentence": d["numbers_per_sentence"],
                "crowded_sections": d["crowded_sections"],
                "total_parens": d["total_parens"],
                "content_parens": d["content_parens"],
                "parens_per_sentence": d["parens_per_sentence"],
                "sents_3plus_parens": d["sents_3plus_parens"],
                "sents_4plus_parens": d["sents_4plus_parens"],
                "heavy_total_paren_sents": d["heavy_total_paren_sents"],
                "sents_3plus_pvals": d["sents_3plus_pvals"],
                "max_pvals_in_sentence": d["max_pvals_in_sentence"],
                "dense_trigger_sentences": d["dense_trigger_sentences"],
            },
            "cadence": {
                "mean_sentence_words": d["mean_sentence_words"],
                "body_max_sentence_words": d["body_max_sentence_words"],
                "body_sentences_gt_60w": d["body_sentences_gt_60w"],
                "pct_short_le20": d["pct_short_le20"],
                "short_le14_count": d["short_le14_count"],
                "choppy_le18_triplets": d["choppy_le18_triplets"],
                "uniform_runs": d["uniform_runs"],
                "cadence_restore_advisory": recs.get("cadence_restore_advisory"),
            },
            "legend_soft_warnings": {
                "main": list(hyg.get("main_figure_legends", {}).get("crowded", [])),
                "ed": list(hyg.get("extended_data_figure_legends", {}).get("crowded", [])),
            },
            "em_dashes": {
                "old": hyg["em_dashes_old"],
                "new": hyg["em_dashes_new"],
                "lines": hyg["em_dash_lines"],
                "body_old": hyg["em_dashes_body_old"],
                "body_new": hyg["em_dashes_body_new"],
                "body_lines": hyg["em_dash_body_lines"],
            },
            "spaced_en_dashes": {
                "body": hyg["spaced_en_dashes_body"],
                "body_lines": hyg["spaced_en_dash_body_lines"],
            },
            "ai_tell_hits": hyg["ai_tell_hits"],
            "one_off_acronyms": acros.get("one_off_acronyms", []),
            "undefined_acronyms": acros.get("undefined_acronyms", []),
            "recommendations": recs,
        }
    else:
        style_diagnostics = None

    blockers = list(hard_blockers)
    preexisting = list(hard_preexisting)
    warnings = hard_warnings + (style_advisories if include_style else [])
    verdict = "FAIL" if blockers else ("PASS_WITH_WARNINGS" if (warnings or preexisting) else "PASS")
    report = {
        "schema_version": 2,
        "mode": "section_check" if args.section_check else ("preflight" if args.preflight else "audit"),
        "include_style_diagnostics": include_style,
        "verdict": verdict,
        "preflight_recommendations": recs if include_style else None,
        "word_caps": word_caps,
        "hard_invariants": hard_invariants,
        "style_diagnostics": style_diagnostics,
        "blockers": blockers,
        "preexisting": preexisting,
        "warnings": warnings,
        "citations": cites,
        "cross_references": xrefs,
        "template_tokens": tpl_chk,
        "acronyms": acros,
        "hygiene": hyg,
        "supp_integrity": supp_chk,
        "archive_integrity": archive_chk,
    }

    if args.json:
        print(json.dumps(report, indent=2))
    else:
        hdr = (
            f"Section Check Verdict: {verdict}"
            if args.section_check
            else ("Pre-Flight Readiness" if args.preflight else f"Layer-A Integrity Verdict: {verdict}")
        )
        print(f"=== {hdr} ===")
        print("\n=== HARD INVARIANTS ===")
        mb_cap = word_caps["main_body"]
        ab_cap = word_caps["abstract"]
        mb_cap_s = f" / cap {mb_cap['cap']:,}w" if mb_cap["cap"] > 0 else ""
        ab_cap_s = f" / cap {ab_cap['cap']:,}w" if ab_cap["cap"] > 0 else ""
        unheaded_note = " [unheaded Intro]" if mb_cap.get("has_unheaded_intro") else ""
        if is_single_file_mode:
            print(
                f"Words:      main={mb_cap['words']:,}w (ws={mb_cap['ws_words']:,}w{mb_cap_s})"
                f" | abstract={ab_cap['words']:,}w (ws={ab_cap['ws_words']:,}w{ab_cap_s}){unheaded_note}"
            )
        else:
            print(
                f"Words:      main={mb_cap['old_words']:,} -> {mb_cap['words']:,}w (ws={mb_cap['ws_words']:,}w{mb_cap_s})"
                f" | abstract={ab_cap['old_words']:,} -> {ab_cap['words']:,}w (ws={ab_cap['ws_words']:,}w{ab_cap_s}){unheaded_note}"
            )
        print(f"Citations:  {cites['old_unique']} -> {cites['new_unique']} unique ({cites['new_total_mentions']} mentions)"
              + (f" | refs={cites['refs_total']}" if cites["refs_total"] is not None else ""))
        print(f"Cross-refs: {xrefs['old_refs']} -> {xrefs['new_refs']} unique Fig/Supp targets")
        if tpl_chk["has_template_tokens"]:
            print(
                f"Templates:  {tpl_chk['old_unique']} -> {tpl_chk['new_unique']} unique {{{{...}}}} tokens "
                f"(dropped={len(tpl_chk['dropped_tokens'])}, novel={len(tpl_chk['novel_tokens'])})"
            )
        if not is_single_file_mode:
            print(f"Acronyms:   {acros['old_defined_count']} -> {acros['new_defined_count']} defined"
                  f" | lost={acros['lost_definitions_still_used']}"
                  f" | used_before_def={len(acros['used_before_defined'])}")
        else:
            print(f"Acronyms:   {acros['new_defined_count']} defined | used_before_def={len(acros['used_before_defined'])}")
        print(
            f"Structure:  unbalanced={len(hyg['markup_unbalanced'])}"
            f" | malformed_tables={len(hyg['malformed_tables'])}"
            f" | mixed_UK_US={len(hyg['mixed_uk_us_spelling'])}"
            f" | advisory_leaks={len(hyg.get('author_advisory_leaks', []))}"
        )
        if hard_blockers:
            print("\nBLOCKERS (HARD INVARIANTS):")
            for b in hard_blockers:
                print(f"  [!] {b}")
        if hard_preexisting:
            print("\nPRE-EXISTING BASELINE ISSUES (hard invariants; not introduced by edit):")
            for p in hard_preexisting:
                print(f"  [~] {p}")
        if hard_warnings:
            print("\nWARNINGS (HARD INVARIANTS):")
            for w in hard_warnings:
                print(f"  [*] {w}")

        if include_style:
            print("\n=== STYLE DIAGNOSTICS (HUMAN-ONLY; NON-BLOCKING) ===")
            if is_single_file_mode:
                print(f"Density:    {d['body_words']:,} body words | {d['body_sentences']} sents (mean {d['mean_sentence_words']}w, max {d['body_max_sentence_words']}w, >60w: {len(d['body_sentences_gt_60w'])}) | {d['body_numbers']} nums ({d['numbers_per_sentence']}/sent; >4.5 secs: {len(d['crowded_sections'])})")
                print(f"            {d['content_parens']} content parens ({d['parens_per_sentence']}/sent; >=3: {d['sents_3plus_parens']}, >=4: {d['sents_4plus_parens']}; {d['total_parens']} total, >=3 total: {d['heavy_total_paren_sents']}) | >=3 P-vals: {d['sents_3plus_pvals']} (max {d['max_pvals_in_sentence']})")
                print(f"Cadence:    <=20w: {d['pct_short_le20']}% | <=14w: {d['short_le14_count']} | choppy <=18w triplets: {d['choppy_le18_triplets']} | uniform runs: {d['uniform_runs']}")
            else:
                print(
                    f"Density:    {od['body_words']:,} -> {d['body_words']:,} body words ({d['body_words'] - od['body_words']:+,}) | "
                    f"{od['body_sentences']} -> {d['body_sentences']} sents (mean {od['mean_sentence_words']}w -> {d['mean_sentence_words']}w, max {od['body_max_sentence_words']}w -> {d['body_max_sentence_words']}w, >60w: {len(od['body_sentences_gt_60w'])} -> {len(d['body_sentences_gt_60w'])})"
                )
                print(
                    f"            nums/sent {od['numbers_per_sentence']} -> {d['numbers_per_sentence']} (>4.5 secs: {len(od['crowded_sections'])} -> {len(d['crowded_sections'])}) | "
                    f"content parens {od['content_parens']} ({od['parens_per_sentence']}/sent) -> {d['content_parens']} ({d['parens_per_sentence']}/sent; >=4: {d['sents_4plus_parens']}; >=3 total: {d['heavy_total_paren_sents']}) | >=3 P-vals: {d['sents_3plus_pvals']}"
                )
                print(
                    f"Cadence:    <=20w: {od['pct_short_le20']}% -> {d['pct_short_le20']}% | "
                    f"<=14w: {od['short_le14_count']} -> {d['short_le14_count']} | "
                    f"choppy <=18w triplets: {od['choppy_le18_triplets']} -> {d['choppy_le18_triplets']} | "
                    f"uniform runs: {od['uniform_runs']} -> {d['uniform_runs']}"
                )
            em_body_note = (
                f" (body {hyg['em_dashes_body_old']} -> {hyg['em_dashes_body_new']})"
                if (hyg["em_dashes_body_old"] != hyg["em_dashes_old"] or hyg["em_dashes_body_new"] != hyg["em_dashes_new"])
                else ""
            )
            spaced_en_note = f" | spaced en-dashes={hyg['spaced_en_dashes_body']}" if hyg["spaced_en_dashes_body"] > 0 else ""
            print(
                f"Style:      em-dashes {hyg['em_dashes_old']} -> {hyg['em_dashes_new']}{em_body_note}"
                f"{spaced_en_note}"
                f" | AI tells={len(hyg['ai_tell_hits'])}"
            )

            def _print_density_hotspots(prefix_label: str, trigger_label: str, default_limit: int) -> None:
                if d.get("crowded_sections"):
                    print(f"\n{prefix_label} (>4.5 nums/sent; {len(d['crowded_sections'])} total):")
                    for sec in d["crowded_sections"]:
                        print(
                            f"  - L{sec['line']:3d} {sec['heading'][:55]}: "
                            f"{sec['words']}w, {sec['sentences']} sents, {sec['numbers']} nums "
                            f"({sec['numbers_per_sentence']}/sent), {sec['parens_per_sentence']} parens/sent"
                        )
                if d["dense_trigger_sentences"]:
                    limit = None if args.show_all else default_limit
                    shown = d["dense_trigger_sentences"][:limit]
                    suffix = "" if len(shown) == len(d["dense_trigger_sentences"]) else f", showing {len(shown)} (pass --show-all for all)"
                    print(f"\n{trigger_label} ({len(d['dense_trigger_sentences'])} total{suffix}):")
                    for s in shown:
                        print(f"  - L{s['line']:3d} ({s['words']:2d}w, {s['parens']} parens, {s['pvals']} P): {s['preview']}")

            if args.preflight and not args.section_check:
                print("\nRecommended Pass Scope:")
                print(f"  Pass 1 (sciwrite):   {recs['pass1_sciwrite']}")
                print(f"  Pass 2 (humanizer):  {recs['pass2_humanizer']}")
                if recs.get("structure_density_advisory"):
                    print(f"  Structure / density: {recs['structure_density_advisory']}")
                if recs.get("cadence_restore_advisory"):
                    print(f"  Cadence restore:     {recs['cadence_restore_advisory']}")
                _print_density_hotspots("High Numeric-Density Sections", "Dense Trigger Sentences", 20)
            elif not args.section_check and recs.get("cadence_restore_advisory"):
                print(f"Cadence restore: {recs['cadence_restore_advisory']}")
            if style_advisories:
                print("\nSTYLE ADVISORIES (NON-BLOCKING):")
                for adv in style_advisories:
                    print(f"  [*] {adv}")
            if not args.preflight:
                _print_density_hotspots(
                    "Remaining High Numeric-Density Sections",
                    "Dense Trigger Sentences (>60w, >=4 parens, or >=3 P-vals)",
                    15,
                )

    return (1 if blockers else 0) if (not args.preflight or args.section_check) else 0


if __name__ == "__main__":
    sys.exit(main())
