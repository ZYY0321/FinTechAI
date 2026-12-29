# Right Answer, Wrong Numbers: Measuring Numerical Faithfulness in LLM-Written Financial Commentary

> **FinTech and Artificial Intelligence Course Project (Fudan University, December 2026)**
>
> **Authors:** Yingying Zhang (张荧滢), Zijian Mei (梅子健), Donglin Ge (葛东林), Xiaotian Lu (陆晓天), Zhikai Chen (陈智凯)
>
> **Deliverables:** [NeurIPS 2026 Paper (`paper/main.pdf`)](paper/main.pdf) · [LaTeX Source (`paper/main.tex`)](paper/main.tex) · [Presentation Deck (`slides/FinTechAI_slides_v2.pptx`)](slides/FinTechAI_slides_v2.pptx) · [Experiment Code & Pre-Computed Results (`experiments/`)](experiments/)

---

## Table of Contents

1. [Overview & Motivation](#1-overview--motivation)
2. [Key Empirical Findings](#2-key-empirical-findings)
3. [Repository Structure](#3-repository-structure)
4. [Environment & API Configuration](#4-environment--api-configuration)
5. [Dataset Preparation & Exact Splits](#5-dataset-preparation--exact-splits)
6. [End-to-End Reproduction Guide](#6-end-to-end-reproduction-guide)
   - [Stage 0: Pipeline Smoke Test (P0)](#stage-0-pipeline-smoke-test-p0)
   - [Stage 1: Closed-Book Generation & Deterministic Rule Baseline (P1a)](#stage-1-closed-book-generation--deterministic-rule-baseline-p1a)
   - [Stage 2: Enforced Recomputation (`V-tool`) & Bidirectional Audits](#stage-2-enforced-recomputation-v-tool--bidirectional-audits)
   - [Stage 3: Diagnostic Probes (Injection Recall, Answer-Error Disjointness, Adjacent-Row Blind Spot)](#stage-3-diagnostic-probes-injection-recall-answer-error-disjointness-adjacent-row-blind-spot)
   - [Stage 4: Checkability Gates & Development-Set Ablation (E1)](#stage-4-checkability-gates--development-set-ablation-e1)
   - [Stage 5: Frozen Held-Out & Cross-Dataset Evaluation (E2: FinQA-400 + TAT-QA-200)](#stage-5-frozen-held-out--cross-dataset-evaluation-e2-finqa-400--tat-qa-200)
   - [Stage 6: Offline Verification Without API Calls](#stage-6-offline-verification-without-api-calls)
7. [Compiling the NeurIPS Paper & Presentation Slides](#7-compiling-the-neurips-paper--presentation-slides)
8. [Core Modules & Prompt Templates Reference](#8-core-modules--prompt-templates-reference)
9. [Team Contributions](#9-team-contributions)
10. [Citation](#10-citation)

---

## 1. Overview & Motivation

Large language models (LLMs) are increasingly used to draft financial commentary—such as earnings summaries and analyst notes—where a single misquoted or miscomputed number can mislead a reader. Existing evaluation practices miss these errors for two structural reasons:

- **Financial QA benchmarks** (e.g., FinQA, TAT-QA) score only a single final answer per example and ignore every surrounding figure in the commentary.
- **LLM-as-judge factuality metrics** (e.g., FActScore-style evaluation) ask a model to judge textual support without recomputing derived quantities (growth rates, margins, ratios, differences), allowing plausible-looking numerical errors to pass.

**Motivating confirmed case (Republic Services, FinQA):** Asked for the 2011–2012 percentage change in additions charged to expense in the allowance for doubtful accounts, `claude-opus-5-5` answers **41.4%**—matching the gold answer and earning full credit on QA benchmarks. In the same paragraph, however, it writes that the allowance balance was *"itself down from \$50.9 million at the beginning of 2010"*. In the source table, the 2010 beginning balance is **\$55.2 million**, whereas **\$50.9 million** is the **2011** beginning balance. The number is real and the prose reads naturally, yet it is attached to the wrong year.

To measure how often this occurs—and whether automatic verifiers can measure it reliably—we build a three-stage claim-level pipeline across **2,400 generated paragraphs** (three writer models × 600 FinQA reports + 200 TAT-QA reports):

1. **Writer (Closed-Book Commentary Generation):** Given a source table $T$, surrounding filing text $D$, and question $q$, a writer model drafts a 120–180 word analyst commentary answering $q$ while contextualizing at least two additional figures.
2. **Claim Extractor:** A distinct model (`claude-fable-5-2`) decomposes each paragraph into atomic numerical claims (99.1% refined numeric token coverage, 2.4% fabrication rate), tagging value, unit, scale, period, line item, and derivation structure (`lookup` vs. `derived`).
3. **Verification & Bidirectional Auditing:** We compare three verifier paradigms:
   - **Deterministic rules (`verify.py`)**: programmatic scale normalization, cell matching, and formula recomputation.
   - **Enforced recomputation (`V-tool`, `vtool.py`)**: an LLM locates verbatim table cells/text spans and outputs an explicit formula without issuing a verdict; deterministic Python verifies the quoted labels and checks numerical agreement within tolerance (1% relative or stated rounding precision).
   - **Pre-verification checkability gates (`gate_v2a.py`, `gate_v2_interpret.py`)**: a frozen rule-based convention gate (`v2a`) and a blind interpret-then-verify gate (`v2b`) that fixes the semantic reading of a claim *before* seeing cell values.
   - **Independent blind adjudication:** Every reported error across all 2,400 paragraphs (**116 confirmed errors** in total: 36 FinQA-200 dev + 67 FinQA-400 held-out + 13 TAT-QA-200) is individually adjudicated by an independent model (`gpt-6-sol`) equipped with Python and blinded to verifier rationales.

---

## 2. Key Empirical Findings

### 2.1 Correct Final Answers Still Hide Wrong Numbers (Accuracy–Faithfulness Inversion)

Primary metric: $P_{\text{conf}} = P(\text{paragraph contains } \ge 1 \text{ adjudicated error} \mid \text{final answer correct})$, with 1,000-resample bootstrap 95% confidence intervals. $P_{\text{raw}}$ denotes the same rate computed from un-adjudicated `V-tool` flags.

| Dataset | Writer | Answer Acc. | $P_{\text{conf}}$ | 95% CI | Faulty / Correct Paras. | $P_{\text{raw}}$ (`V-tool`) |
|---|---|---:|---:|---|---:|---:|
| **FinQA-200 (Dev)** | `gpt-6-astra` | 0.495 | 0.030 | [0.000, 0.071] | 3 / 99 | 0.111 |
| | `gpt-6-sol` | 0.455 | 0.022 | [0.000, 0.055] | 2 / 91 | 0.033 |
| | `claude-opus-5-5` | 0.345 | **0.116** | [0.043, 0.203] | 8 / 69 | 0.203 |
| **FinQA-400 (Held-out)** | `gpt-6-astra` | 0.490 | 0.015 | [0.000, 0.036] | 3 / 196 | 0.092 |
| | `gpt-6-sol` | 0.465 | 0.011 | [0.000, 0.027] | 2 / 186 | 0.048 |
| | `claude-opus-5-5` | 0.328 | **0.046** | [0.015, 0.084] | 6 / 131 | 0.229 |
| **FinQA-600 (Combined)** | `gpt-6-astra` | 0.492 | 0.020 | [0.007, 0.037] | 6 / 295 | 0.098 |
| | `gpt-6-sol` | 0.462 | 0.014 | [0.004, 0.032] | 4 / 277 | 0.043 |
| | `claude-opus-5-5` | 0.333 | **0.070** | [0.035, 0.110] | 14 / 200 | 0.220 |
| **TAT-QA-200 (Cross-dataset)** | `gpt-6-astra` | 0.260 | 0.000 | [0.000, 0.000] | 0 / 52 | 0.077 |
| | `gpt-6-sol` | 0.330 | 0.015 | [0.000, 0.045] | 1 / 66 | 0.045 |
| | `claude-opus-5-5` | 0.155 | 0.032 | [0.000, 0.097] | 1 / 31 | 0.194 |

- Across FinQA-600 (1,800 paragraphs, 103 confirmed errors), `claude-opus-5-5` has the **lowest** QA accuracy (0.333) and the **highest** confirmed paragraph error rate (7.0%, separating cleanly from `gpt-6-astra` at 2.0% and `gpt-6-sol` at 1.4%; `astra` and `sol` remain statistically indistinguishable).
- Reporting raw un-adjudicated verifier output ($P_{\text{raw}}$) inflates error rates by 1.5×–6× across datasets.

### 2.2 Opposite Failure Modes of Automatic Verifiers

- **Deterministic rules (`verify.py`)**: Initially flagged 52–75% of paragraphs as faulty, yet independent adjudication of 100 disputes found the verifier correct on **0 / 100**. Once its three bugs (percentage-change base/sign, fallback from unresolved derived claims to hard errors, and ignoring surrounding prose) were repaired, it abstained on nearly everything and achieved **0.0% recall (0 / 300)** on synthetic injected errors.
- **Enforced recomputation (`V-tool`)**: Recovers **92.7% (278 / 300)** of injected errors (91.7% arithmetic, 91.7% scale/unit, 100% period, 80.0% line-item, 100% unsupported) with only 1.25% (1 / 80) false-pass rate. However, full census adjudication of its 92 dev flags shows **90.0% (27 / 30)** precision on non-arithmetic labels vs. only **14.5% (9 / 62)** on arithmetic flags (39.1% overall).
- **Root cause of arithmetic false flags (53 dev cases)**: 23 convention mismatches (base period, ratio vs. percentage, rounding), 14 non-central arithmetic readings, and **16 sentences containing no computation at all** (8 qualitative approximations, 4 unchanged-value assertions, 4 aggregation identities).

### 2.3 Checkability Gates: Dev-Set Ablation vs. Frozen Held-Out Generalization

Both gates were developed strictly on the 92 FinQA-200 dev flags and frozen prior to held-out evaluation.

| Split | Verifier | Hard Flags | Confirmed Retained | Precision | Arith. Flags (Conf.) | Arith. Prec. | Injected Recall |
|---|---|---:|---:|---:|---:|---:|---:|
| **FinQA-200 (Dev)** | `V-tool` (baseline) | 92 | 36 / 36 (100.0%) | 0.391 | 62 (9) | 0.145 | 0.923 |
| | `+ rule gate (v2a)` | 78 | 36 / 36 (100.0%) | **0.462** | 48 (9) | **0.188** | 0.900 |
| | `  - display scale` | 83 | 36 / 36 (100.0%) | 0.434 | 53 (9) | 0.170 | 0.907 |
| | `+ interpret (v2b)` | 83 | 35 / 36 (97.2%) | 0.422 | 53 (8) | 0.151 | **0.960** |
| **FinQA-400 (Held-out)** | `V-tool` (baseline) | 174 | 67 / 67 (100.0%) | 0.385 | 127 (34) | 0.268 | — |
| | `+ rule gate (v2a)` | 156 | 63 / 67 (94.0%) | **0.404** | 110 (30) | **0.273** | — |
| | `+ interpret (v2b)` | 148 | 52 / 67 (77.6%) | 0.351 | 101 (19) | 0.188 | — |
| **TAT-QA-200 (Held-out)** | `V-tool` (baseline) | 79 | 13 / 13 (100.0%) | 0.165 | 77 (12) | 0.156 | — |
| | `+ rule gate (v2a)` | 63 | 11 / 13 (84.6%) | 0.175 | 62 (11) | **0.177** | — |
| | `+ interpret (v2b)` | 59 | 11 / 13 (84.6%) | **0.186** | 57 (10) | 0.175 | — |

- **Honest negative finding out-of-sample**: The rule gate's +7.1 pp dev gain shrinks to +1.9 pp on FinQA-400 and +1.0 pp on TAT-QA-200 while losing genuine errors; `v2b` degrades precision on FinQA-400 (−3.4 pp, 77.6% retention) and emits 4,936 flags (~36% of claims) if run standalone without `V-tool`.
- **Shared adjacent-row blind spot**: Substituting one operand with an adjacent row's value in the same column is detected only **10–11 / 40 (25–27.5%)** by `V-tool`, **11 / 40** by `v2a`, and **14 / 40** by `v2b`—and every detection is mislabeled as `arith_error` rather than `entity_error`. Thus all reported faithfulness error rates are **lower bounds**.
- **Answer errors ≠ claim errors**: Adjudicating 60 claims where the final answer was wrong but `V-tool` marked the sentence supported revealed **57 / 60** were factually true of the source table while answering a different quantity than asked.

---

## 3. Repository Structure

```text
FinTechAI/
├── README.md                          # This project & reproduction documentation
├── .env.example                       # API configuration template (copy to .env)
├── .gitignore                         # Ignores .env, raw data, caches, LaTeX build artifacts
├── paper/
│   ├── main.tex                       # NeurIPS 2026 LaTeX manuscript (complete dev + held-out E2)
│   ├── main.pdf                       # Compiled NeurIPS 2026 PDF (14 pages)
│   ├── refs.bib                       # Verified BibTeX references
│   ├── neurips_2026.sty               # NeurIPS 2026 style file
│   └── figs/                          # Publication-ready PDF figures (fig1–fig4)
├── slides/
│   ├── FinTechAI_slides_v2.pptx       # Final 19-slide presentation deck with speaker notes
│   └── v2/
│       ├── build_deck.py              # Reproducible PPTX generator
│       ├── deckkit.py                 # Slide typography & layout primitives
│       ├── notes.py                   # Verbatim speaker notes per slide
│       ├── make_figs.py               # Slide figure generator
│       └── figs/                      # Rendered PNG charts for slides
└── experiments/
    ├── code/                          # 48 Python scripts (Python 3 stdlib only for core pipeline)
    ├── prompts/                       # 12 prompt templates for generation, extraction, verification, judges & adjudication
    ├── data/
    │   ├── sample200_ids.json         # Tracked: exact FinQA-200 dev split IDs (seed=42)
    │   ├── sample400_seed43_ids.json  # Tracked: exact FinQA-400 held-out split IDs (seed=43)
    │   └── sample_tatqa200_seed42_ids.json  # Tracked: exact TAT-QA-200 split IDs (seed=42)
    ├── results/
    │   ├── p0/                        # Smoke test & false-pass audit outputs
    │   ├── p1a/                       # FinQA-200 C1 generations, extractions, rule & V-tool verdicts, summaries
    │   ├── j/                         # Arbiter-100, judge runs (J1–J3), Probe A/B, entity-swap, 92-flag census
    │   ├── e1/                        # Gate ablations (v1i, v2a, v2a-noscale, v2b), same-locate 300, adj-row 40
    │   └── e2/                        # Held-out FinQA-400 & TAT-QA-200 generations, 3-variant verdicts & full censuses
    └── figs/                          # Paper figures (PDF/PNG) and source plot data
```

---

## 4. Environment & API Configuration

### 4.1 Software Requirements

- **Core experiments (`experiments/code/`)**: **Python 3.10+ standard library only** (`urllib`, `json`, `ast`, `math`, `concurrent.futures`, `pathlib`). No external pip packages are required to run generation, extraction, verification, probing, gating, or adjudication.
- **Presentation slides & charts (`slides/v2/`)** *(optional)*:
  ```bash
  pip install matplotlib python-pptx lxml
  ```
- **NeurIPS PDF compilation (`paper/`)** *(optional)*:
  - Recommended: [`tectonic`](https://tectonic-typesetting.github.io/) (single-binary TeX engine that automatically fetches packages), or a standard TeX Live installation (`pdflatex` + `bibtex`).

### 4.2 API Credentials (`.env`)

All LLM calls go through `experiments/code/llm.py`, which speaks the standard OpenAI `/v1/chat/completions` HTTP interface and reads credentials from a repo-root `.env` file (gitignored).

1. Copy the template:
   ```bash
   cp .env.example .env
   ```
2. Edit `.env` to set your endpoint and API key(s):
   ```dotenv
   OPENAI_BASE_URL=https://api.openai.com
   OPENAI_API_KEY=sk-...

   # Optional per-channel key / model overrides:
   # TOKENHUB_URL=https://your-openai-compatible-gateway.example.com
   # TOKENHUB_KEY_GPT=...
   # TOKENHUB_KEY_CLAUDE55=...
   # TOKENHUB_KEY_FABLEN=...
   # MODEL_GPT=gpt-6-astra
   # MODEL_CLAUDE55=claude-opus-5-5
   # MODEL_FABLEN=claude-fable-5-2
   ```

> **Note on model separation:** To avoid self-judging bias, our protocol keeps the four roles distinct:
> - **Writers:** `gpt-6-astra`, `gpt-6-sol`, `claude-opus-5-5`
> - **Extractor:** `claude-fable-5-2`
> - **Verifier (`V-tool`) / Gate LLM (`v2b`):** `gpt-6-astra` (never `gpt-6-sol`)
> - **Independent Adjudicator (Census & Audits):** `gpt-6-sol` (blinded to verifier rationales; never adjudicates its own verifier verdicts)

---

## 5. Dataset Preparation & Exact Splits

Raw FinQA and TAT-QA benchmark files are not redistributed in this repository, but the **exact example ID lists** for all three splits are tracked in `experiments/data/*_ids.json`.

### 5.1 Download Raw Benchmarks

1. **FinQA** ([github.com/czyssrs/FinQA](https://github.com/czyssrs/FinQA)): Download `dataset/test.json` and place it at:
   ```text
   experiments/data/finqa_raw/test.json
   ```
2. **TAT-QA** ([github.com/NExTplusplus/TAT-QA](https://github.com/NExTplusplus/TAT-QA)): Download `dataset_raw/tatqa_dataset_dev.json` and place it at:
   ```text
   experiments/data/tatqa_raw/tatqa_dataset_dev.json
   ```

### 5.2 Reconstruct the Exact Sample Splits

Run the following one-liner from the repository root to rebuild `sample10.json`, `sample200.json`, `sample400_seed43.json`, and `sample_tatqa200_seed42.json` from the tracked ID files:

```bash
python3 - <<'EOF'
import json
from pathlib import Path

data_dir = Path("experiments/data")

# 1. FinQA splits (sample10, sample200 dev, sample400 held-out)
finqa_test = json.loads((data_dir / "finqa_raw/test.json").read_text())
finqa_by_id = {ex["id"]: ex for ex in finqa_test}

ids200 = json.loads((data_dir / "sample200_ids.json").read_text())
(data_dir / "sample200.json").write_text(json.dumps([finqa_by_id[i] for i in ids200], indent=2))
(data_dir / "sample10.json").write_text(json.dumps([finqa_by_id[i] for i in ids200[:10]], indent=2))

ids400 = json.loads((data_dir / "sample400_seed43_ids.json").read_text())
assert set(ids200).isdisjoint(ids400), "Dev and held-out splits must not overlap"
(data_dir / "sample400_seed43.json").write_text(json.dumps([finqa_by_id[i] for i in ids400], indent=2))

# 2. TAT-QA-200 split (flattened to FinQA-compatible {id, pre_text, table, post_text, qa} schema)
tatqa_raw = json.loads((data_dir / "tatqa_raw/tatqa_dataset_dev.json").read_text())
tatqa_by_uid = {}
for doc in tatqa_raw:
    pre_text = [p["text"] for p in doc.get("paragraphs", [])]
    table = doc["table"]["table"]
    for q in doc.get("questions", []):
        tatqa_by_uid[q["uid"]] = {
            "id": q["uid"],
            "pre_text": pre_text,
            "post_text": [],
            "table": table,
            "qa": {
                "question": q["question"],
                "answer": q["answer"],
                "answer_type": q.get("answer_type", ""),
                "scale": q.get("scale", ""),
            },
        }

ids_tatqa = json.loads((data_dir / "sample_tatqa200_seed42_ids.json").read_text())
(data_dir / "sample_tatqa200_seed42.json").write_text(
    json.dumps([tatqa_by_uid[u] for u in ids_tatqa], indent=2)
)
print("Reconstructed all splits:", len(ids200), len(ids400), len(ids_tatqa))
EOF
```

---

## 6. End-to-End Reproduction Guide

All commands below assume you run from `experiments/code/`:

```bash
cd experiments/code
```

Long-running generation and verification scripts write line-by-line JSONL checkpoints and are **resume-safe** (re-running skips already completed example IDs).

### Stage 0: Pipeline Smoke Test (P0)

Verify API connectivity, extraction schema, and end-to-end execution across conditions C1–C4 on 10 examples:

```bash
python3 run_p0.py
python3 audit_p0_false_pass.py
```

- **Outputs:** `experiments/results/p0/`

### Stage 1: Closed-Book Generation & Deterministic Rule Baseline (P1a)

Generate 200 closed-book analyst paragraphs per writer (`gpt-6-astra`, `gpt-6-sol`, `claude-opus-5-5`; 600 paragraphs total), extract atomic claims (`extract_v2`), score with the deterministic verifier (`verify.py`), run LLM judges (`J1`/`J2`/`J3`), and audit the rule-based verifier:

```bash
# 1. Generate 200×3 paragraphs + extract claims + rule-based verification
python3 run_p1a.py
python3 summarize_p1a.py

# 2. Run LLM judges (J1 per-claim, J2 per-paragraph, J3 per-claim + calculator)
python3 run_j.py

# 3. Sample 100 rule-error ∩ judge-supported disputes and adjudicate independently (0/100 verifier right)
python3 sample_arb100.py
python3 run_arb100.py

# 4. Re-label existing claims with the repaired rule verifier & check regression + dual audit
python3 reverify_p1a.py
python3 regress_arb100.py
python3 run_dual_audit80.py
```

- **Key outputs:**
  - `experiments/results/p1a/c1_{gpt-6-astra,gpt-6-sol,opus-5-5}.jsonl`
  - `experiments/results/j/arb100_results.jsonl` (reproduces the **0 / 100** deterministic-verifier finding, Section 5.2)
  - `experiments/results/p1a/c1_*_reverify13.jsonl` (reproduces the post-fix collapse to zero hard errors)

### Stage 2: Enforced Recomputation (`V-tool`) & Bidirectional Audits

Validate `V-tool` on the 100 adjudicated disputes, re-verify all 600 FinQA-200 paragraphs (without regenerating text), adjudicate all 92 emitted hard flags (census), and audit 80 stratified supported claims for false passes:

```bash
# 1. Gate 1 & Gate 2 pre-deployment checks for V-tool
python3 regress_vtool100.py
python3 run_vtool_dual80.py

# 2. Full FinQA-200 re-verification with V-tool (no text regeneration)
python3 reverify_p1a_vtool.py

# 3. Full census adjudication of all 92 V-tool hard flags (yields 36 confirmed errors -> Table 1, Figs. 1–3)
python3 census_vtool_hard92.py

# 4. Stratified false-pass audit on 80 V-tool-supported claims (1 / 80 = 1.25%)
python3 run_vtool_false_pass80.py

# 5. Re-score judges against V-tool flags (documents why judge recall is withheld in Section 5.6)
python3 rescore_j_vtool19.py
```

- **Key outputs:**
  - `experiments/results/p1a/c1_*_vtool.jsonl`
  - `experiments/results/p1a/p_confirmed21_summary.json` (Table 1 & Figure 1)
  - `experiments/results/j/vtool_hard_census20/summary.json` (92-flag census, Figures 2 & 3)
  - `experiments/results/j/vtool_false_pass80/` (1.25% false-pass audit)

### Stage 3: Diagnostic Probes (Injection Recall, Answer-Error Disjointness, Adjacent-Row Blind Spot)

```bash
# 1. Probe B: Synthetic error injection (5 error types × 60 = 300 claims) -> Table 2
#    Reproduces 0.0% deterministic recall vs. 92.7% V-tool recall
python3 probe_b_inject.py

# 2. Probe A: Answer-wrong claim recall & 3-way triage of 60 supported claims -> Section 5.5
#    Reproduces 57 / 60 factually true sentences answering a different quantity
python3 probe_a_recall.py
python3 run_probe_a_triage60.py

# 3. Entity-swap probe: swap one operand to adjacent row, same column (n=40) -> Section 5.4
#    Reproduces 10 / 40 (25%) V-tool detection rate
python3 probe_entity_swap40.py
```

- **Key outputs:**
  - `experiments/results/j/probe_b/` (Table 2)
  - `experiments/results/j/probe_a_triage60/summary.json` (Section 5.5)
  - `experiments/results/j/entity_swap40/` (Section 5.4)

### Stage 4: Checkability Gates & Development-Set Ablation (E1)

Verify regression on the 9 confirmed arithmetic errors, run the dev-set gate ablations (`v2a`, `v2a - display scale`, `v2b`), and compare all three verifiers on one shared set of located claims for both Probe B (300) and the adjacent-row probe (40):

```bash
# 1. Regression test: all 9 confirmed dev arithmetic errors must remain flagged
python3 test_gate_arith_true9.py

# 2. Dev-set gate evaluation & ablations -> Table 3 (Section 5.7)
python3 run_e1_smoke20.py
python3 run_e1_full.py census fp probe_b
python3 run_e1_ablation.py
python3 run_e1_v2a_noscale_ablation.py census fp probe
python3 run_e1_v2_probe_fp.py fp probe

# 3. Same-locate fair comparison on 300 injected errors & 40 adjacent-row swaps -> Table 3 & Section 5.4
python3 run_e1_same_locate_probe.py
python3 run_e1_adjrow_gate40.py
```

- **Key outputs:**
  - `experiments/results/e1/e1_ablation_census92.json`
  - `experiments/results/e1/e1_same_locate_probe300.json`
  - `experiments/results/e1/e1_adjrow_gate40.json`

### Stage 5: Frozen Held-Out & Cross-Dataset Evaluation (E2: FinQA-400 + TAT-QA-200)

Evaluate the frozen gates (`v2a`, `v2b`) and `V-tool` on 400 unseen FinQA examples (seed 43) and 200 cross-dataset TAT-QA examples (seed 42), followed by full blind census adjudication of every hard flag:

```bash
# --- FinQA-400 Held-Out (1,200 paragraphs; 174 flags -> 67 confirmed) ---
python3 run_e2_finqa400.py gpt-6-astra gpt-6-sol opus-5-5
python3 run_e2_verify3.py gpt-6-astra gpt-6-sol opus-5-5
python3 census_e2_finqa400.py

# --- TAT-QA-200 Cross-Dataset (600 paragraphs; 79 flags -> 13 confirmed) ---
python3 run_e2_tatqa200.py gpt-6-astra gpt-6-sol opus-5-5
python3 run_e2_tatqa_verify3.py gpt-6-astra gpt-6-sol opus-5-5
python3 census_e2_tatqa200.py
```

- **Key outputs:**
  - `experiments/results/e2/finqa400/census/summary.json` (Tables 4 & 5, FinQA-400 & FinQA-600)
  - `experiments/results/e2/tatqa200/census/summary.json` (Tables 4 & 5, TAT-QA-200)

### Stage 6: Offline Verification Without API Calls

All raw experiment outputs and adjudication records are already committed under `experiments/results/`. You can independently verify every headline table in `paper/main.pdf` **offline with zero API calls**:

```bash
python3 - <<'EOF'
import json
from pathlib import Path

root = Path("experiments/results")

# 1. FinQA-200 dev census (92 flags -> 36 confirmed)
c92 = json.loads((root / "j/vtool_hard_census20/summary.json").read_text())["summary"]
print("Dev census (92 flags):", {k: c92[k] for k in ("n", "program_right", "claim_ok", "by_vtool_label")})

# 2. FinQA-400 held-out census (174 flags -> 67 confirmed)
f400 = json.loads((root / "e2/finqa400/census/summary.json").read_text())
print("FinQA-400 held-out:", {k: f400[k] for k in ("n_pool", "vtool", "v2a", "v2b_gated", "by_writer_confirmed")})

# 3. TAT-QA-200 cross-dataset census (79 flags -> 13 confirmed)
t200 = json.loads((root / "e2/tatqa200/census/summary.json").read_text())
print("TAT-QA-200 held-out:", {k: t200[k] for k in ("n_pool", "vtool", "v2a", "v2b_gated", "by_writer_confirmed")})
EOF
```

You can also re-run the offline summary and rule-regression scripts directly:

```bash
cd experiments/code
python3 summarize_p1a.py
python3 regress_arb100.py
```

---

## 7. Compiling the NeurIPS Paper & Presentation Slides

### 7.1 Compile the NeurIPS 2026 Paper (`paper/main.pdf`)

Using `tectonic` (recommended):

```bash
cd paper
tectonic -X compile main.tex
```

Or using standard TeX Live (`pdflatex` + `bibtex`):

```bash
cd paper
pdflatex main.tex
bibtex main
pdflatex main.tex
pdflatex main.tex
```

### 7.2 Rebuild Presentation Figures & Slides (`slides/FinTechAI_slides_v2.pptx`)

```bash
cd slides/v2
python3 make_figs.py
python3 build_deck.py
```

This regenerates all slide charts in `slides/v2/figs/` and writes the 19-slide deck (with full speaker notes in the presenter notes pane) to `slides/FinTechAI_slides_v2.pptx`.

---

## 8. Core Modules & Prompt Templates Reference

### Core Library Modules (`experiments/code/`)

| Module | Role |
|---|---|
| `llm.py` | OpenAI-compatible HTTP client with automatic retries, parameter normalization (`max_completion_tokens`, temperature handling), and `.env` loader |
| `agents.py` | Writers (`C1`–`C4`), claim extractor (`extract_v2`), and structured JSON parsing with retry logic |
| `table_utils.py` | Table serialization, numeric normalization, scale parsing, and cell lookup utilities |
| `answer.py` | Gold-answer matching (1% relative tolerance / rounding for numbers; normalized span match for TAT-QA text answers) |
| `coverage.py` | Refined numeric token sweep measuring extractor coverage and fabrication rate |
| `verify.py` | First-attempt deterministic rule-based verifier (and its repaired revision) |
| `vtool.py` | Second-attempt enforced-recomputation verifier (`V-tool`): LLM cell/formula localization + AST-evaluated Python comparison |
| `gate_v2a.py` | Frozen rule-based checkability gate (`v2a`, version `e1_gate_v2a_2026-12-08`) |
| `gate_v2a_noscale.py` | Ablation variant of `v2a` removing display-scale enumeration |
| `gate_v2_interpret.py` | Frozen blind interpret-then-verify gate (`v2b`, version `e1_gate_v2b_interpret_c_2026-12-08`) |

### Prompt Templates (`experiments/prompts/`)

| Prompt File | Pipeline Role |
|---|---|
| `gen_v1.txt` | Closed-book analyst commentary generation (`C1`, 120–180 words) |
| `extract_v1.txt`, `extract_v2.txt` | Atomic numerical claim extraction (`v2` enforces verbatim row/column copying) |
| `vtool_verify.txt` | `V-tool` cell localization and explicit formula generation (no verdict requested) |
| `interpret_assert.txt` | Blind claim interpretation (`v2b`, receives claim text + table schema only, *no cell values*) |
| `j1_claim.txt`, `j2_para.txt`, `j3_claim.txt` | LLM judge baselines (per-claim, per-paragraph, per-claim + calculator) |
| `arbiter_claim.txt` | Independent dispute adjudication (`arb100`) |
| `vtool_hard_census.txt` | Independent blind census adjudication for hard flags (`FinQA-200`, `FinQA-400`, `TAT-QA-200`) |
| `vtool_false_pass_audit.txt` | Independent false-pass audit on `V-tool`-supported claims |
| `probe_a_triage.txt` | Three-way triage of answer-wrong / claim-supported cases |

---

## 9. Team Contributions

| Member | Responsibilities |
|---|---|
| **Yingying Zhang (张荧滢)** | Overall study design, verification & bidirectional audit framework, main manuscript drafting & final integration |
| **Zijian Mei (梅子健)** | Related work survey, numerical error taxonomy, qualitative failure examples |
| **Donglin Ge (葛东林)** | Dataset preparation, writer generation pipeline, extraction coverage & abstention analysis |
| **Xiaotian Lu (陆晓天)** | Verifier comparison (`verify.py` vs. `V-tool`), synthetic error-injection benchmark (`Probe B`), figures |
| **Zhikai Chen (陈智凯)** | Checkability gates (`v2a` / `v2b`), development ablation (`E1`), held-out evaluation (`E2`: FinQA-400 & TAT-QA-200) |

---

## 10. Citation

If you find this repository or methodology useful, please cite:

```bibtex
@misc{zhang2026rightanswer,
  title  = {Right Answer, Wrong Numbers: Measuring Numerical Faithfulness in LLM-Written Financial Commentary},
  author = {Zhang, Yingying and Mei, Zijian and Ge, Donglin and Lu, Xiaotian and Chen, Zhikai},
  year   = {2026},
  note   = {FinTech and Artificial Intelligence Course Project, Fudan University}
}
```
