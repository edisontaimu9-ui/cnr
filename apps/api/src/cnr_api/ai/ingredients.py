"""The language model's reading of free text such as "half an avocado and 2 eggs"."""

from cnr_api.ai import prompts, providers
from cnr_api.clinical.biochemistry import _plain
from cnr_api.clinical.meals import UNIT_WORDS
from cnr_api.core.config import settings
from cnr_api.foods.packaged import number
from cnr_api.research import jsvalues as js


def read(text):
    """[{food_name, quantity, unit}], or nothing if the model is off or its reply is no use."""
    if not settings.groq_api_key:
        return []
    prompt = prompts.INGREDIENTS.replace("<<TEXT>>", text)
    try:
        reply, _ = providers.chat([{"role": "user", "content": prompt}], "openai/gpt-oss-20b", 0,
                                  800)
    except providers.Failed:
        return []
    items = (providers.json_in(reply) or {}).get("ingredients")
    found = []
    for item in items if isinstance(items, list) else []:
        if not isinstance(item, dict):
            continue
        name = js.trim(js.string(item.get("food_name") or ""))
        quantity = number(item.get("quantity"))
        unit = js.trim(js.string(item.get("unit") or "serving")).lower()
        if name and quantity and quantity > 0:
            found.append({"food_name": name, "quantity": _plain(quantity),
                          "unit": unit if unit in UNIT_WORDS else "serving"})
    return found
