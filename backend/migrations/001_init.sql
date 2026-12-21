-- Şema, satır düzeyi yetki (RLS) ve dar yetkili fonksiyonlar.
-- Roller migrate.py tarafından oluşturulur: app (api), runner (app'in üyesi), worker.

CREATE EXTENSION IF NOT EXISTS vector;

CREATE FUNCTION current_user_id() RETURNS uuid
    LANGUAGE sql STABLE PARALLEL SAFE
    RETURN nullif(current_setting('app.user_id', true), '')::uuid;

CREATE TABLE app_meta (
    key   text PRIMARY KEY,
    value text NOT NULL
);

CREATE TABLE users (
    id            uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    username      text NOT NULL UNIQUE,
    display_name  text NOT NULL,
    password_hash text NOT NULL,
    failed_logins int  NOT NULL DEFAULT 0,
    locked_until  timestamptz,
    created_at    timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE sessions (
    token_hash text PRIMARY KEY,
    user_id    uuid NOT NULL REFERENCES users ON DELETE CASCADE,
    expires_at timestamptz NOT NULL
);

CREATE TABLE documents (
    id              uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    owner_id        uuid NOT NULL REFERENCES users ON DELETE CASCADE,
    visibility      text NOT NULL DEFAULT 'private' CHECK (visibility IN ('private', 'shared')),
    name            text NOT NULL,
    mime            text NOT NULL,
    sha256          text NOT NULL,
    size_bytes      bigint NOT NULL,
    status          text NOT NULL DEFAULT 'queued' CHECK (status IN ('queued', 'processing', 'ready', 'error')),
    error           text,
    lang            text,
    page_count      int,
    index_profile   text,
    doc_type        text,
    doc_date        date,
    unit            text,
    confidentiality text,
    created_at      timestamptz NOT NULL DEFAULT now(),
    UNIQUE (owner_id, sha256)
);
CREATE INDEX ON documents (visibility) WHERE visibility = 'shared';

CREATE TABLE pages (
    document_id uuid NOT NULL REFERENCES documents ON DELETE CASCADE,
    number      int  NOT NULL,
    text        text NOT NULL,
    method      text NOT NULL CHECK (method IN ('text', 'ocr', 'vision')),
    confidence  real,
    low_quality boolean NOT NULL DEFAULT false,
    PRIMARY KEY (document_id, number)
);

CREATE TABLE chunks (
    id              uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    document_id     uuid NOT NULL REFERENCES documents ON DELETE CASCADE,
    position        int  NOT NULL,
    kind            text NOT NULL CHECK (kind IN ('text', 'table')),
    page            int  NOT NULL,
    heading_path    text[] NOT NULL DEFAULT '{}',
    prefix          text NOT NULL,
    text            text NOT NULL,
    token_count     int  NOT NULL DEFAULT 0,
    spans           jsonb NOT NULL DEFAULT '[]',   -- [{start, end, page, box}] metnin sayfadaki yeri
    tsv_stem        tsvector NOT NULL DEFAULT '',
    tsv_plain       tsvector NOT NULL DEFAULT '',
    embedding       vector(1024) NOT NULL,
    embedding_model text NOT NULL,
    UNIQUE (document_id, position)
);
CREATE INDEX ON chunks USING gin (tsv_stem);
CREATE INDEX ON chunks USING gin (tsv_plain);

CREATE TABLE ingestion_jobs (
    id           uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    document_id  uuid NOT NULL REFERENCES documents ON DELETE CASCADE,
    status       text NOT NULL DEFAULT 'queued' CHECK (status IN ('queued', 'running', 'done', 'error')),
    attempts     int  NOT NULL DEFAULT 0,
    error        text,
    heartbeat_at timestamptz,
    created_at   timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX ON ingestion_jobs (created_at) WHERE status IN ('queued', 'running');

CREATE TABLE conversations (
    id         uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id    uuid NOT NULL REFERENCES users ON DELETE CASCADE,
    title      text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX ON conversations (user_id, updated_at DESC);

CREATE TABLE conversation_documents (
    conversation_id uuid NOT NULL REFERENCES conversations ON DELETE CASCADE,
    document_id     uuid NOT NULL REFERENCES documents ON DELETE CASCADE,
    user_id         uuid NOT NULL REFERENCES users ON DELETE CASCADE,
    PRIMARY KEY (conversation_id, document_id)
);

CREATE TABLE runs (
    id               uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id          uuid NOT NULL REFERENCES users ON DELETE CASCADE,
    conversation_id  uuid NOT NULL REFERENCES conversations ON DELETE CASCADE,
    question         text NOT NULL,
    wide             boolean NOT NULL DEFAULT false,
    agent            boolean NOT NULL DEFAULT false,
    status           text NOT NULL DEFAULT 'queued'
                     CHECK (status IN ('queued', 'running', 'done', 'error', 'cancelled')),
    error            text,
    usage            jsonb NOT NULL DEFAULT '{}',
    settings_profile text,
    cancel_requested boolean NOT NULL DEFAULT false,
    created_at       timestamptz NOT NULL DEFAULT now(),
    started_at       timestamptz,
    finished_at      timestamptz,
    heartbeat_at     timestamptz
);
CREATE INDEX ON runs (created_at) WHERE status IN ('queued', 'running');

CREATE TABLE run_steps (
    run_id     uuid NOT NULL REFERENCES runs ON DELETE CASCADE,
    user_id    uuid NOT NULL REFERENCES users ON DELETE CASCADE,
    seq        int  NOT NULL,
    type       text NOT NULL,
    data       jsonb NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (run_id, seq)
);

CREATE TABLE messages (
    id              uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    conversation_id uuid NOT NULL REFERENCES conversations ON DELETE CASCADE,
    user_id         uuid NOT NULL REFERENCES users ON DELETE CASCADE,
    run_id          uuid REFERENCES runs ON DELETE SET NULL,
    role            text NOT NULL CHECK (role IN ('user', 'assistant')),
    content         jsonb NOT NULL,
    feedback        smallint CHECK (feedback IN (-1, 1)),
    created_at      timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX ON messages (conversation_id, created_at);

-- Alıntılar cevaptan ayrı durur: belge silinince yalnızca buradan silinmeleri yeter.
CREATE TABLE citations (
    id            uuid PRIMARY KEY,
    message_id    uuid NOT NULL REFERENCES messages ON DELETE CASCADE,
    user_id       uuid NOT NULL REFERENCES users ON DELETE CASCADE,
    document_id   uuid REFERENCES documents ON DELETE SET NULL,
    document_name text NOT NULL,
    page          int  NOT NULL,
    heading       text NOT NULL DEFAULT '',
    quote         text NOT NULL,
    boxes         jsonb NOT NULL DEFAULT '[]'
);
CREATE INDEX ON citations (message_id);
CREATE INDEX ON citations (document_id);

CREATE TABLE audit_log (
    id        bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    at        timestamptz NOT NULL DEFAULT now(),
    user_id   uuid,
    action    text NOT NULL,
    target_id uuid,
    detail    jsonb NOT NULL DEFAULT '{}'
);

-- Belge silinince bütün kullanıcıların cevaplarındaki alıntı metni de silinir.
CREATE FUNCTION erase_document_quotes() RETURNS trigger
    LANGUAGE plpgsql SECURITY DEFINER SET search_path = public AS $$
BEGIN
    UPDATE citations SET quote = '', heading = '', boxes = '[]' WHERE document_id = OLD.id;
    RETURN OLD;
END $$;
CREATE TRIGGER erase_quotes BEFORE DELETE ON documents
    FOR EACH ROW EXECUTE FUNCTION erase_document_quotes();

-- Satır düzeyi yetki -------------------------------------------------------------------

ALTER TABLE documents ENABLE ROW LEVEL SECURITY;
ALTER TABLE documents FORCE ROW LEVEL SECURITY;
CREATE POLICY read_own_or_shared ON documents FOR SELECT TO app
    USING (owner_id = current_user_id() OR (visibility = 'shared' AND current_user_id() IS NOT NULL));
CREATE POLICY insert_own ON documents FOR INSERT TO app WITH CHECK (owner_id = current_user_id());
CREATE POLICY update_own ON documents FOR UPDATE TO app
    USING (owner_id = current_user_id()) WITH CHECK (owner_id = current_user_id());
CREATE POLICY delete_own ON documents FOR DELETE TO app USING (owner_id = current_user_id());
CREATE POLICY worker_all ON documents TO worker USING (true) WITH CHECK (true);

-- documents alt sorgusuna da RLS uygulanır, kural tek yerde kalır.
DO $$
DECLARE t text;
BEGIN
    FOREACH t IN ARRAY ARRAY['pages', 'chunks'] LOOP
        EXECUTE format('ALTER TABLE %I ENABLE ROW LEVEL SECURITY', t);
        EXECUTE format('ALTER TABLE %I FORCE ROW LEVEL SECURITY', t);
        EXECUTE format('CREATE POLICY read_visible ON %I FOR SELECT TO app
                        USING (document_id IN (SELECT id FROM documents))', t);
        EXECUTE format('CREATE POLICY worker_all ON %I TO worker USING (true) WITH CHECK (true)', t);
    END LOOP;
    FOREACH t IN ARRAY ARRAY['conversations', 'runs', 'run_steps', 'messages', 'citations'] LOOP
        EXECUTE format('ALTER TABLE %I ENABLE ROW LEVEL SECURITY', t);
        EXECUTE format('ALTER TABLE %I FORCE ROW LEVEL SECURITY', t);
        EXECUTE format('CREATE POLICY own ON %I TO app
                        USING (user_id = current_user_id()) WITH CHECK (user_id = current_user_id())', t);
    END LOOP;
END $$;

ALTER TABLE conversation_documents ENABLE ROW LEVEL SECURITY;
ALTER TABLE conversation_documents FORCE ROW LEVEL SECURITY;
CREATE POLICY own ON conversation_documents TO app
    USING (user_id = current_user_id())
    WITH CHECK (user_id = current_user_id()
                AND document_id IN (SELECT id FROM documents)
                AND conversation_id IN (SELECT id FROM conversations));

ALTER TABLE ingestion_jobs ENABLE ROW LEVEL SECURITY;
ALTER TABLE ingestion_jobs FORCE ROW LEVEL SECURITY;
CREATE POLICY own_documents ON ingestion_jobs FOR INSERT TO app
    WITH CHECK (document_id IN (SELECT id FROM documents WHERE owner_id = current_user_id()));
CREATE POLICY read_visible ON ingestion_jobs FOR SELECT TO app
    USING (document_id IN (SELECT id FROM documents));
CREATE POLICY worker_all ON ingestion_jobs TO worker USING (true) WITH CHECK (true);

-- İzinler ------------------------------------------------------------------------------

GRANT SELECT, INSERT, DELETE ON documents TO app;
GRANT UPDATE (visibility, name, doc_type, doc_date, unit, confidentiality) ON documents TO app;
GRANT SELECT ON pages, chunks, app_meta TO app;
GRANT SELECT, INSERT ON ingestion_jobs TO app;
GRANT SELECT, INSERT, UPDATE, DELETE ON conversations, conversation_documents, runs, messages, citations TO app;
GRANT SELECT, INSERT ON run_steps TO app;
GRANT SELECT, INSERT, DELETE ON sessions TO app;
GRANT SELECT ON users TO app;
GRANT UPDATE (failed_logins, locked_until) ON users TO app;
GRANT INSERT ON audit_log TO app;

GRANT SELECT, UPDATE ON documents, ingestion_jobs TO worker;
GRANT INSERT ON ingestion_jobs TO worker;
GRANT SELECT, INSERT, UPDATE, DELETE ON pages, chunks TO worker;
GRANT SELECT, INSERT, UPDATE ON app_meta TO worker;

-- Soru sırası: runner yalnızca bu fonksiyonlarla başkasının satırına dokunur ------------

CREATE FUNCTION claim_run(kind text, OUT run_id uuid, OUT user_id uuid)
    LANGUAGE plpgsql SECURITY DEFINER SET search_path = public AS $$
BEGIN
    UPDATE runs r SET status = 'running', started_at = now(), heartbeat_at = now()
    WHERE r.id = (
        SELECT q.id FROM runs q
        WHERE q.status = 'queued' AND q.agent = (kind = 'agent')
          -- Kullanıcı başına aynı anda bir ajan.
          AND (kind <> 'agent' OR NOT EXISTS (
                SELECT 1 FROM runs o WHERE o.user_id = q.user_id AND o.agent AND o.status = 'running'))
          -- Sohbetteki belgeler işlenirken soru bekler.
          AND NOT EXISTS (
                SELECT 1 FROM conversation_documents cd JOIN documents d ON d.id = cd.document_id
                WHERE cd.conversation_id = q.conversation_id AND d.status IN ('queued', 'processing'))
        ORDER BY q.created_at
        LIMIT 1 FOR UPDATE SKIP LOCKED)
    RETURNING r.id, r.user_id INTO run_id, user_id;
END $$;

CREATE FUNCTION fail_stale_runs(max_silence interval) RETURNS SETOF uuid
    LANGUAGE sql SECURITY DEFINER SET search_path = public AS $$
    UPDATE runs SET status = 'error', error = 'interrupted', finished_at = now()
    WHERE status = 'running' AND heartbeat_at < now() - max_silence
    RETURNING id;
$$;

REVOKE ALL ON FUNCTION claim_run(text), fail_stale_runs(interval) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION claim_run(text), fail_stale_runs(interval) TO runner;
