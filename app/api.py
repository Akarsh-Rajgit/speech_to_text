from flask import Blueprint, jsonify, request
from sqlalchemy import or_

from .extensions import db
from .models import Transcription

api_bp = Blueprint("api", __name__, url_prefix="/api/transcriptions")


class ApiError(Exception):
    def __init__(self, message, status=400):
        super().__init__(message)
        self.message = message
        self.status = status


@api_bp.errorhandler(ApiError)
def handle_api_error(error):
    return jsonify(error=error.message), error.status


def read_payload(require_all):
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        raise ApiError("Request body must be a JSON object")

    cleaned = {}

    if "title" in data or require_all:
        title = data.get("title")
        if not isinstance(title, str) or not title.strip():
            raise ApiError("Title is required")
        if len(title.strip()) > 200:
            raise ApiError("Title must be 200 characters or fewer")
        cleaned["title"] = title.strip()

    if "content" in data or require_all:
        content = data.get("content", "")
        if not isinstance(content, str):
            raise ApiError("Content must be text")
        cleaned["content"] = content.strip()

    if "language" in data:
        language = data.get("language")
        if language is not None and (not isinstance(language, str) or len(language) > 16):
            raise ApiError("Language must be a short code such as hi or en")
        cleaned["language"] = language.strip() if language else None

    if "duration_seconds" in data:
        try:
            cleaned["duration_seconds"] = max(float(data["duration_seconds"]), 0.0)
        except (TypeError, ValueError):
            raise ApiError("Duration must be a number")

    return cleaned


def get_or_404(item_id):
    item = db.session.get(Transcription, item_id)
    if item is None:
        raise ApiError("Transcription not found", 404)
    return item


@api_bp.get("")
def list_transcriptions():
    page = max(request.args.get("page", 1, type=int), 1)
    per_page = min(max(request.args.get("per_page", 8, type=int), 1), 100)
    search = request.args.get("q", "").strip()

    query = Transcription.query
    if search:
        pattern = f"%{search}%"
        query = query.filter(
            or_(
                Transcription.title.ilike(pattern),
                Transcription.content.ilike(pattern),
            )
        )

    pagination = query.order_by(Transcription.created_at.desc()).paginate(
        page=page, per_page=per_page, error_out=False
    )

    return jsonify(
        items=[item.to_dict() for item in pagination.items],
        page=pagination.page,
        pages=max(pagination.pages, 1),
        total=pagination.total,
    )


@api_bp.get("/<int:item_id>")
def get_transcription(item_id):
    return jsonify(get_or_404(item_id).to_dict())


@api_bp.post("")
def create_transcription():
    data = read_payload(require_all=True)
    item = Transcription(**data)
    db.session.add(item)
    db.session.commit()
    return jsonify(item.to_dict()), 201


@api_bp.route("/<int:item_id>", methods=["PUT", "PATCH"])
def update_transcription(item_id):
    item = get_or_404(item_id)
    data = read_payload(require_all=request.method == "PUT")
    for key, value in data.items():
        setattr(item, key, value)
    db.session.commit()
    return jsonify(item.to_dict())


@api_bp.delete("/<int:item_id>")
def delete_transcription(item_id):
    item = get_or_404(item_id)
    db.session.delete(item)
    db.session.commit()
    return "", 204
