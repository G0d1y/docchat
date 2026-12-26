CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE IF NOT EXISTS sites (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    name text NOT NULL,
    origin text NOT NULL,             -- the only website whose pages may use the chat
    key_hash text NOT NULL UNIQUE     -- the owner's secret key, hashed
);

CREATE TABLE IF NOT EXISTS documents (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    site_id uuid NOT NULL REFERENCES sites ON DELETE CASCADE,
    name text NOT NULL,
    title text NOT NULL,
    url text,
    updated_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (site_id, name)
);

CREATE TABLE IF NOT EXISTS chunks (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    document_id bigint NOT NULL REFERENCES documents ON DELETE CASCADE,
    page int,
    text text NOT NULL,
    embedding vector(EMBED_SIZE) NOT NULL
);
CREATE INDEX IF NOT EXISTS chunks_document ON chunks (document_id);

CREATE TABLE IF NOT EXISTS conversations (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    site_id uuid NOT NULL REFERENCES sites ON DELETE CASCADE,
    contact text,                     -- filled when the visitor asks for a human
    created_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS messages (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    conversation_id uuid NOT NULL REFERENCES conversations ON DELETE CASCADE,
    question text NOT NULL,
    answer text NOT NULL,
    answered boolean NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS messages_conversation ON messages (conversation_id, id);

CREATE TABLE IF NOT EXISTS usage (
    site_id uuid NOT NULL REFERENCES sites ON DELETE CASCADE,
    day date NOT NULL DEFAULT current_date,
    tokens bigint NOT NULL,
    PRIMARY KEY (site_id, day)
);
