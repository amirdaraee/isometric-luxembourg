"""The recordings of the city's sound (spec: v2/docs/specs/sound.md): fetched from Wikimedia Commons, cut, evened and written for the viewer with their makers and licences.
python -m v2.data.sounds fetch | make.  The list of what is used and how it is cut is sounds.json beside this; Commons asks for patience: one file at a time, and as long a wait as it says."""
import json, subprocess, sys, time, urllib.error, urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RAW, OUT, LIST = ROOT / "data/v2/sounds/raw", ROOT / "v2/web/src/sounds", Path(__file__).with_name("sounds.json")
GAP_S, MOST = 20, 5_000_000


def fetch():
    RAW.mkdir(parents=True, exist_ok=True)
    for name, r in json.loads(LIST.read_text())["recordings"].items():
        to = RAW / (name + Path(r["url"].split("?")[0]).suffix)
        while not to.exists():
            try:
                with urllib.request.urlopen(urllib.request.Request(r["url"], headers={"User-Agent": "map-build/1.0"}), timeout=180) as a:
                    part = to.with_suffix(".part"); part.write_bytes(a.read()); part.rename(to)
                print("have", name, to.stat().st_size // 1000, "KB", flush=True)
            except urllib.error.HTTPError as e:
                if e.code != 429:
                    raise
                wait = max(60, int(e.headers.get("Retry-After") or 0)) + 15
                print("asked to wait", wait, "s", flush=True); time.sleep(wait); continue
            time.sleep(GAP_S)


def loudness(path, chain):
    """The level (LUFS) of a cut as it will be."""
    e = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", *path, "-af", chain + ",ebur128", "-f", "null", "-"], capture_output=True, text=True).stderr
    return float(e[e.rindex("I:"):].split()[1])


def make():
    L = json.loads(LIST.read_text()); clips, credits, total = [], [], 0
    for c in L["clips"]:
        r = L["recordings"][c["of"]]; src = next(RAW.glob(c["of"] + ".*")); s = c["s"]; ends = 0.02 if c.get("bed") else None
        cut = ["-ss", str(c["from"]), "-t", str(s), "-i", str(src)]
        fades = f"afade=t=in:d={ends or c.get('in', 0.3)},afade=t=out:st={s - (ends or c.get('out', 1.5))}:d={ends or c.get('out', 1.5)}"
        chain = ",".join(x for x in ("aformat=channel_layouts=mono", c.get("filter", ""), fades) if x)
        up = c.get("lufs", -23) - loudness(cut, chain)                      # (all at one level; how loud each is heard is its gain's)
        out = OUT / f"{c['file']}.mp3"
        subprocess.run(["ffmpeg", "-v", "error", "-y", *cut, "-af", f"{chain},volume={up:.1f}dB,alimiter=limit=0.89:level=false", "-ar", "32000", "-c:a", "libmp3lame", "-b:a", f"{c.get('kbps', 56)}k", "-map_metadata", "-1", str(out)], check=True)
        total += out.stat().st_size
        clips.append({"kind": c["kind"], "file": c["file"], "s": s, "gain": c["gain"], **({"bed": True} if c.get("bed") else {})})
        credits.append({"file": c["file"], "title": r["title"], "by": r["by"], "licence": r["licence"], "page": r["page"]})
    (OUT / "list.json").write_text(json.dumps({"clips": clips, "credits": credits}, indent=1, ensure_ascii=False) + "\n")
    print(len(clips), "clips", total // 1000, "KB"); assert total < MOST


if __name__ == "__main__":
    {"fetch": fetch, "make": make}[sys.argv[1]]()
