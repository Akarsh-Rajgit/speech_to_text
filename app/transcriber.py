import threading

from faster_whisper import WhisperModel

SAMPLE_RATE = 16000


class Transcriber:
    def __init__(self):
        self.config = {}
        self.model = None
        self.load_lock = threading.Lock()
        self.infer_lock = threading.Lock()

    def configure(self, config):
        self.config = config

    def get_model(self):
        if self.model is None:
            with self.load_lock:
                if self.model is None:
                    self.model = WhisperModel(
                        self.config["WHISPER_MODEL"],
                        device=self.config["WHISPER_DEVICE"],
                        compute_type=self.config["WHISPER_COMPUTE_TYPE"],
                    )
        return self.model

    def preload(self):
        self.get_model()

    def transcribe(self, audio, language=None):
        model = self.get_model()
        prompt = self.config.get("WHISPER_PROMPT") or None
        with self.infer_lock:
            segments, info = model.transcribe(
                audio,
                language=language or None,
                task="transcribe",
                beam_size=1,
                vad_filter=True,
                condition_on_previous_text=False,
                initial_prompt=prompt,
            )
            text = " ".join(segment.text.strip() for segment in segments).strip()
        return text, info.language


transcriber = Transcriber()
