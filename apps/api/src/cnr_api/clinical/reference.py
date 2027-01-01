"""Reads WHO reference rows. Table and column names come from this file only."""

from psycopg import sql

from cnr_api.clinical import mealplan

TABLES = {
    "bmi_for_age",
    "who_bmi_for_age_under_5",
    "who_hc_for_age",
    "who_hc_velocity",
    "who_length_velocity",
    "who_weight_velocity",
    "who_length_height_for_age",
    "who_muac_for_age",
    "who_weight_for_age",
    "who_weight_for_length_height",
}
FILTERS = {
    "sex": "t.sex::text = %s",
    "measured": "t.measured::text = %s",
    "age_months": "t.age_months = %s",
    "interval_start_months": "t.interval_start_months = %s",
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


def many_fetcher(conn):
    """Several ages or lengths of one WHO table in one query (for the data quality audit)."""
    casts = {"age_months": "int", "length_height_cm": "numeric"}

    def fetch_many(table, sex, column, values, measured):
        if table not in TABLES:
            raise ValueError(table)
        query = (f"select to_jsonb(t) from public.{table} as t "
                 f"where t.sex::text = %s and t.{column} = any(%s::{casts[column]}[])")
        given = [sex, values]
        if measured:
            query += " and t.measured::text = %s"
            given.append(measured)
        return [row[0] for row in conn.execute(query, given)]

    return fetch_many


def fenton_row(conn):
    """The LMS row at or just below an age. For classifying only: never return rows to a caller."""
    query = (
        "select to_jsonb(t) from public.fenton_preterm_lms as t "
        "where t.reference_year = %s::numeric and t.sex::text = %s and t.metric::text = %s "
        "and t.time_days <= %s::numeric order by t.time_days desc limit 1"
    )

    def find(year, sex, metric, time_days):
        found = conn.execute(query, (year, sex, metric, time_days)).fetchone()
        return found[0] if found else None

    return find


def fenton_curve(conn, year, sex, metric):
    """Every row of one curve, for drawing the chart. Never return rows to a caller."""
    query = (
        "select to_jsonb(t) from public.fenton_preterm_lms as t "
        "where t.reference_year = %s::numeric and t.sex::text = %s and t.metric::text = %s "
        "order by t.time_days limit 500"
    )
    return [row[0] for row in conn.execute(query, (year, sex, metric))]


def refeeding_rows(conn):
    query = (
        "select to_jsonb(t) from public.clinical_reference_values as t "
        "where t.condition = 'refeeding' and t.active order by t.topic, t.sort_order limit 1000"
    )
    return [row[0] for row in conn.execute(query)]


def paediatric_rows(conn):
    query = (
        "select to_jsonb(t) from public.clinical_reference_values as t "
        "where t.condition = 'paediatric' and t.active order by t.topic, t.sort_order limit 1000"
    )
    return [row[0] for row in conn.execute(query)]


def renal_rows(conn):
    query = (
        "select to_jsonb(t) from public.clinical_reference_values as t "
        "where t.condition = 'renal_nutrition' and t.active "
        "order by t.topic, t.sort_order limit 1000"
    )
    return [row[0] for row in conn.execute(query)]


def pregnancy_rows(conn):
    query = (
        "select to_jsonb(t) from public.clinical_reference_values as t "
        "where t.condition = 'pregnancy' and t.active order by t.topic, t.sort_order limit 1000"
    )
    return [row[0] for row in conn.execute(query)]


def condition_rows(conn, condition):
    query = (
        "select to_jsonb(t) from public.clinical_reference_values as t "
        "where t.condition = %s and t.active order by t.topic, t.sort_order limit 1000"
    )
    return [row[0] for row in conn.execute(query, (condition,))]


def activity_rows(conn):
    query = (
        "select to_jsonb(t) from public.activity_energy_expenditure as t "
        "order by t.activity, t.type limit 500"
    )
    return [row[0] for row in conn.execute(query)]


def exchange_rows(conn):
    query = "select to_jsonb(t) from public.exchange_lists as t limit 500"
    return [row[0] for row in conn.execute(query)]


def enteral_formulas(conn):
    query = "select to_jsonb(t) from public.enteral_formulas as t limit 1000"
    return [row[0] for row in conn.execute(query)]


def enteral_formula(conn, formula_id):
    query = "select to_jsonb(t) from public.enteral_formulas as t where t.id::text = %s limit 1"
    found = conn.execute(query, (formula_id,)).fetchone()
    return found[0] if found else None


def burn_rows(conn):
    query = (
        "select to_jsonb(t) from public.clinical_reference_values as t "
        "where t.condition = 'burns' and t.active order by t.topic, t.sort_order limit 1000"
    )
    return [row[0] for row in conn.execute(query)]


def stress_factor_rows(conn):
    query = (
        "select to_jsonb(t) from public.clinical_reference_values as t "
        "where t.condition = 'stress_factors' and t.active "
        "order by t.topic, t.sort_order limit 1000"
    )
    return [row[0] for row in conn.execute(query)]


def carb_counting_rows(conn):
    query = (
        "select to_jsonb(t) from public.clinical_reference_values as t "
        "where t.condition = 'carb_counting' and t.active "
        "order by t.topic, t.sort_order limit 1000"
    )
    return [row[0] for row in conn.execute(query)]


def diabetes_rows(conn):
    query = (
        "select to_jsonb(t) from public.clinical_reference_values as t "
        "where t.condition = 'diabetes_nutrition' and t.active "
        "order by t.topic, t.sort_order limit 1000"
    )
    return [row[0] for row in conn.execute(query)]


def glycaemic_rows(conn):
    query = "select to_jsonb(t) from public.glycaemic_index_data as t limit 200"
    return [row[0] for row in conn.execute(query)]


def renal_food_rows(conn):
    query = "select to_jsonb(t) from public.renal_foods as t limit 500"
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
