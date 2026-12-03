# Stills provided: a brief out, a zip of stills in (0036)

A project can make its own pictures (the default: the plan and the scenes on the local image models,
[shots.md](shots.md), [cast.md](cast.md)), or take **stills you provide**, made with whatever planner
and image model you prefer. With `stills: "provided"` the run times the lyrics as always, writes a
**brief** for the planner you use, waits for one zip of stills, and makes the clips and the video from
it. No scene is planned or drawn in the project.

```text
hone-music-video new rostam --song song.mp3 --lyrics lyrics.txt --story story.md --stills provided
hone-music-video run projects/rostam                          # to review_lyrics
hone-music-video approve projects/rostam && hone-music-video resume projects/rostam   # the brief; waits
hone-music-video brief projects/rostam                        # prints projects/rostam/current/brief/
# ... plan the shots and make the stills elsewhere, pack them as one zip ...
hone-music-video stills projects/rostam rostam.zip            # imported and checked; the findings
hone-music-video approve projects/rostam && hone-music-video resume projects/rostam   # clips, video
hone-music-video stills projects/rostam rostam-2.zip && hone-music-video remake projects/rostam
```

In the dashboard: tick **Stills provided** on the New video form; the gate card and the **Stills**
view have **Download the brief** and the zip's upload; after the import the view shows every shot on
the song's timeline with its still, its times, its motion prompt and the checks' findings.

## The run

```text
1 measure  2 transcribe  3 lyrics  4 check_lyrics  ⏸ review_lyrics
5 brief                                              ⏸ review_stills
6 clips    7 finish    8 assemble
```

Eight stages and two gates. The hosted calls are the transcription and the lyrics editor; nothing else
needs the internet. An unattended project (`approve: "auto"`) passes `review_stills` the moment a zip
without errors is imported; with errors it waits and tells you. "Prepare only" has no part here: the run
waits for the zip anyway.

## The brief

Written to `current/brief/` once the lyrics are approved, so it carries your corrected times:

- `brief.md`: the video (name, length, aspect ratio, final size and frame rate, style, pace, mood), your
  story notes and feeling, the transcript (every section with its notes, every line with its id and
  times and every word with its times, the instrumental spans), the rules of the shots, the limits of
  the video model word for word (the motion prompt is written by the reader), what the stills must be,
  and the format of the zip with an example.
- `transcript.json`: the approved timeline, for a reader that prefers data.

`hone-music-video brief PROJECT` prints the folder (and writes the brief again when it is missing);
the dashboard downloads both files as one zip.

## The zip

One zip with `metadata.json` and the stills beside it (at the root, or all in one top folder):

```json
{"format_version": "1",
 "shots": [
   {"id": "S001", "start_ms": 0, "end_ms": 6210, "still": "S001.png",
    "motion_prompt": "Slow push-in. Dust drifts across the road; the rider stays still.",
    "lines": [], "beat": "The hunting road at dusk.", "faces": false}
 ]}
```

| Field | Required | Meaning |
|---|---|---|
| `id` | yes | `S001`, `S002`, ... in time order; names the shot's folder |
| `start_ms`, `end_ms` | yes | integer milliseconds from the start of the song |
| `still` | yes | the file's name in the zip (PNG, JPEG or WebP); one still may serve several shots |
| `motion_prompt` | yes | for the video model: the camera's one move first, then the one small motion, what moves and what stays still |
| `lines` | no | the line ids sung over the shot; checked when given |
| `beat` | no | what the still shows; kept as the shot's prompt for the records and the view |
| `faces` | no | `true` when a face must be recognised: the clip gets the larger size (it only fits a shot of about 6.8 s or less) |

No other field is accepted. At most 255 shots; a still at most 25 MB; everything together at most 2 GB
once unpacked. Any aspect ratio is accepted: a still is centre-cropped to the project's and scaled down
to the output size when it is larger, never scaled up.

## The import

`hone-music-video stills PROJECT FILE.zip`, or the upload in the dashboard. The zip is read entry by
entry and refused whole, with the reason, when the metadata is missing, twice or does not fit, a path
leaves its folder, a named still is missing, not a picture or over the limits. A valid zip's shots are
then checked against the timed lyrics with the rules that need no planner: the shots tile the song, each
within the shot limits, no cut inside a sung word, the ids, the lines when given, the words of speech in
a motion prompt (`check-shots` prints them again). Errors that would break the video (a gap, an overlap,
a cut inside a word, a bad id) keep the gate from being approved; the others (a shot too short or too
long, a line listed wrongly) you may approve with `approve --accept-errors` (the dashboard asks).

Each still is kept as the shot's start frame, a version keyed by its bytes in
`current/shots/<id>/versions/` with a record of where it came from (the zip, the file, the crop); the
zip itself is kept once in `current/uploads/`. The import is recorded as `current/provided.json` (the
shots, the stills, the findings), written over the last one; every still of every import stays.

## After the video

Import another zip and **Remake changed clips** (`remake`): only the shots whose still bytes, motion
prompt or times changed get a new clip and finished clip, and the video is cut again. `motion PROJECT
SHOT TEXT` and `redo PROJECT SHOTS` (a new clip seed) work as they do for a planned project
([render.md](render.md)). An import is refused while the run is running.
