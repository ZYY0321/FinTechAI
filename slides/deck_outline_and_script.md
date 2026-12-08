> **Superseded (2026-12-08).** The current deck is `slides/FinTechAI_slides_v2.pptx`, built by `slides/v2/build_deck.py`; the speaker script is `slides/v2/notes.py`. This file is kept for history only.

# Presentation: slide content + speaker script

15 minutes. Academic format: numbered neutral section titles, three-line tables, no slogan titles, no decorative diagrams.
Result A is final and fully adjudicated. The judge comparison is deliberately not reported; slide 8 explains why. Numbers still marked `[N]` belong to Result B and the remedies, which are pending.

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

Worked example, confirmed by adjudication. Left: the paragraph written by claude-opus-5-5 for RSG 2012, with the faulty sentence marked. Right: four rows of the source table, with the correct cell marked.
Bottom: the model answers 41.4%, which is correct and was scored correct; the paragraph around it states a figure that is not in the table for the period it names.

**Script.**
Here is the situation we are concerned with, and it is easier to show than to describe. An analyst asks a model about Republic Services' allowance for doubtful accounts, specifically how much the additions charged to expense changed between 2011 and 2012. The model answers forty-one point four per cent, which is correct, and on any question-answering benchmark this example scores full marks and we move on. But read the rest of what it wrote. Towards the end of the paragraph it says that the allowance balance was itself down from fifty point nine million at the beginning of 2010. If you look at the table on the right, the beginning balance for 2010 is fifty-five point two million. Fifty point nine is the beginning balance for 2011, one column across. Nothing about this is a hallucinated company or an invented figure — the number is real, it is simply attached to the wrong year, and it sits in a sentence that reads perfectly well. The question this paper asks is how often that happens in commentary we have already marked as correct, and whether we can measure it reliably.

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

Figure 1: P(paragraph contains at least one wrong number | final answer correct), by model, with bootstrap 95% confidence intervals. Paired bars per writer: before adjudication vs confirmed, with 95% CIs. sol [0.000, 0.055] · astra [0.000, 0.071] · opus [0.043, 0.203]. 200 examples per writer.
Headline: **2–12% of answer-correct paragraphs contain at least one confirmed wrong number** (sol 0.022, astra 0.030, opus 0.116). Every error was individually adjudicated; before adjudication the same pipeline said 3–20%.

**Script.**
This is our first result. Among the paragraphs whose final answer is correct — that is, the ones a question-answering benchmark would score as a success — between two and twelve per cent still contain at least one incorrect number somewhere else in the text, where every one of those errors has been checked individually rather than taken from the verifier's word. The interval shown is a bootstrap confidence interval over examples. What this says is that answer accuracy and numerical faithfulness are genuinely different quantities, and that reporting only the first one gives a reader a misleading picture of how reliable the writing is.

---

## Slide 7 — 6. Which kinds of error survive a correct answer

Figure 2: error-type distribution within answer-correct paragraphs.
Confirmed errors inside answer-correct paragraphs: unsupported 7 · period 4 · arithmetic 3. Pooled confirmed errors overall: period 12 · unsupported 11 · arithmetic 9 · scale 3 · line item 1.

**Script.**
It is also worth asking what kind of errors these are, because that shapes what one can do about them. In our data the single largest category is plain arithmetic, followed by scale and unit confusions and by values with no support in the source at all. That ordering matters for the last part of the talk. Arithmetic being the largest category is in one sense encouraging, because a calculator ought to address it directly, and so the interesting question becomes whether handing the writer a calculator actually removes those errors in practice; the roughly two fifths of errors that are scale confusions or unsupported figures, on the other hand, are not something a calculator can help with at all.

---

## Slide 8 — 7. Two verifiers, two opposite failures

Figure 3: census accuracy of each verifier label — arithmetic 14.5% (n=62), unsupported 84.6% (n=13), period 92.3% (n=13), scale 100% (n=3), line item 100% (n=1).
Figure 2 beside it: recall on 300 injected errors — deterministic rules 0%, enforced recomputation 92.7%.

**Script.**
Our second result is about the measuring instrument rather than the writers, and it has two halves that point in opposite directions. The deterministic verifier we built first, which checks claims by rule and recomputation in code, turned out to flag errors that were not errors: of a hundred disputed cases we adjudicated, it was wrong in every single one, and once we had repaired the faults that caused that, it detected none of three hundred errors we deliberately injected. Enforced recomputation, where a model locates the cells and writes the formula but the program decides whether the numbers agree, recovers ninety-three per cent of those injected errors. However, it fails in its own way, and the census on the left shows exactly where: it is reliable on periods, on line items and on unsupported values, and it is right only about one time in seven when it reports an arithmetic error — which is also the error it reports most often.

---

## Slide 9 — 8. Why that happens, and why it matters

Classification of the 53 incorrect arithmetic flags: convention mismatch 23 · arguable 14 · approximation 8 · no computation at all 4 · aggregation statement 4.
Examples: "remained unchanged at $85 billion" · "roughly one dollar in seven" · "nearly doubled".

**Script.**
When we classified those false flags, the reason turned out to be instructive. In about half the cases there genuinely is a computation, but the convention differs — which year serves as the base, whether a figure is a ratio or a percentage, how the result is rounded. In the rest there is no computation to check at all: the sentence says that a quantity remained unchanged, or that something roughly doubled, and the verifier, having been asked to verify, obligingly invents a formula and then reports that the formula does not come out. The lesson we take from this is that the difficult half of the problem is not doing the arithmetic. It is deciding whether a sentence is making a checkable numerical assertion in the first place, and neither of our verifiers makes that judgement explicitly.

---

## Slide 9b — 8b. What we are not reporting

One line: we ran the LLM-judge comparison and are not reporting it.

**Script.**
We should mention an experiment we ran and decided not to report. We had intended to compare these verifiers against a language model acting as a judge, and the first numbers looked quite striking: the judges recovered only a third of the errors our verifier had flagged. But the census then told us that most of those flags were not errors, so a judge that refused to confirm them was simply right, and the apparent gap was in large part a measurement of our own mistakes. Restricted to the errors we could confirm, the sample is too small to say anything. This was the third occasion in the project where something unvalidated nearly became our ground truth, and in each case what caught it was auditing the reference rather than the system we were pointing it at.

---
## Slide 10 — 9. What the verifier still cannot see

One number: adjacent-row operand swap, detection 10/40 = 25%, against 80% when the substituted value is arbitrary.

**Script.**
There is one more limitation we want to put on the record, because it bounds everything on the earlier slides. Our verifier locates the cells a claim refers to by following the claim's own description, which means that when a writer has quoted the wrong row, the verifier is led to the same wrong row, recomputes consistently from it and finds nothing amiss. We tested this by taking supported claims and swapping one operand for the value in the neighbouring row, so that the magnitude stays plausible, and detection fell to one case in four. What the method detects, in other words, is implausibility rather than misattribution — and misattribution is precisely the quiet failure that matters in financial writing. The rates we reported are therefore lower bounds, and they are loosest exactly where one would most want them to be tight.

---
## Slide 11 — 10. Limitations

Bullets: single dataset of US filings; short paragraphs rather than full reports; only numeric claims, not qualitative language such as "strong growth"; extraction errors propagate into the measurement; human audit covers 30 claims.

**Script.**
We should be clear about what this does not establish. All of our evidence comes from one dataset of US filings and from short paragraphs rather than full reports; we check numbers and not qualitative characterisations such as calling growth strong; and because extraction sits upstream of verification, any claim the extractor mangles is a claim we cannot judge. The thirty claims we are checking by hand are there to put a bound on the last of these, not to remove it.

---

## Slide 12 — 11. Conclusion

Three lines: answer accuracy and numerical faithfulness rank these systems differently; both verification strategies fail, in opposite directions; the hard part is deciding what is checkable, not doing the arithmetic.

**Script.**
To summarise: if a system writes financial commentary, the score it earns on a question-answering benchmark does not tell you how trustworthy its numbers are, and in our three writers it ranks them in the opposite order. Checking those numbers automatically is harder than it appears — a deterministic checker flagged errors that were not there and then, once corrected, found none that were, while enforced recomputation works well except on the category it invokes most often. What we would leave you with is the part that surprised us most: the difficult judgement is not arithmetic but deciding whether a sentence is making a checkable claim at all. Thank you — we are happy to take questions.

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
