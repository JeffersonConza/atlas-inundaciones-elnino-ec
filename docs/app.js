"use strict";

const DEFAULT_LIMITATIONS = [
  "El radar Sentinel-1 subestima la inundación en zonas urbanas (agua entre edificios).",
  "Sentinel-1 no pasa a diario: inundaciones breves pueden no quedar registradas.",
  "Este método no detecta deslizamientos ni movimientos en masa.",
  "No incluye cultivos permanentes (cacao, plátano) ni pastos (solo WorldCover clase 40).",
];

const state = {
  mode: "loading", // "impact" | "baseline" | "empty"
  rows: [],
  sortKey: "poblacion_expuesta",
  sortDir: "desc",
  query: "",
  synthetic: false,
};

function slugify(name) {
  return String(name || "")
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "_")
    .replace(/^_+|_+$/g, "");
}

function toNum(value) {
  if (value === null || value === undefined || value === "") return NaN;
  const n = Number(value);
  return Number.isFinite(n) ? n : NaN;
}

function fmtInt(value) {
  const n = toNum(value);
  if (!Number.isFinite(n)) return "—";
  return Math.round(n).toLocaleString("es-EC").replace(/[.,]/g, " ");
}

function fmtNum(value, decimals = 1) {
  const n = toNum(value);
  if (!Number.isFinite(n)) return "—";
  const fixed = n.toFixed(decimals);
  const [intPart, decPart] = fixed.split(".");
  const grouped = intPart.replace(/\B(?=(\d{3})+(?!\d))/g, " ");
  return decPart !== undefined ? `${grouped},${decPart}` : grouped;
}

function fmtPct(value, decimals = 1) {
  const n = toNum(value);
  if (!Number.isFinite(n)) return "—";
  return `${fmtNum(n, decimals)} %`;
}

function safePct(num, den) {
  if (!Number.isFinite(den) || den <= 0) return NaN;
  return (100 * num) / den;
}

function parseBool(value) {
  return String(value).trim().toLowerCase() === "true" || value === true;
}

function parseCsv(text) {
  const lines = text.replace(/\r\n/g, "\n").split("\n").filter((l) => l.trim().length > 0);
  if (lines.length < 2) return [];
  const headers = splitCsvLine(lines[0]);
  return lines.slice(1).map((line) => {
    const vals = splitCsvLine(line);
    const obj = {};
    headers.forEach((h, i) => {
      obj[h.trim()] = vals[i] !== undefined ? vals[i].trim() : "";
    });
    return obj;
  });
}

function splitCsvLine(line) {
  const out = [];
  let current = "";
  let inQuotes = false;
  for (let i = 0; i < line.length; i += 1) {
    const ch = line[i];
    if (ch === '"') {
      if (inQuotes && line[i + 1] === '"') {
        current += '"';
        i += 1;
      } else {
        inQuotes = !inQuotes;
      }
    } else if (ch === "," && !inQuotes) {
      out.push(current);
      current = "";
    } else {
      current += ch;
    }
  }
  out.push(current);
  return out;
}

function applyTheme(theme) {
  document.documentElement.setAttribute("data-theme", theme);
  const btn = document.getElementById("theme-toggle");
  if (btn) btn.textContent = theme === "dark" ? "Tema claro" : "Tema oscuro";
}

function initTheme() {
  const saved = localStorage.getItem("atlas-theme");
  if (saved === "light" || saved === "dark") {
    applyTheme(saved);
  } else {
    const prefersDark = window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches;
    applyTheme(prefersDark ? "dark" : "light");
  }
  const btn = document.getElementById("theme-toggle");
  if (btn) {
    btn.addEventListener("click", () => {
      const current = document.documentElement.getAttribute("data-theme") === "dark" ? "dark" : "light";
      const next = current === "dark" ? "light" : "dark";
      localStorage.setItem("atlas-theme", next);
      applyTheme(next);
    });
  }
}

function showBanner(type, message) {
  const bar = document.getElementById("status-banner");
  const text = document.getElementById("status-banner-text");
  if (!bar || !text) return;
  bar.classList.remove("hidden", "is-info", "is-danger");
  bar.classList.add(type === "danger" ? "is-danger" : "is-info");
  text.textContent = message;
}

function setText(id, text) {
  const el = document.getElementById(id);
  if (el) el.textContent = text;
}

function renderMetadata(meta) {
  if (!meta) return;
  setText("page-title", `Atlas de inundaciones El Niño 2026–27 — ${meta.provincia || "Manabí"}`);
  setText("period-line", `Periodo: ${meta.fecha_inicio || "2026-08-29"} → ${meta.fecha_corte || "—"}`);
  setText("generated-at", `D-009 v${meta.version_esquema || "1.0"} · ${meta.generado_el || ""}`);
  if (meta.metodologia) setText("methodology-text", meta.metodologia);
  const scopeNote = document.getElementById("scope-note");
  if (scopeNote) {
    if (meta.etiqueta_alcance) {
      scopeNote.textContent = `Alcance: ${meta.etiqueta_alcance}.`;
      scopeNote.classList.remove("hidden");
    } else {
      scopeNote.classList.add("hidden");
    }
  }
  const covNote = document.getElementById("coverage-note");
  if (covNote && (meta.criterio_cobertura || meta.nota_cobertura)) {
    const usesSens = /sensib/i.test(meta.criterio_cobertura || "");
    const prefix = usesSens
      ? "(!) Cobertura radar sensible menor al 50 % (máscara de exclusión GFM) → cifras probablemente subestimadas."
      : "(!) Cobertura radar observada menor al 50 % → cifras probablemente subestimadas.";
    covNote.textContent = meta.nota_cobertura ? `${prefix} ${meta.nota_cobertura}` : prefix;
  }
  if (meta.nota_validacion) {
    const vBox = document.getElementById("validation-text");
    if (vBox) vBox.innerHTML = `<strong>Validación (MVP 6):</strong> ${escapeHtml(meta.nota_validacion)}`;
  }

  const srcList = document.getElementById("sources-list");
  if (srcList) {
    srcList.innerHTML = "";
    const items = [];
    const floodLabel = meta.n_escenas > 0
      ? `${meta.fuente_inundacion || "Copernicus GFM"} (${meta.n_escenas} escenas)`
      : (meta.fuente_inundacion || "Copernicus GFM");
    items.push(["Inundación", floodLabel]);
    const fe = meta.fuentes_exposicion || {};
    if (fe.poblacion) items.push(["Población", fe.poblacion]);
    if (fe.osm) items.push(["Infraestructura OSM", fe.osm]);
    if (fe.cultivos) items.push(["Cultivos anuales", fe.cultivos]);
    items.forEach(([k, v]) => {
      const li = document.createElement("li");
      li.innerHTML = `<strong>${escapeHtml(k)}:</strong> ${escapeHtml(v)}`;
      srcList.appendChild(li);
    });
  }

  const limList = document.getElementById("limitations-list");
  if (limList) {
    const lims = Array.isArray(meta.limitaciones) ? [...meta.limitaciones] : [...DEFAULT_LIMITATIONS];
    if (!lims.some((x) => /cultivos permanentes|clase 40/i.test(x))) {
      lims.push(DEFAULT_LIMITATIONS[3]);
    }
    limList.innerHTML = "";
    lims.forEach((item) => {
      const li = document.createElement("li");
      li.textContent = item;
      limList.appendChild(li);
    });
  }

  if (meta.sintetico) {
    state.synthetic = true;
    showBanner("danger", "DATOS DE PRUEBA (sintéticos): no representan una estimación real ni son publicables.");
  }
}

function escapeHtml(text) {
  return String(text || "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function aggregateBaselineByCanton(parishRows) {
  const map = new Map();
  parishRows.forEach((r) => {
    const key = r.canton_codigo || r.canton;
    if (!map.has(key)) {
      map.set(key, {
        canton_codigo: r.canton_codigo,
        canton: r.canton,
        n_parroquias: 0,
        area_km2: 0,
        area_inundada_km2: NaN,
        pct_inundada: NaN,
        poblacion_total: 0,
        poblacion_expuesta: NaN,
        escuelas_total: 0,
        escuelas_expuestas: NaN,
        salud_total: 0,
        salud_expuestos: NaN,
        vias_total_km: 0,
        vias_expuestas_km: NaN,
        cultivos_total_ha: 0,
        cultivos_expuestos_ha: NaN,
        cobertura_baja: false,
      });
    }
    const acc = map.get(key);
    acc.n_parroquias += 1;
    acc.area_km2 += toNum(r.area_km2) || 0;
    acc.poblacion_total += toNum(r.population) || 0;
    acc.escuelas_total += toNum(r.schools_count) || 0;
    acc.salud_total += toNum(r.health_count) || 0;
    acc.vias_total_km += toNum(r.roads_km) || 0;
    acc.cultivos_total_ha += toNum(r.cropland_ha) || 0;
  });
  return Array.from(map.values());
}

function renderKpis() {
  if (state.mode === "impact") {
    const sum = (key) => state.rows.reduce((acc, r) => acc + (toNum(r[key]) || 0), 0);
    const totalArea = sum("area_km2");
    const floodArea = sum("area_inundada_km2");
    const totalPop = sum("poblacion_total");
    const expPop = sum("poblacion_expuesta");
    const totalEsc = sum("escuelas_total");
    const expEsc = sum("escuelas_expuestas");
    const totalSal = sum("salud_total");
    const expSal = sum("salud_expuestos");
    const totalVias = sum("vias_total_km");
    const expVias = sum("vias_expuestas_km");
    const totalCult = sum("cultivos_total_ha");
    const expCult = sum("cultivos_expuestos_ha");

    setText("kpi-flood", `${fmtNum(floodArea)} km²`);
    setText("kpi-flood-sub", `${fmtPct(safePct(floodArea, totalArea))} de ${fmtNum(totalArea, 0)} km²`);
    setText("kpi-pop", fmtInt(expPop));
    setText("kpi-pop-sub", `${fmtPct(safePct(expPop, totalPop))} de ${fmtInt(totalPop)}`);
    setText("kpi-schools", fmtInt(expEsc));
    setText("kpi-schools-sub", `de ${fmtInt(totalEsc)} registradas`);
    setText("kpi-health", fmtInt(expSal));
    setText("kpi-health-sub", `de ${fmtInt(totalSal)} registrados`);
    setText("kpi-roads", `${fmtNum(expVias)} km`);
    setText("kpi-roads-sub", `de ${fmtNum(totalVias)} km (OSM)`);
    setText("kpi-crops", `${fmtNum(expCult, 0)} ha`);
    setText("kpi-crops-sub", `de ${fmtNum(totalCult, 0)} ha (WorldCover c. 40)`);
  } else if (state.mode === "baseline") {
    const sum = (key) => state.rows.reduce((acc, r) => acc + (toNum(r[key]) || 0), 0);
    setText("kpi-flood", "Pendiente");
    setText("kpi-flood-sub", `Superficie base: ${fmtNum(sum("area_km2"), 0)} km²`);
    setText("kpi-pop", fmtInt(sum("poblacion_total")));
    setText("kpi-pop-sub", "Población base (WorldPop 2026)");
    setText("kpi-schools", fmtInt(sum("escuelas_total")));
    setText("kpi-schools-sub", "Escuelas base (HOTOSM)");
    setText("kpi-health", fmtInt(sum("salud_total")));
    setText("kpi-health-sub", "Salud base (HOTOSM)");
    setText("kpi-roads", `${fmtNum(sum("vias_total_km"), 0)} km`);
    setText("kpi-roads-sub", "Red vial base (EPSG:32717)");
    setText("kpi-crops", `${fmtNum(sum("cultivos_total_ha"), 0)} ha`);
    setText("kpi-crops-sub", "Cultivos anuales base (clase 40)");
  }
}

function updateColumnHeaders() {
  const isBase = state.mode === "baseline";
  const defs = [
    ["th-pop", isBase ? "poblacion_total" : "poblacion_expuesta", isBase ? "Pob. total" : "Pob. exp."],
    ["th-schools", isBase ? "escuelas_total" : "escuelas_expuestas", isBase ? "Escuelas" : "Esc. exp."],
    ["th-health", isBase ? "salud_total" : "salud_expuestos", isBase ? "Salud" : "Salud exp."],
    ["th-roads", isBase ? "vias_total_km" : "vias_expuestas_km", isBase ? "Vías total (km)" : "Vías (km)"],
    ["th-crops", isBase ? "cultivos_total_ha" : "cultivos_expuestos_ha", isBase ? "Cult. anuales total (ha)" : "Cult. anuales (ha)"],
  ];
  defs.forEach(([id, sortKey, label]) => {
    const th = document.getElementById(id);
    if (!th) return;
    th.dataset.sort = sortKey;
    th.textContent = label;
  });
  const baseNote = document.getElementById("baseline-note");
  if (baseNote) baseNote.classList.toggle("hidden", !isBase);
}

function renderTable() {
  const tbody = document.getElementById("cantons-tbody");
  if (!tbody) return;
  updateColumnHeaders();

  if (state.mode === "empty") {
    tbody.innerHTML = '<tr><td colspan="10" class="empty-cell">Todavía no se han publicado resultados validados (<code>docs/data/resumen_cantones.csv</code> y <code>docs/data/manabi_impacto_meta.json</code>).</td></tr>';
    return;
  }

  const q = state.query.trim().toLowerCase();
  const filtered = state.rows.filter((r) => !q || String(r.canton || "").toLowerCase().includes(q));
  const sorted = [...filtered].sort((a, b) => {
    const k = state.sortKey;
    const va = a[k];
    const vb = b[k];
    const na = toNum(va);
    const nb = toNum(vb);
    let cmp;
    if (k === "canton") {
      cmp = String(va || "").localeCompare(String(vb || ""), "es");
    } else if (Number.isFinite(na) || Number.isFinite(nb)) {
      const xa = Number.isFinite(na) ? na : -Infinity;
      const xb = Number.isFinite(nb) ? nb : -Infinity;
      cmp = xa - xb;
    } else {
      cmp = String(va || "").localeCompare(String(vb || ""), "es");
    }
    return state.sortDir === "asc" ? cmp : -cmp;
  });

  if (sorted.length === 0) {
    tbody.innerHTML = '<tr><td colspan="10" class="empty-cell">No hay cantones que coincidan con la búsqueda.</td></tr>';
    return;
  }

  const hasLowCov = state.mode === "impact" && state.rows.some((r) => parseBool(r.cobertura_baja));
  const covNote = document.getElementById("coverage-note");
  if (covNote) covNote.classList.toggle("hidden", !hasLowCov);

  tbody.innerHTML = "";
  sorted.forEach((r) => {
    const tr = document.createElement("tr");
    const isLow = state.mode === "impact" && parseBool(r.cobertura_baja);
    if (isLow) tr.classList.add("low-cov");

    const slug = slugify(r.canton);
    const badge = isLow ? '<span class="badge-low" title="Cobertura radar baja (<50 %) → cifras probablemente subestimadas">(!)</span>' : "";
    const fichaCell = state.mode === "impact" && !state.synthetic
      ? `<a class="card-link" href="./fichas/ficha_${slug}.png">PNG</a><a class="card-link" href="./fichas/ficha_${slug}.pdf">PDF</a>`
      : "—";

    const popDisplay = state.mode === "impact" ? fmtInt(r.poblacion_expuesta) : fmtInt(r.poblacion_total);
    const escDisplay = state.mode === "impact" ? fmtInt(r.escuelas_expuestas) : fmtInt(r.escuelas_total);
    const salDisplay = state.mode === "impact" ? fmtInt(r.salud_expuestos) : fmtInt(r.salud_total);
    const viaDisplay = state.mode === "impact" ? fmtNum(r.vias_expuestas_km) : fmtNum(r.vias_total_km);
    const cultDisplay = state.mode === "impact" ? fmtNum(r.cultivos_expuestos_ha, 0) : fmtNum(r.cultivos_total_ha, 0);

    tr.innerHTML = `
      <td><strong>${escapeHtml(r.canton)}</strong>${badge}</td>
      <td class="num">${fmtInt(r.n_parroquias)}</td>
      <td class="num">${fmtNum(r.area_inundada_km2)}</td>
      <td class="num">${fmtPct(r.pct_inundada)}</td>
      <td class="num">${popDisplay}</td>
      <td class="num">${escDisplay}</td>
      <td class="num">${salDisplay}</td>
      <td class="num">${viaDisplay}</td>
      <td class="num">${cultDisplay}</td>
      <td>${fichaCell}</td>
    `;
    tbody.appendChild(tr);
  });

  document.querySelectorAll("th[data-sort]").forEach((th) => {
    th.classList.remove("sort-asc", "sort-desc");
    if (th.dataset.sort === state.sortKey) {
      th.classList.add(state.sortDir === "asc" ? "sort-asc" : "sort-desc");
    }
  });
}

function bindControls() {
  const input = document.getElementById("canton-search");
  if (input) {
    input.addEventListener("input", (ev) => {
      state.query = ev.target.value || "";
      renderTable();
    });
  }
  document.querySelectorAll("th[data-sort]").forEach((th) => {
    th.addEventListener("click", () => {
      const key = th.dataset.sort;
      if (state.sortKey === key) {
        state.sortDir = state.sortDir === "asc" ? "desc" : "asc";
      } else {
        state.sortKey = key;
        state.sortDir = key === "canton" ? "asc" : "desc";
      }
      renderTable();
    });
  });
}

async function fetchJsonIfExists(url) {
  const resp = await fetch(url, { cache: "no-store" });
  if (!resp.ok) return null;
  return resp.json();
}

async function fetchTextIfExists(url) {
  const resp = await fetch(url, { cache: "no-store" });
  if (!resp.ok) return null;
  return resp.text();
}

async function loadData() {
  const allowSynthetic = new URLSearchParams(window.location.search).get("prueba") === "1";

  try {
    const [meta, impactCsv] = await Promise.all([
      fetchJsonIfExists("./data/manabi_impacto_meta.json").catch(() => null),
      fetchTextIfExists("./data/resumen_cantones.csv").catch(() => null),
    ]);

    if (meta && impactCsv) {
      if (meta.sintetico && !allowSynthetic) {
        // Guardia de publicación: datos sintéticos ocultos salvo ?prueba=1
        const loadedBase = await loadBaselineFromDocs();
        showBanner(
          "info",
          loadedBase
            ? "Los datos de impacto actuales son sintéticos y no se muestran. Mostrando únicamente la exposición base real de Manabí (usa ?prueba=1 para vista previa de prueba)."
            : "Los datos de impacto actuales son sintéticos y no son publicables (usa ?prueba=1 para vista previa de prueba)."
        );
        return;
      }

      renderMetadata(meta);
      state.mode = "impact";
      state.rows = parseCsv(impactCsv);
      state.sortKey = "poblacion_expuesta";
      state.sortDir = "desc";
      renderKpis();
      renderTable();
      return;
    }

    const loadedBase = await loadBaselineFromDocs();
    if (impactCsv && !meta) {
      showBanner(
        "info",
        loadedBase
          ? "No se encontró ./data/manabi_impacto_meta.json (obligatorio para mostrar cifras de impacto). Mostrando únicamente la exposición base real de Manabí."
          : "No se encontró ./data/manabi_impacto_meta.json; las cifras de impacto no se muestran sin metadatos de fecha, fuente y validación."
      );
      return;
    }

    if (loadedBase) {
      showBanner(
        "info",
        "En preparación: mostrando la exposición base real de Manabí (no expuesta a inundación). Las estimaciones de inundación se publicarán tras procesar Copernicus GFM y validar contra EMSR936."
      );
      return;
    }

    state.mode = "empty";
    showBanner(
      "info",
      "En preparación: pendiente de publicar la corrida validada de Copernicus GFM (T-13 / T-15 / T-20)."
    );
    renderTable();
  } catch (err) {
    state.mode = "empty";
    showBanner("info", `No fue posible cargar los datos locales (${err.message}).`);
    renderTable();
  }
}

async function loadBaselineFromDocs() {
  const baseCsv = await fetchTextIfExists("./data/manabi_exposicion_base.csv").catch(() => null);
  if (!baseCsv) {
    state.mode = "empty";
    renderTable();
    return false;
  }
  state.mode = "baseline";
  state.rows = aggregateBaselineByCanton(parseCsv(baseCsv));
  state.sortKey = "poblacion_total";
  state.sortDir = "desc";
  renderKpis();
  renderTable();
  return true;
}

initTheme();
bindControls();
loadData();
