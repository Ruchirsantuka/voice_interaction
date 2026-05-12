import sys
import io
import threading
import time
import queue

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", line_buffering=True)
sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding="utf-8", line_buffering=True)

def log(msg: str):
    print(msg)
    with open("voice_app.log", "a", encoding="utf-8") as f:
        f.write(msg + "\n")

import numpy as np
import sounddevice as sd
import keyboard
import pyautogui
from faster_whisper import WhisperModel

SAMPLE_RATE = 16000
CHUNK_DURATION = 0.03
SILENCE_THRESHOLD = 0.01
SILENCE_DURATION = 1.0
MIN_SPEECH_DURATION = 0.3
MAX_CHUNK_DURATION = 15.0
TOGGLE_HOTKEY = "f9"
WHISPER_MODEL = "large-v3-turbo"
PASTE_DELAY = 0.5


class VoiceToText:
    def __init__(self):
        self.listening = True
        self.audio_queue: queue.Queue = queue.Queue()
        self._stop_ev = threading.Event()
        self._paste_lock = threading.Lock()
        self._stream = None
        self.on_toggle = None  # optional callback(listening: bool)
        self._active_transcriptions = 0
        self._transcription_lock = threading.Lock()
        self._all_done = threading.Event()
        self._all_done.set()

        log("Loading Whisper model (this may take a moment)...")
        self.model = WhisperModel(WHISPER_MODEL, device="cuda", compute_type="int8_float16")
        log(f"Model '{WHISPER_MODEL}' ready. Listening...")

    # ------------------------------------------------------------------ #
    #  Public API                                                          #
    # ------------------------------------------------------------------ #

    def start(self):
        self._stop_ev.clear()
        self.listening = True
        keyboard.add_hotkey(TOGGLE_HOTKEY, self.toggle)
        threading.Thread(target=self._process_audio, daemon=True).start()
        self._stream = sd.InputStream(
            samplerate=SAMPLE_RATE,
            channels=1,
            dtype="float32",
            callback=self._audio_callback,
            blocksize=int(SAMPLE_RATE * CHUNK_DURATION),
        )
        self._stream.start()

    def stop(self):
        self._stop_ev.set()
        if self._stream:
            self._stream.stop()
            self._stream.close()
            self._stream = None
        keyboard.unhook_all()
        self._all_done.wait(timeout=5.0)
        if hasattr(self, "model") and self.model is not None:
            del self.model
            self.model = None
        import gc
        gc.collect()

    def toggle(self):
        self.listening = not self.listening
        log(f"[{'Listening' if self.listening else 'Paused'}]")
        if self.on_toggle:
            self.on_toggle(self.listening)

    # ------------------------------------------------------------------ #
    #  Audio capture                                                       #
    # ------------------------------------------------------------------ #

    def _audio_callback(self, indata, frames, time_info, status):
        if self.listening:
            self.audio_queue.put(indata.copy())

    # ------------------------------------------------------------------ #
    #  VAD + segmentation                                                  #
    # ------------------------------------------------------------------ #

    def _process_audio(self):
        silence_chunks_needed = int(SILENCE_DURATION / CHUNK_DURATION)
        silence_count = 0
        in_speech = False
        speech_start = 0.0
        buffer: list[np.ndarray] = []

        while not self._stop_ev.is_set():
            try:
                chunk = self.audio_queue.get(timeout=0.1)
            except queue.Empty:
                continue

            rms = float(np.sqrt(np.mean(chunk ** 2)))
            is_speech = rms > SILENCE_THRESHOLD

            if is_speech:
                if not in_speech:
                    in_speech = True
                    speech_start = time.time()
                    buffer = []
                silence_count = 0
                buffer.append(chunk)
                if time.time() - speech_start >= MAX_CHUNK_DURATION:
                    audio = np.concatenate(buffer, axis=0).flatten().astype(np.float32)
                    threading.Thread(target=self._transcribe_and_paste, args=(audio,), daemon=True).start()
                    in_speech = True
                    speech_start = time.time()
                    buffer = []
                    silence_count = 0
            elif in_speech:
                buffer.append(chunk)
                silence_count += 1
                if silence_count >= silence_chunks_needed:
                    duration = time.time() - speech_start
                    if duration >= MIN_SPEECH_DURATION:
                        audio = np.concatenate(buffer, axis=0).flatten().astype(np.float32)
                        threading.Thread(target=self._transcribe_and_paste, args=(audio,), daemon=True).start()
                    in_speech = False
                    buffer = []
                    silence_count = 0

    # ------------------------------------------------------------------ #
    #  Transcription + paste                                              #
    # ------------------------------------------------------------------ #

    def _transcribe_and_paste(self, audio: np.ndarray):
        with self._transcription_lock:
            self._active_transcriptions += 1
            self._all_done.clear()
        try:
            segments, _ = self.model.transcribe(
                audio, language="en", vad_filter=True,
                repetition_penalty=1.3, no_repeat_ngram_size=3,
                beam_size=10,
                initial_prompt="Transcribe with proper punctuation, full stops, and commas.",
            )
            text = " ".join(seg.text.strip() for seg in segments).strip()
        except Exception as exc:
            log(f"Transcription error: {exc}")
            return
        finally:
            with self._transcription_lock:
                self._active_transcriptions -= 1
                if self._active_transcriptions == 0:
                    self._all_done.set()

        if not text:
            return

        log(f">> {text}")
        with self._paste_lock:
            pyautogui.hotkey('ctrl', 'shift', 'y')
            time.sleep(PASTE_DELAY)
            keyboard.write(text + " ")


# ------------------------------------------------------------------ #
#  Standalone entry point                                             #
# ------------------------------------------------------------------ #

if __name__ == "__main__":
    import signal
    import pystray
    from PIL import Image, ImageDraw

    def make_icon(listening: bool) -> Image.Image:
        color = (40, 200, 40) if listening else (200, 40, 40)
        img = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
        draw = ImageDraw.Draw(img)
        draw.ellipse([4, 4, 60, 60], fill=color)
        draw.rectangle([26, 18, 38, 42], fill=(255, 255, 255, 220))
        draw.ellipse([22, 36, 42, 50], fill=(255, 255, 255, 220))
        draw.rectangle([30, 50, 34, 58], fill=(255, 255, 255, 220))
        return img

    app = VoiceToText()

    def on_toggle(listening: bool):
        icon.icon = make_icon(listening)
        icon.title = f"Voice→Text  ({'Listening' if listening else 'Paused'})"

    app.on_toggle = on_toggle

    menu = pystray.Menu(
        pystray.MenuItem(f"Toggle  ({TOGGLE_HOTKEY})", lambda icon, item: app.toggle()),
        pystray.Menu.SEPARATOR,
        pystray.MenuItem("Quit", lambda icon, item: (app.stop(), icon.stop())),
    )
    icon = pystray.Icon("VoiceToText", make_icon(True), "Voice→Text  (Listening)", menu)

    app.start()
    try:
        icon.run()
    except KeyboardInterrupt:
        pass
    finally:
        app.stop()
