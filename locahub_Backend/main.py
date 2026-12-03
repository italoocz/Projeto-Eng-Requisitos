from datetime import date
from decimal import Decimal
from typing import Literal
from uuid import uuid4
from contextlib import asynccontextmanager
from datetime import datetime, timezone
import hashlib
from calendar import monthrange

import re

from fastapi import FastAPI, HTTPException, Depends
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError, IntegrityError, SQLAlchemyError

from database import engine
from auth import gerar_hash, verificar_senha, criar_token, validar_token


# ==========================================
# 1. CONFIGURAÇÃO DA API
# ==========================================

@asynccontextmanager
async def lifespan(app: FastAPI):
    # A revogação deve sobreviver a reinícios e ser compartilhada por workers.
    with engine.begin() as conexao:
        conexao.execute(text('''
            CREATE TABLE IF NOT EXISTS sessoes_revogadas (
                token_hash CHAR(64) PRIMARY KEY,
                expira_em TIMESTAMPTZ NOT NULL
            )
        '''))
    yield


app = FastAPI(
    title="LocaHub API",
    description="API REST para gestão de aluguéis",
    version="2.1.0",
    lifespan=lifespan
)

# Permite a comunicação com o front-end local.
# Não utilizar essa configuração aberta em produção.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://127.0.0.1:5500", "http://localhost:5500"],
    allow_credentials=False,
    allow_methods=["GET", "POST", "PUT", "DELETE"],
    allow_headers=["*"]
)


# ==========================================
# 2. MODELOS DE DADOS
# ==========================================

class Imovel(BaseModel):
    title: str = Field(min_length=1, max_length=150)
    type: Literal["Residencial", "Comercial"]
    address: str = Field(min_length=1, max_length=255)
    rent: Decimal = Field(ge=0, decimal_places=2)
    status: Literal["Disponível", "Alugado", "Manutenção"]
    owner: str = Field(min_length=1, max_length=150)


class Inquilino(BaseModel):
    name: str = Field(min_length=1, max_length=150)
    email: str = Field(default="", max_length=150)
    phone: str = Field(default="", max_length=30)
    doc: str = Field(min_length=1, max_length=25)
    propertyId: str | None = None


class Contrato(BaseModel):
    propertyId: str
    tenantId: str
    start: date
    end: date
    rent: Decimal = Field(ge=0, decimal_places=2)
    status: Literal["Ativo", "Pendente", "Encerrado"]


class Pagamento(BaseModel):
    contractId: str
    due: date
    amount: Decimal = Field(ge=0, decimal_places=2)
    status: Literal["Pago", "Pendente", "Atrasado"]


class Manutencao(BaseModel):
    propertyId: str
    title: str = Field(min_length=1, max_length=200)
    priority: Literal["Baixa", "Média", "Alta"]
    status: Literal["Aberto", "Em andamento", "Concluído"]
    date: date


# ==========================================
# 3. CONFIGURAÇÃO DAS TABELAS
# ==========================================

# Os nomes abaixo correspondem às tabelas SQL
# que já criamos no pgAdmin.

TABELAS = {
    "imoveis": {
        "table": "imoveis",
        "columns": {
            "title": "title",
            "type": "type",
            "address": "address",
            "rent": "rent",
            "status": "status",
            "owner": "owner"
        }
    },

    "inquilinos": {
        "table": "inquilinos",
        "columns": {
            "name": "name",
            "email": "email",
            "phone": "phone",
            "doc": "doc",
            "propertyId": "property_id"
        }
    },

    "contratos": {
        "table": "contratos",
        "columns": {
            "propertyId": "property_id",
            "tenantId": "tenant_id",
            "start": "start_date",
            "end": "end_date",
            "rent": "rent",
            "status": "status"
        }
    },

    "pagamentos": {
        "table": "pagamentos",
        "columns": {
            "contractId": "contract_id",
            "due": "due_date",
            "amount": "amount",
            "status": "status"
        }
    },

    "manutencoes": {
        "table": "manutencoes",
        "columns": {
            "propertyId": "property_id",
            "title": "title",
            "priority": "priority",
            "status": "status",
            "date": "maintenance_date"
        }
    }
}


# ==========================================
# 4. FUNÇÕES AUXILIARES
# ==========================================

def preparar_resposta(registro, tipo):
    """Converte colunas SQL nos nomes usados pelo front-end."""

    if registro is None:
        return None

    registro = dict(registro)

    colunas = TABELAS[tipo]["columns"]

    resultado = {"id": registro["id"]}

    # O front-end mostra o código curto do imóvel.
    if "codigo" in registro:
        resultado["codigo"] = registro["codigo"]

    for campo_python, campo_sql in colunas.items():
        valor = registro.get(campo_sql)

        if isinstance(valor, Decimal):
            valor = float(valor)

        elif isinstance(valor, date):
            valor = valor.isoformat()

        resultado[campo_python] = valor

    return resultado


def status_calculado(tipo, alias="t"):
    if tipo == "imoveis":
        return f"""CASE
            WHEN {alias}.status = 'Manutenção' THEN 'Manutenção'
            WHEN EXISTS (
                SELECT 1 FROM contratos c
                WHERE c.property_id = {alias}.id AND c.conta_id = {alias}.conta_id
                  AND c.status = 'Ativo'
                  AND CURRENT_DATE BETWEEN c.start_date AND c.end_date
            ) THEN 'Alugado'
            ELSE 'Disponível'
        END"""
    if tipo == "pagamentos":
        return f"""CASE
            WHEN {alias}.status = 'Pago' THEN 'Pago'
            WHEN {alias}.due_date < CURRENT_DATE THEN 'Atrasado'
            ELSE 'Pendente'
        END"""
    return f"{alias}.status"


def campos_consulta(tipo):
    colunas = TABELAS[tipo]['columns'].values()
    campos = ['t.id', 't.conta_id']
    for coluna in colunas:
        if coluna == 'status' and tipo in ('imoveis', 'pagamentos'):
            campos.append(f'{status_calculado(tipo)} AS status')
        else:
            campos.append(f't.{coluna}')
    if tipo == 'imoveis':
        campos.append("'IMO-' || LPAD(t.numero::text, GREATEST(3, LENGTH(t.numero::text)), '0') AS codigo")
    return ', '.join(campos)


def buscar_no_banco(conexao, tipo, id, conta_id):
    """Procura um registro pelo ID."""

    tabela = TABELAS[tipo]["table"]
    campos = campos_consulta(tipo)

    resultado = conexao.execute(
        text(f"SELECT {campos} FROM {tabela} t WHERE t.id = :id AND t.conta_id = :conta_id"),
        {"id": id, "conta_id": conta_id}
    ).mappings().first()

    if resultado is None:
        raise HTTPException(
            status_code=404,
            detail="Registro não encontrado."
        )

    return resultado


def listar(tipo, conta_id):
    """Lista todos os registros de uma tabela."""

    tabela = TABELAS[tipo]["table"]
    campos = campos_consulta(tipo)

    with engine.connect() as conexao:
        registros = conexao.execute(
            text(f"SELECT {campos} FROM {tabela} t WHERE t.conta_id = :conta_id ORDER BY t.id"),
            {"conta_id": conta_id}
        ).mappings().all()

    return [
        preparar_resposta(registro, tipo)
        for registro in registros
    ]


def consultar(tipo, id, conta_id):
    """Consulta um único registro."""

    with engine.connect() as conexao:
        registro = buscar_no_banco(conexao, tipo, id, conta_id)
        return preparar_resposta(registro, tipo)


def verificar_referencia(conexao, tipo, id, conta_id):
    """Confirma que o registro relacionado existe."""

    buscar_no_banco(conexao, tipo, id, conta_id)


def validar_regras(conexao, tipo, dados, conta_id, id_atual=None):
    """Valida relacionamentos e regras de negócio."""

    if tipo == "inquilinos" and dados.propertyId:
        verificar_referencia(conexao, "imoveis", dados.propertyId, conta_id)

    if tipo == "contratos":
        verificar_referencia(
            conexao, "imoveis", dados.propertyId, conta_id
        )

        inquilino = buscar_no_banco(conexao, "inquilinos", dados.tenantId, conta_id)
        if (dados.status != "Encerrado" and inquilino["property_id"]
                and inquilino["property_id"] != dados.propertyId):
            raise HTTPException(400, "O imóvel selecionado é diferente do imóvel vinculado ao inquilino.")

        if dados.end < dados.start:
            raise HTTPException(
                status_code=400,
                detail="A data final deve ser igual ou posterior à inicial."
            )

        if (dados.end.year - dados.start.year) * 12 + dados.end.month - dados.start.month > 1199:
            raise HTTPException(400, "O contrato pode ter no máximo 100 anos.")

        if dados.status == "Ativo":
            conexao.execute(text("SELECT id FROM imoveis WHERE id = :id AND conta_id = :conta_id FOR UPDATE"),
                            {"id": dados.propertyId, "conta_id": conta_id})
            sql = """
                SELECT id
                FROM contratos
                WHERE property_id = :property_id AND conta_id = :conta_id
                  AND status = 'Ativo'
                  AND start_date <= :end_date
                  AND end_date >= :start_date
            """

            parametros = {
                "property_id": dados.propertyId,
                "conta_id": conta_id,
                "start_date": dados.start,
                "end_date": dados.end
            }

            # Ao editar, ignora o próprio contrato.
            if id_atual:
                sql += " AND id <> :id_atual"
                parametros["id_atual"] = id_atual

            sql += " LIMIT 1"

            conflito = conexao.execute(
                text(sql),
                parametros
            ).first()

            if conflito:
                raise HTTPException(
                    status_code=409,
                    detail="Já existe contrato ativo neste período."
                )

    elif tipo == "pagamentos":
        verificar_referencia(
            conexao, "contratos", dados.contractId, conta_id
        )

    elif tipo == "manutencoes":
        verificar_referencia(
            conexao, "imoveis", dados.propertyId, conta_id
        )


def estado_sql(erro):
    """Extrai o SQLSTATE inclusive dos erros retornados pelo pg8000."""
    original = getattr(erro, "orig", erro)
    codigo = getattr(original, "sqlstate", None) or getattr(original, "pgcode", None)
    if codigo:
        return codigo
    for argumento in getattr(original, "args", ()):
        if isinstance(argumento, dict):
            return argumento.get("C")
    return None


def tratar_erro_integridade(erro):
    print("ERRO SQL:", type(erro.orig).__name__)
    print("Código SQL:", estado_sql(erro))
    codigo = estado_sql(erro)
    if codigo == "23503":
        raise HTTPException(409, "Operação impedida: existem registros relacionados ou a referência não existe.") from erro
    if codigo == "23505":
        raise HTTPException(409, "Já existe um registro com este identificador ou documento.") from erro
    if codigo == "23514" or codigo == "23502":
        raise HTTPException(422, "Os dados não atendem às regras do banco.") from erro
    if isinstance(erro, IntegrityError):
        raise HTTPException(409, "Operação impedida por uma restrição do banco.") from erro
    raise HTTPException(500, "Não foi possível concluir a operação no banco.") from erro


def gerar_pagamentos(conexao, contrato_id, conta_id, dados):
    """Cria parcelas ausentes, sem alterar lançamentos já cadastrados."""
    if dados.status == "Encerrado":
        return
    mes = dados.start.year * 12 + dados.start.month - 1
    ultimo = dados.end.year * 12 + dados.end.month - 1
    while mes <= ultimo:
        ano, indice_mes = divmod(mes, 12)
        vencimento = date(ano, indice_mes + 1,
                          min(dados.start.day, monthrange(ano, indice_mes + 1)[1]))
        if vencimento <= dados.end:
            conexao.execute(text('''
                INSERT INTO pagamentos (id, conta_id, contract_id, due_date, amount, status)
                SELECT :id, :conta_id, :contrato_id, :vencimento, :valor, 'Pendente'
                WHERE NOT EXISTS (
                    SELECT 1 FROM pagamentos WHERE conta_id = :conta_id
                    AND contract_id = :contrato_id
                    AND date_trunc('month', due_date) = date_trunc('month', CAST(:vencimento AS date))
                )
            '''), {'id': str(uuid4()), 'conta_id': conta_id, 'contrato_id': contrato_id,
                   'vencimento': vencimento, 'valor': dados.rent})
        mes += 1


def cadastrar(tipo, dados, conta_id):
    """Insere um registro no PostgreSQL."""

    config = TABELAS[tipo]
    tabela = config["table"]
    colunas = config["columns"]

    novo_id = str(uuid4())

    valores = dados.model_dump()

    parametros = {"id": novo_id, "conta_id": conta_id}

    for campo_python, campo_sql in colunas.items():
        parametros[campo_sql] = valores[campo_python]

    nomes = ["id", "conta_id"] + list(colunas.values())

    campos_sql = ", ".join(nomes)
    placeholders = ", ".join(
        f":{nome}" for nome in nomes
    )

    sql = text(
        f"""
        INSERT INTO {tabela} ({campos_sql})
        VALUES ({placeholders})
        """
    )

    try:
        with engine.begin() as conexao:
            validar_regras(conexao, tipo, dados, conta_id)

            conexao.execute(sql, parametros)

            if tipo == "contratos":
                gerar_pagamentos(conexao, novo_id, conta_id, dados)

            registro = buscar_no_banco(
                conexao, tipo, novo_id, conta_id
            )

            return preparar_resposta(registro, tipo)

    except DBAPIError as erro:
        tratar_erro_integridade(erro)


def atualizar(tipo, id, dados, conta_id):
    """Atualiza um registro existente."""

    config = TABELAS[tipo]
    tabela = config["table"]
    colunas = config["columns"]

    valores = dados.model_dump()
    parametros = {"id": id, "conta_id": conta_id}

    for campo_python, campo_sql in colunas.items():
        parametros[campo_sql] = valores[campo_python]

    alteracoes = ", ".join(
        f"{campo} = :{campo}"
        for campo in colunas.values()
    )

    sql = text(
        f"UPDATE {tabela} SET {alteracoes} WHERE id = :id AND conta_id = :conta_id"
    )

    try:
        with engine.begin() as conexao:
            buscar_no_banco(conexao, tipo, id, conta_id)

            if tipo == "contratos":
                conexao.execute(text("SELECT id FROM contratos WHERE id = :id AND conta_id = :conta_id FOR UPDATE"),
                                {"id": id, "conta_id": conta_id})

            validar_regras(
                conexao, tipo, dados, conta_id, id_atual=id
            )

            conexao.execute(sql, parametros)

            if tipo == "contratos":
                gerar_pagamentos(conexao, id, conta_id, dados)

            registro = buscar_no_banco(
                conexao, tipo, id, conta_id
            )

            return preparar_resposta(registro, tipo)

    except DBAPIError as erro:
        tratar_erro_integridade(erro)


def excluir(tipo, id, conta_id):
    """Exclui um registro do PostgreSQL."""

    tabela = TABELAS[tipo]["table"]

    try:
        with engine.begin() as conexao:
            buscar_no_banco(conexao, tipo, id, conta_id)

            conexao.execute(
                text(
                    f"DELETE FROM {tabela} WHERE id = :id AND conta_id = :conta_id"
                ),
                {"id": id, "conta_id": conta_id}
            )

        return {
            "mensagem": "Registro excluído com sucesso."
        }

    except DBAPIError as erro:
        tratar_erro_integridade(erro)


# ==========================================
# 12. CADASTRO E AUTENTICAÇÃO
# ==========================================

class CadastroConta(BaseModel):
    nome_conta: str = Field(min_length=1, max_length=150)
    tipo: Literal['Individual', 'Imobiliaria']
    nome: str = Field(min_length=1, max_length=150)
    email: str = Field(min_length=3, max_length=150)
    senha: str = Field(min_length=8, max_length=128)


class Login(BaseModel):
    email: str = Field(min_length=3, max_length=150)
    senha: str = Field(min_length=1, max_length=128)


bearer = HTTPBearer(auto_error=False)
HASH_FICTICIO = gerar_hash(str(uuid4()))


def normalizar_email(email):
    email = email.strip().lower()
    if not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+', email):
        raise HTTPException(422, 'Informe um e-mail válido.')
    return email


def acesso_negado():
    return HTTPException(401, 'Credenciais inválidas ou conta inativa.',
                         headers={'WWW-Authenticate': 'Bearer'})


def hash_token(token):
    return hashlib.sha256(token.encode('utf-8')).hexdigest()


def usuario_autenticado(credenciais: HTTPAuthorizationCredentials = Depends(bearer)):
    if credenciais is None:
        raise acesso_negado()
    dados = validar_token(credenciais.credentials)
    with engine.connect() as conexao:
        revogado = conexao.execute(text('''
            SELECT 1 FROM sessoes_revogadas WHERE token_hash = :token_hash
        '''), {'token_hash': hash_token(credenciais.credentials)}).first()
        if revogado:
            raise acesso_negado()
        usuario = conexao.execute(text('''
            SELECT u.id, u.conta_id, u.nome, u.email, u.perfil,
                   c.nome AS nome_conta, c.tipo
            FROM usuarios u JOIN contas c ON c.id = u.conta_id
            WHERE u.id = :id AND u.conta_id = :conta_id
              AND u.ativo = TRUE AND c.ativo = TRUE
        '''), {'id': dados['sub'], 'conta_id': dados['conta_id']}).mappings().first()
    if usuario is None:
        raise acesso_negado()
    return dict(usuario)


@app.post('/auth/cadastro', status_code=201)
def cadastrar_conta(dados: CadastroConta):
    email = normalizar_email(dados.email)
    nome = dados.nome.strip()
    nome_conta = dados.nome_conta.strip()
    if not nome or not nome_conta:
        raise HTTPException(422, 'Informe os nomes da conta e do usuário.')
    conta_id = str(uuid4())
    usuario_id = str(uuid4())
    senha_hash = gerar_hash(dados.senha)
    try:
        with engine.begin() as conexao:
            conexao.execute(text('''
                INSERT INTO contas (id, nome, tipo)
                VALUES (:id, :nome, :tipo)
            '''), {'id': conta_id, 'nome': nome_conta, 'tipo': dados.tipo})
            conexao.execute(text('''
                INSERT INTO usuarios (id, conta_id, nome, email, senha_hash, perfil)
                VALUES (:id, :conta_id, :nome, :email, :senha_hash, 'Administrador')
            '''), {'id': usuario_id, 'conta_id': conta_id, 'nome': nome,
                   'email': email, 'senha_hash': senha_hash})
    except DBAPIError as erro:
        if estado_sql(erro) == '23505':
            raise HTTPException(409, 'Já existe uma conta com este e-mail.') from erro
        tratar_erro_integridade(erro)
    return {'mensagem': 'Conta cadastrada com sucesso.', 'conta_id': conta_id,
            'usuario_id': usuario_id, 'nome': nome, 'email': email, 'tipo': dados.tipo}


@app.post('/auth/login')
def login(dados: Login):
    email = dados.email.strip().lower()
    with engine.connect() as conexao:
        usuario = conexao.execute(text('''
            SELECT u.id, u.conta_id, u.senha_hash, u.ativo AS usuario_ativo,
                   c.ativo AS conta_ativa
            FROM usuarios u JOIN contas c ON c.id = u.conta_id
            WHERE LOWER(u.email) = :email
        '''), {'email': email}).mappings().first()
    senha_correta = verificar_senha(dados.senha, usuario['senha_hash'] if usuario else HASH_FICTICIO)
    if not usuario or not senha_correta or not usuario['usuario_ativo'] or not usuario['conta_ativa']:
        raise acesso_negado()
    return {'access_token': criar_token(usuario['id'], usuario['conta_id']),
            'token_type': 'bearer'}


@app.get('/auth/me')
def minha_conta(usuario: dict = Depends(usuario_autenticado)):
    return usuario


@app.post('/auth/logout')
def logout(credenciais: HTTPAuthorizationCredentials = Depends(bearer),
           usuario: dict = Depends(usuario_autenticado)):
    dados = validar_token(credenciais.credentials)
    with engine.begin() as conexao:
        conexao.execute(text('DELETE FROM sessoes_revogadas WHERE expira_em <= CURRENT_TIMESTAMP'))
        conexao.execute(text('''
            INSERT INTO sessoes_revogadas (token_hash, expira_em)
            VALUES (:token_hash, :expira_em)
            ON CONFLICT (token_hash) DO NOTHING
        '''), {'token_hash': hash_token(credenciais.credentials),
               'expira_em': datetime.fromtimestamp(dados['exp'], tz=timezone.utc)})
    return {'mensagem': 'Sessão encerrada com sucesso.'}


# ==========================================
# 5. ROTA INICIAL
# ==========================================

@app.get("/")
def inicio():
    return {
        "sistema": "LocaHub",
        "mensagem": "API conectada ao PostgreSQL",
        "versao": "2.1.0"
    }


# ==========================================
# 6. IMÓVEIS
# ==========================================

@app.get("/imoveis")
def listar_imoveis(usuario: dict = Depends(usuario_autenticado)):
    return listar("imoveis", usuario["conta_id"])


@app.get("/imoveis/{id}")
def consultar_imovel(id: str, usuario: dict = Depends(usuario_autenticado)):
    return consultar("imoveis", id, usuario["conta_id"])


@app.post("/imoveis", status_code=201)
def cadastrar_imovel(imovel: Imovel, usuario: dict = Depends(usuario_autenticado)):
    return cadastrar("imoveis", imovel, usuario["conta_id"])


@app.put("/imoveis/{id}")
def editar_imovel(id: str, imovel: Imovel, usuario: dict = Depends(usuario_autenticado)):
    return atualizar("imoveis", id, imovel, usuario["conta_id"])


@app.delete("/imoveis/{id}")
def excluir_imovel(id: str, usuario: dict = Depends(usuario_autenticado)):
    return excluir("imoveis", id, usuario["conta_id"])


@app.get("/buscar-imovel/{codigo}")
def buscar_imovel_por_codigo(codigo: str, usuario: dict = Depends(usuario_autenticado)):
    """Procura um imóvel pelo código curto."""

    try:
        with engine.connect() as conexao:
            registro = conexao.execute(
                text(f"""SELECT {campos_consulta('imoveis')}
                    FROM imoveis t WHERE t.conta_id = :conta_id
                    AND 'IMO-' || LPAD(t.numero::text, GREATEST(3, LENGTH(t.numero::text)), '0') = :codigo"""),
                {"codigo": codigo, "conta_id": usuario["conta_id"]}
            ).mappings().first()

    except SQLAlchemyError as erro:
        raise HTTPException(
            status_code=500,
            detail=(
                "Não foi possível buscar pelo código. "
                "Verifique a estrutura da tabela imoveis."
            )
        ) from erro

    if registro is None:
        raise HTTPException(
            status_code=404,
            detail="Imóvel não encontrado."
        )

    return preparar_resposta(registro, "imoveis")


# ==========================================
# 7. INQUILINOS
# ==========================================

@app.get("/inquilinos")
def listar_inquilinos(usuario: dict = Depends(usuario_autenticado)):
    return listar("inquilinos", usuario["conta_id"])


@app.get("/inquilinos/{id}")
def consultar_inquilino(id: str, usuario: dict = Depends(usuario_autenticado)):
    return consultar("inquilinos", id, usuario["conta_id"])


@app.post("/inquilinos", status_code=201)
def cadastrar_inquilino(inquilino: Inquilino, usuario: dict = Depends(usuario_autenticado)):
    return cadastrar("inquilinos", inquilino, usuario["conta_id"])


@app.put("/inquilinos/{id}")
def editar_inquilino(id: str, inquilino: Inquilino, usuario: dict = Depends(usuario_autenticado)):
    return atualizar("inquilinos", id, inquilino, usuario["conta_id"])


@app.delete("/inquilinos/{id}")
def excluir_inquilino(id: str, usuario: dict = Depends(usuario_autenticado)):
    return excluir("inquilinos", id, usuario["conta_id"])


# ==========================================
# 8. CONTRATOS
# ==========================================

@app.get("/contratos")
def listar_contratos(usuario: dict = Depends(usuario_autenticado)):
    return listar("contratos", usuario["conta_id"])


@app.get("/contratos/{id}")
def consultar_contrato(id: str, usuario: dict = Depends(usuario_autenticado)):
    return consultar("contratos", id, usuario["conta_id"])


@app.post("/contratos", status_code=201)
def cadastrar_contrato(contrato: Contrato, usuario: dict = Depends(usuario_autenticado)):
    return cadastrar("contratos", contrato, usuario["conta_id"])


@app.put("/contratos/{id}")
def editar_contrato(id: str, contrato: Contrato, usuario: dict = Depends(usuario_autenticado)):
    return atualizar("contratos", id, contrato, usuario["conta_id"])


@app.delete("/contratos/{id}")
def excluir_contrato(id: str, usuario: dict = Depends(usuario_autenticado)):
    return excluir("contratos", id, usuario["conta_id"])


# ==========================================
# 9. PAGAMENTOS
# ==========================================

@app.get("/pagamentos")
def listar_pagamentos(usuario: dict = Depends(usuario_autenticado)):
    return listar("pagamentos", usuario["conta_id"])


@app.get("/pagamentos/{id}")
def consultar_pagamento(id: str, usuario: dict = Depends(usuario_autenticado)):
    return consultar("pagamentos", id, usuario["conta_id"])


@app.post("/pagamentos", status_code=201)
def cadastrar_pagamento(pagamento: Pagamento, usuario: dict = Depends(usuario_autenticado)):
    return cadastrar("pagamentos", pagamento, usuario["conta_id"])


@app.put("/pagamentos/{id}")
def editar_pagamento(id: str, pagamento: Pagamento, usuario: dict = Depends(usuario_autenticado)):
    return atualizar("pagamentos", id, pagamento, usuario["conta_id"])


@app.delete("/pagamentos/{id}")
def excluir_pagamento(id: str, usuario: dict = Depends(usuario_autenticado)):
    return excluir("pagamentos", id, usuario["conta_id"])


# ==========================================
# 10. MANUTENÇÕES
# ==========================================

@app.get("/manutencoes")
def listar_manutencoes(usuario: dict = Depends(usuario_autenticado)):
    return listar("manutencoes", usuario["conta_id"])


@app.get("/manutencoes/{id}")
def consultar_manutencao(id: str, usuario: dict = Depends(usuario_autenticado)):
    return consultar("manutencoes", id, usuario["conta_id"])


@app.post("/manutencoes", status_code=201)
def cadastrar_manutencao(manutencao: Manutencao, usuario: dict = Depends(usuario_autenticado)):
    return cadastrar("manutencoes", manutencao, usuario["conta_id"])


@app.put("/manutencoes/{id}")
def editar_manutencao(id: str, manutencao: Manutencao, usuario: dict = Depends(usuario_autenticado)):
    return atualizar("manutencoes", id, manutencao, usuario["conta_id"])


@app.delete("/manutencoes/{id}")
def excluir_manutencao(id: str, usuario: dict = Depends(usuario_autenticado)):
    return excluir("manutencoes", id, usuario["conta_id"])


# ==========================================
# 11. DASHBOARD
# ==========================================

@app.get("/dashboard")
def dashboard(usuario: dict = Depends(usuario_autenticado)):
    parametros = {"conta_id": usuario["conta_id"]}

    with engine.connect() as conexao:

        total_imoveis = conexao.execute(
            text("SELECT COUNT(*) FROM imoveis WHERE conta_id = :conta_id"), parametros
        ).scalar_one()

        imoveis_alugados = conexao.execute(
            text(f"""
                SELECT COUNT(*)
                FROM imoveis t
                WHERE t.conta_id = :conta_id AND ({status_calculado('imoveis')}) = 'Alugado'
            """), parametros
        ).scalar_one()

        contratos_ativos = conexao.execute(
            text("""
                SELECT COUNT(*)
                FROM contratos
                WHERE conta_id = :conta_id AND status = 'Ativo'
            """), parametros
        ).scalar_one()

        receita = conexao.execute(
            text("""
                SELECT COALESCE(SUM(rent), 0)
                FROM contratos
                WHERE conta_id = :conta_id AND status = 'Ativo'
            """), parametros
        ).scalar_one()

        recebidos = conexao.execute(
            text("""
                SELECT COALESCE(SUM(amount), 0)
                FROM pagamentos
                WHERE conta_id = :conta_id AND status = 'Pago'
            """), parametros
        ).scalar_one()

        atrasados = conexao.execute(
            text(f"""
                SELECT COUNT(*)
                FROM pagamentos t
                WHERE t.conta_id = :conta_id AND ({status_calculado('pagamentos')}) = 'Atrasado'
            """), parametros
        ).scalar_one()

    return {
        "total_imoveis": total_imoveis,
        "imoveis_alugados": imoveis_alugados,
        "contratos_ativos": contratos_ativos,
        "receita_mensal_contratada": float(receita),
        "total_pagamentos_recebidos": float(recebidos),
        "pagamentos_atrasados": atrasados
    }

