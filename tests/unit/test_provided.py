"""The zip of provided stills (0036 §4, §5): the metadata read strictly, every refusal with its reason, the
shots checked with the rules that need no planner, each still centre-cropped and kept as a version keyed by
its bytes, the import recorded and read back, the motion prompts and clip seeds edited in place."""

from __future__ import annotations

import io
import json
import zipfile
from pathlib import Path
from typing import Any

import pytest
from PIL import Image

import hone_music_video as hmv
from hone_music_video import provided, provided_zip
from hone_music_video.errors import InvalidInput, RunStateError
from hone_music_video.records import Line, Section, Timeline, Word
from hone_music_video.testing import make_song

STATIC = "Static camera. Dust drifts."
PUSH = "Slow push-in. Her hair moves."
FADE = "Static camera. The light fades."


def timeline(duration_ms: int = 20_000) -> Timeline:
    """Two lines of three words each; the first word of L002 is sung from 9000 to 9600 ms."""
    words = [
        [
            Word(text="she", start_ms=1000, end_ms=1400),
            Word(text="waits", start_ms=1500, end_ms=2200),
            Word(text="here", start_ms=2300, end_ms=3000),
        ],
        [
            Word(text="the", start_ms=9000, end_ms=9600),
            Word(text="wind", start_ms=9700, end_ms=10400),
            Word(text="blows", start_ms=10500, end_ms=11200),
        ],
    ]
    lines = [
        Line(
            id=f"L00{n}", section="verse-1", text=" ".join(w.text for w in ws), start_ms=ws[0].start_ms,
            end_ms=ws[-1].end_ms, heard_first=0, heard_last=2, words=ws,
        )
        for n, ws in enumerate(words, 1)
    ]  # fmt: skip
    return Timeline(
        duration_ms=duration_ms,
        language="en",
        sections=[Section(id="verse-1", kind="verse", start_ms=1000, end_ms=11200)],
        lines=lines,
        instrumental=[],
    )


def picture(size: tuple[int, int] = (64, 36), colour: tuple[int, int, int] = (200, 40, 40)) -> bytes:
    out = io.BytesIO()
    Image.new("RGB", size, colour).save(out, "PNG")
    return out.getvalue()


def shots(duration_ms: int = 20_000) -> list[dict[str, Any]]:
    return [
        {"id": "S001", "start_ms": 0, "end_ms": 6000, "still": "S001.png", "motion_prompt": STATIC,
         "lines": ["L001"]},
        {"id": "S002", "start_ms": 6000, "end_ms": 13000, "still": "S002.png", "motion_prompt": PUSH,
         "lines": ["L002"], "faces": True, "beat": "Her face."},
        {"id": "S003", "start_ms": 13000, "end_ms": duration_ms, "still": "S001.png", "motion_prompt": FADE},
    ]  # fmt: skip


def make_zip(
    path: Path,
    rows: list[dict[str, Any]] | None = None,
    files: dict[str, bytes] | None = None,
    *,
    folder: str = "",
    metadata: Any = None,
) -> Path:
    rows = shots() if rows is None else rows
    if files is None:
        files = {"S001.png": picture(), "S002.png": picture((1920, 1080), (40, 200, 40))}
    data = {"format_version": "1", "shots": rows} if metadata is None else metadata
    with zipfile.ZipFile(path, "w") as zf:
        zf.writestr(f"{folder}metadata.json", json.dumps(data))
        for name, content in files.items():
            zf.writestr(f"{folder}{name}", content)
    return path


@pytest.fixture
def project(tmp_path: Path) -> hmv.Project:
    song = make_song(tmp_path / "song.wav", 20_000)
    found = hmv.create_project(tmp_path / "projects", "Stills", song, settings={"stills": "provided"})
    provided.keep_timeline(found, timeline())  # what the brief stage writes after the lyrics are approved
    return found


# ------------------------------------------------------------------------------ the metadata


def test_the_metadata_is_read_strictly(tmp_path: Path) -> None:
    rows = shots()
    rows[0]["camera"] = "push-in"  # not a field of the format
    with pytest.raises(InvalidInput, match="camera"):
        provided.read_zip(make_zip(tmp_path / "a.zip", rows))
    without = [{k: v for k, v in r.items() if k != "motion_prompt"} for r in rows]
    with pytest.raises(InvalidInput, match="motion_prompt"):
        provided.read_zip(make_zip(tmp_path / "b.zip", without))
    with pytest.raises(InvalidInput, match=r"metadata\.json"):
        provided.read_zip(make_zip(tmp_path / "c.zip", metadata="not json"))
    meta, files = provided.read_zip(make_zip(tmp_path / "d.zip"))
    assert [s.id for s in meta.shots] == ["S001", "S002", "S003"] and set(files) == {"S001.png", "S002.png"}
    assert meta.shots[0].faces is False and meta.shots[0].beat == "" and meta.shots[1].faces is True


def test_the_stills_may_sit_in_one_top_folder(tmp_path: Path) -> None:
    meta, files = provided.read_zip(make_zip(tmp_path / "a.zip", folder="rostam/"))
    assert len(meta.shots) == 3 and set(files) == {"S001.png", "S002.png"}


TWO = {"S001.png": picture(), "S002.png": picture()}


@pytest.mark.parametrize(
    ("files", "why"),
    [
        ({"S001.png": picture()}, "S002.png"),  # a still the zip does not have
        ({"S001.png": picture(), "S002.png": b"not a picture"}, "does not decode"),
        (TWO | {"../x.png": picture()}, "outside"),
        (TWO | {"more/metadata.json": b"{}"}, r"one metadata\.json"),
        (TWO | {"S002.gif": b"GIF89a"}, r"S002\.gif"),
    ],
)
def test_a_zip_is_refused_whole_with_the_reason(tmp_path: Path, files: dict[str, bytes], why: str) -> None:
    rows = shots()
    if "S002.gif" in files:
        rows[1]["still"] = "S002.gif"
    with pytest.raises(InvalidInput, match=why):
        provided.read_zip(make_zip(tmp_path / "a.zip", rows, files))


def test_a_zip_without_metadata_or_over_the_limits_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "none.zip"
    with zipfile.ZipFile(path, "w") as zf:
        zf.writestr("S001.png", picture())
    with pytest.raises(InvalidInput, match=r"metadata\.json"):
        provided.read_zip(path)
    monkeypatch.setattr(provided_zip, "MAX_SHOTS", 2)
    with pytest.raises(InvalidInput, match="more than 2 shots"):
        provided.read_zip(make_zip(tmp_path / "many.zip"))
    monkeypatch.setattr(provided_zip, "MAX_SHOTS", 255)
    monkeypatch.setattr(provided_zip, "MAX_STILL_BYTES", 100)
    with pytest.raises(InvalidInput, match="over 100 bytes"):
        provided.read_zip(make_zip(tmp_path / "big.zip"))


# ------------------------------------------------------------------------------ the crop


@pytest.mark.parametrize(
    ("size", "cropped", "box"),
    [
        ((1920, 1080), (1920, 1080), (0, 0, 1920, 1080)),  # the output size: as it is
        ((3840, 2160), (1920, 1080), (0, 0, 3840, 2160)),  # larger: scaled down
        ((1000, 1000), (1000, 562), (0, 219, 1000, 781)),  # square: the middle band, never scaled up
        ((2000, 500), (888, 500), (556, 0, 1444, 500)),  # wide: the middle, never scaled up
    ],
)
def test_a_still_is_centre_cropped_to_the_aspect_and_never_scaled_up(
    size: tuple[int, int], cropped: tuple[int, int], box: tuple[int, int, int, int]
) -> None:
    fitted, crop = provided.fit(Image.new("RGB", size, (1, 2, 3)), "16:9", (1920, 1080))
    assert fitted.size == cropped and crop == box


# ------------------------------------------------------------------------------ the import


def test_an_import_checks_the_shots_keeps_the_stills_and_records_itself(
    project: hmv.Project, tmp_path: Path
) -> None:
    found = provided.import_zip(project, make_zip(tmp_path / "a.zip"))

    assert [s.id for s in found.shots.shots] == ["S001", "S002", "S003"]
    assert found.report.errors == [] and found.zip_sha256 and found.imported_at
    assert {w.rule for w in found.report.warnings} <= {"far-cut", "faces-long", "pace"}
    s002 = found.shots.shots[1]
    assert s002.faces and s002.framing == "medium" and s002.still_prompt == "Her face." and s002.cast == []
    assert s002.motion_prompt == PUSH
    kept = {f.shot: f for f in found.stills.shots}
    assert kept["S001"].key == kept["S003"].key  # the same still, one version
    still = project.path(kept["S002"].file)
    assert still.name.startswith("stills-")
    assert still.parent == project.current / "shots" / "S002" / "versions"
    with Image.open(still) as image:
        assert image.size == (1920, 1080)
    with Image.open(project.current / "shots" / "S001" / "still.png") as image:
        assert image.size == (64, 36)  # never scaled up
    made = json.loads(still.with_suffix(".json").read_text())
    assert made["stage"] == "stills" and made["model"] == "provided" and made["prompt"] == "Her face."
    assert made["inputs"]["still"]["name"] == "S002.png"
    assert made["inputs"]["zip"]["sha256"] == found.zip_sha256
    assert provided.imported(project) == found
    assert json.loads((project.current / "shots.json").read_text())["shots"][0]["id"] == "S001"
    assert (project.current / "uploads" / f"{found.zip_sha256[:12]}.zip").is_file()


def test_the_timing_rules_apply_and_the_planner_rules_do_not(project: hmv.Project, tmp_path: Path) -> None:
    rows = shots()
    rows[1]["start_ms"], rows[0]["end_ms"] = 9300, 9300  # inside the sung word "the" (9000 to 9600)
    rows[2]["faces"] = True  # 7 s: longer than the larger clip size allows
    rows[2]["motion_prompt"] = "She whispers the words."  # speech in a motion prompt
    found = provided.import_zip(project, make_zip(tmp_path / "a.zip", rows))
    assert ("S002", "cut-in-word") in {(p.where, p.rule) for p in found.report.errors}
    warnings = {(p.where, p.rule) for p in found.report.warnings}
    assert {("S003", "faces-long"), ("S003", "speech")} <= warnings
    planner_rules = {"unknown-cast", "same-framing", "faces-without-cast", "no-anchor", "model-limit"}
    assert not any(p.rule in planner_rules for p in found.report.warnings + found.report.errors)
    with pytest.raises(RunStateError, match="cut-in-word"):
        provided.ready(project)

    gap = shots()
    gap[1]["start_ms"] = 6500  # a gap after S001
    found = provided.import_zip(project, make_zip(tmp_path / "b.zip", gap))
    assert [p.rule for p in found.report.errors] == ["gap"]
    assert not found.report.errors[0].acceptable


def test_acceptable_errors_are_told_apart(project: hmv.Project, tmp_path: Path) -> None:
    rows = shots()
    rows[0]["end_ms"], rows[1]["start_ms"] = 1200, 1200  # S001 is 1.2 s: shorter than the shortest shot
    rows[0]["lines"], rows[1]["lines"], rows[2]["lines"] = [], ["L001"], ["L002"]
    rows[1]["end_ms"], rows[2]["start_ms"], rows[2]["end_ms"] = 7000, 7000, 13000
    rows.append(
        {"id": "S004", "start_ms": 13000, "end_ms": 20000, "still": "S001.png", "motion_prompt": FADE}
    )
    found = provided.import_zip(project, make_zip(tmp_path / "a.zip", rows))
    assert {p.rule for p in found.report.errors} == {"length", "cut-in-word"}
    assert [p.rule for p in found.report.errors if p.acceptable] == ["length"]


def test_a_later_zip_keeps_the_versions_and_the_clip_seeds(project: hmv.Project, tmp_path: Path) -> None:
    first = provided.import_zip(project, make_zip(tmp_path / "a.zip"))
    held = provided.shots_of(project)
    assert held is not None
    provided.write_shots(project, provided.redo_seeds(held, ["S002"]))
    assert (provided.shots_of(project) or held).shots[1].clip_seed == 1
    files = {"S001.png": picture(), "S002.png": picture((1920, 1080), (10, 10, 200))}
    second = provided.import_zip(project, make_zip(tmp_path / "b.zip", files=files))
    before = {f.shot: f.key for f in first.stills.shots}
    after = {f.shot: f.key for f in second.stills.shots}
    assert before["S001"] == after["S001"] and before["S002"] != after["S002"]
    assert len(list((project.current / "shots" / "S002" / "versions").glob("stills-*.png"))) == 2
    assert second.shots.shots[1].clip_seed == 1  # kept for the same shot id


def test_an_import_needs_the_approved_lyrics(tmp_path: Path) -> None:
    song = make_song(tmp_path / "song.wav", 5000)
    fresh = hmv.create_project(tmp_path / "p", "Early", song, settings={"stills": "provided"})
    with pytest.raises(InvalidInput, match="approve the lyrics"):
        provided.import_zip(fresh, make_zip(tmp_path / "a.zip"))
    with pytest.raises(RunStateError, match="no stills imported"):
        provided.ready(fresh)


def test_a_still_too_large_to_decode_safely_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A decompression bomb is refused with the reason, not a traceback."""
    monkeypatch.setattr(Image, "MAX_IMAGE_PIXELS", 10_000)  # S001 fits; S002 (1920x1080) is far over twice
    why = r"S002\.png does not decode as a picture \(DecompressionBombError\)"
    with pytest.raises(InvalidInput, match=why):
        provided.read_zip(make_zip(tmp_path / "bomb.zip"))
