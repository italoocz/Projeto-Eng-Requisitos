"""Cenários de ocupação e vencimento no PostgreSQL configurado no .env."""
import unittest
from datetime import timedelta
from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy import text

from database import engine
from main import app


class StatusIntegracao(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)
        self.client.__enter__()
        self.contas = []
        with engine.connect() as conexao:
            self.hoje = conexao.execute(text('SELECT CURRENT_DATE')).scalar_one()

    def tearDown(self):
        try:
            with engine.begin() as conexao:
                for conta in self.contas:
                    for tabela in ('manutencoes', 'pagamentos', 'contratos', 'inquilinos', 'imoveis', 'usuarios'):
                        conexao.execute(text(f'DELETE FROM {tabela} WHERE conta_id = :id'), {'id': conta})
                    conexao.execute(text('DELETE FROM contas WHERE id = :id'), {'id': conta})
        finally:
            self.client.__exit__(None, None, None)

    def conta(self):
        chave = uuid4().hex
        email = f'teste-status-{chave}@example.invalid'
        senha = 'SenhaTeste!123'
        resposta = self.client.post('/auth/cadastro', json={'nome_conta': 'Teste', 'tipo': 'Individual',
                                    'nome': 'Teste', 'email': email, 'senha': senha})
        self.assertEqual(resposta.status_code, 201, resposta.text)
        self.contas.append(resposta.json()['conta_id'])
        login = self.client.post('/auth/login', json={'email': email, 'senha': senha})
        self.assertEqual(login.status_code, 200, login.text)
        return {'Authorization': 'Bearer ' + login.json()['access_token']}

    def requisicao(self, metodo, caminho, headers, dados=None, esperado=200):
        resposta = self.client.request(metodo, caminho, headers=headers, json=dados)
        self.assertEqual(resposta.status_code, esperado, resposta.text)
        return resposta.json()

    def test_ocupacao_vigencia_manutencao_e_isolamento(self):
        h, outra = self.conta(), self.conta()
        imovel = {'title': 'Imóvel teste', 'type': 'Residencial', 'address': 'Rua teste',
                  'rent': 1000, 'status': 'Disponível', 'owner': 'Teste'}
        a = self.requisicao('POST', '/imoveis', h, imovel, 201)
        b = self.requisicao('POST', '/imoveis', h, {**imovel, 'title': 'Segundo imóvel'}, 201)
        tenant = self.requisicao('POST', '/inquilinos', h, {'name': 'Teste', 'email': '',
                                  'phone': '', 'doc': uuid4().hex[:20]}, 201)
        contrato = {'propertyId': a['id'], 'tenantId': tenant['id'], 'start': str(self.hoje),
                    'end': str(self.hoje), 'rent': 1000, 'status': 'Ativo'}
        c = self.requisicao('POST', '/contratos', h, contrato, 201)
        self.assertEqual(self.requisicao('GET', '/imoveis/'+a['id'], h)['status'], 'Alugado')
        self.assertEqual(self.requisicao('GET', '/buscar-imovel/'+a['codigo'], h)['status'], 'Alugado')
        self.assertEqual(self.requisicao('GET', '/dashboard', h)['imoveis_alugados'], 1)
        self.assertEqual(self.requisicao('GET', '/imoveis/'+a['id'], outra, esperado=404)['detail'], 'Registro não encontrado.')
        self.requisicao('PUT', '/imoveis/'+a['id'], h, {**imovel, 'status': 'Manutenção'})
        self.assertEqual(self.requisicao('GET', '/imoveis/'+a['id'], h)['status'], 'Manutenção')
        self.assertEqual(self.requisicao('GET', '/dashboard', h)['imoveis_alugados'], 0)
        self.requisicao('PUT', '/imoveis/'+a['id'], h, imovel)
        self.requisicao('PUT', '/contratos/'+c['id'], h, {**contrato, 'propertyId': b['id']})
        self.assertEqual(self.requisicao('GET', '/imoveis/'+a['id'], h)['status'], 'Disponível')
        self.assertEqual(self.requisicao('GET', '/imoveis/'+b['id'], h)['status'], 'Alugado')
        futuro = str(self.hoje + timedelta(days=1))
        self.requisicao('PUT', '/contratos/'+c['id'], h, {**contrato, 'propertyId': b['id'], 'start': futuro, 'end': futuro})
        self.assertEqual(self.requisicao('GET', '/imoveis/'+b['id'], h)['status'], 'Disponível')
        self.requisicao('PUT', '/contratos/'+c['id'], h, {**contrato, 'propertyId': b['id'], 'status': 'Encerrado'})
        self.assertEqual(self.requisicao('GET', '/imoveis/'+b['id'], h)['status'], 'Disponível')
        for pagamento in self.requisicao('GET', '/pagamentos', h):
            self.requisicao('DELETE', '/pagamentos/'+pagamento['id'], h)
        self.requisicao('DELETE', '/contratos/'+c['id'], h)

    def test_pagamento_vencido_hoje_futuro_e_pago(self):
        h = self.conta()
        imovel = self.requisicao('POST', '/imoveis', h, {'title': 'Teste', 'type': 'Residencial',
                                  'address': 'Rua', 'rent': 1, 'status': 'Disponível', 'owner': 'Teste'}, 201)
        tenant = self.requisicao('POST', '/inquilinos', h, {'name': 'Teste', 'doc': uuid4().hex[:20]}, 201)
        contrato = self.requisicao('POST', '/contratos', h, {'propertyId': imovel['id'], 'tenantId': tenant['id'],
                                   'start': str(self.hoje), 'end': str(self.hoje), 'rent': 1, 'status': 'Ativo'}, 201)
        pagamento = {'contractId': contrato['id'], 'due': str(self.hoje - timedelta(days=1)),
                     'amount': 1, 'status': 'Pendente'}
        p = self.requisicao('POST', '/pagamentos', h, pagamento, 201)
        self.assertEqual(p['status'], 'Atrasado')
        pagamentos = self.requisicao('GET', '/pagamentos', h)
        self.assertEqual(next(item for item in pagamentos if item['id'] == p['id'])['status'], 'Atrasado')
        self.assertEqual(self.requisicao('GET', '/dashboard', h)['pagamentos_atrasados'], 1)
        self.assertEqual(self.requisicao('PUT', '/pagamentos/'+p['id'], h, {**pagamento, 'status': 'Pago'})['status'], 'Pago')
        self.assertEqual(self.requisicao('GET', '/dashboard', h)['pagamentos_atrasados'], 0)
        for dia in (self.hoje, self.hoje + timedelta(days=1)):
            atual = self.requisicao('PUT', '/pagamentos/'+p['id'], h, {**pagamento, 'due': str(dia), 'status': 'Pendente'})
            self.assertEqual(atual['status'], 'Pendente')

    def test_vinculo_inquilino_imovel_e_contrato(self):
        h, outra = self.conta(), self.conta()
        dados_imovel = {'title': 'Casa', 'type': 'Residencial', 'address': 'Rua',
                        'rent': 100, 'status': 'Disponível', 'owner': 'Teste'}
        imovel = self.requisicao('POST', '/imoveis', h, dados_imovel, 201)
        outro = self.requisicao('POST', '/imoveis', h, dados_imovel, 201)
        externo = self.requisicao('POST', '/imoveis', outra, dados_imovel, 201)
        dados = {'name': 'Teste', 'doc': uuid4().hex[:20], 'propertyId': imovel['id']}
        self.requisicao('POST', '/inquilinos', h, {**dados, 'propertyId': externo['id']}, 404)
        tenant = self.requisicao('POST', '/inquilinos', h, dados, 201)
        self.assertEqual(self.requisicao('GET', '/inquilinos', h)[0]['propertyId'], imovel['id'])
        contrato = {'propertyId': outro['id'], 'tenantId': tenant['id'],
                    'start': str(self.hoje), 'end': str(self.hoje), 'rent': 100, 'status': 'Pendente'}
        self.requisicao('POST', '/contratos', h, contrato, 400)
        self.requisicao('POST', '/contratos', h, {**contrato, 'propertyId': imovel['id']}, 201)

    def test_parcelas_mensais_e_preservacao(self):
        h = self.conta()
        imovel = self.requisicao('POST', '/imoveis', h, {'title': 'Casa', 'type': 'Residencial',
            'address': 'Rua', 'rent': 900, 'status': 'Disponível', 'owner': 'Teste'}, 201)
        tenant = self.requisicao('POST', '/inquilinos', h, {'name': 'Teste',
            'doc': uuid4().hex[:20], 'propertyId': imovel['id']}, 201)
        dados = {'propertyId': imovel['id'], 'tenantId': tenant['id'], 'start': '2024-01-31',
                 'end': '2024-04-30', 'rent': 900, 'status': 'Pendente'}
        contrato = self.requisicao('POST', '/contratos', h, dados, 201)
        pagamentos = self.requisicao('GET', '/pagamentos', h)
        self.assertEqual(sorted(p['due'] for p in pagamentos),
                         ['2024-01-31', '2024-02-29', '2024-03-31', '2024-04-30'])
        self.assertTrue(all(p['amount'] == 900 for p in pagamentos))
        self.requisicao('PUT', '/contratos/'+contrato['id'], h, {**dados, 'end': '2024-05-31', 'rent': 1000})
        pagamentos = self.requisicao('GET', '/pagamentos', h)
        self.assertEqual(len(pagamentos), 5)
        self.assertEqual(next(p for p in pagamentos if p['due'] == '2024-05-31')['amount'], 1000)
        self.assertEqual(next(p for p in pagamentos if p['due'] == '2024-02-29')['amount'], 900)


if __name__ == '__main__':
    unittest.main()
