// Training data from a FIT file, cut to the seconds of the clip: load during the measurement,
// a cadence cross-check against the video, and controls to fix the time alignment.
import { $, h, svg, api, upload, toast, fix, icon } from "./util.js";
import { t, locale } from "./i18n.js";

const METHOD = {
  metadata: "Video recording time",
  file_time: "File time of the video",
  cadence: "Cadence pattern",
  manual: "Set by hand",
};

const clock = (iso) => new Intl.DateTimeFormat(locale(), { hour: "2-digit", minute: "2-digit", second: "2-digit" }).format(new Date(iso));

function row(label, value, sub) {
  return h("div", { class: "readout" }, h("div", { class: "readout-label" }, label), h("div", { class: "readout-value" }, value),
    sub ? h("div", { class: "readout-sub" }, sub) : null);
}

/** Power over the clip as a small line; cadence as a fainter second line on its own scale. */
function spark(samples) {
  const W = 300, H = 60;
  const line = (key, cls) => {
    const pts = samples.filter((s) => s[key] != null);
    if (pts.length < 2) return null;
    const vals = pts.map((s) => s[key]);
    const lo = Math.min(...vals), hi = Math.max(...vals), span = Math.max(hi - lo, 1);
    const n = samples.length - 1 || 1;
    return svg("polyline", { class: cls, points: pts.map((s) => `${(s.t / n) * W},${H - 4 - ((s[key] - lo) / span) * (H - 8)}`).join(" ") });
  };
  const p = line("power", "spark-power"), c = line("cadence", "spark-cadence");
  if (!p && !c) return null;
  return h("figure", { class: "spark" },
    svg("svg", { viewBox: `0 0 ${W} ${H}`, preserveAspectRatio: "none", role: "img",
      "aria-label": t("Power and cadence over the clip") }, c, p),
    h("figcaption", {}, h("span", { class: "key-power" }, "Power"), h("span", { class: "key-cadence" }, "Cadence")));
}

export function renderTraining(d, reload) {
  const panel = $("#training-panel");
  if (!panel) return;
  panel.hidden = d.mode !== "video" || d.id === "demo";
  if (panel.hidden) return;
  const body = $("#training-body");
  const tr = d.training;

  const picker = h("input", { type: "file", accept: ".fit", class: "sr-only", id: "fit-file" });
  const pick = h("label", { class: "btn btn-secondary btn-sm", for: "fit-file" }, icon("upload", "icon icon-sm"),
    tr ? t("Replace FIT file") : t("Choose FIT file"));
  picker.addEventListener("change", async () => {
    const file = picker.files?.[0];
    if (!file) return;
    const form = new FormData();
    form.append("file", file);
    pick.classList.add("is-busy");
    try {
      await upload(`/api/sessions/${d.id}/training`, form);
      toast(t("Training data added."), { tone: "success" });
      reload();
    } catch (err) {
      toast(err.message, { tone: "error" });
      pick.classList.remove("is-busy");
    }
  });

  if (!tr) {
    body.replaceChildren(
      h("p", { class: "t-small t-secondary" }, "Load the FIT file of this ride (bike computer, trainer app or watch). BikeFit finds the seconds of the clip and shows the load during the measurement."),
      h("div", { class: "row" }, picker, pick));
    return;
  }

  const s = tr.summary;
  const check = tr.cadence_check;
  const shift = async (sec, start) => {
    try {
      await api(`/api/sessions/${d.id}/training/sync`, { method: "POST", body: JSON.stringify(start ? { start } : { shift_s: sec }) });
      reload();
    } catch (err) {
      toast(err.message, { tone: "error" });
    }
  };
  const timeInput = h("input", { class: "input input-sm", type: "time", step: "1", value: new Date(tr.start).toTimeString().slice(0, 8),
    "aria-label": t("Clip start (time of day)") });
  timeInput.addEventListener("change", () => {
    const base = new Date(tr.start);
    const [hh, mm, ss] = timeInput.value.split(":").map(Number);
    base.setHours(hh, mm, ss || 0, 0);  // local clock of this computer, as the rider reads it
    shift(0, base.toISOString());
  });
  const remove = h("button", { class: "btn btn-ghost btn-sm", type: "button" }, "Remove");
  remove.addEventListener("click", async () => {
    try {
      await api(`/api/sessions/${d.id}/training`, { method: "DELETE" });
      reload();
    } catch (err) {
      toast(err.message, { tone: "error" });
    }
  });

  body.replaceChildren(
    h("div", { class: "kv" },
      s.power_avg != null ? row(t("Power"), `${fix(s.power_avg, 0)} W`, s.power_max != null ? t("max {w} W", { w: fix(s.power_max, 0) }) : "") : "",
      s.cadence_avg != null ? row(t("Cadence (training file)"), `${fix(s.cadence_avg, 0)} ${t("rpm")}`,
        check ? t("video {v} rpm", { v: fix(check.video_rpm, 0) }) : "") : "",
      s.heart_rate_avg != null ? row(t("Heart rate"), `${fix(s.heart_rate_avg, 0)}`, s.heart_rate_max != null ? t("max {h}", { h: fix(s.heart_rate_max, 0) }) : "") : "",
      s.speed_avg != null ? row(t("Speed"), `${fix(s.speed_avg, 1)} km/h`) : ""),
    check && !check.ok ? h("p", { class: "study-warning" }, t("Cadence differs by {d} rpm between video and file. Adjust the start below.", { d: fix(Math.abs(check.diff), 0) })) : "",
    spark(tr.samples) || "",
    h("div", { class: "sync" },
      h("p", { class: "t-small t-secondary" }, t("Clip start {c}, found via: {m}", { c: clock(tr.start), m: t(METHOD[tr.method] || tr.method) }),
        tr.corr != null ? ` (r = ${fix(tr.corr, 2)})` : ""),
      h("div", { class: "sync-controls", role: "group", "aria-label": t("Shift the clip start") },
        ...[-5, -1, 1, 5].map((sec) => {
          const b = h("button", { class: "btn btn-secondary btn-sm", type: "button" }, `${sec > 0 ? "+" : "−"}${Math.abs(sec)} s`);
          b.addEventListener("click", () => shift(sec));
          return b;
        }),
        timeInput)),
    h("div", { class: "row" }, picker, pick, remove));
}
