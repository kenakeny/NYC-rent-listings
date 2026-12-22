// Dashboard client. All data comes from /api; listing text is scraped, so it is only
// ever inserted with textContent / DOM nodes, never as HTML.

const $ = (selector) => document.querySelector(selector);

const money = new Intl.NumberFormat("en-US", { style: "currency", currency: "USD", maximumFractionDigits: 0 });
const count = new Intl.NumberFormat("en-US");
const NUMERIC = new Set(["integer", "year", "currency", "decimal"]);
const TITLES = { overview: "Overview", boroughs: "Boroughs", neighbourhoods: "Neighbourhoods", settings: "Settings" };
const GROUP_BY = { overview: "none", boroughs: "borough", neighbourhoods: "neighbourhood" };

const store = {
  get(key) {
    try { return localStorage.getItem(key); } catch { return null; }
  },
  set(key, value) {
    try { localStorage.setItem(key, value); } catch { /* storage disabled */ }
  },
};

const url = new URL(window.location.href);
const datasetSelect = $("#dataset");
const hasOption = (select, value) => [...select.options].some((option) => option.value === value);

// An explicit ?dataset= wins over the saved default.
const savedDataset = store.get("defaultDataset");
if (!url.searchParams.has("dataset") && hasOption(datasetSelect, savedDataset)) {
  datasetSelect.value = savedDataset;
}
const savedPageSize = store.get("pageSize");
if (hasOption($("#page-size"), savedPageSize)) $("#page-size").value = savedPageSize;
$("#default-dataset").value = hasOption(datasetSelect, savedDataset) ? savedDataset : "combined";

const state = {
  view: Object.hasOwn(TITLES, url.hash.slice(1)) ? url.hash.slice(1) : "overview",
  dataset: datasetSelect.value,
  chartView: "trend",
  range: "All",
  borough: "",
  roomType: "",
  q: "",
  sortBy: "",
  sortDir: "asc",
  page: 1,
  pageSize: $("#page-size").value,
};

let chart = null;
const latest = {};

function el(tag, attributes = {}, ...children) {
  const node = document.createElement(tag);
  for (const [name, value] of Object.entries(attributes)) node.setAttribute(name, value);
  node.append(...children);
  return node;
}

function formatValue(value, type) {
  if (value === null) return "—";
  if (type === "currency") return money.format(value);
  if (type === "decimal") return value.toFixed(1);
  if (type === "integer") return count.format(value);
  return String(value);
}

// Resolves to null when a newer request of the same kind has superseded this one.
async function request(kind, params) {
  const token = (latest[kind] = (latest[kind] || 0) + 1);
  const query = new URLSearchParams(Object.entries(params).filter(([, value]) => value !== ""));
  const response = await fetch(`/api/${kind}?${query}`);
  if (!response.ok) throw new Error(`/api/${kind} returned ${response.status}`);
  const data = await response.json();
  return token === latest[kind] ? data : null;
}

async function load(kind, params, render) {
  // Cleared up front, so one request's success cannot hide another's failure.
  $("#error").hidden = true;
  try {
    const data = await request(kind, params);
    if (data) render(data);
  } catch (error) {
    $("#error").textContent = `Could not load data: ${error.message}`;
    $("#error").hidden = false;
  }
}

const filters = () => ({ dataset: state.dataset, borough: state.borough, room_type: state.roomType });

const loadKpis = () => load("kpis", filters(), renderKpis);
const loadSeries = () => load("series", { ...filters(), view: state.chartView, range: state.range }, renderChart);
const loadTable = () =>
  load(
    "table",
    {
      ...filters(),
      group_by: GROUP_BY[state.view],
      sort_by: state.sortBy,
      sort_dir: state.sortDir,
      page: state.page,
      page_size: state.pageSize,
      q: state.q,
    },
    renderTable,
  );

function renderScope() {
  const parts = [datasetSelect.selectedOptions[0].text, state.borough || "All boroughs", state.roomType || "All room types"];
  $("#scope").textContent = parts.join(" · ");
}

function loadAll() {
  renderScope();
  syncPressed();
  if (state.view === "settings") return;
  loadKpis();
  loadSeries();
  loadTable();
}

function renderKpis(data) {
  const unfiltered = !data.borough && !data.room_type;
  $("#kpis").replaceChildren(
    ...data.kpis.map((kpi) => {
      let tone = "flat";
      let text = "No data";
      if (kpi.delta_pct !== null && unfiltered) {
        text = "Citywide baseline";
      } else if (kpi.delta_pct !== null) {
        tone = kpi.delta_direction;
        const arrow = { up: "▲", down: "▼", flat: "●" }[tone];
        text = `${arrow} ${Math.abs(kpi.delta_pct).toFixed(1)}% ${kpi.comparison}`;
      }
      return el(
        "article",
        { class: "card" },
        el("p", { class: "kpi-label" }, kpi.label),
        el("p", { class: "kpi-value" }, kpi.formatted),
        el("span", { class: `delta ${tone}` }, text),
        el("p", { class: "kpi-caption" }, kpi.caption),
      );
    }),
  );
}

function syncPressed() {
  const groups = { "#chart-view": state.chartView, "#range": state.range, "#borough-chips": state.borough };
  for (const [selector, value] of Object.entries(groups)) {
    for (const button of $(selector).querySelectorAll("button")) {
      button.setAttribute("aria-pressed", String(button.dataset.value === value));
    }
  }
}

function chartNote(data) {
  const notes = [];
  if (data.view === "trend" && data.labels.length) {
    notes.push(
      `Airbnb listings grouped by building construction year (${data.labels[0]}–${data.labels.at(-1)}), not a price trend over time.`,
    );
  }
  if (!data.trend_supported) notes.push("Craigslist rentals have no construction year, so only the borough view is available.");
  else if (!data.range_supported) notes.push("The year range applies to Airbnb-only views.");
  return notes.join(" ");
}

function renderChart(data) {
  $("#chart-title").textContent = data.title;
  $("#chart-note").textContent = chartNote(data);

  // Reflect what the server actually returned (it may have fallen back to the borough view).
  for (const button of $("#chart-view").querySelectorAll("button")) {
    button.setAttribute("aria-pressed", String(button.dataset.value === data.view));
    button.disabled = button.dataset.value === "trend" && !data.trend_supported;
  }
  for (const button of $("#range").querySelectorAll("button")) button.disabled = !data.range_supported;

  renderChartData(data);

  if (!window.Chart) {
    $("#chart-note").textContent = "The chart library could not be loaded. Use “View chart data” below.";
    return;
  }

  const styles = getComputedStyle(document.documentElement);
  const color = (name) => styles.getPropertyValue(name).trim();
  const line = data.view === "trend";

  const datasets = data.series.map((series) => {
    if (!line) {
      const fills = data.labels.map((label) =>
        !data.highlight || label === data.highlight ? color("--accent") : color("--context"),
      );
      return { label: series.name, data: series.data, backgroundColor: fills, borderRadius: 4, maxBarThickness: 56 };
    }
    // With a borough selected, the citywide line becomes grey dashed context.
    const context = Boolean(data.highlight) && series.name === "Citywide";
    const stroke = color(context ? "--context" : "--accent");
    return {
      label: series.name,
      data: series.data,
      borderColor: stroke,
      backgroundColor: stroke,
      borderDash: context ? [6, 4] : [],
      borderWidth: 2,
      pointRadius: 4,
      pointHoverRadius: 6,
    };
  });

  chart?.destroy();
  chart = new window.Chart($("#chart"), {
    type: line ? "line" : "bar",
    data: { labels: data.labels, datasets },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      animation: false,
      interaction: { mode: "index", intersect: false },
      plugins: {
        legend: { display: datasets.length > 1, align: "end", labels: { usePointStyle: true, pointStyle: "line" } },
        tooltip: {
          callbacks: { label: (item) => `${item.dataset.label}: ${formatValue(item.parsed.y, data.unit)}` },
        },
      },
      scales: {
        x: { grid: { display: false }, title: { display: true, text: data.x_label } },
        y: {
          // Zero baseline so small year-to-year noise does not look like a swing.
          beginAtZero: true,
          grid: { color: color("--border") },
          ticks: { callback: (value) => (data.unit === "currency" ? money.format(value) : value) },
        },
      },
    },
  });
}

function renderChartData(data) {
  const head = el("tr", {}, el("th", {}, data.x_label));
  for (const series of data.series) head.append(el("th", { class: "num" }, series.name));

  const rows = data.labels.map((label, index) => {
    const row = el("tr", {}, el("td", {}, label));
    for (const series of data.series) row.append(el("td", { class: "num" }, formatValue(series.data[index], data.unit)));
    return row;
  });

  $("#chart-data").replaceChildren(el("table", {}, el("thead", {}, head), el("tbody", {}, ...rows)));
}

function renderTable(data) {
  const heading = { overview: "Listings", boroughs: "Borough summary", neighbourhoods: "Neighbourhood summary" };
  $("#table-title").textContent = heading[state.view];

  const headers = data.columns.map((column) => {
    const sorted = column.key === data.sort_by;
    const indicator = sorted ? (data.sort_dir === "asc" ? "▲" : "▼") : "↕";
    const button = el("button", { type: "button", "data-key": column.key }, `${column.label} ${indicator}`);
    button.addEventListener("click", () => {
      if (sorted) state.sortDir = data.sort_dir === "asc" ? "desc" : "asc";
      else state.sortDir = NUMERIC.has(column.type) ? "desc" : "asc";
      state.sortBy = column.key;
      state.page = 1;
      loadTable();
    });
    const attributes = { scope: "col" };
    if (NUMERIC.has(column.type)) attributes.class = "num";
    if (sorted) attributes["aria-sort"] = data.sort_dir === "asc" ? "ascending" : "descending";
    return el("th", attributes, button);
  });

  const rows = data.rows.map((record) =>
    el(
      "tr",
      {},
      ...data.columns.map((column) => {
        const text = formatValue(record[column.key], column.type);
        const attributes = NUMERIC.has(column.type) ? { class: "num" } : { title: text };
        return el("td", attributes, text);
      }),
    ),
  );
  if (!rows.length) {
    rows.push(el("tr", {}, el("td", { class: "empty", colspan: data.columns.length }, "No results match these filters.")));
  }

  // Keep keyboard focus on the header that was just used to sort.
  const focusedKey = $("#table-head").contains(document.activeElement) ? document.activeElement.dataset.key : null;
  $("#table-head").replaceChildren(el("tr", {}, ...headers));
  if (focusedKey) $(`#table-head button[data-key="${focusedKey}"]`)?.focus();

  $("#table-body").replaceChildren(...rows);
  $("#table-scroll").scrollTop = 0;

  state.page = data.page;
  state.sortBy = data.sort_by;
  $("#page-info").textContent = `Page ${count.format(data.page)} of ${count.format(data.total_pages)} · ${count.format(data.total)} rows`;
  $("#prev").disabled = data.page <= 1;
  $("#next").disabled = data.page >= data.total_pages;
}

// Neighbourhoods read best largest-first; other tables start in natural order.
function resetSort() {
  const ranked = state.view === "neighbourhoods";
  state.sortBy = ranked ? (state.dataset === "craigslist" ? "rentals" : "airbnb_listings") : "";
  state.sortDir = ranked ? "desc" : "asc";
  state.page = 1;
}

function setView(view) {
  state.view = view;
  state.chartView = view === "overview" ? "trend" : "boroughs";
  resetSort();

  $("#page-title").textContent = TITLES[view];
  for (const link of document.querySelectorAll(".side-link")) {
    if (link.dataset.view === view) link.setAttribute("aria-current", "page");
    else link.removeAttribute("aria-current");
  }
  $("#market").hidden = view === "settings";
  $("#settings").hidden = view !== "settings";
  $("#scope").hidden = view === "settings";

  url.hash = view === "overview" ? "" : view;
  history.replaceState(null, "", url);
  loadAll();
}

function setCollapsed(collapsed) {
  $("#shell").classList.toggle("collapsed", collapsed);
  $("#collapse").setAttribute("aria-expanded", String(!collapsed));
  $("#collapse").setAttribute("aria-label", collapsed ? "Expand sidebar" : "Collapse sidebar");
}

const savedCollapsed = store.get("sidebarCollapsed");
setCollapsed(savedCollapsed === null ? window.matchMedia("(max-width: 768px)").matches : savedCollapsed === "true");

$("#collapse").addEventListener("click", () => {
  const collapsed = !$("#shell").classList.contains("collapsed");
  setCollapsed(collapsed);
  store.set("sidebarCollapsed", String(collapsed));
});

for (const link of document.querySelectorAll(".side-link")) {
  link.addEventListener("click", () => setView(link.dataset.view));
}

datasetSelect.addEventListener("change", () => {
  state.dataset = datasetSelect.value;
  resetSort();
  url.searchParams.set("dataset", state.dataset);
  history.replaceState(null, "", url);
  loadAll();
});

let searchTimer;
$("#search").addEventListener("input", (event) => {
  clearTimeout(searchTimer);
  searchTimer = setTimeout(() => {
    state.q = event.target.value.trim();
    state.page = 1;
    if (state.view === "settings") setView("overview");
    else loadTable();
  }, 300);
});

function onChoice(selector, apply) {
  $(selector).addEventListener("click", (event) => {
    const button = event.target.closest("button");
    if (button) apply(button.dataset.value);
  });
}

onChoice("#chart-view", (value) => {
  state.chartView = value;
  syncPressed();
  loadSeries();
});
onChoice("#range", (value) => {
  state.range = value;
  syncPressed();
  loadSeries();
});
onChoice("#borough-chips", (value) => {
  state.borough = value;
  state.page = 1;
  loadAll();
});

$("#room-type").addEventListener("change", (event) => {
  state.roomType = event.target.value;
  state.page = 1;
  loadAll();
});

$("#prev").addEventListener("click", () => {
  state.page = Math.max(1, state.page - 1);
  loadTable();
});
$("#next").addEventListener("click", () => {
  state.page += 1;
  loadTable();
});

$("#page-size").addEventListener("change", (event) => {
  state.pageSize = event.target.value;
  state.page = 1;
  store.set("pageSize", state.pageSize);
});
$("#default-dataset").addEventListener("change", (event) => store.set("defaultDataset", event.target.value));

document.addEventListener("click", (event) => {
  if (!$("#menu").contains(event.target)) $("#menu").open = false;
});
document.addEventListener("keydown", (event) => {
  if (event.key === "Escape") $("#menu").open = false;
});

setView(state.view);
