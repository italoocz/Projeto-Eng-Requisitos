import os
from datetime import datetime, timedelta, timezone
from pathlib import Path
from uuid import uuid4

import jwt
from dotenv import load_dotenv
from pwdlib import PasswordHash
from fastapi import HTTPException, status

# Carrega as configurações do .env
load_dotenv(Path(__file__).parent / ".env")

SECRET_KEY = os.getenv("JWT_SECRET_KEY")
ALGORITHM = "HS256"
EXPIRE_MINUTES = int(os.getenv("JWT_EXPIRE_MINUTES", "60"))

if not SECRET_KEY or len(SECRET_KEY) < 32:
    raise RuntimeError("Configure uma chave JWT segura no arquivo .env")

# Configuração de proteção das senhas
password_hash = PasswordHash.recommended()


# ==========================================
# 1. PROTEGER SENHA
# ==========================================

def gerar_hash(senha: str):
    return password_hash.hash(senha)


# ==========================================
# 2. VERIFICAR SENHA
# ==========================================

def verificar_senha(senha: str, senha_hash: str):
    return password_hash.verify(senha, senha_hash)


# ==========================================
# 3. GERAR TOKEN DE ACESSO
# ==========================================

def criar_token(usuario_id: str, conta_id: str):

    agora = datetime.now(timezone.utc)

    expiracao = agora + timedelta(
        minutes=EXPIRE_MINUTES
    )

    dados = {
        "sub": usuario_id,
        "conta_id": conta_id,
        "jti": str(uuid4()),
        "iat": agora,
        "exp": expiracao
    }

    return jwt.encode(
        dados,
        SECRET_KEY,
        algorithm=ALGORITHM
    )


# ==========================================
# 4. VALIDAR TOKEN DE ACESSO
# ==========================================

def validar_token(token: str):

    try:
        dados = jwt.decode(
            token,
            SECRET_KEY,
            algorithms=[ALGORITHM],
            options={
                "require": ["sub", "conta_id", "iat", "exp"]
            }
        )

        return dados

    except jwt.ExpiredSignatureError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Sessão expirada. Faça login novamente.",
            headers={"WWW-Authenticate": "Bearer"}
        )

    except jwt.InvalidTokenError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token de acesso inválido.",
            headers={"WWW-Authenticate": "Bearer"}
        )


# ==========================================
# 5. TESTAR AUTENTICAÇÃO
# ==========================================

if __name__ == "__main__":

    senha = "SenhaTeste123"

    senha_protegida = gerar_hash(senha)

    print("Hash da senha gerado com sucesso!")

    print(
        "Senha correta:",
        verificar_senha(senha, senha_protegida)
    )

    print(
        "Senha incorreta:",
        verificar_senha("senhaerrada", senha_protegida)
    )

    token = criar_token(
        "usuario-teste",
        "conta-teste"
    )

    dados = validar_token(token)

    print("Token gerado e validado com sucesso!")
    print("Usuário:", dados["sub"])
    print("Conta:", dados["conta_id"])
