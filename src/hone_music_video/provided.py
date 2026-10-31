"""Provided stills (change 0036 §4, §5): the zip an external planner brings back, read entry by entry and
refused whole with the reason, its shots checked against the approved timeline with the rules that need
no planner, each still centre-cropped to the project's aspect ratio and kept as the shot's start frame
(a version keyed by its bytes, D-009), and the import recorded as `current/provided.json`.

The approved timeline is `current/timeline.json`, written by the `brief` stage (as the `plan` stage writes
it for a planned project), so an import needs no run folder and no model."""

from __future__ import annotations

import hashlib
import io
import zipfile
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Any

from PIL import Image, UnidentifiedImageError
from pydantic import ValidationError

from hone_music_video._files import now, read_json, write_bytes, write_json
from hone_music_video._jobs import copy_chosen
from hone_music_video.errors import InvalidInput, RunStateError
from hone_music_video.events import EventLog
from hone_music_video.project import Project
from hone_music_video.records import Made, Problem, Report, Shot, ShotFile, ShotFiles, Shots, Timeline
from hone_music_video.records_stills import Metadata, Provided, ProvidedShot
from hone_music_video.settings import Settings, problems_of
from hone_music_video.shots_check import check_shots
from hone_music_video.stages_make import FACE_MAX_FRAMES, WAN_FPS, clip_frames, output_size

MAX_SHOTS = 255
MAX_STILL_BYTES = 25 * 1024 * 1024
MAX_METADATA_BYTES = 16 * 1024 * 1024
MAX_ZIP_BYTES = 2 * 1024**3  # uncompressed, every entry together
STILL_TYPES = (".png", ".jpg", ".jpeg", ".webp")
METADATA = "metadata.json"
RECORD = "provided.json"
TIMELINE = "timeline.json"
UPLOADS = "uploads"
MODEL = "provided"  # the `Made` record's model of a provided still
IGNORED = ("__MACOSX/",)  # what a zip made on a Mac carries beside the files
IGNORED_NAMES = (".DS_Store", "Thumbs.db")
Crop = tuple[int, int, int, int]
Files = dict[str, zipfile.ZipInfo]


# ------------------------------------------------------------------------------ the timeline and the record


def keep_timeline(project: Project, timeline: Timeline) -> None:
    """The approved timeline, kept for the brief and the import (design §4: `current/timeline.json`)."""
    write_json(project.current / TIMELINE, timeline)


def approved_timeline(project: Project) -> Timeline:
    path = project.current / TIMELINE
    if not path.is_file():
        raise InvalidInput(
            f"{project.id} has no approved lyrics yet: approve the lyrics first; the brief follows"
        )
    return read_json(path, Timeline)


def imported(project: Project) -> Provided | None:
    """The last import, or None before one."""
    path = project.current / RECORD
    return read_json(path, Provided) if path.is_file() else None


def shots_of(project: Project) -> Shots | None:
    found = imported(project)
    return found.shots if found else None


def write_shots(project: Project, shots: Shots) -> None:
    """The shots of the import changed in place (a motion prompt, a clip seed; 0027 §7)."""
    found = imported(project)
    if found is None:
        raise RunStateError(f"{project.id} has no stills imported yet; import a zip first")
    write_json(project.current / RECORD, found.model_copy(update={"shots": shots}))
    write_json(project.current / "shots.json", shots)


def ready(project: Project) -> Provided:
    """The import the gate takes: one exists and nothing in it would break the video (the acceptable
    errors are the owner's to accept, D-027)."""
    found = imported(project)
    if found is None:
        raise RunStateError(
            f"{project.id}: no stills imported yet; download the brief, make the stills, then import the zip "
            "(`hone-music-video stills PROJECT FILE.zip`)"
        )
    if found.blocking:
        first = ", ".join(found.blocking[:5]) + (" …" if len(found.blocking) > 5 else "")
        raise RunStateError(
            f"the stills have {len(found.blocking)} errors that would break the video ({first}); "
            "import a zip that fixes them"
        )
    return found


def redo_seeds(shots: Shots, ids: Sequence[str]) -> Shots:
    """New clip seeds for these shots: the next remake makes their clips again."""
    rows = [s.model_copy(update={"clip_seed": s.clip_seed + 1}) if s.id in ids else s for s in shots.shots]
    return shots.model_copy(update={"shots": rows})


def set_motion(shots: Shots, shot_id: str, text: str) -> Shots:
    rows = [s.model_copy(update={"motion_prompt": text}) if s.id == shot_id else s for s in shots.shots]
    return shots.model_copy(update={"shots": rows})


# ------------------------------------------------------------------------------ the zip, read


def _ignored(name: str) -> bool:
    return name.startswith(IGNORED) or PurePosixPath(name).name in IGNORED_NAMES


def _safe(name: str) -> PurePosixPath:
    if name.startswith("/") or "\\" in name or "\0" in name or ".." in name.split("/"):
        raise InvalidInput(
            f"the zip has {name!r}: a path outside its folder; pack the stills beside {METADATA}"
        )
    return PurePosixPath(name)


def _decode(data: bytes, name: str) -> Image.Image:
    try:
        image = Image.open(io.BytesIO(data))
        image.load()
    except (UnidentifiedImageError, OSError, ValueError, SyntaxError) as error:
        why = f"{name} does not decode as a picture ({type(error).__name__}): give a PNG, JPEG or WebP"
        raise InvalidInput(why) from None
    return image


def _metadata(zf: zipfile.ZipFile, info: zipfile.ZipInfo) -> Metadata:
    if info.file_size > MAX_METADATA_BYTES:
        raise InvalidInput(f"{METADATA} is {info.file_size} bytes: too large to be the shots")
    try:
        found = Metadata.model_validate_json(zf.read(info))
    except ValidationError as error:
        problems = problems_of(error)
        raise InvalidInput(f"{METADATA} does not fit the format: " + "; ".join(problems), problems) from None
    if len(found.shots) > MAX_SHOTS:
        raise InvalidInput(
            f"{METADATA} has more than {MAX_SHOTS} shots ({len(found.shots)}); a video has fewer"
        )
    return found


def _stills_named(zf: zipfile.ZipFile, metadata: Metadata, files: Files) -> None:
    """Every still a shot names is in the zip, a picture type, within the size limit and decodes."""
    for name in dict.fromkeys(shot.still for shot in metadata.shots):
        who = next(s.id for s in metadata.shots if s.still == name)
        info = files.get(name)
        if info is None:
            raise InvalidInput(f"{who} names the still {name!r}, which the zip does not have")
        if PurePosixPath(name).suffix.lower() not in STILL_TYPES:
            raise InvalidInput(f"{name} is not PNG, JPEG or WebP ({', '.join(STILL_TYPES)})")
        if info.file_size > MAX_STILL_BYTES:
            raise InvalidInput(
                f"{name} is {info.file_size} bytes, over {MAX_STILL_BYTES} bytes; make it smaller"
            )
        _decode(zf.read(info), name).close()


def read_zip(path: Path) -> tuple[Metadata, Files]:
    """The zip read entry by entry (never extracted whole): its one `metadata.json` (at the root or in one
    top folder) read strictly, and the files beside it by name. Refused whole, with the reason, when an
    entry's path leaves its folder, the metadata is missing, twice or does not fit, a named still is
    missing, not a picture type, over the limits or does not decode (0036 §5)."""
    try:
        zf = zipfile.ZipFile(path)
    except zipfile.BadZipFile:
        raise InvalidInput(f"{path.name} is not a zip file") from None
    with zf:
        infos = [i for i in zf.infolist() if not i.is_dir() and not _ignored(i.filename)]
        if sum(i.file_size for i in infos) > MAX_ZIP_BYTES:
            raise InvalidInput(
                f"the zip holds more than {MAX_ZIP_BYTES} bytes once unpacked; send smaller stills"
            )
        names = [_safe(i.filename) for i in infos]
        metas = [(n, i) for n, i in zip(names, infos, strict=True) if n.name == METADATA]
        if len(metas) != 1:
            raise InvalidInput(f"the zip must hold one {METADATA} beside the stills; it holds {len(metas)}")
        root, meta = metas[0][0].parent, metas[0][1]
        metadata = _metadata(zf, meta)
        files = {
            str(n.relative_to(root)): i
            for n, i in zip(names, infos, strict=True)
            if i is not meta and n.is_relative_to(root)
        }
        _stills_named(zf, metadata, files)
    return metadata, files


# ------------------------------------------------------------------------------ the stills, kept


def fit(image: Image.Image, aspect_ratio: str, output: tuple[int, int]) -> tuple[Image.Image, Crop]:
    """The picture centre-cropped to the aspect ratio and scaled down to the output size when it is
    larger, never up; the crop box on the original."""
    aw, ah = (int(n) for n in aspect_ratio.split(":"))
    w, h = image.size
    if w * ah > h * aw:  # wider than the aspect: the middle band
        cw, ch = h * aw // ah, h
    else:
        cw, ch = w, w * ah // aw
    left, top = (w - cw) // 2, (h - ch) // 2
    box: Crop = (left, top, left + cw, top + ch)
    found = image.convert("RGB").crop(box)
    if cw > output[0] or ch > output[1]:
        found = found.resize(output, Image.Resampling.LANCZOS)
    return found, box


def _png(image: Image.Image) -> bytes:
    out = io.BytesIO()
    image.save(out, "PNG")
    return out.getvalue()


@dataclass(frozen=True)
class _Zip:
    """One zip being imported: its path, where it is kept in the project, and its sha256."""

    path: Path
    kept: str
    sha256: str


def _keep_zip(project: Project, zip_path: Path) -> _Zip:
    """The zip kept once as `current/uploads/<sha12>.zip` (the originals, as received)."""
    data = zip_path.read_bytes()
    digest = hashlib.sha256(data).hexdigest()
    kept = project.current / UPLOADS / f"{digest[:12]}.zip"
    if not kept.is_file():
        write_bytes(kept, data)
    return _Zip(zip_path, project.relative(kept), digest)


def _keep_still(
    project: Project, settings: Settings, shot: ProvidedShot, data: bytes, made: dict[str, Any]
) -> ShotFile:
    """The cropped still as the shot's start frame: a version keyed by its bytes with its `Made` record,
    and `still.png` (what the clips read); a version that exists is not written again (D-009)."""
    key = hashlib.sha256(data).hexdigest()
    folder = project.current / "shots" / shot.id
    out = folder / "versions" / f"stills-{key[:12]}.png"
    if not (out.is_file() and out.with_suffix(".json").is_file()):
        write_bytes(out, data)
        record = Made(
            stage="stills", subject=shot.id, file=project.relative(out), key=key, model=MODEL,
            prompt=shot.beat, seed=0, inputs=made, settings=settings.model_dump(mode="json"),
            made_at=now(),
        )  # fmt: skip
        write_json(out.with_suffix(".json"), record)
    copy_chosen(out, folder / "still.png")
    return ShotFile(shot=shot.id, file=project.relative(out), key=key)


def _keep_stills(project: Project, one: _Zip, metadata: Metadata, files: Files) -> ShotFiles:
    """Every still named, cropped once and kept as the start frame of each shot that names it."""
    settings = project.settings
    ow, oh = (int(n) for n in output_size(settings).split("x"))
    rows: list[ShotFile] = []
    cache: dict[str, tuple[bytes, dict[str, Any]]] = {}
    with zipfile.ZipFile(one.path) as zf:
        for shot in metadata.shots:
            if shot.still not in cache:
                raw = zf.read(files[shot.still])
                with _decode(raw, shot.still) as image:
                    fitted, box = fit(image, settings.aspect_ratio, (ow, oh))
                about = {
                    "zip": {"path": one.kept, "sha256": one.sha256},
                    "still": {"name": shot.still, "sha256": hashlib.sha256(raw).hexdigest()},
                    "crop": list(box),
                    "size": list(fitted.size),
                }
                cache[shot.still] = (_png(fitted), about)
            data, about = cache[shot.still]
            rows.append(_keep_still(project, settings, shot, data, about))
    return ShotFiles(shots=rows)


# ------------------------------------------------------------------------------ the shots, checked


def _shot(row: ProvidedShot, seeds: dict[str, int]) -> Shot:
    """A provided shot as §4.3 reads it: no cast, no camera, the beat as its prompt; a face shot is a
    medium shot (the framing a recognisable face needs), any other wide."""
    return Shot(
        id=row.id, start_ms=row.start_ms, end_ms=row.end_ms, lines=row.lines, beat=row.beat,
        framing="medium" if row.faces else "wide", faces=row.faces, cast=[], location="", camera="",
        still_prompt=row.beat, motion_prompt=row.motion_prompt, clip_seed=seeds.get(row.id, 0),
    )  # fmt: skip


def _faces_long(shots: Shots) -> list[Problem]:
    """`faces-long`: a face shot longer than the larger clip size allows takes the plain size (D-082)."""
    longest = (FACE_MAX_FRAMES - 1) * 1000 // WAN_FPS
    found: list[Problem] = []
    for s in shots.shots:
        lasts = s.end_ms - s.start_ms
        if s.faces and clip_frames(lasts) > FACE_MAX_FRAMES:
            why = (
                f"faces is true on a {lasts} ms shot; a clip longer than {longest} ms does not fit the "
                "larger size and takes the plain one: cut it shorter for a recognisable face"
            )
            found.append(Problem(rule="faces-long", where=s.id, message=why))
    return found


def check_provided(shots: Shots, timeline: Timeline, settings: Settings) -> Report:
    """The shots checked with the rules that need no planner's plan (0036 §5): the timing rules, the
    lines when given, the motion prompt's words, and a face shot too long for the larger size."""
    report = check_shots(shots, timeline, [], settings, provided=True)
    return report.model_copy(update={"warnings": report.warnings + _faces_long(shots)})


# ------------------------------------------------------------------------------ the import


def import_zip(project: Project, zip_path: Path, *, name: str | None = None) -> Provided:
    """One import (0036 §5): the zip read and checked, the shots checked against the approved timeline,
    the zip and each still kept, the import recorded over the last one (the clip seeds of the shots kept
    by id). Nothing is refused for a finding: the report says what the gate will not pass."""
    timeline = approved_timeline(project)
    metadata, files = read_zip(zip_path)
    previous = imported(project)
    seeds = {s.id: s.clip_seed for s in previous.shots.shots} if previous else {}
    shots = Shots(shots=[_shot(row, seeds) for row in metadata.shots])
    report = check_provided(shots, timeline, project.settings)
    named = {s.still for s in metadata.shots}
    unused = [
        Problem(rule="unused-file", where="zip", message=f"{n} is in the zip but no shot names it")
        for n in files
        if n not in named
    ]
    report = report.model_copy(update={"warnings": report.warnings + unused})
    one = _keep_zip(project, zip_path)
    stills = _keep_stills(project, one, metadata, files)
    found = Provided(
        imported_at=now(), zip_sha256=one.sha256, zip_name=name or zip_path.name, shots=shots, stills=stills,
        report=report,
    )  # fmt: skip
    write_json(project.current / RECORD, found)
    write_json(project.current / "shots.json", shots)
    EventLog(project.events_file).write(
        "stills_imported", shots=len(shots.shots), errors=len(report.errors), warnings=len(report.warnings)
    )
    return found
