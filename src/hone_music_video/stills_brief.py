"""The brief (change 0036 §3): what an external planner needs to plan the shots and make the stills of a
provided project, written to `current/brief/` once the lyrics are approved: `brief.md`, for a person or
a model to read (the video, the owner's notes, the transcript with every word's times, the rules, the
limits of the video word for word, the stills, the format of the zip with an example), and
`transcript.json`, the approved timeline for a reader that prefers data."""

from __future__ import annotations

import hashlib
import io
import json
import zipfile
from pathlib import Path
from typing import Any

from hone_music_video._files import write_bytes, write_json
from hone_music_video.errors import InvalidInput
from hone_music_video.pace import shot_range
from hone_music_video.project import Project, ProjectFile
from hone_music_video.provided import approved_timeline
from hone_music_video.provided_zip import MAX_SHOTS, METADATA, STILL_TYPES
from hone_music_video.records import Timeline
from hone_music_video.records_stills import Brief
from hone_music_video.records_timeline import clock
from hone_music_video.settings import Settings
from hone_music_video.stages_make import FACE_MAX_FRAMES, WAN_FPS, clip_size, output_size
from hone_music_video.stages_plan import system_prompt

FOLDER = "brief"
FILES = ("brief.md", "transcript.json")
VIDEO_LIMITS = "## Limits of the video"  # the part of `limits.md` the motion prompt's writer follows

EXAMPLE: dict[str, Any] = {
    "format_version": "1",
    "shots": [
        {
            "id": "S001",
            "start_ms": 0,
            "end_ms": 6210,
            "still": "S001.png",
            "motion_prompt": "Slow push-in. Dust drifts across the road; the horse's ears turn forward; "
            "the rider stays still.",
            "lines": [],
            "beat": "The hunting road at dusk, the pit hidden under brush.",
            "faces": False,
        },
        {
            "id": "S002",
            "start_ms": 6210,
            "end_ms": 11800,
            "still": "S002.png",
            "motion_prompt": "Static camera. Her eyes close slowly; a tear runs down her cheek; "
            "her face stays still.",
            "lines": ["L001"],
            "beat": "Arnavaz's face on the pillow, eyes wide.",
            "faces": True,
        },
    ],
}


def _video(record: ProjectFile, settings: Settings, timeline: Timeline) -> list[str]:
    final = output_size(settings)
    found = [
        "## The video",
        "",
        f"- Name: {record.name}",
        f"- Length: {clock(timeline.duration_ms)} ({timeline.duration_ms} ms). Every time below is an "
        "integer number of milliseconds from the start of the song.",
        f"- Aspect ratio {settings.aspect_ratio}; the finished video is {final} at {settings.fps} fps.",
        f"- Style: {settings.style}",
        f"- Pace: {settings.pace}" + (f"; mood: {settings.mood}" if settings.mood else ""),
    ]
    if timeline.language:
        found.append(f"- Sung language: {timeline.language}")
    if record.inputs.story:
        found += ["", "## The story (the owner's notes)", "", record.inputs.story]
    if record.inputs.feeling:
        found += ["", "## The feeling (what the viewer should feel)", "", record.inputs.feeling]
    return found


def _transcript(timeline: Timeline) -> list[str]:
    found = ["## The transcript", ""]
    if not timeline.lines:
        found.append("The song has no sung lines: plan the shots on the song's shape and the owner's notes.")
    if timeline.sections:
        found += ["### Sections", "", "| id | kind | start | end | notes |", "|---|---|---|---|---|"]
        found += [f"| {s.id} | {s.kind} | {s.start_ms} | {s.end_ms} | {s.notes} |" for s in timeline.sections]
        found.append("")
    if timeline.lines:
        found += [
            "### Lines and their words",
            "",
            "Each line: its id, start and end in ms, its text; under it every word as `text start end`. "
            "A cut may fall between two words, never inside one.",
            "",
        ]
        for line in timeline.lines:
            found.append(
                f"- **{line.id}** {line.start_ms}-{line.end_ms} ({clock(line.start_ms)}) {line.text}"
            )
            found.append("  - " + " · ".join(f"{w.text} {w.start_ms} {w.end_ms}" for w in line.words))
        found.append("")
    if timeline.instrumental:
        found += ["### Instrumental spans (no singing)", ""]
        for span in timeline.instrumental:
            found.append(
                f"- {span.kind} {span.start_ms}-{span.end_ms}" + (f": {span.notes}" if span.notes else "")
            )
        found.append("")
    return found


def _rules(settings: Settings, timeline: Timeline) -> list[str]:
    preferred = shot_range(settings)
    pace = (
        f"- The pace is `{settings.pace}`: prefer shots of {preferred[0]} to {preferred[1]} ms."
        if preferred
        else f"- The pace is `{settings.pace}`: the shot length follows the story within the limits."
    )
    longest_face = (FACE_MAX_FRAMES - 1) * 1000 // WAN_FPS
    return [
        "## The rules of the shots",
        "",
        "Code checks every one of these; a zip that breaks one is sent back with the finding.",
        "",
        "- The shots tile the song exactly: the first starts at 0, each starts where the one before ends, "
        f"the last ends at {timeline.duration_ms}. Ids `S001`, `S002`, ... in time order.",
        f"- Every shot lasts at least {settings.min_shot_ms} ms and at most {settings.max_shot_ms} ms.",
        "- Never cut inside a sung word: a cut falls at a word's end, at the next word's start or between "
        "them. Prefer cuts on a line start, a section start or the edge of an instrumental span.",
        pace,
        "- `lines`, when you give them, name the lines sung during the shot (a line sung across a cut is "
        "listed by both shots).",
        "- `faces: true` when a face must be recognised: the clip is made at a larger size. It only fits a "
        f"shot of at most {longest_face} ms; a longer face shot takes the plain size.",
        "- Nobody speaks, sings or mouths the lyrics on screen: there is no lip sync. A motion prompt never "
        "names the mouth, lips, jaw, teeth, breath, speaking, singing or words, not even negated.",
        "- Costumes, wounds, objects and the time of day carry over between shots.",
        "",
    ]


def _stills(settings: Settings) -> list[str]:
    final = output_size(settings)
    plain, faces = clip_size(settings, False, 0), clip_size(settings, True, 0)
    return [
        "## The stills",
        "",
        "One still per shot: the shot's first frame, which the video model animates for the shot's length "
        "from the motion prompt alone. It cannot add anyone or anything that is not in the still; faces must "
        "be large to survive the clip's low resolution.",
        "",
        f"- PNG, JPEG or WebP ({', '.join(STILL_TYPES)}); a still may serve several shots.",
        f"- At least the clip's size ({plain}; {faces} with `faces`); {final}, the finished video's size, "
        "is recommended. A larger still is scaled down, a smaller one is never scaled up.",
        f"- Any aspect ratio is accepted and centre-cropped to {settings.aspect_ratio}: keep the subject in "
        "the middle, or deliver the stills in that aspect ratio.",
        "- No text, letters or signs in the picture; no size, frame or border drawn into it.",
        "",
    ]


def _format() -> list[str]:
    example = json.dumps(EXAMPLE, indent=1, ensure_ascii=False)
    return [
        "## What to bring back: one zip",
        "",
        f"A zip with `{METADATA}` and the stills beside it (at the root, or all in one top folder). At most "
        f"{MAX_SHOTS} shots. `{METADATA}`:",
        "",
        "```json",
        example,
        "```",
        "",
        "Per shot, required: `id`, `start_ms`, `end_ms`, `still` (the file's name in the zip) and "
        "`motion_prompt` (for the video model: the camera's one move first, then the one small physical "
        "motion, what moves and what stays still, 20 to 70 words). Optional: `lines` (line ids), `beat` "
        "(what the still shows, kept for the records), `faces` (default false). No other field is accepted.",
        "",
    ]


def brief_text(record: ProjectFile, settings: Settings, timeline: Timeline) -> str:
    """`brief.md`: everything an external planner needs, in reading order (0036 §3)."""
    limits = system_prompt("limits").split(VIDEO_LIMITS, 1)[1].strip()
    lines = [
        f"# Brief: {record.name}",
        "",
        "Plan the shots of this music video and make one still image per shot. The project then animates "
        "each still on a local video model from your motion prompt, cuts the clips to the millisecond on the "
        "timed lyrics below and assembles the video with the song. Read it all before planning.",
        "",
        *_video(record, settings, timeline),
        "",
        *_transcript(timeline),
        *_rules(settings, timeline),
        "## The limits of the video model (the motion prompt)",
        "",
        limits,
        "",
        *_stills(settings),
        *_format(),
    ]
    return "\n".join(lines).rstrip() + "\n"


def write_brief(project: Project, timeline: Timeline) -> Brief:
    """The brief written to `current/brief/` from the approved timeline; its record."""
    record = project.record()
    folder = project.current / FOLDER
    text = brief_text(record, record.settings, timeline)
    write_bytes(folder / FILES[0], text.encode("utf-8"))
    write_json(folder / FILES[1], timeline)
    return Brief(
        folder=project.relative(folder), files=list(FILES), sha256=hashlib.sha256(text.encode()).hexdigest(),
        duration_ms=timeline.duration_ms, lines=len(timeline.lines),
    )  # fmt: skip


def brief(project: Project) -> Path:
    """The brief's folder, written (again) from the kept approved timeline when it is missing;
    `InvalidInput` before the lyrics are approved."""
    folder = project.current / FOLDER
    if not all((folder / name).is_file() for name in FILES):
        try:
            write_brief(project, approved_timeline(project))
        except InvalidInput:
            raise InvalidInput(
                f"{project.id} has no brief yet: approve the lyrics first (the brief is written then)"
            ) from None
    return folder


def brief_zip(project: Project) -> bytes:
    """The brief's files as one zip (the dashboard's download)."""
    folder = brief(project)
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as zf:
        for name in FILES:
            zf.write(folder / name, f"{FOLDER}/{name}")
    return out.getvalue()
