-- Execute uma vez no banco existente, antes de atualizar a API.
-- Os inquilinos já cadastrados permanecem sem imóvel até serem editados.
ALTER TABLE inquilinos ADD COLUMN IF NOT EXISTS property_id varchar(36);

DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_constraint
                   WHERE conname = 'inquilinos_imovel_conta_fk'
                     AND conrelid = 'inquilinos'::regclass) THEN
        ALTER TABLE inquilinos ADD CONSTRAINT inquilinos_imovel_conta_fk
            FOREIGN KEY (property_id, conta_id) REFERENCES imoveis(id, conta_id);
    END IF;
END $$;
