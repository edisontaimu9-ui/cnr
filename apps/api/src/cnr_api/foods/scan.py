"""POST /packaged/scan: photos of a label to a pending packaged food, from handlePackagedScan.

Nothing read from a photo is public until a reviewer approves it. Unlike the old API: a value the
model gives that is not a usable number is left empty; and a label printed per serving with no
usable serving size is flagged for review, since its numbers cannot be turned into per 100 g.
"""

import logging
import math
import re

from fastapi import APIRouter, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException

from cnr_api.ai import prompts, providers
from cnr_api.core.config import settings
from cnr_api.foods import packaged
from cnr_api.foods.manage import body_of, error, with_database
from cnr_api.foods.notices import told
from cnr_api.research import jsvalues as js

log = logging.getLogger(__name__)
router = APIRouter(prefix="/packaged", tags=["foods"])
# A preview model: Groq retires these at short notice. GROQ_VISION_MODEL overrides it.
VISION_MODEL = "qwen/qwen3.8-27b"
MB = 1024 * 1024
MAX_PHOTOS, MAX_PHOTO, MAX_TOTAL, MAX_BODY = 5, 6 * MB, 15 * MB, 24 * MB
SURE = 0.6
COMBINED = "Please use fewer photos or compress them further."
UNCLEAR = ("Couldn't read a nutrition label in that photo. Try again with better lighting, the "
           "panel flat and in focus, or fill in the details manually.")
TOO_LITTLE = ("The label was too unclear to read reliably (no product name or energy value "
              "found). Try a clearer photo or fill in the details manually.")
# The model says sugars_g; the column is sugar_g.
LABEL_NAMES = {name: "sugars_g" if name == "sugar_g" else name for name in packaged.NUTRIENTS}


def photo(given):
    """(type, base64) from a data: URL or bare base64, which is taken to be a JPEG."""
    if not isinstance(given, str) or not js.trim(given):
        return None
    url = re.fullmatch(r"data:(image/[a-zA-Z+.-]+);base64,(.+)", given, re.DOTALL)
    return (url[1], js.trim(url[2])) if url else ("image/jpeg", js.trim(given))


def photos(payload):
    given = payload.get("images")
    if not isinstance(given, list) or not given:
        given = [payload["image"]] if payload.get("image") else []
    return [p for p in map(photo, given) if p][:MAX_PHOTOS]


def size(base64):
    return len(base64) * 3 // 4 - (len(base64) - len(base64.rstrip("=")))


def too_large(found):
    sizes = [size(data) for _, data in found]
    over = next((s for s in sizes if s > MAX_PHOTO), None)
    if over:
        return (f"One of the photos is too large (~{packaged.round0(over / MB)}MB). Please "
                f"compress each photo to under {MAX_PHOTO // MB}MB and try again.")
    if sum(sizes) > MAX_TOTAL:
        return (f"These photos are too large combined (~{packaged.round0(sum(sizes) / MB)}MB). "
                f"{COMBINED}")
    return None


def clean(value):
    """Text Postgres can store."""
    if isinstance(value, str):
        return js.well_formed(value).replace("\x00", "")
    if isinstance(value, list):
        return [clean(v) for v in value]
    if isinstance(value, dict):
        return {clean(k): clean(v) for k, v in value.items()}
    return value


def read_label(found):
    """What the model read, as it gave it."""
    if not settings.groq_api_key:
        raise providers.Failed("GROQ_API_KEY is not configured")
    images = [{"type": "image_url", "image_url": {"url": f"data:{kind};base64,{data}"}}
              for kind, data in found]
    try:
        reply, _ = providers.chat(
            [{"role": "user", "content": [{"type": "text", "text": prompts.LABEL}, *images]}],
            settings.groq_vision_model or VISION_MODEL, 0, 2048, timeout=90,
            reasoning_effort="none")  # thinking used up the tokens before the JSON was finished
    except providers.Failed as failure:
        raise providers.Failed(f"Groq vision request failed: {failure}") from None
    label = providers.json_in(reply)
    if not label:
        raise providers.Failed("Could not parse a JSON label from the AI response")
    return clean(label)


def valid_barcode(given):
    """The digits, if they are a whole EAN, UPC or GTIN with a correct check digit."""
    digits = re.sub(r"[^0-9]", "", js.string(given or ""))
    if len(digits) not in (8, 12, 13, 14):
        return None
    total = sum(int(d) * (3 if i % 2 == 0 else 1) for i, d in enumerate(reversed(digits[:-1])))
    return digits if (10 - total % 10) % 10 == int(digits[-1]) else None


def text(value):
    return js.trim(js.string(value)) or None if value is not None else None


def amount(value):
    found = packaged.number(value)
    return None if found is None or found < 0 else packaged.plain(found)


def row_from(label, barcode):
    """(the row, whether its energy is an estimate, whether it is still per serving)."""
    per, serving = label.get("per"), label.get("serving_size")
    nutrients = {name: amount(label.get(key)) for name, key in LABEL_NAMES.items()}
    scaled = packaged.per_100(nutrients, per, serving)
    unscaled = per == "serving" and not packaged.serving_amount(serving)
    macros = [scaled[name] for name in ("protein_g", "carbs_g", "fat_g")]
    estimated = scaled["energy_kcal"] is None and None not in macros
    raw = label
    if estimated:
        protein, carbs, fat = macros
        scaled = {**scaled, "energy_kcal": packaged.round0(protein * 4 + carbs * 4 + fat * 9)}
        raw = {**label, "energy_estimated": True}
    sure = label.get("confidence")
    return {
        "status": "pending", "submitted_at": packaged.now(), "source": "ocr_ai",
        "ai_confidence": sure if isinstance(sure, int | float) and not isinstance(sure, bool)
        and math.isfinite(sure) else None,
        "barcode": barcode or valid_barcode(label.get("barcode")),
        "product_name": text(label.get("product_name")) or "Unknown product (from photo)",
        "brand": text(label.get("brand")),
        "serving_size": text(serving) or {"100ml": "100 ml", "100g": "100 g"}.get(
            per if isinstance(per, str) else None),
        **scaled,
        "ingredients_text": text(label.get("ingredients_text")),
        "allergens": text(label.get("allergens")),
        "ocr_raw": raw,
    }, estimated, unscaled


def message_for(again, unsure, check, estimated, unscaled):
    mismatch = bool(check and not check["matches"])
    if again:
        message = ("Resubmitted for review (a previous submission with this barcode was "
                   "rejected).")
        message += " Scan confidence was also low." if unsure else ""
        message += (" Declared calories don't closely match protein/carbs/fat either."
                    if mismatch else "")
    elif unsure and mismatch:
        message = ("Submitted for review, but the scan confidence was low and the calories don't "
                   "closely match protein/carbs/fat — please double-check the details.")
    elif mismatch:
        message = (f"Submitted for review — declared calories ({check['declared_kcal']} kcal) "
                   "don't closely match protein/carbs/fat (~"
                   f"{check['calculated_kcal']} kcal calculated). Please double-check the label.")
    elif unsure:
        message = ("Submitted for review, but the scan confidence was low — please double-check "
                   "the details.")
    else:
        message = "Submitted for review. Thanks for contributing to Chakudya!"
    if estimated:
        message += (" Energy was not printed on the label, so kcal is estimated from "
                    "protein/carbs/fat.")
    if unscaled:
        message += (" The label is per serving and the serving size could not be read, so these "
                    "values are not per 100 g.")
    return message


def retry(message, label):
    return JSONResponse({"status": "needs_retry", "message": message, "extracted": label}, 422)


def scan(payload):
    if not isinstance(payload, dict):
        return error("Request body required")
    found = photos(payload)
    if not found:
        return error("'images' is required — an array of 1-5 base64 strings or data: URLs (or a "
                     "single 'image')")
    problem = too_large(found)
    if problem:
        return error(problem, 413)
    try:
        label = read_label(found)
    except providers.Failed as failure:
        log.warning("label scan failed: %s", failure)
        return error(f"Label scan failed: {failure}", 502)
    if not label.get("label_detected"):
        return retry(UNCLEAR, label)
    given = payload.get("barcode")
    row, estimated, unscaled = row_from(label, text(clean(given)) if given else None)
    if not text(label.get("product_name")) and row["energy_kcal"] is None:
        return retry(TOO_LITTLE, label)

    def run(conn):
        duplicate = packaged.duplicate_of(conn, row["barcode"]) if row["barcode"] else None
        if duplicate and duplicate.get("status") != "rejected":
            return packaged.already_there(duplicate)
        check = packaged.macro_check(row)
        unsure = row["ai_confidence"] is not None and row["ai_confidence"] < SURE
        saved = packaged.store_pending(conn, row, duplicate)
        answer = {"status": "success",
                  "message": message_for(duplicate, unsure, check, estimated, unscaled),
                  "needs_review": bool(unsure or unscaled or (check and not check["matches"]))}
        if check:
            answer["macro_check"] = check
        if duplicate:
            answer["resubmission_of_rejected"] = duplicate["id"]
        return {**answer, "data": saved}

    return with_database(run)


@router.post("/scan", max_body_size=MAX_BODY)
async def scan_route(request: Request):
    try:
        payload = await body_of(request)
    except HTTPException as problem:
        if problem.status_code != 413:
            raise
        return error(f"These photos are too large combined. {COMBINED}", 413)
    return told(await run_in_threadpool(scan, payload), "submitted", "scan")
