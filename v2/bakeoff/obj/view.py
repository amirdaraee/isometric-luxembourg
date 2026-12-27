"""Private viewer and resumable download for verified city archives (specs/obj.md)."""

import argparse
import gzip
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import mimetypes
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory
from urllib.parse import unquote, urlsplit

from v2.bakeoff.obj.delivery import read_entry
from v2.bakeoff.obj.pack import client
from v2.build.archive import download
from v2.config import V2


class MapServer(ThreadingHTTPServer):
    # A first frame opens many tile connections together.
    request_queue_size = 128


def directory(s3, bucket, prefix):
    with s3.get_object(Bucket=bucket, Key=prefix + "/complete.json")["Body"] as f:
        hashes = json.load(f)
    if not hashes or not all(re.fullmatch("[a-f0-9]{64}", part) for part in hashes):
        raise ValueError("Invalid archive")
    entries = {}
    with s3.get_object(Bucket=bucket, Key=prefix + "/files.jsonl.gz")["Body"] as stream:
        with gzip.GzipFile(fileobj=stream) as f:
            for line in f:
                name, part, offset, length = json.loads(line)
                if name in entries or not 0 <= part < len(hashes) or min(offset, length) < 0:
                    raise ValueError("Invalid tile directory")
                entries[name] = (part, offset, length)
    if "index.json" not in entries:
        raise ValueError("No map")
    return entries


def handler(web, s3, bucket, prefix, entries):
    class PrivateMap(BaseHTTPRequestHandler):
        def do_HEAD(self):
            self.serve(False)

        def do_GET(self):
            self.serve(True)

        def serve(self, body):
            host = self.headers.get("Host")
            if (
                host != f"127.0.0.1:{self.server.server_port}"
                or self.headers.get("Origin", "http://" + host) != "http://" + host
            ):
                return self.send_error(403)
            if self.headers.get("Sec-Fetch-Site") == "cross-site":
                return self.send_error(403)
            name = unquote(urlsplit(self.path).path)[1:] or "index.html"
            if name.startswith("data/"):
                entry = entries.get(name[5:])
                if entry is None:
                    return self.send_error(404)
                length = entry[2]
                if body:
                    try:
                        data = read_entry(s3, bucket, prefix, entry)
                    except Exception:
                        return self.send_error(502)
            else:
                file = (web / name).resolve()
                if not file.is_relative_to(web) or not file.is_file():
                    return self.send_error(404)
                length = file.stat().st_size
                if body:
                    data = file.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", mimetypes.guess_type(name)[0] or "application/octet-stream")
            self.send_header("Content-Length", str(length))
            self.send_header("Cache-Control", "private, max-age=3600" if name.startswith("data/") else "no-cache")
            self.send_header("Cross-Origin-Resource-Policy", "same-origin")
            self.end_headers()
            if body:
                self.wfile.write(data)

    return PrivateMap


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pod")
    parser.add_argument("--port", type=int, default=5300)
    parser.add_argument("--download", type=Path)
    args = parser.parse_args()
    if not re.fullmatch("[a-zA-Z0-9_-]+", args.pod):
        parser.error("Invalid pod name")
    s3, bucket = client()
    prefix = "renders/" + args.pod
    if args.download:
        download(s3, bucket, prefix, args.download)
        return
    entries = directory(s3, bucket, prefix)
    with TemporaryDirectory() as dist:
        subprocess.run(
            ["node", "node_modules/vite/bin/vite.js", "build", "--outDir", dist], cwd=V2 / "web", check=True
        )
        app = handler(Path(dist).resolve(), s3, bucket, prefix, entries)
        with MapServer(("127.0.0.1", args.port), app) as http:
            print(f"http://127.0.0.1:{http.server_port}/", flush=True)
            http.serve_forever()


if __name__ == "__main__":
    main()
