"""The old API's answers as they read in the 2020 edition of the NCP terminology.

The old API uses the 2006 edition. This is everything that the change of edition does to an answer, so
whatever else differs is a mistake.
"""

import re

CODES = {"NI-1.4": "NI-1.2", "NI-52.1": "NI-5.6.1", "NI-53.5": "NI-5.8.5", "NI-54.1": "NI-5.9.1",
         "NI-55.1": "NI-5.10.1"}
WORDS = {"Involuntary weight loss": "Unintended weight loss",
         "Altered nutrition-related laboratory values": "Altered nutrition related laboratory values",
         "2006 edition": "2020 edition", "edition 2006": "edition 2020", "default 2006": "default 2020",
         "NCP terminology (2006 ": "NCP terminology (2020 ",
         # Only admins may read the list now, so the answer no longer points there
         " See GET /fhir/CodeSystem/ncp-diagnosis.": "",
         # Some made-up cases have a term of the other edition
         "edition 2020": "edition 2006"}
SWAPPED = {"2006": "2020", "2020": "2006"}
PLAIN = ("NC-4.1", "Malnutrition (undernutrition)")


def in_2020(value, malnutrition=PLAIN):
    """`malnutrition` is what NI-5.2 became in this answer, as the cause decides it."""
    known = {**CODES, **WORDS, "NI-5.2": malnutrition[0],
             "Evident protein-energy malnutrition": malnutrition[1]}
    found = re.compile("|".join(rf"{re.escape(k)}(?![\d])" if k[:2] == "NI" else re.escape(k)
                                for k in sorted(known, key=len, reverse=True)))

    def changed(x):
        if isinstance(x, dict):
            new = {changed(k): changed(v) for k, v in x.items()}
            if str(new.get("code")).startswith("NC-4.1") and new.get("domain") == "intake":
                new["domain"] = "clinical"  # malnutrition is in another domain now
            return new
        if isinstance(x, list):
            return [changed(v) for v in x]
        if isinstance(x, str):
            return SWAPPED.get(x) or found.sub(lambda m: known[m[0]], x)
        return x

    return changed(value)


def without_codes(value):
    """An answer of cnr without the NCP codes of goals, interventions and indicators, which are new."""
    if isinstance(value, dict):
        return {k: without_codes(v) for k, v in value.items() if k not in ("ncp", "ncp_coding")}
    return [without_codes(v) for v in value] if isinstance(value, list) else value
