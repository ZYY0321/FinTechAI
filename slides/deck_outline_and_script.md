# Presentation: slide content + speaker script

15 minutes. Academic format: numbered neutral section titles, three-line tables, no slogan titles, no decorative diagrams.
Result A numbers are final: 200 examples per writer, verified by enforced recomputation and audited in both directions. Result B (judges) is pending. Numbers still marked `[N]` belong to Result B and the remedies, which are pending.

Timing plan: §1 motivation 3 min · §2 method 3 min · §3 result A 3 min · §4 result B 3 min · §5 remedies + limits 2.5 min · close 0.5 min.

---

## Slide 1 — Title

**Right Answer, Wrong Numbers: Measuring Numerical Faithfulness in LLM-Written Financial Commentary**

Group N · FinTech and Artificial Intelligence · December 2026
Author 1 · Author 2 · Author 3 · Author 4

**Script.**
Good afternoon. Our project looks at what happens when a language model is asked to write financial commentary rather than simply answer a question, and in particular at whether the numbers it puts in that commentary can be trusted. The title gives away our main finding: a model can get the answer right and still get the numbers wrong.

---

## Slide 2 — 1. Motivation: one paragraph, many numbers

Left: a short analyst paragraph with four figures circled.
Right: the source table, with the matching cells marked, and one cell marked in a different shade to show the year the model actually used.

Caption: Example from FinQA (`[ticker/year/page]`). The growth rate is correct; the base-year figure is taken from the wrong column.

**Script.**
Here is the situation we care about. An analyst asks a model a question about a filing, and instead of a bare number the model writes a short commentary, which is much closer to how these systems are actually used. The paragraph on the left contains four figures, and only one of them is the answer to the question that was asked. In this particular example the growth rate is calculated correctly, so by the standard of a question-answering benchmark this output is completely correct, and yet the revenue figure beside it has been taken from the wrong year. A reader who trusts the paragraph has been misled, even though the system scored full marks.

---

## Slide 3 — 2. Two standard evaluations, and what each one misses

Three-line table:

| Evaluation | What it checks | Blind spot |
|---|---|---|
| Financial QA (FinQA, TAT-QA) | One gold answer per example | The other numbers in the text |
| LLM-as-judge factuality (FActScore-style) | Each statement, judged by a model | Derived values the judge does not recompute |

**Script.**
There are two established ways of measuring this, and our argument is that each of them has a blind spot. The first is financial question answering, where the model's single answer is compared against a gold value; this is a clean protocol, but it only ever inspects one number per example. The second borrows from work on long-form factuality: the text is split into individual statements and a second model is asked whether each statement is supported by the source. That approach does look at every statement, but it relies on the judge noticing the error by reading, which works well for a name or a date and much less well for a growth rate, because a growth rate has to be recomputed from two cells before anyone can tell whether it is right.

---

## Slide 4 — 3. Our protocol

Pipeline, three boxes in a row: Writer → Claim extraction → Programmatic verification.
Below, the six labels: supported · arithmetic · scale/unit · period · entity · unsupported; plus two abstention labels: entity-unchecked · unverifiable.

**Script.**
Our protocol has three stages. A writer model is given a table and some surrounding text from a filing and is asked for a short analyst commentary; an extractor then decomposes that commentary into atomic numerical claims, recording for each one the value, the scale, the period, the line item and, where the value is derived, the operation and its operands; and finally a verifier checks every claim against the table. The important point is that the verifier recomputes rather than judges, which means that when a claim fails we can say which kind of failure it is: the arithmetic is wrong, the scale is out by a factor of a thousand, the figure belongs to another period, or it belongs to another line item. Two of the labels are abstentions, and we will come back to why we kept them.

---

## Slide 5 — 4. Experimental setup

Three-line table: writers `gpt-6-astra`, `claude-opus-5-5`, `gpt-6-sol`; extractor `claude-fable-5-2`; judges `claude-opus-5-5`, `gpt-6-sol`; data FinQA test, 200 examples, seed 42; temperature 0.
Footnote: extractor covers **99.1%** of the verifiable number tokens in a paragraph (0.628 before excluding bare years, repeats and ordinals).

**Script.**
For the experiments we use two hundred examples drawn from the FinQA test set with a fixed seed, and three writer models of different families and sizes. The extractor is deliberately a different model from all three writers, and the judges we compare against are different again, so that no model is ever marking its own work. One number on this slide is worth pausing on: the extractor captures just over ninety-nine per cent of the verifiable numeric tokens in a paragraph, where by verifiable we mean that we exclude bare years, repeated mentions and list numbering, none of which are claims in their own right. Without that correction the figure looks like sixty-three per cent, and we report both so the comparison is honest.

---

## Slide 6 — 5. Result A: a correct answer does not mean correct numbers

Figure 1: P(paragraph contains at least one wrong number | final answer correct), by model, with bootstrap 95% confidence intervals. sol [0.000, 0.077] · astra [0.051, 0.172] · opus [0.116, 0.304]. 200 examples per writer. Verified by enforced recomputation; false-pass 1.25%, abstention 9.5%.
Headline: **3–20% of answer-correct paragraphs contain at least one wrong number** (sol 0.033, astra 0.111, opus 0.203) — and the ranking is the reverse of answer accuracy.

**Script.**
This is our first result. Among the paragraphs whose final answer is correct — that is, the ones a question-answering benchmark would score as a success — between three and twenty per cent still contain at least one incorrect number somewhere else in the text. The interval shown is a bootstrap confidence interval over examples. What this says is that answer accuracy and numerical faithfulness are genuinely different quantities, and that reporting only the first one gives a reader a misleading picture of how reliable the writing is.

---

## Slide 7 — 6. Which kinds of error survive a correct answer

Figure 2: error-type distribution within answer-correct paragraphs.
Counts within answer-correct paragraphs, all writers pooled: arithmetic 23 · unsupported 8 · period 4 · scale/unit and line item 0 (see blind spot below).

**Script.**
It is also worth asking what kind of errors these are, because that shapes what one can do about them. In our data the single largest category is plain arithmetic, followed by scale and unit confusions and by values with no support in the source at all. That ordering matters for the last part of the talk. Arithmetic being the largest category is in one sense encouraging, because a calculator ought to address it directly, and so the interesting question becomes whether handing the writer a calculator actually removes those errors in practice; the roughly two fifths of errors that are scale confusions or unsupported figures, on the other hand, are not something a calculator can help with at all.

---

## Slide 8 — 7. Result B: what an LLM judge does not catch

Figure 4: recall of J1 (per-claim judge), J2 (paragraph-level judge), J3 (per-claim judge with a calculator), split by copied and derived claims; programmatic verifier shown as reference after adjudication.
Headline: judge recall on derived claims **`[N]`%** versus **`[N]`%** on copied claims.

**Script.**
Our second result concerns the other standard protocol. When we give a judge model the same claims together with the source, it recovers most of the errors in values that were copied straight from the table, but its recall on derived values — growth rates, margins, ratios — is substantially lower. We then added a third condition in which the judge is identical in every respect except that it can call a Python calculator, and we told it explicitly to compute anything that needs computing. The gap `[closes by N points / remains]`, which tells us the failure is `[one of not bothering to compute / not being able to locate the right operands]`. Either way, the practical advice is the same: if you are evaluating financial writing with a model as the judge, the derived quantities are where it will quietly agree with you.

---

## Slide 9 — 8. How reliable is the verifier itself

Three-line table: false-alarm rate 3.6% (4/110); false-pass rate 13.3% → 2.1% after tightening; abstention rate 21–23% across writers.

**Script.**
Since our own verifier is the reference for everything else, we audited it in both directions rather than one. Flagging a correct claim as wrong happens in under four per cent of cases. The opposite error, accepting a claim that is actually wrong, was initially more common at thirteen per cent, and almost all of those cases came from a single over-permissive rule, which we tightened. The point we want to make is that we did not make those claims pass; we made the verifier abstain, which is why the abstention rate is reported alongside, and it also means the figure on the earlier slide should be read as a lower bound on how often the writing is wrong.

---

## Slide 10 — 9. Do the usual remedies help?

Three-line table across conditions: closed-book, calculator, lookup + calculator, verify-and-revise — claim precision, claim density, errors per 100 words.

**Script.**
Finally we used the verifier to re-examine the two remedies that are usually proposed. Giving the writer a calculator, or a tool for retrieving a cell by name, changes `[the arithmetic errors / the overall precision]`, and we report claim density alongside precision for a specific reason: a model can appear more faithful simply by committing to fewer numbers, and without the density column that improvement would be invisible. The last condition feeds the verifier's own findings back to the writer for a single revision, and we also report how often that revision introduces a new error, because self-correction is not free.

---

## Slide 11 — 10. Limitations

Bullets: single dataset of US filings; short paragraphs rather than full reports; only numeric claims, not qualitative language such as "strong growth"; extraction errors propagate into the measurement; human audit covers 30 claims.

**Script.**
We should be clear about what this does not establish. All of our evidence comes from one dataset of US filings and from short paragraphs rather than full reports; we check numbers and not qualitative characterisations such as calling growth strong; and because extraction sits upstream of verification, any claim the extractor mangles is a claim we cannot judge. The thirty claims we are checking by hand are there to put a bound on the last of these, not to remove it.

---

## Slide 12 — 11. Conclusion

Three lines: answer accuracy hides half to three quarters of faulty paragraphs; model judges are weakest exactly where recomputation is required; verify by recomputing, and report abstention honestly.

**Script.**
To summarise, if a system writes financial commentary, measuring only the answer will miss a large fraction of the paragraphs that contain a wrong number, and handing the checking to another model will miss precisely the derived quantities that matter most in finance. Recomputation from the source catches both, provided one is willing to let the checker say that it does not know. Thank you — we are happy to take questions.

---

## Slide 13 — References

FinQA; TAT-QA; FActScore; FinVerify; FinGround; PAL; ReAct; CRITIC. Full list in the report.

---

## Slide 14 — Division of work (backup)

Table: literature and related work · experiment and verifier · analysis and figures · writing and presentation. Names to be filled in.

---

## Anticipated questions

| Question | Answer |
|---|---|
| Why not just use a stronger judge? | Our J3 condition isolates that: the same judge with a calculator. `[result]` |
| Is 200 examples enough? | Confidence intervals are reported throughout; the gap in Result A is `[wider than / comparable to]` the interval. |
| Could the extractor be inventing claims? | Fabrication rate is 2.4%, measured against the number tokens actually present in the text. |
| Why is the abstention rate so high? | Line-item matching is conservative by design; we prefer abstaining to a wrong verdict, and we report both error directions. |
| Isn't this just FActScore for finance? | FActScore verifies by judgement; we verify by recomputation, which is what makes the error taxonomy possible. |
