# database.py
# Conexion con PostgreSQL. Soporta variables sueltas (local) o la
# cadena completa DATABASE_URL que da Render.

import os
import psycopg


def get_connection():
    """Devuelve una conexion nueva a la base del inventario."""
    url = os.getenv("DATABASE_URL")
    if url:
        return psycopg.connect(url)

    return psycopg.connect(
        host=os.getenv("DB_HOST", "localhost"),
        port=os.getenv("DB_PORT", "5432"),
        dbname=os.getenv("DB_NAME", "inventario_db"),
        user=os.getenv("DB_USER", "postgres"),
        password=os.getenv("DB_PASSWORD", "Alan123"),
    )
