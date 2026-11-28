"""As consultas da Parte 3 do relatório (Q1 a Q11).

Cada consulta mantém a lógica original; o que mudou foi transformar os valores
fixos do relatório (serviço 328, 10h-12h, @agora, ponto do usuário...) em
parâmetros (%s) escolhidos pelo usuário na interface. Onde houve outra mudança,
está dito no comentário da consulta.
"""
import math


def bbox(lat, lon, raio_m):
    """Caixa (lat_min, lat_max, lon_min, lon_max) que contém um círculo de raio_m.

    Usada para filtrar primeiro pelo índice (Latitude, Longitude) e só depois
    calcular a distância esférica exata. O resultado é idêntico ao da consulta
    original, mas muito mais rápido (a Q10 original levava ~2 min).
    """
    dlat = raio_m / 111_320.0
    dlon = raio_m / (111_320.0 * max(math.cos(math.radians(lat)), 0.01))
    return lat - dlat, lat + dlat, lon - dlon, lon + dlon


# ---------------------------------------------------------------------------
# Visão geral (consultas de conferência do final da seção 6 do relatório)
# ---------------------------------------------------------------------------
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

# ---------------------------------------------------------------------------
# Q1 - horários de saída em uma faixa de horário
# Parâmetros: serviço, sentido (opcional), hora inicial/final, dia (opcional).
# ---------------------------------------------------------------------------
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

# ---------------------------------------------------------------------------
# Q2 - frequência de saídas e intervalo médio entre partidas, por faixa de 1 h
# Mudanças: (a) sem o "HAVING COUNT(*) = 1" do relatório, que deixava só as
# faixas com UMA saída (e portanto escondia a frequência real);
# (b) sem "- 10800": o fuso é tratado na sessão (ver db.py);
# (c) filtros por serviço/sentido aplicados antes da janela LAG, o que não
# altera o resultado porque a janela já particiona por serviço e sentido.
# ---------------------------------------------------------------------------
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

# ---------------------------------------------------------------------------
# Q3 - serviço/sentido/hora com velocidade média abaixo da média da frota
# Parâmetros novos: serviço (opcional), hora (opcional), limite de linhas.
# ---------------------------------------------------------------------------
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

# ---------------------------------------------------------------------------
# Q4 - células de ~110 m com menor velocidade média (pontos de congestionamento)
# Parâmetros novos: mínimo de leituras (30 no relatório) e limite de linhas.
# ---------------------------------------------------------------------------
Q4 = """
SELECT ROUND(Latitude_gps, 3)  AS lat_regiao,
       ROUND(Longitude_gps, 3) AS lon_regiao,
       COUNT(*)                AS qtd_leituras,
       ROUND(AVG(vel_kmh), 1)  AS vel_media_kmh
FROM Gps_Velocidade
WHERE vel_kmh < 120
GROUP BY ROUND(Latitude_gps, 3), ROUND(Longitude_gps, 3)
HAVING COUNT(*) >= %s
ORDER BY vel_media_kmh ASC
LIMIT %s
"""

# ---------------------------------------------------------------------------
# Q5 - tempo médio de percurso no pico x fora do pico, por serviço
# ---------------------------------------------------------------------------
Q5 = """
SELECT s.Id_servico,
       COUNT(v.Id_viagem) AS qtd_viagens,
       ROUND(AVG(CASE WHEN HOUR(FROM_UNIXTIME(v.Saida_datahora)) IN (6,7,8,17,18,19)
                      THEN v.Chegada_datahora - v.Saida_datahora END) / 60, 1) AS min_pico,
       ROUND(AVG(CASE WHEN HOUR(FROM_UNIXTIME(v.Saida_datahora)) NOT IN (6,7,8,17,18,19)
                      THEN v.Chegada_datahora - v.Saida_datahora END) / 60, 1) AS min_fora_pico
FROM Servico s
LEFT JOIN Viagem v ON v.Id_servico = s.Id_servico
GROUP BY s.Id_servico
ORDER BY s.Id_servico
"""

# ---------------------------------------------------------------------------
# Q6 - regularidade das saídas por dia (substituta da pontualidade)
# Mudanças: sem "- 10800" (fuso na sessão); filtro por serviço/sentido.
# ---------------------------------------------------------------------------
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

# ---------------------------------------------------------------------------
# Q7 - veículos que mais ficam parados fora dos terminais
# Parâmetros novos: raio do terminal (500 m), limite de linhas.
# ---------------------------------------------------------------------------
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

# ---------------------------------------------------------------------------
# Q8 - próxima saída de cada serviço/sentido depois de um instante (@agora)
# O instante vem da interface (string 'YYYY-MM-DD HH:MM:SS' em horário de Brasília).
# ---------------------------------------------------------------------------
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

# ---------------------------------------------------------------------------
# Q9 - serviços que passam perto do usuário e terminam perto do destino
# Parâmetros: ponto do usuário, destino, raio de embarque (800 m), raio do destino (500 m).
# Acrescentamos caixas (bbox) para usar o índice; o resultado não muda.
# ---------------------------------------------------------------------------
Q9 = """
SELECT s.Id_servico, v.Sentido,
       COUNT(*) AS qtd_viagens,
       ROUND(AVG(v.Chegada_datahora - v.Saida_datahora) / 60, 1) AS min_percurso_medio
FROM Servico s
JOIN Viagem v ON v.Id_servico = s.Id_servico
WHERE v.Chegada_latitude  BETWEEN %(d_lat0)s AND %(d_lat1)s
  AND v.Chegada_longitude BETWEEN %(d_lon0)s AND %(d_lon1)s
  AND ST_Distance_Sphere(POINT(v.Chegada_longitude, v.Chegada_latitude),
                         POINT(%(lon_d)s, %(lat_d)s)) < %(r_d)s
  AND EXISTS (
      -- a viagem tem algum ponto GPS perto do usuário
      SELECT 1 FROM Gps g
      WHERE g.Id_viagem = v.Id_viagem
        AND g.Latitude_gps  BETWEEN %(u_lat0)s AND %(u_lat1)s
        AND g.Longitude_gps BETWEEN %(u_lon0)s AND %(u_lon1)s
        AND ST_Distance_Sphere(POINT(g.Longitude_gps, g.Latitude_gps),
                               POINT(%(lon_u)s, %(lat_u)s)) < %(r_u)s
  )
GROUP BY s.Id_servico, v.Sentido
ORDER BY min_percurso_medio ASC
"""

# ---------------------------------------------------------------------------
# Q10 - previsão de chegada ao terminal a partir de uma coordenada
# Parâmetros: ponto, serviço, sentido, raio. Com bbox (índice) fica bem mais rápida.
# ---------------------------------------------------------------------------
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
# Extra: mesma lógica, mas uma linha por viagem (para o histograma de ETA).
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

# ---------------------------------------------------------------------------
# Q11 - velocidade média no pico x fora do pico, por serviço
# ---------------------------------------------------------------------------
Q11 = """
SELECT v.Id_servico,
       ROUND(AVG(CASE WHEN HOUR(FROM_UNIXTIME(g.Datahora_gps)) IN (6,7,8,17,18,19)
                      THEN g.vel_kmh END), 1) AS vel_pico_kmh,
       ROUND(AVG(CASE WHEN HOUR(FROM_UNIXTIME(g.Datahora_gps)) NOT IN (6,7,8,17,18,19)
                      THEN g.vel_kmh END), 1) AS vel_fora_pico_kmh
FROM Gps_Velocidade g
JOIN Viagem v ON v.Id_viagem = g.Id_viagem
WHERE g.vel_kmh < 120
GROUP BY v.Id_servico
ORDER BY v.Id_servico
"""

# ---------------------------------------------------------------------------
# Extra - explorador de viagens (usa só as tabelas do modelo, não é do Part 3)
# ---------------------------------------------------------------------------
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
