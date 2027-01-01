"""Cohere embeddings and reranking, and Groq text."""

import http.client
import json
import re
import urllib.error
import urllib.request

from cnr_api.core import trouble
from cnr_api.core.config import settings

EMBED_MODEL = "embed-multilingual-v3.0"
RERANK_MODEL = "rerank-multilingual-v3.0"


class Failed(RuntimeError):
    def __init__(self, message, passing=False):
        super().__init__(message)
        self.passing = passing  # worth trying again shortly


def post(url, key, body, timeout=30):
    request = urllib.request.Request(url, json.dumps(body).encode(), {
        "Authorization": f"Bearer {key}", "Content-Type": "application/json",
        "User-Agent": "chakudya-api"})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return json.loads(response.read())
    except urllib.error.HTTPError as error:
        try:
            detail = json.loads(error.read())
            message = detail.get("message") or detail["error"]["message"]
        except (ValueError, KeyError, TypeError, AttributeError, OSError):
            message = error.code
        trouble.upstream_failed(url, f"HTTP {error.code}")
        raise Failed(str(message), error.code == 429 or error.code >= 500) from None
    except (OSError, ValueError, http.client.HTTPException):
        trouble.upstream_failed(url, "network error or timeout")
        raise Failed("the service could not be reached", True) from None


def embed_many(texts, input_type="search_document"):
    try:
        found = post("https://api.cohere.com/v1/embed", settings.cohere_api_key,
                     {"texts": texts, "model": EMBED_MODEL, "input_type": input_type})[
                         "embeddings"]
        if len(found) != len(texts):
            raise ValueError("an embedding is missing")
        return found
    except Failed as failure:
        raise Failed(f"Cohere embed failed: {failure}", failure.passing) from None
    except (KeyError, TypeError, ValueError) as error:
        raise Failed(f"Cohere embed failed: {error}") from None


def embed(text, input_type="search_query"):
    return embed_many([text], input_type)[0]


def chat(messages, model=None, temperature=0.2, max_tokens=300, timeout=30, **options):
    """(text, why the model stopped)."""
    data = post("https://api.groq.com/openai/v1/chat/completions", settings.groq_api_key, {
        "model": model or settings.groq_text_model or "openai/gpt-oss-120b",
        "temperature": temperature, "max_completion_tokens": max_tokens, "messages": messages,
        **options}, timeout)
    try:
        choice = data["choices"][0]
        return choice["message"]["content"] or "", choice.get("finish_reason")
    except (KeyError, IndexError, TypeError, AttributeError):
        return "", None


def json_in(reply):
    """The JSON object in a reply, whatever the model wrapped around it, or None."""
    reply = re.sub(r"<think>[\s\S]*?</think>", "", reply, flags=re.IGNORECASE)
    fenced = re.search(r"```(?:json)?\s*([\s\S]*?)```", reply, re.IGNORECASE)
    text = fenced[1] if fenced else reply
    try:
        found = json.loads(text[text.index("{"):text.rindex("}") + 1],
                           parse_constant=lambda name: None)
    except (ValueError, RecursionError):
        return None
    return found if isinstance(found, dict) else None


def light_thinking():
    """Less reasoning, for models that would spend the whole reply on it."""
    model = settings.groq_text_model or "openai/gpt-oss-120b"
    return {"reasoning_effort": "low"} if "gpt-oss" in model.lower() else {}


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
