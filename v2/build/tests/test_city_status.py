"""Private archive readiness, specs/away.md."""
import io
import json

import pytest

from v2.build.city_status import get


class Storage:
    def __init__(self, status):
        self.status = status

    def get_object(self, Bucket, Key):
        data = self.status if Key.endswith("/progress.json") else []
        return {"Body": io.BytesIO(json.dumps(data).encode())}


def test_incomplete_or_wrong_archive_is_never_extracted(tmp_path):
    destination = tmp_path / "city"
    with pytest.raises(ValueError, match="complete private"):
        get(Storage(dict(pod="abc")), "bucket", "abc", destination)
    with pytest.raises(ValueError, match="manifest differs"):
        get(Storage(dict(pod="abc", archive="0"*64)), "bucket", "abc", destination)
    with pytest.raises(ValueError, match="Wrong pod"):
        get(Storage(dict(pod="def")), "bucket", "abc", destination)
    assert not destination.exists()
