"""A provided project from the dashboard (0036 §7, guarantee 89): the New video form's switch makes one,
the gate card offers the brief as a zip, the zip of stills is uploaded as the request's body and imported,
the records the Stills view reads carry the import and its findings, an unattended project goes on to the
clips once a clean zip is in, and a project that plans its own stills refuses an upload."""

from __future__ import annotations

import http.client
import io
import json
import threading
import urllib.error
import urllib.request
import zipfile
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import pytest

import hone_music_video as hmv
from hone_music_video.testing import FakeModels, make_song
from tests.e2e.test_ac85_stills_provided import make_zip, tiled
from tests.integration.test_dashboard import base, call, upload, wait_for

pytestmark = pytest.mark.usefixtures("base")
__all__ = ["base"]  # the fixture, imported from the dashboard test


def post_zip(base: str, project_id: str, path: Path) -> tuple[int, Any]:
    request = urllib.request.Request(  # noqa: S310 - our own server on 127.0.0.1
        f"{base}/api/projects/{project_id}/stills?name={path.name}",
        data=path.read_bytes(),
        method="POST",
        headers={"Content-Type": "application/zip"},
    )
    try:
        with urllib.request.urlopen(request, timeout=20) as response:  # noqa: S310
            return response.status, json.loads(response.read())
    except urllib.error.HTTPError as error:
        return error.code, json.loads(error.read() or b"{}")


def new_provided(base: str, tmp_path: Path, name: str = "Provided", **more: Any) -> str:
    song = make_song(tmp_path / "in" / f"{name}.wav", 20_000)
    body = {
        "name": name,
        "lyrics": "one two three four five six seven eight",
        "story": "a hero rides",
        "settings": {"stills": "provided"},
        "song": upload(song),
    } | more
    status, made, _ = call(base, "/api/projects", body)
    assert status == 200 and made["stills"] == "provided", made
    return made["id"]


def timeline_of(base: str, project_id: str) -> hmv.Timeline:
    records = call(base, f"/api/projects/{project_id}/records")[1]
    return hmv.Timeline.model_validate(records["timeline"])


def test_a_provided_video_from_the_dashboard(base: str, tmp_path: Path) -> None:
    project_id = new_provided(base, tmp_path)
    wait_for(base, project_id, "review_lyrics")
    assert call(base, f"/api/projects/{project_id}/brief")[0] == 400  # not before the lyrics are approved
    assert call(base, f"/api/projects/{project_id}/approve", {"gate": "review_lyrics"})[1] == {
        "approved": "review_lyrics"
    }
    found = wait_for(base, project_id, "review_stills")
    assert [s["name"] for s in found["run"]["stages"]] == list(hmv.PROVIDED_STAGES)

    status, body, headers = call(base, f"/api/projects/{project_id}/brief")
    assert status == 200 and headers["Content-Type"] == "application/zip"
    with zipfile.ZipFile(io.BytesIO(body)) as zf:
        assert sorted(zf.namelist()) == ["brief/brief.md", "brief/transcript.json"]
        assert b"metadata.json" in zf.read("brief/brief.md")
    records = call(base, f"/api/projects/{project_id}/records")[1]
    assert records["stills"] == "provided" and records["provided"] is None
    assert records["brief"] == f"/api/projects/{project_id}/brief"
    refused = call(base, f"/api/projects/{project_id}/approve", {"gate": "review_stills"})
    assert refused[0] == 409 and "no stills imported" in refused[1]["error"]

    timeline = timeline_of(base, project_id)
    rows = tiled(timeline)
    rows[1]["start_ms"] += 50
    status, imported = post_zip(base, project_id, make_zip(tmp_path / "gap.zip", rows))
    assert status == 200 and "gap" in {p["rule"] for p in imported["report"]["errors"]}
    assert imported["resumes"] is False
    records = call(base, f"/api/projects/{project_id}/records")[1]
    assert records["stills_check"]["errors"] and records["shots"]["shots"][0]["id"] == "S001"
    assert records["shot_files"]["S001"]["stills"].startswith(f"/files/{project_id}/current/shots/S001/")
    still = call(base, records["shot_files"]["S001"]["stills"])
    assert still[0] == 200 and still[1].startswith(b"\x89PNG")
    bad = tmp_path / "bad.zip"
    bad.write_bytes(b"not a zip")
    status, error = post_zip(base, project_id, bad)
    assert status == 400 and "not a zip" in error["error"]

    status, imported = post_zip(base, project_id, make_zip(tmp_path / "good.zip", tiled(timeline)))
    assert status == 200 and imported["report"]["errors"] == []
    assert call(base, f"/api/projects/{project_id}/approve", {"gate": "review_stills"})[1] == {
        "approved": "review_stills"
    }
    found = wait_for(base, project_id, "completed")
    assert [s["status"] for s in found["run"]["stages"]] == ["done"] * len(hmv.PROVIDED_STAGES)
    assert found["thumbnail"].startswith(f"/files/{project_id}/current/shots/")
    spent = call(base, f"/api/projects/{project_id}/costs")[1]
    assert [s["stage"] for s in spent["stages"]] == list(hmv.PROVIDED_STAGES)
    # another zip after the video: the upload is taken and Remake makes only what changed
    rows = tiled(timeline)
    rows[0]["motion_prompt"] = "Slow push-in. The dust settles; she stays still."
    status, imported = post_zip(base, project_id, make_zip(tmp_path / "again.zip", rows))
    assert status == 200 and imported["report"]["errors"] == []
    assert call(base, f"/api/projects/{project_id}/remake", {})[1] == {"remake": project_id}
    assert wait_for(base, project_id, "completed")["status"] == "completed"


def test_an_unattended_provided_video_goes_on_once_a_clean_zip_is_in(base: str, tmp_path: Path) -> None:
    project_id = new_provided(base, tmp_path, "Alone", approve="auto")
    found = wait_for(base, project_id, "review_stills")
    assert found["approve"] == "auto"
    timeline = timeline_of(base, project_id)
    status, imported = post_zip(base, project_id, make_zip(tmp_path / "good.zip", tiled(timeline)))
    assert status == 200 and imported["resumes"] is True
    assert wait_for(base, project_id, "completed")["status"] == "completed"


def test_a_planned_project_refuses_a_zip_and_prepare_is_refused_with_provided(
    base: str, tmp_path: Path
) -> None:
    song = make_song(tmp_path / "in" / "planned.wav", 5000)
    status, made, _ = call(base, "/api/projects", {"name": "Planned", "song": upload(song)})
    assert status == 200 and made["stills"] == "planned"
    wait_for(base, made["id"], "review_lyrics")
    zip_path = tmp_path / "x.zip"
    with zipfile.ZipFile(zip_path, "w") as zf:
        zf.writestr("metadata.json", "{}")
    status, error = post_zip(base, made["id"], zip_path)
    assert status == 400 and "plans and draws its own stills" in error["error"]
    body = {"name": "Both", "song": upload(song), "settings": {"stills": "provided"}, "prepare": True}
    status, error, _ = call(base, "/api/projects", body)
    assert status == 400 and "nothing to prepare" in error["error"]


def test_a_zip_is_refused_while_the_run_is_running(tmp_path: Path) -> None:
    """AC-88 through the dashboard: an upload is refused while the project's run holds the runner."""
    gate = threading.Event()
    models = FakeModels(on_call=lambda _call: gate.wait(10))  # the run holds the runner
    dashboard = hmv.Dashboard(tmp_path / "projects", models, port=0).start()
    base = dashboard.url.rstrip("/")
    try:
        project_id = new_provided(base, tmp_path)
        zip_path = tmp_path / "x.zip"
        with zipfile.ZipFile(zip_path, "w") as zf:
            zf.writestr("metadata.json", "{}")
        status, error = post_zip(base, project_id, zip_path)
        assert status == 409 and "is running" in error["error"]
    finally:
        gate.set()
        dashboard.close()


@pytest.mark.parametrize("length", ["abc", "-5", "0"])
def test_an_upload_without_a_usable_length_is_refused(base: str, tmp_path: Path, length: str) -> None:
    project_id = new_provided(base, tmp_path)
    host, port = urlsplit(base).hostname, urlsplit(base).port
    connection = http.client.HTTPConnection(host or "127.0.0.1", port, timeout=20)
    try:
        connection.putrequest("POST", f"/api/projects/{project_id}/stills")
        connection.putheader("Content-Length", length)
        connection.endheaders()
        response = connection.getresponse()
        assert response.status == 400 and "Content-Length" in json.loads(response.read())["error"]
    finally:
        connection.close()
