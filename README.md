# Voice Interaction

A real-time voice-to-text app for Windows. Speak into your microphone and the transcribed text is automatically typed into whatever window is active — no copy-paste needed.

---

## Requirements

- Windows 10 or 11
- Python 3.7+
- A working microphone
- NVIDIA GPU with CUDA (recommended for fast transcription; CPU works but is slower)
- ~2 GB disk space (for the Whisper model, downloaded on first run)

---

## Installation

**Option A — Batch script (easiest)**

1. Open a terminal in this folder.
2. Run `install.bat` to install all dependencies.
3. Run `run.bat` to launch the app.

**Option B — Manual**

```bash
pip install -r requirements.txt
python gui.py
```

**Option C — Start Menu shortcut**

Run the included PowerShell script once to add a "Voice Interaction" shortcut to your Windows Start Menu:

```powershell
Set-ExecutionPolicy -ExecutionPolicy RemoteSigned -Scope CurrentUser
.\create_shortcut.ps1
```

After that, search for "Voice Interaction" in the Start Menu to launch it.

---

## First Launch

The first time you run the app, it downloads the Whisper `large-v3-turbo` model (~2 GB). This takes a few minutes. Subsequent launches are fast.

While loading, the status shows **"Loading..."** — wait until it changes to **"Listening"** before speaking.

---

## Usage

The app appears as a small floating window. Once it shows **Listening**, start talking. When you pause, the transcribed text is automatically typed into your active window.

| Action | How |
|---|---|
| Pause / resume listening | **Ctrl+Shift+Y** (global hotkey, works from any app) |
| Hide to system tray | Click **—** in the app window |
| Show window again | Click the tray icon or right-click → Show |
| Stop transcription | Click **Stop** or right-click tray → Stop |
| Quit | Click **✕** or right-click tray → Quit |

---

## Status Indicators

| Color | Label | Meaning |
|---|---|---|
| Green | Listening | Actively capturing your voice |
| Orange | Paused | Hotkey pressed; not capturing |
| Gray | Stopped | Engine not running |
| Gray | Loading... | Model is initializing |

---

## Tips

- **Speak in complete sentences** and pause briefly at the end — the app uses silence to detect when to transcribe.
- **Keep the target window focused** before speaking so text lands in the right place.
- If transcription feels slow, verify your GPU is available and CUDA is installed.

---

## Troubleshooting

**Text isn't appearing in my app**
Make sure the destination window is focused (click it once) before you speak.

**Transcription is slow**
The app may be running on CPU. Install CUDA for your NVIDIA GPU to enable GPU acceleration.

**App won't close properly**
Use the **✕** button or tray → Quit. Closing via Task Manager may leave background processes; if this happens, end the `python.exe` process manually.

**Log file**
A `voice_app.log` file is created in the project folder. Check it for error details if something isn't working.
