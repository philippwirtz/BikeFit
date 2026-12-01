// History of one rider on one bike: every reading over time with its 95 % interval, and a
// repeatability study built from fits filmed without changes.
import { $, h, svg, api, toast, fix, dateFmt, icon } from "./util.js";
import { t, locale, getLang } from "./i18n.js";

const METRICS = ["knee_ext", "knee_flex", "hip_closed", "torso", "shoulder", "elbow"];
const WARNINGS = {
  too_few: "Choose at least two fits.",
  few_repeats: "Two fits give a rough estimate. Three or more are better.",
  several_riders: "The chosen fits are from different riders.",
  several_bikes: "The chosen fits are from different bikes. Only fits without changes belong in a study.",
  several_engines: "The chosen fits used different pose engines.",
};
const shortDate = (iso) => new Intl.DateTimeFormat(locale(), { day: "numeric", month: "short" }).format(new Date(iso));

/** Small multiple: one reading over time, target band from the newest fit. */
function trend(key, meta, fits, mdc, marks = []) {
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
  // Setup changes: a dashed line between the last fit before and the first fit after the change
  marks.forEach((m) => {
    const k = pts.findIndex((p) => (p.f.created || "").slice(0, 10) >= m.date);
    if (k <= 0) return;
    const mx = (x(pts[k - 1].i) + x(pts[k].i)) / 2;
    const line = svg("line", { class: "trend-mark", x1: mx, x2: mx, y1: T, y2: H - B });
    line.append(svg("title", {}, `${dayFmt(m.date)}: ${m.label}`));
    g.append(line, svg("text", { class: "trend-mark-no", x: mx + 3, y: T + 9 }, String(m.n)));
  });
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
  const prev = pts.length > 1 ? pts[pts.length - 2] : null;
  if (prev && Math.abs(last.v - prev.v) >= 0.05) {
    const d = last.v - prev.v;
    const real = mdc ? Math.abs(d) > mdc : null;
    change = h("p", { class: "trend-change" }, t("Since the fit before: {d}°", { d: `${d > 0 ? "+" : ""}${fix(d)}` }),
      real == null ? "" : h("span", { class: real ? "tone-ok" : "t-muted" }, real ? ` · ${t("larger than noise")}` : ` · ${t("within noise (MDC {m}°)", { m: fix(mdc) })}`));
  }
  return h("figure", { class: "trend" },
    h("figcaption", {}, h("strong", {}, meta.short), h("span", { class: "trend-now" }, `${fix(last.v)}°`)),
    g, change || "");
}

function studyResult(box, res, config, ids, onSaved) {
  const rows = Object.entries(res.metrics).map(([k, m]) => h("tr", {},
    h("th", { scope: "row" }, config.metrics[k]?.short || k),
    h("td", {}, `±${fix(m.sem)}°`), h("td", {}, `${fix(m.mdc95)}°`), h("td", {}, String(m.repeats))));
  const saveBtn = h("button", { class: "btn btn-primary btn-sm", type: "button" }, "Use for this rider's measurements");
  saveBtn.addEventListener("click", async () => {
    saveBtn.disabled = true;
    try {
      await api("/api/repeatability", { method: "POST", body: JSON.stringify({ ids, save: true }) });
      toast(t("Saved for this rider. Their uncertainty and comparisons now include the re-filming scatter."), { tone: "success" });
      saveBtn.textContent = t("Saved");
      onSaved?.();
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

// ---------------------------------------------------------------- setup log
const dec = (v) => (Number.isInteger(v) ? 0 : 1);
const unitFmt = (v, unit) => (v == null ? "–" : `${fix(v, dec(v))}${unit === "°" ? "°" : ` ${unit}`}`);
const dayFmt = (iso) => new Intl.DateTimeFormat(locale(), { day: "numeric", month: "long", year: "numeric" }).format(new Date(`${iso.slice(0, 10)}T12:00:00`));

function changeText(c, fields) {
  if (c.field === "cleats") return h("li", {}, h("strong", {}, t("Cleats")), `: ${c.to}`);
  const f = fields[c.field];
  const delta = c.delta == null ? "" : ` (${c.delta > 0 ? "+" : ""}${fix(c.delta, dec(c.delta))})`;
  return h("li", {}, h("strong", {}, f.label), `: ${c.from == null ? t("new") : unitFmt(c.from, f.unit)} → ${unitFmt(c.to, f.unit)}${delta}`);
}

function effectBlock(eff, config) {
  if (!eff) return null;
  const rows = Object.entries(eff.metrics).filter(([k]) => config.metrics[k]).map(([k, m]) => h("tr", {},
    h("th", { scope: "row" }, config.metrics[k].short),
    h("td", { class: "num" }, `${fix(m.before)}°`), h("td", { class: "num" }, `${fix(m.after)}°`),
    h("td", { class: "num" }, `${m.delta > 0 ? "+" : ""}${fix(m.delta)}°`),
    h("td", { class: m.real ? "tone-ok" : "t-muted" }, m.real == null ? "–" : m.real ? t("larger than noise") : t("within noise"))));
  return h("details", { class: "setup-effect" },
    h("summary", {}, t("Effect: measurement of {a} → {b}", { a: dateFmt(eff.before_date), b: dateFmt(eff.after_date) })),
    h("div", { class: "table-scroll" }, h("table", { class: "data-table" },
      h("thead", {}, h("tr", {}, h("th", { scope: "col" }, "Reading"), h("th", { scope: "col" }, "Before"), h("th", { scope: "col" }, "After"),
        h("th", { scope: "col" }, "Difference"), h("th", { scope: "col" }, "Beyond noise?"))),
      h("tbody", {}, ...rows))));
}

function setupForm(rider, bike, setup, onSaved) {
  const last = setup.entries.length ? setup.entries[setup.entries.length - 1].state : (setup.seed || {});
  const today = new Date().toISOString().slice(0, 10);
  const inputs = {};
  const numberField = (k, f) => {
    inputs[k] = h("input", { class: "input", type: "number", step: f.unit === "°" ? "0.5" : "1", min: f.min, max: f.max,
      inputmode: "decimal", id: `setup-${k}`, value: last[k] ?? "" });
    return h("div", { class: "field" }, h("label", { class: "field-label", for: `setup-${k}` }, f.label),
      h("span", { class: "input-affix" }, inputs[k], h("span", { class: "affix" }, f.unit)));
  };
  const date = h("input", { class: "input", type: "date", id: "setup-date", value: today, max: today, required: true });
  const cleats = h("input", { class: "input", type: "text", id: "setup-cleats", maxlength: "200", placeholder: t("e.g. moved 2 mm back") });
  const note = h("input", { class: "input", type: "text", id: "setup-note", maxlength: "200", placeholder: t("e.g. new saddle, after knee pain") });
  const save = h("button", { class: "btn btn-primary btn-sm", type: "submit" }, "Save entry");
  const form = h("form", { class: "setup-form", novalidate: true },
    h("div", { class: "field" }, h("label", { class: "field-label", for: "setup-date" }, "Date"), date),
    h("div", { class: "setup-grid" }, ...Object.entries(setup.fields).map(([k, f]) => numberField(k, f))),
    h("div", { class: "setup-grid setup-grid-2" },
      h("div", { class: "field" }, h("label", { class: "field-label", for: "setup-cleats" }, "Cleats"), cleats),
      h("div", { class: "field" }, h("label", { class: "field-label", for: "setup-note" }, "Note"), note)),
    h("p", { class: "field-hint" }, "Enter the whole setup as it is from this day on; unchanged values can stay as they are."),
    save);
  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    save.disabled = true;
    const values = Object.fromEntries(Object.entries(inputs).map(([k, el]) => [k, el.value === "" ? null : Number(el.value)]));
    try {
      await api("/api/setups", { method: "POST", body: JSON.stringify({ rider, bike, date: date.value, values,
        cleats: cleats.value, note: note.value, lang: getLang() }) });
      toast(t("Setup entry saved."), { tone: "success" });
      onSaved();
    } catch (err) {
      toast(err.message, { tone: "error" });
      save.disabled = false;
    }
  });
  return form;
}

function setupSection(config, rider, bike, setup, onSaved) {
  if (bike == null) {
    return h("section", { class: "part", "aria-labelledby": "h-setup" },
      h("h2", { class: "part-title", id: "h-setup" }, "Setup log"),
      h("p", { class: "part-lead" }, "Choose a bike above to see and add its setup log."));
  }
  if (!setup) return "";
  const list = [...setup.entries].reverse().map((e) => {
    const del = h("button", { class: "icon-btn", type: "button", "aria-label": t("Delete the entry of {d}", { d: dayFmt(e.date) }) }, icon("trash"));
    let armed = false;
    del.addEventListener("click", async () => {
      if (!armed) {
        armed = true;
        del.classList.add("is-armed");
        del.setAttribute("aria-label", t("Click again to delete"));
        setTimeout(() => { armed = false; del.classList.remove("is-armed"); }, 3000);
        return;
      }
      try {
        await api(`/api/setups/${e.id}?rider=${encodeURIComponent(rider)}&bike=${encodeURIComponent(bike)}`, { method: "DELETE" });
        onSaved();
      } catch (err) { toast(err.message, { tone: "error" }); }
    });
    const n = setup.entries.indexOf(e) + 1;
    const state = e.first ? h("ul", { class: "setup-changes" }, ...Object.entries(e.values).map(([k, v]) =>
      h("li", {}, h("strong", {}, setup.fields[k].label), `: ${unitFmt(v, setup.fields[k].unit)}`)),
      e.cleats ? h("li", {}, h("strong", {}, t("Cleats")), `: ${e.cleats}`) : "") : null;
    return h("li", { class: "setup-entry" },
      h("div", { class: "setup-head" },
        h("span", { class: "setup-no" }, String(n)),
        h("strong", {}, dayFmt(e.date)),
        h("span", { class: "t-muted" }, e.first ? t("Starting setup") : e.changes.length === 1 ? t("1 change")
          : e.changes.length ? t("{n} changes", { n: e.changes.length }) : t("Note only")),
        del),
      state || (e.changes.length ? h("ul", { class: "setup-changes" }, ...e.changes.map((c) => changeText(c, setup.fields))) : ""),
      e.note ? h("p", { class: "setup-note" }, e.note) : "",
      effectBlock(e.effect, config) || (!e.first && e.changes.length && !e.fits.length
        ? h("p", { class: "t-small t-muted" }, "No measurement after this change yet. Film again to see its effect.") : ""));
  });
  return h("section", { class: "part", "aria-labelledby": "h-setup" },
    h("h2", { class: "part-title", id: "h-setup" }, "Setup log"),
    h("p", { class: "part-lead" }, "Note what you change on the bike. BikeFit puts the measurement before and after each change side by side; the numbers mark the changes in the charts below."),
    h("details", { class: "setup-add", open: setup.entries.length ? null : "" },
      h("summary", {}, icon("plus"), setup.entries.length ? t("Add a change") : t("Enter the current setup")),
      setupForm(rider, bike, setup, onSaved)),
    list.length ? h("ol", { class: "setup-list" }, ...list) : "");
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
  let setup = null;
  if (bike != null) {
    try {
      setup = await api(`/api/setups?rider=${encodeURIComponent(rider)}&bike=${encodeURIComponent(bike)}&lang=${getLang()}`);
    } catch { setup = null; }
  }
  const marks = (setup?.entries || []).filter((e) => e.changes.length).map((e) => ({
    date: e.date, n: setup.entries.indexOf(e) + 1, label: e.changes.map((c) => setup.fields[c.field]?.label || t("Cleats")).join(", ") }));
  const charts = METRICS.map((k) => config.metrics[k] && trend(k, config.metrics[k], fits, mdcOf(k), marks)).filter(Boolean);
  const refreshView = () => showHistory(config, params);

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
      studyResult(result, res, config, ids, () => showHistory(config, params));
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
    setupSection(config, rider, bike, setup, refreshView),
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
