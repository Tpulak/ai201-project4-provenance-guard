# Provenance Guard

A multi-signal AI content attribution API that classifies text submissions, communicates uncertainty through transparency labels, and supports creator appeals with structured audit logging and rate limiting.

## Quick Start

```bash
python -m venv .venv
.\.venv\Scripts\activate.bat          # PowerShell (Windows)
# source .venv/Scripts/activate       # Git Bash
pip install -r requirements.txt
```

Create a `.env` file (never commit it):

```
GROQ_API_KEY=your_key_here
```

Run the server:

```bash
python app.py
```

## API Endpoints

| Method | Path | Description |
|--------|------|-------------|
| `POST` | `/submit` | Submit text for attribution analysis |
| `POST` | `/appeal` | Contest a classification |
| `GET` | `/log` | View structured audit log entries |

### POST /submit

```bash
curl -s -X POST http://localhost:5000/submit \
  -H "Content-Type: application/json" \
  -d '{"text": "Your text here...", "creator_id": "user-123"}'
```

Returns: `content_id`, `attribution`, `confidence`, `label`, `signals`, `status`

### POST /appeal

```bash
curl -s -X POST http://localhost:5000/appeal \
  -H "Content-Type: application/json" \
  -d '{"content_id": "PASTE-CONTENT-ID", "creator_reasoning": "I wrote this myself..."}'
```

### GET /log

```bash
curl -s http://localhost:5000/log | python -m json.tool
```

---

## Architecture

See `planning.md` for the full architecture diagram and design narrative. At a high level:

1. **Submission flow:** `POST /submit` → Groq LLM signal → stylometric heuristics → confidence scoring → transparency label → SQLite audit log → JSON response
2. **Appeal flow:** `POST /appeal` → status update to `under_review` → appeal logged alongside original classification

---

## Detection Signals

### Signal 1: LLM-based classification (Groq / llama-3.3-70b-versatile)

**What it measures:** Semantic coherence, phrasing patterns, and stylistic markers — transitional filler ("Furthermore," "It is important to note"), overly balanced structure, and lack of personal voice.

**Output:** `llm_score` float in `[0.0, 1.0]` (higher = more likely AI-generated)

**Why chosen:** Captures holistic semantic properties that heuristics miss — a human writing casually vs. AI producing polished boilerplate.

**Blind spots:** Lightly edited AI output, formal human writing that mimics AI polish, non-native speakers with structured prose.

### Signal 2: Stylometric heuristics (pure Python)

**What it measures:** Three structural metrics combined into one score:

- **Sentence length variance** — AI tends toward uniform sentence lengths
- **Type-token ratio (TTR)** — vocabulary diversity patterns
- **Punctuation burstiness** — humans punctuate irregularly; AI is more consistent

**Output:** `stylometric_score` float in `[0.0, 1.0]` (higher = more AI-like structure)

**Why chosen:** Genuinely independent from the LLM signal — structural vs. semantic. AI text is statistically more uniform; human writing varies.

**Blind spots:** Formal academic/legal prose, poetry with repetition, very short texts (< 30 words).

---

## Confidence Scoring

The combined score represents **AI likelihood** from 0.0 (almost certainly human) to 1.0 (almost certainly AI).

**Formula:**

```
base = 0.55 * llm_score + 0.45 * stylometric_score
```

**Adjustments:**

- When `llm_score >= 0.85`, floor at 0.78 (trust strong semantic AI signals)
- When stylometrics say human (`< 0.35`) but LLM flags AI (`> 0.70`), cap at 0.65 (false-positive protection)
- When signals disagree by > 0.30, pull toward 0.50 (uncertainty)

**Thresholds:**

| Score | Attribution | Label variant |
|-------|-------------|---------------|
| ≥ 0.75 | `likely_ai` | High-confidence AI |
| 0.40 – 0.74 | `uncertain` | Uncertain |
| < 0.40 | `likely_human` | High-confidence human |

**False-positive asymmetry:** Mislabeling human work as AI is worse than the reverse. The false-positive cap and disagreement penalty ensure formal human writing lands in the uncertain band rather than high-confidence AI when signals conflict.

### Example submissions with different confidence scores

**High-confidence AI (confidence: 0.78)**

Text: *"Artificial intelligence represents a transformative paradigm shift... Furthermore, stakeholders across various sectors must collaborate..."*

| Signal | Score |
|--------|-------|
| LLM | 0.90 |
| Stylometric | 0.52 |
| Combined | **0.78** → `likely_ai` |

**High-confidence human (confidence: 0.26)**

Text: *"ok so i finally tried that new ramen place downtown and honestly? underwhelming. the broth was fine but they put WAY too much sodium in it..."*

| Signal | Score |
|--------|-------|
| LLM | 0.00 |
| Stylometric | 0.35 |
| Combined | **0.26** → `likely_human` |

These scores produce meaningfully different transparency labels — 0.78 triggers the AI label while 0.26 triggers the human label.

---

## Transparency Labels

All three label variants with exact display text (placeholders shown as `{pct}`):

### High-confidence AI (`confidence >= 0.75`)

> Likely AI-generated — Our analysis indicates this content was probably written with AI assistance (AI likelihood: {pct}%). The writing patterns closely match known AI-generated text. If you wrote this yourself, you can submit an appeal for human review.

**Example (78%):** *"Likely AI-generated — Our analysis indicates this content was probably written with AI assistance (AI likelihood: 78%). The writing patterns closely match known AI-generated text. If you wrote this yourself, you can submit an appeal for human review."*

### High-confidence human (`confidence < 0.40`)

> Likely human-written — Our analysis indicates this content was probably written by a person (AI likelihood: {pct}%). The writing shows natural variation and personal style typical of human authors.

**Example (26%):** *"Likely human-written — Our analysis indicates this content was probably written by a person (AI likelihood: 26%). The writing shows natural variation and personal style typical of human authors."*

### Uncertain (`0.40 <= confidence < 0.75`)

> Attribution uncertain — We could not confidently determine whether this content is human-written or AI-generated (AI likelihood: {pct}%). Our checks produced mixed or inconclusive signals. No definitive attribution label is shown to readers until further review. You may submit an appeal if you'd like a human reviewer to evaluate this content.

**Example (71%):** *"Attribution uncertain — We could not confidently determine whether this content is human-written or AI-generated (AI likelihood: 71%). Our checks produced mixed or inconclusive signals. No definitive attribution label is shown to readers until further review. You may submit an appeal if you'd like a human reviewer to evaluate this content."*

---

## Appeals Workflow

Creators submit appeals via `POST /appeal` with:

- `content_id` — from the original `/submit` response
- `creator_reasoning` — free-text explanation

The system:

1. Updates content status to `under_review`
2. Logs the appeal alongside the original classification in the audit log
3. Returns confirmation with original attribution preserved

A human reviewer would see the full history via `GET /log`: original scores, label, creator reasoning, and timestamps.

---

## Rate Limiting

**Limits:** `10 per minute; 100 per day` on `POST /submit`

**Reasoning:**

- **10/minute:** A writer submitting their own work might paste 2–3 drafts in quick succession during editing. Ten per minute allows normal burst usage while blocking automated flooding (a script sending hundreds of requests).
- **100/day:** Covers a prolific creator submitting many pieces daily while preventing sustained abuse from a single IP.

**Test output** (12 rapid requests after prior submissions consumed part of the minute quota):

```
[200, 200, 200, 200, 200, 200, 200, 429, 429, 429, 429, 429]
```

Requests beyond the limit return HTTP **429 Too Many Requests**.

---

## Audit Log

Every classification and appeal is stored in SQLite. Sample entries from `GET /log`:

```json
{
  "entries": [
    {
      "content_id": "17ac06b5-457e-4e04-b110-8bc365d78ad0",
      "creator_id": "demo-formal",
      "timestamp": "2026-07-02T04:25:06.902038+00:00",
      "event_type": "appeal",
      "attribution": "uncertain",
      "confidence": 0.71,
      "llm_score": 0.8,
      "stylometric_score": 0.61,
      "status": "under_review",
      "appeal_reasoning": "I wrote this myself. I am an economics graduate student and this is standard academic prose."
    },
    {
      "content_id": "8388015d-0348-4b6e-bf20-5a968ec2810b",
      "creator_id": "demo-human",
      "timestamp": "2026-07-02T04:25:02.083049+00:00",
      "event_type": "classification",
      "attribution": "likely_human",
      "confidence": 0.26,
      "llm_score": 0.0,
      "stylometric_score": 0.35,
      "status": "classified",
      "appeal_reasoning": null
    },
    {
      "content_id": "0692f229-c3be-4289-97d6-2646c3a51d04",
      "creator_id": "demo-ai",
      "timestamp": "2026-07-02T04:24:59.499344+00:00",
      "event_type": "classification",
      "attribution": "likely_ai",
      "confidence": 0.78,
      "llm_score": 0.9,
      "stylometric_score": 0.52,
      "status": "classified",
      "appeal_reasoning": null
    }
  ]
}
```

---

## Known Limitations

**Formal academic prose by human authors** is the primary weak spot. Both signals can score mid-to-high: the LLM flags polished, structured writing, and stylometrics detect uniform sentence patterns typical of academic style. The system mitigates this with the false-positive cap (landing in the uncertain band at ~0.71 rather than high-confidence AI), but a creator must still appeal for definitive human attribution.

**Poetry with heavy repetition** would also score poorly — low TTR and uniform line lengths inflate the stylometric score even for human poets. Short texts (< 30 words) default to uncertain due to insufficient data for reliable metrics.

---

## Spec Reflection

**How the spec helped:** The five planning questions (especially uncertainty representation and label variants) forced concrete threshold decisions before coding. Writing the three label texts upfront meant the `generate_label()` function was a direct translation of the spec rather than an afterthought.

**Where implementation diverged:** The initial disagreement penalty was too aggressive — clearly AI text scored 0.65 (uncertain) because stylometrics disagreed with the LLM. I added an LLM confidence floor (`>= 0.85 → min 0.78`) so strong semantic AI signals aren't overridden by structural heuristics, while keeping false-positive protection for the human-writing case.

---

## AI Tool Usage

1. **Flask app skeleton + Groq signal (M3):** Provided the detection signals section and architecture diagram to generate the initial `app.py` structure and `analyze_llm()` function. Revised the Groq prompt to enforce JSON output and added error handling for malformed responses.

2. **Stylometric signal + scoring (M4):** Generated the initial stylometric metrics. I overrode the default equal-weight combination — replaced it with the weighted formula and three adjustment rules from `planning.md` after test inputs showed the raw average didn't produce meaningful label separation.

3. **Labels + appeals + rate limiting (M5):** Generated the appeal endpoint and Flask-Limiter setup. Verified label text matched the spec verbatim and adjusted the scoring floor after Milestone 4 testing revealed the disagreement penalty was too strong.

---

## Project Structure

```
ai201-project4-provenance-guard/
├── app.py                 # Flask routes
├── database.py            # SQLite audit log
├── scoring.py             # Confidence scoring
├── labels.py              # Transparency labels
├── signals/
│   ├── llm_signal.py      # Groq detection
│   └── stylometric_signal.py
├── planning.md            # Architecture & design spec
├── requirements.txt
└── README.md
```
