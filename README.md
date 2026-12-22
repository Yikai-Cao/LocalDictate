# HandsFree Scribe

[Download HandsFree Scribe 1.1.0 for Mac](https://github.com/Yikai-Cao/LocalDictate/releases/download/v1.1.0/HandsFree-Scribe-1.1.0-arm64.dmg) · [Release notes and checksums](https://github.com/Yikai-Cao/LocalDictate/releases/latest)

Open the DMG and drag HandsFree Scribe to Applications. Requires Apple silicon and macOS 15 or later.

On-device dictation for Apple silicon Macs. Hold the shortcut to speak, then release to paste. Tap once to start hands-free recording and once more to stop. The waveform turns green when the meter detects speech. Voice detection changes the display only.

## Start dictating

Open **HandsFree Scribe** in Applications or double-click **HandsFree Scribe.command** for a source installation. Run one copy at a time. Allow Microphone, Input Monitoring and Accessibility for the app or Terminal. Click **Scribe → Settings** to change the shortcut, transcript style and paste behavior. Right Option is the default. Command + T overrides New Tab while the app is running.

The current source version releases the speech model after 10 minutes without recording or transcribing. Start speaking as soon as recording begins. The model reloads in the background. If you finish speaking before it loads, Scribe keeps the audio in memory until it can transcribe it.

The packaged app runs on macOS 15 or later. Choose an existing Qwen3-ASR model folder or download the 2.17 GB [Chinese and English model](https://huggingface.co/Maxkuo/Qwen3-ASR-1.7B-zh-TW-mlx-q8) from Hugging Face. Downloads resume after interruptions and are verified against SHA-256 checksums. The app uses simplified Chinese for this model. Settings and vocabulary remain in the existing LocalDictate data folder to preserve upgrades.

## Transcript styles

| Style | Result |
| --- | --- |
| Structured | Removes common hesitations and repeated starts. Formats explicitly ordered points and spoken paragraph breaks. |
| Clean | Removes common hesitations and repeated starts while keeping prose. |
| Verbatim | Keeps the words recognized by the speech model, including its punctuation and character conversion. |

Say “Um, two steps. First, check the file. Second, send it.” Structured produces

> Two steps:
> 1. check the file
> 2. send it

These local rules can miss a filler or remove an intended word. They do not summarize speech or generate new content. Use **Copy Original Transcript** to recover the unedited wording. **Copy Last Transcript** retrieves the formatted version. **Clear Last Transcript** clears both in-memory copies. It does not clear the system clipboard. Audio is not saved during normal dictation. Add names and technical terms under **Edit Vocabulary**, one per line.

## Paste and remote control

Scribe copies every successful result to the system clipboard. If focus changes, click the desired field and paste manually. Clipboard managers, Universal Clipboard and remote software can sync text to other devices.

UU Remote uses automatic paste by default. Change the remote shortcut, delay or paste mode in Settings. The app cannot verify delivery. If the text did not arrive, check the remote field before clicking **Resend**. Each click refreshes the clipboard and schedules a single paste. Use `copy` for clipboard-only mode.

## Install from source

Install [uv](https://docs.astral.sh/uv/getting-started/installation/) and run these commands from the checkout.

```bash
bash setup.sh --mixed
bash start.sh --model mixed
```

You can also use `bash setup.sh --model-dir "/path/to/Qwen3-ASR"`, `--small` or `--large`. Choose the model in Settings and restart when changing models. The source and packaged apps keep separate preferences.

## Test and build

After setup, run `.venv/bin/python -m unittest test_local test_download test_transcript`. Tests mock keyboard output and clipboard access. A physical microphone, keyboard and remote session are still needed to verify the full experience.

Build the standalone app with Xcode Command Line Tools and uv. It uses an ad hoc signature and is not notarized by Apple. Review [Apple’s download guidance](https://support.apple.com/102445) before installing software.

```bash
export UV_PYTHON_INSTALL_DIR="$PWD/.build/python"
uv venv --managed-python --python 3.13.18 .build/portable
uv pip install --python .build/portable/bin/python --no-deps -r packaging/requirements.txt -r packaging/mlx-pins.txt
bash packaging/build.sh
bash packaging/dmg.sh
```

The build includes third-party notices. Run the packaged speech check with a bilingual model and 16 kHz mono PCM WAV.

```bash
"dist/HandsFree Scribe.app/Contents/MacOS/HandsFree Scribe" --self-test "/path/to/model" "/path/to/sample.wav"
```
