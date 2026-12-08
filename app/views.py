from flask import Blueprint, jsonify, render_template

views_bp = Blueprint("views", __name__)


@views_bp.get("/")
def index():
    return render_template("index.html")


@views_bp.get("/health")
def health():
    return jsonify(status="ok")
