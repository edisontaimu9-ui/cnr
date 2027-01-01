"""Cohere embeddings and Groq text completion."""

import http.client
import json
import urllib.error
import urllib.request

from cnr_api.core.config import settings

EMBED_MODEL = "embed-multilingual-v3.0"


class Failed(RuntimeError):
    pass


def post(url, key, body):
    request = urllib.request.Request(url, json.dumps(body).encode(), {
        "Authorization": f"Bearer {key}", "Content-Type": "application/json",
        "User-Agent": "chakudya-api"})
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            return json.loads(response.read())
    except urllib.error.HTTPError as error:
        try:
            detail = json.loads(error.read())
            message = detail.get("message") or detail["error"]["message"]
        except (ValueError, KeyError, TypeError, AttributeError, OSError):
            message = error.code
        raise Failed(str(message)) from None
    except (OSError, ValueError, http.client.HTTPException):
        raise Failed("the service could not be reached") from None


def embed(text, input_type="search_query"):
    try:
        data = post("https://api.cohere.com/v1/embed", settings.cohere_api_key,
                    {"texts": [text], "model": EMBED_MODEL, "input_type": input_type})
        return data["embeddings"][0]
    except (Failed, KeyError, IndexError, TypeError) as error:
        raise Failed(f"Cohere embed failed: {error}") from None


def complete(prompt):
    data = post("https://api.groq.com/openai/v1/chat/completions", settings.groq_api_key, {
        "model": settings.groq_text_model or "openai/gpt-oss-120b", "temperature": 0.2,
        "max_completion_tokens": 300, "messages": [{"role": "user", "content": prompt}]})
    try:
        return (data["choices"][0]["message"]["content"] or "").strip()
    except (KeyError, IndexError, TypeError, AttributeError):
        return ""
