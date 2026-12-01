// History of one rider on one bike: every reading over time with its 95 % interval, and a
// repeatability study built from fits filmed without changes.
import { $, h, svg, api, toast, fix, dateFmt } from "./util.js";
import { t, locale } from "./i18n.js";

const METRICS = ["knee_ext", "knee_flex", "hip_closed", "torso", "shoulder", "elbow"];
const WARNINGS = {
  too_few: "Choose at least two fits.",
  few_repeats: "Two fits give a rough estimate. Three or more are better.",
  several_riders: "The chosen fits are from different riders.",
  several_bikes: "The chosen fits are from different bikes. Only fits without changes belong in a study.",
  several_engines: "The chosen fits used different pose engines.",
};
const shortDate = (iso) => new Intl.DateTimeFormat(locale(), { day: "numeric", month: "short" }).format(new Date(iso));

/** Links to every rider's history, for the list of fits. */
export async function riderLinks() {
  let riders = [];
  try { ({ riders } = await api("/api/riders")); } catch { return null; }
  if (!riders.length) return null;
  return h("nav", { class: "rider-links", "aria-label": t("History by rider") },
    h("h2", { class: "t-h3" }, "History by rider"),
    h("ul", {}, ...riders.map((r) => h("li", {},
      h("a", { href: `#/history?rider=${encodeURIComponent(r.name)}` }, r.name || t("Unnamed")),
      h("span", { class: "t-muted" }, ` ${t("{n} fits", { n: r.count })}`)))));
}

/** Small multiple: one reading over time, target band from the newest fit. */
function trend(key, meta, fits, mdc) {
  const pts = fits.map((f, i) => ({ f, i, v: f.metrics[key], iv: f.intervals[key] })).filter((p) => p.v);
  if (!pts.length) return null;
  const last = pts[pts.length - 1];
  const band = last.f.ranges[key];
  const vals = pts.flatMap((p) => (p.iv ? p.iv : [p.v])).concat(band || []);
  const lo = Math.floor(Math.min(...vals) - 3), hi = Math.ceil(Math.max(...vals) + 3);
  const W = 320, H = 150, L = 34, R = 10, T = 10, B = 26;
  const x = (i) => (pts.length === 1 ? L + (W - L - R) / 2 : L + (i / (pts.length - 1)) * (W - L - R));
  const y = (v) => T + (1 - (v - lo) / (hi - lo)) * (H - T - B);
  const g = svg("svg", { viewBox: `0 0 ${W} ${H}`, class: "trend-svg", role: "img",
    "aria-label": t("{m} over {n} fits, newest {v}°", { m: meta.short, n: pts.length, v: fix(last.v) }) });
  if (band) g.append(svg("rect", { class: "trend-band", x: L, width: W - L - R, y: y(band[1]), height: y(band[0]) - y(band[1]) }));
  const step = hi - lo > 30 ? 10 : 5;
  for (let v = Math.ceil(lo / step) * step; v <= hi; v += step) {
    g.append(svg("line", { class: "trend-grid", x1: L, x2: W - R, y1: y(v), y2: y(v) }),
      svg("text", { class: "trend-tick", x: L - 6, y: y(v) + 3, "text-anchor": "end" }, `${v}°`));
  }
  g.append(svg("polyline", { class: "trend-line", points: pts.map((p) => `${x(p.i)},${y(p.v)}`).join(" ") }));
  pts.forEach((p) => {
    if (p.iv) g.append(svg("line", { class: "trend-ci", x1: x(p.i), x2: x(p.i), y1: y(p.iv[0]), y2: y(p.iv[1]) }));
    const dot = svg("rect", { class: `trend-dot${p.f.parent ? " is-retest" : ""}`, x: x(p.i) - 4, y: y(p.v) - 4, width: 8, height: 8 });
    dot.append(svg("title", {}, `${dateFmt(p.f.created)}: ${fix(p.v)}°`));
    g.append(dot);
  });
  [pts[0], last].filter((p, i, a) => a.indexOf(p) === i).forEach((p) =>
    g.append(svg("text", { class: "trend-tick", x: x(p.i), y: H - 8, "text-anchor": p === last && pts.length > 1 ? "end" : "start" }, shortDate(p.f.created))));

  let change = null;
  if (pts.length > 1) {
    const prev = pts[pts.length - 2];
    const d = last.v - prev.v;
    const real = mdc ? Math.abs(d) > mdc : null;
    change = h("p", { class: "trend-change" }, t("Since the fit before: {d}°", { d: `${d > 0 ? "+" : ""}${fix(d)}` }),
      real == null ? "" : h("span", { class: real ? "tone-ok" : "t-muted" }, real ? ` · ${t("larger than noise")}` : ` · ${t("within noise (MDC {m}°)", { m: fix(mdc) })}`));
  }
  return h("figure", { class: "trend" },
    h("figcaption", {}, h("strong", {}, meta.short), h("span", { class: "trend-now" }, `${fix(last.v)}°`)),
    g, change || "");
}

function studyResult(box, res, config, ids) {
  const rows = Object.entries(res.metrics).map(([k, m]) => h("tr", {},
    h("th", { scope: "row" }, config.metrics[k]?.short || k),
    h("td", {}, `±${fix(m.sem)}°`), h("td", {}, `${fix(m.mdc95)}°`), h("td", {}, String(m.repeats))));
  const saveBtn = h("button", { class: "btn btn-primary btn-sm", type: "button" }, "Use for all comparisons");
  saveBtn.addEventListener("click", async () => {
    saveBtn.disabled = true;
    try {
      await api("/api/repeatability", { method: "POST", body: JSON.stringify({ ids, save: true }) });
      config.validation = await api("/api/config").then((c) => c.validation);
      toast(t("Saved. Uncertainty and comparisons now include your re-filming scatter."), { tone: "success" });
      saveBtn.textContent = t("Saved");
    } catch (err) {
      saveBtn.disabled = false;
      toast(err.message, { tone: "error" });
    }
  });
  box.replaceChildren(
    ...res.warnings.map((w) => h("p", { class: "study-warning" }, t(WARNINGS[w] || w))),
    h("div", { class: "table-scroll" }, h("table", { class: "data-table study-table" },
      h("thead", {}, h("tr", {}, h("th", { scope: "col" }, "Reading"), h("th", { scope: "col" }, "SEM"),
        h("th", { scope: "col" }, "Smallest real change (MDC95)"), h("th", { scope: "col" }, "Fits"))),
      h("tbody", {}, ...rows))),
    h("p", { class: "t-small t-secondary" }, "SEM is the scatter between your repeats. A later change smaller than MDC95 cannot be told apart from measurement noise (Weir 2005)."),
    saveBtn);
}

export async function showHistory(config, params) {
  const rider = params.get("rider") || "";
  const bike = params.get("bike");
  $("#history-title").textContent = rider ? t("History of {r}", { r: rider }) : t("History without a name");
  const body = $("#history-body");
  body.replaceChildren(h("p", { class: "t-muted" }, "Loading…"));
  let riders, data;
  try {
    [{ riders }, data] = await Promise.all([api("/api/riders"),
      api(`/api/history?rider=${encodeURIComponent(rider)}${bike != null ? `&bike=${encodeURIComponent(bike)}` : ""}`)]);
  } catch (err) {
    body.replaceChildren(h("p", {}, err.message));
    return;
  }
  const me = riders.find((r) => r.key === rider.trim().toLowerCase()) || riders.find((r) => r.name === rider);
  const bikes = me?.bikes || [];
  const bikeNav = bikes.length > 1 || (bikes.length === 1 && bikes[0].name)
    ? h("div", { class: "segmented segmented-sm bike-choice", role: "group", "aria-label": t("Bike") },
      h("a", { href: `#/history?rider=${encodeURIComponent(rider)}`, "aria-current": bike == null ? "page" : null }, "All bikes"),
      ...bikes.map((b) => h("a", { href: `#/history?rider=${encodeURIComponent(rider)}&bike=${encodeURIComponent(b.name)}`,
        "aria-current": bike != null && b.key === bike.trim().toLowerCase() ? "page" : null }, b.name || t("No bike name"))))
    : "";
  const fits = data.fits;
  if (!fits.length) {
    body.replaceChildren(bikeNav, h("p", {}, "No side-view fits for this selection yet."));
    return;
  }
  const mdcOf = (k) => data.validation?.metrics?.[k]?.mdc95 || null;
  const charts = METRICS.map((k) => config.metrics[k] && trend(k, config.metrics[k], fits, mdcOf(k))).filter(Boolean);

  const chosen = new Set();
  const runBtn = h("button", { class: "btn btn-secondary btn-sm", type: "button", disabled: true }, "Evaluate repeatability");
  const result = h("div", { class: "study-result" });
  const refresh = () => {
    runBtn.disabled = chosen.size < 2;
    runBtn.textContent = chosen.size ? t("Evaluate repeatability of {n} fits", { n: chosen.size }) : t("Evaluate repeatability");
  };
  runBtn.addEventListener("click", async () => {
    runBtn.disabled = true;
    const ids = [...chosen];
    try {
      const res = await api("/api/repeatability", { method: "POST", body: JSON.stringify({ ids }) });
      studyResult(result, res, config, ids);
    } catch (err) {
      result.replaceChildren(h("p", { class: "study-warning" }, err.message));
    } finally {
      refresh();
    }
  });
  const rows = [...fits].reverse().map((f) => {
    const box = h("input", { type: "checkbox", "aria-label": t("Use the fit of {d} in the study", { d: dateFmt(f.created) }), disabled: f.mode !== "video" || null });
    box.addEventListener("change", () => { box.checked ? chosen.add(f.id) : chosen.delete(f.id); refresh(); });
    return h("tr", {},
      h("td", {}, box),
      h("td", {}, h("a", { href: `#/fit/${f.id}` }, dateFmt(f.created))),
      h("td", {}, f.bike || "–"),
      h("td", {}, config.profiles[f.profile]?.short || f.profile),
      h("td", { class: "num" }, f.metrics.knee_ext ? `${fix(f.metrics.knee_ext)}°` : "–"),
      h("td", {}, f.parent ? t("re-test") : f.mode === "image" ? t("photo") : ""));
  });

  body.replaceChildren(
    bikeNav,
    h("section", { class: "part", "aria-labelledby": "h-trend" },
      h("h2", { class: "part-title", id: "h-trend" }, "Readings over time"),
      h("p", { class: "t-small t-secondary part-lead" }, "Square = reading, line = 95 % interval, band = target range of the newest fit. Outlined squares are re-tests after an adjustment."),
      h("div", { class: "trend-grid-list" }, ...charts)),
    h("section", { class: "part", "aria-labelledby": "h-study" },
      h("h2", { class: "part-title", id: "h-study" }, "Repeatability study"),
      h("p", { class: "part-lead" }, "Film three clips without changing anything on the bike, setting the camera up again in between. Tick them here: their scatter is your measurement noise, and BikeFit then tells real changes from noise."),
      h("div", { class: "table-scroll" }, h("table", { class: "data-table history-table" },
        h("thead", {}, h("tr", {}, h("th", { scope: "col" }, h("span", { class: "sr-only" }, "Choose")), h("th", { scope: "col" }, "Date"),
          h("th", { scope: "col" }, "Bike"), h("th", { scope: "col" }, "Riding style"), h("th", { scope: "col" }, "Knee extension"), h("th", { scope: "col" }, ""))),
        h("tbody", {}, ...rows))),
      h("div", { class: "study-actions" }, runBtn),
      result));
}
