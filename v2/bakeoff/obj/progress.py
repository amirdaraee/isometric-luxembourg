"""Loopback-only preview of private city patches (specs/obj.md)."""

import argparse
import json
from pathlib import Path
import re
from http.server import BaseHTTPRequestHandler
from urllib.parse import urlsplit

from v2.bakeoff.obj.pack import client
from v2.bakeoff.obj.view import MapServer


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pod")
    parser.add_argument("--port", type=int, default=5304)
    args = parser.parse_args()
    if not re.fullmatch("[a-zA-Z0-9_-]+", args.pod):
        parser.error("Invalid pod name")
    s, bucket = client()
    prefix = "renders/" + args.pod + "/"

    def read(key):
        with s.get_object(Bucket=bucket, Key=prefix + key)["Body"] as stream:
            return stream.read()

    class Preview(BaseHTTPRequestHandler):
        def do_GET(self):
            host = self.headers.get("Host", "")
            if host != f"127.0.0.1:{args.port}" or self.headers.get("Origin", "http://" + host) != "http://" + host:
                return self.send_error(403)
            if self.headers.get("Sec-Fetch-Site") == "cross-site":
                return self.send_error(403)
            file = urlsplit(self.path).path[1:]
            cache = "no-store"
            try:
                if not file:
                    mime = "text/html; charset=utf-8"
                    data = Path(__file__).with_suffix(".html").read_bytes()
                elif file == "counts.json":
                    mime = "application/json"
                    data = read("live/counts.json")
                elif file == "map.json":
                    mime = "application/json"
                    state = json.loads(read("live/map.json"))
                    state["stage"] = json.loads(read("progress.json"))["stage"]
                    data = json.dumps(state).encode()
                elif re.fullmatch(r"-?\d+_-?\d+\.webp", file):
                    mime = "image/webp"
                    cache = "private, max-age=86400"
                    data = read("live/" + file)
                else:
                    return self.send_error(404)
            except Exception:
                return self.send_error(502)
            self.send_response(200)
            self.send_header("Content-Type", mime)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", cache)
            self.send_header("Cross-Origin-Resource-Policy", "same-origin")
            self.end_headers()
            self.wfile.write(data)

    with MapServer(("127.0.0.1", args.port), Preview) as http:
        print(f"http://127.0.0.1:{args.port}/", flush=True)
        http.serve_forever()


if __name__ == "__main__":
    main()
