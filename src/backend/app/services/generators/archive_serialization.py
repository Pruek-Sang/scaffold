"""Write newly generated archive members using their frozen source time."""
from __future__ import annotations

from copy import copy
from zipfile import ZipFile, ZipInfo

from app.services.generators.artifact_render import current_artifact_render


def write_archive_member(archive: ZipFile, member: str | ZipInfo, data: bytes | str) -> None:
    render = current_artifact_render.get()
    if render is not None:
        stamp = render.source_time
        timestamp = (stamp.year, stamp.month, stamp.day, stamp.hour, stamp.minute, stamp.second)
        if isinstance(member, str):
            member = ZipInfo(member, timestamp)
            member.compress_type = archive.compression
        else:
            member = copy(member)
            member.date_time = timestamp
    archive.writestr(member, data)
