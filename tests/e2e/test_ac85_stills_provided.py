"""AC-85 to AC-88 (change 0036): a project whose stills are provided. The lyrics stages run as they do;
the brief is written after the lyrics are approved and the run waits at `review_stills`; no planner and no
image model is called; a zip of stills with its metadata is imported and checked; the gate takes the import;
the clips, the finish and the video follow; a later zip followed by a remake makes again only the shots
whose still or motion prompt changed; unattended, a clean import approves the gate and an import with
errors leaves it waiting."""

from __future__ import annotations

import itertools
import json
import shutil
import threading
import zipfile
from pathlib import Path
from typing import Any

import pytest

import hone_music_video as hmv
from hone_music_video import provided, runs
from hone_music_video.testing import Call, FakeModels, make_song
from tests.conftest import LYRICS
from tests.unit.test_provided import picture

pytestmark = pytest.mark.e2e
FFMPEG = pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="needs ffmpeg")
MOTION = "Static camera. The curtain moves; she stays still."


@pytest.fixture
def project(tmp_path: Path) -> hmv.Project:
    song = make_song(tmp_path / "song.wav", 20_000)
    material = hmv.Material(lyrics=LYRICS, story="A queen waits.", feeling="longing")
    return hmv.create_project(tmp_path / "projects", "Provided", song, material, {"stills": "provided"})


def to_stills(project: hmv.Project, models: FakeModels) -> hmv.RunState:
    state = hmv.start(project, models)
    assert state.waiting == "review_lyrics"
    hmv.approve(project)
    state = hmv.resume(project, models)
    assert state.waiting == "review_stills", state
    return state


def approved_timeline(project: hmv.Project) -> hmv.Timeline:
    found = runs.stage_outputs(project, "review_lyrics")["review_lyrics"]
    assert found is not None
    return found


def tiled(timeline: hmv.Timeline, n: int = 3) -> list[dict[str, Any]]:
    """Shots that tile the song: cut at the first `n - 1` line starts, then any span longer than the
    longest shot split at the word boundary nearest its middle; S002 is a face shot."""
    edges = sorted(
        {
            0,
            timeline.duration_ms,
            *(t for ln in timeline.lines for w in ln.words for t in (w.start_ms, w.end_ms)),
        }
    )
    starts = [
        ln.start_ms for ln in timeline.lines[: n - 1] if 2000 <= ln.start_ms <= timeline.duration_ms - 2000
    ]
    cuts = sorted({0, *starts, timeline.duration_ms})
    while True:
        long = next(((a, b) for a, b in itertools.pairwise(cuts) if b - a > 8000), None)
        if long is None:
            break
        middle = (long[0] + long[1]) // 2
        cuts.append(
            min((e for e in edges if long[0] + 2000 <= e <= long[1] - 2000), key=lambda e: abs(e - middle))
        )
        cuts.sort()
    return [
        {"id": f"S{k:03d}", "start_ms": cuts[k - 1], "end_ms": cuts[k], "still": f"S{k:03d}.png",
         "motion_prompt": MOTION, "faces": k == 2}
        for k in range(1, len(cuts))
    ]  # fmt: skip


def make_zip(
    path: Path, rows: list[dict[str, Any]], colours: dict[str, tuple[int, int, int]] | None = None
) -> Path:
    with zipfile.ZipFile(path, "w") as zf:
        zf.writestr("metadata.json", json.dumps({"format_version": "1", "shots": rows}))
        for row in rows:
            zf.writestr(row["still"], picture((640, 360), (colours or {}).get(row["id"], (90, 60, 30))))
    return path


def clip_calls(models: FakeModels) -> list[Call]:
    return [c for c in models.calls_of("generate") if c.out is not None and c.out.suffix == ".mp4"]


def shots_of(calls: list[Call]) -> set[str]:
    return {c.out.parent.parent.name for c in calls if c.out}


def test_ac85_the_brief_is_written_and_the_run_waits_for_the_stills(project: hmv.Project) -> None:
    models = FakeModels()
    state = to_stills(project, models)

    assert [s.name for s in state.stages] == list(hmv.PROVIDED_STAGES)
    assert [s.gate for s in state.stages if s.gate] == ["review_lyrics", "review_stills"]
    assert {c.schema for c in models.calls_of("plan")} <= {"LyricsEdit"}  # the lyrics editor only
    assert not models.calls_of("generate")  # no image model
    folder = hmv.brief(project)
    text = (folder / "brief.md").read_text(encoding="utf-8")
    timeline = approved_timeline(project)
    for line in timeline.lines:
        assert line.id in text and str(line.start_ms) in text
        assert all(str(w.start_ms) in text for w in line.words)
    assert "A queen waits." in text and "longing" in text and "metadata.json" in text
    assert "One action and one camera move per shot" in text  # the limits of the video, word for word
    assert json.loads((folder / "transcript.json").read_text()) == timeline.model_dump(mode="json")
    with pytest.raises(hmv.RunStateError, match="no stills imported"):
        hmv.approve(project)


def test_ac86_a_zip_is_checked_and_a_broken_one_keeps_the_gate_waiting(
    project: hmv.Project, tmp_path: Path
) -> None:
    models = FakeModels()
    to_stills(project, models)
    timeline = approved_timeline(project)
    rows = tiled(timeline)
    rows[1]["start_ms"] += 50  # a gap after S001
    found = hmv.import_stills(project, make_zip(tmp_path / "gap.zip", rows))
    assert "gap" in {p.rule for p in found.report.errors}
    assert provided.imported(project) == found
    with pytest.raises(hmv.RunStateError, match="gap"):
        hmv.approve(project)
    rows = tiled(timeline)
    with zipfile.ZipFile(tmp_path / "missing.zip", "w") as zf:  # S002 names a still the zip lacks
        zf.writestr("metadata.json", json.dumps({"format_version": "1", "shots": rows}))
        zf.writestr("S001.png", picture((640, 360)))
    with pytest.raises(hmv.InvalidInput, match=r"S002\.png"):
        hmv.import_stills(project, tmp_path / "missing.zip")
    assert provided.imported(project) == found  # a refused zip changes nothing
    good = hmv.import_stills(project, make_zip(tmp_path / "good.zip", tiled(timeline)))
    assert good.report.errors == [] and len(good.stills.shots) == len(rows)
    assert hmv.approve(project) == "review_stills"
    kept = runs.stage_outputs(project, "review_stills")["review_stills"]
    assert kept is not None and kept.zip_sha256 == good.zip_sha256


@FFMPEG
def test_ac87_the_clips_follow_and_a_later_zip_remakes_only_what_changed(
    project: hmv.Project, tmp_path: Path
) -> None:
    models = FakeModels()
    to_stills(project, models)
    rows = tiled(approved_timeline(project))
    hmv.import_stills(project, make_zip(tmp_path / "a.zip", rows))
    hmv.approve(project)
    state = hmv.resume(project, models)
    assert state.status == "completed" and project.path("current/video.mp4").is_file()
    made = clip_calls(models)
    assert len(made) == 2 * len(rows)  # a clip and a finished clip per shot
    sizes = {c.out.parent.parent.name: c.inputs.get("size") for c in made if c.out and "image" in c.inputs}
    assert sizes["S002"] != sizes["S001"]  # faces: the larger size (guarantee 9)
    assert (project.current / "shots" / "S001" / "clip.mp4").is_file()

    before = len(clip_calls(models))
    rows[2]["motion_prompt"] = "Slow push-in. The light fades; she stays still."
    # S002's still changes, S003's motion prompt, S001 stays as it was
    hmv.import_stills(project, make_zip(tmp_path / "b.zip", rows, {"S002": (10, 10, 200)}))
    state = hmv.remake(project, models)
    assert state.status == "completed"
    assert shots_of(clip_calls(models)[before:]) == {"S002", "S003"}
    assert len(list((project.current / "shots" / "S002" / "versions").glob("stills-*.png"))) == 2
    hmv.redo_clips(project, ["S001"])
    before = len(clip_calls(models))
    hmv.remake(project, models)
    assert shots_of(clip_calls(models)[before:]) == {"S001"}
    hmv.set_motion(project, "S002", "Static camera. Her eyes close; the room stays still.")
    before = len(clip_calls(models))
    hmv.remake(project, models)
    assert shots_of(clip_calls(models)[before:]) == {"S002"}


def test_ac88_unattended_a_clean_import_passes_the_gate(project: hmv.Project, tmp_path: Path) -> None:
    hmv.set_approve_mode(project, "auto")
    models = FakeModels()
    state = hmv.start(project, models)
    assert state.waiting == "review_stills"  # the lyrics passed on their own; the stills cannot yet
    events = [json.loads(line) for line in project.events_file.read_text().splitlines()]
    assert any(e["event"] == "auto_stopped" and e["gate"] == "review_stills" for e in events)
    timeline = approved_timeline(project)
    rows = tiled(timeline)
    rows[1]["start_ms"] += 50
    hmv.import_stills(project, make_zip(tmp_path / "gap.zip", rows))
    state = hmv.resume(project, models)
    assert state.waiting == "review_stills"  # an import with errors leaves it waiting
    hmv.import_stills(project, make_zip(tmp_path / "good.zip", tiled(timeline)))
    state = hmv.resume(project, models)
    assert state.waiting is None
    assert any(s.name == "clips" and s.status != "not_started" for s in state.stages)


def test_ac88_a_zip_is_refused_while_the_run_is_running(project: hmv.Project, tmp_path: Path) -> None:
    """While another thread's run is inside a stage, an import is refused (a clip may read the stills)."""
    inside, release = threading.Event(), threading.Event()

    def hold(call: Call) -> None:
        if call.kind == "transcribe":
            inside.set()
            release.wait(10)

    worker = threading.Thread(target=hmv.start, args=(project, FakeModels(on_call=hold)))
    worker.start()
    try:
        assert inside.wait(10)
        with pytest.raises(hmv.RunStateError, match="is running; import the stills once it stops"):
            hmv.import_stills(project, make_zip(tmp_path / "x.zip", [], {}))
    finally:
        release.set()
        worker.join(10)
    assert provided.imported(project) is None
