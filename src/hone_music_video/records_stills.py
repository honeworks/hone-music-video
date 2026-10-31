"""The records of a project whose stills are provided (change 0036): the zip's metadata as the external
planner writes it, the import as the project keeps it (`current/provided.json`), and the brief stage's
record."""

from __future__ import annotations

from pydantic import BaseModel, Field

from hone_music_video.records import STRICT, Ms, Report, ShotFiles, Shots, Version

SHOT_ID = r"^[A-Za-z0-9][A-Za-z0-9-]*$"  # a shot id names a folder (D-026); `check_shots` wants S001...


class ProvidedShot(BaseModel):
    """One shot of `metadata.json` (0036 §4): when, its still, and the motion prompt for the video model;
    the lines it covers, what the still shows and whether a face must be recognised are optional."""

    model_config = STRICT
    id: str = Field(pattern=SHOT_ID)
    start_ms: Ms
    end_ms: Ms
    still: str  # a file in the zip, beside the metadata
    motion_prompt: str
    lines: list[str] = []  # the line ids sung over it; checked when given
    beat: str = ""  # what the still shows: kept as the shot's prompt for the records and the view
    faces: bool = False  # a face must be recognised: the clip gets the larger size (design §11.1)


class Metadata(BaseModel):
    """`metadata.json`: every shot of the video, in time order."""

    model_config = STRICT
    format_version: Version = "1"
    shots: list[ProvidedShot]


class Provided(BaseModel):
    """`current/provided.json`: the last import (0036 §5): when, the zip, the shots as §4.3 reads them,
    each shot's still kept as its start frame, and the check's findings. Empty until a zip is imported
    (the gate's output before the owner's import replaces it)."""

    model_config = STRICT
    format_version: Version = "1"
    imported_at: str = ""
    zip_sha256: str = ""
    zip_name: str = ""
    shots: Shots = Shots(shots=[])
    stills: ShotFiles = ShotFiles(shots=[])
    report: Report = Report()

    @property
    def blocking(self) -> list[str]:
        """The errors the owner cannot accept (`"<where> <rule>"`)."""
        return [f"{p.where} {p.rule}" for p in self.report.errors if not p.acceptable]


class Brief(BaseModel):
    """Stage 5 of a provided project (`brief`): the brief written for the external planner (0036 §3)."""

    model_config = STRICT
    format_version: Version = "1"
    folder: str  # relative to the project folder: `current/brief`
    files: list[str]
    sha256: str  # of brief.md as written
    duration_ms: Ms
    lines: int
