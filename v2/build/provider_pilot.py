"""Private V2 square with a provider stop deadline and termination on exit (specs/away.md)."""
import json
import os
from pathlib import Path
import subprocess
import time


def run():
    import boto3
    work = Path("/work")
    pod = os.environ["RUNPOD_POD_ID"]
    config = json.loads(os.environ.pop("RENDER_CONFIG"))
    if config["R2_PRIVATE_BUCKET"] != "isometric-luxembourg-renders":
        raise ValueError("Wrong pilot bucket")
    os.environ.update(config)
    bucket = config["R2_PRIVATE_BUCKET"]
    client = boto3.client("s3", endpoint_url=config["R2_ENDPOINT"], region_name="auto")
    package = os.environ["PILOT_PACKAGE"]
    prefix = f"private-v2/benchmarks/{pod}"
    start = time.monotonic()

    def status(phase):
        client.put_object(Bucket=bucket, Key=prefix + "/progress.json",
                          Body=json.dumps(dict(phase=phase, elapsed=time.monotonic()-start)).encode())

    try:
        status("fetch")
        fetch(client, bucket, package, work)
        os.chdir(work / "repo")
        job = json.loads((work / "job_draw.json").read_text())
        if sorted(j["stage"] for j in job["stages"]) != ["layer_buffers", "layer_buildings", "layer_ground"]:
            raise ValueError("Unexpected job")
        os.environ.update(V2_ART="a", V2_DETAIL="2", V2_HEADING="0", V2_R2_CHECKPOINTS="1",
                          V2_CHECKPOINT_RUN=pod, V2_WORKERS="16")
        status("dependencies")
        subprocess.run(["bash", "v2/build/away_pod.sh", "setup-draw"], check=True)
        status("draw")
        draw = time.monotonic()
        subprocess.run(["bash", "v2/build/away_pod.sh", "draw"], check=True)
        result = dict(package=package, g0=job["g0"], stages={}, draw_seconds=time.monotonic()-draw)
        for stage in job["stages"]:
            output = json.loads((work / "data/v2" / stage["folder"] / "away.json").read_text())
            if output["key"] != stage["key"]:
                raise ValueError("Stage mismatch")
            result["stages"][stage["stage"]] = dict(seconds=output["seconds"], files=len(output["files"]),
                                                   tiles=output["summary"]["tiles_z0"])
        result["elapsed"] = time.monotonic()-start
        payload = json.dumps(result).encode()
        client.put_object(Bucket=bucket, Key=prefix + ".json", Body=payload, IfNoneMatch="*")
        if client.get_object(Bucket=bucket, Key=prefix + ".json")["Body"].read() != payload:
            raise ValueError("Unverified benchmark")
        status("verified")
    except Exception as exc:
        status("failed " + type(exc).__name__)
        raise


if __name__ == "__main__":
    from pilot_boot import fetch
    run()
