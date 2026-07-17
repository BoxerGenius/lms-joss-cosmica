import os
from dotenv import load_dotenv
from psycopg2 import connect
from psycopg2.extras import RealDictCursor

# Cargar las variables del archivo .env
load_dotenv()


def get_db_connection():
    # Establece la conexión pasando el usuario con el tenant integrado directamente
    conn = connect(
        host=os.getenv("DB_HOST"),
        port=os.getenv("DB_PORT"),
        database=os.getenv("DB_NAME"),
        user=os.getenv("DB_USER"),
        password=os.getenv("DB_PASS"),
        cursor_factory=RealDictCursor
    )
    return conn
