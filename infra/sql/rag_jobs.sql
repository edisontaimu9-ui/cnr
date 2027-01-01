-- Document ingestion jobs for /rag/upload and /rag/enqueue. Safe to run more than once.
create table if not exists public.rag_ingest_jobs (
  id          uuid primary key default gen_random_uuid(),
  file_path   text not null,  -- inside the ragfiles volume
  file_name   text not null,
  source      text not null,  -- the citation
  context     text not null default 'both' check (context in ('clinical','general','both')),
  replace     boolean not null default false,  -- remove the source's older chunks
  status      text not null default 'queued'
              check (status in ('queued','processing','done','failed')),
  chunk_count int,
  error       text,
  attempts    int not null default 0,
  created_at  timestamptz not null default now(),
  updated_at  timestamptz not null default now()
);

-- The queue itself. run_after is when the worker may next take the job; null means never.
-- tries counts attempts since the job was last queued.
alter table public.rag_ingest_jobs add column if not exists run_after timestamptz;
alter table public.rag_ingest_jobs add column if not exists tries int not null default 0;

create index if not exists rag_ingest_jobs_created_idx on public.rag_ingest_jobs (created_at desc);
create index if not exists rag_ingest_jobs_waiting_idx
  on public.rag_ingest_jobs (run_after) where run_after is not null;
