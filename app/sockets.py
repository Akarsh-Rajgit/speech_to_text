import logging
import threading
from collections import Counter
from datetime import datetime, timezone

import numpy as np
from flask import current_app, request
from flask_socketio import emit
from groq import APIConnectionError, RateLimitError

from .extensions import db, socketio
from .models import Transcription
from .transcriber import SAMPLE_RATE, transcriber

logger = logging.getLogger("vaani")
if not logger.handlers:
    handler = logging.StreamHandler()
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    logger.addHandler(handler)
logger.setLevel(logging.INFO)
logger.propagate = False

sessions = {}


def describe_failure(error):
    if isinstance(error, RateLimitError):
        return "Transcription limit reached. Please wait a minute and try again."
    if isinstance(error, APIConnectionError):
        return "Could not reach the transcription service. Please try again."
    return "Transcription failed on the server"


class LiveSession:
    def __init__(self, language, title, interval_samples, max_samples):
        self.language = None if language in (None, "", "auto") else language
        self.title = title
        self.interval_samples = interval_samples
        self.max_samples = max_samples
        self.buffer = np.zeros(0, dtype=np.float32)
        self.data_lock = threading.Lock()
        self.work_lock = threading.Lock()
        self.committed = []
        self.languages = Counter()
        self.total_samples = 0
        self.last_run_samples = 0
        self.audio_logged = False

    def append(self, samples):
        with self.data_lock:
            self.buffer = np.concatenate((self.buffer, samples))
            self.total_samples += samples.size

    def snapshot(self):
        with self.data_lock:
            return self.buffer.copy()

    def commit(self, text, language, consumed):
        if text:
            self.committed.append(text)
            if language:
                self.languages[language] += 1
        with self.data_lock:
            self.buffer = self.buffer[consumed:]

    def committed_text(self):
        return " ".join(self.committed)

    def detected_language(self):
        if self.language:
            return self.language
        if self.languages:
            return self.languages.most_common(1)[0][0]
        return None

    def due(self):
        return (
            self.total_samples - self.last_run_samples >= self.interval_samples
            and not self.work_lock.locked()
        )


def run_partial(sid):
    session = sessions.get(sid)
    if session is None:
        return
    if not session.work_lock.acquire(blocking=False):
        return
    try:
        audio = session.snapshot()
        if audio.size < SAMPLE_RATE // 2:
            return
        logger.info("Transcribing %.1f s of audio", audio.size / SAMPLE_RATE)
        text, language = transcriber.transcribe(audio, session.language)
        logger.info("Transcription returned %d characters", len(text))
        if audio.size >= session.max_samples:
            session.commit(text, language, audio.size)
            partial = ""
        else:
            partial = text
        socketio.emit(
            "transcript",
            {"committed": session.committed_text(), "partial": partial},
            to=sid,
        )
    except Exception as error:
        logger.exception("Live transcription request failed")
        if isinstance(error, RateLimitError):
            session.last_run_samples = session.total_samples + 3 * session.interval_samples
        socketio.emit("failure", {"message": describe_failure(error)}, to=sid)
    finally:
        session.work_lock.release()


@socketio.on("connect")
def on_connect():
    logger.info("Client connected: %s", request.sid)


@socketio.on("disconnect")
def on_disconnect():
    logger.info("Client disconnected: %s", request.sid)
    sessions.pop(request.sid, None)


@socketio.on("start")
def on_start(data=None):
    data = data or {}
    config = current_app.config
    title = str(data.get("title") or "").strip()[:200]
    sessions[request.sid] = LiveSession(
        language=data.get("language"),
        title=title,
        interval_samples=int(config["PARTIAL_INTERVAL_SECONDS"] * SAMPLE_RATE),
        max_samples=int(config["MAX_SEGMENT_SECONDS"] * SAMPLE_RATE),
    )
    logger.info("Recording started: %s", request.sid)
    emit("started")


@socketio.on("audio")
def on_audio(payload):
    session = sessions.get(request.sid)
    if session is None:
        return
    usable = len(payload) - (len(payload) % 2)
    if usable == 0:
        return
    if not session.audio_logged:
        session.audio_logged = True
        logger.info("First audio chunk received: %d bytes", len(payload))
    pcm = np.frombuffer(payload, dtype=np.int16, count=usable // 2)
    session.append(pcm.astype(np.float32) / 32768.0)
    if session.due():
        session.last_run_samples = session.total_samples
        socketio.start_background_task(run_partial, request.sid)


@socketio.on("stop")
def on_stop(data=None):
    session = sessions.pop(request.sid, None)
    if session is None:
        emit("failure", {"message": "No active recording"})
        return

    logger.info("Recording stopped after %.1f s of audio", session.total_samples / SAMPLE_RATE)
    failure = None
    with session.work_lock:
        audio = session.snapshot()
        if audio.size >= SAMPLE_RATE // 4:
            try:
                text, language = transcriber.transcribe(audio, session.language)
                session.commit(text, language, audio.size)
            except Exception as error:
                logger.exception("Final transcription failed")
                failure = describe_failure(error)

    content = session.committed_text()
    logger.info("Final text length: %d characters", len(content))
    if not content:
        if failure:
            emit("failure", {"message": failure})
        else:
            emit("final", {"record": None})
        return

    title = session.title or "Recording " + datetime.now(timezone.utc).strftime(
        "%d %b %Y %H:%M"
    )
    record = Transcription(
        title=title,
        content=content,
        language=session.detected_language(),
        duration_seconds=round(session.total_samples / SAMPLE_RATE, 2),
    )
    db.session.add(record)
    db.session.commit()
    emit("final", {"record": record.to_dict()})
