from flask import Blueprint, jsonify, render_template

views_bp = Blueprint("views", __name__)


@views_bp.get("/")
def index():
    return render_template("index.html")


@views_bp.get("/health")
def health():
    return jsonify(status="ok")

@views_bp.get("/debug/groq")
def debug_groq():
    import numpy as np
    from .transcriber import transcriber

    try:
        transcriber.transcribe(np.zeros(16000, dtype=np.float32))
        return jsonify(status="ok")
    except Exception as error:
        return jsonify(status="error", type=type(error).__name__, message=str(error)), 500
