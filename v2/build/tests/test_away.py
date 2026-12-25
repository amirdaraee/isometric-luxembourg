"""Stages run on another machine: the job, its refusals, and what is filed when it comes back (away.py, away_gpu.py)."""
import json
import shutil

import numpy as np
import pytest

from v2.build import away, away_gpu
from v2.build.tests import test_graph as toy


@pytest.fixture
def here(tmp_path, monkeypatch):
    monkeypatch.setenv("ISOLUX_DATA", str(tmp_path / "here"))
    toy.CALLS.clear()
    g = toy.graph(3)
    assert g.build("test", ["make"]) == 0
    return tmp_path, g


def there(tmp_path, monkeypatch, job, g=None):
    """The other machine: only what the job says to send is there."""
    for f in job["send"]:
        shutil.copytree(tmp_path / "here/v2" / f, tmp_path / "there/v2" / f)
    monkeypatch.setenv("ISOLUX_DATA", str(tmp_path / "there"))
    away.run(g or toy.graph(3), job)
    monkeypatch.setenv("ISOLUX_DATA", str(tmp_path / "here"))


def test_a_stage_run_there_is_up_to_date_here(here, monkeypatch):
    tmp_path, g = here
    job = json.loads(json.dumps(away.pack(g, "test", ["use", "gate"])))
    assert [j["stage"] for j in job["stages"]] == ["use", "gate"] and len(job["send"]) == 1
    assert str(tmp_path) not in json.dumps(job)                          # no path of this machine is sent
    there(tmp_path, monkeypatch, job)
    assert g.status("use", "test") == "missing"
    away.take(g, job, tmp_path / "there/v2")
    toy.CALLS.clear()
    assert toy.graph(3).build("test", ["after"]) == 0
    assert toy.CALLS == [("after",)]                                     # nothing that was run there is run again
    assert (g.folder("use", "test") / "y.txt").read_text() == "33"


def test_a_file_that_did_not_come_back_whole_is_refused(here, monkeypatch):
    tmp_path, g = here
    job = away.pack(g, "test", ["use"])
    there(tmp_path, monkeypatch, job)
    (tmp_path / "there/v2" / job["stages"][0]["folder"] / "y.txt").write_text("3")
    with pytest.raises(SystemExit, match="did not come back whole"):
        away.take(g, job, tmp_path / "there/v2")
    assert g.status("use", "test") == "missing"


def test_other_code_or_a_missing_input_is_refused(here, monkeypatch):
    tmp_path, g = here
    job = away.pack(g, "test", ["use"])
    with pytest.raises(SystemExit, match="code here is not the job's"):
        there(tmp_path, monkeypatch, {**job, "stages": [{**job["stages"][0], "code": "x"}]})
    monkeypatch.setenv("ISOLUX_DATA", str(tmp_path / "empty"))
    with pytest.raises(SystemExit, match="output of make is not here"):
        away.run(toy.graph(3), job)


def test_a_job_that_was_packed_from_other_inputs_is_not_filed(here, monkeypatch):
    tmp_path, g = here
    job = away.pack(g, "test", ["use"])
    there(tmp_path, monkeypatch, job)
    with pytest.raises(SystemExit, match="have changed since"):
        away.take(toy.graph(4), job, tmp_path / "there/v2")


def test_the_work_is_dealt_out_whole():
    for n in (0, 1, 2, 7):
        hands = away_gpu.deal(list(range(n)), 3)
        assert sorted(sum(hands, [])) == list(range(n)) and all(hands)


READER = """
import sys, numpy as np
from pathlib import Path
_, do, weights, folder = sys.argv
for p in sorted(Path(folder).glob('in_*.npz')):
    np.savez(p.with_name(p.name.replace('in_', 'out_')), v=np.load(p)['v'] * 2); p.unlink()
"""

DETECTOR = """
import json, sys, numpy as np
class torch:
    class backends:
        class mps: is_available = staticmethod(lambda: False)
def main(path):
    spec = json.load(open(path)); dev = "mps" if torch.backends.mps.is_available() else "cpu"
    assert dev == "cuda"
    json.dump({"boxes": {n: [[int(n)]] for n in spec["names"]}, "seconds": 1.0}, open(spec["out"], "w"))
    keep = [n for n in spec["names"] if int(n) % 5]
    np.savez_compressed(spec["vectors"], names=np.array(keep), patch=np.array([[int(n)] * 768 for n in keep], np.float16))
if __name__ == "__main__": main(sys.argv[1])
"""


def test_the_card_gives_what_one_process_gives(tmp_path):
    (tmp_path / "front_reader_net.py").write_text(READER)
    (tmp_path / "wall_detect.py").write_text(DETECTOR)
    f = tmp_path / "read"
    f.mkdir()
    for i in range(7):
        np.savez(f / f"in_{i:04d}.npz", v=i)
    away_gpu.main(["-I", str(tmp_path / "front_reader_net.py"), "read", "w", str(f)])
    assert [p.name for p in sorted(f.iterdir())] == [f"out_{i:04d}.npz" for i in range(7)]
    assert [int(np.load(p)["v"]) for p in sorted(f.iterdir())] == [2 * i for i in range(7)]
    d = tmp_path / "found"
    d.mkdir()
    names = [f"{i:06d}" for i in range(11)]
    (d / "detect.json").write_text(json.dumps({"names": names, "out": str(d / "raw.json"), "vectors": str(d / "vectors.npz")}))
    away_gpu.main(["run", "--offline", "--with", "torch", "python", "-I", str(tmp_path / "wall_detect.py"), str(d / "detect.json")])
    assert json.loads((d / "raw.json").read_text())["boxes"] == {n: [[int(n)]] for n in names}
    z = np.load(d / "vectors.npz")
    assert z["names"].tolist() == [n for n in names if int(n) % 5] and z["patch"][:, 0].tolist() == [i for i in range(11) if i % 5]
    assert sorted(p.name for p in d.iterdir()) == ["detect.json", "raw.json", "vectors.npz"]


def test_the_detector_still_has_the_words_that_are_changed_there():
    from v2.config import V2
    assert '"mps" if torch.backends.mps.is_available() else "cpu"' in (V2 / "data/scene/wall_detect.py").read_text()
