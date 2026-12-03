-- Permite que contas diferentes cadastrem o mesmo documento de inquilino.
-- Execute uma vez no banco existente.
DO $$
DECLARE restricao record;
BEGIN
    FOR restricao IN
        SELECT conname FROM pg_constraint
        WHERE conrelid = 'inquilinos'::regclass AND contype = 'u'
          AND pg_get_constraintdef(oid) = 'UNIQUE (doc)'
    LOOP
        EXECUTE format('ALTER TABLE inquilinos DROP CONSTRAINT %I', restricao.conname);
    END LOOP;
END $$;
CREATE UNIQUE INDEX IF NOT EXISTS idx_inquilinos_conta_doc ON inquilinos (conta_id, doc);
