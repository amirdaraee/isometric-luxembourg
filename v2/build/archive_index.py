"""Private archive random-access index, specs/away.md."""

import gzip
import hashlib
import json
from pathlib import Path
import tarfile

from v2.build.archive import batches


def write_index(root: Path, target: Path, limit=256 << 20):
    """Match archive.upload's sorted groups and PAX extension headers."""
    count = 0
    with gzip.open(target, "wt", compresslevel=2) as output:
        for i, batch in enumerate(batches(root, limit)):
            offset = 0
            for path in batch:
                name = path.relative_to(root).as_posix()
                info = tarfile.TarInfo(name)
                info.size = path.stat().st_size
                offset += len(info.tobuf(format=tarfile.PAX_FORMAT))
                with path.open("rb") as f:
                    digest = hashlib.file_digest(f, "sha256").hexdigest()
                print(json.dumps([name, i, offset, info.size, digest], ensure_ascii=False), file=output)
                offset += ((info.size + 511) // 512) * 512
                count += 1
    return count
