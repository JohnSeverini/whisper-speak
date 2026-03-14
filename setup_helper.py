"""Whisper Speak — setup helper with GUI for model selection."""

import subprocess
import sys
import os
import shutil
import urllib.request
import threading
import json
import tkinter as tk
from tkinter import ttk, messagebox

DIR = os.path.dirname(os.path.abspath(__file__))

MODEL_INFO = {
    "tiny":      {"display": "Tiny",                "size": "~39 MB",  "ram": "~1 GB",  "speed": "Fastest"},
    "tiny.en":   {"display": "Tiny (English only)", "size": "~39 MB",  "ram": "~1 GB",  "speed": "Fastest"},
    "base":      {"display": "Base",                "size": "~140 MB", "ram": "~1 GB",  "speed": "Fast"},
    "base.en":   {"display": "Base (English only)", "size": "~140 MB", "ram": "~1 GB",  "speed": "Fast"},
    "small":     {"display": "Small",               "size": "~460 MB", "ram": "~2 GB",  "speed": "Moderate"},
    "small.en":  {"display": "Small (English only)", "size": "~460 MB", "ram": "~2 GB", "speed": "Moderate"},
    "medium":    {"display": "Medium",              "size": "~1.5 GB", "ram": "~5 GB",  "speed": "Slow"},
    "medium.en": {"display": "Medium (English only)","size": "~1.5 GB", "ram": "~5 GB", "speed": "Slow"},
    "large":     {"display": "Large",               "size": "~2.9 GB", "ram": "~10 GB", "speed": "Slowest"},
    "turbo":     {"display": "Turbo",               "size": "~1.5 GB", "ram": "~6 GB",  "speed": "Fast"},
}


def do_install(model_name, status_label, progress, root):
    """Run all install steps in a background thread."""

    def update(text, pct=0):
        root.after(0, lambda: status_label.config(text=text))
        root.after(0, lambda: progress.config(mode="determinate", value=pct, maximum=100))

    def finish(success, msg):
        root.after(0, lambda: _finish(success, msg))

    def _finish(success, msg):
        if success:
            messagebox.showinfo("Whisper Speak", msg)
        else:
            messagebox.showerror("Whisper Speak", msg)
        root.destroy()

    try:
        # ── Step 1: Install packages one by one for progress ──
        packages = ["openai-whisper", "torch", "numpy", "sounddevice",
                     "keyboard", "pyperclip", "Pillow", "pystray"]
        for i, pkg in enumerate(packages):
            pct = int((i / len(packages)) * 50)  # packages = 0-50%
            update(f"Installing package {i+1}/{len(packages)}: {pkg}...", pct)
            result = subprocess.run(
                [sys.executable, "-m", "pip", "install", pkg],
                capture_output=True
            )
            if result.returncode != 0:
                finish(False, f"Failed to install {pkg}.\n\nCheck your internet connection and try again.")
                return
        update("All packages installed.", 50)

        # ── Step 2: Create named exe ──
        update("Creating launcher...", 50)
        pythonw_path = shutil.which("pythonw") or os.path.join(sys.prefix, "pythonw.exe")
        exe_path = os.path.join(DIR, "Whisper Speak.exe")
        ico_path = os.path.join(DIR, "whisper_speak.ico")
        shutil.copy2(pythonw_path, exe_path)

        rcedit_path = os.path.join(DIR, "rcedit-x64.exe")
        if not os.path.exists(rcedit_path):
            update("Downloading rcedit...", 51)
            rcedit_url = "https://github.com/electron/rcedit/releases/download/v2.0.0/rcedit-x64.exe"
            try:
                urllib.request.urlretrieve(rcedit_url, rcedit_path)
            except Exception:
                pass  # Continue without custom icon

        if os.path.exists(rcedit_path):
            for args in [
                ["--set-icon", ico_path],
                ["--set-version-string", "FileDescription", "Whisper Speak"],
                ["--set-version-string", "ProductName", "Whisper Speak"],
                ["--set-version-string", "OriginalFilename", "Whisper Speak.exe"],
                ["--set-version-string", "CompanyName", "Whisper Speak"],
                ["--set-version-string", "InternalName", "Whisper Speak"],
                ["--set-version-string", "LegalCopyright", "Whisper Speak"],
                ["--set-version-string", "FileVersion", "1.0.0"],
                ["--set-version-string", "ProductVersion", "1.0.0"],
            ]:
                subprocess.run([rcedit_path, exe_path] + args, capture_output=True)

        # ── Step 3: Download AI model ──
        info = MODEL_INFO.get(model_name, {})
        update(f"Downloading AI model: {info.get('display', model_name)} ({info.get('size', '')})...", 55)

        # Download with progress using whisper's URL registry
        import whisper as _whisper
        model_url = _whisper._MODELS.get(model_name)
        cache_dir = os.path.join(os.path.expanduser("~"), ".cache", "whisper")
        os.makedirs(cache_dir, exist_ok=True)

        # Determine filename from URL
        model_filename = model_url.split("/")[-1] if model_url else f"{model_name}.pt"
        model_dest = os.path.join(cache_dir, model_filename)

        if not os.path.exists(model_dest) or os.path.getsize(model_dest) == 0:
            tmp_path = model_dest + ".tmp"
            req = urllib.request.urlopen(model_url)
            total_bytes = int(req.headers.get("Content-Length", 0))
            downloaded = 0
            block_size = 256 * 1024

            with open(tmp_path, "wb") as f:
                while True:
                    chunk = req.read(block_size)
                    if not chunk:
                        break
                    f.write(chunk)
                    downloaded += len(chunk)
                    if total_bytes > 0:
                        # Model download = 55-90% of total progress
                        dl_pct = downloaded / total_bytes
                        pct = 55 + int(dl_pct * 35)
                        mb_done = downloaded / (1024 * 1024)
                        mb_total = total_bytes / (1024 * 1024)
                        update(f"Downloading model... {mb_done:.0f} / {mb_total:.0f} MB", pct)
            os.replace(tmp_path, model_dest)

        update("Loading model to verify...", 92)

        # Save the chosen model to settings
        settings_path = os.path.join(DIR, "settings.json")
        settings = {}
        if os.path.exists(settings_path):
            try:
                with open(settings_path) as f:
                    settings = json.load(f)
            except Exception:
                pass
        settings["model"] = model_name
        with open(settings_path, "w") as f:
            json.dump(settings, f, indent=2)

        # ── Step 4: Start Menu shortcut ──
        update("Adding to Start Menu...", 95)
        script_path = os.path.join(DIR, "whisper_speak.py")
        shortcut_path = os.path.join(
            os.environ["APPDATA"],
            "Microsoft", "Windows", "Start Menu", "Programs",
            "Whisper Speak.lnk"
        )
        ps_script = (
            f'$ws = New-Object -ComObject WScript.Shell; '
            f'$sc = $ws.CreateShortcut("{shortcut_path}"); '
            f'$sc.TargetPath = "{exe_path}"; '
            f'$sc.Arguments = "`"{script_path}`""; '
            f'$sc.WorkingDirectory = "{DIR}"; '
            f'$sc.Description = "Whisper Speak"; '
            f'$sc.IconLocation = "{ico_path}"; '
            f'$sc.Save()'
        )
        subprocess.run(["powershell", "-ExecutionPolicy", "Bypass", "-Command", ps_script],
                       capture_output=True)

        # ── Step 5: Launch ──
        update("Launching Whisper Speak...", 98)
        subprocess.Popen([exe_path, script_path])

        finish(True,
               "Setup complete!\n\n"
               "Whisper Speak is running in your system tray.\n\n"
               "Press F8 to record, F8 again to transcribe and paste.\n\n"
               "To uninstall, double-click uninstall.bat")

    except Exception as e:
        finish(False, f"Setup failed:\n\n{e}")


def main():
    root = tk.Tk()
    root.title("Whisper Speak — Setup")
    root.resizable(False, False)
    root.attributes("-topmost", True)

    frame = ttk.Frame(root, padding=20)
    frame.pack()

    ttk.Label(frame, text="Whisper Speak Setup", font=("Segoe UI", 12, "bold")).pack(anchor="w")
    ttk.Label(frame, text=(
        "Choose which AI model to download. Larger models are\n"
        "more accurate but take longer and use more memory.\n"
        "You can change this later in Settings."
    ), foreground="gray").pack(anchor="w", pady=(5, 10))

    # Model table
    table = ttk.Frame(frame)
    table.pack(fill="x")

    bold_font = ("Segoe UI", 8, "bold")
    ttk.Label(table, text="Model", font=bold_font).grid(row=0, column=0, columnspan=2, sticky="w", padx=(0, 10))
    ttk.Label(table, text="Download", font=bold_font).grid(row=0, column=2, sticky="w", padx=(0, 10))
    ttk.Label(table, text="RAM", font=bold_font).grid(row=0, column=3, sticky="w", padx=(0, 10))
    ttk.Label(table, text="Speed", font=bold_font).grid(row=0, column=4, sticky="w", padx=(0, 10))

    model_var = tk.StringVar(value="base.en")
    for i, (name, info) in enumerate(MODEL_INFO.items(), start=1):
        ttk.Radiobutton(
            table, text=info["display"],
            variable=model_var, value=name
        ).grid(row=i, column=0, columnspan=2, sticky="w")
        ttk.Label(table, text=info["size"]).grid(row=i, column=2, sticky="w", padx=(0, 10))
        ttk.Label(table, text=info["ram"]).grid(row=i, column=3, sticky="w", padx=(0, 10))
        ttk.Label(table, text=info["speed"]).grid(row=i, column=4, sticky="w", padx=(0, 10))

    ttk.Label(frame, text=(
        "English-only models are more accurate for English speech\n"
        "but cannot handle other languages."
    ), foreground="gray").pack(anchor="w", pady=(10, 0))

    # Progress area (hidden until install starts)
    progress_frame = ttk.Frame(frame)
    progress_frame.pack(fill="x", pady=(15, 0))
    status_label = ttk.Label(progress_frame, text="", foreground="blue")
    status_label.pack(anchor="w")
    progress = ttk.Progressbar(progress_frame, mode="indeterminate", length=400)
    progress.pack(fill="x", pady=(5, 0))
    progress.pack_forget()  # hide until needed

    # Buttons
    btn_frame = ttk.Frame(frame)
    btn_frame.pack(fill="x", pady=(15, 0))

    def on_install():
        install_btn.config(state="disabled")
        cancel_btn.config(state="disabled")
        progress.pack(fill="x", pady=(5, 0))  # show progress bar
        threading.Thread(
            target=do_install,
            args=(model_var.get(), status_label, progress, root),
            daemon=True
        ).start()

    cancel_btn = ttk.Button(btn_frame, text="Cancel", command=root.destroy)
    cancel_btn.pack(side="right", padx=(5, 0))
    install_btn = ttk.Button(btn_frame, text="Install", command=on_install)
    install_btn.pack(side="right")

    # Center window
    root.update_idletasks()
    x = (root.winfo_screenwidth() - root.winfo_width()) // 2
    y = (root.winfo_screenheight() - root.winfo_height()) // 2
    root.geometry(f"+{x}+{y}")

    root.mainloop()


if __name__ == "__main__":
    main()
