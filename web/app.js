// EcoBici demand demo: every number comes from datos.json, built by `python -m ecobici.sitio`.
"use strict";

// Colors come from the site tokens (tokens.css, linked in index.html before this deferred script,
// so it has loaded when this runs). If that stylesheet fails to load, every color falls back to
// one neutral gray so the charts stay readable instead of getting empty colors.
const token = (name) => getComputedStyle(document.documentElement).getPropertyValue(name).trim() || "#8a8a8a";
// The palette has a light and a dark theme, so the colors are read again on every theme switch.
let TEXT, MUTED, RULE, SURFACE, ACCENT, FORECAST, BASELINE, NEUTRAL;
function readColors() {
  TEXT = token("--text"); MUTED = token("--muted"); RULE = token("--rule"); SURFACE = token("--surface"); ACCENT = token("--accent");
  FORECAST = token("--chart-1"); BASELINE = token("--chart-2"); NEUTRAL = token("--chart-neutral");
}
readColors();
const CONFIG = { responsive: true, displayModeBar: false };
const $ = (id) => document.getElementById(id);
const fmt = (x, d = 0) => new Intl.NumberFormat("es-AR", { minimumFractionDigits: d, maximumFractionDigits: d }).format(x);
const signed = (x, d = 0) => (x > 0 ? "+" : x < 0 ? "−" : "") + fmt(Math.abs(x), d);
const dayName = (iso) => new Date(`${iso}T12:00:00`).toLocaleDateString("es-AR", { weekday: "long", day: "numeric", month: "long" });

function layout(extra = {}) {
  return {
    paper_bgcolor: "rgba(0,0,0,0)", plot_bgcolor: "rgba(0,0,0,0)", separators: ",.",
    font: { color: TEXT, family: "IBM Plex Sans, Segoe UI, system-ui, sans-serif", size: 13 },
    margin: { l: 10, r: 16, t: 10, b: 10 }, hoverlabel: { bgcolor: SURFACE, bordercolor: RULE, font: { color: TEXT } },
    legend: { orientation: "h", y: 1.12, x: 0, font: { color: TEXT } }, ...extra,
    xaxis: { gridcolor: RULE, tickfont: { color: MUTED }, automargin: true, ...(extra.xaxis || {}) },
    yaxis: { gridcolor: RULE, tickfont: { color: MUTED }, automargin: true, zerolinecolor: RULE, ...(extra.yaxis || {}) },
  };
}

function el(tag, attrs = {}, ...children) {
  const node = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) { if (k === "class") node.className = v; else node.setAttribute(k, v); }
  node.append(...children.filter((c) => c !== null && c !== undefined));
  return node;
}

function metric(label, value, detail) {
  return el("article", { class: "metrica" }, el("p", { class: "etiqueta" }, label), el("p", { class: "valor" }, value), el("p", { class: "detalle" }, detail));
}

// Bilinear interpolation on the precomputed grid [holiday][rain][temp].
function interpolate(axis, value) {
  const v = Math.min(Math.max(value, axis[0]), axis[axis.length - 1]);
  let i = axis.findIndex((a, k) => k < axis.length - 1 && v <= axis[k + 1]);
  if (i < 0) i = axis.length - 2;
  return [i, (v - axis[i]) / (axis[i + 1] - axis[i])];
}

function scenario(day, grid, rain, temp, holiday) {
  const g = day.grilla[holiday ? 1 : 0];
  const [r, fr] = interpolate(grid.lluvia_mm, rain);
  const [t, ft] = interpolate(grid.temp_max, temp);
  const top = g[r][t] * (1 - ft) + g[r][t + 1] * ft;
  const bottom = g[r + 1][t] * (1 - ft) + g[r + 1][t + 1] * ft;
  return top * (1 - fr) + bottom * fr;
}

function render(data) {
  const report = data.reporte;
  const results = Object.fromEntries(report.prueba.map((r) => [r.modelo, r]));
  const model = results[data.modelo];
  const baseline = results["Promedio de las 4 semanas anteriores"];
  const naive = results["Mismo día de la semana anterior"];
  const f = data.fuente;

  $("intro").textContent = `Pronóstico de viajes por día con ${fmt(f.viajes_unicos)} viajes reales de EcoBici (${f.desde} a ${f.hasta}), ` +
    "el clima del día y los feriados. El modelo se entrenó hasta junio de 2025, se eligió con el segundo semestre de 2025 " +
    "y se midió una sola vez sobre 2026.";
  const better = Math.round((1 - model.mae / baseline.mae) * 100);
  $("metricas").replaceChildren(
    metric("Error promedio del modelo", `${fmt(model.mae)} viajes`, `por día, sobre ${fmt(report.viajes_promedio_prueba)} viajes diarios promedio (${fmt(model.wape * 100, 1)} % del total)`),
    metric("Error de la mejor referencia simple", `${fmt(baseline.mae)} viajes`, `promedio del mismo día en las 4 semanas anteriores (${fmt(baseline.wape * 100, 1)} %)`),
    metric("Mejora frente a la referencia", `${better} % menos error`, `repetir la semana anterior erra ${fmt(naive.mae)} viajes por día`),
  );
  $("metrica-explicada").textContent = "Por qué el error promedio en viajes: es lo que necesita quien planifica bicis y personal, " +
    "y se lee directo (“le erra por unos 800 viajes por día”). El porcentaje se calcula sobre el total de viajes y no día por día, " +
    "porque en los días de lluvia o feriado, con pocos viajes, un porcentaje diario exagera errores chicos.";

  const days = data.dias;
  const groups = Object.entries(report.importancia_por_grupo).filter(([, v]) => v > 0).reverse();
  // Runs again on a theme switch: Plotly.react repaints with the new colors and keeps the legend state.
  const drawCharts = () => {
    // Actual trips are a neutral area with a hairline edge and the forecast is the only colored line:
    // the two differ by form, not by hue, so they read apart in both themes and without color vision.
    Plotly.react("g-serie", [
      { x: days.map((d) => d.fecha), y: days.map((d) => d.viajes), name: "Viajes reales", type: "scatter", mode: "lines", line: { color: MUTED, width: 1 }, fill: "tozeroy", fillcolor: NEUTRAL,
        hovertemplate: "%{x|%d/%m}: %{y:,.0f} reales<extra></extra>" },
      { x: days.map((d) => d.fecha), y: days.map((d) => d.pronostico), name: "Pronóstico del modelo", type: "scatter", mode: "lines", line: { color: FORECAST, width: 2 },
        hovertemplate: "%{y:,.0f} pronosticados<extra></extra>" },
      { x: days.map((d) => d.fecha), y: days.map((d) => d.base), name: "Referencia (4 semanas)", type: "scatter", mode: "lines", line: { color: BASELINE, width: 1.5, dash: "dot" },
        hovertemplate: "%{y:,.0f} referencia<extra></extra>", visible: "legendonly" },
    ], layout({ height: 380, hovermode: "x unified", uirevision: "serie", yaxis: { title: { text: "Viajes por día", font: { color: MUTED } }, rangemode: "tozero" } }), CONFIG);
    Plotly.react("g-importancia", [{
      type: "bar", orientation: "h", x: groups.map(([, v]) => v), y: groups.map(([k]) => k), marker: { color: ACCENT, cornerradius: 4 },
      hovertemplate: "%{y}: el error sube %{x:,.0f} viajes por día sin esta información<extra></extra>",
    }], layout({ height: 260, xaxis: { title: { text: "Error extra (viajes/día)", font: { color: MUTED } } } }), CONFIG);
  };
  drawCharts();
  // Theme switch (tema.js fires it): repaint both charts with the colors of the new theme.
  document.addEventListener("themechange", () => { readColors(); drawCharts(); });
  $("n-serie").textContent = "Técnica: gradient boosting sobre la relación entre el día y el nivel de las 4 semanas anteriores, con clima y feriados. " +
    `Fuente: EcoBici, Buenos Aires Data (${f.licencia}); clima: ${data.clima.fuente} (${data.clima.licencia}). La referencia se puede activar en la leyenda.`;

  $("efectos").replaceChildren(...report.que_pasa_si.map((e) => el("li", {},
    el("span", {}, e.escenario), el("span", { class: "cifra" }, `${signed(e.cambio_pct, 0)} % (${signed(e.cambio_viajes)} viajes)`))));

  const select = $("c-dia");
  select.replaceChildren(...days.map((d, i) => el("option", { value: String(i) }, `${dayName(d.fecha)}${d.feriado ? " (feriado)" : ""}`)));
  const rain = $("c-lluvia"), temp = $("c-temp"), holiday = $("c-feriado");
  const loadDay = () => {
    const d = days[Number(select.value)];
    rain.value = Math.min(40, Math.round(d.lluvia_mm)); temp.value = Math.min(38, Math.max(6, Math.round(d.temp_max))); holiday.checked = !!d.feriado;
    update();
  };
  const update = () => {
    const d = days[Number(select.value)];
    $("o-lluvia").textContent = `${rain.value} mm`;
    $("o-temp").textContent = `${temp.value} °C`;
    const changed = Number(rain.value) !== Math.min(40, Math.round(d.lluvia_mm)) || Number(temp.value) !== Math.min(38, Math.max(6, Math.round(d.temp_max))) || holiday.checked !== !!d.feriado;
    // Untouched controls show the model's exact forecast; the grid (rounded sliders) is only for what-if scenarios.
    const value = changed ? scenario(d, data.grilla, Number(rain.value), Number(temp.value), holiday.checked) : d.pronostico;
    $("prueba").replaceChildren(
      metric(changed ? "Pronóstico con tu escenario" : "Pronóstico del modelo", `${fmt(value)} viajes`, changed ? `con el clima real pronosticó ${fmt(d.pronostico)}` : `error: ${signed(d.pronostico - d.viajes)} viajes`),
      metric("Viajes reales ese día", `${fmt(d.viajes)}`, `clima real: ${fmt(d.temp_max, 1)} °C de máxima, ${fmt(d.lluvia_mm, 1)} mm de lluvia${d.feriado_nombre ? ` · ${d.feriado_nombre}` : ""}`),
      metric("Referencia simple", `${fmt(d.base)} viajes`, "promedio del mismo día en las 4 semanas anteriores"));
  };
  select.addEventListener("change", loadDay);
  [rain, temp, holiday].forEach((c) => c.addEventListener("input", update));
  select.value = String(days.findIndex((d) => d.lluvia_mm >= 10 && !d.feriado) >= 0 ? days.findIndex((d) => d.lluvia_mm >= 10 && !d.feriado) : 0);
  loadDay();
  $("n-prueba").textContent = "El modelo usa el clima observado del día; en uso real se le daría el pronóstico del tiempo, que agrega su propio error. " +
    "No sabe de paros de transporte ni eventos, por eso falla en esos días.";

  $("pie").append(el("p", {}, `Datos: ${f.dataset} (${f.licencia}). Clima: ${data.clima.fuente} (${data.clima.licencia}), `,
    el("a", { href: "https://open-meteo.com/" }, "Weather data by Open-Meteo.com"),
    ", descargado una sola vez de su API gratuita para este proyecto de portfolio sin fines comerciales. ",
    "Feriados: calendario de Argentina de la biblioteca holidays."));
}

fetch("datos.json").then((r) => r.json()).then(render)
  .catch((error) => { $("intro").textContent = `No se pudieron cargar los datos (${error.message}). Prueba recargar la página.`; });
