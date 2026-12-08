import os

class Config:
    SECRET_KEY = os.environ.get("SECRET_KEY", "change-me")
    SQLALCHEMY_DATABASE_URI = os.environ.get(
        "DATABASE_URL",
        "DB_lh",
    )
    SQLALCHEMY_TRACK_MODIFICATIONS = False

    WHISPER_MODEL = os.environ.get("WHISPER_MODEL", "small")
    WHISPER_DEVICE = os.environ.get("WHISPER_DEVICE", "cpu")
    WHISPER_COMPUTE_TYPE = os.environ.get("WHISPER_COMPUTE_TYPE", "int8")
    WHISPER_PROMPT = os.environ.get(
        "WHISPER_PROMPT",
        "नमस्ते, hello. यह Hindi और English mixed बातचीत है, जैसे meeting, project और deadline।",
    )

    PARTIAL_INTERVAL_SECONDS = float(os.environ.get("PARTIAL_INTERVAL_SECONDS", "2"))
    MAX_SEGMENT_SECONDS = float(os.environ.get("MAX_SEGMENT_SECONDS", "20"))
