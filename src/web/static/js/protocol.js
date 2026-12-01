// The fit report as a measurement protocol: question, method, findings (forest plot),
// assessment, sources and follow-up, all rendered from the server's finding report (d.befund).
import { $, $$, h } from "./util.js";
import { t, locale } from "./i18n.js";

const TONE = { sure_in: "ok", sure_out: "fix", uncertain: "watch", unknown: "na" };
const num = (v, d = 1) => (v == null ? "–" : v.toLocaleString(locale(), { minimumFractionDigits: d, maximumFractionDigits: d }));

function facts(el, rows) {
  el.replaceChildren(...rows.flatMap(([k, v]) => [h("dt", {}, k), h("dd", {}, v)]));
}

/**
 * Forest plot of every reading on one shared axis: degrees away from the middle of its target
 * range. Each row shows the target band, the 95 % interval as a whisker and the reading as a
 * square, coloured by how certain the verdict is.
 */
function forest(el, b, explain) {
  const rows = b.findings.map((f) => {
    const mid = (f.target[0] + f.target[1]) / 2;
    const iv = f.interval || [f.value, f.value];
    return { f, mid, band: [f.target[0] - mid, f.target[1] - mid], iv: [iv[0] - mid, iv[1] - mid], x: f.value - mid };
  });
  // The axis follows the target bands, not outliers: a reading far outside is drawn as an arrow at
  // the edge so one bad value cannot squeeze every other row into a few pixels.
  const reach = Math.max(15, ...rows.flatMap((r) => [Math.abs(r.band[0]), r.band[1], Math.min(Math.abs(r.x), 25)]));
  const span = Math.min(30, Math.ceil((reach + 3) / 10) * 10);
  const clip = (x) => Math.max(-span, Math.min(span, x));
  const P = (x) => `${((clip(x) + span) / (2 * span)) * 100}%`;
  const ticks = [];
  for (let x = -span; x <= span; x += 10) ticks.push(x);

  const axis = h("div", { class: "forest-axis", "aria-hidden": "true" }, h("span", {}),
    h("span", { class: "forest-ticks" },
      ...ticks.map((x) => h("span", { style: `left:${P(x)}` }, x === 0 ? t("target middle") : `${x > 0 ? "+" : "−"}${Math.abs(x)}°`))));

  const body = rows.map(({ f, band, iv, x }) => {
    const tone = TONE[f.certainty];
    const label = t("{m}: {v}°, 95 % interval {a} to {b}°, target {lo} to {hi}°. {c}.", {
      m: f.short, v: num(f.value), a: num(f.interval?.[0]), b: num(f.interval?.[1]), lo: f.target[0], hi: f.target[1], c: f.certainty_label });
    return h("details", { class: `forest-row tone-${tone}` },
      h("summary", {},
        h("span", { class: "forest-name" }, f.short, h("small", {}, t("target {lo}–{hi}°", { lo: f.target[0], hi: f.target[1] }))),
        h("span", { class: "forest-track", role: "img", "aria-label": label },
          h("span", { class: "forest-zero", style: `left:${P(0)}` }),
          h("span", { class: "forest-band", style: `left:${P(band[0])};width:calc(${P(band[1])} - ${P(band[0])})` }),
          h("span", { class: "forest-ci", style: `left:${P(iv[0])};width:calc(${P(iv[1])} - ${P(iv[0])})` }),
          h("span", { class: `forest-point${Math.abs(x) > span ? ` is-clipped ${x < 0 ? "left" : "right"}` : ""}`, style: `left:${P(x)}` })),
        h("span", { class: "forest-value" }, `${num(f.value)}°`, f.u != null ? h("small", {}, `±${num(f.u)}`) : ""),
        h("span", { class: "forest-verdict" }, h("span", { class: "verdict-dot" }), f.certainty_label),
        h("span", { class: "forest-evidence" }, f.evidence_label, f.refs.length ? h("sup", {}, f.refs.join(",")) : "")),
      h("div", { class: "forest-more" },
        h("p", {}, explain[f.key] || ""),
        h("p", { class: "t-small t-secondary" }, t("Rating against the target alone: {s}.", { s: f.status_label }))));
  });

  el.replaceChildren(
    h("figcaption", { id: "forest-caption" }, t("All readings on one scale: degrees away from the middle of each target range. Band = target, line = 95 % interval, square = reading.")),
    h("div", { class: "forest-grid" }, axis, ...body));
}

const VERDICT_TONE = { ok: "ok", retest: "watch", adjust: "fix", unknown: "na", none: "na" };

/** Short finding under the title: the verdict, the readings that need attention, a jump to the findings. */
function renderBrief(d, b) {
  const el = $("#brief");
  const sm = b?.summary;
  el.hidden = !sm;
  if (!sm) return el.replaceChildren();
  const attention = b.findings.filter((f) => f.certainty === "sure_out" || f.certainty === "uncertain");
  const jump = h("button", { class: "btn btn-secondary btn-sm", type: "button" }, "Open the findings");
  jump.addEventListener("click", () => document.querySelector('[data-part="p-findings"]')?.click());
  el.replaceChildren(
    h("div", { class: `brief-verdict tone-${VERDICT_TONE[sm.verdict]}` }, h("span", { class: "verdict-dot" }), h("p", {}, sm.text)),
    attention.length ? h("ul", { class: "brief-list" }, ...attention.map((f) => h("li", { class: `tone-${TONE[f.certainty]}` },
      h("span", { class: "brief-name" }, f.short),
      h("span", { class: "brief-value" }, `${num(f.value)}°`),
      h("span", { class: "brief-target" }, t("target {lo}–{hi}°", { lo: f.target[0], hi: f.target[1] })),
      h("span", { class: "brief-cert" }, f.certainty_label)))) : "",
    h("div", { class: "brief-foot" },
      d.score != null ? h("span", { class: "t-small t-secondary" }, t("Fit score {s} of 100", { s: d.score })) : "",
      jump));
}

export function renderProtocol(d, config) {
  const b = d.befund;
  renderBrief(d, b);
  const findings = $("#p-findings");
  $("#forest").hidden = !b?.findings?.length;
  if (!b) {
    facts($("#question"), [[t("Riding style"), d.profile_name || "–"]]);
    facts($("#method"), [[t("Recording"), d.mode === "frontal" ? t("Front or rear video (beta)") : "–"]]);
    $("#assessment").replaceChildren(h("li", {}, d.mode === "frontal"
      ? t("Front and rear clips give hints only, listed under Adjustment. There are no target ranges to compare with.")
      : t("No side-view angles could be measured.")));
    $("#references").replaceChildren();
    $("#followup").replaceChildren();
    findings.classList.add("part-sparse");
    return;
  }
  findings.classList.remove("part-sparse");
  const q = b.question;
  facts($("#question"), [
    [t("Riding style"), q.profile],
    ...(q.goal ? [[t("Goal"), q.goal]] : []),
    ...(q.flexibility ? [[t("Flexibility"), q.flexibility]] : []),
    [t("Complaints"), q.complaints.length ? q.complaints.join(", ") : t("none reported")],
    ...(d.setup?.length ? [[t("Bike setup that day"), h("ul", { class: "setup-facts" }, ...d.setup.map((x) =>
      h("li", {}, `${x.label}: ${num(x.value, Number.isInteger(x.value) ? 0 : 1)}${x.unit === "°" ? "°" : ` ${x.unit}`}`)))]] : []),
  ]);
  facts($("#method"), b.method.rows.map((r) => [r.label, r.value]));
  const explain = Object.fromEntries(Object.entries(config.metrics).map(([k, m]) => [k, m.explain]));
  forest($("#forest"), b, explain);
  $("#assessment").replaceChildren(...(b.assessment.length ? b.assessment : [t("No side-view angles could be measured.")]).map((x) => h("li", {}, x)));
  $("#references").replaceChildren(...b.references.map((r) => h("li", { value: r.n },
    r.url ? h("a", { href: r.url, target: "_blank", rel: "noopener" }, r.short) : r.short,
    h("span", { class: `ref-level level-${r.level}` }, r.level_label))));
  if (b.estimate_profile) {
    $("#references").append(h("li", { class: "ref-note" }, t("No published ranges exist for this riding style; all targets are estimates.")));
  }
  $("#followup").replaceChildren(...b.followup.map((x) => h("li", {}, x)));
}

/** Step bar: jumps to a part and marks the part currently on screen. */
export function initProtocolSteps() {
  const nav = $("#protocol-steps");
  if (!nav) return;
  const buttons = $$("[data-part]", nav);
  buttons.forEach((btn) => btn.addEventListener("click", () => {
    const part = document.getElementById(btn.dataset.part);
    part?.scrollIntoView({ behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth", block: "start" });
    part?.querySelector(".part-title")?.focus?.({ preventScroll: true });
  }));
  const seen = new Map();
  const io = new IntersectionObserver((entries) => {
    entries.forEach((e) => seen.set(e.target.id, e.isIntersecting ? e.intersectionRatio : 0));
    let best = null, ratio = 0;
    for (const [id, r] of seen) if (r > ratio) { best = id; ratio = r; }
    buttons.forEach((b) => (b.dataset.part === best ? b.setAttribute("aria-current", "step") : b.removeAttribute("aria-current")));
  }, { rootMargin: "-120px 0px -45% 0px", threshold: [0, 0.1, 0.3, 0.6] });
  buttons.forEach((b) => { const el = document.getElementById(b.dataset.part); if (el) io.observe(el); });
}
