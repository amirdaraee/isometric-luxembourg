"""The worlds' run (rented_worlds.py): a part that fails does not stop the others, and the run says which."""
import json

import pytest

from v2.three import rented_worlds as w


class Store:
    def upload_file(self, *a):
        pass


def test_a_part_that_fails_does_not_stop_the_others(tmp_path, monkeypatch):
    from v2.build import archive
    plan, seen, states = tmp_path / "scenes.json", [], []
    plan.write_text(json.dumps({"send": [], "areas": [{"area": a, "scene": "0"} for a in ("east", "south", "west")]}))
    for k in ("R2_ENDPOINT", "R2_PRIVATE_BUCKET", "RUNPOD_POD_ID"):
        monkeypatch.setenv(k, "x")
    monkeypatch.setattr(w, "HERE", plan)
    monkeypatch.setattr(w.rented, "WORK", tmp_path)
    monkeypatch.setattr(archive, "client_for", lambda e: Store())
    monkeypatch.setattr(w.rented, "say", lambda s3, b, key, log, state, every: states.append(state) or (lambda: None))

    def one(a, *rest):
        seen.append(a["area"])
        if a["area"] == "south":
            raise ValueError("no ground")
        return {"world": "w"}
    monkeypatch.setattr(w, "one", one)
    with pytest.raises(RuntimeError, match="not made: south"):
        w.run()
    assert seen == ["east", "south", "west"]
    assert states[0]["areas"]["west"] == {"world": "w"} and "no ground" in states[0]["areas"]["south"]["failed"]
    assert states[0]["phase"] == "failed"
