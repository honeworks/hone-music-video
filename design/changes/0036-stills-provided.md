# 0036: Stills provided: a brief out, a zip of stills in, the video from there

## Status

`accepted (approved by the maintainer 2026-10-31)`, built the same day on `design/0036-stills-provided`
(D-184 says how); proposed the same day, asked for by the owner after
reviewing *Rostam's Death (Sol)*'s scenes.

## Context

The local image model draws clean pictures that do not tell the story: *Rostam's Death (Sol)* has a
pit that is a tidy trench, a whip that lies on the horse like a string, a rider on a saddle with no
horse under him, one face for Rostam in every shot and one smile for Shaghad; nothing falls, strikes or
pierces. Three measured changes (0029, 0034, 0035) moved the facts a picture keeps by a few points each
and ended at the same ceiling. The owner's conclusion: the still images should be made by a strong
hosted model outside this project, and the planning with them; this project should keep what it does
well, the timed lyrics to the millisecond, the clips on the local video model, and the assembly.

What exists already: the timed lyrics with their gate (§6), `check_shots` (§5.2), the clips, the
finishing and the assembly from a start frame per shot (§10 to §12), the remake of only the shots that
changed (§11.2), and Hone Frame's "replace with a file" per scene (§9).

## Problem

1. There is no way to run a project whose stills come from outside: the run plans and draws scenes on
   the local models before it reaches the clips.
2. An external planner has nothing to plan from: the timed transcript, the limits of the video model
   and the shot rules live in the planner's prompts and in `design/current.md`, not in a file the owner
   can hand to another model.
3. Nothing reads a set of stills with their times and motion prompts, checks them against the song and
   makes them the shots.

## Options

1. **Leave it as it is.** The owner plans elsewhere, copies each still into the Scenes view with
   "replace with a file", edits each motion prompt by hand. Forty-six replacements per song, and the local
   planner's shot list still decides the cuts. Rejected.
2. **Keep the local plan, replace only the pictures.** The planner plans the shots, the brief carries its
   beats, the external model draws each beat, the zip replaces the scenes' pictures. Smaller, but the
   owner asked that no planning happen locally: the external model is the better planner too, and the
   local plan is what produced the pictures above. Rejected.
3. **A second way through the run: stills provided.** The run times the lyrics as now, writes a brief
   for an external planner, waits for a zip of stills with one metadata file, checks it against the
   timeline, and makes the clips and the video from it. Chosen.

## Decision

### 1. A project's stills are `planned` or `provided`

A new setting, `stills` (`"planned"`, the default, or `"provided"`), stored with the project like every
setting, so a project stored before reads `planned` and behaves as now. It is fixed at creation
(`new --stills provided`, a **Stills provided** switch on the New video form). It never reaches a
planner.

### 2. The run of a provided project

```text
1 measure  2 transcribe  3 lyrics  4 check_lyrics  ⏸ review_lyrics     (unchanged, owner timing too)
5 brief    the brief written from the approved timeline, no model call  ⏸ review_stills
6 clips    7 finish    8 assemble                                      (unchanged)
```

Eight stages and two gates. No planner, no image model and no frame workspace: `plan`, `check_plan`,
`review_plan`, `scenes` and `review_scenes` are not in a provided project's workflow. The gates keep
their meaning for an unattended project (`approve: "auto"`, 0004): `review_lyrics` passes unless the
check has errors, `review_stills` passes the moment a zip without errors is imported (§5).

### 3. The brief (stage 5)

Written to `current/brief/` after the lyrics are approved, so it carries the owner's corrected times:

- `brief.md`: for a person or a model to read, in this order: what the video is (name, length,
  aspect ratio, resolution, frame rate), the owner's story notes and feeling and the style words, the
  **transcript** (every section with its notes, every line with its id, start and end in
  milliseconds and its text, and its words with their times, so a cut is never placed inside a word),
  the instrumental spans, the **rules** (the shots tile the song exactly from 0 to `duration_ms`;
  each between `min_shot_ms` and `max_shot_ms`; a cut only at a word's end or start, preferably on a
  line, section or instrumental boundary; the pace's preferred length; no one speaks or sings on screen;
  the limits of the video of §8.3 word for word, since the motion prompt is written by the reader), the
  **stills** (one per shot, the shot's first frame; PNG, JPEG or WebP; at least the clip's size, the
  output size recommended; any aspect ratio is centre-cropped to the project's, so the subject belongs
  in the middle), and the **format of the answer** (§4) with one worked example.
- `transcript.json`: the approved `timeline.json`, for a reader that prefers data.

`hone-music-video brief PROJECT` prints the folder (and writes the brief again from the approved
timeline, for a project whose brief was made by an older version); the dashboard's gate card has
**Download the brief** (`GET /api/projects/<id>/brief`, a zip of the two files).

### 4. The zip

One zip, with `metadata.json` and the stills beside it (at the root or in one top folder):

```json
{"format_version": "1",
 "shots": [
   {"id": "S001", "start_ms": 0, "end_ms": 6210, "still": "S001.png",
    "motion_prompt": "Slow push-in. Dust drifts across the road; the horse's ears turn forward; the rider stays still.",
    "lines": [], "beat": "The hunting road at dusk, the pit hidden under brush.", "faces": false}
 ]}
```

Per shot, required: `id` (a safe name, `S001`), `start_ms`, `end_ms`, `still` (a file in the zip),
`motion_prompt` (for the video model). Optional: `lines` (the line ids sung over it, checked when
given), `beat` (what the still shows, kept as the shot's prompt for the records and the view), `faces`
(true when a face must be recognisable: the clip gets the larger size, §11.1; default false). Unknown
fields are refused (`extra="forbid"`, as every record). A still may be named by several shots.

### 5. The import

`hone-music-video stills PROJECT FILE.zip`, or **Upload stills** on the gate card
(`POST /api/projects/<id>/stills`, the zip as the request body, `application/zip`; the server writes it
to `current/uploads/` on the real disk as it arrives, never into memory whole). At any time while
`review_stills` waits, and again after the video is made (§6). Refused while the run is running (409,
`RunStateError`), as a remake is.

What one import does, in order:

1. **The zip is read entry by entry, never extracted whole.** Refused with the reason when: it has no
   `metadata.json` or more than one; an entry's name has a path outside its folder; it has more than
   `MAX_SHOTS` (255) shots; a still is over 25 MB or the entries together over 2 GB uncompressed; a still
   is not PNG, JPEG or WebP or does not decode (Pillow, with its decompression limit); a shot names a
   still the zip does not have. A still in the zip that no shot names is a warning.
2. **The metadata is read strictly** and becomes the shots of §4.3: `framing` is `medium` when `faces`
   is true, else `wide`; `cast`, `location` and `camera` are empty; `still_prompt` is the beat;
   `motion_prompt` as given.
3. **The shots are checked** with the rules of `check_shots` that do not need a planner's plan: the
   tiling, the lengths, no cut inside a sung word, the ids, a sung word longer than the longest shot,
   the lines when given, cuts far from a boundary, the pace, `faces` on a clip longer than the larger
   size allows (an error: the clip would not fit, D-082), and the words of speech or of the mouth in a
   motion prompt. The cast, anchor, framing-run and model-limit rules are not applied: there is no cast
   and no planner. Errors that would break the video (tiling, cuts inside words, ids, a still missing)
   keep the gate from being approved; the acceptable ones may be approved with an acknowledgement, as at
   the shot gate (D-027).
4. **Each still is kept** as the shot's start frame: centre-cropped to the project's aspect ratio,
   scaled down to the output size when larger (never up), written as
   `current/shots/<id>/versions/stills-<key>.png` with a `Made` record (`stage: "stills"`,
   `model: "provided"`, `prompt`: the beat, `inputs`: the zip's sha256, the still's name in it, its
   sha256 and the crop), `key` the sha256 of the bytes kept, and `still.png`; a key that exists is not
   written again (D-009). The original file is kept once as `current/uploads/<sha>.<ext>`.
5. **The import is recorded** as `current/provided.json` (`Provided`: `imported_at`, the zip's sha256,
   the shots as `Shots`, the stills as `ShotFiles`, the `Report`), written atomically over the last one;
   `current/shots.json` is written too, for people. The events log gets `stills_imported` with the
   counts.

**The gate.** `review_stills` is approved when `provided.json` exists and its report has no error
(acceptable ones acknowledged); approving decides the gate with that `Provided` through hone-flow's
`edit`, as `review_scenes` does, so the clips take the shots as imported. Unattended, an import
without errors approves it at once and the run goes on; an import with errors leaves it waiting with the
findings, and the owner is notified as at any gate (§13.4).

### 6. From the clips on

Stages 6 to 8 are the clips, the finish and the assembly as they are. In a provided project the clips
stage reads `current/provided.json` instead of the scenes in use (the same place `_scenes` reads now),
so a zip imported after the video is made, followed by `remake` (the dashboard's **Remake changed
clips**), makes again only the shots whose still bytes, motion prompt or seed changed, and cuts the video
again (§11.2). A shot whose times changed has a new clip key by its length; a shot id that is gone keeps
its folder. `redo PROJECT SHOTS` (a new clip seed), `motion PROJECT SHOT TEXT` and `assemble` work as
they do.

### 7. The dashboard

- **New video**: a **Stills provided** switch. With it on, the scenes' image models and the Prepare
  switch are hidden (nothing to prepare: every hosted call is before the brief); the story, the feeling,
  the style, the pace and the shot limits stay, because they go into the brief.
- The **Overview**'s pipeline shows the eight stages and two gates of §2. The gate card of
  `review_stills` has **Download the brief**, **Upload stills** (a file picker), the import's findings
  and the gate's controls (`decide.js`, as every gate: a note box, Approve, and for this gate no reject:
  a new zip is the way to change the answer).
- A **Stills** view replaces Plan and Scenes for a provided project: before the import, the brief's
  download and the upload; after it, one card per shot on the song's timeline in time order (the still,
  the times and length, the lines, the motion prompt, the beat, its findings under it), the warnings the
  zip raised, and the upload for another zip. A card opens the scene viewer as the Clips view's does.
- The **Clips**, **Preview** and **Video** views are unchanged. The Lyrics view and its Calls are
  unchanged.

### 8. The public API and the CLI

```python
hmv.create_project(..., settings=Settings(stills="provided"))
hmv.brief(project)                       # Path: current/brief/, written from the approved timeline
hmv.import_stills(project, Path("rostam.zip"))   # Provided: the shots, the stills, the report
hmv.approve(project)                     # review_stills, when the report has no error
hmv.remake(project)                      # after a later zip
```

```text
hone-music-video new rostam song.wav --lyrics lyrics.txt --story story.md --stills provided
hone-music-video brief rostam                # prints current/brief/
hone-music-video stills rostam rostam.zip    # imports, prints the findings
hone-music-video approve rostam
hone-music-video stills rostam rostam-2.zip && hone-music-video remake rostam
```

### 9. What is not changed

The lyrics stages and their gate, the owner's timing, the clips, the finishing, the assembly, the
remakes, the costs, the notifications, the editor files, and everything of a `planned` project.

## Consequences

- A provided project makes two hosted calls (the transcription, the lyrics editor) and no other: the
  plan's cost and time move outside the project.
- The pictures are whatever the external model makes; this project checks only what it can check (the
  times, the files, the words of the motion prompt). It is not a picture judge, as before.
- The Stills view is a third view that reads the same records the Clips view reads; the Plan and
  Scenes views do not change.
- `check_shots` gains a way to run a subset of its rules (a `provided=True` argument, or the rules
  listed); the rules themselves do not change.
- About 600 lines: `provided.py` (the zip read, checked and kept; the record), `brief.py` (the brief
  written), the workflow's second stage set, the CLI commands, the API routes, `views/stills.js`.

## Migration and compatibility

- **Stored formats:** `Settings.stills` is new with a default, so every stored `project.json` reads.
  `current/provided.json` is new. `Shot` does not change (the import fills its fields). `Made` gains no
  field: `model: "provided"` and the zip in `inputs`. No deprecation.
- **Dependencies, extras, secrets:** none; `zipfile` is the standard library, Pillow is a core
  dependency already. The zip is the owner's own file; nothing of it is sent anywhere.
- **A crash halfway:** the stills are written as versions by key before `provided.json`, and
  `provided.json` is written atomically (`write_json`): a crash leaves the previous import whole or the
  new one whole, with at most some versions of a half-import kept, which a retry reuses by key. The
  uploaded zip is written to a temporary name and renamed into place.
- **Two processes:** two imports at once: the later `provided.json` wins and every still of both is
  kept as a version. An import during the run's clips is refused before it writes anything.
- **The smaller option** is option 2 (the local plan, only the pictures replaced). It keeps the local
  planner in the loop the owner wants out; the brief and the zip reader are needed either way.

## Verification

### Guarantees (new acceptance cases, after 84 in `design/current.md` §14; 80 to 84 are 0035's)

85. A project with `stills: "provided"` runs the lyrics stages, writes the brief (the approved timeline
    with every word's times, the rules, the limits of the video and the format) and waits at
    `review_stills`; no planner and no image model is called; a project stored without the setting
    runs as before.
86. A zip is read entry by entry and refused whole, with the reason, when its metadata is missing,
    strict reading fails, an entry's path leaves its folder, a named still is missing, a still does not
    decode or is over the limits; a valid zip's shots are checked against the timeline with the timing,
    word, length, lines, faces and motion-prompt rules, and the findings are kept with the import.
87. Each still is centre-cropped to the aspect ratio, never scaled up, kept as a version keyed by its
    bytes with its origin recorded, and the clip made from it is keyed by it, so a later zip followed
    by `remake` makes again only the shots whose still, motion prompt or times changed.
88. `review_stills` cannot be approved without an import or with an error in its report; unattended, an
    import without errors approves it and the run goes on to the clips; an import while the run is
    running is refused.
89. The brief and the import are reachable from the CLI and the dashboard (`brief`, `stills`; the gate
    card's download and upload; the Stills view), and the New video form's switch creates a provided
    project.

### Tests

- `tests/unit/test_provided.py`: the metadata read strictly (85, 86); every refusal of 86 with a zip
  built in the test (a path outside, a missing still, a bad image, over the limits, two metadata files);
  the crop and the key (87); the rules applied and the ones not applied (86); the record written and
  read back.
- `tests/unit/test_brief.py`: the brief holds every line and word time, the rules, §8.3 word for word
  and the example; written again from the timeline (85).
- `tests/e2e/test_ac85_stills_provided.py`: a provided project through the fakes from the song to the
  video with a zip built in the test, no planner call, the gate's refusals and its unattended approval
  (85, 88), a second zip with one still changed and `remake` making only that clip (87).
- `tests/integration/test_dashboard_stills.py`: the upload route with a zip body, the brief download,
  the Stills view's records, the New video switch (89).
- `tests/integration/test_cli.py`: `new --stills provided`, `brief`, `stills` (89).
