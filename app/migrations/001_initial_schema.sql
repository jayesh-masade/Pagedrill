CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE documents (
    id         text PRIMARY KEY,
    tenant_id  text NOT NULL,
    title      text NOT NULL,
    body       text NOT NULL,
    updated_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE chunks (
    id          bigserial PRIMARY KEY,
    doc_id      text NOT NULL REFERENCES documents (id) ON DELETE CASCADE,
    tenant_id   text NOT NULL,
    chunk_index int  NOT NULL,
    content     text NOT NULL,
    embedding   vector(384) NOT NULL
);

CREATE INDEX chunks_doc_id_idx ON chunks (doc_id);
CREATE INDEX chunks_tenant_id_idx ON chunks (tenant_id);
