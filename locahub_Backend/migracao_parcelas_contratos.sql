-- Gera parcelas para contratos existentes, preservando lançamentos no mesmo mês.
INSERT INTO pagamentos (id, conta_id, contract_id, due_date, amount, status)
SELECT gen_random_uuid()::text, c.conta_id, c.id, datas.vencimento, c.rent, 'Pendente'
FROM contratos c
CROSS JOIN LATERAL generate_series(
    date_trunc('month', c.start_date::timestamp),
    date_trunc('month', c.end_date::timestamp), interval '1 month'
) AS meses(mes)
CROSS JOIN LATERAL (
    SELECT (meses.mes + (LEAST(EXTRACT(day FROM c.start_date)::int,
        EXTRACT(day FROM (meses.mes + interval '1 month - 1 day'))::int) - 1)
        * interval '1 day')::date AS vencimento
) AS datas
WHERE c.status <> 'Encerrado' AND datas.vencimento <= c.end_date
  AND NOT EXISTS (
      SELECT 1 FROM pagamentos p WHERE p.conta_id = c.conta_id AND p.contract_id = c.id
      AND date_trunc('month', p.due_date) = meses.mes
  );
