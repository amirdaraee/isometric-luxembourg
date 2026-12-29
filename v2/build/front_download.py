"""Resumable private front download, including verified comparisons. See specs/away.md."""
from collections import defaultdict
import hashlib
from pathlib import Path
import shutil
import tempfile

from v2.build.archive import sha


def plan(view):
    """Last comparison wins. Read unchanged files in archive order."""
    base = view
    changed = {}
    while hasattr(base, "base"):
        for name in base.hashes:
            changed.setdefault(name, True)
        for name in getattr(base, "removed", ()):
            changed.setdefault(name, False)
        base = base.base
    changed["index.json"] = True
    batches = defaultdict(list)
    size = 0
    for name, (part, offset, length, digest) in base.files.items():
        if name in changed:
            continue
        batches[part].append((name, offset, length, digest))
        size += length
    replacements = sorted(n for n, keep in changed.items() if keep)
    size += sum(len(view.get(name)) for name in replacements)
    return base, batches, replacements, size


def target(root, name):
    if not name or name.startswith((".", "/")) or ".." in name.split("/") or "\\" in name:
        raise ValueError("Invalid archive path")
    path = root/name
    if path.resolve() != path:
        raise ValueError("Unexpected symlink in download")
    return path


def matches(path, digest):
    if not path.exists():
        return False
    with path.open("rb") as f:
        if sha(f) != digest:
            raise ValueError(f"Different file already present: {path.name}")
    return True


def write(path, data, digest):
    if hashlib.sha256(data).hexdigest() != digest:
        raise ValueError("Damaged archive file")
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        f.write(data)
    tmp = Path(f.name)
    if not matches(path, digest):
        tmp.replace(path)
    else:
        tmp.unlink()
    matches(path, digest)


def download(view, dest, receipt, estimate=False):
    base, batches, replacements, size = plan(view)
    count = sum(map(len, batches.values())) + len(replacements)
    print(f"{count:,} files, {size:,} bytes in private front", flush=True)
    if estimate:
        return size
    root = Path(dest).resolve()
    marker = root/".front-source"
    if root.exists():
        if not marker.is_file() or marker.read_text() != receipt:
            raise FileExistsError("Use a new folder or the same private front receipt")
    else:
        root.mkdir(parents=True)
        marker.write_text(receipt)
    saved = sum(p.stat().st_size for p in root.rglob("*") if p.is_file())
    if shutil.disk_usage(root).free < size - saved + (6 << 30):
        raise ValueError("Insufficient space for the private city front")
    for part, entries in sorted(batches.items()):
        required = [(n, offset, length, h) for n, offset, length, h in entries
                    if not matches(target(root, n), h)]
        if not required:
            continue
        with tempfile.TemporaryFile(dir=root) as f:
            base.s.download_fileobj(base.bucket, f"{base.prefix}/{part:06d}.tar", f)
            for name, offset, length, digest in required:
                f.seek(offset)
                write(target(root, name), f.read(length), digest)
        print(f"Verified part {part+1} of {len(batches)}", flush=True)
    for name in sorted(replacements, key=lambda n: n == "index.json"):
        data = view.get(name)
        digest = hashlib.sha256(data).hexdigest()
        path = target(root, name)
        if not matches(path, digest):
            write(path, data, digest)
    print("Verified private front including comparison layers", flush=True)
    return size
