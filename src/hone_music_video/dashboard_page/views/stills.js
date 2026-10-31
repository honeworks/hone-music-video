// Stills (0036): the view of a project whose stills are provided, instead of Plan and Scenes. Before the
// import: the brief to download and the zip to upload. After it: one card per shot on the song's timeline
// (the still, the times, the lines, the motion prompt, the beat, its findings), the zip's own warnings, and
// the upload of another zip; a card opens the scene viewer. The gate's controls while review_stills waits.

import { empty, formatMs, h, spoken, toast } from "../core.js";
import { icon } from "../icons.js";
import { checks, findingsOf, gateBar, notesList } from "../parts.js";
import { songPanel } from "../timeline.js";
import { boardTop, cardClasses, sceneMedia } from "./board.js";
import { openScene } from "./scene.js";
import { canRemake, stateBadge, versionsChip } from "./scene-parts.js";

// POST the zip as it is (not JSON): the server writes it to disk as it arrives (0036 §5).
export async function uploadZip(id, file) {
  const response = await fetch(`/api/projects/${id}/stills?name=${encodeURIComponent(file.name)}`, {
    method: "POST", headers: { "Content-Type": "application/zip" }, body: file,
  });
  const data = await response.json();
  if (!response.ok) {
    const error = new Error(data.error || response.statusText);
    error.problems = data.problems || [];
    throw error;
  }
  return data;
}

// What an import answered, in one sentence.
export function importSummary(found) {
  const shots = found.shots?.shots.length || 0;
  const errors = found.report?.errors.length || 0;
  const warnings = found.report?.warnings.length || 0;
  const tail = errors ? `; fix them and upload again` : found.resumes ? `; the clips follow` : "";
  return `Imported ${shots} shots: ${errors} errors, ${warnings} warnings${tail}.`;
}

function briefPanel(ctx) {
  const { records } = ctx;
  const link = records.brief
    ? h("a", { class: "button primary", href: records.brief, download: "" }, icon("download"), "Download the brief")
    : h("span", { class: "muted small" }, "The brief is written once the lyrics are approved.");
  return h("section", { class: "panel" },
    h("div", { class: "panel-head" }, h("h2", {}, "1. The brief"), h("span", { class: "muted small" }, "for the planner you use")),
    h("p", { class: "small" }, "The timed transcript with every word's time, the rules of the shots, the limits of the video model, what the stills must be, and the format of the zip to bring back."),
    link);
}

function uploadPanel(ctx, again = false) {
  const input = h("input", { type: "file", accept: ".zip,application/zip", hidden: true, "aria-label": "The zip of stills" });
  const label = h("span", {}, again ? "Upload another zip" : "Drop the zip here, or choose a file");
  const zone = h("div", { class: "drop", tabindex: "0", role: "button" }, icon("upload"), label,
    h("span", { class: "xs faint" }, "metadata.json and the stills beside it"));
  const send = async (file) => {
    if (!file) return;
    label.textContent = `Uploading ${file.name}…`;
    zone.classList.add("has-file");
    try {
      const found = await uploadZip(ctx.id, file);
      toast(importSummary(found));
    } catch (error) {
      toast(error.problems?.length ? `${error.message}: ${error.problems.join("; ")}` : error.message);
      label.textContent = "Not imported. Choose another zip";
    }
    ctx.refresh();
  };
  zone.addEventListener("click", () => input.click());
  zone.addEventListener("keydown", (e) => { if (e.key === "Enter" || e.key === " ") input.click(); });
  zone.addEventListener("dragover", (e) => e.preventDefault());
  zone.addEventListener("drop", (e) => { e.preventDefault(); send(e.dataTransfer.files[0]); });
  input.addEventListener("change", () => send(input.files[0]));
  const busy = ["running", "queued"].includes(ctx.project.status);
  return h("section", { class: "panel" },
    h("div", { class: "panel-head" }, h("h2", {}, again ? "Another zip" : "2. The stills"), h("span", { class: "muted small" }, busy ? "once the run stops" : "one zip")),
    busy ? h("p", { class: "muted small" }, "The run is busy; upload once it stops.") : zone, input);
}

function card(ctx, shot) {
  const files = ctx.records.shot_files[shot.id] || {};
  const found = findingsOf(ctx.records.stills_check, shot.id);
  const kind = found.some(([k]) => k === "errors") ? "errors" : found.length ? "warnings" : null;
  const state = kind === "errors" ? "failed" : files.finish ? "finished" : files.clips ? "raw clip" : "still ready";
  return h("article", { class: cardClasses(ctx, shot, state, [kind && `flagged ${kind}`]), dataset: { shot: shot.id } },
    sceneMedia(ctx, shot, "still", { picture: files.stills, tag: "still" }),
    h("div", { class: "board-body" },
      h("div", { class: "row between" }, h("strong", { class: "mono" }, shot.id), stateBadge(state)),
      shot.beat ? h("p", { class: "board-beat" }, shot.beat) : null,
      h("div", { class: "row between" }, h("span", { class: "mono xs faint" }, `${formatMs(shot.start_ms)} · ${spoken(shot.end_ms - shot.start_ms)}`),
        h("span", { class: "row wrap" }, shot.faces ? h("span", { class: "chip" }, "faces") : null, shot.lines.length ? h("span", { class: "chip" }, shot.lines.join(" ")) : null, versionsChip(files))),
      h("p", { class: "xs faint motion-line" }, shot.motion_prompt),
      notesList(found, "small")));
}

function zipNotes(ctx) {
  const report = ctx.records.stills_check;
  const about = (p) => p.where === "zip" || p.where === "plan";
  const found = [...(report?.errors || []).filter(about).map((p) => ["errors", p]), ...(report?.warnings || []).filter(about).map((p) => ["warnings", p])];
  return found.length ? h("section", { class: "panel" }, h("h2", {}, "The zip"), notesList(found)) : null;
}

function imported(ctx) {
  const { provided } = ctx.records;
  const when = provided.imported_at ? new Date(provided.imported_at).toLocaleString([], { dateStyle: "medium", timeStyle: "short" }) : "";
  const errors = provided.report.errors.length;
  return h("div", { class: "row between wrap" },
    h("p", { class: "muted" }, `${provided.shots.shots.length} shots from ${provided.zip_name || "the zip"}`, when ? ` · imported ${when}` : ""),
    h("p", { class: `small ${errors ? "bad" : "muted"}` }, errors ? `${errors} errors: the gate waits for a zip that fixes them` : "No errors"));
}

function gate(ctx) {
  const errors = ctx.records.stills_check?.errors.length || 0;
  const acceptable = errors && ctx.records.stills_check.errors.every((p) => p.acceptable);
  const approve = acceptable ? {
    label: "Approve with these errors", path: "approve",
    body: () => (confirm(`${errors} errors do not break the video (shot length, lines). Approve the stills with them?`) ? { gate: "review_stills", accept_errors: true } : null),
    done: "The stills are approved with their errors. The clips follow.",
  } : undefined;
  return gateBar(ctx, "review_stills", ctx.records.provided
    ? "Every shot's still as imported, before the clips are made; upload another zip to change them."
    : "Download the brief, make the stills, upload the zip.", { approvable: Boolean(ctx.records.provided) && (!errors || acceptable), approve });
}

export function stillsView(ctx) {
  const shots = ctx.records.shots?.shots;
  const top = [gate(ctx), briefPanel(ctx)];
  if (!shots) {
    return h("div", { class: "stack" }, ...top, uploadPanel(ctx),
      empty(icon("image"), "No stills yet", "Once the zip is imported, every shot appears here on the song's timeline with its still and its findings."));
  }
  const board = boardTop(ctx, ["clips", "finish"], canRemake(ctx));
  return h("div", { class: "stack" }, ...top, songPanel(ctx, { selected: ctx.selected, onShot: (shot) => openScene(ctx, shot.id, "still") }),
    imported(ctx), checks(ctx.records.stills_check, "stills"), zipNotes(ctx),
    h("div", { class: "board" }, shots.map((shot) => card(ctx, shot))),
    uploadPanel(ctx, true), ...board.nodes.slice(1));
}
