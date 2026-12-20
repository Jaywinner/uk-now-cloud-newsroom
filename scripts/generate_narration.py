import asyncio
import base64
import json
import os
import pathlib
import re
import subprocess
import tempfile
import time

import requests

ROOT = pathlib.Path(__file__).resolve().parents[1]
OUT = ROOT / "output"
PUBLIC = ROOT / "remotion" / "public"
API = "https://generativelanguage.googleapis.com/v1beta/models"
DEFAULT_MODEL = "gemini-2.5-flash-preview-tts"
FALLBACK_MODEL = "gemini-2.5-pro-preview-tts"
MODEL = (os.environ.get("GEMINI_TTS_MODEL") or DEFAULT_MODEL).strip()
TTS_MODELS = []
for _name in (MODEL, DEFAULT_MODEL, FALLBACK_MODEL):
    if _name and _name not in TTS_MODELS:
        TTS_MODELS.append(_name)
VOICE = (os.environ.get("GEMINI_TTS_VOICE") or "Sulafat").strip()
EDGE_VOICE = (os.environ.get("EDGE_TTS_VOICE") or "en-GB-SoniaNeural").strip()
EDGE_TTS_RATE = (os.environ.get("EDGE_TTS_RATE") or "+0%").strip()
EDGE_TTS_PITCH = (os.environ.get("EDGE_TTS_PITCH") or "+0Hz").strip()
EDGE_VOICES = []
for _name in (EDGE_VOICE, "en-GB-RyanNeural", "en-GB-ThomasNeural"):
    if _name and _name not in EDGE_VOICES:
        EDGE_VOICES.append(_name)
try:
    CHUNK_CHARS = max(400, int(os.environ.get("GEMINI_TTS_CHUNK_CHARS", "4000")))
except ValueError:
    CHUNK_CHARS = 4000
try:
    TARGET_WPM = max(100, min(200, int(os.environ.get("NARRATION_TARGET_WPM", "145"))))
except ValueError:
    TARGET_WPM = 145
TEMPO_MIN = 0.97
TEMPO_MAX = 1.03
SEGMENT_OFFSETS = {"intro": -3, "story": 3, "outro": -4}
try:
    GEMINI_TTS_DELAY = max(0.0, float(os.environ.get("GEMINI_TTS_DELAY", "3.0")))
except ValueError:
    GEMINI_TTS_DELAY = 3.0
_last_gemini_call = 0.0
KEY = os.environ.get("GEMINI_API_KEY", "").strip()
STYLE = (
    "You are a calm, reassuring British news anchor reading a daily bulletin. "
    f"Speak in warm, natural British English at a normal newsreader pace of about {TARGET_WPM} "
    "words per minute. Vary the tempo naturally: a little slower and warmer for the opening and "
    "close, with slightly more momentum through the stories. Keep your volume steady and leave a "
    "short, natural pause after every sentence and a slightly longer pause between paragraphs. "
    "Never rush, shout, sound urgent, or rise into a sing-song or questioning melody at the end "
    "of sentences. Avoid sharp consonants, dramatic emphasis and robotic over-enunciation. Sound "
    "like an experienced human newsreader talking to one person. Read the script exactly as "
    "written without adding or omitting words."
)


def ffmpeg_mp3(source, target, input_args=()):
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-loglevel",
            "error",
            *input_args,
            "-i",
            str(source),
            "-ar",
            "48000",
            "-ac",
            "1",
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

    temp = target.with_name(f"{target.stem}-raw{suffix}")
    temp.write_bytes(raw)
    try:
        args = []
        if suffix == ".pcm":
            rate = re.search(r"rate=(\d+)", mime)
            args = ["-f", "s16le", "-ar", rate.group(1) if rate else "24000", "-ac", "1"]
        ffmpeg_mp3(temp, target, args)
    finally:
        temp.unlink(missing_ok=True)


def audio_duration(path):
    result = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "default=nw=1:nk=1",
            str(path),
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    return float(result.stdout.strip() or 0)


def word_count(text):
    return len(re.findall(r"[A-Za-z0-9]+(?:['’-][A-Za-z0-9]+)*", text))


def segment_wpm(kind):
    return max(100, min(200, TARGET_WPM + SEGMENT_OFFSETS.get(kind, 0)))


def pace_tempo(words, seconds, target_wpm=None):
    """Return atempo needed to bring a chunk to its target pace."""
    if words < 8 or seconds <= 0:
        return 1.0
    target = target_wpm or TARGET_WPM
    wpm = words / seconds * 60
    tempo = target / wpm
    return max(TEMPO_MIN, min(TEMPO_MAX, tempo))


def normalize_pace(path, text, target_wpm=None):
    if not path.exists():
        return
    try:
        duration = audio_duration(path)
    except Exception as ex:
        print(f"Could not measure {path}: {ex}")
        return
    target = target_wpm or TARGET_WPM
    tempo = pace_tempo(word_count(text), duration, target)
    if abs(tempo - 1.0) < 0.03:
        return
    temp = path.with_name(f"{path.stem}-tempo{path.suffix}")
    try:
        subprocess.run(
            [
                "ffmpeg",
                "-y",
                "-loglevel",
                "error",
                "-i",
                str(path),
                "-filter:a",
                f"atempo={tempo:.4f}",
                "-ar",
                "48000",
                "-ac",
                "1",
                "-c:a",
                "libmp3lame",
                "-b:a",
                "192k",
                str(temp),
            ],
            check=True,
        )
        temp.replace(path)
        print(f"Pace normalized to {target} wpm (atempo={tempo:.3f})")
    except Exception as ex:
        print(f"Pace normalization failed for {path}: {ex}")
        temp.unlink(missing_ok=True)


def gemini_tts(text, target, model=None):
    global _last_gemini_call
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
        wait = GEMINI_TTS_DELAY - (time.monotonic() - _last_gemini_call)
        if wait > 0:
            time.sleep(wait)
        _last_gemini_call = time.monotonic()
        try:
            response = requests.post(url, json=payload, timeout=600)
        except requests.RequestException as ex:
            last_error = f"{model}: {ex}"
            time.sleep(2**attempt)
            continue
        if response.status_code in (429, 500, 502, 503, 504):
            last_error = f"{model}: HTTP {response.status_code}"
            retry_after = response.headers.get("retry-after", "")
            try:
                delay = float(retry_after)
            except ValueError:
                delay = 10 * (attempt + 1)
            time.sleep(min(max(delay, 5), 60))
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


def edge_tts_chunk(text, target, voice=None):
    try:
        import edge_tts
    except ImportError as ex:
        raise RuntimeError(
            "edge-tts is not installed; run pip install -r pipeline/requirements.txt"
        ) from ex

    raw = target.with_name(f"{target.stem}-edge.mp3")

    async def run():
        communicate = edge_tts.Communicate(
            text,
            voice or EDGE_VOICE,
            rate=EDGE_TTS_RATE,
            volume="+0%",
            pitch=EDGE_TTS_PITCH,
        )
        await communicate.save(str(raw))

    try:
        asyncio.run(run())
        ffmpeg_mp3(raw, target)
    finally:
        raw.unlink(missing_ok=True)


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
    files = [pathlib.Path(path) for path in files]
    if not files:
        raise RuntimeError("No audio chunks to concatenate")
    if len(files) == 1:
        ffmpeg_mp3(files[0], target)
        return

    args = ["ffmpeg", "-y", "-loglevel", "error"]
    for path in files:
        args += ["-i", str(path)]
    filters = [
        f"[{index}:a]aresample=48000,aformat=sample_fmts=fltp:channel_layouts=mono,"
        f"asetpts=N/SR/TB[a{index}]"
        for index in range(len(files))
    ]
    filters.append(
        "".join(f"[a{index}]" for index in range(len(files)))
        + f"concat=n={len(files)}:v=0:a=1[out]"
    )
    args += [
        "-filter_complex",
        ";".join(filters),
        "-map",
        "[out]",
        "-ar",
        "48000",
        "-ac",
        "1",
        "-c:a",
        "libmp3lame",
        "-b:a",
        "192k",
        str(target),
    ]
    subprocess.run(args, check=True)


def narration_providers():
    if KEY:
        for model in TTS_MODELS:
            yield ("gemini", model)
    for voice in EDGE_VOICES:
        yield ("edge", voice)


def synthesize_with_provider(text, target, provider):
    kind, name = provider
    if kind == "gemini":
        gemini_tts(text, target, name)
    elif kind == "edge":
        edge_tts_chunk(text, target, name)
    else:
        raise RuntimeError(f"Unknown narration provider: {provider}")
    return f"{kind}/{name}"


def synthesize_chunk(text, target, provider=None):
    if provider:
        return synthesize_with_provider(text, target, provider)

    errors = []
    for candidate in narration_providers():
        try:
            return synthesize_with_provider(text, target, candidate)
        except Exception as ex:
            errors.append(f"{candidate}: {ex}")
            print(f"Narration provider unavailable: {candidate}: {ex}")
    raise RuntimeError("All narration providers failed: " + "; ".join(errors))


def render_segment(text, target, provider=None, target_wpm=None):
    chunks = split_text(text)
    if len(chunks) == 1:
        engine = synthesize_chunk(text, target, provider)
        if not engine.startswith("edge/"):
            normalize_pace(target, text, target_wpm)
        return 1, [engine]

    with tempfile.TemporaryDirectory() as tmp:
        files = []
        engines = []
        for index, chunk in enumerate(chunks):
            part = pathlib.Path(tmp) / f"chunk-{index:03d}.mp3"
            engines.append(synthesize_chunk(chunk, part, provider))
            files.append(part)
        concat_audio(files, target)
    if not engines or not engines[0].startswith("edge/"):
        normalize_pace(target, text, target_wpm)
    return len(chunks), engines


def gemini_tts_chunked(text, target, model=None):
    """Compatibility wrapper used by tests and older callers."""
    chunks = split_text(text)
    if len(chunks) <= 1:
        gemini_tts(text, target, model)
        normalize_pace(target, text)
        return 1
    with tempfile.TemporaryDirectory() as tmp:
        files = []
        for index, chunk in enumerate(chunks):
            part = pathlib.Path(tmp) / f"chunk-{index:03d}.mp3"
            gemini_tts(chunk, part, model)
            normalize_pace(part, chunk)
            files.append(part)
        concat_audio(files, target)
    return len(chunks)


def load_segments(fmt, fallback_text):
    path = OUT / f"narration-segments-{fmt}.json"
    if path.exists():
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            data = None
        if isinstance(data, dict):
            data = data.get("segments")
        if isinstance(data, list):
            segments = []
            for item in data:
                text = str(item.get("text", "")).strip() if isinstance(item, dict) else ""
                if text:
                    segments.append(
                        {
                            "kind": str(item.get("kind", "story")),
                            "index": item.get("index"),
                            "text": text,
                        }
                    )
            if segments:
                return segments
    return [{"kind": "full", "text": fallback_text}]


def main():
    PUBLIC.mkdir(parents=True, exist_ok=True)
    results = {}
    providers = list(narration_providers())
    if not providers:
        raise SystemExit("No narration providers are configured")
    failed_providers = set()
    for fmt in ("vertical", "landscape"):
        text_path = OUT / f"narration-{fmt}.txt"
        target = PUBLIC / f"narration-{fmt}.mp3"
        if not text_path.exists():
            raise SystemExit(f"Missing {text_path}")
        text = text_path.read_text(encoding="utf-8").strip()
        if not text:
            raise SystemExit(f"{text_path} is empty")

        segments = load_segments(fmt, text)
        errors = []
        for provider in providers:
            if provider in failed_providers:
                continue
            target.unlink(missing_ok=True)
            try:
                with tempfile.TemporaryDirectory() as tmp:
                    files = []
                    timings = []
                    chunks = 0
                    engines = []
                    for index, segment in enumerate(segments):
                        part = pathlib.Path(tmp) / f"segment-{index:03d}.mp3"
                        count, used = render_segment(
                            segment["text"],
                            part,
                            provider,
                            target_wpm=segment_wpm(segment["kind"]),
                        )
                        duration = audio_duration(part)
                        files.append(part)
                        chunks += count
                        engines.extend(used)
                        timings.append(
                            {
                                "kind": segment["kind"],
                                "index": segment["index"],
                                "text": segment["text"],
                                "duration": round(duration, 3),
                                "words": word_count(segment["text"]),
                                "target_wpm": segment_wpm(segment["kind"]),
                            }
                        )
                    concat_audio(files, target)
                total = audio_duration(target)
                drift = total - sum(item["duration"] for item in timings)
                if drift > 0:
                    timings[-1]["duration"] = round(timings[-1]["duration"] + drift, 3)
                timings_path = PUBLIC / f"narration-timings-{fmt}.json"
                timings_path.write_text(
                    json.dumps(
                        {
                            "format": fmt,
                            "target_wpm": TARGET_WPM,
                            "total": round(total, 3),
                            "segments": timings,
                        },
                        indent=2,
                    ),
                    encoding="utf-8",
                )
            except Exception as ex:
                errors.append(f"{provider}: {ex}")
                print(f"Narration provider {provider} failed for {fmt}: {ex}")
                failed_providers.add(provider)
                target.unlink(missing_ok=True)
                continue

            results[fmt] = {
                "engines": sorted(set(engines)),
                "chunks": chunks,
                "segments": len(segments),
                "path": str(target.relative_to(ROOT)),
                "timings": str(timings_path.relative_to(ROOT)),
            }
            print(f"{fmt}: {results[fmt]['engines']} ({chunks} chunks) -> {target}")
            break
        else:
            raise SystemExit(f"Narration failed for {fmt}: " + "; ".join(errors))

    print(
        json.dumps(
            {
                "voice": VOICE,
                "models": TTS_MODELS,
                "edge_voice": EDGE_VOICE,
                "target_wpm": TARGET_WPM,
                "results": results,
            }
        )
    )


if __name__ == "__main__":
    main()
