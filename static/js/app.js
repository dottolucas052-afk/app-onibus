/* Frontend: cada "view" corresponde a uma consulta (Q1..Q11) da Parte 3 do relatório.
   Fluxo: o usuário escolhe os parâmetros -> fetch em /api/qN -> desenhamos gráfico/mapa/tabela. */
"use strict";

const $ = (s, el = document) => el.querySelector(s);
const out = $("#output");
const cssVar = n => getComputedStyle(document.documentElement).getPropertyValue(n).trim();
const fmt = (n, d = 1) => n == null ? "–" : Number(n).toLocaleString("pt-BR", { maximumFractionDigits: d });
const SENTIDO = { 0: "Sentido 0 (ida)", 1: "Sentido 1 (volta)" };
const PICO = "6h–8h e 17h–19h";

let META = null, charts = [], maps = [], current = null;

/* ---------- utilidades ---------- */
async function api(path, params = {}) {
  const qs = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) if (v !== "" && v != null) qs.set(k, v);
  const r = await fetch(`${path}?${qs}`);
  const j = await r.json();
  if (!r.ok) throw new Error(j.error || r.statusText);
  return j;
}
function status(msg, kind = "") {
  const s = $("#status");
  s.hidden = !msg; s.textContent = msg || ""; s.className = "status " + kind;
}
function card(title, sub, body, cls = "") {
  return `<div class="card ${cls}"><h3>${title}</h3>${sub ? `<p class="sub">${sub}</p>` : ""}${body}</div>`;
}
function table(rows, cols, max = 300) {
  if (!rows.length) return `<p class="hint">Nenhuma linha retornada.</p>`;
  const head = cols.map(c => `<th class="${c.num ? "num" : ""}">${c.label}</th>`).join("");
  const body = rows.slice(0, max).map(r =>
    `<tr>${cols.map(c => `<td class="${c.num ? "num" : ""}">${c.f ? c.f(r[c.k], r) : (r[c.k] ?? "–")}</td>`).join("")}</tr>`).join("");
  const more = rows.length > max ? `<p class="hint">Mostrando ${max} de ${rows.length} linhas.</p>` : "";
  return `<div class="table-wrap"><table><thead><tr>${head}</tr></thead><tbody>${body}</tbody></table></div>${more}`;
}
const kpi = (label, value, unit = "") => `<div class="kpi"><span>${label}</span><b>${value}</b><small>${unit}</small></div>`;
const hhmm = s => s.slice(11, 16);

/* Gráficos: sempre destruímos o anterior para não acumular instâncias. */
function chart(id, cfg) {
  const c = new Chart(document.getElementById(id), cfg);
  charts.push(c); return c;
}
function baseOpts(xTitle, yTitle, extra = {}) {
  const txt = cssVar("--text-2"), grid = cssVar("--grid");
  return {
    responsive: true, maintainAspectRatio: false,
    plugins: { legend: { labels: { color: txt, boxWidth: 12, boxHeight: 12 } }, ...(extra.plugins || {}) },
    scales: {
      x: { title: { display: !!xTitle, text: xTitle, color: txt }, ticks: { color: txt }, grid: { display: false }, ...(extra.x || {}) },
      y: { title: { display: !!yTitle, text: yTitle, color: txt }, ticks: { color: txt }, grid: { color: grid }, beginAtZero: true, ...(extra.y || {}) },
    },
  };
}
const canvas = (id, tall) => `<div class="chart-box ${tall ? "tall" : ""}"><canvas id="${id}"></canvas></div>`;

/* Mapas (Leaflet + OpenStreetMap) */
function makeMap(id, center = [-22.87, -43.25], zoom = 11) {
  const m = L.map(id).setView(center, zoom);
  L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
    maxZoom: 19, attribution: "© OpenStreetMap",
  }).addTo(m);
  maps.push(m); return m;
}
/* Rampa sequencial de um tom só (vermelho): lento = escuro/intenso, rápido = claro. */
function slowColor(v, vmax) {
  const t = Math.max(0, Math.min(1, v / vmax));            // 0 = parado, 1 = rápido
  const L0 = 38 + 50 * t, C0 = 0.19 - 0.12 * t;            // do vermelho escuro ao rosado claro
  return `oklch(${L0}% ${C0} 25)`;
}
const rampCss = () => `linear-gradient(90deg, ${slowColor(0, 1)}, ${slowColor(1, 1)})`;

/* Controles reutilizáveis */
function serviceFields({ sentido = true, all = false, defaultSvc } = {}) {
  const svcs = Object.keys(META.mapa_servicos);
  const sel = defaultSvc && svcs.includes(defaultSvc) ? defaultSvc : svcs[0];
  const opts = (all ? [`<option value="">Todos</option>`] : [])
    .concat(svcs.map(s => `<option ${s === sel && !all ? "selected" : ""}>${s}</option>`)).join("");
  return `<label class="field">Serviço<select name="servico">${opts}</select></label>` +
    (sentido ? `<label class="field">Sentido<select name="sentido">
      <option value="">Ambos</option><option value="0">0 (ida)</option><option value="1">1 (volta)</option></select></label>` : "");
}
const numField = (name, label, v, min = 0, max = "", step = 1) =>
  `<label class="field">${label}<input type="number" name="${name}" value="${v}" min="${min}" max="${max}" step="${step}"></label>`;
const runBtn = `<button class="primary" id="run">Consultar</button>`;
function ctl() {
  const o = {};
  document.querySelectorAll("#controls [name]").forEach(e => o[e.name] = e.value);
  return o;
}
/* Seletor de ponto no mapa: clique define a coordenada ativa. */
function pickMap(id, points, onChange) {
  const m = makeMap(id);
  const markers = {};
  let active = Object.keys(points)[0];
  const draw = () => Object.entries(points).forEach(([k, p]) => {
    if (markers[k]) markers[k].setLatLng([p.lat, p.lon]);
    else markers[k] = L.marker([p.lat, p.lon], { title: p.label }).addTo(m).bindTooltip(p.label, { permanent: true, direction: "top" });
  });
  draw();
  m.on("click", e => { points[active].lat = +e.latlng.lat.toFixed(5); points[active].lon = +e.latlng.lng.toFixed(5); draw(); onChange(active); });
  return { map: m, setActive: k => active = k, draw, markers };
}

/* =========================================================================
   VIEWS
   ========================================================================= */
const VIEWS = [];
const view = v => VIEWS.push(v);

/* ---- Visão geral ---- */
view({
  id: "home", group: "Início", tag: "", title: "Visão geral",
  desc: "Dados de GPS dos ônibus do Rio de Janeiro coletados da API da prefeitura. Escolha uma análise no menu.",
  async run() {
    const m = META;
    const feats = VIEWS.filter(v => v.id !== "home").map(v =>
      `<div class="feature"><h4>${v.tag ? v.tag + " · " : ""}${v.title}</h4><p>${v.short || ""}</p>
       <button class="view-link" data-go="${v.id}">Abrir →</button></div>`).join("");
    out.innerHTML = `<div class="kpis">
      ${kpi("Pontos de GPS", fmt(m.pontos_gps, 0))}
      ${kpi("Pontos com velocidade", fmt(m.pontos_velocidade, 0))}
      ${kpi("Viagens", fmt(m.viagens, 0))}
      ${kpi("Veículos", fmt(m.veiculos, 0))}
      ${kpi("Serviços (linhas)", fmt(m.servicos, 0))}
    </div>
    ${card("Período coberto", "Primeira e última saída registradas (horário de Brasília).",
      `<p style="margin:0"><b>${m.primeira_saida}</b> &nbsp;até&nbsp; <b>${m.ultima_saida}</b></p>`)}
    ${card("Análises disponíveis", "Cada uma usa uma das 11 consultas da Parte 3 do relatório, com parâmetros que você controla.",
      `<div class="feature-list">${feats}</div>`)}`;
    out.querySelectorAll("[data-go]").forEach(b => b.onclick = () => go(b.dataset.go));
  },
});

/* ---- Q1 ---- */
view({
  id: "q1", group: "Horários e frequência", tag: "Q1", title: "Horários de saída",
  short: "Grade de saídas de um serviço numa faixa de horário.",
  desc: "Consulta os horários de saída de um serviço dentro de uma faixa de horas. Cada ponto do gráfico é uma viagem.",
  controls: () => serviceFields({ defaultSvc: "328" }) + numField("h_ini", "Hora inicial", 10, 0, 23) + numField("h_fim", "Hora final", 12, 0, 23) +
    `<label class="field">Dia (opcional)<input type="date" name="dia"></label>` + runBtn,
  async run(p) {
    const { rows } = await api("/api/q1", p);
    const dias = [...new Set(rows.map(r => r.horario_saida.slice(0, 10)))];
    const cores = { 0: cssVar("--series-1"), 1: cssVar("--series-2") };
    const ds = [0, 1].map(s => ({
      label: SENTIDO[s], backgroundColor: cores[s], borderColor: cssVar("--surface"), borderWidth: 1, pointRadius: 5, pointHoverRadius: 8,
      data: rows.filter(r => r.Sentido === s).map(r => ({ x: +r.horario_saida.slice(11, 13) + r.horario_saida.slice(14, 16) / 60, y: dias.indexOf(r.horario_saida.slice(0, 10)), r })),
    })).filter(d => d.data.length);
    out.innerHTML = `<div class="kpis">${kpi("Saídas encontradas", fmt(rows.length, 0))}${kpi("Dias com saídas", dias.length)}</div>` +
      card("Grade de horários", "Eixo horizontal: hora do dia; vertical: dia. Passe o mouse para ver o veículo.", canvas("c1", true)) +
      card("Lista de saídas", "", table(rows, [
        { label: "Serviço", k: "Id_servico" }, { label: "Sentido", k: "Sentido" },
        { label: "Horário de saída", k: "horario_saida" }, { label: "Veículo", k: "Id_veiculo" }]));
    const o = baseOpts("Hora do dia", "", {
      x: { type: "linear", min: +p.h_ini, max: +p.h_fim + 1, ticks: { color: cssVar("--text-2"), stepSize: 1, callback: v => v + "h" } },
      y: { type: "linear", reverse: true, min: -1, max: dias.length, beginAtZero: false, ticks: { color: cssVar("--text-2"), stepSize: 1, callback: v => dias[v] ? dias[v].slice(5).split("-").reverse().join("/") : "" } },
      plugins: { tooltip: { callbacks: { label: c => `${c.raw.r.horario_saida} · ${c.raw.r.Id_veiculo}` } } },
    });
    chart("c1", { type: "scatter", data: { datasets: ds }, options: o });
  },
});

/* ---- Q8 ---- */
view({
  id: "q8", group: "Horários e frequência", tag: "Q8", title: "Próxima saída",
  short: "Quanto falta para a próxima saída de cada serviço.",
  desc: "Para cada serviço e sentido, mostra a próxima partida depois do instante escolhido. Como a coleta é histórica, escolha um instante dentro do período dos dados.",
  controls: () => `<label class="field">Instante de referência<input type="datetime-local" name="agora" value="${META.primeira_saida.slice(0, 10)}T12:00"></label>
    <button class="ghost" id="now">Usar agora</button>` + runBtn,
  async run(p) {
    const { rows, agora } = await api("/api/q8", p);
    if (!rows.length) { out.innerHTML = card("Sem resultados", "", `<p>Nenhuma saída depois de ${agora}. Escolha um instante dentro do período: ${META.primeira_saida} a ${META.ultima_saida}.</p>`); return; }
    out.innerHTML = card(`Próximas saídas depois de ${agora}`, "Ordenadas por tempo restante.",
      `<div class="next-list">${rows.slice(0, 12).map(r => `<div class="next-card">
        <div class="svc">${r.Id_servico} · sentido ${r.Sentido}</div>
        <div class="min">${r.minutos_restantes}<small> min</small></div><div class="when">sai às ${hhmm(r.proxima_saida)}</div></div>`).join("")}</div>`) +
      card("Minutos restantes por serviço", "", canvas("c8")) +
      card("Todas as linhas", "", table(rows, [{ label: "Serviço", k: "Id_servico" }, { label: "Sentido", k: "Sentido" },
        { label: "Próxima saída", k: "proxima_saida" }, { label: "Min restantes", k: "minutos_restantes", num: 1 }]));
    chart("c8", { type: "bar", data: { labels: rows.map(r => `${r.Id_servico}/${r.Sentido}`), datasets: [{ label: "minutos restantes", data: rows.map(r => r.minutos_restantes), backgroundColor: cssVar("--series-1"), borderRadius: 4 }] }, options: { ...baseOpts("Serviço / sentido", "minutos"), plugins: { legend: { display: false } } } });
  },
  bind() { $("#now").onclick = () => { const d = new Date(); d.setMinutes(d.getMinutes() - d.getTimezoneOffset()); $("[name=agora]").value = d.toISOString().slice(0, 16); }; },
});

/* ---- Q2 ---- */
view({
  id: "q2", group: "Horários e frequência", tag: "Q2", title: "Frequência e intervalo entre partidas",
  short: "Saídas por hora e espera média, por faixa horária.",
  desc: "Quantas saídas ocorrem em cada faixa de uma hora e quanto tempo se espera, em média, entre partidas consecutivas.",
  controls: () => serviceFields({ defaultSvc: "328" }) + runBtn,
  async run(p) {
    const { rows } = await api("/api/q2", p);
    // Agrupa as faixas (dia + hora) por hora do dia: média entre os dias.
    const H = {};
    rows.forEach(r => { const h = +r.inicio_faixa.slice(11, 13); (H[h] ??= []).push(r); });
    const horas = Object.keys(H).map(Number).sort((a, b) => a - b);
    const mean = (a, k) => a.reduce((s, r) => s + r[k], 0) / a.length;
    out.innerHTML = `<div class="grid-2">` +
      card("Saídas por hora", "Média de saídas por faixa de 1 h, entre os dias do período.", canvas("c2a")) +
      card("Espera média entre partidas", "Minutos entre saídas consecutivas dentro da faixa (a 1ª saída conta a espera desde o início da hora).", canvas("c2b")) + `</div>` +
      card("Faixas horárias (detalhe)", "", table(rows, [
        { label: "Serviço", k: "Id_servico" }, { label: "Sentido", k: "Sentido" }, { label: "Início da faixa", k: "inicio_faixa" },
        { label: "Saídas", k: "qtd_saidas", num: 1 }, { label: "Espera média (min)", k: "espera_media_min", num: 1 }]));
    const labels = horas.map(h => h + "h");
    chart("c2a", { type: "bar", data: { labels, datasets: [{ label: "saídas/hora", data: horas.map(h => +mean(H[h], "qtd_saidas").toFixed(1)), backgroundColor: cssVar("--series-1"), borderRadius: 4 }] }, options: { ...baseOpts("Hora do dia", "saídas"), plugins: { legend: { display: false } } } });
    chart("c2b", { type: "line", data: { labels, datasets: [{ label: "espera média (min)", data: horas.map(h => +mean(H[h], "espera_media_min").toFixed(1)), borderColor: cssVar("--series-2"), backgroundColor: cssVar("--series-2"), tension: .25, pointRadius: 4 }] }, options: { ...baseOpts("Hora do dia", "minutos"), plugins: { legend: { display: false } } } });
  },
});

/* ---- Q6 ---- */
view({
  id: "q6", group: "Horários e frequência", tag: "Q6", title: "Regularidade das saídas",
  short: "Intervalo médio e variação por dia (substitui pontualidade).",
  desc: "Como o banco não guarda o horário programado, a regularidade dos intervalos reais substitui a pontualidade: quanto menor o coeficiente de variação, mais regular o serviço.",
  controls: () => serviceFields({ defaultSvc: "328" }) + runBtn,
  async run(p) {
    const { rows } = await api("/api/q6", p);
    const dias = [...new Set(rows.map(r => r.dia))];
    const cores = { 0: cssVar("--series-1"), 1: cssVar("--series-2") };
    const ds = key => [0, 1].map(s => {
      const rs = rows.filter(r => r.Sentido === s); if (!rs.length) return null;
      return { label: SENTIDO[s], data: dias.map(d => rs.find(r => r.dia === d)?.[key] ?? null), borderColor: cores[s], backgroundColor: cores[s], tension: .25, pointRadius: 4, spanGaps: true };
    }).filter(Boolean);
    out.innerHTML = `<div class="grid-2">` +
      card("Intervalo médio entre partidas", "Minutos, por dia.", canvas("c6a")) +
      card("Coeficiente de variação", "Desvio padrão ÷ média. Menor = mais regular.", canvas("c6b")) + `</div>` +
      card("Detalhe por dia", "", table(rows, [
        { label: "Dia", k: "dia" }, { label: "Sentido", k: "Sentido" }, { label: "1ª saída", k: "primeira_saida", f: v => hhmm(v) },
        { label: "Última", k: "ultima_saida", f: v => hhmm(v) }, { label: "Saídas", k: "qtd_saidas", num: 1 },
        { label: "Intervalo médio", k: "intervalo_medio_min", num: 1 }, { label: "Desvio", k: "desvio_min", num: 1 },
        { label: "Coef. var.", k: "coef_variacao", num: 1 }, { label: "Maior intervalo", k: "maior_intervalo_min", num: 1 }]));
    const lbl = dias.map(d => d.slice(5).split("-").reverse().join("/"));
    chart("c6a", { type: "line", data: { labels: lbl, datasets: ds("intervalo_medio_min") }, options: baseOpts("Dia", "minutos") });
    chart("c6b", { type: "line", data: { labels: lbl, datasets: ds("coef_variacao") }, options: baseOpts("Dia", "coef. de variação") });
  },
});

/* ---- Q5 ---- */
view({
  id: "q5", group: "Tempo de percurso", tag: "Q5", title: "Percurso no pico × fora do pico",
  short: "Tempo médio de viagem por serviço.",
  desc: `Tempo médio de percurso por serviço nos horários de pico (${PICO}) e fora deles. Serviços sem viagens aparecem sem valores (LEFT JOIN).`,
  controls: () => `<button class="primary" id="run">Atualizar</button>`,
  async run() {
    const { rows } = await api("/api/q5");
    out.innerHTML = card("Tempo médio de percurso (minutos)", "Barras agrupadas por serviço.", canvas("c5", true)) +
      card("Dados", "", table(rows, [{ label: "Serviço", k: "Id_servico" }, { label: "Viagens", k: "qtd_viagens", num: 1 },
        { label: "Pico (min)", k: "min_pico", num: 1 }, { label: "Fora do pico (min)", k: "min_fora_pico", num: 1 }]));
    chart("c5", { type: "bar", data: { labels: rows.map(r => r.Id_servico), datasets: [
      { label: "Pico", data: rows.map(r => r.min_pico), backgroundColor: cssVar("--series-1"), borderRadius: 4 },
      { label: "Fora do pico", data: rows.map(r => r.min_fora_pico), backgroundColor: cssVar("--series-2"), borderRadius: 4 }] }, options: baseOpts("Serviço", "minutos") });
  },
});

/* ---- Q11 ---- */
view({
  id: "q11", group: "Velocidade e congestionamento", tag: "Q11", title: "Velocidade no pico × fora do pico",
  short: "Velocidade média por serviço.",
  desc: `Velocidade média de cada serviço nos horários de pico (${PICO}) e fora deles. Leituras acima de 120 km/h são descartadas como ruído de GPS.`,
  controls: () => `<button class="primary" id="run">Atualizar</button><span class="hint">Consulta pesada na base completa; o resultado fica em cache.</span>`,
  async run() {
    const { rows } = await api("/api/q11");
    out.innerHTML = card("Velocidade média (km/h)", "Barras agrupadas por serviço.", canvas("c11", true)) +
      card("Dados", "", table(rows, [{ label: "Serviço", k: "Id_servico" }, { label: "Pico (km/h)", k: "vel_pico_kmh", num: 1 },
        { label: "Fora do pico (km/h)", k: "vel_fora_pico_kmh", num: 1 },
        { label: "Diferença", k: "x", num: 1, f: (_, r) => fmt(r.vel_pico_kmh - r.vel_fora_pico_kmh) }]));
    chart("c11", { type: "bar", data: { labels: rows.map(r => r.Id_servico), datasets: [
      { label: "Pico", data: rows.map(r => r.vel_pico_kmh), backgroundColor: cssVar("--series-1"), borderRadius: 4 },
      { label: "Fora do pico", data: rows.map(r => r.vel_fora_pico_kmh), backgroundColor: cssVar("--series-2"), borderRadius: 4 }] }, options: baseOpts("Serviço", "km/h") });
  },
});

/* ---- Q3 ---- */
view({
  id: "q3", group: "Velocidade e congestionamento", tag: "Q3", title: "Trechos mais engarrafados que a média",
  short: "Serviço × sentido × hora abaixo da velocidade média da frota.",
  desc: "Combinações de serviço, sentido e hora do dia cuja velocidade média é menor que a velocidade média de toda a frota.",
  controls: () => serviceFields({ sentido: false, all: true }) + `<label class="field">Hora (opcional)<input type="number" name="hora" min="0" max="23" placeholder="todas"></label>` +
    numField("limite", "Máx. linhas", 100, 1, 1000) + runBtn + `<span class="hint">Consulta pesada; fica em cache.</span>`,
  async run(p) {
    const { rows, media_global } = await api("/api/q3", p);
    const top = rows.slice(0, 15);
    // Mapa de calor: linhas = serviço/sentido, colunas = hora
    const keys = [...new Set(rows.map(r => `${r.Id_servico}|${r.Sentido}`))].sort();
    const vmax = media_global;
    const heat = `<div class="table-wrap"><table class="heat"><thead><tr><th>Serviço/sentido</th>${[...Array(24).keys()].map(h => `<th class="num">${h}</th>`).join("")}</tr></thead><tbody>` +
      keys.map(k => { const [s, d] = k.split("|"); return `<tr><td>${s} / ${d}</td>` + [...Array(24).keys()].map(h => {
        const r = rows.find(x => x.Id_servico === s && String(x.Sentido) === d && x.hora === h);
        return r ? `<td class="cell" style="background:${slowColor(r.vel_media_kmh, vmax)};color:${r.vel_media_kmh / vmax > .55 ? "#222" : "#fff"}" title="${r.vel_media_kmh} km/h">${fmt(r.vel_media_kmh, 0)}</td>` : `<td></td>`;
      }).join("") + `</tr>`; }).join("") + `</tbody></table></div>
      <div class="legend"><span class="ramp" style="background:${rampCss()}"></span> lento → próximo da média (${fmt(media_global)} km/h)</div>`;
    out.innerHTML = `<div class="kpis">${kpi("Média global da frota", fmt(media_global), "km/h")}${kpi("Combinações abaixo da média", fmt(rows.length, 0))}</div>` +
      card("Os 15 piores", "Velocidade média por serviço / sentido / hora.", canvas("c3", true)) +
      card("Mapa de calor por hora do dia", "Células vazias = não ficou abaixo da média da frota.", heat) +
      card("Dados", "", table(rows, [{ label: "Serviço", k: "Id_servico" }, { label: "Sentido", k: "Sentido" }, { label: "Hora", k: "hora", num: 1 }, { label: "Vel. média (km/h)", k: "vel_media_kmh", num: 1 }]));
    chart("c3", { type: "bar", data: { labels: top.map(r => `${r.Id_servico}/${r.Sentido} · ${r.hora}h`), datasets: [{ label: "km/h", data: top.map(r => r.vel_media_kmh), backgroundColor: cssVar("--series-1"), borderRadius: 4 }] },
      options: { ...baseOpts("km/h", ""), indexAxis: "y", plugins: { legend: { display: false } }, scales: { x: { ...baseOpts().scales.x, grid: { color: cssVar("--grid") }, beginAtZero: true, title: { display: true, text: "km/h", color: cssVar("--text-2") } }, y: { ticks: { color: cssVar("--text-2") }, grid: { display: false } } } } });
  },
});

/* ---- Q4 ---- */
view({
  id: "q4", group: "Velocidade e congestionamento", tag: "Q4", title: "Pontos de maior congestionamento",
  short: "Mapa das regiões (~110 m) com menor velocidade média.",
  desc: "Divide a cidade em células de ~110 m (arredondando coordenadas a 3 casas) e mostra as de menor velocidade média. O mínimo de leituras evita conclusões com poucos dados.",
  controls: () => numField("min_leituras", "Mín. de leituras", 30, 1) + numField("limite", "Nº de regiões", 200, 1, 2000) + runBtn,
  async run(p) {
    const { rows } = await api("/api/q4", p);
    const vmax = Math.max(...rows.map(r => r.vel_media_kmh), 1);
    const maxN = Math.max(...rows.map(r => r.qtd_leituras), 1);
    out.innerHTML = `<div class="kpis">${kpi("Regiões", fmt(rows.length, 0))}${kpi("Mais lenta", fmt(rows[0]?.vel_media_kmh), "km/h")}</div>` +
      card("Mapa de congestionamento", "Cor = velocidade média (mais escuro = mais lento); tamanho = nº de leituras.",
        `<div id="m4" class="map"></div><div class="legend"><span>lento</span><span class="ramp" style="background:${rampCss()}"></span><span>rápido (${fmt(vmax)} km/h)</span></div>`) +
      card("Ranking", "", table(rows, [{ label: "Latitude", k: "lat_regiao", num: 1, f: v => fmt(v, 3) }, { label: "Longitude", k: "lon_regiao", num: 1, f: v => fmt(v, 3) },
        { label: "Leituras", k: "qtd_leituras", num: 1 }, { label: "Vel. média (km/h)", k: "vel_media_kmh", num: 1 }]));
    const m = makeMap("m4");
    const g = L.featureGroup();
    rows.forEach(r => L.circleMarker([r.lat_regiao, r.lon_regiao], {
      radius: 5 + 10 * Math.sqrt(r.qtd_leituras / maxN), color: cssVar("--surface"), weight: 1.5,
      fillColor: slowColor(r.vel_media_kmh, vmax), fillOpacity: .9,
    }).bindTooltip(`${r.vel_media_kmh} km/h · ${r.qtd_leituras} leituras`).addTo(g));
    g.addTo(m); if (rows.length) m.fitBounds(g.getBounds().pad(.1));
  },
});

/* ---- Q7 ---- */
view({
  id: "q7", group: "Velocidade e congestionamento", tag: "Q7", title: "Veículos parados fora dos terminais",
  short: "Candidatos a “ônibus quebrado”.",
  desc: "Porcentagem de leituras com velocidade abaixo de 1 km/h, ignorando pontos próximos à saída ou à chegada da viagem. Veículos no topo ficam muito tempo parados no meio do caminho.",
  controls: () => numField("raio", "Raio do terminal (m)", 500, 0, 5000, 50) + numField("limite", "Nº de veículos", 20, 1, 200) + runBtn + `<span class="hint">Consulta pesada; fica em cache.</span>`,
  async run(p) {
    const { rows } = await api("/api/q7", p);
    out.innerHTML = card("Veículos com maior % de leituras paradas", "", canvas("c7", true)) +
      card("Dados", "", table(rows, [{ label: "Veículo", k: "Id_veiculo" }, { label: "Leituras", k: "leituras_total", num: 1 }, { label: "Paradas", k: "leituras_parado", num: 1 }, { label: "% parado", k: "pct_parado", num: 1 }]));
    chart("c7", { type: "bar", data: { labels: rows.map(r => r.Id_veiculo), datasets: [{ label: "% parado", data: rows.map(r => r.pct_parado), backgroundColor: cssVar("--series-2"), borderRadius: 4 }] },
      options: { ...baseOpts("Veículo", "% das leituras < 1 km/h"), plugins: { legend: { display: false } } } });
  },
});

/* ---- Q9 ---- */
let P9 = { u: { lat: -22.7945, lon: -43.2113, label: "Você" }, d: { lat: -22.8388, lon: -43.2418, label: "Destino" } };
view({
  id: "q9", group: "Planejar a viagem", tag: "Q9", title: "Que linha me leva até lá?",
  short: "Serviços que passam perto de você e chegam ao destino.",
  desc: "Clique no mapa para marcar onde você está e para onde vai. A consulta devolve os serviços que passam perto da sua posição e terminam perto do destino, do mais rápido ao mais lento.",
  controls: () => `<button class="ghost on" id="setU">Marcar origem</button><button class="ghost" id="setD">Marcar destino</button>
    <span class="hint" id="coords9"></span>` + numField("r_u", "Raio de embarque (m)", 800, 50, 5000, 50) + numField("r_d", "Raio do destino (m)", 500, 50, 5000, 50) + runBtn,
  async run(p) {
    out.innerHTML = card("Origem e destino", "Clique no mapa para mover o marcador ativo.", `<div id="m9" class="map"></div>`) + `<div id="r9"></div>`;
    const pk = pickMap("m9", P9, () => upd());
    const circles = [];
    const upd = () => {
      $("#coords9").textContent = `origem ${P9.u.lat}, ${P9.u.lon} → destino ${P9.d.lat}, ${P9.d.lon}`;
      circles.forEach(c => c.remove()); circles.length = 0;
      circles.push(L.circle([P9.u.lat, P9.u.lon], { radius: +$("[name=r_u]").value, color: cssVar("--series-1"), weight: 1 }).addTo(pk.map),
        L.circle([P9.d.lat, P9.d.lon], { radius: +$("[name=r_d]").value, color: cssVar("--series-2"), weight: 1 }).addTo(pk.map));
    };
    $("#setU").onclick = () => { pk.setActive("u"); $("#setU").classList.add("on"); $("#setD").classList.remove("on"); };
    $("#setD").onclick = () => { pk.setActive("d"); $("#setD").classList.add("on"); $("#setU").classList.remove("on"); };
    ["r_u", "r_d"].forEach(n => $(`[name=${n}]`).oninput = upd);
    upd();
    status("Consultando… (a primeira execução pode demorar)", "loading");
    const { rows } = await api("/api/q9", { lat_u: P9.u.lat, lon_u: P9.u.lon, lat_d: P9.d.lat, lon_d: P9.d.lon, r_u: p.r_u, r_d: p.r_d });
    status("");
    $("#r9").innerHTML = rows.length ? card("Linhas que atendem o trajeto", "Ordenadas pelo menor tempo médio de percurso.", canvas("c9")) +
      card("Dados", "", table(rows, [{ label: "Serviço", k: "Id_servico" }, { label: "Sentido", k: "Sentido" }, { label: "Viagens", k: "qtd_viagens", num: 1 }, { label: "Percurso médio (min)", k: "min_percurso_medio", num: 1 }]))
      : card("Nenhuma linha encontrada", "", `<p>Nenhum serviço passa a menos de ${p.r_u} m da origem e termina a menos de ${p.r_d} m do destino. Tente aumentar os raios ou mover os pontos.</p>`);
    if (rows.length) chart("c9", { type: "bar", data: { labels: rows.map(r => `${r.Id_servico} (sentido ${r.Sentido})`), datasets: [{ label: "min", data: rows.map(r => r.min_percurso_medio), backgroundColor: cssVar("--series-1"), borderRadius: 4 }] }, options: { ...baseOpts("Serviço", "minutos de percurso médio"), plugins: { legend: { display: false } } } });
  },
});

/* ---- Q10 ---- */
let P10 = { u: { lat: -22.8150482, lon: -43.18726, label: "Você" } };
view({
  id: "q10", group: "Planejar a viagem", tag: "Q10", title: "Previsão de chegada",
  short: "Quanto tempo o ônibus leva do seu ponto até o terminal.",
  desc: "Clique no mapa para escolher onde você está. A previsão usa o histórico: tempo entre o ônibus passar perto do ponto e chegar ao terminal.",
  controls: () => serviceFields({ sentido: false, defaultSvc: "328" }) +
    `<label class="field">Sentido<select name="sentido"><option value="0">0 (ida)</option><option value="1">1 (volta)</option></select></label>` +
    numField("raio", "Raio (m)", 800, 50, 5000, 50) + runBtn + `<span class="hint">Clique no mapa para mover o ponto.</span>`,
  async run(p) {
    out.innerHTML = card("Seu ponto", "", `<div id="m10" class="map"></div>`) + `<div id="r10"></div>`;
    const pk = pickMap("m10", P10, () => {});
    pk.map.setView([P10.u.lat, P10.u.lon], 13);
    L.circle([P10.u.lat, P10.u.lon], { radius: +p.raio, color: cssVar("--series-1"), weight: 1 }).addTo(pk.map);
    status("Consultando histórico…", "loading");
    const d = await api("/api/q10", { lat: P10.u.lat, lon: P10.u.lon, servico: p.servico, sentido: p.sentido, raio: p.raio });
    status("");
    if (!d.resumo) { $("#r10").innerHTML = card("Sem histórico", "", `<p>Nenhuma viagem do serviço ${p.servico} (sentido ${p.sentido}) passou a menos de ${p.raio} m desse ponto.</p>`); return; }
    const r = d.resumo;
    // Histograma de ETA em faixas de 5 min
    const bin = 5, hist = {};
    d.dist.forEach(x => { const b = Math.floor(x.eta_min / bin) * bin; hist[b] = (hist[b] || 0) + 1; });
    const bins = Object.keys(hist).map(Number).sort((a, b) => a - b);
    // ETA médio por hora de passagem
    const H = {}; d.dist.forEach(x => (H[x.hora_passagem] ??= []).push(x.eta_min));
    const hs = Object.keys(H).map(Number).sort((a, b) => a - b);
    $("#r10").innerHTML = `<div class="kpis">${kpi("Chegada prevista (média)", fmt(r.eta_medio_min), "min")}${kpi("Mais rápido", fmt(r.eta_min_min), "min")}${kpi("Mais lento", fmt(r.eta_max_min), "min")}${kpi("Viagens na amostra", fmt(r.viagens_amostra, 0))}</div>
      <div class="grid-2">${card("Distribuição do tempo até o terminal", "Quantas viagens históricas levaram cada faixa de minutos.", canvas("c10a"))}
      ${card("Tempo médio por hora de passagem", "Quando o ônibus passa pelo ponto.", canvas("c10b"))}</div>`;
    chart("c10a", { type: "bar", data: { labels: bins.map(b => `${b}–${b + bin}`), datasets: [{ label: "viagens", data: bins.map(b => hist[b]), backgroundColor: cssVar("--series-1"), borderRadius: 3 }] }, options: { ...baseOpts("minutos até o terminal", "viagens"), plugins: { legend: { display: false } } } });
    chart("c10b", { type: "line", data: { labels: hs.map(h => h + "h"), datasets: [{ label: "min", data: hs.map(h => +(H[h].reduce((a, b) => a + b, 0) / H[h].length).toFixed(1)), borderColor: cssVar("--series-2"), backgroundColor: cssVar("--series-2"), tension: .25, pointRadius: 4 }] }, options: { ...baseOpts("Hora de passagem", "minutos"), plugins: { legend: { display: false } } } });
  },
});

/* ---- Extra: explorador de viagem ---- */
view({
  id: "viagem", group: "Extra", tag: "★", title: "Explorador de viagem",
  short: "Veja uma viagem no mapa, colorida pela velocidade.",
  desc: "Escolha um serviço e um dia, selecione uma viagem e veja o trajeto no mapa com a velocidade ao longo do percurso.",
  controls: () => serviceFields({ defaultSvc: "328" }) + `<label class="field">Dia (opcional)<input type="date" name="dia"></label>` + runBtn,
  async run(p) {
    const { rows } = await api("/api/viagens", p);
    out.innerHTML = card("Viagens", `${rows.length} encontradas (máx. 300). Clique em uma linha.`,
      `<div class="table-wrap"><table><thead><tr><th>Saída</th><th>Chegada</th><th>Sentido</th><th>Veículo</th><th class="num">Duração (min)</th></tr></thead><tbody>${
        rows.map(r => `<tr data-id="${r.Id_viagem}" style="cursor:pointer"><td>${r.saida}</td><td>${r.chegada}</td><td>${r.Sentido}</td><td>${r.Id_veiculo}</td><td class="num">${r.duracao_min}</td></tr>`).join("")}</tbody></table></div>`) +
      `<div id="trip"></div>`;
    out.querySelectorAll("tr[data-id]").forEach(tr => tr.onclick = () => showTrip(tr.dataset.id));
    if (rows.length) showTrip(rows[0].Id_viagem);
  },
});
async function showTrip(id) {
  charts.filter(c => c.canvas.id === "ct").forEach(c => { c.destroy(); charts.splice(charts.indexOf(c), 1); });
  maps.filter(m => m.getContainer().id === "mt").forEach(m => { m.remove(); maps.splice(maps.indexOf(m), 1); });
  const { rows } = await api("/api/viagem/" + id);
  const vmax = Math.max(30, ...rows.map(r => Math.min(r.vel_kmh ?? 0, 60)));
  $("#trip").innerHTML = card("Trajeto", "Cor = velocidade (mais escuro = mais lento).", `<div id="mt" class="map"></div><div class="legend"><span>parado</span><span class="ramp" style="background:${rampCss()}"></span><span>${fmt(vmax, 0)}+ km/h</span></div>`) +
    card("Velocidade ao longo da viagem", "", canvas("ct"));
  const m = makeMap("mt"); const pts = rows.map(r => [r.lat, r.lon]);
  for (let i = 1; i < rows.length; i++) L.polyline([pts[i - 1], pts[i]], { color: slowColor(rows[i].vel_kmh ?? 0, vmax), weight: 6, opacity: .9 }).bindTooltip(`${fmt(rows[i].vel_kmh)} km/h · ${hhmm(rows[i].horario)}`).addTo(m);
  L.circleMarker(pts[0], { radius: 7, color: cssVar("--surface"), fillColor: cssVar("--series-3"), fillOpacity: 1 }).bindTooltip("Saída").addTo(m);
  L.circleMarker(pts.at(-1), { radius: 7, color: cssVar("--surface"), fillColor: cssVar("--series-2"), fillOpacity: 1 }).bindTooltip("Chegada").addTo(m);
  m.fitBounds(L.polyline(pts).getBounds().pad(.1));
  chart("ct", { type: "line", data: { labels: rows.map(r => hhmm(r.horario)), datasets: [{ label: "km/h", data: rows.map(r => r.vel_kmh), borderColor: cssVar("--series-1"), pointRadius: 0, tension: .2 }] }, options: { ...baseOpts("Horário", "km/h"), plugins: { legend: { display: false } } } });
}

/* =========================================================================
   Navegação
   ========================================================================= */
function buildNav() {
  const groups = {};
  VIEWS.forEach(v => (groups[v.group] ??= []).push(v));
  $("#nav").innerHTML = Object.entries(groups).map(([g, vs]) => `<div class="nav-group"><h4>${g}</h4>${
    vs.map(v => `<button class="nav-item" data-id="${v.id}"><span class="tag">${v.tag}</span>${v.title}</button>`).join("")}</div>`).join("");
  $("#nav").onclick = e => { const b = e.target.closest(".nav-item"); if (b) go(b.dataset.id); };
}
function go(id) {
  const v = VIEWS.find(x => x.id === id); if (!v) return;
  current = v; location.hash = id;
  charts.forEach(c => c.destroy()); charts = [];
  maps.forEach(m => m.remove()); maps = [];
  document.querySelectorAll(".nav-item").forEach(b => b.classList.toggle("active", b.dataset.id === id));
  $("#view-head").innerHTML = `<h1>${v.tag ? v.tag + " · " : ""}${v.title}</h1><p>${v.desc}</p>`;
  $("#controls").innerHTML = v.controls ? v.controls() : "";
  out.innerHTML = ""; status("");
  v.bind && v.bind();
  const exec = async () => {
    status("Consultando o banco…", "loading");
    charts.forEach(c => c.destroy()); charts = [];
    maps.forEach(m => m.remove()); maps = [];
    try { await v.run(v.controls ? ctl() : {}); if ($("#status").classList.contains("loading") && !$("#status").textContent.startsWith("Consultando histórico")) status(""); else status(""); }
    catch (err) { status("Erro: " + err.message, "error"); }
  };
  const btn = $("#run"); if (btn) btn.onclick = exec;
  exec();
  window.scrollTo(0, 0);
}

(async function init() {
  buildNav();
  try { META = await api("/api/meta"); }
  catch (e) { status("Não foi possível conectar ao banco: " + e.message, "error"); return; }
  go(VIEWS.some(v => v.id === location.hash.slice(1)) ? location.hash.slice(1) : "home");
})();
