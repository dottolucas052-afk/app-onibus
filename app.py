"""Aplicação Web (Flask) para explorar os dados de GPS dos ônibus do Rio.

Rodar:  python app.py   ->  http://127.0.0.1:5000
Cada rota /api/qN executa a consulta N da Parte 3 do relatório.
"""
from datetime import datetime

from flask import Flask, jsonify, render_template, request

import queries as Q
from db import cached, query

app = Flask(__name__)


def arg_str(name, default=None):
    v = request.args.get(name, "").strip()
    return v if v else default


def arg_int(name, default=None, lo=None, hi=None):
    v = request.args.get(name)
    if v in (None, ""):
        return default
    try:
        n = int(v)
    except ValueError:
        raise ValueError(f"Parâmetro '{name}' deve ser inteiro")
    if lo is not None:
        n = max(lo, n)
    if hi is not None:
        n = min(hi, n)
    return n


def arg_float(name, default=None):
    v = request.args.get(name)
    if v in (None, ""):
        if default is None:
            raise ValueError(f"Parâmetro '{name}' é obrigatório")
        return default
    try:
        return float(v)
    except ValueError:
        raise ValueError(f"Parâmetro '{name}' deve ser numérico")


@app.errorhandler(ValueError)
def bad_request(e):
    return jsonify(error=str(e)), 400


@app.errorhandler(Exception)
def server_error(e):
    return jsonify(error=f"{type(e).__name__}: {e}"), 500


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/api/meta")
def meta():
    def build():
        info = {}
        for sql in (Q.META_PONTOS, Q.META_PERIODO, Q.META_CONTAGENS):
            info.update(query(sql)[0])
      
        try:
            info.update(query(Q.META_VEL)[0])
            info["tem_velocidade"] = True
        except Exception:
            info["pontos_velocidade"] = 0
            info["tem_velocidade"] = False
        servicos = {}
        for r in query(Q.META_SERVICOS):
            servicos.setdefault(r["Id_servico"], []).append(r["Sentido"])
        info["mapa_servicos"] = servicos  
        return info

    return jsonify(cached("meta", build))


@app.route("/api/q1")
def q1():
    servico = arg_str("servico")
    if not servico:
        raise ValueError("Escolha um serviço")
    sentido = arg_int("sentido")
    h0 = arg_int("h_ini", 10, 0, 23)
    h1 = arg_int("h_fim", 12, 0, 23)
    dia = arg_str("dia")
    rows = query(Q.Q1, (servico, sentido, sentido, h0, h1, dia, dia))
    return jsonify(rows=rows)


@app.route("/api/q2")
def q2():
    servico = arg_str("servico")
    if not servico:
        raise ValueError("Escolha um serviço")
    sentido = arg_int("sentido")
    return jsonify(rows=query(Q.Q2, (servico, sentido, sentido)))


@app.route("/api/q3")
def q3():
    servico = arg_str("servico")
    hora = arg_int("hora", None, 0, 23)
    limite = arg_int("limite", 100, 1, 1000)
    key = ("q3", servico, hora, limite)

    def build():
        rows = query(Q.Q3, (servico, servico, hora, hora, limite))
        return dict(rows=rows, media_global=query(Q.Q3_GLOBAL)[0]["media_global"])

    return jsonify(cached(key, build))


@app.route("/api/q4")
def q4():
    minimo = arg_int("min_leituras", 30, 1)
    limite = arg_int("limite", 200, 1, 2000)
    h0 = arg_int("h_ini", 0, 0, 23)
    h1 = arg_int("h_fim", 23, 0, 23)
    d0, d1 = arg_str("dia_ini"), arg_str("dia_fim")
    for d in (d0, d1):
        if d:
            datetime.strptime(d, "%Y-%m-%d")  # valida o formato
    params = (h0, h1, d0, d0, d1, d1, minimo, limite)
    rows = cached(("q4", *params), lambda: query(Q.q4_sql(h0, h1), params))
    return jsonify(rows=rows)


@app.route("/api/q5")
def q5():
    sv = arg_str("servico")
    rows = cached(("q5", sv), lambda: query(Q.q5_sql(bool(sv)), (sv, sv)))
    return jsonify(rows=rows)


@app.route("/api/q6")
def q6():
    servico = arg_str("servico")
    if not servico:
        raise ValueError("Escolha um serviço")
    sentido = arg_int("sentido")
    return jsonify(rows=query(Q.Q6, (servico, sentido, sentido)))


@app.route("/api/q7")
def q7():
    raio = arg_int("raio", 500, 0, 5000)
    limite = arg_int("limite", 20, 1, 200)
    rows = cached(("q7", raio, limite), lambda: query(Q.Q7, (raio, raio, limite)))
    return jsonify(rows=rows)


@app.route("/api/q8")
def q8():
    agora = arg_str("agora", "2026-09-28 12:00:00").replace("T", " ")
    if len(agora) == 16:  
        agora += ":00"
    datetime.strptime(agora, "%Y-%m-%d %H:%M:%S")  # valida o formato
    sv = arg_str("servico")
    if sv:  
        n = arg_int("n", 5, 1, 20)
        rows = query(Q.Q8_SERVICO, (agora, sv, agora, n))
    else:  
        rows = query(Q.Q8, (agora, agora))
    return jsonify(rows=rows, agora=agora, servico=sv)


@app.route("/api/q9")
def q9():
    lat_u, lon_u = arg_float("lat_u"), arg_float("lon_u")
    lat_d, lon_d = arg_float("lat_d"), arg_float("lon_d")
    r_u = arg_int("r_u", 800, 50, 5000)
    r_d = arg_int("r_d", 500, 50, 5000)
    u = Q.bbox(lat_u, lon_u, r_u)
    d = Q.bbox(lat_d, lon_d, r_d)
    params = dict(lat_u=lat_u, lon_u=lon_u, lat_d=lat_d, lon_d=lon_d, r_u=r_u, r_d=r_d,
                  u_lat0=u[0], u_lat1=u[1], u_lon0=u[2], u_lon1=u[3],
                  d_lat0=d[0], d_lat1=d[1], d_lon0=d[2], d_lon1=d[3])
    key = ("q9", lat_u, lon_u, lat_d, lon_d, r_u, r_d)
    return jsonify(rows=cached(key, lambda: query(Q.Q9, params)))


@app.route("/api/q10")
def q10():
    lat, lon = arg_float("lat"), arg_float("lon")
    servico = arg_str("servico")
    if not servico:
        raise ValueError("Escolha um serviço")
    sentido = arg_int("sentido", 0)
    raio = arg_int("raio", 800, 50, 5000)
    b = Q.bbox(lat, lon, raio)
    params = dict(lat=lat, lon=lon, raio=raio, servico=servico, sentido=sentido,
                  lat0=b[0], lat1=b[1], lon0=b[2], lon1=b[3])

    def build():
        resumo = query(Q.Q10, params)
        dist = query(Q.Q10_DIST, params)
        return dict(resumo=resumo[0] if resumo else None, dist=dist)

    return jsonify(cached(("q10", lat, lon, servico, sentido, raio), build))


@app.route("/api/q11")
def q11():
    sv = arg_str("servico")
    rows = cached(("q11", sv), lambda: query(Q.q11_sql(bool(sv)), (sv, sv)))
    return jsonify(rows=rows)


@app.route("/api/viagens")
def viagens():
    servico = arg_str("servico")
    if not servico:
        raise ValueError("Escolha um serviço")
    sentido = arg_int("sentido")
    dia = arg_str("dia")
    rows = query(Q.VIAGENS_LISTA, (servico, sentido, sentido, dia, dia))
    return jsonify(rows=rows)


@app.route("/api/viagem/<id_viagem>")
def viagem(id_viagem):
    return jsonify(rows=query(Q.VIAGEM_PONTOS, (id_viagem,)))


if __name__ == "__main__":
    app.run(debug=True, port=5000)
