"""Running stages on another machine (spec: v2/docs/specs/away.md).

    python -m v2.build.away pack <area> <file.json> <stage> ...    here: write the job (what to run, what to send)
    python -m v2.build.away run <file.json>                        there: run it
    python -m v2.build.away take <file.json> <folder>              here: check what came back and file it

A stage's key is worked out here, where every raw input is, and its results are filed here under that key. The other
machine only runs the stage's function: it refuses when its code or its inputs are not the ones the job names, so what
comes back is what this machine would have made, and the build then finds the stage up to date.
"""
from __future__ import annotations

import datetime
import hashlib
import json
import shutil
import sys
import time
from pathlib import Path

from v2.build.graph import Ctx, module_source_hash
from v2.config import REPO, data_root, v2_data


def digest(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while part := f.read(1 << 22):
            h.update(part)
    return h.hexdigest()


def modules(stage):
    return (stage.fn.__module__,) + tuple(stage.code)


def under(path: Path):
    """A raw input's place that means the same on both machines: ("repo" or "data", the path below it)."""
    p = Path(path).resolve()
    for name, root in (("repo", REPO), ("data", data_root())):
        if p.is_relative_to(root.resolve()):
            return [name, str(p.relative_to(root.resolve()))]
    raise ValueError(f"a raw input outside the repository and the data folder: {p.name}")


def place(where) -> Path:
    return {"repo": REPO, "data": data_root()}[where[0]] / where[1]


def pack(g, area, names):
    """The job: the stages in order, and the folders of finished stages they need sent."""
    order = [n for n in g.order(names) if n in names]
    stages, send = [], []
    for n in order:
        s = g.stages[n]
        key, spec = g.key(n, area)
        deps = {}
        for d in s.deps:
            f = g.folder(d, area)
            deps[d] = str(f.relative_to(v2_data()))
            if d not in order:
                if g.status(d, area) != "ok":
                    raise SystemExit(f"{n} needs {d}, which is not built here")
                send.append(deps[d])
        raw = [getattr(p, "path", p) for p in (s.raw(area) if s.raw else [])]
        stages.append({"stage": n, "key": key, "folder": str(g.folder(n, area).relative_to(v2_data())), "params": spec["params"],
                       "code": spec["code"], "deps": deps, "raw": [{"at": under(p), "sha256": digest(Path(p))} for p in raw]})
    return {"area": area, "stages": stages, "send": sorted(set(send))}


def files_of(folder: Path):
    return {str(p.relative_to(folder)): digest(p) for p in sorted(folder.rglob("*")) if p.is_file()}


def run(g, job, workers=2, seen=None):
    """Run the job's stages. A stage done before is not run again. Each leaves away.json beside its files."""
    seen = {} if seen is None else seen
    for j in job["stages"]:
        s, out = g.stages[j["stage"]], v2_data() / j["folder"]
        if (out / "away.json").exists():
            print(f"  = {j['stage']} done before", flush=True)
            continue
        if module_source_hash(modules(s)) != j["code"]:
            raise SystemExit(f"{j['stage']}: the code here is not the job's")
        for r in j["raw"]:
            p = place(r["at"])
            if seen.setdefault(str(p), digest(p) if p.exists() else None) != r["sha256"]:
                raise SystemExit(f"{j['stage']}: {r['at'][1]} is missing or not the job's")
        for d, f in j["deps"].items():
            if not (v2_data() / f).is_dir():
                raise SystemExit(f"{j['stage']}: the output of {d} is not here")
        tmp = out.with_name(out.name + ".part")
        shutil.rmtree(tmp, ignore_errors=True)
        tmp.mkdir(parents=True)
        print(f"  > {j['stage']}", flush=True)
        t0 = time.time()
        summary = s.fn(Ctx(area=job["area"], out=tmp, params=j["params"], workers=workers,
                           deps={d: v2_data() / f for d, f in j["deps"].items()})) or {}
        if s.kind == "check" and not summary.get("passed", False):
            raise SystemExit(f"{j['stage']}: the check failed: " + "; ".join(summary.get("lines", [])))
        done = {"stage": j["stage"], "key": j["key"], "seconds": round(time.time() - t0, 1), "summary": summary, "files": files_of(tmp)}
        (tmp / "away.json").write_text(json.dumps(done, default=str))
        shutil.rmtree(out, ignore_errors=True)
        tmp.rename(out)
        print(f"    ok in {done['seconds']}s, {len(done['files'])} files", flush=True)


def take(g, job, folder: Path):
    """File what came back (folder: a copy of the other machine's v2 data folder) under this machine's keys."""
    for j in job["stages"]:
        n, src = j["stage"], Path(folder) / j["folder"]
        key, spec = g.key(n, job["area"])
        done = json.loads((src / "away.json").read_text())
        if not key == j["key"] == done["key"]:
            raise SystemExit(f"{n}: the code or the inputs here have changed since the job was packed")
        had = files_of(src)
        had.pop("away.json")
        if had != done["files"]:
            bad = sorted(k for k in set(had) | set(done["files"]) if had.get(k) != done["files"].get(k))
            raise SystemExit(f"{n}: {len(bad)} files did not come back whole, the first: {bad[0]}")
        dest = g.folder(n, job["area"])
        tmp = dest.with_name(dest.name + ".tmp-away")
        shutil.rmtree(tmp, ignore_errors=True)
        shutil.copytree(src, tmp, ignore=shutil.ignore_patterns("away.json"))
        (tmp / "manifest.json").write_text(json.dumps({
            "stage": n, "area": job["area"], "scope": spec["scope"], "kind": g.stages[n].kind, "key": key, "status": "ok",
            "code_hash": spec["code"], "params": spec["params"],
            "deps": {d: {"key": v, "folder": str(g.folder(d, job["area"]))} for d, v in spec["deps"].items()}, "raw": spec["raw"],
            "seconds": done["seconds"], "finished": datetime.datetime.now().isoformat(timespec="seconds"), "away": True,
            "files": sorted(had), "bytes": sum((tmp / f).stat().st_size for f in had), "summary": done["summary"], "error": None},
            indent=1, default=str))
        if dest.exists():
            shutil.rmtree(dest)
        tmp.rename(dest)
        g._point(dest, key, "ok")
        print(f"  < {n}: {len(had)} files, {dest.relative_to(v2_data())}", flush=True)


def main(argv=None):
    import os
    from v2.build.stages import graph
    a = list(sys.argv[1:] if argv is None else argv)
    if len(a) >= 4 and a[0] == "pack":
        job = pack(graph(), a[1], a[3:])
        Path(a[2]).write_text(json.dumps(job, indent=1, default=str))
        print("send:", *job["send"], sep="\n  ")
    elif len(a) == 2 and a[0] == "run":
        run(graph(), json.loads(Path(a[1]).read_text()), int(os.environ.get("V2_WORKERS", 2)))
    elif len(a) == 3 and a[0] == "take":
        take(graph(), json.loads(Path(a[1]).read_text()), Path(a[2]))
    else:
        raise SystemExit(__doc__)


if __name__ == "__main__":
    main()
