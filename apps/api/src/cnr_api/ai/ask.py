"""POST /rag/ask, ported from handleRagAsk: work out the intent, search the sources that suit it,
rerank, then answer from the numbered snippets only.

Unlike the old API: every exchange, renal, formula and interaction row is scanned, not the first
150; session memory is still used when the search itself came from the cache; and an answer the
model failed to give is not cached. Live USDA, Open Food Facts and FatSecret lookups are not
ported; foods they gave before are found in external_foods_cache.
"""

import json
import re

import psycopg
from fastapi import APIRouter, Request

from cnr_api.ai import cache, prompts, providers, registry, store
from cnr_api.ai.routes import RAG_TTL, Refused, answer, context_of, read, scoped, success
from cnr_api.core.config import settings
from cnr_api.fhir.routes import database
from cnr_api.foods import label
from cnr_api.foods.tables import keywords
from cnr_api.research import jsvalues as js

router = APIRouter(tags=["ai"])
ASK_TTL = 300
SMALL_MODEL = "openai/gpt-oss-20b"
# What each intent searches, besides the knowledge base.
PLANS = {
    "food_search": ("foods", "packaged_foods", "fallback"),
    "barcode_search": ("foods", "packaged_foods", "fallback"),
    "nutrition_question": ("foods",),
    "exchange_list": ("foods", "exchange_lists", "renal_foods"),
    "enteral_formula": ("foods", "enteral_formulas"),
    "drug_interaction": ("drug_nutrient_interactions",),
    "general_chat": (),
}
# table: (source name, the columns a title may come from, the title if all are empty)
NAMES = ("food_item", "food_name", "name")
SCANNED = {
    "exchange_lists": ("diabetes_exchange", NAMES, "Exchange item"),
    "renal_foods": ("renal_exchange", NAMES, "Renal food"),
    "enteral_formulas": ("enteral_formula", ("formula_name", "name"), "Formula"),
    "drug_nutrient_interactions": (
        "drug_nutrient_interaction", ("drug",), "Drug-nutrient interaction"),
}
FOOD_SOURCES = ("malawi_fct", "packaged_foods")
# Words that describe the question rather than name a food.
NOT_FOODS = """
compare comparison compared versus difference between which higher lower better more less same
similar rich high low amount amounts value values content contents serving servings gram grams
calorie calories kcal energy protein proteins fat fats carb carbs carbohydrate carbohydrates fibre
fiber sugar sugars sodium vitamin vitamins mineral minerals nutrient nutrients nutrition nutritional
contain contains provide provides eaten per"""
NOT_FOODS = frozenset(NOT_FOODS.split())
HIDDEN = ("embedding", "created_at", "updated_at", "id")
ROW_LENGTH, CONTEXT_LENGTH, DOCUMENT_LENGTH, MAX_RERANKED = 400, 6000, 1000, 30
NO_KEY = ("I found relevant information below, but I can't generate a written answer right now "
          "(GROQ_API_KEY not configured on the server) \u2014 see the numbered sources for the raw "
          "matches.")
NOTHING = ("I couldn't find anything in the Chakudya registry or connected sources for that "
           "\u2014 could you rephrase, or add more detail (e.g. the food name, brand, or barcode)?")


# ── the question ────────────────────────────────────────────────────────────

def barcode_in(text):
    found = re.search(r"(?<!\d)\d{8,14}(?!\d)", text, re.ASCII)
    return found[0] if found else None


DRUG = r"\b(drug|medication|medicine|pill|tablet|warfarin|metformin|aspirin|antibiotic)s?\b"
INTERACTION = (r"\b(interact|interaction|take with|eat with|avoid while|food effect|side effect)\b"
               r"|\btake\b[\s\S]*\bwith\b")
GUESSES = (
    (r"\b(drug.?nutrient|drug.?food)\s*interaction", "drug_interaction"),
    (r"\b(renal|kidney|dialysis|ckd)\b", "exchange_list"),
    (r"\b(exchange|diabet|carb counting|glycaemic|glycemic)\b", "exchange_list"),
    (r"\b(enteral|tube.?feed|parenteral|\btpn\b|formula)\b", "enteral_formula"),
    (r"^(hi|hello|hey|thanks|thank you|good morning|good afternoon|good evening)\b",
     "general_chat"),
    (r"\b(what is|why|explain|difference between|how does|how do)\b", "nutrition_question"),
)


def guess_intent(query):
    """The intent from the words alone, for when the model cannot be asked."""
    if barcode_in(query):
        return "barcode_search"
    text = query.lower()
    if re.search(DRUG, text, re.ASCII) and re.search(INTERACTION, text, re.ASCII):
        return "drug_interaction"
    return next((intent for pattern, intent in GUESSES if re.search(pattern, text, re.ASCII)),
                "food_search")


def classify(query):
    """(intent, barcode). Never fails."""
    intent, barcode = None, None
    if settings.groq_api_key:
        prompt = prompts.CLASSIFY.replace("<<QUERY>>", query)
        try:
            text, _ = providers.chat([{"role": "user", "content": prompt}], SMALL_MODEL, 0, 60)
            found = json.loads(re.search(r"\{[\s\S]*\}", text)[0])
            intent, barcode = found.get("intent"), js.string(found.get("barcode") or "")
        except (providers.Failed, ValueError, TypeError):
            pass
    if not isinstance(intent, str) or intent not in PLANS:
        intent = guess_intent(query)
    if not re.fullmatch(r"\d{8,14}", barcode or "", re.ASCII):
        barcode = None
    return intent, barcode_in(query) or barcode


def chat_turns(history):
    turns = [m for m in history if isinstance(m, dict) and isinstance(m.get("text"), str)
             and js.trim(m["text"]) and m.get("role") in ("user", "assistant", "bot")
             ] if isinstance(history, list) else []
    return [("User" if m["role"] == "user" else "Assistant", js.trim(m["text"])[:400])
            for m in turns[-6:]]


def self_contained(query, turns):
    """A follow-up such as "Compare with nsima", rewritten so it makes sense alone.

    The chat only settles what the question refers to. It is never a source for the answer.
    """
    if not turns or not settings.groq_api_key:
        return query
    told = {"<<CHAT>>": "\n".join(f"{who}: {text}" for who, text in turns), "<<QUERY>>": query}
    prompt = re.sub("<<CHAT>>|<<QUERY>>", lambda m: told[m[0]], prompts.REWRITE)
    try:
        text, _ = providers.chat([{"role": "user", "content": prompt}], SMALL_MODEL, 0, 200)
    except providers.Failed:
        return query
    lines = [js.trim(line) for line in text.split("\n") if js.trim(line)]
    rewritten = js.trim(lines[0].strip("\"'`")) if lines else ""
    return rewritten if 3 <= len(rewritten) <= 300 else query


# ── the sources ─────────────────────────────────────────────────────────────

def knowledge(query, context, count, for_memory):
    """(chunks, the query's embedding or None)."""
    parts = ["asksem", context, str(count), cache.normalised(query)]
    chunks = cache.get("asksemcache", parts)
    if chunks is not None and not for_memory:
        return chunks, None
    try:
        embedding = providers.embed(query, "search_query")
    except providers.Failed:
        return chunks or [], None
    if chunks is None:
        try:
            chunks = store.search_chunks(embedding, count,
                                         None if context == "both" else context, query)
        except psycopg.Error:
            registry.log.exception("/rag/ask could not search the knowledge base")
            return [], embedding
        cache.put("asksemcache", parts, chunks, RAG_TTL)
    return chunks, embedding


def row_text(row):
    text = ", ".join(f"{name}: {js.string(value)}" for name, value in row.items()
                     if name not in HIDDEN and value is not None and value != "")
    return text[:ROW_LENGTH] + "\u2026" if len(text) > ROW_LENGTH else text


def food_text(row):
    """The row, then its household servings already worked out, so the model does no sums."""
    servings = " | ".join(
        f"{s['label']} = " + ", ".join(f"{k}: {js.string(v)}" for k, v in s["nutrients"].items())
        for s in label.serving_sizes(row) if s["source"] != "reference")
    return row_text(row) + (f". Household serving(s) \u2014 {servings}" if servings else "")


def snippet(source, title, text, score=None):
    return {"source": source, "title": title, "text": text, "score": score}


def titled(row, names, otherwise):
    return next((js.string(row[n]) for n in names if row.get(n)), otherwise)


def scan_title(table, row):
    _, names, otherwise = SCANNED[table]
    title = titled(row, names, otherwise)
    severity = row.get("severity") if table == "drug_nutrient_interactions" else None
    return f"{title} \u2014 {severity}" if severity else title


def structured(conn, plan, query, words, food_terms, barcode):
    """Snippets from the registry's own tables."""
    found, limit = [], min(10, max(5, len(food_terms) * 3))
    terms, quietly = food_terms or [query], registry.quietly
    foods = quietly(registry.by_terms, conn, "foods", "food_name", terms, limit
                    ) if "foods" in plan else []
    packaged = quietly(registry.by_terms, conn, "packaged_foods", "product_name", terms, limit
                       ) if "packaged_foods" in plan else []
    found += [snippet("malawi_fct", row.get("food_name") or "Food", food_text(row))
              for row in foods]
    found += [snippet("packaged_foods", row.get("product_name") or "Packaged food", row_text(row))
              for row in packaged]
    for table in SCANNED:
        if table in plan:
            found += [snippet(SCANNED[table][0], scan_title(table, row), row_text(row))
                      for row in quietly(registry.containing, conn, table, words)]
    names = ("food_name", "product_name")
    if barcode:
        found += [snippet(f"barcode_{source}", titled(row, names, "Barcode match"),
                          row_text(row), 1)
                  for source, row in quietly(registry.by_barcode, conn, barcode)]
    elif "fallback" in plan and not foods and not packaged:
        found += [snippet(f"external_{source}", titled(row, names, "External match"),
                          row_text(row), 0.9)
                  for source, row in quietly(registry.by_spelling, conn, query)]
    return found


def remembered(embedding, session):
    if not session or embedding is None:
        return []
    return [snippet("session_memory", "Session context", row.get("content") or "", 1)
            for row in registry.quietly(store.search_memory, embedding, session, 3)]


# ── the answer ──────────────────────────────────────────────────────────────

def reranked(query, found, count):
    found = found[:MAX_RERANKED]
    if settings.cohere_api_key and len(found) > 1:
        try:
            order = providers.rerank(
                query, [f"{s['title']}: {s['text']}"[:DOCUMENT_LENGTH] for s in found],
                min(count, len(found)))
            best = [found[i] | {"score": score} for i, score in order if 0 <= i < len(found)]
            if best:
                return best
        except providers.Failed:
            pass
    return sorted(found, key=lambda s: -(s["score"] or 0))[:count]


def with_every_food(ranked, found, food_terms, count):
    """In a comparison, give each named food a snippet, in place of the lowest ranked ones."""
    def has(s, term):
        return term in s["title"].lower()

    def key(s):
        return s["source"], s["title"], s["text"][:60]

    foods = [s for s in found if s["source"] in FOOD_SOURCES]
    terms = [t for t in dict.fromkeys(food_terms) if any(has(s, t) for s in foods)]
    if len(terms) < 2:
        return ranked
    out, added = list(ranked), set()
    for term in terms:
        if any(has(s, term) for s in out):
            continue
        kept = {key(s) for s in out}
        pick = next((s for s in foods if has(s, term) and key(s) not in kept), None)
        if not pick:
            continue
        if len(out) >= count:
            spare = next((i for i in reversed(range(len(out))) if key(out[i]) not in added), None)
            if spare is None:
                break
            del out[spare]
        out.append(pick)
        added.add(key(pick))
    return out


def written(query, snippets):
    """(the answer, whether the model gave it)."""
    if not settings.groq_api_key:
        return NO_KEY, False
    context = "\n\n".join(f"[{i}] ({s['source']}: {s['title']})\n{s['text']}"
                          for i, s in enumerate(snippets, 1))[:CONTEXT_LENGTH]
    messages = [{"role": "system", "content": prompts.ANSWER},
                {"role": "user", "content": f"Context:\n{context}\n\nQuestion: {query}"}]
    full = ""  # the pieces are joined untrimmed, or "20 " and "150" would become 20150
    try:
        for _ in range(2):  # once more if it was cut off
            piece, stopped = providers.chat(messages, max_tokens=2000)
            full += piece
            if stopped != "length":
                break
            messages = [*messages, {"role": "assistant", "content": piece},
                        {"role": "user", "content": prompts.CONTINUE}]
    except providers.Failed as failure:
        problem = f"(LLM answer unavailable: {failure}) \u2014 see the numbered sources below."
        return f"{js.trim(full)}\n\n{problem}" if js.trim(full) else problem, False
    full = js.trim(full)
    if not full:
        return "(Empty response from the LLM \u2014 see the numbered sources below.)", False
    return full, True


def count_of(value):
    """parseInt(value) || 6, from 1 to 10."""
    found = re.match(r"\s*([+-]?\d{1,9})", js.string(value), re.ASCII)
    return min(max((int(found[1]) if found else 0) or 6, 1), 10)


def ask(caller, body):
    body = body or {}
    query = js.trim(js.well_formed(js.string(body["query"]))) if body.get("query") else ""
    if not query:
        raise Refused("'query' is required")
    session = scoped(caller, body["session_id"]) if body.get("session_id") else None
    context, count = context_of(body), count_of(body.get("top_k", 6))
    query = js.well_formed(self_contained(query, chat_turns(body.get("history"))))

    # An answer that drew on one session's memory is never served to another
    parts = ["ask", context, str(count), cache.normalised(query)]
    cached = None if session else cache.get("askcache", parts)
    if cached is not None:
        return success(cached, query=query, context=context, cache="HIT")

    intent, barcode = classify(query)
    words = keywords(query)
    food_terms = [w for w in words if w not in NOT_FOODS] or words
    chunks, embedding = knowledge(query, context, count, bool(session))
    found = [snippet("knowledge_base", c.get("source") or "Reference note",
                     c.get("content") or "", c.get("similarity")) for c in chunks]
    with database() as conn:
        found += structured(conn, PLANS[intent], query, words, food_terms, barcode)
    found += remembered(embedding, session)

    data = {"answer": NOTHING, "intent": intent, "barcode_detected": barcode, "sources": []}
    if found:
        best = with_every_food(reranked(query, found, count), found, food_terms, count)
        data["answer"], complete = written(query, best)
        data["sources"] = [{"id": i, "source": s["source"], "title": s["title"]}
                           for i, s in enumerate(best, 1)]
        if complete and not session:
            cache.put("askcache", parts, data, ASK_TTL)
    return success(data, query=query, context=context, cache="MISS")


@router.post("/rag/ask")
async def ask_route(request: Request):
    return await answer(ask, getattr(request.state, "caller", None), await read(request))
