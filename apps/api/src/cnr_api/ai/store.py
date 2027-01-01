"""The database side. Rows come back as to_jsonb writes them, as the old API's did."""

import json

from psycopg.types.json import Jsonb

from cnr_api.fhir.routes import database


def vector(embedding):
    return json.dumps(embedding, separators=(",", ":"))


def rows(sql, values):
    with database() as conn:
        return [row[0] for row in conn.execute(sql, values).fetchall()]


def add_chunk(content, embedding, source, context, metadata):
    return rows(
        "insert into rag_knowledge_base (content, embedding, source, context, metadata) "
        "values (%s, %s::vector, %s, %s, %s) returning to_jsonb(rag_knowledge_base.*)",
        (content, vector(embedding), source, context,
         None if metadata is None else Jsonb(metadata)))


def delete_source(source):
    return len(rows("delete from rag_knowledge_base where source = %s returning id", (source,)))


def search_chunks(embedding, count, context, query):
    return rows(
        "select to_jsonb(m) from match_documents(query_embedding => %s::vector, "
        "match_count => %s, context_filter => %s::text, query_text => %s::text) m",
        (vector(embedding), count, context, query))


def add_memory(session_id, patient_label, content, kind, embedding, consolidated=False):
    return rows(
        "insert into assistant_memory "
        "(session_id, patient_label, content, kind, embedding, consolidated) "
        "values (%s, %s, %s, %s, %s::vector, %s) returning to_jsonb(assistant_memory.*)",
        (session_id, patient_label, content, kind, vector(embedding), consolidated))


def search_memory(embedding, session_id, count):
    return rows(
        "select to_jsonb(m) from match_memory(query_embedding => %s::vector, "
        "match_session_id => %s, match_count => %s) m", (vector(embedding), session_id, count))


def open_facts(session_id):
    return rows(
        "select to_jsonb(a) - 'embedding' from assistant_memory a where session_id = %s "
        "and kind = 'fact' and consolidated = false order by created_at limit 100", (session_id,))


def mark_consolidated(ids):
    with database() as conn:
        conn.execute("update assistant_memory set consolidated = true where id = any(%s)", (ids,))


def sessions_to_consolidate(least):
    return rows("select session_id from sessions_needing_consolidation(%s)", (least,))
