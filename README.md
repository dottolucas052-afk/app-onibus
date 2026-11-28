# Ônibus do Rio · Explorador de dados de GPS

Aplicação Web (Flask + MySQL) que usa as 11 consultas da Parte 3 do relatório e mostra os resultados com gráficos (Chart.js) e mapas (Leaflet). Só leitura: nada é inserido nem alterado no banco.

## Como rodar

```bash
pip install -r requirements.txt

# credenciais (padrões = os do relatório: root / 123 / 127.0.0.1 / banco_viagens)
export DB_HOST=127.0.0.1 DB_USER=root DB_PASSWORD=123 DB_NAME=banco_viagens

# 1x apenas, se a tabela Gps_Velocidade ainda não existir no seu banco:
mysql -u root -p banco_viagens < sql/01_gps_velocidade.sql

python app.py        # abre em http://127.0.0.1:5000
```

Requer MySQL 5.7+/8 (usa `ST_Distance_Sphere`, `LAG` e `STDDEV`). Chart.js e Leaflet estão em `static/vendor/`; só os tiles do mapa vêm da internet (OpenStreetMap).

## Onde está cada consulta

| Tela | Consulta | Parâmetros do usuário | Visualização |
|---|---|---|---|
| Horários de saída | Q1 | serviço, sentido, faixa de horas, dia | grade hora × dia |
| Próxima saída | Q8 | instante de referência | cartões + barras |
| Frequência e intervalo | Q2 | serviço, sentido | barras e linha por hora |
| Regularidade | Q6 | serviço, sentido | linhas por dia (intervalo e coef. de variação) |
| Percurso pico × fora | Q5 | – | barras agrupadas |
| Velocidade pico × fora | Q11 | – | barras agrupadas |
| Trechos engarrafados | Q3 | serviço, hora, nº de linhas | ranking + mapa de calor serviço × hora |
| Pontos de congestionamento | Q4 | mín. de leituras, nº de regiões | mapa com círculos coloridos |
| Veículos parados | Q7 | raio do terminal, nº de veículos | barras |
| Que linha me leva até lá? | Q9 | origem e destino (clique no mapa), raios | mapa + barras |
| Previsão de chegada | Q10 | ponto (clique no mapa), serviço, sentido, raio | indicadores + histograma |
| ★ Explorador de viagem (extra) | – | serviço, dia, viagem | trajeto colorido pela velocidade |

Os SQLs estão em `queries.py`, com comentários sobre o que mudou.

## Diferenças em relação ao SQL do relatório

- **Valores fixos viraram parâmetros** (`%s`): serviço 328, 10h–12h, `@agora`, pontos do usuário etc.
- **Fuso horário**: o relatório subtrai `10800` s à mão em Q2 e Q6. Aqui a sessão do MySQL usa `-03:00` (`DB_TZ_OFFSET`), então `FROM_UNIXTIME`/`HOUR` já dão horário de Brasília em todas as consultas. Se o seu servidor já estiver em UTC-3, nada muda; se os horários saírem deslocados, ajuste `DB_TZ_OFFSET`.
- **Q2**: removi o `HAVING COUNT(*) = 1`, que mantinha só as faixas com uma única saída (por isso o resultado do relatório mostrava `qtd_saidas = 1` em todas as linhas).
- **Q9 e Q10**: acrescentei um filtro por caixa de latitude/longitude (`BETWEEN`) antes de `ST_Distance_Sphere`, para usar o índice `idx_gps_lat_lon`. O resultado é o mesmo; a Q10 levava ~2 min no relatório.
- **Cache**: Q3, Q4, Q7, Q9, Q10 e Q11 são pesadas e ficam em cache na memória (1 h, `CACHE_TTL`).
- **Q8**: como os dados são históricos, o instante de referência é escolhido na tela (padrão: 12h do primeiro dia coletado).

## Teste sem o banco real

`python scripts/gerar_dados_demo.py` cria um banco **sintético** com o mesmo esquema (depois rode `sql/01_gps_velocidade.sql`). Foi assim que a aplicação foi testada.
