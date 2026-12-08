import os

class Config:
    SECRET_KEY = os.environ.get("SECRET_KEY", "change-me")
    SQLALCHEMY_DATABASE_URI = os.environ.get(
        "DATABASE_URL",
        "DB_lh",
    )
    SQLALCHEMY_TRACK_MODIFICATIONS = False

    SQLALCHEMY_ENGINE_OPTIONS = {
        "pool_pre_ping": True,
        "pool_recycle": 300,
        "connect_args": {
            "keepalives": 1,
            "keepalives_idle": 30,
            "keepalives_interval": 10,
            "keepalives_count": 5,
        },
    }
    
    WHISPER_PROMPT = os.environ.get(
        "WHISPER_PROMPT",
        "नमस्ते, hello. यह Hindi और English mixed बातचीत है, जैसे meeting, project और deadline।",
    )

    PARTIAL_INTERVAL_SECONDS = float(os.environ.get("PARTIAL_INTERVAL_SECONDS", "2"))
    MAX_SEGMENT_SECONDS = float(os.environ.get("MAX_SEGMENT_SECONDS", "20"))
