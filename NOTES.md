# Notes — deterministic engine, zero provider calls

## The decision

I deleted all five model calls. The engine (`pulse_engine/` package, Python stdlib only; module map in README)
makes **0 provider calls and uses 0 tokens per message**, against the
baseline's 4.00 calls and 1,280.5 tokens/message (mock run; see caveat
below). Mean latency ~0.6 ms, p95 ~0.9 ms locally. Indexing is a one-off
6 ms BM25 build over 280 chunks, re-run whenever `kb/` changes.

Why this is defensible here: the domain is closed (25 short documents, three
branches, a fixed price list), the lead fields are structured, and the three
language modes differ mainly in script and spelling, not content. Every step
the baseline pays a model for has a deterministic solution I can test.

## What I deliberately did not use a model for, with numbers

- **Lead extraction** (baseline: 1 call, ~123 tokens/msg, temperature 0.7).
  Regex + validation: Devanagari-digit conversion, spelled-out digit words
  (romanized and Devanagari), separator/emoji-tolerant digit runs, then the
  profile's own rules — 10 digits starting 97/98, business's own numbers
  excluded, and only the customer's message mined, never bot history (the
  echo trap). Precision/recall 1.000/1.000 on name (7), phone (7) and branch
  (14) against corrected labels. A model at temperature 0.7 cannot beat a
  validator on a field with a checksum-like rule, and it can hallucinate a
  digit; this cannot.
- **Language/script detection** (baseline: 1 call, ~82 tokens/msg).
  Character counting plus a romanized-Nepali marker list. Script match
  55/55 on determinate items (5 labelled 'either' excluded). Counting.
- **Retrieval** (baseline: keyword overlap, doc recall 0.559). BM25 over
  heading-aware chunks — table rows are individual chunks with their header,
  so the 3,000-character pricing table retrieves by row, not by luck — with a
  hand-built concept map collapsing English / Devanagari / romanized surface
  forms (`kati`, `मूल्य`, `price` → one token; `saunaa`, `सौना`, `sauna` → one
  token). Raw BM25 doc recall 53/59 (baseline 33/59); end-to-end doc
  coverage incl. intent source docs 59/59. The map is the multilingual layer;
  inspectable, and every entry is there because a real spelling variant
  needed it.
- **Reply generation, translation, shortening** (baseline: up to 3 calls,
  ~1,076 tokens/msg). Answers are composed from KB facts: prices, surcharge,
  discounts and PT rates are parsed out of the KB tables at index time (change
  the KB, the answers change), amenities come from the parsed facilities
  table, and trilingual templates render intents where the KB has no document
  in the customer's script (e.g. sauna in Devanagari). An extractive fallback
  quotes retrieved sentences for anything the intents don't cover, behind a
  confidence gate (BM25 score + query-concept coverage); below the gate, or
  when the question's salient topic has zero support anywhere in the KB
  (wheelchair lift, wifi password, diet package, insurance…), it refuses and
  escalates. Correct refusal 14/14 on corrected labels, 0 refusals on
  answerable and no-question items. Negative facts ("no steam room") are
  answers, not refusals, because the KB states them.
- **Groundedness** is measured, not judged: every number and named entity in
  a reply must appear in the retrieved chunks, the customer's message, or be
  arithmetic on retrieved numbers (8,500 + 500 = 9,000). 265/265 against
  the context actually used (BM25 hits + intent source docs); the harness
  also reports the stricter raw-BM25-only figure. Reference-fact coverage
  177/188 (a floor: two references are label errors, below).
  No model judge, so no judge to validate; the limit is that token support
  doesn't prove a fact was used in a semantically correct sentence.

## Honest caveats about these numbers

- **No API key was available**, so the baseline ran in `--mock` mode. Its
  call/token counts are real for that pipeline (and now attributed per step:
  extraction 122.7, language 81.8, generation 936.4, translation 57.9,
  shortening 81.7 tokens/msg); its reply *quality* is the mock placeholder,
  so quality deltas against it prove little. The harness prices the token
  counts at a stated illustrative $0.50/1M tokens (baseline $0.0384 per
  60 messages, $0.000640/message, attributed per step; ours $0). The
  cost argument does not depend on that price: 0 calls beats 4 at any price.
- **The eval set was visible during development**, so 1.000s are in-sample.
  I mitigated with 40 held-out paraphrase tests not in the set
  (`tests/test_engine.py`, all passing) and by making intents topic-based
  rather than message-based, but a truly unseen set will score lower —
  mainly on phrasings my concept map and intents don't cover, where the
  engine degrades to extractive quotes or a refusal rather than a fluent
  wrong answer. That failure direction is deliberate.
- Templates mean new KB *topics* need a new intent or fall back to
  extraction; new KB *values* flow through only where parsed (a few
  template constants, e.g. add-on prices, are hardcoded). A business
  uploading arbitrary documents weekly would outgrow this.

## Label errors found (`label_audit.py`, reproducible)

Four, found by checking labels against `kb/` and `business_profile.json`:
**c009** labels an order id (`7781920334`, starts 77) as the customer's
phone — extracting it is exactly the false-positive lead the task warns
about; **c030** labels an account-specific balance question answerable with
an invented reference ("42 days remaining", no source doc); **c041**'s
reference prices Plus at NPR 4,500 against kb/04 and kb/05's 5,200; **c059**'s
reference closes the gym all five Dashain days against kb/03's first-day-only.
Eval reports original and corrected labels (c009 phone=null, c030
kb_answerable=false); I did not tune anything to reproduce the wrong answers.

## Where it breaks

Romanized spelling beyond my variant list; names without a trigger phrase
("Rajesh here, 98…"); multi-intent messages (price + hours in one breath get
the first intent); follow-ups that depend on history ("and on Sunday?");
sarcasm and abuse beyond escalation; any tenant whose KB is large, prose-y
or frequently rewritten. Name extraction is the weakest field — precision is
protected by requiring a trigger phrase, at the cost of recall on free-form
introductions.

## With another week

1. A held-out paraphrase set written by someone else, and per-intent
   precision/recall, before any new features.
2. One *optional* model call as a fallback only when the confidence gate
   fails — budgeted, logged per step, and measured against the refusal it
   replaces. The budget allows 2.0; I'd spend at most ~0.1 average and only
   where deterministic code provably can't answer.
3. History-aware follow-up resolution and multi-intent splitting.
4. Concept-map growth from real failed queries (log refusals, review weekly)
   instead of guessing variants up front.
5. A small admin check that flags KB edits which break the table parsers,
   so a price change can't silently stale a template.

## AI-use disclosure

Claude Code (an AI coding assistant) was used during development. The architecture
decisions, eval design and verification approach were reviewed and tested
rather than accepted on trust: every number above is reproducible with
`python eval.py`, backed by 28 unit/held-out tests, and the demo replies are
generated from the real engine (`demo/generate_demo.py`), not hand-written.
