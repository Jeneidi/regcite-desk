# RegCite Desk

An AI compliance classifier. Claude reads a bank complaint, picks one of two federal regulations or neither, and quotes the rule. Code then checks each quote against the selected section.

[Try the demo](https://regcite-desk.mjeneidi.com)

## Results

With the complaint narrative alone, Claude Haiku 5.5 matched **35 of 60 labels (58.3%)**. Tuned BM25 matched **21 of 60 (35%)** using the same complaint text. The cutoff was tuned on these 60 cases, which favors BM25.

The earlier model run matched **45 of 60 (75%)**. It also saw Product and Issue, two fields used to assign the labels. BM25 never saw those fields. The two runs took place on different dates, once per condition. We did not measure run-to-run variation or isolate the effect of the extra fields.

| Complaint input and method | Correct | Accuracy | Invalid outputs |
|---|---:|---:|---:|
| [Narrative only, Claude](site/data/narrative_runs.json) | 35/60 | 58.3% | 0 |
| Narrative only, tuned BM25 | 21/60 | 35% | n/a |
| Narrative only, BM25 with cutoff 0 | 20/60 | 33.3% | n/a |
| [Narrative, Product and Issue, Claude](site/data/agent_runs.json) | 45/60 | 75% | 1 |

## How it works

1. Map CFPB categories to 1005.11, 1026.13 or `none`. Take 20 [cases](site/data/eval_cases.json) per class. The 20 labeled `none` include 10 near misses and 10 complaints about other products.
2. Give Claude the narrative and [both full sections](site/data/regulations.json) in one prompt. The baseline separately ranks paragraphs with BM25. Its ranking never changes the prompt.
3. Require a section, quote and reason. A citation must contain an exact substring of the selected section. A valid `none` needs an empty quote. A matching quote can still be irrelevant.

## Data and license

The complaint narratives and category fields come from the [CFPB Consumer Complaint Database Narratives Archive](https://www.consumerfinance.gov/foia-requests/foia-electronic-reading-room/cfpb-consumer-complaint-database-narratives-archive/). CFPB documents Product, Issue, and Sub-issue as the consumer's selections in its [data-use documentation](https://www.consumerfinance.gov/complaint/data-use/). The archive is an official public record of narratives published after CFPB PII scrubbing.

The regulation text comes from the [eCFR versioner API for 12 CFR 1005.11](https://www.ecfr.gov/api/versioner/v1/full/2026-10-01/title-12.xml?part=1005&section=1005.11) and the [eCFR versioner API for 12 CFR 1026.13](https://www.ecfr.gov/api/versioner/v1/full/2026-10-01/title-12.xml?part=1026&section=1026.13). Both are public-domain U.S. government sources.

The fixed mapping table used by `scripts/prepare_data.py` is:

| Label | Product | Issue | Sub-issue | None kind |
|---|---|---|---|---|
| 1026.13 | Credit card or prepaid card | Problem with a purchase shown on your statement |  |  |
| 1005.11 | Checking or savings account | Problem with a lender or other company charging your account |  |  |
| 1005.11 | Checking or savings account |  | Banking errors |  |
| 1005.11 | Checking or savings account |  | Problem using a debit or ATM card |  |  |
| 1005.11 | Money transfer, virtual currency, or money service | Unauthorized transactions or other transaction problem |  |  |
| none | Credit card or prepaid card | Advertising and marketing, including promotional offers |  | near_miss |
| none | Credit card or prepaid card | Getting a credit card |  | near_miss |
| none | Credit card or prepaid card | Closing your account |  | near_miss |
| none | Checking or savings account | Opening an account |  | near_miss |
| none | Checking or savings account | Closing an account |  | near_miss |
| none | Mortgage |  |  | other_product |
| none | Debt collection |  |  | other_product |

Each case carries the label basis: `consumer-selected CFPB issue category mapped by the table in the README`.

## Evaluation method

BM25 chooses the section with the highest paragraph score. It returns `none` at or below the cutoff. The best cutoff on this sample was `17.42344988843139`. Recall at 3 cannot fail here. Ranking returns one result per section and there are only two sections.

| Metric | Narrative only, Claude | Tuned BM25 | BM25 cutoff 0 | Claude with Product and Issue |
|---|---:|---:|---:|---:|
| Recall, 1005.11 | 40% | 70% | 75% | 65% |
| Recall, 1026.13 | 50% | 25% | 25% | 65% |
| Recall, none | 85% | 10% | 0% | 95% |
| Near-miss none accuracy | 90% | 10% | 0% | 100% |

Invalid JSON, schema failures and failed quote checks count as errors, even on `none` cases. The quote check excludes only valid refusals. It passed for 24/24 in the narrative run and 29/30 in the earlier run. The earlier run had 29 matching citations and one schema failure on complaint 2893942. The [archived metrics](site/data/metrics.json) counted that failure as a refusal and reported 29/29 citations. The label was 1026.13, so the error leaves accuracy unchanged.

The runner accepts a JSON object inside a Markdown JSON fence, as the earlier runner did. Eight narrative responses used fences. Requiring bare JSON would give 30/60 (50%) with eight errors. The earlier file stores parsed answers, so we cannot check its original formatting.

## How to run

The fixtures are checked in. Tests need no provider key or model call.

```bash
uv venv .venv --python 3.11
uv pip install --python .venv/bin/python -r requirements.txt
./.venv/bin/python -m pytest -q
./.venv/bin/python scripts/run_eval.py
python3 -m http.server 8000 --bind 127.0.0.1 --directory site
```

The runner reuses the raw responses in `site/data/narrative_runs.json` when the full prompt and model match. To collect fresh responses, move that file aside first. Cache misses require an authenticated Claude CLI. The runner allows six calls at once and up to three attempts per case with a 90-second timeout per attempt. If the CLI keeps failing, the run stops without replacing the results.

To rebuild the fixtures, put the source archives in `raw/` and run `scripts/prepare_data.py` with the same Python environment.

## Limitations

Labels reflect consumer-selected categories. They do not establish legal liability. The narratives are unverified accounts from one side of a dispute. Coverage is limited to 12 CFR 1005.11 and 1026.13. A person should review each decision.

The eight saved examples use the October 12, 2026 run with Product and Issue. The December 24, 2026 narrative run used the same model through Claude Code. The optional live demo sends the narrative-only prompt to Anthropic or OpenAI. Neither live API was tested or scored. The browser stores the key in sessionStorage.

## Credits

Built by Mohammad Jeneidi with Python, pydantic, rank_bm25, the CFPB public data archive, eCFR, and a plain HTML, CSS, and JavaScript site.
