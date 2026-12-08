"""Speaker script, one entry per slide number. Written to be read aloud."""

NOTES = {
1: (
    "Good afternoon. Our project studies a specific weakness of language models that write financial commentary, "
    "namely that a model can give the correct answer to a question about a company filing and still state other "
    "numbers in the same paragraph that do not match the filing. We measured how often this happens for three "
    "current models, and since measuring it reliably turned out to be harder than the question itself, a large part "
    "of this talk is also about how we made sure the measurement could be trusted."
),
2: (
    "The example comes from the 2012 annual report of Republic Services. The question asks for the percentage change "
    "in the additions charged to expense between 2011 and 2012, and claude-opus-5-5 answers 41.4 per cent, which "
    "matches the gold answer, so a question-answering benchmark would give this output full marks. The paragraph "
    "that the model wrote around this answer, however, also says that the allowance balance was down from 50.9 "
    "million dollars at the beginning of 2010. In the source table the balance at the beginning of 2010 is 55.2 "
    "million, whereas 50.9 million is the balance at the beginning of 2011, so the figure is genuine but attached to "
    "the wrong year. Because the sentence reads naturally, a reader has little reason to check it, and this is the "
    "kind of error that our study sets out to count."
),
3: (
    "Output of this kind is usually evaluated in one of two ways, and neither of them measures this error. Financial "
    "question-answering benchmarks such as FinQA and TAT-QA compare a single final answer with a gold value, so any "
    "other number in the text is never examined. Claim-level factuality methods such as FActScore break the text "
    "into statements and ask a model whether each one is supported by the source, which works well for names and "
    "dates; a growth rate or a margin, however, has to be recomputed from several cells before it can be checked, and "
    "a judge that only reads the table may accept a plausible but wrong value. Our research question therefore has "
    "two parts: how often a paragraph with a correct final answer still contains a wrong number, and whether that "
    "frequency can be measured reliably enough to report."
),
4: (
    "The method has three stages. Each of three writer models produces a short analyst paragraph from a FinQA table "
    "and the text around it. An extractor model then turns every number in that paragraph into an atomic claim, "
    "recording its value, scale, period and line item, and for derived values also the operation and the operands. "
    "Finally, a verifier checks each claim against the source and assigns one of six labels, so that an error is not "
    "only detected but also classified, for example as an arithmetic mistake, a figure from the wrong year, or a "
    "value that does not appear in the source at all. When the verifier cannot locate the relevant cells it abstains "
    "instead of guessing, and the abstention rate is reported together with every result."
),
5: (
    "The study uses 200 examples from the FinQA test set, which gives 600 paragraphs across the three writers, all "
    "generated at temperature zero. The extractor covers 99.1 per cent of the checkable number tokens in a "
    "paragraph, a figure that we measured against a regular-expression sweep rather than assumed. In the final "
    "verifier a model locates the cells and writes the formula, while the comparison between the computed and the "
    "stated value is carried out in Python. Every error that we report was then adjudicated by a different model "
    "with its own Python interpreter, which never judges its own output and does not see the reasoning of the "
    "verifier. The main metric is the share of answer-correct paragraphs that contain at least one wrong number, "
    "with bootstrap confidence intervals computed over examples."
),
6: (
    "Between 2 and 12 per cent of the paragraphs with a correct final answer still contain at least one confirmed "
    "wrong number. Because the verifier raised only 92 flags in total, we adjudicated every one of them rather than "
    "a sample; taking the flags at face value would have produced an estimate almost four times higher for "
    "gpt-6-astra and between one and a half and two times higher for the other two writers. The confidence intervals separate claude-opus-5-5 from the other two writers, but they do not "
    "separate gpt-6-astra from gpt-6-sol, so we make no claim about the order of those two. The separation that does "
    "hold is worth noting, since claude-opus-5-5 has the lowest answer accuracy of the three while also carrying the "
    "most confirmed errors in its prose, which means that answer accuracy alone would not reveal which of these "
    "writers is least reliable with numbers."
),
7: (
    "Part of the difference between the writers comes from how many numbers they commit to. claude-opus-5-5 states "
    "about ten numerical claims per hundred words, compared with seven to eight for the other two writers, and it "
    "produces between seven and sixteen times as many confirmed errors per hundred words. Across all 36 confirmed "
    "errors, the most common types are a figure attributed to the wrong period and a figure that does not appear in "
    "the source at all, while arithmetic accounts for only nine. Within the paragraphs that have a correct final "
    "answer, the errors of gpt-6-astra are all unsupported figures, whereas claude-opus-5-5 shows period, arithmetic "
    "and unsupported errors in similar numbers."
),
8: (
    "Arriving at a verifier that we could trust took two designs, and they failed in opposite ways. The first design "
    "used deterministic rules, matching each claim to table cells and recomputing the value in code. When we "
    "adjudicated a hundred of the disputes it raised, it was wrong in every case, and after we had repaired the "
    "faults behind those false alarms, it no longer detected any of the three hundred errors that we had "
    "deliberately injected into correct claims. The second design, which we call enforced recomputation, asks a "
    "model to locate the cells and write the formula but leaves the decision to Python. It detects 92.7 per cent of "
    "the injected errors, and in an audit of eighty claims that it had accepted as supported, only one turned out to "
    "be wrong."
),
9: (
    "Injected errors only show whether the verifier catches mistakes; they do not show whether the mistakes it "
    "reports on real text are genuine. We therefore adjudicated all 92 flags that it raised on the generated "
    "paragraphs. Only 36 of them, or 39 per cent, were confirmed, but the accuracy differs sharply between labels: "
    "for periods, unsupported values, scale and line items, 27 of 30 flags were correct, whereas for arithmetic only "
    "9 of 62 were. Since arithmetic is also the label that the verifier assigns most often, this single category "
    "accounts for almost all of the false alarms, and for this reason the main table counts confirmed errors only."
),
10: (
    "We then classified the 53 incorrect arithmetic flags by their cause. In 23 of them a calculation is present, but "
    "the verifier assumed a different convention, for instance a different base year, a ratio instead of a "
    "percentage, or a different rounding. In 16 cases there is no calculation to check at all, because the sentence "
    "gives an approximation such as one dollar in seven, states that a figure remained unchanged, or describes how "
    "totals relate to each other. Since the verifier has been asked to verify, it supplies a formula for these "
    "sentences anyway and then reports that the formula does not match the text. This suggests that the difficult "
    "step in checking financial prose is deciding whether a sentence makes a checkable numerical claim at all, rather "
    "than carrying out the arithmetic."
),
11: (
    "There is also a limit on what the verifier can detect. It finds the relevant cells by following the claim's own "
    "description, so when a writer has quoted the wrong row, the verifier tends to read the same wrong row and finds "
    "the claim consistent. To measure this effect, we replaced one operand in otherwise correct claims with the value "
    "from the neighbouring row, which keeps the magnitude plausible, and only 10 of 40 such substitutions were "
    "detected, compared with 80 per cent for injected line-item errors in which the stated value itself was replaced. The error rates reported earlier "
    "are therefore lower bounds, and they are least tight for exactly the kind of misattribution that matters most in "
    "financial writing."
),
12: (
    "On three occasions during the project, an estimate that looked reasonable turned out to depend on a reference "
    "that had never itself been checked. The first verifier suggested that more than half of the answer-correct "
    "paragraphs were faulty, but its flags proved to be false alarms. We then assumed that a claim must be false "
    "whenever the final answer was wrong, and 57 of 60 such claims turned out to be true statements about a different "
    "quantity. Finally, a comparison with LLM judges rested on the 92 flags which, as the census showed, were mostly "
    "not errors, so we decided not to report it. In each case the pipeline was internally consistent and only an "
    "audit of the reference revealed the problem, which is why every error counted in our main table has been "
    "adjudicated individually."
),
13: (
    "Several limitations apply to these results. All examples come from a single dataset of US filings, and the "
    "paragraphs are short compared with full reports. We check numerical claims only, and not qualitative wording "
    "such as strong growth. After adjudication 36 errors remain, which is enough to separate one writer from the "
    "other two but not to rank all three. The adjudicator is itself a model with a Python interpreter rather than a "
    "human expert, so for the final report we plan a manual check of a sample of claims. Finally, the conditions "
    "with a calculator, a table lookup and a revision step were generated but not evaluated, because we did not want "
    "to assess remedies with a verifier whose error rate was still unknown."
),
14: (
    "To conclude, a correct answer to a financial question does not ensure that the numbers around it are correct: "
    "between 2 and 12 per cent of such paragraphs contain a confirmed wrong number, and the writer with the lowest "
    "answer accuracy has the highest rate. Measuring this reliably was the harder part of the project, since "
    "deterministic rules both raised false alarms and missed real errors, while enforced recomputation works well "
    "except for its arithmetic flags, most of which concern sentences that make no checkable calculation. A natural "
    "next step is therefore a verifier that first decides whether a sentence contains anything to check, together "
    "with a larger sample and a human-checked subset. Thank you, and we are happy to take questions."
),
15: "",
16: "",
}
