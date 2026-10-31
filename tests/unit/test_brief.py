"""The brief (0036 §3): what an external planner gets after the lyrics are approved: every line and word
with its times, the rules, the limits of the video word for word, the still requirements and the format
of the zip with an example; written again from the kept timeline."""

from __future__ import annotations

import io
import json
import re
import zipfile
from pathlib import Path

import pytest

import hone_music_video as hmv
from hone_music_video import provided, stills_brief
from hone_music_video.records import Instrumental
from hone_music_video.stages_plan import system_prompt
from hone_music_video.testing import make_song
from tests.unit.test_provided import timeline


@pytest.fixture
def project(tmp_path: Path) -> hmv.Project:
    return hmv.create_project(
        tmp_path / "projects",
        "Rostam",
        make_song(tmp_path / "song.wav", 20_000),
        hmv.Material(story="A hero is betrayed by his brother.", feeling="dread, then grief"),
        settings={"stills": "provided", "pace": "calm", "mood": "tragic"},
    )


def test_the_brief_holds_the_transcript_the_rules_the_limits_and_the_format(project: hmv.Project) -> None:
    record = stills_brief.write_brief(project, timeline())
    folder = project.current / "brief"
    assert record.folder == "current/brief" and sorted(record.files) == ["brief.md", "transcript.json"]
    text = (folder / "brief.md").read_text(encoding="utf-8")
    assert "Rostam" in text and "0:20.000" in text and "20000" in text
    assert "A hero is betrayed by his brother." in text and "dread, then grief" in text and "tragic" in text
    assert "L001" in text and "she waits here" in text and "1000" in text and "3000" in text  # the line
    assert re.search(r"she\s+1000\s+1400", text) or '[1000, 1400, "she"]' in text  # its words with times
    assert "2000" in text and "8000" in text  # the shot limits
    assert "6500" in text  # the calm pace's preferred length
    limits = system_prompt("limits").split("## Limits of the video", 1)[1].strip()
    assert limits in text  # word for word
    assert "16:9" in text and "1920x1080" in text and "centre" in text.lower()
    assert "metadata.json" in text
    assert '"motion_prompt"' in text and '"still"' in text and '"faces"' in text
    example = re.search(r"```json\n(.*?)\n```", text, re.DOTALL)
    assert example is not None
    provided.Metadata.model_validate_json(example.group(1))  # the example is a valid answer
    assert json.loads((folder / "transcript.json").read_text())["duration_ms"] == 20_000


def test_the_brief_is_written_again_from_the_kept_timeline_and_zipped(project: hmv.Project) -> None:
    with pytest.raises(hmv.InvalidInput, match="approve the lyrics"):
        stills_brief.brief(project)
    provided.keep_timeline(project, timeline())
    folder = stills_brief.brief(project)
    assert folder == project.current / "brief" and (folder / "brief.md").is_file()
    (folder / "brief.md").unlink()
    assert (stills_brief.brief(project) / "brief.md").is_file()  # written again when missing
    with zipfile.ZipFile(io.BytesIO(stills_brief.brief_zip(project))) as zf:
        assert sorted(zf.namelist()) == ["brief/brief.md", "brief/transcript.json"]


def test_a_song_without_lyrics_has_a_brief_too(tmp_path: Path) -> None:
    song = make_song(tmp_path / "song.wav", 8000)
    project = hmv.create_project(tmp_path / "p", "Quiet", song, settings={"stills": "provided"})
    spans = [Instrumental(start_ms=0, end_ms=8000, kind="intro", notes="")]
    empty = hmv.Timeline(duration_ms=8000, language=None, sections=[], lines=[], instrumental=spans)
    record = stills_brief.write_brief(project, empty)
    text = (project.path(record.folder) / "brief.md").read_text()
    assert "no sung lines" in text.lower() and "0:08.000" in text
