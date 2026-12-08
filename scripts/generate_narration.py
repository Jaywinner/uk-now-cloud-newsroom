import base64
import json
import os
import pathlib
import re
import shutil
import subprocess
import tempfile
import time

import requests

ROOT = pathlib.Path(__file__).resolve().parents[1]
OUT = ROOT / "output"
PUBLIC = ROOT / "remotion" / "public"
API = "https://generativelanguage.googleapis.com/v1beta/models"
MODEL = (os.environ.get("GEMINI_TTS_MODEL") or "gemini-2.5-flash-preview-tts").strip()
TTS_MODELS = []
for _name in (MODEL, "gemini-2.5-flash-preview-tts", "gemini-2.5-pro-preview-tts"):
    if _name and _name not in TTS_MODELS:
        TTS_MODELS.append(_name)
VOICE = (os.environ.get("GEMINI_TTS_VOICE") or "Kore").strip()
try:
    CHUNK_CHARS = max(400, int(os.environ.get("GEMINI_TTS_CHUNK_CHARS", "1600")))
except ValueError:
    CHUNK_CHARS = 1600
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


def gemini_tts(text, target, model=None):
    model = model or MODEL
    if not KEY:
        raise RuntimeError("GEMINI_API_KEY is not set")
    url = f"{API}/{model}:generateContent?key={KEY}"
    payload = {
        "contents": [{"parts": [{"text": f"{STYLE}\n\n{text}"}]}],
        "generationConfig": {
            "responseModalities": ["AUDIO"],
            "speechConfig": {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": VOICE}}},
        },
    }
    last_error = None
    for attempt in range(3):
        try:
            response = requests.post(url, json=payload, timeout=600)
        except requests.RequestException as ex:
            last_error = f"{model}: {ex}"
            time.sleep(2**attempt)
            continue
        if response.status_code in (429, 500, 502, 503, 504):
            last_error = f"{model}: HTTP {response.status_code}"
            time.sleep(2**attempt)
            continue
        if response.status_code != 200:
            raise RuntimeError(
                f"Gemini TTS {model} HTTP {response.status_code}: {response.text[:300]}"
            )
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


def split_text(text, limit=None):
    limit = limit or CHUNK_CHARS
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
    chunks = []
    current = ""
    for paragraph in paragraphs:
        if len(paragraph) > limit:
            pieces = [s.strip() for s in re.split(r"(?<=[.!?])\s+", paragraph) if s.strip()]
        else:
            pieces = [paragraph]
        for piece in pieces:
            if len(piece) > limit:
                words = piece.split()
                parts = []
                line = ""
                for word in words:
                    candidate = f"{line} {word}".strip()
                    if len(candidate) > limit and line:
                        parts.append(line)
                        line = word
                    else:
                        line = candidate
                if line:
                    parts.append(line)
            else:
                parts = [piece]
            for part in parts:
                candidate = f"{current}\n\n{part}".strip() if current else part
                if len(candidate) <= limit:
                    current = candidate
                else:
                    if current:
                        chunks.append(current)
                    current = part
    if current:
        chunks.append(current)
    return chunks or [text.strip()]


def concat_audio(files, target):
    list_path = target.with_name(target.stem + "-concat.txt")
    list_path.write_text(
        "\n".join(f"file '{path.resolve()}'" for path in files), encoding="utf-8"
    )
    try:
        subprocess.run(
            [
                "ffmpeg",
                "-y",
                "-loglevel",
                "error",
                "-f",
                "concat",
                "-safe",
                "0",
                "-i",
                str(list_path),
                "-c:a",
                "libmp3lame",
                "-b:a",
                "192k",
                str(target),
            ],
            check=True,
        )
    finally:
        list_path.unlink(missing_ok=True)


def gemini_tts_chunked(text, target, model=None):
    chunks = split_text(text)
    if len(chunks) <= 1:
        gemini_tts(text, target, model)
        return 1
    with tempfile.TemporaryDirectory() as tmp:
        files = []
        for index, chunk in enumerate(chunks):
            part = pathlib.Path(tmp) / f"chunk-{index:03d}.mp3"
            gemini_tts(chunk, part, model)
            files.append(part)
        concat_audio(files, target)
    return len(chunks)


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

        engine = "espeak-ng"
        used_model = ""
        chunks = 0
        if not KEY:
            print(f"Gemini TTS unavailable for {fmt}: GEMINI_API_KEY is not set")
        else:
            for model in TTS_MODELS:
                try:
                    chunks = gemini_tts_chunked(text, target, model)
                    engine = "gemini"
                    used_model = model
                    break
                except Exception as ex:
                    print(f"Gemini TTS unavailable for {fmt} with {model}: {ex}")
        if engine != "gemini":
            chunks = 0
            espeak_tts(text_path, target)

        results[fmt] = {
            "engine": engine,
            "model": used_model,
            "chunks": chunks,
            "path": str(target.relative_to(ROOT)),
        }
        label = f"{engine}/{used_model}" if used_model else engine
        print(f"{fmt}: {label} ({chunks} chunks) -> {target}")

    print(json.dumps({"voice": VOICE, "models": TTS_MODELS, "results": results}))


if __name__ == "__main__":
    main()
