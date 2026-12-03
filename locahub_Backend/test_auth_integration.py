"""Testes de integração: executam contra o banco configurado no .env.

Criam e removem somente uma conta de teste com identificador aleatório.
"""
import unittest
from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy import text

from database import engine
from main import app, hash_token


class AutenticacaoIntegracao(unittest.TestCase):
    def test_login_logout_e_revogacao_persistente(self):
        email = f'locahub-test-{uuid4()}@example.invalid'
        senha = 'SenhaTeste!123'
        conta_id = None
        token = None
        outro_token = None
        try:
            with TestClient(app) as cliente:
                cadastro = cliente.post('/auth/cadastro', json={
                    'nome_conta': 'Conta temporária de teste', 'tipo': 'Individual',
                    'nome': 'Teste', 'email': email, 'senha': senha,
                })
                self.assertEqual(cadastro.status_code, 201, cadastro.text)
                conta_id = cadastro.json()['conta_id']
                self.assertEqual(cliente.post('/auth/login', json={
                    'email': email, 'senha': 'incorreta',
                }).status_code, 401)
                self.assertEqual(cliente.get('/imoveis').status_code, 401)

                def login():
                    resposta = cliente.post('/auth/login', json={'email': email, 'senha': senha})
                    self.assertEqual(resposta.status_code, 200, resposta.text)
                    return resposta.json()['access_token']

                token, outro_token = login(), login()
                self.assertNotEqual(token, outro_token)
                cabecalho = {'Authorization': f'Bearer {token}'}
                outro_cabecalho = {'Authorization': f'Bearer {outro_token}'}
                self.assertEqual(cliente.get('/auth/me', headers=cabecalho).status_code, 200)
                self.assertEqual(cliente.post('/auth/logout', headers=cabecalho).status_code, 200)
                self.assertEqual(cliente.get('/auth/me', headers=cabecalho).status_code, 401)
                self.assertEqual(cliente.get('/imoveis', headers=cabecalho).status_code, 401)
                self.assertEqual(cliente.get('/auth/me', headers=outro_cabecalho).status_code, 200)

            with TestClient(app) as cliente:
                self.assertEqual(cliente.get('/auth/me', headers=cabecalho).status_code, 401)
                self.assertEqual(cliente.get('/auth/me', headers=outro_cabecalho).status_code, 200)
        finally:
            with engine.begin() as conexao:
                if token:
                    conexao.execute(text('DELETE FROM sessoes_revogadas WHERE token_hash = :hash'),
                                    {'hash': hash_token(token)})
                if conta_id:
                    conexao.execute(text('DELETE FROM usuarios WHERE conta_id = :id'), {'id': conta_id})
                    conexao.execute(text('DELETE FROM contas WHERE id = :id'), {'id': conta_id})


if __name__ == '__main__':
    unittest.main()
