# Pulse Fitness Nepal — deterministic reply engine (take-home solution)

Zero provider calls. Python 3.10+ standard library only — no installs, no API key.

## Architecture

One message flows through the pipeline left to right; each stage is one
module with one responsibility, and dependencies point only downwards
(no circular imports). Data (concept map, KB, tenant profile) is separated
from logic, and IO (CLI, eval harness) sits outside the package.

```
customer message (English / Devanagari / romanized Nepali)
        |
        v
pulse_engine/pipeline.py   Engine.handle(): guards -> lead ack -> intents
        |                  -> extractive fallback (confidence gate) -> refusal
        +--> language.py   script/mode detection        [LanguageMode]
        +--> leads.py      name/phone/branch extraction [LeadFields]
        +--> replies.py    trilingual intent templates  [answer_intent]
        +--> kb.py         chunking + BM25 + KB facts   [Chunk, BM25]
        |        |
        |        +--> text.py      tokenise + concept mapping
        |        +--> concepts.py  synonym/transliteration DATA table
        +--> config.py     paths + tenant profile (business_profile.json)

engine.py   thin CLI facade:  python engine.py "<message>"  -> JSON
eval.py     one-command harness: ours vs baseline, identical metrics
```

### Module map

| Module | Responsibility | Key types / functions |
|---|---|---|
| `pulse_engine/config.py` | Paths and tenant profile loading; fails loudly if missing/malformed | `ROOT`, `KB_DIR`, `PROFILE` |
| `pulse_engine/concepts.py` | Data only: English/Devanagari/romanized surface forms → canonical concept, plus stopwords | `CONCEPTS`, `STOPWORDS` |
| `pulse_engine/text.py` | Tokenisation and normalisation shared by retrieval and extraction | `raw_tokens`, `concepts`, `ascii_digits` |
| `pulse_engine/kb.py` | Heading-aware KB chunking, BM25 index, prices/facts parsed from the KB at index time | `Chunk`, `BM25`, `load_chunks`, `PRICING`, `PT`, `SAUNA` |
| `pulse_engine/language.py` | Language/script detection by character counting + marker words | `LanguageMode`, `detect_mode` |
| `pulse_engine/leads.py` | Deterministic lead extraction with profile validation (precision first) | `LeadFields`, `extract_lead`, `extract_phone` |
| `pulse_engine/replies.py` | Trilingual intent templates parameterised by KB-parsed facts (a few constants hardcoded); refusal text | `answer_intent`, `pricing_monthly`, `REFUSAL` |
| `pulse_engine/pipeline.py` | Orchestration and safety order: guards → ack → intents → gated extraction → refusal | `Engine`, `Result`, `handle_message` |
| `engine.py` | CLI entry point + compatibility facade (JSON shape unchanged) | `main` |
| `eval.py` | Eval harness: lead P/R per field, groundedness, refusal, script, latency, calls/tokens per step | `compute_metrics`, `groundedness` |
| `label_audit.py` | Checks `conversations.jsonl` labels against `kb/` (found 4 label errors) | `main` |
| `baseline.py` | Original baseline, unchanged and runnable (`python baseline.py --mock`) | — |

Public API is intentionally small: `from pulse_engine import Engine,
handle_message` returning a `Result` (`.reply`, `.lead_fields`, `.refused`,
`.provider_calls == 0`).

## Run the eval (one command)

```bash
python eval.py
```

This runs our engine and the baseline (mock mode) over all 60 messages and
writes `results/eval_report.md`, `results/eval_summary.json`,
`results/ours_outputs.jsonl`, `results/baseline_outputs.jsonl`, plus the
label audit (`results/label_audit.md` + `.json`). See `NOTES.md` for design decisions,
honest caveats, and the label errors found.

## Try the engine

```bash
python engine.py "sauna thamel ma cha ki chhaina?"
python engine.py "नमस्ते, मासिक सदस्यता शुल्क कति हो?"
python engine.py "mero number nau aath char ek do teen char panch chha sat ho"
```

## Interactive demo (optional)

Open `demo/index.html` in any browser — a single self-contained file, no
server, no external assets. It is a responsive chat prototype (mobile /
tablet / desktop breakpoints) with suggested-message chips in all three
language modes, a typing indicator, and a live lead-capture panel. Every
reply it shows is a real engine output embedded at generation time
(`python demo/generate_demo.py` regenerates it); free-text input that does
not match an embedded example says so honestly instead of faking a backend.

Per `TASK.md` no UI is required — the demo is a presentation layer only.
The core deliverable remains the library plus the eval harness above.

## Tests

```bash
python -m unittest discover tests
```

Unit tests (lead extraction traps, script detection), 40 held-out
paraphrases not in the eval set, and robustness tests (empty/emoji input,
prompt injection, business-number echo, Devanagari phone).

## Code quality

Runtime is stdlib-only (`pyproject.toml` declares zero dependencies).
Dev-only linting: `pip install ruff && ruff check pulse_engine engine.py eval.py
label_audit.py tests demo/generate_demo.py` — clean. The provided `baseline.py` is
excluded from lint so the before/after comparison stays byte-identical.

## AI-use disclosure

Claude Code (an AI coding assistant) was used during development. Architecture decisions,
eval design and verification were reviewed and tested rather than accepted on
trust: all reported numbers are reproducible via `python eval.py`, backed by
28 unit/held-out tests, and demo replies are generated from the real engine.

## Provided files

`kb/`, `conversations.jsonl`, `business_profile.json`, `TASK.md` — as
provided, unmodified. `results/` — committed eval outputs for both engines.
