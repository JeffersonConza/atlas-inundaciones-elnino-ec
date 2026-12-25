"use strict";

const DEFAULT_LIMITATIONS = [
  "El radar Sentinel-1 subestima la inundación en zonas urbanas (agua entre edificios).",
  "Sentinel-1 no pasa a diario: inundaciones breves pueden no quedar registradas.",
  "Este método no detecta deslizamientos ni movimientos en masa.",
  "No incluye cultivos permanentes (cacao, plátano) ni pastos (solo WorldCover clase 40).",
  "GFM solo detecta agua fuera de su máscara de exclusión (relieve alto sobre el drenaje, vegetación densa, zonas urbanas, sombra de radar): las cifras son un mínimo detectado en llanuras.",
];

const WHATSAPP_CARDS = [
  {
    file: "./assets/whatsapp/01_antes_inundacion.png",
    title: "1. Antes de una inundación",
    source: "Fuente oficial: SNGR (Alístate Ecuador · alertasecuador.gob.ec/el_nino).",
  },
  {
    file: "./assets/whatsapp/02_durante.png",
    title: "2. Durante una inundación",
    source: "Fuentes oficiales: SNGR y ECU 911 (+ consejo general D-008).",
  },
  {
    file: "./assets/whatsapp/03_despues.png",
    title: "3. Después de una inundación",
    source: "Fuentes oficiales: MSP y SNGR (+ consejo general D-008).",
  },
  {
    file: "./assets/whatsapp/04_mochila.png",
    title: "4. Mochila de emergencia (3 días)",
    source: "Fuente oficial: SNGR (Plan Familiar de Emergencias).",
  },
  {
    file: "./assets/whatsapp/05_estafas_911.png",
    title: "5. Evita estafas y usa bien el 9-1-1",
    source: "Fuentes oficiales: ECU 911, ARCOTEL, SNGR y MINTEL (+ D-008).",
  },
];

const BASEMAPS = {
  light: {
    url: "https://{s}.basemaps.cartocdn.com/light_all/{z}/{x}/{y}{r}.png",
    options: {
      attribution: "&copy; OpenStreetMap &copy; CARTO",
      subdomains: "abcd",
      maxZoom: 19,
    },
  },
  dark: {
    url: "https://{s}.basemaps.cartocdn.com/dark_all/{z}/{x}/{y}{r}.png",
    options: {
      attribution: "&copy; OpenStreetMap &copy; CARTO",
      subdomains: "abcd",
      maxZoom: 19,
    },
  },
  satellite: {
    url: "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}",
    options: {
      attribution: "Tiles &copy; Esri — Source: Esri, Maxar, Earthstar Geographics",
      maxZoom: 19,
    },
  },
  osm: {
    url: "https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png",
    options: {
      attribution: "&copy; OpenStreetMap contributors",
      maxZoom: 19,
    },
  },
};

const state = {
  mode: "loading", // "impact" | "baseline" | "empty"
  rows: [],
  sortKey: "poblacion_expuesta",
  sortDir: "desc",
  query: "",
  synthetic: false,
  meta: null,
  hasSensitiveCol: false,
  emsrCantons: new Set(),
  // Leaflet
  map: null,
  baseLayer: null,
  parrLayer: null,
  gfmLayer: null,
  emsrLayer: null,
  parrGeoJson: null,
  gfmGeoJson: null,
  emsrGeoJson: null,
  fullBounds: null,
  cantonBounds: new Map(),
  metric: "pct_inundada",
  basemapMode: "auto",
  // Lightbox
  modalItems: [],
  modalIndex: 0,
  lastFocused: null,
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

function escapeHtml(text) {
  return String(text ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

function setText(id, text) {
  const el = document.getElementById(id);
  if (el) el.textContent = text;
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

/* ---------------- Tema claro / oscuro ---------------- */

function getCurrentTheme() {
  return document.documentElement.getAttribute("data-theme") === "dark" ? "dark" : "light";
}

function applyTheme(theme) {
  document.documentElement.setAttribute("data-theme", theme);
  const btn = document.getElementById("theme-toggle");
  if (btn) btn.textContent = theme === "dark" ? "Tema claro" : "Tema oscuro";
  if (state.map && state.basemapMode === "auto") {
    updateBasemap();
  }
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
      const next = getCurrentTheme() === "dark" ? "light" : "dark";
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

/* ---------------- Metadatos y KPIs ---------------- */

function renderMetadata(meta) {
  state.meta = meta;
  if (!meta) return;
  setText("page-title", `Atlas de inundaciones El Niño 2026–27 — ${meta.provincia || "Manabí"}`);
  setText("period-line", `Periodo: ${meta.fecha_inicio || "2026-08-29"} → ${meta.fecha_corte || "—"}`);
  const genDate = meta.generado_el ? String(meta.generado_el).slice(0, 10) : "";
  setText("generated-at", `D-009 v${meta.version_esquema || "1.0"}${genDate ? ` · ${genDate}` : ""}`);

  if (Number.isFinite(toNum(meta.pct_area_sensible_provincia))) {
    setText("coverage-pill", `Área sensible GFM: ${fmtPct(meta.pct_area_sensible_provincia)}`);
  }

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
    items.push(["Límites", "INEC vía HDX COD-AB Ecuador (75 parroquias, 22 cantones)"]);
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

function renderKpis() {
  const sum = (key) => state.rows.reduce((acc, r) => acc + (toNum(r[key]) || 0), 0);
  if (state.mode === "impact") {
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

    setText("kpi-flood", `${fmtNum(floodArea, 2)} km²`);
    setText("kpi-flood-sub", `${fmtPct(safePct(floodArea, totalArea))} de ${fmtNum(totalArea, 0)} km²`);
    setText("kpi-pop", fmtInt(expPop));
    setText("kpi-pop-sub", `${fmtPct(safePct(expPop, totalPop))} de ${fmtInt(totalPop)}`);
    setText("kpi-schools", fmtInt(expEsc));
    setText("kpi-schools-sub", `de ${fmtInt(totalEsc)} registradas`);
    setText("kpi-health", fmtInt(expSal));
    setText("kpi-health-sub", `de ${fmtInt(totalSal)} registrados`);
    setText("kpi-roads", `${fmtNum(expVias, 2)} km`);
    setText("kpi-roads-sub", `de ${fmtNum(totalVias, 0)} km (OSM)`);
    setText("kpi-crops", `${fmtNum(expCult, 1)} ha`);
    setText("kpi-crops-sub", `de ${fmtNum(totalCult, 0)} ha (WorldCover c. 40)`);
  } else if (state.mode === "baseline") {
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

/* ---------------- Mapa interactivo Leaflet ---------------- */

function getMetricColor(metric, val) {
  const n = toNum(val) || 0;
  if (metric === "poblacion_expuesta") {
    if (n >= 500) return "#9a3412";
    if (n >= 100) return "#c2410c";
    if (n >= 20) return "#ea580c";
    if (n >= 1) return "#fdba74";
    return "#f1f5f9";
  }
  if (n >= 1.5) return "#0c4a6e";
  if (n >= 0.5) return "#0369a1";
  if (n >= 0.1) return "#38bdf8";
  if (n > 0) return "#bae6fd";
  return "#f1f5f9";
}

function parishStyle(feature) {
  const props = feature.properties || {};
  const val = props[state.metric];
  return {
    fillColor: getMetricColor(state.metric, val),
    weight: 1,
    opacity: 0.9,
    color: getCurrentTheme() === "dark" ? "#64748b" : "#475569",
    fillOpacity: 0.58,
  };
}

function renderMapLegend() {
  const el = document.getElementById("map-legend");
  if (!el) return;
  const rows = state.metric === "poblacion_expuesta"
    ? [
      ["#f1f5f9", "0 hab."],
      ["#fdba74", "1–19 hab."],
      ["#ea580c", "20–99 hab."],
      ["#c2410c", "100–499 hab."],
      ["#9a3412", "≥ 500 hab."],
    ]
    : [
      ["#f1f5f9", "0 %"],
      ["#bae6fd", "> 0–0,1 %"],
      ["#38bdf8", "0,1–0,5 %"],
      ["#0369a1", "0,5–1,5 %"],
      ["#0c4a6e", "≥ 1,5 %"],
    ];
  const title = state.metric === "poblacion_expuesta"
    ? "Población expuesta (parroquia)"
    : "% área inundada (parroquia)";
  el.innerHTML = `
    <div class="map-legend-title">${escapeHtml(title)}</div>
    ${rows.map(([c, label]) => `<div class="legend-row"><span class="legend-box" style="background:${c}"></span><span>${escapeHtml(label)}</span></div>`).join("")}
    <div class="legend-row" style="margin-top:0.35rem; padding-top:0.3rem; border-top:1px solid rgba(148,163,184,0.45);">
      <span class="legend-box" style="background:#0284c7; border-color:#082f49;"></span><span>GFM (radar Sentinel-1)</span>
    </div>
    <div class="legend-row">
      <span class="legend-box" style="background:#dc2626; border-color:#7f1d1d;"></span><span>EMSR939 (San Vicente)</span>
    </div>
  `;
}

function updateBasemap() {
  if (!state.map || typeof L === "undefined") return;
  if (state.baseLayer) {
    state.map.removeLayer(state.baseLayer);
  }
  let key = state.basemapMode;
  if (key === "auto") {
    key = getCurrentTheme() === "dark" ? "dark" : "light";
  }
  const spec = BASEMAPS[key] || BASEMAPS.light;
  state.baseLayer = L.tileLayer(spec.url, spec.options).addTo(state.map);
  state.baseLayer.bringToBack();
}

function buildPopupHtml(props) {
  const canton = props.canton || "";
  const parr = props.parroquia || "";
  const isLow = Boolean(props.cobertura_baja);
  const sensText = Number.isFinite(toNum(props.pct_area_sensible))
    ? fmtPct(props.pct_area_sensible)
    : "—";
  const hasEmsrNote = state.emsrCantons.has(canton) && parr.toLowerCase() === "san vicente"
    ? '<p style="color:#b91c1c; font-weight:600;">Incluye capa complementaria EMSR939 (8-dic-2026).</p>'
    : "";
  const cardBtn = !state.synthetic
    ? `<div class="popup-actions"><button type="button" class="popup-btn" data-open-canton="${escapeHtml(canton)}">Ver ficha de ${escapeHtml(canton)}</button></div>`
    : "";
  return `
    <div class="map-popup">
      <h4>${escapeHtml(parr)}${isLow ? " (!)" : ""}</h4>
      <p><strong>Cantón:</strong> ${escapeHtml(canton)}</p>
      <p><strong>Área inundada:</strong> ${fmtNum(props.area_inundada_km2, 2)} km² (${fmtPct(props.pct_inundada)})</p>
      <p><strong>Población expuesta:</strong> ${fmtInt(props.poblacion_expuesta)} de ${fmtInt(props.poblacion_total)}</p>
      <p><strong>Escuelas / Salud:</strong> ${fmtInt(props.escuelas_expuestas)} / ${fmtInt(props.salud_expuestos)}</p>
      <p><strong>Vías / Cultivos:</strong> ${fmtNum(props.vias_expuestas_km, 2)} km / ${fmtNum(props.cultivos_expuestos_ha, 1)} ha</p>
      <p><strong>Área sensible GFM:</strong> ${sensText} · ${fmtInt(props.n_observaciones)} pasadas</p>
      ${hasEmsrNote}
      ${cardBtn}
    </div>
  `;
}

function populateCantonSelect(cantons) {
  const select = document.getElementById("map-canton-select");
  if (!select) return;
  select.innerHTML = '<option value="">Todo Manabí</option>';
  [...cantons].sort((a, b) => a.localeCompare(b, "es")).forEach((name) => {
    const opt = document.createElement("option");
    opt.value = name;
    opt.textContent = name;
    select.appendChild(opt);
  });
}

function focusCantonOnMap(cantonName) {
  if (!state.map) return;
  const select = document.getElementById("map-canton-select");
  if (select) select.value = cantonName || "";
  if (!cantonName) {
    if (state.fullBounds) state.map.fitBounds(state.fullBounds, { padding: [16, 16] });
    return;
  }
  const b = state.cantonBounds.get(cantonName);
  if (b && b.isValid()) {
    state.map.fitBounds(b, { padding: [26, 26], maxZoom: 13 });
  }
}

function focusEmsrOnMap() {
  if (!state.map) return;
  if (state.emsrLayer && state.emsrLayer.getBounds().isValid()) {
    state.map.fitBounds(state.emsrLayer.getBounds(), { padding: [48, 48], maxZoom: 14 });
    const select = document.getElementById("map-canton-select");
    if (select) select.value = "San Vicente";
    return;
  }
  focusCantonOnMap("San Vicente");
}

function showMapFallback(message) {
  const mapEl = document.getElementById("map");
  const fb = document.getElementById("map-fallback");
  const leg = document.getElementById("map-legend");
  if (mapEl) mapEl.classList.add("hidden");
  if (leg) leg.classList.add("hidden");
  if (fb) {
    fb.textContent = message;
    fb.classList.remove("hidden");
  }
}

async function initMap() {
  if (state.mode !== "impact") {
    showMapFallback("El mapa de inundación se muestra únicamente cuando hay una corrida real validada (no sintética).");
    return;
  }
  if (typeof L === "undefined") {
    showMapFallback("No se pudo cargar la librería Leaflet (posible falta de conexión a Internet). Las fichas PNG/PDF y la tabla siguen disponibles abajo.");
    return;
  }

  try {
    const [parrData, gfmData, emsrData] = await Promise.all([
      fetchJsonIfExists("./data/manabi_parroquias_web.geojson"),
      fetchJsonIfExists("./data/manabi_inundacion_gfm_web.geojson"),
      fetchJsonIfExists("./data/manabi_inundacion_emsr_web.geojson"),
    ]);

    if (!parrData) {
      showMapFallback("Aún no se han exportado las capas GeoJSON del mapa (docs/data/manabi_parroquias_web.geojson).");
      return;
    }

    state.parrGeoJson = parrData;
    state.gfmGeoJson = gfmData;
    state.emsrGeoJson = emsrData;
    state.emsrCantons = new Set(["San Vicente"]);

    state.map = L.map("map", {
      zoomControl: true,
      scrollWheelZoom: false,
    }).setView([-0.85, -80.15], 8);

    updateBasemap();
    renderMapLegend();

    const cantonNames = new Set();
    state.parrLayer = L.geoJSON(parrData, {
      style: parishStyle,
      onEachFeature: (feature, layer) => {
        const props = feature.properties || {};
        const c = props.canton || "";
        if (c) {
          cantonNames.add(c);
          const lb = layer.getBounds();
          if (state.cantonBounds.has(c)) {
            state.cantonBounds.get(c).extend(lb);
          } else {
            state.cantonBounds.set(c, L.latLngBounds(lb.getSouthWest(), lb.getNorthEast()));
          }
        }
        layer.bindPopup(() => buildPopupHtml(props), { maxWidth: 280 });
        layer.on({
          mouseover: (ev) => {
            ev.target.setStyle({ weight: 2.2, color: "#0f172a", fillOpacity: 0.72 });
          },
          mouseout: (ev) => {
            if (state.parrLayer) state.parrLayer.resetStyle(ev.target);
          },
        });
      },
    }).addTo(state.map);

    populateCantonSelect(cantonNames);
    state.fullBounds = state.parrLayer.getBounds();
    state.map.fitBounds(state.fullBounds, { padding: [16, 16] });

    if (gfmData) {
      state.gfmLayer = L.geoJSON(gfmData, {
        interactive: false,
        style: {
          fillColor: "#0284c7",
          color: "#082f49",
          weight: 0.8,
          fillOpacity: 0.75,
        },
      }).addTo(state.map);
    }

    if (emsrData) {
      state.emsrLayer = L.geoJSON(emsrData, {
        style: {
          fillColor: "#dc2626",
          color: "#7f1d1d",
          weight: 1.2,
          fillOpacity: 0.82,
        },
        onEachFeature: (feature, layer) => {
          const p = feature.properties || {};
          layer.bindPopup(
            `<div class="map-popup"><h4>${escapeHtml(p.evento || "EMSR")} (complementario)</h4>` +
            `<p><strong>Fuente:</strong> ${escapeHtml(p.fuente || "Copernicus EMS Rapid Mapping")}</p>` +
            `<p><strong>Imagen:</strong> ${escapeHtml(p.fecha_imagen || "2026-12-08")}</p>` +
            `<p>Solo polígonos de inundación (sin deslizamientos).</p></div>`
          );
        },
      }).addTo(state.map);
    }

    // Permitir abrir ficha desde el botón dentro de los popups de Leaflet
    state.map.on("popupopen", (ev) => {
      const btn = ev.popup.getElement().querySelector("[data-open-canton]");
      if (btn) {
        btn.addEventListener("click", () => {
          openCantonModal(btn.getAttribute("data-open-canton"));
        });
      }
    });
  } catch (err) {
    showMapFallback(`No fue posible inicializar el mapa interactivo (${err.message}).`);
  }
}

/* ---------------- Tabla de cantones ---------------- */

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
        pct_area_sensible: NaN,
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

function getFilteredSortedRows() {
  const q = state.query.trim().toLowerCase();
  const filtered = state.rows.filter((r) => !q || String(r.canton || "").toLowerCase().includes(q));
  return filtered.sort((a, b) => {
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
}

function updateColumnHeaders() {
  const isBase = state.mode === "baseline";
  const defs = [
    ["th-pop", isBase ? "poblacion_total" : "poblacion_expuesta", isBase ? "Pob. total" : "Pob. exp."],
    ["th-schools", isBase ? "escuelas_total" : "escuelas_expuestas", isBase ? "Escuelas" : "Esc. exp."],
    ["th-health", isBase ? "salud_total" : "salud_expuestos", isBase ? "Salud" : "Salud exp."],
    ["th-roads", isBase ? "vias_total_km" : "vias_expuestas_km", isBase ? "Vías total (km)" : "Vías (km)"],
    ["th-crops", isBase ? "cultivos_total_ha" : "cultivos_expuestos_ha", isBase ? "Cult. total (ha)" : "Cult. (ha)"],
  ];
  defs.forEach(([id, sortKey, label]) => {
    const th = document.getElementById(id);
    if (!th) return;
    th.dataset.sort = sortKey;
    th.textContent = label;
  });
  const baseNote = document.getElementById("baseline-note");
  if (baseNote) baseNote.classList.toggle("hidden", !isBase);
  const sensTh = document.getElementById("th-sens");
  if (sensTh) sensTh.classList.toggle("hidden", isBase || !state.hasSensitiveCol);
}

function renderTable() {
  const tbody = document.getElementById("cantons-tbody");
  if (!tbody) return;
  updateColumnHeaders();

  if (state.mode === "empty") {
    tbody.innerHTML = '<tr><td colspan="11" class="empty-cell">Todavía no se han publicado resultados validados (<code>docs/data/resumen_cantones.csv</code> y <code>docs/data/manabi_impacto_meta.json</code>).</td></tr>';
    return;
  }

  const sorted = getFilteredSortedRows();
  if (sorted.length === 0) {
    tbody.innerHTML = '<tr><td colspan="11" class="empty-cell">No hay cantones que coincidan con la búsqueda.</td></tr>';
    return;
  }

  const hasLowCov = state.mode === "impact" && state.rows.some((r) => parseBool(r.cobertura_baja));
  const covNote = document.getElementById("coverage-note");
  if (covNote) covNote.classList.toggle("hidden", !hasLowCov);

  const showSens = state.mode === "impact" && state.hasSensitiveCol;
  tbody.innerHTML = "";

  sorted.forEach((r) => {
    const tr = document.createElement("tr");
    const isLow = state.mode === "impact" && parseBool(r.cobertura_baja);
    if (isLow) tr.classList.add("low-cov");

    const canton = String(r.canton || "");
    const slug = slugify(canton);
    const badge = isLow ? '<span class="badge-low" title="Cobertura radar sensible <50 % → cifras probablemente subestimadas">(!)</span>' : "";
    const emsrBadge = canton === "San Vicente" && state.mode === "impact"
      ? '<span class="badge-emsr" title="Incluye capa complementaria oficial EMSR939 (8-dic-2026)">EMSR939</span>'
      : "";

    const actions = state.mode === "impact" && !state.synthetic
      ? `<div class="row-actions">
           <button type="button" class="btn btn-sm btn-primary" data-ver="${escapeHtml(canton)}">Ver</button>
           <button type="button" class="btn btn-sm" data-zoom="${escapeHtml(canton)}">Mapa</button>
           <a class="btn btn-sm" href="./fichas/ficha_${slug}.png" download>PNG</a>
           <a class="btn btn-sm" href="./fichas/ficha_${slug}.pdf" download>PDF</a>
         </div>`
      : "—";

    const sensCell = showSens ? `<td class="num">${fmtPct(r.pct_area_sensible)}</td>` : "";
    const popDisplay = state.mode === "impact" ? fmtInt(r.poblacion_expuesta) : fmtInt(r.poblacion_total);
    const escDisplay = state.mode === "impact" ? fmtInt(r.escuelas_expuestas) : fmtInt(r.escuelas_total);
    const salDisplay = state.mode === "impact" ? fmtInt(r.salud_expuestos) : fmtInt(r.salud_total);
    const viaDisplay = state.mode === "impact" ? fmtNum(r.vias_expuestas_km, 2) : fmtNum(r.vias_total_km, 1);
    const cultDisplay = state.mode === "impact" ? fmtNum(r.cultivos_expuestos_ha, 1) : fmtNum(r.cultivos_total_ha, 0);

    tr.innerHTML = `
      <td><strong>${escapeHtml(canton)}</strong>${badge}${emsrBadge}</td>
      <td class="num">${fmtInt(r.n_parroquias)}</td>
      <td class="num">${fmtNum(r.area_inundada_km2, 2)}</td>
      <td class="num">${fmtPct(r.pct_inundada)}</td>
      ${sensCell}
      <td class="num">${popDisplay}</td>
      <td class="num">${escDisplay}</td>
      <td class="num">${salDisplay}</td>
      <td class="num">${viaDisplay}</td>
      <td class="num">${cultDisplay}</td>
      <td>${actions}</td>
    `;
    tbody.appendChild(tr);
  });

  tbody.querySelectorAll("[data-ver]").forEach((btn) => {
    btn.addEventListener("click", () => openCantonModal(btn.getAttribute("data-ver")));
  });
  tbody.querySelectorAll("[data-zoom]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const name = btn.getAttribute("data-zoom");
      focusCantonOnMap(name);
      const mapSection = document.getElementById("mapa");
      if (mapSection) mapSection.scrollIntoView({ behavior: "smooth" });
    });
  });

  document.querySelectorAll("th[data-sort]").forEach((th) => {
    th.classList.remove("sort-asc", "sort-desc");
    if (th.dataset.sort === state.sortKey) {
      th.classList.add(state.sortDir === "asc" ? "sort-asc" : "sort-desc");
    }
  });
}

/* ---------------- Validación T-20 / T-60 ---------------- */

function fmtMetric(value, decimals = 3) {
  const n = toNum(value);
  if (!Number.isFinite(n)) return "—";
  return n.toFixed(decimals).replace(".", ",");
}

async function loadValidationTable() {
  const tbody = document.getElementById("val-tbody");
  if (!tbody) return;
  try {
    const data = await fetchJsonIfExists("./data/validacion_t20_gfm_emsr.json");
    if (!data) {
      tbody.innerHTML = '<tr><td colspan="7" class="empty-cell">No se encontró validacion_t20_gfm_emsr.json.</td></tr>';
      return;
    }

    const rows = [];
    const del = data["EMSR936_DEL_S1_2026-11-17T11"]?.["2026-11-17T11"];
    if (del) {
      rows.push(["EMSR936 DEL (S1 17-nov)", "observada", del.observada]);
      rows.push(["EMSR936 DEL (S1 17-nov)", "sensible", del.sensible]);
    }
    const mon = data["EMSR936_MONIT01_TSX_2026-11-18T23"]?.["2026-11-21T23"];
    if (mon) {
      rows.push(["EMSR936 MONIT01 (TSX vs. 21-nov)", "observada", mon.observada]);
      rows.push(["EMSR936 MONIT01 (TSX vs. 21-nov)", "sensible", mon.sensible]);
    }
    const sv = data["EMSR939_cualitativo_GFM_2026-12-01_15"];
    if (sv) {
      rows.push(["EMSR939 San Vicente (8-dic)", "observada", sv.observada]);
    }

    tbody.innerHTML = rows.map(([label, area, m]) => {
      const isZeroPred = (toNum(m.area_tp_km2) || 0) === 0 && (toNum(m.area_pred_km2) || 0) < 0.001;
      return `
        <tr>
          <td>${escapeHtml(label)}</td>
          <td>${escapeHtml(area)}</td>
          <td class="num">${isZeroPred ? "—" : fmtMetric(m.precision)}</td>
          <td class="num">${fmtMetric(m.recall)}</td>
          <td class="num"><strong>${fmtMetric(m.f1)}</strong></td>
          <td class="num">${fmtMetric(m.iou)}</td>
          <td class="num">${isZeroPred ? "0,000" : fmtMetric(m.bias)}</td>
        </tr>
      `;
    }).join("");
  } catch (err) {
    tbody.innerHTML = `<tr><td colspan="7" class="empty-cell">Error cargando validación (${escapeHtml(err.message)}).</td></tr>`;
  }
}

/* ---------------- Galería WhatsApp (MVP 4) ---------------- */

function renderWhatsAppGallery() {
  const grid = document.getElementById("wa-grid");
  if (!grid) return;
  grid.innerHTML = WHATSAPP_CARDS.map((card, idx) => `
    <article class="wa-card">
      <button type="button" class="wa-thumb" data-wa-idx="${idx}" aria-label="Ampliar ${escapeHtml(card.title)}">
        <img src="${escapeHtml(card.file)}" alt="${escapeHtml(card.title)}" loading="lazy">
      </button>
      <div class="wa-body">
        <h3>${escapeHtml(card.title)}</h3>
        <p class="wa-source">${escapeHtml(card.source)}</p>
        <div class="wa-actions">
          <button type="button" class="btn btn-sm btn-primary" data-wa-idx="${idx}">Ampliar</button>
          <a class="btn btn-sm" href="${escapeHtml(card.file)}" download>Descargar PNG</a>
        </div>
      </div>
    </article>
  `).join("");

  grid.querySelectorAll("[data-wa-idx]").forEach((el) => {
    el.addEventListener("click", () => {
      const idx = Number(el.getAttribute("data-wa-idx"));
      openLightbox(
        WHATSAPP_CARDS.map((c) => ({
          title: c.title,
          subtitle: `${c.source} · Formato vertical 1080×1920 para WhatsApp`,
          img: c.file,
          png: c.file,
          pdf: null,
        })),
        idx
      );
    });
  });
}

/* ---------------- Lightbox Modal ---------------- */

function openCantonModal(cantonName) {
  if (state.synthetic || state.mode !== "impact") return;
  const rows = [...state.rows].sort((a, b) => (toNum(b.poblacion_expuesta) || 0) - (toNum(a.poblacion_expuesta) || 0));
  const items = rows.map((r) => {
    const slug = slugify(r.canton);
    const emsrNote = r.canton === "San Vicente" ? " · Incluye EMSR939" : "";
    return {
      title: `Cantón ${r.canton} — Ficha de impacto`,
      subtitle: `${fmtNum(r.area_inundada_km2, 2)} km² inundados · ${fmtInt(r.poblacion_expuesta)} hab. expuestos · ${fmtInt(r.escuelas_expuestas)} esc. / ${fmtInt(r.salud_expuestos)} salud${emsrNote}`,
      img: `./fichas/ficha_${slug}.png`,
      png: `./fichas/ficha_${slug}.png`,
      pdf: `./fichas/ficha_${slug}.pdf`,
    };
  });
  const idx = Math.max(0, rows.findIndex((r) => r.canton === cantonName));
  openLightbox(items, idx);
}

function updateModalContent() {
  const item = state.modalItems[state.modalIndex];
  if (!item) return;
  setText("modal-title", item.title);
  setText("modal-subtitle", item.subtitle || "");
  const img = document.getElementById("modal-image");
  if (img) {
    img.src = item.img;
    img.alt = item.title;
  }
  const dlPng = document.getElementById("modal-dl-png");
  if (dlPng) dlPng.href = item.png || item.img;
  const dlPdf = document.getElementById("modal-dl-pdf");
  if (dlPdf) {
    if (item.pdf) {
      dlPdf.href = item.pdf;
      dlPdf.classList.remove("hidden");
    } else {
      dlPdf.classList.add("hidden");
    }
  }
  const multi = state.modalItems.length > 1;
  document.getElementById("modal-prev")?.classList.toggle("hidden", !multi);
  document.getElementById("modal-next")?.classList.toggle("hidden", !multi);
}

function openLightbox(items, startIndex = 0) {
  state.modalItems = items;
  state.modalIndex = startIndex;
  state.lastFocused = document.activeElement;
  updateModalContent();
  const modal = document.getElementById("lightbox-modal");
  if (modal) modal.classList.remove("hidden");
  document.body.style.overflow = "hidden";
  document.getElementById("modal-close")?.focus();
}

function closeLightbox() {
  const modal = document.getElementById("lightbox-modal");
  if (modal) modal.classList.add("hidden");
  document.body.style.overflow = "";
  if (state.lastFocused && typeof state.lastFocused.focus === "function") {
    state.lastFocused.focus();
  }
}

function stepModal(delta) {
  if (state.modalItems.length < 2) return;
  state.modalIndex = (state.modalIndex + delta + state.modalItems.length) % state.modalItems.length;
  updateModalContent();
}

/* ---------------- Controles y carga de datos ---------------- */

function bindControls() {
  document.getElementById("canton-search")?.addEventListener("input", (ev) => {
    state.query = ev.target.value || "";
    renderTable();
  });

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

  // Controles del mapa
  document.getElementById("btn-reset-map")?.addEventListener("click", () => focusCantonOnMap(""));
  document.getElementById("btn-focus-emsr")?.addEventListener("click", () => focusEmsrOnMap());
  document.getElementById("map-canton-select")?.addEventListener("change", (ev) => {
    focusCantonOnMap(ev.target.value);
  });
  document.getElementById("map-metric-select")?.addEventListener("change", (ev) => {
    state.metric = ev.target.value;
    if (state.parrLayer) state.parrLayer.setStyle(parishStyle);
    renderMapLegend();
  });
  document.getElementById("map-basemap-select")?.addEventListener("change", (ev) => {
    state.basemapMode = ev.target.value;
    updateBasemap();
  });
  document.getElementById("toggle-parr")?.addEventListener("change", (ev) => {
    if (!state.map || !state.parrLayer) return;
    if (ev.target.checked) state.parrLayer.addTo(state.map);
    else state.map.removeLayer(state.parrLayer);
  });
  document.getElementById("toggle-gfm")?.addEventListener("change", (ev) => {
    if (!state.map || !state.gfmLayer) return;
    if (ev.target.checked) state.gfmLayer.addTo(state.map);
    else state.map.removeLayer(state.gfmLayer);
  });
  document.getElementById("toggle-emsr")?.addEventListener("change", (ev) => {
    if (!state.map || !state.emsrLayer) return;
    if (ev.target.checked) state.emsrLayer.addTo(state.map);
    else state.map.removeLayer(state.emsrLayer);
  });

  // Figura T-60
  document.getElementById("val-fig-btn")?.addEventListener("click", () => {
    openLightbox(
      [
        {
          title: "Acuerdo espacial GFM vs. Copernicus EMS (Figura 1, T-60)",
          subtitle: "a) Milagro (EMSR936, misma pasada Sentinel-1 17-nov) · b) San Vicente (EMSR939, PlanetScope 8-dic)",
          img: "./assets/validacion/fig1_acuerdo_gfm_ems.png",
          png: "./assets/validacion/fig1_acuerdo_gfm_ems.png",
          pdf: null,
        },
      ],
      0
    );
  });

  // Lightbox
  document.getElementById("modal-close")?.addEventListener("click", closeLightbox);
  document.getElementById("modal-backdrop")?.addEventListener("click", closeLightbox);
  document.getElementById("modal-prev")?.addEventListener("click", () => stepModal(-1));
  document.getElementById("modal-next")?.addEventListener("click", () => stepModal(1));
  document.addEventListener("keydown", (ev) => {
    const modal = document.getElementById("lightbox-modal");
    if (!modal || modal.classList.contains("hidden")) return;
    if (ev.key === "Escape") closeLightbox();
    if (ev.key === "ArrowLeft") stepModal(-1);
    if (ev.key === "ArrowRight") stepModal(1);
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

async function loadData() {
  const allowSynthetic = new URLSearchParams(window.location.search).get("prueba") === "1";

  try {
    const [meta, impactCsv] = await Promise.all([
      fetchJsonIfExists("./data/manabi_impacto_meta.json").catch(() => null),
      fetchTextIfExists("./data/resumen_cantones.csv").catch(() => null),
    ]);

    if (meta && impactCsv) {
      if (meta.sintetico && !allowSynthetic) {
        const loadedBase = await loadBaselineFromDocs();
        showBanner(
          "info",
          loadedBase
            ? "Los datos de impacto actuales son sintéticos y no se muestran. Mostrando únicamente la exposición base real de Manabí (usa ?prueba=1 para vista previa de prueba)."
            : "Los datos de impacto actuales son sintéticos y no son publicables (usa ?prueba=1 para vista previa de prueba)."
        );
        await initMap();
        return;
      }

      renderMetadata(meta);
      state.mode = "impact";
      state.rows = parseCsv(impactCsv);
      state.hasSensitiveCol = state.rows.length > 0 && "pct_area_sensible" in state.rows[0];
      state.sortKey = "poblacion_expuesta";
      state.sortDir = "desc";
      renderKpis();
      renderTable();
      await initMap();
      return;
    }

    const loadedBase = await loadBaselineFromDocs();
    showBanner(
      "info",
      loadedBase
        ? "En preparación: mostrando la exposición base real de Manabí mientras se publica una corrida validada de Copernicus GFM."
        : "En preparación: pendiente de publicar la corrida validada de Copernicus GFM."
    );
    await initMap();
  } catch (err) {
    state.mode = "empty";
    showBanner("info", `No fue posible cargar los datos locales (${err.message}).`);
    renderTable();
  }
}

initTheme();
bindControls();
renderWhatsAppGallery();
loadValidationTable();
loadData();
