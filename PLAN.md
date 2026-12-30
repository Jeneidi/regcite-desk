# Plan for version 2

Written and committed before anyone looked at the final test.

## Where version 1 stood

Version 1 sends one prompt to Claude Haiku 5.5 and asks for 1005.11, 1026.13 or none. It matched 35 of 60 customer-chosen categories (58.3%). Rerunning `scripts/run_eval.py` on the saved replies gives the same number.

Its weak points:

- 60 cases, all from one archive file, and the keyword baseline was tuned on them.
- The answer key is the category the customer clicked. "Banking errors" includes rude staff and lost jewellery. Many "closing an account" complaints are really about stolen money.
- It covers two rules, so most complaints get "none".
- It has no way to say "this complaint does not say which kind of account it is".

## Primary measure

Accuracy on three answers (1005.11, 1026.13, neither), from the narrative alone, against checked labels.

A checked label comes from Claude Sonnet 5.6 reading the complaint with `data/CODEBOOK.md`. It sees the narrative, product and company. It never sees the customer's issue category or any system's answer. The codebook was written from the regulation text after reading about 50 development complaints. A second reader (Claude Opus 5.6) relabels a random sample of the final test blind, to measure agreement. No lawyer checked the labels.

Secondary: the same accuracy against the raw customer categories, seven-way accuracy over six rules plus none, and accuracy against coverage when unclear cases go to a person.

## Data

Public CFPB complaints from a pinned Hugging Face copy, drawn by `scripts/fetch_complaints.py`. Near-identical letters are removed within and across splits.

| Split | Dates | Cases | Use |
|---|---|---:|---|
| Training | January 2023 to June 2025 | 57,000, drawn from about 217,000 usable ones | trains the word models on customer categories |
| Development | July to December 2025 | 210 core, 80 extra | all prompt and rule choices |
| Final | January to June 2026 | 450 core, 200 extra | one run |

The core cases keep version 1's recipe: one third per answer, with "neither" split between near misses and other products. The primary measure uses only the 450 core cases. The extra cases cover four added rules.

## What counts as a win

1. Version 2 minus version 1 on the 450 core cases: at least 15 points, and the paired 95% interval stays above zero.
2. Version 2 reaches at least 80% on checked labels while answering every case.
3. The gain on the raw customer categories also has an interval above zero.

Also compared on the same cases: tuned BM25 and a text model trained on customer categories.
Intervals resample complaints. A second interval resamples companies.

## Order of work

1. Commit this plan, the codebook and the cases.
2. Label the final test and commit the labels. The second reader finishes before any system runs on it.
3. Build version 2 on the development cases only. Commit it.
4. Run version 1, version 2 and the baselines once on the final test.

If the method changes after step 4, this test is spent and a new one is drawn.

## Models and spend

Systems use Claude Haiku 5.5. Labels use Claude Sonnet 5.6. Total list price cap: $20.

## Frozen before the final run

Version 2 was chosen on the development cases. Claude Haiku records facts (problem, account, how the money moved) and copies the words that show them. Code maps the facts to a section. When a money dispute does not say which account it is, a word model trained on customer categories decides between credit card and deposit account. If that model is under 80% sure, the complaint is marked for a person.

Development results on 210 core cases, checked labels: version 2 91.9%, version 1 76.7%, word model 82.4%, BM25 47.6%.

Version 1 runs with the same prompt, model and parser as before, from an empty folder with a neutral system prompt. On the original 60 cases this setup matches 37 instead of 35.

## Result of the first final test (spent, see below)

The final test ran once on December 29, 2026. Nothing about version 2 changed afterwards.

| Goal | Result | Met |
|---|---|---|
| At least 15 points over version 1, interval above zero | 9.6 points, 5.6 to 13.6 | No on size, yes on interval |
| At least 80% on checked labels, answering every case | 90.0% | Yes |
| Gain on customer categories, interval above zero | 10.4 points, 6.4 to 14.2 | Yes |

Version 1 did much better on checked labels (80.4%) than its old 58.3% suggested, which left less room to gain.

One comparison was added after the run: version 1 with its 500-character reply limit waived. It gets 83.3%, and the gain is then 6.7 points (2.9 to 10.4).

## The first final test was not clean

An independent check found a problem. The second reader of the first final test was also the designer of version 2. It read and labelled 100 of the 450 core cases before it wrote version 2. Those cases were not unseen, and most of the gain sits in them.

| First final test, checked labels | Cases | Version 1 | Version 1, long replies forgiven | Version 2 | Gain over forgiven |
|---|---:|---:|---:|---:|---:|
| Read by the designer | 100 | 71.0% | 73.0% | 93.0% | 20.0 points |
| Not read | 350 | 83.1% | 86.3% | 89.1% | 2.9 points |

So that test is spent. Its files stay in the repo as `final`. No headline uses them.

## Second final test

Written and committed before any label or system reply exists for it.

- **Frozen.** Version 2 is the prompt, code and word model from commit 184e358. None of them has changed. Only the rule paragraph shown when no listed error fits has changed: it is now the definition of an error. That does not affect any score below except the paragraph check.
- **Cases.** 750 core and 160 extra complaints from January to June 2026, drawn by script into `data/final2_cases.json`. None was used before. None shares half of its five-word runs with an earlier test case, another case in this test, or any of the training complaints. The builder has not opened them, and the scripts print only counts.
- **First reader.** Claude Sonnet 5.6 with the same guide as before, in separate calls.
- **Second reader.** Claude Sonnet 5.6 again, in separate calls, on 250 random core cases. It gets the official rule text and not the guide, because the guide and version 2's prompt had the same author. It also names the paragraph that fits.
- **Comparison.** Version 1 with its reply limit forgiven is the main opponent, because it is the stronger form. Version 1 as shipped, the word model and BM25 are also reported.
- **Six rules.** Version 1 never covered six rules, so a new word model trained on all six is the comparison there.

What counts as a win:

1. Version 2 beats version 1 with long replies forgiven on the 750 core cases, and the paired 95% interval stays above zero.
2. Version 2 gets at least 85% on checked labels while answering every case.
3. Version 2 also beats that version 1 on the second reader's labels, with the interval above zero.

From the unread cases above, the expected gain is about 3 to 7 points.

Two changes to version 2 were tried on the 940 older labelled cases and dropped. Retraining the account word model on 90,000 complaints gave 86.9% on six rules against 87.0%. Learning the final answer from the facts and word models together gave at most 87.3%. Neither is a real gain, so version 2 stays as it was.

The systems run once, after both readers finish and their labels are committed. Extra spend cap: $20 at list price.

## Result of the second final test

It ran once, on December 29 and 30, 2026. Nothing about version 2 has changed since.

| Goal | Result | Met |
|---|---|---|
| Beat version 1 with long replies forgiven, interval above zero | 90.8% against 81.1%: 9.7 points, 6.8 to 12.7 | Yes |
| At least 85% on checked labels, answering every case | 90.8% | Yes |
| Beat it on the second reader's labels too, interval above zero | 89.2% against 83.2%: 6.0 points, 0.8 to 11.2 | Yes |

The gain is larger than the 3 to 7 points expected.

# Plan for version 3

Written and committed before the third final test was labelled or answered.

## Why version 2 was not good enough

An independent check added the rival that was missing: one plain prompt to the same model, made from the project's own labelling guide. On 600 of the 750 cases it got 91.5% and version 2 got 89.8%. So version 2's design, facts first and then a code table, did not raise accuracy. The gain over version 1 came from better written instructions. The site and README said otherwise. That was wrong and has been removed.

The second final test has now been used for that comparison and for the work below, so it is spent.

## What was tried on the 1,850 older labelled cases

| Idea | Result on cases not used to fit it |
|---|---|
| Learned mix of plain prompt, facts and word models | 5 more right of 691 at best. No real gain |
| A longer guide with common mistakes, facts first | 266 of 300, plain prompt 270. No gain |
| A referee call when the plain prompt and version 2 disagree | 46 of 79, plain prompt 44. No gain. More thinking did not help |
| Mixing two or three separate reads | no clear gain over the best single read |
| Showing the six most similar decided complaints | 275 of 300, plain prompt with a stated chance 268 |
| Asking the model how sure it is | sorts right from wrong well |
| Asking the customer which kind of account it is when that is the open point | fixes 6 answers of 19 asked and breaks none |

About half of the plain prompt's mistakes are cases the first reader called close, and a quarter are payment disputes that never say which kind of account it is. No reader of the narrative can fix the second kind. A question can.

## Version 3, frozen here

One call to Claude Haiku 5.5. It sees the guide and the six most similar decided complaints received before this one. It returns a section, a paragraph, the next best section, copied words and how sure it is. Code then picks one of three routes:

1. **File** when it is at least 60% sure and the copied words are in the complaint.
2. **Ask** one question, credit card or bank account, when the first two answers are 1005.11 and 1026.13.
3. **Person** otherwise, with both candidates shown.

Version 2's code table and account word model are not part of it.

On the 450 older cases it was tried on, it files 90% including answered questions, 96.3% of them right. The plain prompt with its own stated chance and the same question gets 92.9% on the same share. 300 of those 450 were used to choose the prompt. On the other 150, never used for a choice before, the filed share was 94.6% right against 92.3%, too few cases to tell.

## Third final test

- **Cases.** 600 core and 160 extra complaints from March to June 2026, drawn by script into `data/final3_cases.json`. None was used before or is a near copy of an earlier case, another case in this test or a training complaint. Nobody has opened them.
- **First reader.** Claude Sonnet 5.6, same guide, separate calls. **Second reader.** Claude Sonnet 5.6 on 200 random core cases with the official rule text and no guide.
- **The customer's answer to the question** is the product they picked on the complaint form. Debt collection and other products count as no answer, and the case goes to a person.
- **Rivals on the same cases.** The plain prompt (`data/PLAIN_PROMPT.md`), which also states how sure it is and may ask the same question by the same rule. Version 2. The six-rule word model. Version 3 without the decided complaints.

**Primary measure:** the share right among the complaints the desk files without a person. Each rival files the same number of complaints, its surest ones.

What counts as a win:

1. Version 3 files at least 80% of all complaints, and at least 95% of those are right.
2. It beats the plain prompt with the same question at the same share, and the paired 95% interval stays above zero.
3. It beats version 2 at the same share, interval above zero.

Also reported, win or lose: accuracy when every complaint must be answered from the narrative alone, the customer's own categories, and the second reader's labels.

Everything runs once, after both readers' labels are committed. Extra spend cap for this round: $20 at list price, about $4 of it used on the older cases.

## Result of the third final test

It ran once, on December 30, 2026. The planned form showed the model six decided complaints. The form without them was a planned comparison on the same cases.

| Goal | Planned form | Met |
|---|---|---|
| File at least 80%, at least 95% of those right | 87.9% filed, 93.3% right | No |
| Beat the plain prompt with the same question, interval above zero | 0.2 points behind, -2.2 to 1.7 | No |
| Beat version 2 at the same share, interval above zero | 4.8 points, 2.4 to 7.0 | Yes |

Answering every complaint: planned form 88.4%, without decided complaints 89.3%, plain prompt 87.8%, version 2 86.4%, word model 75.9%. The gain from decided complaints on older cases (275 against 266 of 300) did not hold: here they score 0.9 points lower (-2.5 to 0.8).

So the simpler form ships. It files 86.3% including answered questions, 93.9% of them right, and beats version 2 by 5.0 points (3.0 to 7.4). It was picked after this test, so its own numbers are slightly flattering. The test is now spent: any further change needs a new one.

The plain prompt remains a tie. With labels on which two blind readers agree 90% of the time, more prompt work on this model is unlikely to show a clear gain. The next real step is labels from a person who knows these rules.

# Version 1 on the third final test, added after the run

Written and committed before version 1 answered any of these cases.

Version 1 is the first public form of this project. It was left out of the third final test, so a reader could not see how far the tool has come on the same complaints. This adds it. Nothing about the desk changes, and nothing will be chosen from the result.

- **Cases.** All 600 core complaints. Version 1 knows only the two payment rules, so the 160 extra cases are left out.
- **Measure.** Right on three answers (debit card rule, credit card rule, neither), checked labels, every complaint answered from the text alone.
- **System.** The prompt, model and parser from `scripts/run_eval.py`, one run. The comparison uses its stronger form, with the 500-character reply limit forgiven. The form as shipped is reported too.
- **Report.** The gain and its 95% interval, whatever it is, marked "added after the run". Expected from an independent check on 200 of these cases: about 11 points.
- **Spend cap.** $6 at list price.

**Result.** Version 1 ran once on December 30, 2026, for $4.12. It gets 494 of 600 right (82.3%) with long replies forgiven and 489 (81.5%) as shipped. The desk gets 556 (92.7%). The gain is 10.3 points (7.5 to 13.2) over the stronger form and 11.2 (8.3 to 14.0) over the shipped one. Nothing was changed afterwards.
