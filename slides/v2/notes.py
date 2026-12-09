"""Speaker script, keyed by slide number. Written to be read aloud."""

NOTES = {
1: (
    "Good afternoon. Our project studies one weakness of language models that write financial commentary: a model can "
    "answer a question about a filing correctly and still state other numbers in the same paragraph that the filing "
    "does not support. We measured how often that happens for three current models, and because measuring it "
    "reliably proved harder than the question itself, part of this talk is about how we made the measurement "
    "trustworthy."
),
2: (
    "The example comes from the 2012 annual report of Republic Services. Asked for the percentage change in additions "
    "charged to expense between 2011 and 2012, claude-opus-5-5 answers 41.4 per cent, which matches the gold answer, "
    "so a question-answering benchmark gives this output full marks. The same paragraph then says the allowance "
    "balance was down from 50.9 million dollars at the beginning of 2010, where the table gives 55.2 million for "
    "2010 and 50.9 million for 2011. The figure is real but attached to the wrong year, and because the sentence "
    "reads naturally a reader has little reason to check it."
),
3: (
    "Output of this kind is usually evaluated in one of two ways, and neither of them measures this error. Financial "
    "question-answering benchmarks such as FinQA and TAT-QA compare a single final answer with a gold value, so any "
    "other number in the text is never examined. Claim-level factuality methods such as FActScore ask a model whether "
    "each statement is supported, which works well for names and dates, whereas a growth rate or a margin has to be "
    "recomputed from several cells before it can be checked. Our research question therefore has two parts: how often "
    "a paragraph with a correct final answer still contains a wrong number, and whether that frequency can be measured "
    "reliably enough to report."
),
4: (
    "The method has three stages. A writer model produces a short analyst paragraph from a FinQA table and the text "
    "around it; an extractor then turns every number in the paragraph into an atomic claim with its value, scale, "
    "period and line item, and for derived values also the operation and operands; and a verifier checks each claim "
    "against the source. In the worked example, the extracted claim refers to the opening balance of 2010, the "
    "verifier reads 55.2 million in that cell, finds 50.9 million under 2011 instead, and therefore labels the claim "
    "as a period error. When the relevant cells cannot be located, the verifier abstains rather than guessing."
),
5: (
    "The five error types are easiest to follow through confirmed cases from our own data. A period error attaches a "
    "real figure to the wrong year. An unsupported value is one the source never states, as when a range of 400 to "
    "450 million dollars becomes a single expected amount. An arithmetic error starts from the right numbers and "
    "computes the wrong result, here a 309 per cent difference reported as 75.5 per cent. A scale error misreads what "
    "a number measures, such as an index value read as a share price, and a line-item error takes the wrong row."
),
6: (
    "The study uses 200 examples from the FinQA test set, which gives 600 paragraphs and about seven thousand "
    "numerical claims across the three writers, all generated at temperature zero. In the final verifier a model "
    "locates the cells and writes the formula, while the comparison between the computed and the stated value is "
    "carried out in Python. Every error we report was then adjudicated by a different model with its own Python "
    "interpreter, which never judges its own output and does not see the verifier's reasoning. The main metric is "
    "the share of answer-correct paragraphs that contain at least one wrong number, with bootstrap confidence "
    "intervals over examples."
),
7: (
    "Several problems in the measurement itself had to be fixed first. Extraction failed on up to 46 per cent of "
    "paragraphs at a rate that differed between writers, which would have biased the comparison; the cause was "
    "truncated output. Almost a third of claims went unverified because the extractor paraphrased row labels, and "
    "requiring verbatim labels largely fixed that. We then measured each part rather than assuming it worked: "
    "coverage against a sweep of all number tokens, false passes on eighty adjudicated claims, and recall on three "
    "hundred injected errors."
),
8: (
    "Between 2 and 12 per cent of the paragraphs with a correct final answer still contain at least one confirmed "
    "wrong number. Because the verifier raised only 92 flags in total, we adjudicated every one of them rather than a "
    "sample; taking the flags at face value would have produced an estimate almost four times higher for gpt-6-astra "
    "and between one and a half and two times higher for the other two writers. The confidence intervals separate "
    "claude-opus-5-5 from the other two writers but not gpt-6-astra from gpt-6-sol. That separation is worth noting, "
    "since claude-opus-5-5 has the lowest answer accuracy of the three while carrying the most confirmed errors, so "
    "answer accuracy alone would not reveal which writer is least reliable with numbers."
),
9: (
    "Part of the difference between the writers comes from how many numbers they commit to. claude-opus-5-5 states "
    "about ten numerical claims per hundred words, compared with seven to eight for the other two writers, and it "
    "produces between seven and sixteen times as many confirmed errors per hundred words. Across all 36 confirmed "
    "errors, the most common types are a figure attributed to the wrong period and a figure that does not appear in "
    "the source at all, while arithmetic accounts for only nine."
),
10: (
    "Arriving at a verifier that we could trust took two designs, and they failed in opposite ways. The first used "
    "deterministic rules, matching each claim to table cells and recomputing in code; when we adjudicated a hundred of "
    "the disputes it raised, it was wrong in every case, and after we repaired the faults behind those false alarms it "
    "no longer detected any of three hundred injected errors. The second design, enforced recomputation, asks a model "
    "to locate the cells and write the formula but leaves the decision to Python. It detects 92.7 per cent of the "
    "injected errors, and of eighty claims it had accepted, only one turned out to be wrong."
),
11: (
    "Injected errors only show whether the verifier catches mistakes, not whether the mistakes it reports on real text "
    "are genuine, so we adjudicated all 92 flags it raised on the generated paragraphs. Only 36 of them were "
    "confirmed, but the accuracy differs sharply between labels: for periods, unsupported values, scale and line "
    "items, 27 of 30 flags were correct, whereas for arithmetic only 9 of 62 were. Since arithmetic is also the label "
    "the verifier assigns most often, this one category accounts for almost all of the false alarms, and the main "
    "table therefore counts confirmed errors only."
),
12: (
    "We classified the 53 incorrect arithmetic flags by cause. In 23 a calculation is present but the verifier assumed "
    "a different convention: another base year, a ratio instead of a percentage, a different rounding. In 16 there is "
    "no calculation at all, because the sentence gives an approximation such as one dollar in seven, says a figure "
    "remained unchanged, or describes how totals relate. Asked to verify, the verifier supplies a formula anyway and "
    "then reports that it does not match. The harder step in checking financial prose is deciding whether a sentence "
    "makes a checkable claim, not carrying out the arithmetic."
),
13: (
    "Both failures point at the same missing step, so we added one: before any value is retrieved, the verifier fixes "
    "what the sentence asserts. It decides which of five kinds of claim is being made, takes the direction and the base "
    "of a comparison from the wording rather than choosing whichever fits, and applies a tolerance declared in advance "
    "for hedges such as roughly or nearly. We built two versions. One applies these decisions as rules and raises "
    "precision from 39 to 46 per cent; the other has a model write out the reading first, which raises precision less "
    "but detects 96 per cent of injected errors against 92, and wrongly passes fewer claims. Agreeing with correct "
    "writing and resisting wrong writing turn out to be two different purchases."
),
14: (
    "The gate addresses the flags that were wrong, and the next question is whether it also recovers errors that were missed.  It finds the relevant cells by following the claim's own "
    "description, so when a writer has quoted the wrong row, the verifier tends to read the same wrong row and finds "
    "the claim consistent. When we swapped one operand in correct claims for the value in the neighbouring row, only "
    "10 of 40 swaps were detected, compared with 80 per cent of injected errors in which the stated value itself was "
    "replaced. The reported rates are therefore lower bounds, and they are least tight for exactly the kind of "
    "misattribution that matters most in financial writing."
),
15: (
    "Three times an estimate that looked reasonable turned out to rest on a reference nobody had checked. The first "
    "verifier suggested more than half of the answer-correct paragraphs were faulty, but its flags were false alarms. "
    "We then assumed a claim must be false whenever the final answer was wrong, and 57 of 60 such claims were true "
    "statements about another quantity. A comparison with LLM judges rested on 92 flags that were mostly not errors. "
    "Each time the pipeline was internally consistent, and only an audit of the reference exposed the problem."
),
16: (
    "The results have clear limits. They come from one dataset of US filings and from short paragraphs; only numerical "
    "claims are checked; 36 confirmed errors separate one writer but do not rank all three; and the adjudicator is a "
    "model rather than a human expert. Work now in progress addresses these directly: the study is being extended to "
    "600 FinQA examples and 200 from TAT-QA with the gate frozen beforehand, the judge comparison repeated on "
    "confirmed errors, and the tool and revision conditions evaluated."
),
17: (
    "To conclude: a correct answer does not ensure the numbers around it are correct. Between 2 and 12 per cent of "
    "such paragraphs contain a confirmed wrong number, and the writer with the lowest answer accuracy has the highest "
    "rate. Measuring this was the harder half, because deciding what a sentence asserts turns out to matter more than "
    "computing it. Thank you, and we are happy to take questions."
),
18: "",
19: "",
}
