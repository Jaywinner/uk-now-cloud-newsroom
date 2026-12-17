"""Small dependency-free Gemini JSON client for editorial analysis."""

import json
import os
import re
import urllib.error
import urllib.parse
import urllib.request

API = "https://generativelanguage.googleapis.com/v1beta/models"
DEFAULT_MODELS = [
    "gemini-2.5-flash",
    "gemini-flash-latest",
    "gemini-2.0-flash",
    "gemini-1.5-flash",
]


def env(name, default=""):
    return (os.environ.get(name) or default).strip()


def extract_json(text):
    value = str(text or "").strip()
    value = re.sub(r"^```(?:json)?\s*", "", value, flags=re.I)
    value = re.sub(r"\s*```$", "", value)
    try:
        parsed = json.loads(value)
        return parsed if isinstance(parsed, dict) else None
    except json.JSONDecodeError:
        pass
    start = value.find("{")
    end = value.rfind("}")
    if start == -1 or end <= start:
        return None
    try:
        parsed = json.loads(value[start : end + 1])
    except json.JSONDecodeError:
        return None
    return parsed if isinstance(parsed, dict) else None


def model_names():
    names = [env("GEMINI_MODEL")] + DEFAULT_MODELS
    seen = []
    for name in names:
        if name and name not in seen:
            seen.append(name)
    return seen


def generate_json(prompt, model=None, timeout=60):
    key = env("GEMINI_API_KEY")
    if not key:
        return None
    for name in ([model] if model else []) + model_names():
        url = f"{API}/{name}:generateContent?key={urllib.parse.quote(key)}"
        payload = {
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {
                "temperature": 0.35,
                "responseMimeType": "application/json",
            },
        }
        request = urllib.request.Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                body = json.loads(response.read().decode("utf-8"))
        except (urllib.error.URLError, TimeoutError, ValueError) as ex:
            print(f"::warning::Gemini {name} unavailable: {ex}")
            continue
        candidates = body.get("candidates") or []
        parts = ((candidates[0] or {}).get("content") or {}).get("parts") or []
        text = "".join(str(part.get("text") or "") for part in parts)
        parsed = extract_json(text)
        if parsed:
            return parsed
    return None
