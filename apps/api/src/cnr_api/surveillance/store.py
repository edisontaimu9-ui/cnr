"""Counts from the surveillance_records table, through the functions in infra/sql/surveillance.sql."""


class Store:
    def __init__(self, conn):
        self.conn = conn

    def _rows(self, call, values, *order):
        rows = self.conn.execute(f"select to_jsonb(t) from public.{call} t", values).fetchall()
        # Sorted here, as databases differ in how they order punctuation
        return sorted((r[0] for r in rows), key=lambda r: [r[name] or "" for name in order])

    def counts(self, first, last, group=None, indicator=None, district=None, by_district=False,
               by_month=False):
        return self._rows(
            "surveillance_counts(%s::date, %s::date, %s::text, %s::text, %s::text, %s, %s)",
            (first, last, group, indicator, district, by_district, by_month),
            "month", "district", "population_group", "indicator")

    def volume(self, first, last):
        return self._rows("surveillance_volume(%s::date, %s::date)", (first, last),
                          "district", "population_group", "setting")

    def training(self, first, last, group, most):
        return self._rows("surveillance_training_rows(%s::date, %s::date, %s, %s)",
                          (first, last, group, most), "observed_month", "district")
