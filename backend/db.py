import os

import mysql.connector
from mysql.connector import pooling
from dotenv import load_dotenv

load_dotenv()

_pool = None


def conn():
    global _pool

    if _pool is None:
        _pool = pooling.MySQLConnectionPool(
            pool_name="medistation",
            pool_size=5,
            host=os.getenv("MYSQL_HOST", "127.0.0.1"),
            port=int(os.getenv("MYSQL_PORT", "3306")),
            user=os.getenv("MYSQL_USER", "root"),
            password=os.getenv("MYSQL_PASSWORD", "root"),
            database=os.getenv(
                "MYSQL_DATABASE",
                "medistation_whatsapp"
            )
        )

    return _pool.get_connection()


def all_rows(sql, args=()):
    connection = conn()
    cursor = connection.cursor(dictionary=True)

    try:
        cursor.execute(sql, args)
        return cursor.fetchall()

    finally:
        cursor.close()
        connection.close()