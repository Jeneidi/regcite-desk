# RegCite Desk

Reads a bank complaint and names the federal rule a reviewer should open first, with the customer's own words and the paragraph that fits best. When it is not sure, it says so: it asks the customer one question or passes the case to a person. It covers six rules, or answers "none".

**On 760 complaints from 2026 that nobody building it had read, it was right on 89.3% when it had to answer every one. That is 2.9 points better than the previous version (95% interval 0.8 to 5.0).** One plain prompt to the same model gets 87.8%, which is a statistical tie.

It does not have to answer every one. It was ready to file 86.3% of them and got 93.9% of those right. 31 of these first needed one question, answered here from the complaint form. The other 104 went to a person. A plain prompt can sort complaints this way too. The desk is that idea made into a tool: official paragraph, copied words that code checks, and a next step for each complaint.

[Try the demo](https://regcite-desk.mjeneidi.com)

## Results

760 complaints received March to June 2026: 600 split equally between debit card disputes, credit card disputes and neither by the category the customer clicked, and 160 for the four other rules. Every method reads only the narrative and picks one of seven answers. The method, the labels and the goals were committed first, and the test ran once.

| Method | Right, every complaint answered | 95% interval | Right among the 86.3% filed | Customer categories |
|---|---:|---:|---:|---:|
| **RegCite Desk** | **89.3%** | 87.1 to 91.5 | 93.9% | 85.2% |
| Desk with six decided complaints in the prompt | 88.4% | 86.1 to 90.7 | 93.1% | 85.2% |
| Plain prompt, same model | 87.8% | 85.4 to 90.0 | 92.8% | 85.5% |
| Version 2 | 86.4% | 84.0 to 88.8 | 88.9% | 84.8% |
| Word model, 93,000 older complaints | 75.9% | 72.9 to 79.0 | 80.8% | 81.5% |

The filed column compares every method on the same number of complaints: the 656 the desk files, 31 of them after its question, against the 656 answers each rival is surest of. The last column covers the 600 core complaints and three answers.

- **Against version 2:** 2.9 points better on every complaint (95% interval 0.8 to 5.0). On filed ones the gap is 5.0 points (3.0 to 7.4), but that number flatters the desk. Version 2 was not built to say how sure it is. It gave 640 of its 760 answers the same top score, and 71 of those were wrong, so it cannot hold back its own mistakes. Read 2.9 as the gain in accuracy.
- **Against version 1, the first public form (added after the run):** it knows only the two payment rules, so this counts three answers on the 600 core complaints. The desk gets 92.7% and version 1 gets 82.3%. That is 10.3 points better (95% interval 7.5 to 13.2). As it shipped, with a limit on reply length, version 1 gets 81.5%. On the same measure the plain prompt gets 91.0% and version 2 gets 90.3%, so better instructions explain most of this gain.
- **Against the plain prompt:** no clear gain. 1.6 points on every complaint (-0.4 to 3.6). On filed ones 1.1 points (-0.8 to 2.9), and 0.0 when the plain prompt may ask the same question (-1.9 to 1.7). Both state how sure they are, and that is what makes filing safe.
- **How sure it says it is means something:** at 80 or more out of 100 it was right on 361 of 373. Below 60 it was right on 90 of 133.
- **The question:** it asked about 33 complaints, and 31 had an answer on the form. Right answers there rose from 19 to 29. Without any question it files 82.2%, also 93.9% right.
- **Passed to a person:** 104 complaints. The right rule was one of the two shown in 91.
- **Clear and close cases:** the first reader marked 152 of the 760 as close calls. The desk gets 95.1% of the others right and 66.4% of the close ones.
- **The paragraph:** where the desk and the second reader picked the same payment rule, they picked the same paragraph in 104 of 114 cases.
- **Cost at list price:** about $2.07 per 1,000 complaints. The plain prompt costs $1.79.

**Two of the three goals set before the test were missed.** The planned form also showed the model six similar complaints that were already decided. It had to get 95% of filed complaints right and got 93.3%. It had to beat the plain prompt with the same question and tied (0.2 points behind, -2.2 to 1.7). It did beat version 2 on filed complaints (4.8 points, 2.4 to 7.0). The decided complaints made no clear difference and cost 60% more, so the tool ships without them. That form ran in the same test, but choosing it afterwards makes its own numbers slightly flattering.

### Six rules

| Rule | Covers | Cases | Recall | Precision |
|---|---|---:|---:|---:|
| 12 CFR 1005.11 | Debit card and transfer errors | 185 | 93.0% | 90.5% |
| 12 CFR 1026.13 | Credit card billing errors | 187 | 89.8% | 90.3% |
| 12 CFR 1002.9 | Refused or closed credit | 41 | 95.1% | 95.1% |
| 12 CFR 1006.38 | Disputed debts in collection | 97 | 83.5% | 94.2% |
| 12 CFR 1022.43 | Wrong credit reports | 58 | 82.8% | 88.9% |
| 12 CFR 1024.35 | Mortgage servicing errors | 52 | 86.5% | 97.8% |
| None | Everything else | 140 | 90.0% | 80.2% |

## How it works

1. **Read once.** Claude Haiku 5.5 reads a [guide](site/data/desk_prompt.txt) and the complaint. It names a rule, a paragraph and a second choice, copies the words that show the problem, and says how sure it is.
2. **Check.** [Code](src/desk.py) confirms the copied words are in the complaint. They were for 757 of 760, so this check changed the route of only 2. Then it looks up the paragraph in the official text. The model never writes rule text.
3. **Choose the route.** At 60 or more out of 100, the complaint is ready to file. If the first two answers are the debit card rule and the credit card rule, the desk asks which kind of account it is. Otherwise a person decides between the two candidates.

### What did not help

Every careful method so far lands between 86% and 90%, and the two blind readers of the labels agree on 90%. These ideas were tried and gave no clear gain over the plain prompt:

- facts first, then a code table (version 2)
- six similar decided complaints in the prompt
- a second call to settle disagreements, also with more thinking
- a trained mix of all the signals

## The labels

The category a customer clicks is a weak answer key. "Banking errors" includes a drilled safe deposit box and a rude manager. So each complaint also has a checked label:

- Claude Sonnet 5.6 read every complaint with a [written guide](data/CODEBOOK.md) based on the rule text. It saw the narrative, product and company. It never saw the customer's issue category or any system's answer.
- A second reader labelled a random 200 of the 600. It was Claude Sonnet 5.6 in separate calls, with the official rule text and no guide. The two readers agreed on 180 of 200.
- All labels were committed before any system ran on the test. The scripts print only counts.

The readers are AI models from the same company as the tool. No lawyer checked them. The guide in the prompt and the first reader's guide share an author, which favours the desk and the plain prompt. Against the second reader's labels alone, the desk gets 175 of 200, the plain prompt 168, version 2 162 and the word model 144. Against the categories customers clicked, the desk, the plain prompt and version 2 are within 1 point of each other.

## Two earlier tests were thrown out

- **First (450 complaints).** The designer of version 2 had read 100 of them.
- **Second (910 complaints).** Version 2 got 90.8% on three answers and version 1 got 81.1%. A later check showed that one plain prompt did as well as version 2 (91.5% against 89.8% on 600 of them). So version 2's design, facts first and then a code table, added no accuracy. The better written instructions did the work.

Version 3 was then built on those older cases and tested on new ones. [PLAN.md](PLAN.md) has every step. The first README reported 58.3% on 60 cases scored against customer categories. That is a different test and cannot be compared with the numbers above. Version 1 was later run on the third test too, and those numbers can.

## Data

Public complaints from the CFPB Consumer Complaint Database, with personal details already removed by the CFPB. The main CFPB download no longer includes narratives, so `scripts/fetch_complaints.py` reads a [pinned public copy](https://huggingface.co/datasets/Mouwiya/cfpb-consumer-complaints/tree/038f8f8b18879c9384abfee5d0b685b00c03b3cf). Rule text comes from the official eCFR as of December 1, 2026. Both sources are U.S. government records.

| Split | Dates | Complaints | Use |
|---|---|---:|---|
| Training | January 2023 to June 2025 | 93,000 | word model, customer categories only |
| Older test cases | July 2025 to June 2026 | 1,850 | all choices |
| Final test | March to June 2026 | 760 | one run |

No final complaint shares half of its five-word runs with another final case, an older test case or a training complaint.

## Run it

The complaints, labels, replies and word model are checked in. This rebuilds every number with no model call:

```bash
uv venv .venv --python 3.11
uv pip install --python .venv/bin/python -r requirements.txt
.venv/bin/python -m pytest -q
.venv/bin/python scripts/run_desk.py --replay
python3 -m http.server 8000 --bind 127.0.0.1 --directory site
```

To ask the model again, sign in to Claude Code and run `scripts/run_desk.py`. That is 3,640 calls and about $11 at list price. It overwrites `data/runs_final3.json`.

To rebuild the data and word models, first run `uv pip install --python .venv/bin/python duckdb==2.0.1 scikit-learn==1.7.2`. Then run `fetch_complaints.py`, `train_text_model.py` and `build_rules.py`.

Older versions still replay: `scripts/run_triage.py final2 --replay` for version 2 and `scripts/run_eval.py` for version 1 on its first 60 cases (35 of 60).

## Limits

- The test has equal shares of three customer categories. A real inbox does not, so expect different numbers.
- The customer's answer to the question was simulated with the product they picked on the complaint form.
- The prompt still has a section for past cases, left from the form that was dropped. The test ran with it, so it stays until there is a new test.
- One run per method. On 40 older cases asked twice, version 2 changed its answer on 2.
- Complaints tell one side. The tool suggests where to look. It does not say who is right or whether a rule was broken.
- The page's key path was tested with a stand-in reply, not with a paid key.

## Credits

Built by Mohammad Jeneidi. MIT license.
