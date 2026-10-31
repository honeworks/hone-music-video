"""The import of provided stills as the command line and the dashboard call it (0036 §5): refused while
the run is running, else `provided.import_zip`; the gate is then approved by the owner, or passes on its
own in an unattended project once `resume` reaches it."""

from __future__ import annotations

from pathlib import Path

from hone_music_video import provided, runs
from hone_music_video.errors import InvalidInput, RunStateError
from hone_music_video.project import Project
from hone_music_video.records_stills import Provided


def import_stills(project: Project, zip_path: str | Path, *, name: str | None = None) -> Provided:
    """Import a zip of stills with their metadata (0036 §4) into a project whose stills are provided:
    the shots checked, the stills kept as start frames, the import recorded. Refused while the run is
    running (a clip may be reading the stills) and in a project that plans its own stills."""
    if project.settings.stills != "provided":
        raise InvalidInput(
            f"{project.id} plans and draws its own stills (`stills: planned`); change a scene in the Scenes "
            "view instead, or make a project with stills provided"
        )
    if runs.status(project).status == "running":
        raise RunStateError(f"{project.id} is running; import the stills once it stops")
    path = Path(zip_path)
    if not path.is_file():
        raise InvalidInput(f"{path} is not a file; give the zip of stills and metadata")
    return provided.import_zip(project, path, name=name)
