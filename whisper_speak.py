"""
Whisper Speak — Press F8 to record, press F8 again to transcribe and paste.
Run with: pythonw whisper_speak.py  (no terminal window)
    or:   python whisper_speak.py   (with terminal for debugging)
"""

import sys
import threading
import ctypes
import json
import os
import collections
import urllib.request
import time
import winsound
import msvcrt
import numpy as np
import sounddevice as sd
import keyboard
import pyperclip
import whisper
from PIL import Image, ImageDraw, ImageFont
import pystray
import tkinter as tk
from tkinter import ttk, colorchooser

# ── Single instance check ───────────────────────────────────────────────────

DIR = os.path.dirname(os.path.abspath(__file__))
LOCK_FILE = os.path.join(DIR, ".lock")

try:
    _lock_fh = open(LOCK_FILE, "w")
    msvcrt.locking(_lock_fh.fileno(), msvcrt.LK_NBLCK, 1)
except (OSError, IOError):
    # Another instance is already running
    ctypes.windll.user32.MessageBoxW(
        0, "Whisper Speak is already running.\nCheck your system tray.",
        "Whisper Speak", 0x40  # MB_ICONINFORMATION
    )
    sys.exit(0)

# ── Settings ────────────────────────────────────────────────────────────────
SETTINGS_FILE = os.path.join(DIR, "settings.json")
SAMPLE_RATE = 16000
WHISPER_CACHE = os.path.join(os.path.expanduser("~"), ".cache", "whisper")

MODEL_INFO = {
    "tiny":       {"size": "~39 MB",  "ram": "~1 GB",  "speed": "Fastest",  "file": "tiny.pt"},
    "tiny.en":    {"size": "~39 MB",  "ram": "~1 GB",  "speed": "Fastest",  "file": "tiny.en.pt"},
    "base":       {"size": "~140 MB", "ram": "~1 GB",  "speed": "Fast",     "file": "base.pt"},
    "base.en":    {"size": "~140 MB", "ram": "~1 GB",  "speed": "Fast",     "file": "base.en.pt"},
    "small":      {"size": "~460 MB", "ram": "~2 GB",  "speed": "Moderate", "file": "small.pt"},
    "small.en":   {"size": "~460 MB", "ram": "~2 GB",  "speed": "Moderate", "file": "small.en.pt"},
    "medium":     {"size": "~1.5 GB", "ram": "~5 GB",  "speed": "Slow",     "file": "medium.pt"},
    "medium.en":  {"size": "~1.5 GB", "ram": "~5 GB",  "speed": "Slow",     "file": "medium.en.pt"},
    "large":      {"size": "~2.9 GB", "ram": "~10 GB", "speed": "Slowest",  "file": "large-v3.pt"},
    "turbo":      {"size": "~1.5 GB", "ram": "~6 GB",  "speed": "Fast",     "file": "large-v3-turbo.pt"},
}

MODEL_DISPLAY = {
    "tiny": "Tiny", "tiny.en": "Tiny (English only)",
    "base": "Base", "base.en": "Base (English only)",
    "small": "Small", "small.en": "Small (English only)",
    "medium": "Medium", "medium.en": "Medium (English only)",
    "large": "Large", "turbo": "Turbo",
}


LANGUAGES = {
    "auto": "Auto-detect",
    "ar": "Arabic",
    "zh": "Chinese",
    "cs": "Czech",
    "da": "Danish",
    "nl": "Dutch",
    "en": "English",
    "fi": "Finnish",
    "fr": "French",
    "de": "German",
    "el": "Greek",
    "he": "Hebrew",
    "hi": "Hindi",
    "hu": "Hungarian",
    "id": "Indonesian",
    "it": "Italian",
    "ja": "Japanese",
    "ko": "Korean",
    "no": "Norwegian",
    "pl": "Polish",
    "pt": "Portuguese",
    "ro": "Romanian",
    "ru": "Russian",
    "es": "Spanish",
    "sv": "Swedish",
    "th": "Thai",
    "tr": "Turkish",
    "uk": "Ukrainian",
    "vi": "Vietnamese",
}


def play_sound(freq, duration_ms):
    """Play a short beep in a background thread (non-blocking)."""
    if settings.get("sound_feedback", True):
        threading.Thread(
            target=winsound.Beep, args=(freq, duration_ms), daemon=True
        ).start()


def get_input_devices():
    """Return list of (index, name) for input devices."""
    devices = sd.query_devices()
    result = []
    seen = set()
    for i, d in enumerate(devices):
        if d["max_input_channels"] > 0:
            name = d["name"].strip()
            # Clean up empty parentheses from driver names
            name = name.replace(" ()", "").replace("()", "").strip()
            if name not in seen:
                seen.add(name)
                result.append((i, name))
    return result


def get_default_device_name():
    """Return the name of the default input device."""
    try:
        idx = sd.default.device[0]
        return sd.query_devices(idx)["name"]
    except Exception:
        return "Unknown"


def is_model_downloaded(name):
    """Check if a model file exists and is non-empty."""
    info = MODEL_INFO.get(name)
    if not info:
        return False
    path = os.path.join(WHISPER_CACHE, info["file"])
    return os.path.exists(path) and os.path.getsize(path) > 0


def delete_model(name):
    """Delete a cached model file."""
    info = MODEL_INFO.get(name)
    if not info:
        return
    path = os.path.join(WHISPER_CACHE, info["file"])
    if os.path.exists(path):
        os.remove(path)

DEFAULT_SETTINGS = {
    "hotkey": "f8",
    "hotkey_mode": "push",  # "push" = press to start/stop, "hold" = hold to record
    "model": "base.en",
    "dot_position": "bottom-right",
    "dot_x": None,
    "dot_y": None,
    "dot_size": 25,
    "dot_margin": 16,
    "dot_colors": {
        "idle": "#555555",
        "recording": "#DD1E1E",
        "transcribing": "#1E78DD",
        "loading": "#C89600",
    },
    "buffer_start": 0.0,
    "buffer_end": 0.5,
    "input_device": None,  # None = system default
    "language": "en",  # "auto" = auto-detect, or ISO code like "en", "es", etc.
    "translate_to_english": False,
    "sound_feedback": False,
    "auto_paste": True,  # True = paste text, False = clipboard only
}


def load_settings():
    if os.path.exists(SETTINGS_FILE):
        try:
            with open(SETTINGS_FILE) as f:
                saved = json.load(f)
            merged = {**DEFAULT_SETTINGS, **saved}
            merged["dot_colors"] = {**DEFAULT_SETTINGS["dot_colors"], **saved.get("dot_colors", {})}
            return merged
        except Exception:
            pass
    return DEFAULT_SETTINGS.copy()


def save_settings(s):
    with open(SETTINGS_FILE, "w") as f:
        json.dump(s, f, indent=2)


settings = load_settings()

# ── State ───────────────────────────────────────────────────────────────────

recording = False
audio_frames = []
tray_icon = None
overlay = None
model = None
current_state = "loading"
pre_buffer = collections.deque(maxlen=1)


def update_pre_buffer_size():
    global pre_buffer
    chunks = max(1, int(settings["buffer_start"] * SAMPLE_RATE / 1024))
    old_data = list(pre_buffer)
    pre_buffer = collections.deque(old_data, maxlen=chunks)


update_pre_buffer_size()

# ── Floating overlay indicator ──────────────────────────────────────────────


def _make_dot_image(size, color, bg="magenta"):
    """Render an anti-aliased dot at 4x and downscale. Returns a PIL Image."""
    if isinstance(color, str) and color.startswith("#"):
        color = _hex_to_rgb(color)
    scale = 4
    big = size * scale
    if bg == "magenta":
        # For overlay: render circle directly on magenta so edge anti-aliasing
        # blends into magenta (which becomes the transparent color)
        img = Image.new("RGB", (big, big), (255, 0, 255))
        draw = ImageDraw.Draw(img)
        margin = max(1, int(big * 0.08))
        draw.ellipse([margin, margin, big - margin, big - margin], fill=color)
        return img.resize((size, size), Image.LANCZOS)
    else:
        # For settings preview: transparent background
        img = Image.new("RGBA", (big, big), (0, 0, 0, 0))
        draw = ImageDraw.Draw(img)
        margin = max(1, int(big * 0.08))
        draw.ellipse([margin, margin, big - margin, big - margin], fill=color)
        return img.resize((size, size), Image.LANCZOS)


class OverlayIndicator:
    """A small floating dot on screen. Click-through, always on top."""

    def __init__(self):
        self.root = tk.Tk()
        self.root.withdraw()
        self.visible = True
        self.settings_window = None
        self._current_color = "gray"

        self.root.overrideredirect(True)
        self.root.attributes("-topmost", True)
        self.root.attributes("-transparentcolor", "magenta")
        self.root.configure(bg="magenta")

        size = settings["dot_size"]
        self.canvas = tk.Canvas(
            self.root, width=size, height=size,
            bg="magenta", highlightthickness=0
        )
        self.canvas.pack()
        self.dot = self.canvas.create_oval(2, 2, size - 2, size - 2, fill="gray", outline="")

        self._position()
        self._make_click_through()
        self.root.deiconify()

    def _position(self):
        size = settings["dot_size"]
        margin = settings["dot_margin"]
        screen_w = self.root.winfo_screenwidth()
        screen_h = self.root.winfo_screenheight()
        pos = settings["dot_position"]

        if pos == "custom" and settings["dot_x"] is not None:
            x, y = settings["dot_x"], settings["dot_y"]
        elif pos == "top-left":
            x, y = margin, margin
        elif pos == "top-right":
            x, y = screen_w - size - margin, margin
        elif pos == "bottom-left":
            x, y = margin, screen_h - size - margin - 48
        else:  # bottom-right
            x, y = screen_w - size - margin, screen_h - size - margin - 48

        self.root.geometry(f"{size}x{size}+{x}+{y}")

    def _get_hwnd(self):
        self.root.update_idletasks()
        return int(self.root.frame(), 16)

    def _make_click_through(self):
        hwnd = self._get_hwnd()
        GWL_EXSTYLE = -20
        WS_EX_LAYERED = 0x80000
        WS_EX_TRANSPARENT = 0x20
        style = ctypes.windll.user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
        ctypes.windll.user32.SetWindowLongW(
            hwnd, GWL_EXSTYLE, style | WS_EX_LAYERED | WS_EX_TRANSPARENT
        )

    def _make_clickable(self):
        hwnd = self._get_hwnd()
        GWL_EXSTYLE = -20
        WS_EX_TRANSPARENT = 0x20
        style = ctypes.windll.user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
        ctypes.windll.user32.SetWindowLongW(
            hwnd, GWL_EXSTYLE, style & ~WS_EX_TRANSPARENT
        )

    def start_drag_mode(self, callback):
        """Make the dot draggable. Removes transparency so it's clickable."""
        self._drag_callback = callback
        self._drag_data = {"x": 0, "y": 0}

        # Remove magenta transparency so the whole dot area is clickable
        self.root.attributes("-transparentcolor", "")
        self.root.configure(bg="#333333")
        self.canvas.config(bg="#333333")

        # Remove click-through
        self._make_clickable()

        self.canvas.bind("<ButtonPress-1>", self._drag_start)
        self.canvas.bind("<B1-Motion>", self._drag_move)
        self.canvas.bind("<ButtonRelease-1>", self._drag_stop)

    def _drag_start(self, event):
        self._drag_data["x"] = event.x
        self._drag_data["y"] = event.y

    def _drag_move(self, event):
        dx = event.x - self._drag_data["x"]
        dy = event.y - self._drag_data["y"]
        x = self.root.winfo_x() + dx
        y = self.root.winfo_y() + dy
        self.root.geometry(f"+{x}+{y}")

    def _drag_stop(self, event):
        self.canvas.unbind("<ButtonPress-1>")
        self.canvas.unbind("<B1-Motion>")
        self.canvas.unbind("<ButtonRelease-1>")

        x = self.root.winfo_x()
        y = self.root.winfo_y()

        # Restore original appearance
        self.root.attributes("-transparentcolor", "magenta")
        self.root.configure(bg="magenta")
        self.canvas.config(bg="magenta")
        self.canvas.itemconfig(self.dot, fill=self._current_color)

        self._make_click_through()

        if self._drag_callback:
            self._drag_callback(x, y)
        self._drag_callback = None

    def refresh(self):
        """Rebuild dot with current settings."""
        size = settings["dot_size"]
        self.canvas.config(width=size, height=size)
        self.canvas.coords(self.dot, 2, 2, size - 2, size - 2)
        self._position()

    def set_color(self, color):
        self._current_color = color
        self.root.after(0, lambda: self.canvas.itemconfig(self.dot, fill=color))

    def show(self):
        self.visible = True
        self.root.after(0, self.root.deiconify)

    def hide(self):
        self.visible = False
        self.root.after(0, self.root.withdraw)

    def toggle(self):
        if self.visible:
            self.hide()
        else:
            self.show()

    def open_settings(self):
        self.root.after(0, self._open_settings_window)

    def _open_settings_window(self):
        if self.settings_window and self.settings_window.winfo_exists():
            self.settings_window.lift()
            return
        self.settings_window = SettingsWindow(self.root, self)

    def run(self):
        self.root.mainloop()

    def stop(self):
        self.root.after(0, self.root.destroy)


# ── Settings GUI ────────────────────────────────────────────────────────────


class SettingsWindow:
    def __init__(self, parent, overlay_ref):
        self.overlay = overlay_ref
        self.win = tk.Toplevel(parent)
        self.win.title("Whisper Speak — Settings")
        self.win.resizable(True, True)
        self.win.attributes("-topmost", True)

        # Snapshot to restore on cancel
        self._snapshot = json.loads(json.dumps(settings))
        self.edited = json.loads(json.dumps(settings))
        self.hotkey_var = tk.StringVar(value=settings["hotkey"].upper())
        self.capturing_hotkey = False

        self._build_ui()
        self._setup_live_preview()
        self.win.protocol("WM_DELETE_WINDOW", self._cancel)

        # Size window to fit content
        self.win.update_idletasks()
        self.win.geometry("")  # auto-size to content
        self.win.minsize(480, 300)

        self.win.grab_set()

    def winfo_exists(self):
        try:
            return self.win.winfo_exists()
        except Exception:
            return False

    def lift(self):
        try:
            self.win.lift()
        except Exception:
            pass

    def _build_ui(self):
        # Tabbed notebook
        notebook = ttk.Notebook(self.win)
        notebook.pack(fill="both", expand=True, padx=5, pady=5)

        # ── Tab 1: General ──
        tab_general = ttk.Frame(notebook, padding=10)
        notebook.add(tab_general, text="General")

        pad = {"padx": 0, "pady": 5}

        # ── Whisper Model ──
        frame0 = ttk.LabelFrame(tab_general, text="Whisper Model", padding=10)
        frame0.pack(fill="x", **pad)

        ttk.Label(frame0, text=(
            "Larger models are more accurate but take longer to transcribe and use more memory. "
            "English-only models are more accurate for English speech but cannot handle other languages."
        ), foreground="gray", wraplength=450, justify="left").pack(anchor="w")

        # Model table using grid for proper alignment
        table = ttk.Frame(frame0)
        table.pack(fill="x", pady=(8, 0))

        bold_font = ("Segoe UI", 8, "bold")
        ttk.Label(table, text="Model", font=bold_font, anchor="w").grid(row=0, column=0, columnspan=2, sticky="w", padx=(0, 10))
        ttk.Label(table, text="Download", font=bold_font, anchor="w").grid(row=0, column=2, sticky="w", padx=(0, 10))
        ttk.Label(table, text="RAM", font=bold_font, anchor="w").grid(row=0, column=3, sticky="w", padx=(0, 10))
        ttk.Label(table, text="Speed", font=bold_font, anchor="w").grid(row=0, column=4, sticky="w", padx=(0, 10))

        self.model_var = tk.StringVar(value=self.edited["model"])
        self.model_delete_btns = {}
        for i, (name, info) in enumerate(MODEL_INFO.items(), start=1):
            ttk.Radiobutton(
                table, text=MODEL_DISPLAY.get(name, name.capitalize()),
                variable=self.model_var, value=name
            ).grid(row=i, column=0, columnspan=2, sticky="w")
            ttk.Label(table, text=info["size"], anchor="w").grid(row=i, column=2, sticky="w", padx=(0, 10))
            ttk.Label(table, text=info["ram"], anchor="w").grid(row=i, column=3, sticky="w", padx=(0, 10))
            ttk.Label(table, text=info["speed"], anchor="w").grid(row=i, column=4, sticky="w", padx=(0, 10))
            downloaded = is_model_downloaded(name)
            if downloaded:
                ttk.Label(table, text="Downloaded", foreground="green").grid(row=i, column=5, sticky="w", padx=(5, 0))
                # Don't allow deleting the currently active model
                if name != settings["model"]:
                    del_btn = ttk.Button(
                        table, text="Delete", width=6,
                        command=lambda n=name, r=i: self._delete_model_grid(n, r)
                    )
                    del_btn.grid(row=i, column=6, sticky="w", padx=(5, 0))
                    self.model_delete_btns[name] = del_btn
        self._model_table = table

        # ── Recording ──
        frame = ttk.LabelFrame(tab_general, text="Recording", padding=10)
        frame.pack(fill="x", **pad)

        row = ttk.Frame(frame)
        row.pack(fill="x")
        ttk.Label(row, text="Key:").pack(side="left")
        self.hotkey_label = ttk.Label(
            row, textvariable=self.hotkey_var, width=10,
            relief="sunken", anchor="center"
        )
        self.hotkey_label.pack(side="left", padx=(5, 5))
        self.hotkey_btn = ttk.Button(row, text="Change", command=self._capture_hotkey)
        self.hotkey_btn.pack(side="left")

        mode_row = ttk.Frame(frame)
        mode_row.pack(fill="x", pady=(8, 0))
        ttk.Label(mode_row, text="Mode:").pack(side="left")
        self.mode_var = tk.StringVar(value=self.edited.get("hotkey_mode", "push"))
        mode_options = ttk.Frame(mode_row)
        mode_options.pack(side="left", padx=(5, 0))
        ttk.Radiobutton(
            mode_options, text="Push to talk (press to start, press again to stop)",
            variable=self.mode_var, value="push"
        ).pack(anchor="w")
        ttk.Radiobutton(
            mode_options, text="Hold to talk (hold key to record, release to stop)",
            variable=self.mode_var, value="hold"
        ).pack(anchor="w")

        # ── Language & Translation ──
        frame_lang = ttk.LabelFrame(tab_general, text="Language", padding=10)
        frame_lang.pack(fill="x", **pad)

        lang_row = ttk.Frame(frame_lang)
        lang_row.pack(fill="x")
        ttk.Label(lang_row, text="Speech language:").pack(side="left")
        current_lang = self.edited.get("language", "auto")
        # Map code -> display name and back
        self._lang_to_name = {code: name for code, name in LANGUAGES.items()}
        self._name_to_lang = {name: code for code, name in LANGUAGES.items()}
        current_name = self._lang_to_name.get(current_lang, "Auto-detect")
        self.lang_var = tk.StringVar(value=current_name)
        ttk.OptionMenu(
            lang_row, self.lang_var, current_name,
            *self._lang_to_name.values()
        ).pack(side="left", padx=(5, 0))

        translate_row = ttk.Frame(frame_lang)
        translate_row.pack(fill="x", pady=(5, 0))
        self.translate_var = tk.BooleanVar(value=self.edited.get("translate_to_english", False))
        ttk.Checkbutton(
            translate_row, text="Translate to English",
            variable=self.translate_var
        ).pack(side="left")
        ttk.Label(translate_row, text="(transcribes foreign speech into English)",
                  foreground="gray").pack(side="left", padx=(5, 0))

        # ── Output ──
        frame_output = ttk.LabelFrame(tab_general, text="Output", padding=10)
        frame_output.pack(fill="x", **pad)
        self.paste_var = tk.BooleanVar(value=self.edited.get("auto_paste", True))
        ttk.Checkbutton(
            frame_output, text="Auto-paste transcribed text at cursor",
            variable=self.paste_var
        ).pack(anchor="w")
        ttk.Label(frame_output, text="When off, text is only copied to clipboard.",
                  foreground="gray").pack(anchor="w", padx=(20, 0))

        # ── Tab 2: Appearance ──
        tab_appearance = ttk.Frame(notebook, padding=10)
        notebook.add(tab_appearance, text="Appearance")

        # ── Indicator Dot ──
        frame2 = ttk.LabelFrame(tab_appearance, text="Indicator Dot", padding=10)
        frame2.pack(fill="x", **pad)

        self._pos_labels = {
            "top-left": "Top Left", "top-right": "Top Right",
            "bottom-left": "Bottom Left", "bottom-right": "Bottom Right",
            "custom": "Custom",
        }
        self._pos_from_label = {v: k for k, v in self._pos_labels.items()}

        row3 = ttk.Frame(frame2)
        row3.pack(fill="x")
        ttk.Label(row3, text="Position:").pack(side="left")
        current_label = self._pos_labels.get(self.edited["dot_position"], "Bottom Right")
        self.pos_var = tk.StringVar(value=current_label)
        ttk.OptionMenu(
            row3, self.pos_var, current_label,
            *self._pos_labels.values()
        ).pack(side="left", padx=(5, 0))
        self.place_btn = ttk.Button(row3, text="Drag to location", command=self._start_placement)
        self.place_btn.pack(side="left", padx=(5, 0))
        self.place_hint = ttk.Label(row3, text="", foreground="gray")
        self.place_hint.pack(side="left", padx=(5, 0))

        row4 = ttk.Frame(frame2)
        row4.pack(fill="x", pady=(5, 0))
        ttk.Label(row4, text="Size:").pack(side="left")
        self.size_var = tk.IntVar(value=self.edited["dot_size"])
        self.size_label = ttk.Label(row4, text=str(self.edited["dot_size"]), width=3)
        scale = ttk.Scale(
            row4, from_=8, to=64, variable=self.size_var, orient="horizontal",
            command=lambda v: self.size_label.config(text=str(int(float(v))))
        )
        scale.pack(side="left", fill="x", expand=True, padx=(5, 5))
        self.size_label.pack(side="left")

        # ── Colors ──
        frame3 = ttk.LabelFrame(tab_appearance, text="Indicator Dot and Tray Icon Colors", padding=10)
        frame3.pack(fill="x", **pad)
        ttk.Label(frame3, text="Click a preview to change its color.", foreground="gray").pack(anchor="w", pady=(0, 5))

        self.color_buttons = {}
        self._color_photos = {}  # keep references to prevent GC
        for label, key in [("Ready:", "idle"), ("Recording:", "recording"),
                           ("Transcribing:", "transcribing"), ("Loading:", "loading")]:
            row = ttk.Frame(frame3)
            row.pack(fill="x", pady=3)
            ttk.Label(row, text=label, width=14, anchor="w").pack(side="left")

            # Dot preview
            dot_canvas = tk.Canvas(row, width=24, height=24,
                                   highlightthickness=0, cursor="hand2")
            dot_canvas.pack(side="left", padx=(5, 3))
            dot_canvas.bind("<Button-1>", lambda e, k=key: self._pick_color(k))

            # Tray icon preview
            tray_canvas = tk.Canvas(row, width=24, height=24,
                                    highlightthickness=0, cursor="hand2")
            tray_canvas.pack(side="left", padx=(3, 5))
            tray_canvas.bind("<Button-1>", lambda e, k=key: self._pick_color(k))

            color_lbl = ttk.Label(row, text=self.edited["dot_colors"][key])
            color_lbl.pack(side="left")
            self.color_buttons[key] = (dot_canvas, tray_canvas, color_lbl)
            self._update_color_preview(key)

        # ── Tab 3: Audio ──
        tab_audio = ttk.Frame(notebook, padding=10)
        notebook.add(tab_audio, text="Audio")

        # ── Input device ──
        frame_mic = ttk.LabelFrame(tab_audio, text="Microphone", padding=10)
        frame_mic.pack(fill="x", **pad)
        devices = get_input_devices()
        default_name = get_default_device_name()
        self._device_map = {}
        display_names = []
        for idx, name in devices:
            label = f"{name} (System Default)" if name == default_name else name
            display_names.append(label)
            self._device_map[label] = name

        current_device = self.edited.get("input_device")
        if current_device:
            current_label = next(
                (lbl for lbl, n in self._device_map.items() if n == current_device),
                display_names[0] if display_names else ""
            )
        else:
            current_label = next(
                (lbl for lbl in display_names if "(System Default)" in lbl),
                display_names[0] if display_names else ""
            )
        self.device_var = tk.StringVar(value=current_label)
        ttk.OptionMenu(
            frame_mic, self.device_var, current_label, *display_names
        ).pack(fill="x")

        frame4 = ttk.LabelFrame(tab_audio, text="Audio Buffer", padding=10)
        frame4.pack(fill="x", **pad)

        ttk.Label(frame4, text=(
            "Padding around your recording to avoid cutting off speech.\n"
            "Your microphone is always passively listening so the pre-buffer\n"
            "can capture what you said just before pressing the key."
        ), foreground="gray").pack(anchor="w", pady=(0, 8))

        row5 = ttk.Frame(frame4)
        row5.pack(fill="x")
        ttk.Label(row5, text="Pre-recording:").pack(side="left")
        self.buf_start_var = tk.StringVar(value=str(self.edited["buffer_start"]))
        ttk.Spinbox(
            row5, from_=0.0, to=5.0, increment=0.5,
            textvariable=self.buf_start_var, width=5
        ).pack(side="left", padx=(5, 5))
        ttk.Label(row5, text="seconds before you press the key").pack(side="left")

        row6 = ttk.Frame(frame4)
        row6.pack(fill="x", pady=(5, 0))
        ttk.Label(row6, text="Post-recording:").pack(side="left")
        self.buf_end_var = tk.StringVar(value=str(self.edited["buffer_end"]))
        ttk.Spinbox(
            row6, from_=0.0, to=5.0, increment=0.5,
            textvariable=self.buf_end_var, width=5
        ).pack(side="left", padx=(5, 5))
        ttk.Label(row6, text="seconds after you press stop").pack(side="left")

        # ── Sound Feedback ──
        frame_sound = ttk.LabelFrame(tab_audio, text="Sound Feedback", padding=10)
        frame_sound.pack(fill="x", **pad)
        self.sound_var = tk.BooleanVar(value=self.edited.get("sound_feedback", False))
        ttk.Checkbutton(
            frame_sound, text="Beep when recording starts and stops",
            variable=self.sound_var
        ).pack(anchor="w")

        # ── Buttons ──
        btn_frame = ttk.Frame(self.win)
        btn_frame.pack(fill="x", padx=10, pady=(10, 10))
        ttk.Button(btn_frame, text="Save", command=self._save).pack(side="right", padx=(5, 0))
        ttk.Button(btn_frame, text="Cancel", command=self._cancel).pack(side="right")
        ttk.Button(btn_frame, text="Restore Defaults", command=self._restore_defaults).pack(side="left")

    def _restore_defaults(self):
        d = DEFAULT_SETTINGS
        self.edited = json.loads(json.dumps(d))
        self.hotkey_var.set(d["hotkey"].upper())
        self.model_var.set(d["model"])
        self.pos_var.set(self._pos_labels.get(d["dot_position"], "Bottom Right"))
        self.place_hint.config(text="")
        self.size_var.set(d["dot_size"])
        self.size_label.config(text=str(d["dot_size"]))
        self.buf_start_var.set(str(d["buffer_start"]))
        self.buf_end_var.set(str(d["buffer_end"]))
        self.lang_var.set(self._lang_to_name.get(d["language"], "Auto-detect"))
        self.translate_var.set(d["translate_to_english"])
        self.sound_var.set(d["sound_feedback"])
        self.paste_var.set(d["auto_paste"])
        self.mode_var.set(d["hotkey_mode"])
        for key in self.color_buttons:
            self._update_color_preview(key)
        self._preview()

    def _start_placement(self):
        self.pos_var.set("Custom")
        self.place_btn.config(state="disabled")
        self.place_hint.config(text="Drag the dot, then release.")
        # Release the modal grab so the dot can receive mouse events
        self.win.grab_release()
        self.win.withdraw()
        if self.overlay:
            self.overlay.root.after(0, lambda: self.overlay.start_drag_mode(self._on_placement_done))

    def _on_placement_done(self, x, y):
        self.edited["dot_x"] = x
        self.edited["dot_y"] = y
        self.place_btn.config(state="normal")
        self.place_hint.config(text=f"Set to ({x}, {y})")
        # Restore the settings window
        self.win.deiconify()
        self.win.grab_set()
        self.win.lift()

    def _delete_model_grid(self, name, grid_row):
        """Delete a downloaded model and update the UI (grid-based table)."""
        delete_model(name)
        # Remove the Downloaded label and Delete button from this grid row
        for widget in self._model_table.grid_slaves(row=grid_row):
            if isinstance(widget, ttk.Label) and widget.cget("text") == "Downloaded":
                widget.destroy()
            elif isinstance(widget, ttk.Button) and widget.cget("text") == "Delete":
                widget.destroy()
        self.model_delete_btns.pop(name, None)

    def _capture_hotkey(self):
        if self.capturing_hotkey:
            return
        self.capturing_hotkey = True
        self.hotkey_var.set("Press a key...")
        self.hotkey_btn.config(state="disabled")

        # Temporarily unhook current hotkey to avoid it firing during capture
        for h in _hotkey_hooks:
            try:
                keyboard.unhook(h)
            except Exception:
                pass

        def on_key(event):
            self.hotkey_var.set(event.name.upper())
            self.edited["hotkey"] = event.name
            self.capturing_hotkey = False
            self.hotkey_btn.config(state="normal")
            keyboard.unhook(hook)
            # Re-register the current hotkey (will be swapped on save if changed)
            register_hotkey()

        hook = keyboard.on_press(on_key, suppress=False)

    def _update_color_preview(self, key):
        """Render dot and tray icon previews for a color key."""
        from PIL import ImageTk
        color_hex = self.edited["dot_colors"][key]
        dot_canvas, tray_canvas, color_lbl = self.color_buttons[key]

        # Dot preview (anti-aliased, transparent bg)
        dot_img = _make_dot_image(24, color_hex, bg="transparent")
        dot_photo = ImageTk.PhotoImage(dot_img)
        dot_canvas.delete("all")
        dot_canvas.create_image(0, 0, anchor="nw", image=dot_photo)

        # Tray icon preview (anti-aliased)
        tray_img = make_tray_icon(_hex_to_rgb(color_hex))
        tray_photo = ImageTk.PhotoImage(tray_img.resize((24, 24), Image.LANCZOS))
        tray_canvas.delete("all")
        tray_canvas.create_image(0, 0, anchor="nw", image=tray_photo)

        # Keep references
        self._color_photos[f"{key}_dot"] = dot_photo
        self._color_photos[f"{key}_tray"] = tray_photo
        color_lbl.config(text=color_hex)

    def _pick_color(self, key):
        color = colorchooser.askcolor(
            color=self.edited["dot_colors"][key],
            title=f"Pick color for {key}",
            parent=self.win
        )
        if color and color[1]:
            self.edited["dot_colors"][key] = color[1]
            self._update_color_preview(key)
            self._preview()

    def _setup_live_preview(self):
        """Wire up variable traces so the overlay updates as you change settings."""
        self.pos_var.trace_add("write", lambda *_: self._preview())
        self.size_var.trace_add("write", lambda *_: self._preview())

    def _preview(self):
        """Apply current UI values to the overlay without saving."""
        global settings
        settings["dot_position"] = self._pos_from_label.get(self.pos_var.get(), "bottom-right")
        try:
            settings["dot_size"] = int(float(self.size_var.get()))
        except (ValueError, tk.TclError):
            pass
        settings["dot_colors"] = dict(self.edited["dot_colors"])
        if self.edited.get("dot_x") is not None:
            settings["dot_x"] = self.edited["dot_x"]
            settings["dot_y"] = self.edited["dot_y"]
        if self.overlay:
            self.overlay.refresh()
            self.overlay.set_color(settings["dot_colors"].get(current_state, "#555555"))

    def _cancel(self):
        """Restore original settings and close."""
        global settings
        settings = self._snapshot
        if self.overlay:
            self.overlay.refresh()
            self.overlay.set_color(settings["dot_colors"].get(current_state, "#555555"))
        self.win.destroy()

    def _save(self):
        global settings

        self.edited["dot_position"] = self._pos_from_label.get(self.pos_var.get(), "bottom-right")
        self.edited["dot_size"] = int(float(self.size_var.get()))
        self.edited["model"] = self.model_var.get()
        self.edited["hotkey_mode"] = self.mode_var.get()
        self.edited["language"] = self._name_to_lang.get(self.lang_var.get(), "auto")
        self.edited["translate_to_english"] = self.translate_var.get()
        self.edited["sound_feedback"] = self.sound_var.get()
        self.edited["auto_paste"] = self.paste_var.get()

        # Input device
        selected_label = self.device_var.get()
        selected_device = self._device_map.get(selected_label)
        default_name = get_default_device_name()
        if selected_device == default_name:
            self.edited["input_device"] = None  # use system default
        else:
            self.edited["input_device"] = selected_device

        try:
            self.edited["buffer_start"] = max(0.0, float(self.buf_start_var.get()))
        except ValueError:
            self.edited["buffer_start"] = 0.0
        try:
            self.edited["buffer_end"] = max(0.0, float(self.buf_end_var.get()))
        except ValueError:
            self.edited["buffer_end"] = 0.5

        old_hotkey = settings["hotkey"]
        old_mode = settings.get("hotkey_mode", "push")
        old_model = settings["model"]
        old_device = settings.get("input_device")
        settings = self.edited
        save_settings(settings)

        update_pre_buffer_size()

        if self.overlay:
            self.overlay.refresh()
            self.overlay.set_color(settings["dot_colors"].get(current_state, "#555555"))

        # Re-register hotkey if key or mode changed
        if old_hotkey != settings["hotkey"] or old_mode != settings["hotkey_mode"]:
            register_hotkey(old_hotkey)

        # Restart audio stream if device changed
        if old_device != settings.get("input_device"):
            restart_stream()

        # Reload model if changed
        if old_model != settings["model"]:
            self.win.destroy()
            _show_model_loader(self.overlay)
        else:
            self.win.destroy()


def _show_model_loader(overlay_ref):
    """Show a progress window while downloading/loading the new model."""
    global model
    model_name = settings["model"]
    already_downloaded = is_model_downloaded(model_name)

    win = tk.Toplevel(overlay_ref.root)
    win.title("Whisper Speak")
    win.resizable(False, False)
    win.attributes("-topmost", True)
    win.geometry("350x130")
    win.protocol("WM_DELETE_WINDOW", lambda: None)  # prevent closing during load

    ttk.Label(win, text=f"{'Loading' if already_downloaded else 'Downloading'} model: {model_name}",
              font=("Segoe UI", 11)).pack(pady=(15, 5))
    status_label = ttk.Label(win, text="Loading into memory..." if already_downloaded else "Downloading...",
                             foreground="gray")
    status_label.pack()

    if already_downloaded:
        progress = ttk.Progressbar(win, mode="indeterminate", length=280)
        progress.pack(pady=(10, 15))
        progress.start(15)
    else:
        progress = ttk.Progressbar(win, mode="determinate", length=280, maximum=100)
        progress.pack(pady=(10, 15))

    # Center the window
    win.update_idletasks()
    x = (win.winfo_screenwidth() - 350) // 2
    y = (win.winfo_screenheight() - 120) // 2
    win.geometry(f"+{x}+{y}")

    update_state("loading", "Whisper Speak — Loading model...")

    def update_progress(percent, text):
        overlay_ref.root.after(0, lambda: _safe_update(progress, status_label, percent, text))

    def _safe_update(prog, lbl, pct, txt):
        try:
            prog["value"] = pct
            lbl.config(text=txt)
        except Exception:
            pass

    def load():
        global model
        try:
            if not already_downloaded:
                _download_model(model_name, update_progress)
                update_progress(100, "Loading into memory...")
                # Switch to indeterminate for the load phase
                overlay_ref.root.after(0, lambda: _switch_to_indeterminate(progress))

            new_model = whisper.load_model(model_name)
            model = new_model
            overlay_ref.root.after(0, lambda: _finish_model_load(win, overlay_ref, True))
        except Exception as e:
            overlay_ref.root.after(0, lambda: _finish_model_load(win, overlay_ref, False, str(e)))

    threading.Thread(target=load, daemon=True).start()


def _switch_to_indeterminate(progress):
    try:
        progress.config(mode="indeterminate")
        progress.start(15)
    except Exception:
        pass


def _download_model(name, progress_callback):
    """Download a whisper model with progress reporting."""
    url = whisper._MODELS.get(name)
    if not url:
        raise ValueError(f"Unknown model: {name}")

    os.makedirs(WHISPER_CACHE, exist_ok=True)
    info = MODEL_INFO.get(name, {})
    dest = os.path.join(WHISPER_CACHE, info.get("file", f"{name}.pt"))
    tmp = dest + ".tmp"

    req = urllib.request.urlopen(url)
    total = int(req.headers.get("Content-Length", 0))
    downloaded = 0
    block_size = 1024 * 256  # 256 KB chunks

    with open(tmp, "wb") as f:
        while True:
            chunk = req.read(block_size)
            if not chunk:
                break
            f.write(chunk)
            downloaded += len(chunk)
            if total > 0:
                pct = downloaded / total * 100
                mb_done = downloaded / (1024 * 1024)
                mb_total = total / (1024 * 1024)
                progress_callback(pct, f"Downloading... {mb_done:.0f} / {mb_total:.0f} MB")

    os.replace(tmp, dest)


def _finish_model_load(win, overlay_ref, success, error=None):
    if success:
        update_state("idle", f"Whisper Speak — Ready ({settings['hotkey'].upper()})")
    else:
        update_state("idle", f"Whisper Speak — Model load failed")
    try:
        win.destroy()
    except Exception:
        pass


# ── Tray icon images ────────────────────────────────────────────────────────


def make_tray_icon(color, letter="W"):
    """Draw a 64x64 tray icon — colored circle with a letter. Rendered at 4x for anti-aliasing."""
    scale = 4
    big = 64 * scale
    img = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    margin = int(big * 0.06)
    draw.ellipse([margin, margin, big - margin, big - margin], fill=color)
    try:
        font = ImageFont.truetype("arialbd.ttf", int(big * 0.50))
    except Exception:
        try:
            font = ImageFont.truetype("arial.ttf", int(big * 0.50))
        except Exception:
            font = ImageFont.load_default()
    bbox = font.getbbox(letter)
    tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
    x = (big - tw) / 2 - bbox[0]
    y = (big - th) / 2 - bbox[1]
    # Dark outline
    ow = max(1, int(big * 0.015))
    for dx in range(-ow, ow + 1):
        for dy in range(-ow, ow + 1):
            if dx * dx + dy * dy <= ow * ow:
                draw.text((x + dx, y + dy), letter, fill=(40, 5, 5), font=font)
    draw.text((x, y), letter, fill="white", font=font)
    return img.resize((64, 64), Image.LANCZOS)


def _hex_to_rgb(hex_color):
    """Convert '#RRGGBB' to (R, G, B) tuple."""
    h = hex_color.lstrip("#")
    return tuple(int(h[i:i+2], 16) for i in (0, 2, 4))


def update_state(state, tooltip):
    global current_state
    current_state = state
    if tray_icon:
        color = settings["dot_colors"].get(state, "#555555")
        tray_icon.icon = make_tray_icon(_hex_to_rgb(color))
        tray_icon.title = tooltip
    if overlay:
        overlay.set_color(settings["dot_colors"].get(state, "#555555"))


# ── Audio ────────────────────────────────────────────────────────────────────


def audio_callback(indata, frames, time_info, status):
    if recording:
        audio_frames.append(indata.copy())
    else:
        pre_buffer.append(indata.copy())


def _get_device_index():
    """Get the sounddevice index for the configured input device, or None for default."""
    name = settings.get("input_device")
    if not name:
        return None
    for idx, dev_name in get_input_devices():
        if dev_name == name:
            return idx
    return None


def restart_stream():
    """Restart the audio stream with the current device setting."""
    global stream
    try:
        stream.stop()
        stream.close()
    except Exception:
        pass
    device = _get_device_index()
    stream = sd.InputStream(
        samplerate=SAMPLE_RATE, channels=1, dtype="float32",
        callback=audio_callback, device=device
    )
    stream.start()


stream = sd.InputStream(
    samplerate=SAMPLE_RATE, channels=1, dtype="float32",
    callback=audio_callback, device=_get_device_index()
)
stream.start()


def transcribe():
    global audio_frames
    if not audio_frames:
        update_state("idle", f"Whisper Speak — Ready ({settings['hotkey'].upper()})")
        return

    audio = np.concatenate(audio_frames, axis=0).flatten()
    audio_frames = []

    update_state("transcribing", "Whisper Speak — Transcribing...")

    try:
        import torch
        audio_tensor = torch.from_numpy(audio).float()

        lang = settings.get("language", "auto")
        task = "translate" if settings.get("translate_to_english") else "transcribe"
        kwargs = {"fp16": False, "task": task}
        if lang != "auto":
            kwargs["language"] = lang

        result = model.transcribe(audio_tensor, **kwargs)
        text = result["text"].strip()

        if text:
            pyperclip.copy(text)
            if settings.get("auto_paste", True):
                keyboard.write(text)
    except Exception:
        pass  # fail silently in background thread

    update_state("idle", f"Whisper Speak — Ready ({settings['hotkey'].upper()})")


def _start_recording():
    global recording, audio_frames
    audio_frames = list(pre_buffer)
    pre_buffer.clear()
    recording = True
    play_sound(600, 100)  # short low beep = start
    update_state("recording", "Whisper Speak — Recording...")


def _stop_recording():
    global recording
    if not recording:
        return
    play_sound(800, 100)  # short high beep = stop
    buf_end = settings["buffer_end"]
    if buf_end > 0:
        # Keep recording for the post-buffer duration, then stop
        update_state("transcribing", "Whisper Speak — Processing...")
        def delayed_stop():
            global recording
            time.sleep(buf_end)
            recording = False
            transcribe()
        threading.Thread(target=delayed_stop, daemon=True).start()
    else:
        recording = False
        update_state("transcribing", "Whisper Speak — Processing...")
        threading.Thread(target=transcribe, daemon=True).start()


def on_hotkey_push(event):
    """Push-to-talk: press once to start, press again to stop."""
    if not recording:
        _start_recording()
    else:
        _stop_recording()


def on_hotkey_hold_press(event):
    """Hold-to-talk: key down starts recording."""
    if not recording:
        _start_recording()


def on_hotkey_hold_release(event):
    """Hold-to-talk: key up stops recording."""
    _stop_recording()


_hotkey_hooks = []


def register_hotkey(old_key=None):
    """Register keyboard hooks based on current settings. Unhooks old key first."""
    global _hotkey_hooks
    # Unhook previous
    for hook in _hotkey_hooks:
        try:
            keyboard.unhook(hook)
        except Exception:
            pass
    _hotkey_hooks = []

    key = settings["hotkey"]
    mode = settings.get("hotkey_mode", "push")

    if mode == "hold":
        h1 = keyboard.on_press_key(key, on_hotkey_hold_press, suppress=True)
        h2 = keyboard.on_release_key(key, on_hotkey_hold_release, suppress=True)
        _hotkey_hooks = [h1, h2]
    else:
        h1 = keyboard.on_press_key(key, on_hotkey_push, suppress=True)
        _hotkey_hooks = [h1]


# ── Tray + startup ──────────────────────────────────────────────────────────


def on_quit(icon, item):
    stream.stop()
    if overlay:
        overlay.stop()
    icon.stop()
    keyboard.unhook_all()
    os._exit(0)


def on_settings(icon, item):
    if overlay:
        overlay.open_settings()


def toggle_overlay(icon, item):
    if overlay:
        overlay.toggle()


def setup_tray():
    global tray_icon, model

    tray_icon = pystray.Icon(
        "whisper_speak",
        icon=make_tray_icon(_hex_to_rgb(settings["dot_colors"].get("loading", "#C89600"))),
        title="Whisper Speak — Loading model...",
        menu=pystray.Menu(
            pystray.MenuItem("Whisper Speak", None, enabled=False),
            pystray.MenuItem(
                lambda item: f"Model: {MODEL_DISPLAY.get(settings['model'], settings['model'].capitalize())}", None, enabled=False
            ),
            pystray.MenuItem(
                lambda item: f"Hotkey: {settings['hotkey'].upper()}", None, enabled=False
            ),
            pystray.MenuItem(
                lambda item: f"Mode: {'Push to talk' if settings.get('hotkey_mode', 'push') == 'push' else 'Hold to talk'}",
                None, enabled=False
            ),
            pystray.MenuItem(
                lambda item: f"Language: {LANGUAGES.get(settings.get('language', 'auto'), 'Auto-detect')}",
                None, enabled=False
            ),
            pystray.MenuItem(
                lambda item: f"Sound feedback: {'On' if settings.get('sound_feedback') else 'Off'}",
                None, enabled=False
            ),
            pystray.MenuItem(
                lambda item: f"Auto-paste: {'On' if settings.get('auto_paste', True) else 'Off'}",
                None, enabled=False
            ),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem(
                "Show indicator",
                toggle_overlay,
                checked=lambda item: overlay and overlay.visible,
            ),
            pystray.MenuItem("Settings", on_settings),
            pystray.MenuItem("Quit", on_quit),
        ),
    )

    def load_and_listen():
        global model
        # Wait for tray icon to be fully running before loading model
        time.sleep(0.5)
        model = whisper.load_model(settings["model"])
        update_state("idle", f"Whisper Speak — Ready ({settings['hotkey'].upper()})")
        register_hotkey()

    threading.Thread(target=load_and_listen, daemon=True).start()
    tray_icon.run()


if __name__ == "__main__":
    overlay = OverlayIndicator()
    update_state("loading", "Whisper Speak — Loading model...")

    # Run tray icon in a separate thread, overlay runs on the main thread (tkinter needs it)
    threading.Thread(target=setup_tray, daemon=True).start()
    overlay.run()
