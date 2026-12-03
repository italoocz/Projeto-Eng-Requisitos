"""Verifica o esquema novo e as migrações em uma transação revertida."""
import unittest
from pathlib import Path
from uuid import uuid4

from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from database import engine


class SchemaIntegracao(unittest.TestCase):
    def test_schema_e_migracoes(self):
        pasta = Path(__file__).parent
        with engine.connect() as conexao:
            transacao = conexao.begin()
            try:
                schema = 'teste_' + uuid4().hex
                conexao.exec_driver_sql(f'CREATE SCHEMA {schema}')
                conexao.exec_driver_sql(f'SET LOCAL search_path TO {schema}, public')
                conexao.exec_driver_sql((pasta / 'schema.sql').read_text(encoding='utf-8'))
                for arquivo in ('migracao_doc_por_conta.sql', 'migracao_inquilino_imovel.sql',
                                'migracao_parcelas_contratos.sql'):
                    sql = (pasta / arquivo).read_text(encoding='utf-8')
                    conexao.exec_driver_sql(sql)
                    conexao.exec_driver_sql(sql)
                conexao.execute(text("INSERT INTO contas (id, nome, tipo) VALUES "
                                      "('a', 'A', 'Individual'), ('b', 'B', 'Individual')"))
                conexao.execute(text("INSERT INTO inquilinos (id, conta_id, name, doc) VALUES "
                                      "('1', 'a', 'Um', '123'), ('2', 'b', 'Dois', '123')"))
                with self.assertRaises(IntegrityError):
                    with conexao.begin_nested():
                        conexao.execute(text("INSERT INTO inquilinos (id, conta_id, name, doc) "
                                             "VALUES ('3', 'a', 'Três', '123')"))
            finally:
                transacao.rollback()
