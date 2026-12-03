# LocaHub — Sistema de Gestão de Aluguéis

Plataforma web para gestão de locações residenciais e comerciais: imóveis, inquilinos, contratos, pagamentos e manutenções, com painel, relatórios e acesso autenticado por conta.

Projeto da disciplina de Engenharia de Software — Ciência da Computação, 3º período (Faculdade Católica da Paraíba), orientado pelo Prof. José Pereira de Souza Neto.

**Equipe:** Gabriel Lacerda Alves, Gabriel Rodrigues Lacerda, José Ítalo Araújo Barroso, Maria Alice Rocha e Stenio de Oliveira Lira.

Este README documenta a instalação, os fluxos implementados, os testes e as limitações da versão presente nesta pasta. A documentação acadêmica de requisitos e diagramas não está incluída.

## Tecnologias

| Camada | Tecnologia |
| --- | --- |
| Front-end | HTML, CSS e JavaScript (fetch) |
| Back-end | Python 3.13, FastAPI, Pydantic, Uvicorn |
| Banco de dados | PostgreSQL |
| Acesso ao banco | SQLAlchemy + pg8000 |
| Segurança | JWT (PyJWT) e hash de senha Argon2 (pwdlib) |

## Estrutura

```
eng_soft/
├── locahub_Backend/
│   ├── main.py                       # API REST, modelos e regras de negócio
│   ├── auth.py                       # hash de senha e tokens JWT
│   ├── database.py                   # conexão com o PostgreSQL
│   ├── schema.sql                    # criação das tabelas
│   ├── migracao_doc_por_conta.sql    # só para bancos criados antes desta versão
│   ├── migracao_inquilino_imovel.sql
│   ├── migracao_parcelas_contratos.sql
│   ├── requirements.txt
│   ├── .env.example                  # modelo das configurações
│   ├── test_auth_integration.py
│   ├── test_status_integracao.py
│   └── test_schema_integracao.py
└── locahub_Frontend/
    ├── index.html  login.html  cadastro.html
    ├── style.css
    └── script.js  api.js  sessao.js
```

## Requisitos

- Python 3.13
- PostgreSQL (com pgAdmin 4 ou `psql`)
- Navegador e VS Code com a extensão Live Server (ou qualquer servidor estático na porta 5500)

## Como executar

### 1. Criar o banco de dados

Crie um banco vazio chamado `locahub` e execute nele o script `locahub_Backend/schema.sql` (pelo Query Tool do pgAdmin ou com `psql`):

```
psql -U postgres -c "CREATE DATABASE locahub;"
psql -U postgres -d locahub -f locahub_Backend/schema.sql
```

Se o banco já existia antes do vínculo entre inquilino e imóvel, execute `locahub_Backend/migracao_inquilino_imovel.sql` pelo Query Tool ou com `psql -U postgres -d locahub -f locahub_Backend/migracao_inquilino_imovel.sql`. Depois, edite os inquilinos existentes para escolher seus imóveis. Os contratos anteriores são preservados.

Para bancos antigos com documento de inquilino único entre todas as contas, execute `locahub_Backend/migracao_doc_por_conta.sql`. Em um banco novo, o `schema.sql` já inclui essa regra.

Ao cadastrar um inquilino, selecione um imóvel da conta. Ao selecionar esse inquilino em um contrato, o imóvel vinculado é preenchido automaticamente. O contrato continua sendo cadastrado separadamente, com datas e demais condições.

Contratos ativos ou pendentes geram pagamentos mensais desde a data inicial até a data final, inclusive. Se um mês não tiver o dia inicial, o vencimento será no último dia do mês. O valor inicial vem do contrato, preenchido a partir do imóvel e editável. Ao editar um contrato, parcelas já existentes são preservadas e parcelas ausentes dentro do novo período são criadas; alterações de valor, período ou encerramento não modificam nem removem parcelas existentes, que podem ser ajustadas no financeiro. Para gerar parcelas ausentes de contratos anteriores, execute `migracao_parcelas_contratos.sql` uma vez no banco. O script preserva pagamentos já cadastrados no mesmo mês.

O financeiro abre no mês atual e exibe apenas os pagamentos com vencimento naquele mês. Use o seletor de mês para consultar ou ajustar lançamentos de outros meses, inclusive atrasos antigos. A lista e os status são atualizados automaticamente na mudança de dia enquanto a aplicação estiver aberta.

### 2. Configurar o ambiente

Dentro de `locahub_Backend`, copie `.env.example` para `.env` e preencha:

```
DB_HOST=localhost
DB_PORT=5432
DB_NAME=locahub
DB_USER=postgres
DB_PASSWORD=<senha do seu PostgreSQL>
JWT_SECRET_KEY=<chave aleatória com pelo menos 32 caracteres>
JWT_EXPIRE_MINUTES=60
```

Para gerar uma chave aleatória:

```
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

O arquivo `.env` contém credenciais e **não deve ser enviado ao repositório nem ao professor** (já está no `.gitignore`).

### 3. Instalar as dependências e iniciar a API

Dentro de `locahub_Backend`:

```
python -m venv .venv
.venv\Scripts\activate          # Windows
# source .venv/bin/activate     # Linux / macOS
pip install -r requirements.txt
uvicorn main:app --port 8000
```

A API fica em `http://127.0.0.1:8000`, e a documentação interativa (Swagger) em `http://127.0.0.1:8000/docs`.

### 4. Abrir o front-end

Abra a pasta `locahub_Frontend` no VS Code e inicie o **Live Server** em `login.html`, que precisa ficar na porta **5500**. O CORS da API aceita apenas `http://127.0.0.1:5500` e `http://localhost:5500`.

Na primeira vez, use **Cadastro** para criar uma conta (individual ou imobiliária) e depois faça login.

## Testes automatizados

Os testes são de integração e usam o banco configurado no `.env`. Cada teste cria contas temporárias, com e-mails `@example.invalid`, e remove os dados ao terminar. Dentro de `locahub_Backend`, com o ambiente virtual ativo:

```
python -m unittest -v
```

Cobertura atual:

- `test_auth_integration.py`: cadastro, login, senha incorreta, logout e revogação persistente do token.
- `test_status_integracao.py`: ocupação por vigência e manutenção, isolamento entre contas, pagamentos atrasados, pendentes e pagos, e painel.
- `test_schema_integracao.py`: criação do esquema e execução repetida das migrações em uma transação revertida; exige permissão de criar esquema no banco de teste.

Para verificar o filtro mensal da tela financeira sem dependências adicionais, execute `node locahub_Frontend/test_financeiro.cjs` a partir da pasta raiz (requer Node.js).

## Principais rotas da API

| Recurso | Rotas |
| --- | --- |
| Autenticação | `POST /auth/cadastro`, `POST /auth/login`, `GET /auth/me`, `POST /auth/logout` |
| Imóveis | `GET/POST /imoveis`, `GET/PUT/DELETE /imoveis/{id}`, `GET /buscar-imovel/{codigo}` |
| Inquilinos | `GET/POST /inquilinos`, `GET/PUT/DELETE /inquilinos/{id}` |
| Contratos | `GET/POST /contratos`, `GET/PUT/DELETE /contratos/{id}` |
| Pagamentos | `GET/POST /pagamentos`, `GET/PUT/DELETE /pagamentos/{id}` |
| Manutenções | `GET/POST /manutencoes`, `GET/PUT/DELETE /manutencoes/{id}` |
| Painel | `GET /dashboard` |

Todas as rotas, exceto cadastro e login, exigem o cabeçalho `Authorization: Bearer <token>`, e cada conta só enxerga os próprios dados.

## Limitações conhecidas

- Execução apenas em ambiente local, com dados fictícios.
- Proprietário do imóvel é um campo de texto, sem cadastro independente.
- Pagamento parcial, despesas, repasses, planos, IA, permissões internas e portal do inquilino não foram implementados.
- O painel calcula contratos ativos e receita pelo status cadastrado do contrato.
- Não foram executados testes de carga nem de responsividade em celular.
- Parcelas futuras existentes não são removidas ou atualizadas automaticamente quando um contrato é encerrado ou modificado; confira e ajuste os lançamentos no financeiro.

