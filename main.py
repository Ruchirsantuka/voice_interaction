import sys
import io
import signal
import threading
import time
import queue

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", line_buffering=True)
sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding="utf-8", line_buffering=True)

_log_file = open("voice_app.log", "w", encoding="utf-8", buffering=1)

def log(msg: str):
    print(msg)
    _log_file.write(msg + "\n")
    _log_file.flush()

import numpy as np
import sounddevice as sd
import keyboard
import pyperclip
import pyautogui
import pystray
from PIL import Image, ImageDraw
from faster_whisper import WhisperModel

SAMPLE_RATE = 16000
CHUNK_DURATION = 0.03        # 30ms per audio chunk
SILENCE_THRESHOLD = 0.01     # RMS energy below this = silence
SILENCE_DURATION = 1.0       # seconds of silence to mark end of utterance
MIN_SPEECH_DURATION = 0.3    # ignore utterances shorter than this
MAX_CHUNK_DURATION = 15.0    # force-flush buffer after this many seconds
TOGGLE_HOTKEY = "f9"
WHISPER_MODEL = "medium"     # tiny/base/small/medium/large-v2/large-v3
ZED_FOCUS_SHORTCUT = "ctrl+shift+/"
PASTE_DELAY = 0.5            # seconds to wait after focusing before pasting


def make_icon(listening: bool) -> Image.Image:
    color = (40, 200, 40) if listening else (200, 40, 40)
    img = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    draw.ellipse([4, 4, 60, 60], fill=color)
    # small mic rectangle in the center
    draw.rectangle([26, 18, 38, 42], fill=(255, 255, 255, 220))
    draw.ellipse([22, 36, 42, 50], fill=(255, 255, 255, 220))
    draw.rectangle([30, 50, 34, 58], fill=(255, 255, 255, 220))
    return img


class VoiceToText:
    def __init__(self):
        self.listening = True
        self.audio_queue: queue.Queue = queue.Queue()
        self.icon: pystray.Icon | None = None
        self._stop = threading.Event()
        self._paste_lock = threading.Lock()

        log("Loading Whisper model (this may take a moment)...")
        self.model = WhisperModel(WHISPER_MODEL, device="cuda", compute_type="float16")
        log(f"Model '{WHISPER_MODEL}' ready. Listening...")

    # ------------------------------------------------------------------ #
    #  Toggle                                                              #
    # ------------------------------------------------------------------ #

    def toggle(self):
        self.listening = not self.listening
        state = "Listening" if self.listening else "Paused"
        print(f"[{state}]")
        if self.icon:
            self.icon.icon = make_icon(self.listening)
            self.icon.title = f"Voice→Text  ({state})"

    # ------------------------------------------------------------------ #
    #  Audio capture callback (runs on sounddevice thread)                #
    # ------------------------------------------------------------------ #

    def _audio_callback(self, indata, frames, time_info, status):
        if self.listening:
            self.audio_queue.put(indata.copy())

    # ------------------------------------------------------------------ #
    #  VAD + segmentation loop                                            #
    # ------------------------------------------------------------------ #

    def _process_audio(self):
        silence_chunks_needed = int(SILENCE_DURATION / CHUNK_DURATION)
        silence_count = 0
        in_speech = False
        speech_start = 0.0
        buffer: list[np.ndarray] = []

        while not self._stop.is_set():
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
                    threading.Thread(
                        target=self._transcribe_and_paste,
                        args=(audio,),
                        daemon=True,
                    ).start()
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
                        threading.Thread(
                            target=self._transcribe_and_paste,
                            args=(audio,),
                            daemon=True,
                        ).start()
                    in_speech = False
                    buffer = []
                    silence_count = 0

    # ------------------------------------------------------------------ #
    #  Transcription + paste                                              #
    # ------------------------------------------------------------------ #

    def _transcribe_and_paste(self, audio: np.ndarray):
        try:
            segments, _ = self.model.transcribe(audio, language="en", vad_filter=True, repetition_penalty=1.3, no_repeat_ngram_size=3, beam_size=10, initial_prompt="Transcribe with proper punctuation, full stops, and commas.")
            text = " ".join(seg.text.strip() for seg in segments).strip()
        except Exception as exc:
            log(f"Transcription error: {exc}")
            return

        if not text:
            return

        log(f">> {text}")
        with self._paste_lock:
            pyautogui.hotkey('ctrl', 'shift', '.')
            time.sleep(PASTE_DELAY)
            keyboard.write(text + " ")

    # ------------------------------------------------------------------ #
    #  Entry point                                                         #
    # ------------------------------------------------------------------ #

    def _stdin_reader(self):
        for line in sys.stdin:
            if line.strip() == "toggle":
                self.toggle()

    def run(self):
        keyboard.add_hotkey(TOGGLE_HOTKEY, self.toggle)
        threading.Thread(target=self._stdin_reader, daemon=True).start()

        # VAD / segmentation thread
        threading.Thread(target=self._process_audio, daemon=True).start()

        # Audio input stream
        stream = sd.InputStream(
            samplerate=SAMPLE_RATE,
            channels=1,
            dtype="float32",
            callback=self._audio_callback,
            blocksize=int(SAMPLE_RATE * CHUNK_DURATION),
        )
        stream.start()

        # System tray (run in background thread so main thread stays free for Ctrl+C)
        menu = pystray.Menu(
            pystray.MenuItem(
                f"Toggle  ({TOGGLE_HOTKEY})",
                lambda icon, item: self.toggle(),
            ),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem(
                "Quit",
                lambda icon, item: self._quit(icon),
            ),
        )
        self.icon = pystray.Icon(
            "VoiceToText",
            make_icon(self.listening),
            "Voice→Text  (Listening)",
            menu,
        )
        threading.Thread(target=self.icon.run, daemon=True).start()

        try:
            while not self._stop.is_set():
                time.sleep(0.1)
        except KeyboardInterrupt:
            pass
        finally:
            self._stop.set()
            if self.icon:
                self.icon.stop()
            stream.stop()
            stream.close()
            keyboard.unhook_all()

    def _quit(self, icon: pystray.Icon):
        self._stop.set()
        icon.stop()


if __name__ == "__main__":
    app = VoiceToText()
    app.run()
