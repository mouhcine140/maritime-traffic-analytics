
import os
import psycopg
from psycopg.rows import dict_row


def query(sql, params=(), one=False):
    with psycopg.connect(
        host=os.getenv("DB_HOST", "db"),
        port=5432,
        dbname=os.getenv("POSTGRES_DB", "maritime"),
        user=os.getenv("POSTGRES_USER", "maritime"),
        password=os.environ["POSTGRES_PASSWORD"],
        connect_timeout=5,
        row_factory=dict_row
    ) as connection:
        with connection.cursor() as cursor:
            cursor.execute(sql, params)

            if one:
                return cursor.fetchone()

            return cursor.fetchall()
