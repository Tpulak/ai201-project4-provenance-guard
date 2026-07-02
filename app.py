"""Provenance Guard — AI content attribution API."""

import uuid

from dotenv import load_dotenv
from flask import Flask, jsonify, request
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address

import database as db
from labels import generate_label
from scoring import attribution_from_confidence, combine_scores
from signals.llm_signal import analyze_llm
from signals.stylometric_signal import analyze_stylometric

load_dotenv()

app = Flask(__name__)

limiter = Limiter(
    get_remote_address,
    app=app,
    default_limits=[],
    storage_uri="memory://",
)

db.init_db()


@app.route("/", methods=["GET"])
def index():
    return jsonify(
        {
            "service": "Provenance Guard",
            "endpoints": {
                "POST /submit": "Submit text for attribution analysis",
                "POST /appeal": "Contest a classification",
                "GET /log": "View audit log entries",
            },
        }
    )


@app.route("/submit", methods=["POST"])
@limiter.limit("10 per minute;100 per day")
def submit():
    data = request.get_json(silent=True) or {}
    text = data.get("text", "").strip()
    creator_id = data.get("creator_id", "").strip()

    if not text:
        return jsonify({"error": "text field is required"}), 400
    if not creator_id:
        return jsonify({"error": "creator_id field is required"}), 400

    content_id = str(uuid.uuid4())

    try:
        llm_score, llm_rationale = analyze_llm(text)
    except Exception as exc:
        return jsonify({"error": f"LLM signal failed: {exc}"}), 502

    stylometric_score = analyze_stylometric(text)
    confidence = combine_scores(llm_score, stylometric_score)
    attribution = attribution_from_confidence(confidence)
    label = generate_label(confidence)

    db.save_submission(
        content_id=content_id,
        creator_id=creator_id,
        text=text,
        attribution=attribution,
        confidence=confidence,
        llm_score=llm_score,
        stylometric_score=stylometric_score,
        label=label,
    )

    return jsonify(
        {
            "content_id": content_id,
            "attribution": attribution,
            "confidence": confidence,
            "label": label,
            "signals": {
                "llm_score": llm_score,
                "llm_rationale": llm_rationale,
                "stylometric_score": stylometric_score,
            },
            "status": "classified",
        }
    )


@app.route("/appeal", methods=["POST"])
def appeal():
    data = request.get_json(silent=True) or {}
    content_id = data.get("content_id", "").strip()
    creator_reasoning = data.get("creator_reasoning", "").strip()

    if not content_id:
        return jsonify({"error": "content_id field is required"}), 400
    if not creator_reasoning:
        return jsonify({"error": "creator_reasoning field is required"}), 400

    result = db.save_appeal(content_id, creator_reasoning)
    if result is None:
        return jsonify({"error": "content_id not found"}), 404

    return jsonify(result)


@app.route("/log", methods=["GET"])
def log():
    entries = db.get_log()
    return jsonify({"entries": entries})


if __name__ == "__main__":
    app.run(debug=True, port=5000)
