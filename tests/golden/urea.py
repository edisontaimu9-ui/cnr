"""The old API took urea and blood urea nitrogen (BUN) for one analyte. cnr has two. This turns an answer
of cnr back into the old one, so that the recorded answers still prove everything else."""

OLD = {"id": "urea", "label": "Urea / blood urea nitrogen",
       "aliases": ["bun", "blood urea nitrogen", "urea nitrogen"]}
NEW = ("Urea", "Blood urea nitrogen (BUN)")


def as_one(value):
    if isinstance(value, list):
        return [as_one(v) for v in value if not (isinstance(v, dict) and v.get("id") == "bun")]
    if value == "bun":
        return "urea"
    if not isinstance(value, dict):
        return value.replace(" (as BUN)", "").replace(" (as urea)", "") if isinstance(value, str) else value
    out = {k: as_one(v) for k, v in value.items() if k not in ("conversion", "range_analyte")}
    if out.get("label") in NEW:
        out["label"] = OLD["label"]
        if "aliases" in out:
            out["aliases"] = OLD["aliases"]
    if isinstance(value.get("analytes"), list) and "count" in out:
        out["count"] = len(out["analytes"])
    return out
