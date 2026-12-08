import base64
import json
import os
import pathlib
import re
import shutil
import subprocess
import time

import requests

ROOT = pathlib.Path(__file__).resolve().parents[1]
OUT = ROOT / "output"
PUBLIC = ROOT / "remotion" / "public"
API = "https://generativelanguage.googleapis.com/v1beta/models"
MODEL = (os.environ.get("GEMINI_TTS_MODEL") or "gemini-2.5-flash-preview-tts").strip()
VOICE = (os.environ.get("GEMINI_TTS_VOICE") or "Kore").strip()
KEY = os.environ.get("GEMINI_API_KEY", "").strip()
STYLE = (
    "Read this UK news briefing in a warm, confident British English news anchor voice. "
    "Natural pacing, clear articulation, measured energy, no dramatic pauses."
)


def ffmpeg_convert(source, target):
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-loglevel",
            "error",
            "-i",
            str(source),
            "-c:a",
            "libmp3lame",
            "-b:a",
            "192k",
            str(target),
        ],
        check=True,
    )


def write_audio(inline, target):
    mime = inline.get("mimeType", "")
    raw = base64.b64decode(inline["data"])
    if "wav" in mime:
        suffix = ".wav"
    elif "mpeg" in mime or "mp3" in mime:
        suffix = ".mp3"
    elif "ogg" in mime or "opus" in mime:
        suffix = ".ogg"
    else:
        suffix = ".pcm"

    temp = target.with_suffix(suffix)
    temp.write_bytes(raw)
    if suffix == ".mp3":
        temp.replace(target)
        return

    args = ["ffmpeg", "-y", "-loglevel", "error"]
    if suffix == ".pcm":
        rate = re.search(r"rate=(\d+)", mime)
        args += ["-f", "s16le", "-ar", rate.group(1) if rate else "24000", "-ac", "1"]
    args += ["-i", str(temp), "-c:a", "libmp3lame", "-b:a", "192k", str(target)]
    subprocess.run(args, check=True)
    temp.unlink(missing_ok=True)


def gemini_tts(text, target):
    if not KEY:
        raise RuntimeError("GEMINI_API_KEY is not set")
    url = f"{API}/{MODEL}:generateContent?key={KEY}"
    payload = {
        "contents": [{"parts": [{"text": f"{STYLE}\n\n{text}"}]}],
        "generationConfig": {
            "responseModalities": ["AUDIO"],
            "speechConfig": {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": VOICE}}},
        },
    }
    last_error = None
    for attempt in range(3):
        response = requests.post(url, json=payload, timeout=180)
        if response.status_code in (429, 500, 502, 503, 504):
            last_error = f"HTTP {response.status_code}"
            time.sleep(2**attempt)
            continue
        if response.status_code != 200:
            raise RuntimeError(f"Gemini TTS HTTP {response.status_code}: {response.text[:300]}")
        data = response.json()
        parts = (data.get("candidates") or [{}])[0].get("content", {}).get("parts", [])
        inline = next((part["inlineData"] for part in parts if part.get("inlineData")), None)
        if not inline:
            raise RuntimeError(f"Gemini TTS returned no audio: {str(data)[:300]}")
        write_audio(inline, target)
        return
    raise RuntimeError(f"Gemini TTS failed after retries: {last_error}")


def espeak_tts(text_path, target):
    if not shutil.which("espeak-ng"):
        raise RuntimeError("espeak-ng is not installed")
    source = target.with_suffix(".wav")
    subprocess.run(
        ["espeak-ng", "-v", "en-gb", "-s", "148", "-f", str(text_path), "-w", str(source)],
        check=True,
    )
    ffmpeg_convert(source, target)
    source.unlink(missing_ok=True)


def main():
    PUBLIC.mkdir(parents=True, exist_ok=True)
    results = {}
    for fmt in ("landscape", "vertical"):
        text_path = OUT / f"narration-{fmt}.txt"
        target = PUBLIC / f"narration-{fmt}.mp3"
        if not text_path.exists():
            raise SystemExit(f"Missing {text_path}")
        text = text_path.read_text(encoding="utf-8").strip()
        if not text:
            raise SystemExit(f"{text_path} is empty")

        engine = "gemini"
        try:
            gemini_tts(text, target)
        except Exception as ex:
            print(f"Gemini TTS unavailable for {fmt}: {ex}")
            engine = "espeak-ng"
            espeak_tts(text_path, target)

        results[fmt] = {"engine": engine, "path": str(target.relative_to(ROOT))}
        print(f"{fmt}: {engine} -> {target}")

    print(json.dumps({"voice": VOICE, "model": MODEL, "results": results}))


if __name__ == "__main__":
    main()
