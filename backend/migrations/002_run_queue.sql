-- Durdurma artık doğrudan durumu 'cancelled' yapar; ayrı bir işarete gerek kalmadı.
ALTER TABLE runs DROP COLUMN cancel_requested;
CREATE INDEX ON runs (conversation_id, created_at);
CREATE INDEX ON messages (run_id);

CREATE OR REPLACE FUNCTION claim_run(kind text, OUT run_id uuid, OUT user_id uuid)
    LANGUAGE plpgsql SECURITY DEFINER SET search_path = public AS $$
BEGIN
    -- "Kullanıcı başına bir ajan" sayımı, iki kopya aynı anda bakınca da doğru kalmalı.
    PERFORM pg_advisory_xact_lock(hashtext('claim_run'));
    UPDATE runs r SET status = 'running', started_at = now(), heartbeat_at = now()
    WHERE r.id = (
        SELECT q.id FROM runs q
        WHERE q.status = 'queued' AND q.agent = (kind = 'agent')
          AND (kind <> 'agent' OR NOT EXISTS (
                SELECT 1 FROM runs o WHERE o.user_id = q.user_id AND o.agent AND o.status = 'running'))
          -- Aynı sohbette sorular sırayla cevaplanır: sonraki soru öncekinin cevabını geçmişte görür.
          AND NOT EXISTS (
                SELECT 1 FROM runs e WHERE e.conversation_id = q.conversation_id AND e.status IN ('queued', 'running')
                  AND (e.created_at, e.id) < (q.created_at, q.id))
          -- Sohbetteki belgeler işlenirken soru bekler.
          AND NOT EXISTS (
                SELECT 1 FROM conversation_documents cd JOIN documents d ON d.id = cd.document_id
                WHERE cd.conversation_id = q.conversation_id AND d.status IN ('queued', 'processing'))
        ORDER BY q.created_at, q.id
        LIMIT 1 FOR UPDATE SKIP LOCKED)
    RETURNING r.id, r.user_id INTO run_id, user_id;
END $$;
