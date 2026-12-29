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
