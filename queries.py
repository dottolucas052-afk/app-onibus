
import math


def bbox(lat, lon, raio_m):
    
    dlat = raio_m / 111_320.0
    dlon = raio_m / (111_320.0 * max(math.cos(math.radians(lat)), 0.01))
    return lat - dlat, lat + dlat, lon - dlon, lon + dlon



META_PONTOS = "SELECT COUNT(*) AS pontos_gps FROM Gps"
META_VEL = "SELECT COUNT(*) AS pontos_velocidade FROM Gps_Velocidade"
META_PERIODO = """
SELECT FROM_UNIXTIME(MIN(Saida_datahora)) AS primeira_saida,
       FROM_UNIXTIME(MAX(Saida_datahora)) AS ultima_saida
FROM Viagem
"""
META_CONTAGENS = """
SELECT (SELECT COUNT(*) FROM Viagem)  AS viagens,
       (SELECT COUNT(*) FROM Veiculo) AS veiculos,
       (SELECT COUNT(*) FROM Servico) AS servicos
"""
META_SERVICOS = """
SELECT s.Id_servico, v.Sentido
FROM Servico s JOIN Viagem v ON v.Id_servico = s.Id_servico
GROUP BY s.Id_servico, v.Sentido
ORDER BY s.Id_servico, v.Sentido
"""


Q1 = """
SELECT s.Id_servico, v.Sentido,
       FROM_UNIXTIME(v.Saida_datahora) AS horario_saida,
       ve.Id_veiculo
FROM Viagem v
JOIN Servico s  ON s.Id_servico  = v.Id_servico
JOIN Veiculo ve ON ve.Id_veiculo = v.Id_veiculo
WHERE s.Id_servico = %s
  AND (%s IS NULL OR v.Sentido = %s)
  AND HOUR(FROM_UNIXTIME(v.Saida_datahora)) BETWEEN %s AND %s
  AND (%s IS NULL OR DATE(FROM_UNIXTIME(v.Saida_datahora)) = %s)
ORDER BY v.Saida_datahora
LIMIT 3000
"""


Q2 = """
SELECT t.Id_servico, t.Sentido,
       FROM_UNIXTIME(t.faixa * 3600)             AS inicio_faixa,
       COUNT(*)                                   AS qtd_saidas,
       ROUND(AVG(t.espera) / 60, 1)               AS espera_media_min,
       FROM_UNIXTIME(MIN(t.saida_local))          AS horario_saida
FROM (
    SELECT Id_servico, Sentido, faixa, saida_local,
           COALESCE(saida_local - LAG(saida_local) OVER (
                        PARTITION BY Id_servico, Sentido, faixa
                        ORDER BY saida_local),
                    saida_local - faixa * 3600) AS espera
    FROM (
        SELECT Id_servico, Sentido,
               Saida_datahora AS saida_local,
               FLOOR((Saida_datahora - 1) / 3600) AS faixa
        FROM Viagem
        WHERE Id_servico = %s AND (%s IS NULL OR Sentido = %s)
    ) AS base
) AS t
GROUP BY t.Id_servico, t.Sentido, t.faixa
ORDER BY t.Id_servico, t.Sentido, t.faixa
LIMIT 5000
"""


Q3 = """
SELECT v.Id_servico, v.Sentido,
       HOUR(FROM_UNIXTIME(g.Datahora_gps)) AS hora,
       ROUND(AVG(g.vel_kmh), 1)            AS vel_media_kmh
FROM Gps_Velocidade g
JOIN Viagem  v ON v.Id_viagem  = g.Id_viagem
JOIN Servico s ON s.Id_servico = v.Id_servico
WHERE g.vel_kmh < 120                       -- descarta ruído de GPS
  AND (%s IS NULL OR v.Id_servico = %s)
  AND (%s IS NULL OR HOUR(FROM_UNIXTIME(g.Datahora_gps)) = %s)
GROUP BY v.Id_servico, v.Sentido, HOUR(FROM_UNIXTIME(g.Datahora_gps))
HAVING AVG(g.vel_kmh) < (
    -- Subconsulta: velocidade média global, usada como referência
    SELECT AVG(vel_kmh) FROM Gps_Velocidade WHERE vel_kmh < 120
)
ORDER BY vel_media_kmh ASC
LIMIT %s
"""
Q3_GLOBAL = "SELECT ROUND(AVG(vel_kmh), 1) AS media_global FROM Gps_Velocidade WHERE vel_kmh < 120"


def q4_sql(h_ini, h_fim):
    """Q4 filtrada por intervalo de horas do dia (aceita virada: 22h->5h) e,
    opcionalmente, por intervalo de datas. Valores sempre via %s."""
    h = "HOUR(FROM_UNIXTIME(Datahora_gps))"
    faixa = f"{h} BETWEEN %s AND %s" if h_ini <= h_fim else f"({h} >= %s OR {h} <= %s)"
    return f"""
SELECT ROUND(Latitude_gps, 3)  AS lat_regiao,
       ROUND(Longitude_gps, 3) AS lon_regiao,
       COUNT(*)                AS qtd_leituras,
       ROUND(AVG(vel_kmh), 1)  AS vel_media_kmh
FROM Gps_Velocidade
WHERE vel_kmh < 120
  AND {faixa}
  AND (%s IS NULL OR Datahora_gps >= UNIX_TIMESTAMP(%s))
  AND (%s IS NULL OR Datahora_gps <  UNIX_TIMESTAMP(%s) + 86400)
GROUP BY ROUND(Latitude_gps, 3), ROUND(Longitude_gps, 3)
HAVING COUNT(*) >= %s
ORDER BY vel_media_kmh ASC
LIMIT %s
"""

def q5_sql(por_sentido):
    """Q5 com filtro opcional de serviço. Com um serviço escolhido, o resultado
    é quebrado por sentido (por_sentido=True), senão fica um valor por serviço."""
    s = ", v.Sentido" if por_sentido else ""
    return f"""
SELECT s.Id_servico{s},
       COUNT(v.Id_viagem) AS qtd_viagens,
       ROUND(AVG(CASE WHEN HOUR(FROM_UNIXTIME(v.Saida_datahora)) IN (6,7,8,17,18,19)
                      THEN v.Chegada_datahora - v.Saida_datahora END) / 60, 1) AS min_pico,
       ROUND(AVG(CASE WHEN HOUR(FROM_UNIXTIME(v.Saida_datahora)) NOT IN (6,7,8,17,18,19)
                      THEN v.Chegada_datahora - v.Saida_datahora END) / 60, 1) AS min_fora_pico
FROM Servico s
LEFT JOIN Viagem v ON v.Id_servico = s.Id_servico
WHERE (%s IS NULL OR s.Id_servico = %s)
GROUP BY s.Id_servico{s}
ORDER BY s.Id_servico{s}
"""


Q6 = """
SELECT t.Id_servico, t.Sentido, t.dia,
       FROM_UNIXTIME(MIN(t.saida_local))                   AS primeira_saida,
       FROM_UNIXTIME(MAX(t.saida_local))                   AS ultima_saida,
       COUNT(*)                                            AS qtd_saidas,
       ROUND(AVG(t.intervalo) / 60, 1)                     AS intervalo_medio_min,
       ROUND(STDDEV(t.intervalo) / 60, 1)                  AS desvio_min,
       ROUND(STDDEV(t.intervalo) / AVG(t.intervalo), 2)    AS coef_variacao,
       ROUND(MAX(t.intervalo) / 60, 1)                     AS maior_intervalo_min
FROM (
    SELECT Id_servico, Sentido,
           DATE(FROM_UNIXTIME(Saida_datahora)) AS dia,
           Saida_datahora                      AS saida_local,
           Saida_datahora - LAG(Saida_datahora) OVER (
               PARTITION BY Id_servico, Sentido, DATE(FROM_UNIXTIME(Saida_datahora))
               ORDER BY Saida_datahora
           ) AS intervalo
    FROM Viagem
    WHERE Id_servico = %s AND (%s IS NULL OR Sentido = %s)
) AS t
GROUP BY t.Id_servico, t.Sentido, t.dia
HAVING COUNT(t.intervalo) >= 2
ORDER BY t.Id_servico, t.Sentido, t.dia
"""


Q7 = """
SELECT ve.Id_veiculo,
       COUNT(*)                                   AS leituras_total,
       SUM(g.vel_kmh < 1)                         AS leituras_parado,  -- TRUE conta como 1
       ROUND(100 * SUM(g.vel_kmh < 1) / COUNT(*), 1) AS pct_parado
FROM Veiculo ve
JOIN Viagem v          ON v.Id_veiculo = ve.Id_veiculo
JOIN Gps_Velocidade g  ON g.Id_viagem  = v.Id_viagem
WHERE g.vel_kmh IS NOT NULL
  -- exclui paradas normais nos terminais
  AND ST_Distance_Sphere(POINT(g.Longitude_gps, g.Latitude_gps),
                         POINT(v.Saida_longitude, v.Saida_latitude)) > %s
  AND ST_Distance_Sphere(POINT(g.Longitude_gps, g.Latitude_gps),
                         POINT(v.Chegada_longitude, v.Chegada_latitude)) > %s
GROUP BY ve.Id_veiculo
ORDER BY pct_parado DESC
LIMIT %s
"""


Q8 = """
SELECT v.Id_servico, v.Sentido,
       FROM_UNIXTIME(v.Saida_datahora)                 AS proxima_saida,
       (v.Saida_datahora - UNIX_TIMESTAMP(%s)) DIV 60  AS minutos_restantes
FROM Viagem v
WHERE v.Saida_datahora = (
    -- Subconsulta correlacionada: menor horário de saída após o instante
    -- para o mesmo serviço e sentido da linha externa.
    SELECT MIN(v2.Saida_datahora)
    FROM Viagem v2
    WHERE v2.Id_servico = v.Id_servico
      AND v2.Sentido    = v.Sentido
      AND v2.Saida_datahora > UNIX_TIMESTAMP(%s)
)
ORDER BY minutos_restantes
LIMIT 200
"""

Q8_SERVICO = """
SELECT t.Id_servico, t.Sentido,
       FROM_UNIXTIME(t.Saida_datahora)                 AS proxima_saida,
       (t.Saida_datahora - UNIX_TIMESTAMP(%s)) DIV 60  AS minutos_restantes,
       t.ordem
FROM (
    SELECT Id_servico, Sentido, Saida_datahora,
           ROW_NUMBER() OVER (PARTITION BY Sentido ORDER BY Saida_datahora) AS ordem
    FROM Viagem
    WHERE Id_servico = %s AND Saida_datahora > UNIX_TIMESTAMP(%s)
) AS t
WHERE t.ordem <= %s
ORDER BY t.Sentido, t.Saida_datahora
"""


# Q9 = """
# SELECT s.Id_servico, v.Sentido,
#        COUNT(*) AS qtd_viagens,
#        ROUND(AVG(v.Chegada_datahora - v.Saida_datahora) / 60, 1) AS min_percurso_medio
# FROM Servico s
# JOIN Viagem v ON v.Id_servico = s.Id_servico
# WHERE v.Chegada_latitude  BETWEEN %(d_lat0)s AND %(d_lat1)s
#   AND v.Chegada_longitude BETWEEN %(d_lon0)s AND %(d_lon1)s
#   AND ST_Distance_Sphere(POINT(v.Chegada_longitude, v.Chegada_latitude),
#                          POINT(%(lon_d)s, %(lat_d)s)) < %(r_d)s
#   AND EXISTS (
#       SELECT 1 FROM Gps g
#       WHERE g.Id_viagem = v.Id_viagem
#         AND g.Latitude_gps  BETWEEN %(u_lat0)s AND %(u_lat1)s
#         AND g.Longitude_gps BETWEEN %(u_lon0)s AND %(u_lon1)s
#         AND ST_Distance_Sphere(POINT(g.Longitude_gps, g.Latitude_gps),
#                                POINT(%(lon_u)s, %(lat_u)s)) < %(r_u)s
#   )
# GROUP BY s.Id_servico, v.Sentido
# ORDER BY min_percurso_medio ASC
# """

Q9 = """
SELECT t.Id_servico, t.Sentido,
       COUNT(*)                          AS qtd_viagens,
       ROUND(AVG(t.segundos) / 60, 1)    AS min_percurso_medio
FROM (
    SELECT v.Id_servico, v.Sentido, v.Id_viagem,
           MIN(gd.Datahora_gps) - u.t_embarque AS segundos
    FROM Viagem v
    JOIN (
        SELECT g.Id_viagem, MIN(g.Datahora_gps) AS t_embarque
        FROM Gps g
        WHERE g.Latitude_gps  BETWEEN %(u_lat0)s AND %(u_lat1)s
          AND g.Longitude_gps BETWEEN %(u_lon0)s AND %(u_lon1)s
          AND ST_Distance_Sphere(POINT(g.Longitude_gps, g.Latitude_gps),
                                 POINT(%(lon_u)s, %(lat_u)s)) < %(r_u)s
        GROUP BY g.Id_viagem
    ) AS u ON u.Id_viagem = v.Id_viagem
    JOIN Gps gd ON gd.Id_viagem = v.Id_viagem
               AND gd.Datahora_gps > u.t_embarque
               AND gd.Latitude_gps  BETWEEN %(d_lat0)s AND %(d_lat1)s
               AND gd.Longitude_gps BETWEEN %(d_lon0)s AND %(d_lon1)s
               AND ST_Distance_Sphere(POINT(gd.Longitude_gps, gd.Latitude_gps),
                                      POINT(%(lon_d)s, %(lat_d)s)) < %(r_d)s
    GROUP BY v.Id_servico, v.Sentido, v.Id_viagem, u.t_embarque
) AS t
GROUP BY t.Id_servico, t.Sentido
ORDER BY min_percurso_medio ASC
"""

Q10 = """
SELECT v.Id_servico, v.Sentido,
       COUNT(*)                                                  AS viagens_amostra,
       ROUND(AVG(v.Chegada_datahora - p.passagem) / 60, 1)       AS eta_medio_min,
       ROUND(MIN(v.Chegada_datahora - p.passagem) / 60, 1)       AS eta_min_min,
       ROUND(MAX(v.Chegada_datahora - p.passagem) / 60, 1)       AS eta_max_min
FROM Viagem v
JOIN (
    SELECT g.Id_viagem, MIN(g.Datahora_gps) AS passagem
    FROM Gps g
    WHERE g.Latitude_gps  BETWEEN %(lat0)s AND %(lat1)s
      AND g.Longitude_gps BETWEEN %(lon0)s AND %(lon1)s
      AND ST_Distance_Sphere(POINT(g.Longitude_gps, g.Latitude_gps),
                             POINT(%(lon)s, %(lat)s)) < %(raio)s
    GROUP BY g.Id_viagem
) AS p ON p.Id_viagem = v.Id_viagem
WHERE v.Id_servico = %(servico)s AND v.Sentido = %(sentido)s
GROUP BY v.Id_servico, v.Sentido
"""
Q10_DIST = """
SELECT ROUND((v.Chegada_datahora - p.passagem) / 60, 1) AS eta_min,
       HOUR(FROM_UNIXTIME(p.passagem))                   AS hora_passagem
FROM Viagem v
JOIN (
    SELECT g.Id_viagem, MIN(g.Datahora_gps) AS passagem
    FROM Gps g
    WHERE g.Latitude_gps  BETWEEN %(lat0)s AND %(lat1)s
      AND g.Longitude_gps BETWEEN %(lon0)s AND %(lon1)s
      AND ST_Distance_Sphere(POINT(g.Longitude_gps, g.Latitude_gps),
                             POINT(%(lon)s, %(lat)s)) < %(raio)s
    GROUP BY g.Id_viagem
) AS p ON p.Id_viagem = v.Id_viagem
WHERE v.Id_servico = %(servico)s AND v.Sentido = %(sentido)s
LIMIT 20000
"""


def q11_sql(por_sentido):
    """Q11 com filtro opcional de serviço (e quebra por sentido se houver filtro)."""
    s = ", v.Sentido" if por_sentido else ""
    return f"""
SELECT v.Id_servico{s},
       ROUND(AVG(CASE WHEN HOUR(FROM_UNIXTIME(g.Datahora_gps)) IN (6,7,8,17,18,19)
                      THEN g.vel_kmh END), 1) AS vel_pico_kmh,
       ROUND(AVG(CASE WHEN HOUR(FROM_UNIXTIME(g.Datahora_gps)) NOT IN (6,7,8,17,18,19)
                      THEN g.vel_kmh END), 1) AS vel_fora_pico_kmh
FROM Gps_Velocidade g
JOIN Viagem v ON v.Id_viagem = g.Id_viagem
WHERE g.vel_kmh < 120
  AND (%s IS NULL OR v.Id_servico = %s)
GROUP BY v.Id_servico{s}
ORDER BY v.Id_servico{s}
"""


VIAGENS_LISTA = """
SELECT Id_viagem, Id_veiculo, Sentido,
       FROM_UNIXTIME(Saida_datahora)   AS saida,
       FROM_UNIXTIME(Chegada_datahora) AS chegada,
       ROUND((Chegada_datahora - Saida_datahora) / 60, 1) AS duracao_min
FROM Viagem
WHERE Id_servico = %s AND (%s IS NULL OR Sentido = %s)
  AND (%s IS NULL OR DATE(FROM_UNIXTIME(Saida_datahora)) = %s)
ORDER BY Saida_datahora
LIMIT 300
"""
VIAGEM_PONTOS = """
SELECT FROM_UNIXTIME(Datahora_gps) AS horario, Latitude_gps AS lat,
       Longitude_gps AS lon, vel_kmh
FROM Gps_Velocidade
WHERE Id_viagem = %s
ORDER BY Datahora_gps
"""


