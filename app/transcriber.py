import io
import os
import threading
import wave

import numpy as np
from groq import Groq

SAMPLE_RATE = 16000


class Transcriber:
    def __init__(self):
        self.config = {}
        self.client = None
        self.load_lock = threading.Lock()

    def configure(self, config):
        self.config = config

    def get_client(self):
        if self.client is None:
            with self.load_lock:
                if self.client is None:
                    api_key = self.config.get("GROQ_API_KEY") or os.getenv("GROQ_API_KEY")
                    self.client = Groq(api_key=api_key)
        return self.client

    def preload(self):
        self.get_client()

    def _prepare_audio_file(self, audio):
        """Accepts a file path (str) or a 16kHz float32/int16 numpy array."""
        if isinstance(audio, str):
            with open(audio, "rb") as f:
                return (os.path.basename(audio), f.read())

        if isinstance(audio, np.ndarray):
            # Convert float32 [-1.0, 1.0] to int16 PCM if necessary
            if np.issubdtype(audio.dtype, np.floating):
                pcm = np.clip(audio * 32767, -32768, 32767).astype(np.int16)
            else:
                pcm = audio.astype(np.int16)

            buf = io.BytesIO()
            with wave.open(buf, "wb") as wf:
                wf.setnchannels(1)
                wf.setsampwidth(2)
                wf.setframerate(SAMPLE_RATE)
                wf.writeframes(pcm.tobytes())
            return ("audio.wav", buf.getvalue())

        # Fallback if a file-like BytesIO object is passed directly
        return ("audio.wav", audio.read())

    def transcribe(self, audio, language=None):
        client = self.get_client()
        prompt = self.config.get("WHISPER_PROMPT") or None
        file_tuple = self._prepare_audio_file(audio)

        kwargs = {
            "file": file_tuple,
            "model": "whisper-large-v3-turbo",
            "response_format": "verbose_json",
        }
        if language:
            kwargs["language"] = language
        if prompt:
            kwargs["prompt"] = prompt

        result = client.audio.transcriptions.create(**kwargs)

        text = (result.text or "").strip()
        detected_lang = getattr(result, "language", None) or language or "en"
        return text, detected_lang


transcriber = Transcriber()
