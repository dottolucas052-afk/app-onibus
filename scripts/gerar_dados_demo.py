"""(OPCIONAL) Gera um banco SINTÉTICO com o mesmo esquema do relatório.

Serve só para testar a aplicação sem o banco real do grupo. Os dados são
inventados: ônibus andando em linha reta entre dois terminais, mais lentos
nos horários de pico e em duas "zonas de congestionamento".

Uso:  python scripts/gerar_dados_demo.py     (depois: sql/01_gps_velocidade.sql)
"""
import math
import os
import random
import uuid
from datetime import datetime, timedelta

import mysql.connector

random.seed(7)
conn = mysql.connector.connect(
    host=os.getenv("DB_HOST", "127.0.0.1"), port=int(os.getenv("DB_PORT", "3306")),
    user=os.getenv("DB_USER", "root"), password=os.getenv("DB_PASSWORD", "65RWA7yn@"))
cur = conn.cursor()
cur.execute("DROP DATABASE IF EXISTS banco_viagens")
cur.execute("CREATE DATABASE banco_viagens")
cur.execute("USE banco_viagens")
for ddl in [
    "CREATE TABLE Servico (Id_servico VARCHAR(10) PRIMARY KEY)",
    "CREATE TABLE Veiculo (Id_veiculo VARCHAR(10) PRIMARY KEY)",
    """CREATE TABLE Viagem (
        Id_viagem CHAR(32) PRIMARY KEY NOT NULL, Id_veiculo VARCHAR(10) NOT NULL,
        Id_servico VARCHAR(10) NOT NULL, Sentido INT NOT NULL,
        Saida_datahora INT UNSIGNED NOT NULL, Saida_latitude FLOAT NOT NULL, Saida_longitude FLOAT NOT NULL,
        Chegada_datahora INT UNSIGNED NOT NULL, Chegada_latitude FLOAT NOT NULL, Chegada_longitude FLOAT NOT NULL,
        FOREIGN KEY (Id_veiculo) REFERENCES Veiculo(Id_veiculo),
        FOREIGN KEY (Id_servico) REFERENCES Servico(Id_servico))""",
    """CREATE TABLE Gps (
        Id_viagem CHAR(32) NOT NULL, Datahora_gps INT UNSIGNED NOT NULL,
        Latitude_gps FLOAT NOT NULL, Longitude_gps FLOAT NOT NULL,
        PRIMARY KEY (Id_viagem, Datahora_gps), FOREIGN KEY (Id_viagem) REFERENCES Viagem(Id_viagem))""",
]:
    cur.execute(ddl)

# serviço -> (terminal A, terminal B, intervalo médio entre saídas em min, duração base em min)
SERVICOS = {
    "328":  ((-22.8150, -43.1873), (-22.8388, -43.2418), 11, 40),
    "2342": ((-22.9230, -43.2300), (-22.8430, -43.3220), 40, 62),
    "913":  ((-22.9050, -43.1740), (-22.8990, -43.1770), 18, 24),
    "922":  ((-22.7945, -43.2113), (-22.8388, -43.2418), 15, 16),
    "910":  ((-22.8450, -43.3230), (-22.8390, -43.2970), 25, 28),
}
JAMS = [(-22.843, -43.322), (-22.923, -43.230)]   # centros das zonas lentas
DIAS = [datetime(2026, 9, 28) + timedelta(days=i) for i in range(7)]
TZ = 3 * 3600  # banco guarda epoch UTC; horário local = UTC - 3h

def epoch(dt_local):
    return int((dt_local - datetime(1970, 1, 1)).total_seconds()) + TZ

veiculos, viagens, gps = set(), [], []
frota = [f"B10{n:03d}" for n in range(1, 41)]
for sv, (A, B, freq, dur) in SERVICOS.items():
    for dia in DIAS:
        for sentido in (0, 1):
            t = dia.replace(hour=5, minute=random.randint(0, 20))
            while t.hour < 23:
                t += timedelta(minutes=max(2, random.gauss(freq, freq * 0.35)))
                pico = t.hour in (6, 7, 8, 17, 18, 19)
                duracao = dur * (1.25 if pico else 1.0) * random.uniform(0.9, 1.15)
                o, d = (A, B) if sentido == 0 else (B, A)
                vid = random.choice(frota)
                veiculos.add(vid)
                tid = uuid.uuid4().hex
                n = int(duracao * 60 / 30)
                ini = epoch(t)
                for i in range(n + 1):
                    f = i / n
                    lat = o[0] + (d[0] - o[0]) * f + random.gauss(0, 0.0004)
                    lon = o[1] + (d[1] - o[1]) * f + random.gauss(0, 0.0004)
                    gps.append((tid, ini + i * 30, lat, lon))
                viagens.append((tid, vid, sv, sentido, ini, o[0], o[1], ini + n * 30, d[0], d[1]))

cur.executemany("INSERT INTO Servico VALUES (%s)", [(s,) for s in SERVICOS])
cur.executemany("INSERT INTO Veiculo VALUES (%s)", [(v,) for v in sorted(veiculos)])
cur.executemany("INSERT INTO Viagem VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)", viagens)
for i in range(0, len(gps), 20000):
    cur.executemany("INSERT INTO Gps VALUES (%s,%s,%s,%s)", gps[i:i + 20000])
conn.commit()
print(f"{len(viagens)} viagens, {len(gps)} pontos de GPS")
