"""Foods from USDA FoodData Central, Open Food Facts and FatSecret, all per 100 g or 100 ml.

Ported from index.js. What a source does not give as an amount is left empty, never guessed:
FatSecret's vitamins, calcium and iron are only a percentage of some daily value.

FatSecret's terms allow keeping its data for a day at most, so its answers go to Valkey and never
to the database. The old API kept them for good.
"""

import base64
import hashlib
import hmac
import json
import re
import secrets
import time
import urllib.parse

import redis

from cnr_api.auth import limits
from cnr_api.clinical.measures import category_of
from cnr_api.core import trouble
from cnr_api.core.config import settings
from cnr_api.core.outbound import call
from cnr_api.foods.label import rounded
from cnr_api.foods.packaged import number

USDA = "https://api.nal.usda.gov/fdc/v1/foods/search"
OPEN_FOOD_FACTS = "https://world.openfoodfacts.org/api/v2/product/"
FATSECRET = "https://platform.fatsecret.com/rest/server.api"
ATTRIBUTION = {
    "openfoodfacts": "Open Food Facts contributors, Open Database License (openfoodfacts.org)",
    "fatsecret": "Powered by fatsecret (fatsecret.com)",
    "usda_fdc": "USDA FoodData Central (fdc.nal.usda.gov)"}
NUTRIENTS = (
    "energy_kcal", "protein_g", "fat_g", "carbs_g", "fiber_g", "vita_rae_mcg", "vitc_mg",
    "vitd_mcg", "vitb12_mcg", "folate_mcg", "calcium_mg", "iron_mg", "zinc_mg", "magnesium_mg",
    "potassium_mg", "sodium_mg")
COLUMNS = ("food_name", "category", *NUTRIENTS, "barcode", "source", "external_id", "raw_data")
USDA_NAMES = {
    "protein_g": "Protein", "fat_g": "Total lipid (fat)",
    "carbs_g": "Carbohydrate, by difference", "fiber_g": "Fiber, total dietary",
    "vita_rae_mcg": "Vitamin A, RAE", "vitc_mg": "Vitamin C, total ascorbic acid",
    "vitd_mcg": "Vitamin D (D2 + D3)", "vitb12_mcg": "Vitamin B-12",
    "folate_mcg": "Folate, total", "calcium_mg": "Calcium, Ca", "iron_mg": "Iron, Fe",
    "zinc_mg": "Zinc, Zn", "magnesium_mg": "Magnesium, Mg", "potassium_mg": "Potassium, K",
    "sodium_mg": "Sodium, Na"}
# USDA's Foundation foods name their energy by how it was worked out
USDA_ENERGY = ("Energy", "Energy (Atwater Specific Factors)", "Energy (Atwater General Factors)")
OFF_NAMES = {
    "energy_kcal": ("energy-kcal", 1), "protein_g": ("proteins", 1), "fat_g": ("fat", 1),
    "carbs_g": ("carbohydrates", 1), "fiber_g": ("fiber", 1),
    # Open Food Facts gives every one of these in grams
    "vita_rae_mcg": ("vitamin-a", 1e6), "vitc_mg": ("vitamin-c", 1000),
    "vitd_mcg": ("vitamin-d", 1e6), "vitb12_mcg": ("vitamin-b12", 1e6),
    "folate_mcg": ("folates", 1e6), "calcium_mg": ("calcium", 1000), "iron_mg": ("iron", 1000),
    "zinc_mg": ("zinc", 1000), "magnesium_mg": ("magnesium", 1000),
    "potassium_mg": ("potassium", 1000), "sodium_mg": ("sodium", 1000)}
OFF_KEPT = ("sugars", "fiber", "salt", "sodium", "saturated-fat")
OFF_FIELDS = "code,product_name,generic_name,categories,nutriments,brands,quantity," \
             "nutriscore_grade,nova_group,ingredients_text"
OVERLAP = 0.6
TIMEOUT = 6
DAY = 86400


def normal(source, external_id, food_name, values, raw, category=None, barcode=None):
    return {"food_name": food_name, "category": category or category_of(food_name),
            **{name: values.get(name) for name in NUTRIENTS}, "barcode": barcode,
            "source": source, "external_id": str(external_id), "raw_data": raw}


def words(text):
    """The words of three letters or more, in the singular."""
    found = re.sub(r"[^a-z0-9\s]", " ", (text or "").lower()).split()
    return {w[:-1] if len(w) > 3 and w.endswith("s") and not w.endswith("ss") else w
            for w in found if len(w) > 2}


def overlap(query, name):
    """How many of the query's words the name has, 0 to 1. Stops "Chibuku Shake Shake" from
    matching "Vanilla Shake"."""
    asked = words(query)
    return len(asked & words(name)) / len(asked) if asked else 0


def dicts(value):
    """A list of objects. FatSecret sends one alone, without the list."""
    return [v for v in (value if isinstance(value, list) else [value]) if isinstance(v, dict)]


def first_match(query, foods, key):
    return next((f for f in dicts(foods) if overlap(query, f.get(key)) >= OVERLAP), None)


class Sources:
    """The three sources, for one request. One that fails is not asked again."""

    def __init__(self):
        self.down = []

    def _get(self, source, url, headers=None):
        """The JSON object, or None. A failure is counted and told."""
        if source in self.down:
            return None
        reply = call("GET", url, {"Accept": "application/json", **(headers or {})},
                     timeout=TIMEOUT)
        if reply is not None and reply.ok:
            body = reply.json()
            return body if isinstance(body, dict) else None
        if source != "openfoodfacts" or reply is None or reply.status != 404:
            self._failed(source, url, f"HTTP {reply.status}" if reply else "no answer")
        return None

    def _failed(self, source, url, detail):
        self.down.append(source)
        trouble.upstream_failed(url, detail)

    # ── USDA ────────────────────────────────────────────────────────────────

    def usda(self, query):
        if not settings.usda_fdc_api_key:
            return None
        asked = urllib.parse.urlencode({
            "query": query, "pageSize": 5, "dataType": "Foundation,SR Legacy,Survey (FNDDS)"})
        body = self._get("usda_fdc", f"{USDA}?{asked}", {"X-Api-Key": settings.usda_fdc_api_key})
        food = first_match(query, body.get("foods"), "description") if body else None
        if not food or food.get("fdcId") is None:
            return None
        listed = dicts(food.get("foodNutrients"))

        def value(name, unit=None):
            return next((n.get("value") for n in listed if n.get("nutrientName") == name
                         and unit in (None, n.get("unitName"))), None)

        # Energy is listed twice, in kJ and in kcal
        energy = next((e for e in (value(n, "KCAL") for n in USDA_ENERGY) if e is not None), None)
        return normal(
            "usda_fdc", food["fdcId"], food["description"],
            {"energy_kcal": energy, **{k: value(name) for k, name in USDA_NAMES.items()}},
            {**{k: food[k] for k in ("fdcId", "dataType", "publishedDate") if k in food},
             "nutrients": [{"name": n.get("nutrientName"), "value": n["value"],
                            "unit": n.get("unitName")} for n in listed if n.get("value")]})

    # ── Open Food Facts ─────────────────────────────────────────────────────

    def open_food_facts(self, barcode):
        url = f"{OPEN_FOOD_FACTS}{urllib.parse.quote(barcode, safe='')}.json?fields={OFF_FIELDS}"
        body = self._get("openfoodfacts", url,
                         {"User-Agent": "ChakudyaAPI/1.0 (api.chakudya.xyz)"})
        product = body.get("product") if body and body.get("status") == 1 else None
        if not isinstance(product, dict) or not product:
            return None
        given = product.get("nutriments")
        given = given if isinstance(given, dict) else {}

        def amount(name, times):
            value = number(given.get(f"{name}_100g"))
            return None if value is None else value * times

        return normal(
            "openfoodfacts", product.get("code") or barcode,
            product.get("product_name") or product.get("generic_name") or "Unknown product",
            {k: amount(*how) for k, how in OFF_NAMES.items()},
            {**{k: product.get(k) for k in ("code", "brands", "quantity", "nutriscore_grade",
                                            "nova_group", "ingredients_text")},
             "nutriments": {f"{k}_100g": given.get(f"{k}_100g") for k in OFF_KEPT}},
            category=(product.get("categories") or "").split(",")[0].strip(), barcode=barcode)

    # ── FatSecret ───────────────────────────────────────────────────────────

    def _fatsecret(self, **params):
        if not settings.fatsecret_consumer_key or not settings.fatsecret_consumer_secret:
            return None
        body = self._get("fatsecret", signed(params))
        if body and body.get("error"):
            # 211 only means that no food has this barcode
            code = body["error"].get("code") if isinstance(body["error"], dict) else None
            if str(code) != "211":
                self._failed("fatsecret", FATSECRET, "error reply")
            return None
        return body

    def fatsecret_barcode(self, barcode):
        digits = re.sub(r"\D", "", barcode, flags=re.ASCII)
        if not digits:
            return None
        body = self._fatsecret(method="food.find_id_for_barcode.v2", flag_default_serving="true",
                               barcode=digits.zfill(13)[-13:])
        food = body.get("food") if body else None
        serving, scale = per_100(food) if isinstance(food, dict) else (None, 1)
        if not serving or not food.get("food_id"):
            return None
        names = {"energy_kcal": "calories", "protein_g": "protein", "fat_g": "fat",
                 "carbs_g": "carbohydrate", "fiber_g": "fiber", "sodium_mg": "sodium",
                 "potassium_mg": "potassium"}
        return normal(
            "fatsecret", food["food_id"], food.get("food_name") or "",
            {k: times(serving.get(name), scale) for k, name in names.items()},
            {"food_id": food["food_id"],
             **{k: food.get(k) for k in ("food_type", "brand_name", "food_url")},
             "serving_basis": f"{serving['metric_serving_amount']}"
                              f"{serving['metric_serving_unit']}",
             "scaled_to_100": scale != 1, **percentages(serving)}, barcode=barcode)

    def fatsecret_name(self, query):
        body = self._fatsecret(method="foods.search", search_expression=query)
        listed = body.get("foods") if body else None
        food = first_match(query, listed.get("food"), "food_name") \
            if isinstance(listed, dict) else None
        if not food or not food.get("food_id"):
            return None
        # "Per 1 bar (45g) - Calories: 230kcal | Fat: 9g". Without a weight it cannot be scaled.
        said = food.get("food_description") or ""
        basis = re.search(r"Per\s+([\d.]+)\s*(g|ml)\b", said, re.IGNORECASE | re.ASCII) \
            or re.search(r"\(([\d.]+)\s*(g|ml)\)", said, re.IGNORECASE | re.ASCII)
        size = number(basis[1]) if basis else None
        if not size:
            return None

        def amount(label):
            found = re.search(rf"{label}:\s*([\d.]+)", said, re.ASCII)
            return times(found[1], 100 / size) if found else None

        values = {"energy_kcal": amount("Calories"), "fat_g": amount("Fat"),
                  "carbs_g": amount("Carbs"), "protein_g": amount("Protein")}
        # The search gives those four only. The food itself has a few more
        detail = (self._fatsecret(method="food.get.v2", food_id=food["food_id"]) or {}).get("food")
        serving, scale = per_100(detail) if isinstance(detail, dict) else (None, 1)
        if serving:
            values |= {k: times(serving.get(name), scale) for k, name in (
                ("fiber_g", "fiber"), ("sodium_mg", "sodium"), ("potassium_mg", "potassium"))}
        return normal(
            "fatsecret", food["food_id"], food["food_name"], values,
            {"food_id": food["food_id"],
             **{k: food.get(k) for k in ("food_type", "food_description", "food_url")},
             "serving_basis": f"{rounded(size)}{basis[2].lower()}", "scaled_to_100": size != 100,
             **(percentages(serving) if serving else {})})


def times(value, scale):
    found = number(value)
    return None if found is None else rounded(found * scale)


def percentages(serving):
    return {f"{k}_pct_dv": serving.get(k) for k in ("vitamin_a", "vitamin_c", "calcium", "iron")}


def per_100(food):
    """(serving, what to multiply it by for 100 g or ml), or (None, 1)."""
    servings = food.get("servings")
    listed = dicts(servings.get("serving")) if isinstance(servings, dict) else []
    weighed = [(s, number(s.get("metric_serving_amount"))) for s in listed
               if s.get("metric_serving_unit") in ("g", "ml")]
    exact = next((s for s, size in weighed if size == 100), None)
    if exact:
        return exact, 1
    chosen = next((s for s in listed if str(s.get("is_default")) == "1"),
                  listed[0] if listed else None)
    size = next((size for s, size in weighed if s is chosen), None)
    return (chosen, 100 / size) if size and size > 0 else (None, 1)


def signed(params, nonce=None, now=None):
    """The address of a FatSecret call, signed with OAuth 1.0 (HMAC-SHA1, no user token)."""
    given = {"oauth_consumer_key": settings.fatsecret_consumer_key,
             "oauth_nonce": nonce or secrets.token_hex(16),
             "oauth_signature_method": "HMAC-SHA1",
             "oauth_timestamp": str(int(time.time() if now is None else now)),
             "oauth_version": "1.0", "format": "json", **params}

    def quoted(text):
        return urllib.parse.quote(str(text), safe="")

    joined = "&".join(f"{quoted(k)}={quoted(given[k])}" for k in sorted(given))
    base = f"GET&{quoted(FATSECRET)}&{quoted(joined)}"
    key = f"{quoted(settings.fatsecret_consumer_secret)}&"
    signature = base64.b64encode(hmac.digest(key.encode(), base.encode(), hashlib.sha1)).decode()
    return f"{FATSECRET}?{joined}&oauth_signature={quoted(signature)}"


# ── FatSecret's day ─────────────────────────────────────────────────────────

def _key(kind, text):
    return f"fatsecret:{kind}:{hashlib.sha256(text.strip().lower().encode()).hexdigest()}"


def recent(kind, text):
    """What FatSecret said about this within the last day."""
    try:
        return json.loads(limits.client().get(_key(kind, text)) or "null")
    except (redis.RedisError, ValueError):
        return None


def keep(kind, text, food):
    try:
        return bool(limits.client().set(_key(kind, text), json.dumps(food), ex=DAY))
    except redis.RedisError:
        return False
