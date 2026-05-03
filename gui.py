import tkinter as tk
import threading
import sys
import os
import pystray
from PIL import Image, ImageDraw

sys.path.insert(0, os.path.dirname(__file__))
from main import VoiceToText

COLORS = {
    "bg":        "#1e1e2e",
    "fg":        "#cdd6f4",
    "btn":       "#313244",
    "btn_hover": "#45475a",
    "green":     "#a6e3a1",
    "orange":    "#fab387",
    "red":       "#f38ba8",
    "gray":      "#6c7086",
}

def make_tray_icon(state: str) -> Image.Image:
    color = {"listening": (40, 200, 40), "paused": (200, 140, 40), "stopped": (120, 120, 120)}[state]
    img = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    draw.ellipse([4, 4, 60, 60], fill=color)
    draw.rectangle([26, 18, 38, 42], fill=(255, 255, 255, 200))
    draw.ellipse([22, 36, 42, 50], fill=(255, 255, 255, 200))
    draw.rectangle([30, 50, 34, 58], fill=(255, 255, 255, 200))
    return img


class FloatingGUI:
    def __init__(self):
        self.vtt: VoiceToText | None = None
        self.paused = False
        self._drag_x = 0
        self._drag_y = 0

        self.root = tk.Tk()
        self.root.overrideredirect(True)
        self.root.attributes("-topmost", True)
        self.root.attributes("-alpha", 0.93)
        self.root.configure(bg=COLORS["bg"])
        self.root.resizable(False, False)

        sw = self.root.winfo_screenwidth()
        self.root.geometry(f"210x90+{sw - 230}+20")

        self._build_ui()
        self._setup_tray()
        self._setup_drag()
        self.root.after(100, self._start)

        self.root.mainloop()

    # ------------------------------------------------------------------ #
    #  UI                                                                  #
    # ------------------------------------------------------------------ #

    def _build_ui(self):
        top = tk.Frame(self.root, bg=COLORS["bg"])
        top.pack(fill="x", padx=8, pady=(8, 2))

        self.dot = tk.Label(top, text="⬤", fg=COLORS["gray"], bg=COLORS["bg"], font=("Segoe UI", 10))
        self.dot.pack(side="left")

        self.status_var = tk.StringVar(value="Loading...")
        tk.Label(top, textvariable=self.status_var, fg=COLORS["fg"], bg=COLORS["bg"],
                 font=("Segoe UI", 9)).pack(side="left", padx=6)

        tk.Button(top, text="—", fg=COLORS["gray"], bg=COLORS["bg"], relief="flat",
                  font=("Segoe UI", 9), bd=0, padx=2,
                  command=self._hide_to_tray, cursor="hand2").pack(side="right")

        tk.Button(top, text="✕", fg=COLORS["red"], bg=COLORS["bg"], relief="flat",
                  font=("Segoe UI", 9), bd=0, padx=2,
                  command=self._quit, cursor="hand2").pack(side="right")

        btn_row = tk.Frame(self.root, bg=COLORS["bg"])
        btn_row.pack(pady=(4, 8))

        self.start_btn = self._make_btn(btn_row, "Stop", self.toggle_app, enabled=False)
        self.start_btn.pack(side="left", padx=5)

        self.pause_btn = self._make_btn(btn_row, "Pause", self.toggle_pause, enabled=False)
        self.pause_btn.pack(side="left", padx=5)

    def _make_btn(self, parent, text, cmd, enabled=True):
        btn = tk.Button(
            parent, text=text, command=cmd,
            bg=COLORS["btn"], fg=COLORS["fg"],
            activebackground=COLORS["btn_hover"], activeforeground=COLORS["fg"],
            relief="flat", font=("Segoe UI", 9), width=7, bd=0,
            state="normal" if enabled else "disabled",
            cursor="hand2",
        )
        btn.bind("<Enter>", lambda e: btn.config(bg=COLORS["btn_hover"]))
        btn.bind("<Leave>", lambda e: btn.config(bg=COLORS["btn"] if btn["state"] == "normal" else COLORS["bg"]))
        return btn

    # ------------------------------------------------------------------ #
    #  Drag                                                                #
    # ------------------------------------------------------------------ #

    def _setup_drag(self):
        self.root.bind("<ButtonPress-1>", self._on_drag_start)
        self.root.bind("<B1-Motion>", self._on_drag_motion)

    def _on_drag_start(self, e):
        self._drag_x = e.x
        self._drag_y = e.y

    def _on_drag_motion(self, e):
        x = self.root.winfo_x() + e.x - self._drag_x
        y = self.root.winfo_y() + e.y - self._drag_y
        self.root.geometry(f"+{x}+{y}")

    # ------------------------------------------------------------------ #
    #  System tray                                                         #
    # ------------------------------------------------------------------ #

    def _setup_tray(self):
        menu = pystray.Menu(
            pystray.MenuItem("Show", self._show_from_tray, default=True),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("Toggle Pause", lambda *_: self.root.after(0, self.toggle_pause)),
            pystray.MenuItem("Stop", lambda *_: self.root.after(0, self._stop)),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("Quit", lambda *_: self.root.after(0, self._quit)),
        )
        self.tray = pystray.Icon("VoiceCtrl", make_tray_icon("stopped"), "Voice Control", menu)
        threading.Thread(target=self.tray.run, daemon=True).start()

    def _hide_to_tray(self):
        self.root.withdraw()

    def _show_from_tray(self, *_):
        self.root.after(0, self.root.deiconify)

    def _update_tray(self, state: str):
        self.tray.icon = make_tray_icon(state)
        labels = {"listening": "Voice Control  (Listening)", "paused": "Voice Control  (Paused)", "stopped": "Voice Control  (Stopped)"}
        self.tray.title = labels.get(state, "Voice Control")

    # ------------------------------------------------------------------ #
    #  App control                                                         #
    # ------------------------------------------------------------------ #

    def toggle_app(self):
        if self.vtt is None:
            self._start()
        else:
            self._stop()

    def _start(self):
        self._set_state("loading")
        self.start_btn.config(state="disabled")
        self.pause_btn.config(state="disabled")
        threading.Thread(target=self._load_and_start, daemon=True).start()

    def _load_and_start(self):
        try:
            self.vtt = VoiceToText()
            self.vtt.on_toggle = self._on_vtt_toggle
            self.vtt.start()
            self.root.after(0, self._on_started)
        except Exception as exc:
            self.root.after(0, lambda: self._on_start_failed(str(exc)))

    def _on_started(self):
        self.paused = False
        self._set_state("listening")
        self.start_btn.config(text="Stop", state="normal")
        self.pause_btn.config(state="normal", text="Pause")

    def _on_start_failed(self, err):
        from main import log
        log(f"Failed to start: {err}")
        self.vtt = None
        self._set_state("stopped")
        self.start_btn.config(text="Start", state="normal")

    def _stop(self):
        if self.vtt:
            self.vtt.stop()
            self.vtt = None
        self.paused = False
        self._set_state("stopped")
        self.start_btn.config(text="Start", state="normal")
        self.pause_btn.config(state="disabled", text="Pause")

    def toggle_pause(self):
        if self.vtt is None:
            return
        self.vtt.toggle()

    def _on_vtt_toggle(self, listening: bool):
        self.paused = not listening
        self.root.after(0, self._sync_pause_ui)

    def _sync_pause_ui(self):
        if self.paused:
            self._set_state("paused")
            self.pause_btn.config(text="Resume")
        else:
            self._set_state("listening")
            self.pause_btn.config(text="Pause")

    def _set_state(self, state: str):
        labels  = {"listening": "Listening", "paused": "Paused", "stopped": "Stopped", "loading": "Loading..."}
        colors  = {"listening": COLORS["green"], "paused": COLORS["orange"], "stopped": COLORS["gray"], "loading": COLORS["gray"]}
        self.status_var.set(labels[state])
        self.dot.config(fg=colors[state])
        if state != "loading":
            self._update_tray(state)

    def _quit(self):
        self._stop()
        try:
            self.tray.stop()
        except Exception:
            pass
        os._exit(0)


if __name__ == "__main__":
    FloatingGUI()
