"""The zip of provided stills read (change 0036 §5): entry by entry, never extracted whole; its one
`metadata.json` read strictly and every still it names checked; refused whole with the reason."""

from __future__ import annotations

import io
import zipfile
from pathlib import Path, PurePosixPath

from PIL import Image, UnidentifiedImageError
from pydantic import ValidationError

from hone_music_video.errors import InvalidInput
from hone_music_video.records_stills import Metadata
from hone_music_video.settings import problems_of

MAX_SHOTS = 255
MAX_STILL_BYTES = 25 * 1024 * 1024
MAX_METADATA_BYTES = 16 * 1024 * 1024
MAX_ZIP_BYTES = 2 * 1024**3  # uncompressed, every entry together
STILL_TYPES = (".png", ".jpg", ".jpeg", ".webp")
METADATA = "metadata.json"
IGNORED = ("__MACOSX/",)  # what a zip made on a Mac carries beside the files
IGNORED_NAMES = (".DS_Store", "Thumbs.db")
Files = dict[str, zipfile.ZipInfo]


def _ignored(name: str) -> bool:
    return name.startswith(IGNORED) or PurePosixPath(name).name in IGNORED_NAMES


def _safe(name: str) -> PurePosixPath:
    if name.startswith("/") or "\\" in name or "\0" in name or ".." in name.split("/"):
        raise InvalidInput(
            f"the zip has {name!r}: a path outside its folder; pack the stills beside {METADATA}"
        )
    return PurePosixPath(name)


def decode(data: bytes, name: str) -> Image.Image:
    try:
        image = Image.open(io.BytesIO(data))
        image.load()
    except (UnidentifiedImageError, Image.DecompressionBombError, OSError, ValueError, SyntaxError) as error:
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
        decode(zf.read(info), name).close()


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
