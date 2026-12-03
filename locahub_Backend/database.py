import os

from pathlib import Path
from dotenv import load_dotenv
from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL

# Carrega as configurações do arquivo .env
load_dotenv(
    Path(__file__).parent / ".env",
    override=True
)

# Configura a conexão com o PostgreSQL
DATABASE_URL = URL.create(
    drivername="postgresql+pg8000",
    username=os.getenv("DB_USER", "postgres"),
    password=os.getenv("DB_PASSWORD"),
    host=os.getenv("DB_HOST", "localhost"),
    port=int(os.getenv("DB_PORT", "5432")),
    database=os.getenv("DB_NAME", "locahub"),
)

# Cria o mecanismo de conexão
engine = create_engine(
    DATABASE_URL,
    pool_pre_ping=True
)

# Função para testar a conexão
def testar_conexao():
    try:
        with engine.connect() as conexao:
            resultado = conexao.execute(
                text("SELECT current_database()")
            ).scalar()

            print("Driver utilizado:", engine.driver)
            print("Conexão realizada com sucesso!")
            print("Banco conectado:", resultado)

    except Exception as erro:
        print("Erro ao conectar ao PostgreSQL:")
        print(erro)


if __name__ == "__main__":
    testar_conexao()