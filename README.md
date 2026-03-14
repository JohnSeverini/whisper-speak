# Whisper Speak

Voice-to-text dictation using [OpenAI's Whisper](https://github.com/openai/whisper) that runs locally on your computer.

I was annoyed that there wasn't a simple and straightforward speech-to-text wrapper for Whisper, so I tried to keep this as lean as possible. Includes a small GUI for changing settings.

## Setup

1. Download and unzip
2. Double-click **install.bat**
3. Click **Yes** if Windows asks for permission
4. Choose an initial Whisper model to download and install
5. Wait for it to finish (may take a few minutes the first time, as it installs Python packages and downloads ~2 GB)

Whisper Speak should launch automatically when setup finishes. You can find it in the Start Menu by searching "Whisper Speak."

## Basic Usage

- Press **F8:** start recording
- Press **F8** again: stop recording, transcribe, and auto-paste text at your cursor

## Settings

Right-click the tray icon and select **Settings** to customize. Settings are organized into three tabs:

### General

![General settings](screenshots/General.png)

- **Whisper model:** choose from Tiny, Base, Small, Medium, Large, or Turbo. English-only variants are available for Tiny through Medium and are more accurate for English speech. Models can be downloaded and deleted individually from the settings menu
- **Recording key:** change from F8 to any key you prefer
- **Recording mode:** push-to-talk (press to start/stop) or hold-to-talk (hold key to record, release to stop)
- **Language:** choose a specific language or Auto-detect (28 languages supported)
- **Translate to English:** transcribes foreign speech into English
- **Auto-paste:** when enabled (default), transcribed text is typed at your cursor. When disabled, text is only copied to clipboard

### Appearance

![Appearance settings](screenshots/Appearance.png)

- **Indicator Dot Position:** position the dot in any corner or drag to a custom location
- **Indicator Dot Size:** scale the dot up or down in size
- **Colors:** click to set the colors for the indicator dot and tray icons. Both update to match your chosen colors

### Audio

![Audio settings](screenshots/Audio.png)

- **Microphone:** select which input device to use (defaults to your system default)
- **Pre-recording buffer:** captures audio from before you pressed the key (your microphone passively listens in a rolling buffer)
- **Post-recording buffer:** continues recording for a short time after you press stop, to avoid clipping
- **Sound feedback:** optional beep when recording starts and stops

All settings are saved automatically and persist between sessions. Changes preview live before saving, and revert if you cancel.

## Indicators

**System tray icon:** a small "W" circle near your clock. Right-click for options and a quick summary of your current settings.

**Screen dot:** a small colored dot on your screen:

| Color  | Meaning       |
| ------ | ------------- |
| Gray   | Ready         |
| Yellow | Loading model |
| Red    | Recording     |
| Blue   | Transcribing  |

Toggle the dot from the tray icon's right-click menu.

## Uninstall

Double-click **uninstall.bat**. It removes the Start Menu shortcut and launcher executable, then optionally asks if you'd like to also delete cached AI models and Python packages (in case other programs use them).

Whisper models are stored in `%USERPROFILE%\.cache\whisper\` (typically `C:\Users\<you>\.cache\whisper\`). You can also delete individual models from the Settings menu.

After uninstalling, you can delete the folder.

## Troubleshooting

- **Setup fails at download:** check your internet. PyTorch is ~2 GB and needs a stable connection.
- **F8 doesn't respond:** the model is still loading (dot/icon will be yellow). Wait 15–30 seconds on first launch.
- **No audio:** make sure your microphone is selected correctly in Settings, or check Windows Sound Settings.

## Requirements

- Windows 10 or 11
- A microphone
- ~3 GB disk space (Python packages + Whisper model, varies by model choice)

## License

[MIT](LICENSE)
