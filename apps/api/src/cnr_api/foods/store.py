"""Food queries. The ranking SQL (fuzzy_food_search) lives in the database itself."""

SEARCH = """
select to_jsonb(f) from public.fuzzy_food_search(
    %s::text, %s::integer, %s::real, %s::text) as f
"""


def like_literal(term: str) -> str:
    return term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


class Store:
    def __init__(self, conn):
        self.conn = conn

    def fuzzy(self, term, limit, min_similarity, category):
        args = (term or None, limit, min_similarity, category or None)
        return [row[0] for row in self.conn.execute(SEARCH, args)]

    def by_id(self, food_id):
        if isinstance(food_id, float) and food_id.is_integer():
            food_id = int(food_id)
        row = self.conn.execute(
            "select to_jsonb(f) from public.foods f where f.id::text = %s", (str(food_id),)
        ).fetchone()
        return row[0] if row else None

    def named_like(self, term, limit):
        """Foods whose name contains the term ("*" is a wildcard), lowest id first."""
        pattern = f"%{like_literal(term).replace('*', '%')}%"
        query = (
            "select to_jsonb(f) from public.foods f where f.food_name ilike %s "
            "order by f.id limit %s"
        )
        return [row[0] for row in self.conn.execute(query, (pattern, limit))]

    def autocomplete_foods(self, prefix, limit):
        query = "select to_jsonb(f) from public.autocomplete_food_names(%s::text, %s::integer) as f"
        return [row[0] for row in self.conn.execute(query, (prefix, limit))]

    def autocomplete_packaged(self, prefix, limit):
        query = (
            "select to_jsonb(p) from public.autocomplete_packaged_names(%s::text, %s::integer) as p"
        )
        return [row[0] for row in self.conn.execute(query, (prefix, limit))]

    def category_counts(self):
        query = "select category, count(*) from public.foods group by category"
        return self.conn.execute(query).fetchall()

    def packaged(self, term, limit, min_similarity, field):
        query = (
            "select to_jsonb(p) from public.fuzzy_packaged_search("
            "%s::text, %s::integer, %s::real, %s::text) as p"
        )
        args = (term, limit, min_similarity, field)
        return [row[0] for row in self.conn.execute(query, args)]

    def synonyms(self, term, exact=False):
        """The other terms in every synonym group that `term` belongs to."""
        normalized = term.strip().lower()
        if not normalized:
            return []
        pattern = like_literal(normalized)
        if not exact:
            pattern = f"%{pattern}%"
        groups = self.conn.execute(
            "select group_key from public.food_synonyms where term ilike %s limit 10", (pattern,)
        ).fetchall()
        if not groups:
            return []
        rows = self.conn.execute(
            "select term from public.food_synonyms where group_key = any(%s) limit 100",
            (list({g[0] for g in groups}),),
        ).fetchall()
        related = (r[0].strip().lower() for r in rows)
        return [t for t in dict.fromkeys(related) if t and t != normalized]
