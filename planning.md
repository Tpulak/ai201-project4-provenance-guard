# Provenance Guard — Planning Document

## Detection Signals

### Signal 1: LLM-based classification (Groq / llama-3.3-70b-versatile)

**What it measures:** Semantic coherence, phrasing patterns, and stylistic markers that distinguish AI-generated prose from casual human writing holistically.

**Output:** A float `llm_score` in `[0.0, 1.0]` where higher values mean the model assesses the text as more likely AI-generated. The model returns structured JSON with a brief rationale.

**Why it differs between human and AI:** AI text often uses balanced sentence structures, transitional phrases ("Furthermore," "It is important to note"), and polished but generic tone. Human writing is more idiosyncratic — fragments, slang, uneven rhythm.

**Blind spots:** Cannot reliably detect lightly edited AI output, human writing that mimics formal AI style (academic prose), or non-native speakers whose formal tone resembles AI polish. May over-flag structured human writing.

### Signal 2: Stylometric heuristics (pure Python)

**What it measures:** Three structural properties combined into one score:

| Metric | What it captures |
|--------|------------------|
| Sentence length variance | AI tends toward uniform sentence lengths; humans vary more |
| Type-token ratio (TTR) | Vocabulary diversity — very uniform diction can suggest AI |
| Punctuation burstiness | Humans use punctuation irregularly; AI is often more consistent |

**Output:** A float `stylometric_score` in `[0.0, 1.0]` where higher values mean structural patterns resemble AI writing.

**Why it differs between human and AI:** AI generation optimizes for readability and consistency. Human drafts contain typos, fragments, uneven pacing, and personal vocabulary choices.

**Blind spots:** Formal human writing (legal, academic) scores mid-to-high. Poetry with repetition and simple vocabulary may look AI-like. Short texts (< 50 words) produce unreliable metrics.

### Combining signals into a confidence score

```
base_score = 0.55 * llm_score + 0.45 * stylometric_score
```

When the LLM is very confident about AI (`llm_score >= 0.85`), the combined score is floored at 0.78 — semantic analysis outweighs structural heuristics for obvious AI boilerplate.

**False-positive protection:** When stylometrics strongly suggest human writing (`stylometric_score < 0.35`) but the LLM flags AI (`llm_score > 0.70`), cap the combined score at 0.65 (uncertain zone) rather than high-confidence AI.

**General disagreement:** When signals disagree by more than 0.30 and the LLM is not highly confident, pull toward 0.50: `base_score = base_score * 0.70 + 0.50 * 0.30`.

Final score is rounded to two decimal places. Higher score = more likely AI-generated.

---

## Uncertainty Representation

**What 0.60 means:** The system is leaning toward AI-generated but is not confident enough to label it as such. A reader would see the "uncertain" transparency label, and the content would not receive a definitive AI attribution badge.

**Thresholds:**

| Range | Attribution | Label variant |
|-------|-------------|---------------|
| `>= 0.75` | `likely_ai` | High-confidence AI |
| `0.40 – 0.74` | `uncertain` | Uncertain |
| `< 0.40` | `likely_human` | High-confidence human |

**Calibration approach:** Thresholds were chosen so that clearly AI sample text (corporate boilerplate with "Furthermore") lands above 0.75, clearly human casual text lands below 0.40, and borderline formal human or lightly edited AI lands in the middle band. The disagreement penalty and false-positive cap ensure a 0.51 and a 0.95 produce meaningfully different labels.

**Testing:** Four reference inputs from the project spec (clearly AI, clearly human, formal human borderline, lightly edited AI) are run through the pipeline; scores and both individual signal values are recorded in the README.

---

## Transparency Label Design

All labels include the AI-likelihood percentage (`confidence * 100`, rounded) so non-technical readers understand the system's level of certainty.

### High-confidence AI (`confidence >= 0.75`)

> **Likely AI-generated** — Our analysis indicates this content was probably written with AI assistance (AI likelihood: {pct}%). The writing patterns closely match known AI-generated text. If you wrote this yourself, you can submit an appeal for human review.

### High-confidence human (`confidence < 0.40`)

> **Likely human-written** — Our analysis indicates this content was probably written by a person (AI likelihood: {pct}%). The writing shows natural variation and personal style typical of human authors.

### Uncertain (`0.40 <= confidence < 0.75`)

> **Attribution uncertain** — We could not confidently determine whether this content is human-written or AI-generated (AI likelihood: {pct}%). Our checks produced mixed or inconclusive signals. No definitive attribution label is shown to readers until further review. You may submit an appeal if you'd like a human reviewer to evaluate this content.

---

## Appeals Workflow

**Who can appeal:** The original submitter (`creator_id` on the submission). The appeal endpoint accepts `content_id` and `creator_reasoning`.

**What the creator provides:** Free-text reasoning explaining why they believe the classification is wrong (e.g., non-native English, personal anecdote, formal writing style).

**System actions on appeal:**

1. Look up the submission by `content_id`; return 404 if not found.
2. Update content status from `classified` → `under_review`.
3. Append an audit log entry with `event_type: "appeal"`, the original classification fields, `appeal_reasoning`, and `status: "under_review"`.
4. Return confirmation JSON with updated status.

**What a human reviewer would see:** Content ID, original text, original attribution/confidence, both signal scores, the creator's reasoning, and timestamp — all via `GET /log`.

Automated re-classification is **not** implemented; a human reviewer would decide outside this system.

---

## Anticipated Edge Cases

1. **Formal academic or legal prose by a human** — Stylometrics may score mid-to-high (uniform sentence structure, low slang). Combined with an LLM that flags polished prose, this can land in the uncertain band rather than falsely labeling as high-confidence AI. The false-positive cap helps when stylometrics disagree with the LLM.

2. **Poetry with heavy repetition and simple vocabulary** — Low TTR and uniform line lengths can inflate the stylometric score even for human poets. The LLM signal may partially compensate, but short poetic texts remain a known weak spot; these cases should surface as uncertain rather than high-confidence AI when signals disagree.

3. **Very short submissions (< 30 words)** — Insufficient text for reliable stylometric metrics; scores default toward 0.50 (uncertain).

4. **Lightly edited AI output** — Both signals may score mid-range; the system correctly lands in the uncertain band rather than making a definitive call.

---

## Architecture

```
                    SUBMISSION FLOW
                    ===============

  Client                Flask API              Detection           Storage
    |                      |                      |                   |
    |  POST /submit        |                      |                   |
    |  {text, creator_id}  |                      |                   |
    |--------------------->|                      |                   |
    |                      |  raw text            |                   |
    |                      |--------------------->| Signal 1 (Groq)   |
    |                      |                      |----> llm_score    |
    |                      |  raw text            |                   |
    |                      |--------------------->| Signal 2 (styl.)  |
    |                      |                      |----> styl_score   |
    |                      |  llm + styl scores   |                   |
    |                      |--------------------->| Confidence scorer |
    |                      |                      |----> confidence   |
    |                      |  confidence          |                   |
    |                      |--------------------->| Label generator   |
    |                      |                      |----> label text   |
    |                      |  full decision       |                   |
    |                      |----------------------------------------->| Audit log (SQLite)
    |                      |                      |                   |
    |  {content_id,        |                      |                   |
    |   attribution,       |                      |                   |
    |   confidence, label} |                      |                   |
    |<---------------------|                      |                   |


                    APPEAL FLOW
                    ===========

  Client                Flask API              Storage
    |                      |                      |
    |  POST /appeal        |                      |
    |  {content_id,        |                      |
    |   creator_reasoning} |                      |
    |--------------------->|                      |
    |                      |  lookup submission   |
    |                      |--------------------->|
    |                      |  update status       |
    |                      |  → "under_review"    |
    |                      |--------------------->|
    |                      |  log appeal entry    |
    |                      |--------------------->| Audit log
    |  {status, message}   |                      |
    |<---------------------|                      |
```

**Narrative:** A submission enters via `POST /submit`, passes through two independent detection signals, gets combined into a calibrated confidence score, maps to one of three transparency labels, and is persisted in SQLite with a structured audit log entry. An appeal via `POST /appeal` updates the content status to `under_review` and appends an appeal record linked to the original classification — no re-detection occurs.

---

## AI Tool Plan

### M3 — Submission endpoint + first signal

**Spec sections provided:** Detection Signals (Signal 1), Architecture diagram.

**Request:** Flask app skeleton with `POST /submit`, Groq signal function, SQLite audit log helper, `GET /log`.

**Verification:** Run curl against `/submit`; confirm JSON includes `content_id`, `attribution`, `confidence`, `label`. Check `/log` shows structured entries with `llm_score`.

### M4 — Second signal + confidence scoring

**Spec sections provided:** Detection Signals (Signal 2), Uncertainty Representation, Architecture diagram.

**Request:** Stylometric signal function, confidence scoring module combining both signals with disagreement penalty and false-positive cap.

**Verification:** Run four test inputs; confirm clearly AI > clearly human; print individual signal scores; audit log records both signals.

### M5 — Production layer

**Spec sections provided:** Transparency Label Design, Appeals Workflow, Architecture diagram.

**Request:** Label generation function with three variants, `POST /appeal` endpoint, Flask-Limiter on `/submit`.

**Verification:** Confirm all three label variants reachable; appeal updates status and appears in log; rate limit returns 429 after 10 rapid requests.
