# RegCite Desk

Reads a bank complaint and names the federal rule a reviewer should open first, with the customer's words and the paragraph of the rule that fits. It covers six rules, or answers "none".

**On 750 complaints from 2026 that nobody building it had read, it chose between the debit card rule, the credit card rule and neither, and was right 90.8% of the time. The first version got 81.1% on the same complaints.** Across all six rules or none, on 910 complaints, it was right 88.8% of the time.

[Try the demo](https://regcite-desk.mjeneidi.com)

## Results

750 complaints received January to June 2026, one third per customer category: 1005.11 (debit cards and transfers), 1026.13 (credit card billing) or neither. Every method reads only the customer's narrative. The test ran once. The method, the labels and the goals were committed first.

| Method | Checked labels | 95% interval | Customer categories |
|---|---:|---:|---:|
| **Version 2** | **90.8%** | 88.7 to 92.8 | 83.6% |
| Word model trained on 57,000 older complaints | 83.6% | 80.8 to 86.3 | 84.7% |
| Version 1, over-long replies forgiven | 81.1% | 78.3 to 83.9 | 73.7% |
| Version 1 as shipped | 79.9% | 76.9 to 82.7 | 72.8% |
| BM25 keyword search, cutoff tuned on 2025 cases | 42.4% | 38.9 to 45.9 | 41.9% |

- **Gain over version 1: 9.7 points** (95% interval 6.8 to 12.7), even after forgiving its over-long replies. Wrong answers fell from 142 to 69. Resampling whole companies gives 6.3 to 12.2. Against version 1 as shipped the gain is 10.9 (8.0 to 14.0).
- **All six rules or none, on 910 complaints: 88.8%** (86.7 to 90.8). A word model trained on the same six rules gets 76.5%. The gap is 12.3 points (9.5 to 15.2).
- **Clear and close cases:** the first reader marked 143 of the 750 as close calls. Version 2 gets 95.4% of the other 607 right and 71.3% of the close ones.
- **When it may pass on unclear complaints:** it answers 699 of 750 and gets 92.7% right. On the 51 it passes to a person, its best guess is right 64.7% of the time.
- **When the bank already knows the account type:** 93.2%.
- **The paragraph:** where version 2 and the second reader picked the same payment rule, they also picked the same paragraph in 115 of 140 cases (82.1%).
- **Cost at list price:** about $2.00 per 1,000 complaints, against $6.87 for version 1.

What this does not show:

- Scored against the categories customers clicked, version 2 does not beat the word model: 1.1 points behind, interval -3.9 to 1.7. The word model was trained on those categories.
- The labels come from AI readers, not from a lawyer. See [the labels](#the-labels).
- The original README reported 58.3%, on 60 cases scored against customer categories. That number and 90.8% come from different tests. The fair comparison is 81.1% to 90.8%.

### An earlier test was thrown out

The first final test (450 complaints) gave version 2 90.0% and version 1, with long replies forgiven, 83.3%. But the designer of version 2 had read 100 of those complaints while acting as the second reader. On those 100 the gain was 20.0 points, and on the 350 unread ones it was 2.9. So version 2 was left unchanged, a new test was drawn, and only the new test is reported above. [PLAN.md](PLAN.md) has the details.

### Six rules

| Rule | Covers | Cases | Recall | Precision |
|---|---|---:|---:|---:|
| 12 CFR 1005.11 | Debit card and transfer errors | 217 | 92.6% | 87.8% |
| 12 CFR 1026.13 | Credit card billing errors | 237 | 91.1% | 88.2% |
| 12 CFR 1002.9 | Refused or closed credit | 42 | 92.9% | 90.7% |
| 12 CFR 1006.38 | Disputed debts in collection | 122 | 87.7% | 96.4% |
| 12 CFR 1022.43 | Wrong credit reports | 58 | 89.7% | 76.5% |
| 12 CFR 1024.35 | Mortgage servicing errors | 66 | 95.5% | 96.9% |
| None | Everything else | 168 | 77.4% | 87.3% |

## How it works

1. **Claude Haiku 5.5 records facts.** What went wrong, on which account, and how the money moved. It copies the words that show it and never names a law. The [prompt](site/data/facts_prompt.txt) is one file.
2. **Code checks the words.** They must appear in the complaint. In the final test 99.0% did.
3. **A word model fills the gap.** Many people write "my card" and never say credit or debit. A logistic regression trained on older complaints makes that call. Under 80% sure, the complaint is marked for a person.
4. **Code picks the rule.** [`decide()`](src/triage.py) is a short table from facts to section. `pinpoint()` picks the official paragraph, so a rule quote is never written by the model.

Why it changed: version 1 asked Claude to choose the rule. Most of its mistakes were real payment disputes marked "none": 116 of 142 in the final test. In 57 of those 116, the complaint never made the account type clear.

## The labels

The category a customer clicks is a weak answer key. "Banking errors" includes a drilled safe deposit box and a rude manager. So each complaint also has a checked label:

- Claude Sonnet 5.6 read every complaint with a [written guide](data/CODEBOOK.md) based on the rule text. It saw the narrative, product and company. It never saw the customer's issue category or any system's answer.
- A second reader labelled a random 250 of the 750. It was Claude Sonnet 5.6 in separate calls. It got the official rule text and not the guide, because the guide and version 2's prompt have the same author. The two readers agreed on 226 of 250 (90.4%).
- Against the second reader's labels alone, version 2 gets 223 of 250 (89.2%) and version 1 gets 208 with over-long replies forgiven. The gain is 6.0 points (0.8 to 11.2).
- All labels were committed before any system ran on the test. The scripts print only counts, so nobody read a test complaint before the results were in.
- Customer categories match the checked labels 87.7% of the time.

The readers are AI models from the same company as the tool. No lawyer checked them.

## Data

Public complaints from the CFPB Consumer Complaint Database, with personal details already removed by the CFPB. The main CFPB download no longer includes narratives, so `scripts/fetch_complaints.py` reads a [pinned public copy](https://huggingface.co/datasets/Mouwiya/cfpb-consumer-complaints/tree/038f8f8b18879c9384abfee5d0b685b00c03b3cf). Rule text comes from the official eCFR as of December 1, 2026. Both sources are U.S. government records.

| Split | Dates | Complaints | Use |
|---|---|---:|---|
| Training | January 2023 to June 2025 | 57,000 (93,000 for six rules) | word models, customer categories only |
| Development | July to December 2025 | 290 | all choices |
| First final test | January to June 2026 | 650 | spent, not used for results |
| Final test | January to June 2026 | 910 | one run |

No final complaint shares half of its five-word runs with another final case, an earlier test case or a training complaint. The two older splits used a weaker check on the first 160 letters, so a few near copies remain there.

## Run it

The complaints, labels, replies and word models are checked in. This rebuilds every number with no model call:

```bash
uv venv .venv --python 3.11
uv pip install --python .venv/bin/python -r requirements.txt
.venv/bin/python -m pytest -q
.venv/bin/python scripts/run_triage.py final2 --replay
python3 -m http.server 8000 --bind 127.0.0.1 --directory site
```

To ask the model again, sign in to Claude Code, run `scripts/run_triage.py final2`. That is 1,660 calls and about $7 at list price. It overwrites `data/runs_final2.json`.

To rebuild the data and word models, first run `uv pip install --python .venv/bin/python duckdb==2.0.1 scikit-learn==1.7.2`. Then run `fetch_complaints.py`, `train_text_model.py` and `build_rules.py`.

Version 1 is still here: `scripts/run_eval.py` replays its original 60 cases (35 of 60).

## Limits

- The test has equal shares of three customer categories. A real inbox does not, so expect a different overall score.
- One run per method. Run-to-run variation was not measured.
- "None" is the weakest answer. Complaints about credit bureaus and mixed problems cause most of those mistakes.
- Complaints tell one side. The tool suggests where to look. It does not say who is right or whether a rule was broken.
- The live demo with a key uses the same prompt and code, but the OpenAI option was never tested.

## Credits

Built by Mohammad Jeneidi. MIT license.
