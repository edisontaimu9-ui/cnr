"""Cohere embeddings and reranking, and Groq text."""

import http.client
import json
import urllib.error
import urllib.request

from cnr_api.core.config import settings

EMBED_MODEL = "embed-multilingual-v3.0"
RERANK_MODEL = "rerank-multilingual-v3.0"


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


def chat(messages, model=None, temperature=0.2, max_tokens=300):
    """(text, why the model stopped)."""
    data = post("https://api.groq.com/openai/v1/chat/completions", settings.groq_api_key, {
        "model": model or settings.groq_text_model or "openai/gpt-oss-120b",
        "temperature": temperature, "max_completion_tokens": max_tokens, "messages": messages})
    try:
        choice = data["choices"][0]
        return choice["message"]["content"] or "", choice.get("finish_reason")
    except (KeyError, IndexError, TypeError, AttributeError):
        return "", None


def complete(prompt):
    return chat([{"role": "user", "content": prompt}])[0].strip()


def rerank(query, documents, count):
    """[(index, score)], best first."""
    data = post("https://api.cohere.com/v1/rerank", settings.cohere_api_key, {
        "model": RERANK_MODEL, "query": query, "documents": documents, "top_n": count})
    try:
        return [(r["index"], r["relevance_score"]) for r in data["results"]]
    except (KeyError, TypeError) as error:
        raise Failed(f"Cohere rerank failed: {error}") from None
