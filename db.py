"""Conexão com o MySQL e um cache simples para consultas pesadas.

As credenciais vêm de variáveis de ambiente (com os mesmos padrões usados
nos scripts de ingestão do relatório: root/123 em 127.0.0.1).
"""
import os
import time
import threading

import mysql.connector

CONFIG = dict(
    host=os.getenv("DB_HOST", "127.0.0.1"),
    port=int(os.getenv("DB_PORT", "3306")),
    user=os.getenv("DB_USER", "root"),
    password=os.getenv("DB_PASSWORD", "65RWA7yn@"),
    database=os.getenv("DB_NAME", "banco_viagens"),
)


DB_TZ = os.getenv("DB_TZ_OFFSET", "-03:00")


def get_conn():
    conn = mysql.connector.connect(**CONFIG)
    cur = conn.cursor()
    cur.execute("SET time_zone = %s", (DB_TZ,))
    cur.close()
    return conn


def query(sql, params=None):
    """Executa um SELECT e devolve uma lista de dicionários (JSON-friendly)."""
    conn = get_conn()
    try:
        cur = conn.cursor(dictionary=True)
        cur.execute(sql, params or ())
        rows = cur.fetchall()
        cur.close()
        return [_clean(r) for r in rows]
    finally:
        conn.close()


def _clean(row):
    """Converte Decimal/datetime/date em tipos que o jsonify entende."""
    out = {}
    for k, v in row.items():
        if hasattr(v, "isoformat"):
            v = v.isoformat(sep=" ") if hasattr(v, "hour") else v.isoformat()
        elif v.__class__.__name__ == "Decimal":
            v = float(v)
        out[k] = v
    return out



_cache = {}
_lock = threading.Lock()
TTL = int(os.getenv("CACHE_TTL", "3600"))


def cached(key, fn):
    now = time.time()
    with _lock:
        hit = _cache.get(key)
        if hit and now - hit[0] < TTL:
            return hit[1]
    value = fn()
    with _lock:
        _cache[key] = (now, value)
    return value
