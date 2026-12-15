-- KutumbOS v2 Free-Frontier Supabase Schema (Postgres + pgvector + Storage)
-- Run once in Supabase SQL Editor.

create extension if not exists vector;

create table if not exists families (
  id text primary key,
  parent_name text not null,
  family_name text not null,
  city text default '',
  state text default '',
  email text unique not null,
  living_arrangement text default 'co_located',
  is_demo boolean default false,
  payload jsonb default '{}'::jsonb,
  created_at timestamptz default now(),
  updated_at timestamptz default now()
);

create table if not exists members (
  id text primary key,
  family_id text not null references families(id) on delete cascade,
  role text not null,
  name text not null,
  age integer default 0,
  gender text default '',
  city text default '',
  state text default '',
  allergens jsonb default '[]'::jsonb,
  conditions jsonb default '[]'::jsonb,
  medications jsonb default '[]'::jsonb,
  grade text,
  updated_at timestamptz default now()
);

create table if not exists caregivers (
  id bigserial primary key,
  family_id text not null references families(id) on delete cascade,
  name text not null,
  role text not null,
  phone text default '',
  created_at timestamptz default now()
);

create table if not exists care_logs (
  id bigserial primary key,
  family_id text not null references families(id) on delete cascade,
  caregiver_name text not null,
  task_type text default '',
  status text default '',
  detail text default '',
  payload jsonb default '{}'::jsonb,
  created_at timestamptz default now()
);

create table if not exists alerts (
  id text primary key,
  family_id text not null references families(id) on delete cascade,
  agent_name text not null,
  severity text not null,
  title text not null,
  detail text default '',
  payload jsonb default '{}'::jsonb,
  created_at timestamptz default now()
);

create table if not exists stories (
  id text primary key,
  family_id text not null references families(id) on delete cascade,
  title text not null,
  transcript text default '',
  audio_url text,
  movie_url text,
  payload jsonb default '{}'::jsonb,
  created_at timestamptz default now()
);

-- gemini-embedding-001 produces 3072-d vectors (or 768-d with output_dimensionality);
-- use flexible vector column so any dimension works seamlessly.
create table if not exists rag_documents (
  id text primary key,
  family_id text not null,
  content text not null,
  embedding vector(3072),
  metadata jsonb default '{}'::jsonb,
  updated_at timestamptz default now()
);

create or replace function match_rag_documents(
  query_embedding vector(3072),
  filter_family_id text,
  match_count int default 8
)
returns table (
  id text,
  content text,
  metadata jsonb,
  similarity float
)
language sql stable
as $$
  select
    rag_documents.id,
    rag_documents.content,
    rag_documents.metadata,
    1 - (rag_documents.embedding <=> query_embedding) as similarity
  from rag_documents
  where rag_documents.family_id = filter_family_id
  order by rag_documents.embedding <=> query_embedding
  limit match_count;
$$;
