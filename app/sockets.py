import threading
from collections import Counter
from datetime import datetime, timezone

import numpy as np
from flask import current_app, request
from flask_socketio import emit

from .extensions import db, socketio
from .models import Transcription
from .transcriber import SAMPLE_RATE, transcriber

sessions = {}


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
        text, language = transcriber.transcribe(audio, session.language)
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
    except Exception:
        socketio.emit("failure", {"message": "Transcription failed on the server"}, to=sid)
    finally:
        session.work_lock.release()


@socketio.on("disconnect")
def on_disconnect():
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
    emit("started")


@socketio.on("audio")
def on_audio(payload):
    session = sessions.get(request.sid)
    if session is None:
        return
    usable = len(payload) - (len(payload) % 2)
    if usable == 0:
        return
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

    with session.work_lock:
        audio = session.snapshot()
        if audio.size >= SAMPLE_RATE // 4:
            try:
                text, language = transcriber.transcribe(audio, session.language)
                session.commit(text, language, audio.size)
            except Exception:
                emit("failure", {"message": "Transcription failed on the server"})
                return

    content = session.committed_text()
    if not content:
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
