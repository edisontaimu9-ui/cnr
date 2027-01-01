"""Telegram messages about packaged foods: submitted, approved or rejected. From foodNotify.js.

They never hold who submitted the food, the photos or the raw label text.
"""

from fastapi.responses import JSONResponse
from starlette.background import BackgroundTask

from cnr_api.core.notify import notify

QUIET = 6 * 3600


def told(answer, kind, via=None):
    """The same answer, with the message sent after it. Refusals and duplicates send nothing."""
    row = answer.get("data") if isinstance(answer, dict) else None
    if not row or answer.get("status") != "success":
        return answer
    details = {"id": row["id"], "product": row.get("product_name"), "barcode": row.get("barcode")}
    dedupe = f"food.{kind}:{row['id']}"
    if kind == "submitted":
        again = answer.get("resubmission_of_rejected") is not None
        dedupe += ":resub" if again else ":new"
        details["via"] = via
        if answer.get("needs_review"):
            details["review"] = ("needs a careful check (low scan confidence or calories "
                                 "mismatch)")
        if again:
            details["note"] = "resubmitted after an earlier rejection"
        confidence = row.get("ai_confidence")
        if via == "scan" and isinstance(confidence, int | float):
            details["confidence"] = f"{int(confidence * 100 + 0.5)}%"
    else:
        details["by"] = row.get("reviewed_by")
        if kind == "rejected":
            details["reason"] = row.get("rejection_reason")
    return JSONResponse(answer, background=BackgroundTask(
        notify, f"food.{kind}", details, dedupe, QUIET))
