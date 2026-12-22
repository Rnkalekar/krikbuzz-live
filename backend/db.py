import os

import psycopg
from dotenv import load_dotenv
from psycopg.types.json import Jsonb

load_dotenv()
URL = os.environ["DATABASE_URL"]
conn = None


def run(sql, params=None):
    global conn
    for attempt in (1, 2):  
        try:
            if conn is None or conn.closed:
                conn = psycopg.connect(URL, autocommit=True)
            return conn.execute(sql, params)
        except psycopg.OperationalError:
            if attempt == 2:
                raise


def init_db():
    run("CREATE TABLE IF NOT EXISTS balls (seq INTEGER PRIMARY KEY, data JSONB NOT NULL)")
    run("ALTER TABLE balls ENABLE ROW LEVEL SECURITY")
    run("""CREATE TABLE IF NOT EXISTS users (
        id SERIAL PRIMARY KEY, email TEXT UNIQUE NOT NULL, name TEXT NOT NULL,
        password TEXT NOT NULL, role TEXT NOT NULL DEFAULT 'fan')""")
    run("ALTER TABLE users ENABLE ROW LEVEL SECURITY")


def save_ball(ball):
    run("INSERT INTO balls (seq, data) VALUES (%s, %s) ON CONFLICT DO NOTHING",
        (ball["seq"], Jsonb(ball)))
    run("DELETE FROM balls WHERE seq <= %s", (ball["seq"] - 5000,))


def load_balls():
    return [row[0] for row in run("SELECT data FROM balls ORDER BY seq").fetchall()]
