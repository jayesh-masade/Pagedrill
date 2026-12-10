CREATE TABLE messages (
    id         bigserial PRIMARY KEY,
    session_id text NOT NULL,
    role       text NOT NULL CHECK (role IN ('user', 'assistant')),
    content    text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX messages_session_id_idx ON messages (session_id, id DESC);
