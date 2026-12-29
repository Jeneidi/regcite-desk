# RegCite Desk

Reads a bank complaint and names the federal rule a reviewer should open first, with the customer's words and the exact paragraph of the rule. It covers six rules, or answers "none".

**On 450 complaints from 2026 that it had never seen, it chose between the debit card rule, the credit card rule and neither, and was right 90.0% of the time. The first version got 80.4% on the same complaints, or 83.3% if its over-long replies are forgiven.**

[Try the demo](https://regcite-desk.mjeneidi.com)

## Results

450 complaints received January to June 2026, one third per answer: 1005.11 (debit cards and transfers), 1026.13 (credit card billing) or neither. Every method reads only the customer's narrative. The test ran once, after the method was frozen.

| Method | Checked labels | 95% interval | Customer categories |
|---|---:|---:|---:|
| **Version 2** | **90.0%** | 87.1 to 92.7 | 84.2% |
| Word model trained on 57,000 older complaints | 83.8% | 80.2 to 87.1 | 82.9% |
| Version 1, over-long replies forgiven | 83.3% | 79.8 to 86.7 | 76.2% |
| Version 1 as shipped | 80.4% | 76.7 to 84.0 | 73.8% |
| BM25 keyword search, cutoff tuned on 2025 cases | 39.8% | 35.3 to 44.2 | 40.0% |

- **Gain over version 1 as shipped: 9.6 points** (95% interval 5.6 to 13.6). Wrong answers fell from 88 to 45. Resampling whole companies gives 5.3 to 13.1.
- **Gain with version 1's format errors forgiven: 6.7 points** (2.9 to 10.4). It rejected 21 replies because the explanation ran past 500 characters.
- **When it may pass on unclear complaints:** it answers 408 of 450 and gets 93.4% right. On the 42 it passes to a person, its best guess is right 57.1% of the time.
- **When the bank already knows the account type:** 92.4%.
- **All six rules or none, on 650 complaints:** 86.8% (84.2 to 89.2).
- **Cost at list price:** about $1.97 per 1,000 complaints, against $6.85 for version 1.

What this does not show:

- [PLAN.md](PLAN.md) set a goal of 15 points over version 1. The gain is 9.6, so that goal was missed. The other two goals were met.
- The old README reported 58.3%, on 60 cases scored against customer categories. Most of the distance from there to 90.0% comes from better labels and a different sample. The fair comparison is 80.4% to 90.0%.
- Scored against customer categories, version 2 is not clearly better than the word model: 1.3 points, interval -2.0 to 4.7. The word model was trained on those categories.

### Six rules

| Rule | Covers | Cases | Recall | Precision |
|---|---|---:|---:|---:|
| 12 CFR 1005.11 | Debit card and transfer errors | 140 | 92.9% | 86.1% |
| 12 CFR 1026.13 | Credit card billing errors | 137 | 88.3% | 87.0% |
| 12 CFR 1002.9 | Refused or closed credit | 57 | 91.2% | 100% |
| 12 CFR 1006.38 | Disputed debts in collection | 95 | 89.5% | 88.5% |
| 12 CFR 1022.43 | Wrong credit reports | 65 | 83.1% | 84.4% |
| 12 CFR 1024.35 | Mortgage servicing errors | 55 | 89.1% | 90.7% |
| None | Everything else | 101 | 72.3% | 77.7% |

## How it works

1. **Claude Haiku 5.5 records facts.** What went wrong, on which account, and how the money moved. It copies the words that show it and never names a law. The [prompt](site/data/facts_prompt.txt) is one file.
2. **Code checks the words.** They must appear in the complaint. In the final test 99.5% did.
3. **A word model fills the gap.** Many people write "my card" and never say credit or debit. A logistic regression trained on older complaints makes that call. Under 80% sure, the complaint is marked for a person.
4. **Code picks the rule.** [`decide()`](src/triage.py) is a short table from facts to section. `pinpoint()` picks the exact official paragraph, so a rule quote is never written by the model.

Why it changed: version 1 asked Claude to choose the rule. Most of its mistakes were real payment disputes marked "none": 58 of 88 in the final test. In 35 of those 58, the complaint never made the account type clear.

## The labels

The category a customer clicks is a weak answer key. "Banking errors" includes a drilled safe deposit box and a rude manager. So each complaint also has a checked label:

- Claude Sonnet 5.6 read every complaint with a [written guide](data/CODEBOOK.md) based on the rule text. It saw the narrative, product and company. It never saw the customer's issue category or any system's answer.
- A second reader, Claude Opus 5.6, labelled a random 100 of the 450 without seeing the first labels. It read long complaints in shortened form. They agreed on 98.
- Against the second reader's labels alone, version 1 gets 72 of 100 and version 2 gets 93.
- All labels were committed before any system ran on the test.
- Customer categories match the checked labels 87.8% of the time.

The readers are AI models from the same company as the tool. No lawyer checked them.

## Data

Public complaints from the CFPB Consumer Complaint Database, with personal details already removed by the CFPB. The main CFPB download no longer includes narratives, so `scripts/fetch_complaints.py` reads a [pinned public copy](https://huggingface.co/datasets/Mouwiya/cfpb-consumer-complaints/tree/038f8f8b18879c9384abfee5d0b685b00c03b3cf). Rule text comes from the official eCFR as of December 1, 2026. Both sources are U.S. government records.

| Split | Dates | Complaints | Use |
|---|---|---:|---|
| Training | January 2023 to June 2025 | 57,000 | word models, customer categories only |
| Development | July to December 2025 | 290 | all choices |
| Final | January to June 2026 | 650 | one run |

Near copies of the same letter are removed within and across splits.

## Run it

The complaints, labels, replies and word models are checked in. This rebuilds every number with no model call:

```bash
uv venv .venv --python 3.11
uv pip install --python .venv/bin/python -r requirements.txt
.venv/bin/python -m pytest -q
.venv/bin/python scripts/run_triage.py final --replay
python3 -m http.server 8000 --bind 127.0.0.1 --directory site
```

To ask the model again, sign in to Claude Code, move `data/runs_final.json` aside and run `scripts/run_triage.py final`. That is 1,100 calls and about $4.40 at list price.

To rebuild the data and word models, first run `uv pip install --python .venv/bin/python duckdb==2.0.1 scikit-learn==1.7.2`. Then run `fetch_complaints.py`, `train_text_model.py` and `build_rules.py`.

Version 1 is still here: `scripts/run_eval.py` replays its original 60 cases (35 of 60).

## Limits

- The test has equal shares of each answer. A real inbox does not, so expect a different overall score.
- One run per method. Run-to-run variation was not measured.
- "None" is the weakest answer. Complaints about credit bureaus and mixed problems cause most of those mistakes.
- Complaints tell one side. The tool suggests where to look. It does not say who is right or whether a rule was broken.
- The live demo with a key uses the same prompt and code, but the OpenAI option was never tested.

## Credits

Built by Mohammad Jeneidi. MIT license.
