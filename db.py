
import os
import time
import threading
import pickle
import mysql.connector

CONFIG = dict(
    host=os.getenv("DB_HOST", "127.0.0.1"),
    port=int(os.getenv("DB_PORT", "3306")),
    user=os.getenv("DB_USER", "root"),
    password=os.getenv("DB_PASSWORD", "senha"),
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
CACHE_FILE = os.getenv("CACHE_FILE", os.path.join(os.path.dirname(__file__), "cache.pkl"))


def _carregar():
    try:
        with open(CACHE_FILE, "rb") as f:
            dados = pickle.load(f)
    except Exception:
        return {}
    agora = time.time()
    return {k: v for k, v in dados.items() if agora - v[0] < TTL}


def _salvar():
    tmp = CACHE_FILE + ".tmp"
    with open(tmp, "wb") as f:
        pickle.dump(_cache, f)
   
    os.replace(tmp, CACHE_FILE)


_cache.update(_carregar())


def cached(key, fn):
    now = time.time()
    with _lock:
        hit = _cache.get(key)
        if hit and now - hit[0] < TTL:
            return hit[1]
    value = fn()
    with _lock:
        _cache[key] = (now, value)
        try:
            _salvar()
        except OSError:
            pass 
    return value