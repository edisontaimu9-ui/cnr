"""Food categories from CNR's own food table (the old API's FatSecret list is not ported)."""


def local(rows):
    """[(category, count)] to sorted {name, count}, as GET /foods/local-categories answers."""
    counts = {}
    for category, count in rows:
        name = (category or "").strip()
        if name:
            counts[name] = counts.get(name, 0) + count
    return [{"name": n, "count": counts[n]} for n in sorted(counts, key=str.casefold)]
