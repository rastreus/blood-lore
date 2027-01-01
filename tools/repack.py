"""Wrap the verified, flat Lore release for Blood's ffi.archives."""
import gzip
import sys
import tarfile
from pathlib import Path

source, destination = map(Path, sys.argv[1:])
# Keep release bytes intact, normalizing host metadata and timestamps. Python 3.15 changed gzip's default level, and
# the digest pinned in lore/package.blood needs level 9.
with destination.open("wb") as raw, gzip.GzipFile(filename="", mode="wb", compresslevel=9, fileobj=raw, mtime=0) as gz:
    with tarfile.open(mode="w", fileobj=gz, format=tarfile.USTAR_FORMAT) as archive:
        for name in ("lib/liblore.dylib", "include/lore.h", "LICENSE.txt", "THIRD-PARTY-NOTICES.txt"):
            path = source / Path(name).name
            info = tarfile.TarInfo(name)
            info.mode = 0o755 if name.endswith(".dylib") else 0o644
            info.size = path.stat().st_size
            with path.open("rb") as data:
                archive.addfile(info, data)
