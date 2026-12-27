"""Private render progress independent of preview generation (specs/obj.md)."""
import json
import os
from pathlib import Path
import time

from v2.build.archive import client_for


if __name__ == "__main__":
    if "RENDER_CONFIG" in os.environ:
        os.environ.update(json.loads(os.environ.pop("RENDER_CONFIG")))
    s = client_for(os.environ["R2_ENDPOINT"])
    key = "renders/" + os.environ["RUNPOD_POD_ID"] + "/live/counts.json"
    while True:
        counts = {p.stem: sum(not name.endswith(".tmp") for name in os.listdir(p))
                  for p in Path.cwd().glob("layer_*.receipts")}
        try:
            s.put_object(Bucket=os.environ["R2_PRIVATE_BUCKET"], Key=key, Body=json.dumps(counts).encode())
        except Exception:
            pass
        if Path("release.part/ready").is_file():
            break
        time.sleep(45)
