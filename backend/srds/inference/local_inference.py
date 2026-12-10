import json
import os

import httpx


OLLAMA_CHAT = "http://127.0.0.1:11434/api/chat"
DEFAULT_LOCAL_MODEL = "qwen2.5-coder:7b"


class LocalInferenceError(Exception):
    pass


def selected_provider(settings):
    return (os.environ.get("SRDS_AI_PROVIDER") or settings.get("SRDS_AI_PROVIDER") or "hybrid").strip().lower()


def local_model(settings, provider):
    if provider == "hosted":
        return None
    if provider != "ollama":
        raise LocalInferenceError("Set the AI provider to hybrid, hosted, or ollama.")
    model = (os.environ.get("OLLAMA_MODEL") or settings.get("OLLAMA_MODEL") or DEFAULT_LOCAL_MODEL).strip()
    if not model or "cloud" in model.lower():
        raise LocalInferenceError("Select a downloaded local model in the server settings.")
    return model


def complete_local(model, messages, schema, *, temperature, compact=False, on_text=None):
    thinking = {"think": "low"} if model.startswith("gpt-oss") else (
        {"think": False} if model.startswith("qwen3") else {}
    )
    payload = {
            "model": model,
            "messages": messages,
            "format": schema,
            "stream": on_text is not None,
            **thinking,
            "keep_alive": "90s",
            "options": {
                "temperature": temperature,
                "num_ctx": 4096,
                "num_predict": 900 if compact else 1500,
            },
        }
    if on_text is not None:
        partial = ""
        with httpx.stream("POST", OLLAMA_CHAT, json=payload, timeout=httpx.Timeout(180, connect=5),
                          trust_env=False) as response:
            if response.status_code == 404:
                raise LocalInferenceError(f"Local model {model} is missing. Download it and try again.")
            response.raise_for_status()
            for line in response.iter_lines():
                event = json.loads(line)
                if event.get("error"):
                    raise LocalInferenceError("The local model could not complete the response.")
                partial += event.get("message", {}).get("content", "")
                on_text(partial)
        return partial
    response = httpx.post(
        OLLAMA_CHAT,
        json=payload,
        timeout=httpx.Timeout(180, connect=5),
        trust_env=False,
    )
    if response.status_code == 404:
        raise LocalInferenceError(f"Local model {model} is missing. Download it and try again.")
    response.raise_for_status()
    return response.json()["message"]["content"]
