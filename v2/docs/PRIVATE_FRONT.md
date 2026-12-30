# Private city front · 30 December 2026

The front view covers the commune and preserves the approved test area. The latest
private comparison includes the Kirchberg glass roof, Court of Justice and Parliament
revisions. The other city headings and public release remain pending.

## What to keep

| Location | Contents |
|---|---|
| GitHub branch `v2-city-prep` | Source, tests, documentation and recovery instructions |
| Private Cloudflare R2 | Original city archive, ordered corrections, manifests and receipt |
| Local `luxembourg-3d/luxembourg-city-level-20` | Owner's OBJ, materials and textures for further surveys |
| Local `data/` | Mesh index, wall photos, private profiles, correction recipes, reports and preview cache |

Keep the model and local working data backed up separately. The R2 render does
not replace those inputs. A checkout alone cannot reproduce private artwork.
The viewer can stream the saved front without opening the OBJ.

## Restore or download

Use the [V2 setup](../README.md) from the repository root, build the viewer
with `(cd v2/web && npm ci && npm run build)`, and configure private R2 access
locally as described in [the worker spec](specs/away.md). Never commit credentials.
The following receipt and digest identify the 12-layer comparison.

```sh
receipt=private-v2/city/validation/kirchberg-20261229b/front-wings.json
digest=ebbacd2fb986f43ec9e61dcd729d6fe1f923a99d724c12f14e72d9f0ab60c5c4
cache=data/server-prep-v2/city-oriented
.venv/bin/python -m v2.build.resume_preview "$receipt" "$digest" "$cache" --estimate
.venv/bin/python -m v2.build.resume_preview "$receipt" "$digest" "$cache" --port 5204
```

Open [the Court](http://127.0.0.1:5204/?x=71640&y=30900&z=0.48&hour=13&nosim&noui)
or [Parliament](http://127.0.0.1:5204/?x=74485&y=32240&z=0.62&hour=13&nosim&noui).
The estimate also restores missing overlays. Use a fresh cache for a different
revision if its manifests conflict. The base tiles stream on demand.

For a full copy, replace the example drive path below. The verified plan lists
985,633 files and 91,978,009,628 bytes. Allow at least 105 GB free and extra space
for the overlay cache. Repeat the command with the same receipt and destination
to resume. The downloader checks file hashes and refuses a different receipt.

```sh
.venv/bin/python -m v2.build.resume_preview "$receipt" "$digest" "$cache" \
  --download "/Volumes/EXTERNAL/Luxembourg-front-wings-ebbacd2"
```

## Remaining architecture work

The city survey processed 126,934 eligible walls in 407 patches. Of these,
69,957 had usable coverage. A separate screen found 628 segments on 332 buildings
with substantial space above the last drawn window. Of these, 33 were protected,
22 already had profiles and 267 had limited evidence.

The remaining 306 walls were checked in 106 patches. Nineteen upper sections on
11 buildings showed repeating rows, including five with a framed grid. These are
candidates for comparison with the source photos. They have not been added to
the saved front as another correction.

To verify the saved local survey, set `MODEL` to the level-20 folder and run

```sh
d=data/server-prep-v2
V2_WORKERS=1 .venv/bin/python -m v2.build.upper_survey \
  "$d/city-wall-review" "$d/wings-recipe/profiles.json" "$d/upper-survey" \
  "$MODEL" data/v2/obj-review/mesh.idx --verify
```

Verification checks the existing records, image presence and ranking. To sample
again, omit `--verify` and use a new output directory. The private survey needs
the original queue, reports, upper-walls.csv, matching profiles and mesh index.
See [OBJ checks](specs/obj.md) for the selection rules.

The last correction matched all 95 control tiles and changed 79 detailed tiles.
Both seasons and the night data were rebuilt. Colour, panel placement and roof
details still include estimates. The full city layer checks, including C1b/C1c
against the private renderer, remain open. See [the roadmap](../../ROADMAP.md).
