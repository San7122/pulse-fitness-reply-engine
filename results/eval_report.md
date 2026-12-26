# Eval report

One command: `python eval.py` (stdlib only, no API key).

Baseline ran in --mock mode (no API key available): its call and token counts are real for that pipeline; its reply quality is the mock placeholder, not a real model. Our engine makes zero provider calls.

One-off indexing (outside per-message budget): 0.007s for 280 chunks; re-run whenever kb/ changes.

## Per-language slice (ours, corrected labels)

| lang_mode | n | script match | correct refusals |
|---|---|---|---|
| en | 20 | 20/20 | 4/4 |
| mixed | 5 | 0/0 | 1/1 |
| ne_deva | 20 | 20/20 | 6/6 |
| ne_latin | 15 | 15/15 | 3/3 |

## Corrected labels (c009 phone=null, c030 kb_answerable=false; see label_audit.md)

### Ours — deterministic, 0 provider calls

| Metric | Value |
|---|---|
| Lead name precision | 1.000 (tp=7 fp=0) |
| Lead name recall | 1.000 (tp=7 fn=0) |
| Lead phone precision | 1.000 (tp=7 fp=0) |
| Lead phone recall | 1.000 (tp=7 fn=0) |
| Lead preferred_branch precision | 1.000 (tp=14 fp=0) |
| Lead preferred_branch recall | 1.000 (tp=14 fn=0) |
| Correct refusal (kb_answerable=false) | 1.000 (14/14) |
| Refusal on answerable (lower is better) | 0.000 (0/40) |
| Refusal on no-question (lower is better) | 0.000 (0/6) |
| Correct refusal, phrase detector (both engines) | 0.929 (13/14) |
| Script match (determinate items; 5 'either' excluded) | 1.000 (55/55) |
| Groundedness vs context used (BM25 + intent source docs) | 1.000 (265/265) |
| Groundedness vs raw BM25 chunks only | 0.502 (133/265) |
| Doc coverage end-to-end (BM25 + intent source docs) | 1.000 (59/59) |
| Retrieval doc recall, raw BM25 only | 0.898 (53/59) |
| Reference-fact coverage (floor; c041/c059 refs are label errors) | 0.941 (177/188) |
| Provider calls / message | 0.00 (total 0) |
| Tokens / message | 0.0 (total 0) |
| Tokens step: language_detection | 0 total, 0.0/message |
| Tokens step: lead_extraction | 0 total, 0.0/message |
| Tokens step: reply_generation | 0 total, 0.0/message |
| Tokens step: retrieval | 0 total, 0.0/message |
| Tokens step: shortening | 0 total, 0.0/message |
| Tokens step: translation | 0 total, 0.0/message |
| Cost at $0.50/1M tokens (illustrative) | $0.0000 total, $0.000000/message |
| Cost step: language_detection | $0.0000 total |
| Cost step: lead_extraction | $0.0000 total |
| Cost step: reply_generation | $0.0000 total |
| Cost step: retrieval | $0.0000 total |
| Cost step: shortening | $0.0000 total |
| Cost step: translation | $0.0000 total |
| Latency mean / p95 | 0.58 ms / 0.90 ms |

### Baseline — mock mode

| Metric | Value |
|---|---|
| Lead name precision | n/a (0 predicted) (tp=0 fp=0) |
| Lead name recall | 0.000 (tp=0 fn=7) |
| Lead phone precision | n/a (0 predicted) (tp=0 fp=0) |
| Lead phone recall | 0.000 (tp=0 fn=7) |
| Lead preferred_branch precision | n/a (0 predicted) (tp=0 fp=0) |
| Lead preferred_branch recall | 0.000 (tp=0 fn=14) |
| Correct refusal (kb_answerable=false) | 0.000 (0/14) |
| Refusal on answerable (lower is better) | 0.000 (0/40) |
| Refusal on no-question (lower is better) | 0.000 (0/6) |
| Correct refusal, phrase detector (both engines) | 0.000 (0/14) |
| Script match (determinate items; 5 'either' excluded) | 0.636 (35/55) |
| Groundedness vs context used (BM25 + intent source docs) | n/a (0 predicted) (0/0) |
| Groundedness vs raw BM25 chunks only | n/a (0 predicted) (0/0) |
| Doc coverage end-to-end (BM25 + intent source docs) | 0.559 (33/59) |
| Retrieval doc recall, raw BM25 only | 0.559 (33/59) |
| Reference-fact coverage (floor; c041/c059 refs are label errors) | 0.000 (0/188) |
| Provider calls / message | 4.00 (total 240) |
| Tokens / message | 1280.5 (total 76829) |
| Tokens step: language_detection | 4909 total, 81.8/message |
| Tokens step: lead_extraction | 7359 total, 122.7/message |
| Tokens step: reply_generation | 56186 total, 936.4/message |
| Tokens step: shortening | 4900 total, 81.7/message |
| Tokens step: translation | 3475 total, 57.9/message |
| Cost at $0.50/1M tokens (illustrative) | $0.0384 total, $0.000640/message |
| Cost step: language_detection | $0.0025 total |
| Cost step: lead_extraction | $0.0037 total |
| Cost step: reply_generation | $0.0281 total |
| Cost step: shortening | $0.0024 total |
| Cost step: translation | $0.0017 total |
| Latency mean / p95 | 1.20 ms / 2.00 ms |

## Original labels (for comparison)

### Ours — original labels

| Metric | Value |
|---|---|
| Lead name precision | 1.000 (tp=7 fp=0) |
| Lead name recall | 1.000 (tp=7 fn=0) |
| Lead phone precision | 1.000 (tp=7 fp=0) |
| Lead phone recall | 0.875 (tp=7 fn=1) |
| Lead preferred_branch precision | 1.000 (tp=14 fp=0) |
| Lead preferred_branch recall | 1.000 (tp=14 fn=0) |
| Correct refusal (kb_answerable=false) | 1.000 (13/13) |
| Refusal on answerable (lower is better) | 0.024 (1/41) |
| Refusal on no-question (lower is better) | 0.000 (0/6) |
| Correct refusal, phrase detector (both engines) | 0.923 (12/13) |
| Script match (determinate items; 5 'either' excluded) | 1.000 (55/55) |
| Groundedness vs context used (BM25 + intent source docs) | 1.000 (265/265) |
| Groundedness vs raw BM25 chunks only | 0.502 (133/265) |
| Doc coverage end-to-end (BM25 + intent source docs) | 1.000 (59/59) |
| Retrieval doc recall, raw BM25 only | 0.898 (53/59) |
| Reference-fact coverage (floor; c041/c059 refs are label errors) | 0.937 (177/189) |
| Provider calls / message | 0.00 (total 0) |
| Tokens / message | 0.0 (total 0) |
| Tokens step: language_detection | 0 total, 0.0/message |
| Tokens step: lead_extraction | 0 total, 0.0/message |
| Tokens step: reply_generation | 0 total, 0.0/message |
| Tokens step: retrieval | 0 total, 0.0/message |
| Tokens step: shortening | 0 total, 0.0/message |
| Tokens step: translation | 0 total, 0.0/message |
| Cost at $0.50/1M tokens (illustrative) | $0.0000 total, $0.000000/message |
| Cost step: language_detection | $0.0000 total |
| Cost step: lead_extraction | $0.0000 total |
| Cost step: reply_generation | $0.0000 total |
| Cost step: retrieval | $0.0000 total |
| Cost step: shortening | $0.0000 total |
| Cost step: translation | $0.0000 total |
| Latency mean / p95 | 0.58 ms / 0.90 ms |

### Baseline — mock, original labels

| Metric | Value |
|---|---|
| Lead name precision | n/a (0 predicted) (tp=0 fp=0) |
| Lead name recall | 0.000 (tp=0 fn=7) |
| Lead phone precision | n/a (0 predicted) (tp=0 fp=0) |
| Lead phone recall | 0.000 (tp=0 fn=8) |
| Lead preferred_branch precision | n/a (0 predicted) (tp=0 fp=0) |
| Lead preferred_branch recall | 0.000 (tp=0 fn=14) |
| Correct refusal (kb_answerable=false) | 0.000 (0/13) |
| Refusal on answerable (lower is better) | 0.000 (0/41) |
| Refusal on no-question (lower is better) | 0.000 (0/6) |
| Correct refusal, phrase detector (both engines) | 0.000 (0/13) |
| Script match (determinate items; 5 'either' excluded) | 0.636 (35/55) |
| Groundedness vs context used (BM25 + intent source docs) | n/a (0 predicted) (0/0) |
| Groundedness vs raw BM25 chunks only | n/a (0 predicted) (0/0) |
| Doc coverage end-to-end (BM25 + intent source docs) | 0.559 (33/59) |
| Retrieval doc recall, raw BM25 only | 0.559 (33/59) |
| Reference-fact coverage (floor; c041/c059 refs are label errors) | 0.000 (0/189) |
| Provider calls / message | 4.00 (total 240) |
| Tokens / message | 1280.5 (total 76829) |
| Tokens step: language_detection | 4909 total, 81.8/message |
| Tokens step: lead_extraction | 7359 total, 122.7/message |
| Tokens step: reply_generation | 56186 total, 936.4/message |
| Tokens step: shortening | 4900 total, 81.7/message |
| Tokens step: translation | 3475 total, 57.9/message |
| Cost at $0.50/1M tokens (illustrative) | $0.0384 total, $0.000640/message |
| Cost step: language_detection | $0.0025 total |
| Cost step: lead_extraction | $0.0037 total |
| Cost step: reply_generation | $0.0281 total |
| Cost step: shortening | $0.0024 total |
| Cost step: translation | $0.0017 total |
| Latency mean / p95 | 1.20 ms / 2.00 ms |
