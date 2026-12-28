"""Reads WHO reference rows. Table and column names come from this file only."""

from psycopg import sql

from cnr_api.clinical import mealplan

TABLES = {
    "bmi_for_age",
    "who_bmi_for_age_under_5",
    "who_hc_for_age",
    "who_length_height_for_age",
    "who_muac_for_age",
    "who_weight_for_age",
    "who_weight_for_length_height",
}
FILTERS = {
    "sex": "t.sex::text = %s",
    "measured": "t.measured::text = %s",
    "age_months": "t.age_months = %s",
    "length_height_cm": "t.length_height_cm = %s::numeric",
}


def fetcher(conn):
    def fetch(table, filters, limit):
        if table not in TABLES:
            raise ValueError(table)
        where = " and ".join(FILTERS[name] for name in filters)
        query = f"select to_jsonb(t) from public.{table} as t where {where} limit %s"
        return [row[0] for row in conn.execute(query, (*filters.values(), limit))]

    return fetch


def refeeding_rows(conn):
    query = (
        "select to_jsonb(t) from public.clinical_reference_values as t "
        "where t.condition = 'refeeding' and t.active order by t.topic, t.sort_order limit 1000"
    )
    return [row[0] for row in conn.execute(query)]


def biochemistry_rows(conn):
    query = (
        "select to_jsonb(t) from public.clinical_reference_values as t "
        "where t.condition in ('biochemistry_adult', 'biochemistry_paediatric') and t.active "
        "order by t.condition, t.topic, t.sort_order limit 1000"
    )
    return [row[0] for row in conn.execute(query)]


def nfpe_rows(conn):
    query = (
        "select to_jsonb(t) from public.clinical_reference_values as t "
        "where t.condition = 'nfpe' and t.active order by t.topic, t.sort_order limit 1000"
    )
    return [row[0] for row in conn.execute(query)]


def richest_foods(conn, column):
    """The five foods highest in a nutrient column."""
    name = sql.Identifier(column)
    query = sql.SQL(
        "select to_jsonb(t) from (select id, food_name, category, measure, weight_g, {0} "
        "from public.foods where {0} is not null order by {0} desc limit 5) as t"
    ).format(name)
    return [row[0] for row in conn.execute(query)]


def meal_foods(conn):
    """The foods the meal plan generator chooses from."""
    columns = sql.SQL(", ").join(sql.Identifier(c) for c in mealplan.FOOD_COLUMNS)
    query = sql.SQL(
        "select to_jsonb(t) from (select {} from public.foods order by id limit 1000) as t"
    ).format(columns)
    return [row[0] for row in conn.execute(query)]
