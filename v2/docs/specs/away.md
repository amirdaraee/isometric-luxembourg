# Running stages on a rented machine

A stage can run on another machine and count here as if it had run here (`v2/build/away.py`). The laptop works out what
a stage's result would be called (its key: code, parameters, inputs) and checks and files the result; the other machine
only runs the stage's function.

1. **Pack** (`python -m v2.build.away pack <area> job.json <stage> ...`). The job names each stage's key, parameters,
   code sum, the finished folders it reads and the sums of its raw files. No path, name or key of the laptop is in it.
   The command prints the folders to send; `... send job.json` writes them as a tar file. A scene names its parts by
   their full paths: the parts are sent too, and in what travels the data folder's path is a mark that each machine
   replaces with its own.
2. **Run** there (`... run job.json`), with `ISOLUX_DATA` set. It stops when the code is not the job's, a raw file's
   sum is another or a folder is missing. A stage done before is not run again. Each result carries `away.json`: the
   sum of every file.
3. **Take** (`... take job.json <folder>`). A file that did not come back whole is refused, and so is a result whose
   key is no longer the one here. What passes gets its manifest and the build finds the stage up to date.

The raw building file is fetched by the rented machine from the state's own site; its sum is checked like any other.

## The wall photos on a graphics card

`v2/build/away_gpu.py` stands there for `uv` and for `$V2_TORCH_PYTHON`, so `scene_wall_photos` and
`scene_wall_chances` run unchanged. It deals the walls out to `V2_GPU_PROCS` processes and puts their findings together
in the order one process gives. The networks are the ones used here; a card rounds a little differently, so before a run
a few hundred walls that the laptop has read are read there too and compared.

## The drawing on many processors

`away_pod.sh setup-draw` and `draw` run the drawing stages (ground to buffers, light, far) without a graphics card, one
worker a processor, all sharing one copy of the scene (`layers/tiles.py`). The test area is drawn there first: its time
gives the city's price before the city is started.

## Rules of a run

- The price is asked and agreed first, with a cap.
- A small batch is timed first; the run stops when the time it projects would pass the cap.
- The machine deletes itself at a deadline set from the cap, whether or not the laptop is there.
- It is deleted after the results are checked, and its absence is confirmed.

## Interrupted drawing

A remote colour or geometry-buffer stage keeps its keyed `.part` folder. Each zoom-zero worker writes a receipt
in the sibling `.receipts` directory after closing every channel, including a receipt for empty space. On restart
reuse the depth minimum only if the channel set and every SHA-256 sum match. Recompute the pyramid from that
level. One writer per job. A finished stage is reused only after checking its key, code, inputs and file inventory.
Receipts and partial files survive a process restart on the same disk. Deleting a pod destroys a container disk.

## Detached delivery rehearsal

For a priced, approved job only. Put the approved ID in `/work/approved-pod` and the absolute UTC stop time
(epoch seconds) in `/work/deadline`. Provision the guard at startup, before setup. It requires the pod's own
termination credential and ID in the environment. Confirm cancellation from an independent control plane too.
Provision Node, browser, models, the Python environments, all raw inputs and a bucket-scoped R2 credential before
a full gate run. The drawing-only setup does not supply these. Use a private bucket, never the live map worker.
Set R2_ENDPOINT and R2_PRIVATE_BUCKET on the worker. Validate the pilot time against the approved cap first.

From /work/repo, after the complete input transfer, run
`nohup bash v2/build/away_pod.sh unattended </dev/null >/work/delivery.log 2>&1 &`.
The job needs the release, G1 and G3 stages. The guard runs in a separate session. It requests deletion on
verified delivery or at the deadline, including on failure. A pod outage can disable this guard. Before a live
run prove the guard and an independent deadline on a disposable pilot. A local shell test cannot establish either.

The release is packed into independent tar files of about 256 MiB under renders/POD_ID. Each part is read back
and checked by SHA-256. A retry verifies existing objects and refuses changes. Only a complete set gets
complete.json. A partial set is not a map. To restore with boto3 and a read-only credential use
`python -m v2.build.archive get NEW_DIRECTORY BUCKET POD_ID`. Rerunning resumes verified parts on the same disk.
Allow space for the extracted release plus one part. The archive follows layer links and omits job metadata.

## Private V2 CPU pilot and off-machine recovery

1. Use a separate data root and checkout for the square rehearsal. The ordinary Place Guillaume II
   square has no rails and fails G4. For this rehearsal only, union its outline in EPSG:2169 with
   the box (76935, 75100, 77180, 75195), reaching the tram. Keep the approved area unchanged.
   Build square g0 with one worker. Require a current, passing G0 before packing. No gate limits change.
2. Run `python -m v2.build.server_pilot NEW_FOLDER` from the rehearsal checkout. The job includes
   the ground, building and buffer layers of the ordinary V2 graph. The source tar contains the
   actual rehearsal configuration and tracked build sources. The input tar contains the scene,
   its dependencies and the two OSM inputs. Keep the printed SHA-256 of sha256.json independently.
   Use server_pilot.transfer with the private client, bucket, folder and that digest to publish
   under private-v2/pilots/DIGEST, reading back each object and sending the manifest last.
3. On a separately approved, time-limited CPU pod, start with the provider's absolute termination
   deadline set independently of the worker. Use Python 3.12, boto3 and the checked-out helper
   code to call transfer with download=True into a new staging folder. Call server_pilot.unpack
   with that folder, an empty /work and the trusted digest. It rejects a different download or job.
   Supply /work/approved-pod and /work/deadline, the termination credential and bucket-scoped
   environment. Never put credentials into the job or tar files.
4. From /work/repo launch `nohup bash v2/build/away_pod.sh pilot </dev/null >/work/pilot.log 2>&1 &`.
   Confirm the guard started and the deadline is within one hour. The benchmark uses its own
   checkpoint namespace and a cold disk. A successful run writes verified timings under
   private-v2/benchmarks/POD_ID.json. The wrapper requests termination on either outcome.
   Verify deletion independently. A pilot is not a full release and does not launch another pod.
   It omits the private OBJ experiments, remaining layers, assembly, G1 and G3. Do not extrapolate
   the three layers alone into a full-city quote.

With V2_R2_CHECKPOINTS=1 the remote runner starts a separate process before each resumable
layer. It restores verified zoom-zero receipts and channels, then every 30 seconds and at
stage exit sends new receipts in batches of at most 64. Empty tiles carry an explicit receipt.
Use a single writer per run and stage. Checkpoints live under private-v2/checkpoints/RUN/STAGE/KEY.
V2_CHECKPOINT_RUN defaults to shared. A replacement needs the same run name, inputs, stage
keys and code. Each ZIP is identified by its SHA-256 and read back. Restore rejects a bad
digest, malformed paths, unknown channels and conflicting records. The tile writer checks
individual file hashes again before reuse. Recompute the pyramid. Upload failure fails the
stage. Only acknowledged batches survive disk loss. Other stages need their own disk or a rerun.
The final release archive is independent and still requires the drawing gates.

Preserve the approved test-area release separately under private-v2/approved/RELEASE_KEY.
Use archive.download with this prefix and a new target for restoration. The archive excludes
the local build manifest. Verify the served files against the frozen inventory. This backup
alone does not implement boundary integration, which still needs depth and lighting tests.

For a worker without a checkout use the standalone bootstrap instead of steps 3–4 after
provisioning the independent deadline and environment. Copy only v2/build/pilot_boot.py
to /tmp/pilot_boot.py. From outside an empty /work, with the approved ID and epoch
seconds supplied by the control plane, run

    nohup python3 /tmp/pilot_boot.py "$PACKAGE_DIGEST" "$APPROVED_POD" "$STOP_EPOCH" </dev/null >/tmp/pilot.log 2>&1 &

The loader checks the ID, deadline and downloaded hashes before unpacking and starting
the pilot wrapper. The provider deadline must cover bootstrap failures. A new measurement
requires a new pilot ID. A separate recovery test uses the same V2_CHECKPOINT_RUN across
two fresh workspaces and compares all output digests except run-specific manifests.

### Provider-managed pilot shutdown

For the three-layer timing job on a CPU pod with an independently configured stopAt,
restart policy NEVER and terminateOnExit enabled, use the separate provider_pilot.py
entrypoint with pilot_boot.py beside it. Enforce an earlier wall-clock timeout around
the whole container command including setup. Verify the provider returned those controls
and the agreed rate. This path needs the private bucket secret only. The worker has no
RunPod account key. It uses the same checked bundle, setup-draw and draw commands,
a fresh checkpoint namespace and one process per vCPU on the 16-vCPU pilot.
Read private-v2/benchmarks/POD_ID/progress.json for the phase and the sibling POD_ID.json
for verified results. Confirm both the result and pod deletion from outside the worker.
A deadline stop alone does not establish deletion. No automatic city launch.

### Private commune snapshot

city_inputs.py pins the checked scene and its dependencies in SHA-256 addressed 64 MiB
chunks. city_worker.py verifies all chunks on a fresh worker, relocates the scene, rebuilds
ground cover and runs its check before starting the front layers. Use a fresh checkpoint
namespace if the snapshot or approved tile import rules change. Interior approved building
tiles must fit inside the test polygon at both 200 and 400 m after art-to-map conversion.
Keep their original colours, normals, depths and materials. Translate local building indices
by ACT ID. Missing IDs and boundary tiles require normal rendering. Preserve the full original
release separately. The candidate archive undergoes read-back verification before the drawing
checks. An archive alone never signals a passing build. Inspect progress.json and draw.log
under private-v2/city/runs/POD. Terminate on process exit with both a local timeout and
an absolute provider deadline. Keep failed candidates private.

Use `python -m v2.build.city_status POD` with the local private R2 configuration for progress.
Add `--download NEW_DIRECTORY` to retrieve a complete private candidate. The downloader
checks the recorded archive digest and available space before extracting and verifies each
part. An interrupted download resumes at the same destination. A failed gate still blocks
publication, even if the private candidate is available.

### Post-render building review

Run `python -m v2.build.building_review` for the private ACT inventory in
`data/server-prep-v2/review`. Stream the scene in stable ACT ID order, then sort by
priority and height. Include every ID once. Mark every approved test ID and every
intersecting footprint protected independently of priority. Never apply changes from
a review flag automatically. Place matches within 25 m and projected review notes within
900 art pixels are candidate associations only. Keep unmatched place points separately.

P0 contains the private architecture study and nearby owner notes. P1 covers landmarks,
places, worship buildings, towers from 40 m, footprints from 3,000 m² and roofs with at
least 60 pieces. P2 flags buildings at least 75 m² and 6 m high with insufficient photo
evidence, mostly inferred openings, large blank walls or repeated uncertain readings.
P3 is the baseline for sampling. Tile bounds enclose the projected footprint between
ground and ridge. The optional private map directory holds V2 merged z2 colour tiles.
The browser saves review notes locally by ID and exports JSON. Render fixes belong in
the original scene or renderer, with tests, before rebuilding dependent outputs.

### Automated evidence checks

Run the inventory first. Use `python -m v2.build.render_audit BUILDING_TILES OUTPUT_JSON`
on the worker and verify its transfer as review/building-audit.json. Use the same input
snapshot for all stages. Run `python -m v2.build.architecture_audit` and
`python -m v2.build.wall_audit` locally, then `python -m v2.build.architecture_audit report`.
The private report and CSV require no manual decisions. Do not export OBJ data to Git.

* Compare every z0 building ID against rendered depth, count pixel classes and flag missing
  window pixels and unclassified coverage. An invisible object can be occluded.
* Sample ACT roof triangles proportionally to projected area against the private OBJ
  height grid. Estimate each 512 m block's ground offset on non-green samples against
  the terrain grid. Reject insufficient support, exclude vegetation and require at least
  half the samples. Flag a majority over 3 m apart. This checks disagreement between
  sources, not which source is correct.
* Check high-confidence detections against placed openings. Also measure repetitive
  horizontal and vertical patterns in clear, exposed rectified wall photos. A strong
  periodic signal can come from cladding, so use conflicts to select a test, never
  to erase entrances, surveyed features or known materials.
* Separate isolated trials, potential conflicts, insufficient evidence and checks
  without a conflict. No result here certifies an exact landmark match or waives G3.
  Recheck after rebuilding changed inputs and compare by stable ID, preserving the
  original test area and archiving each candidate separately.

### Private streaming review

For the completed worker release, archive_index.write_index walks the same batches
and TarInfo headers as archive.upload. Store its compressed output under the run as
index.jsonl.gz and retain the digest independently. After candidate verification, build
the V2 viewer and run `python -m v2.build.private_view POD INDEX_SHA256` for local
inspection at 127.0.0.1:5196. It reads private byte ranges by indexed filename,
verifies each file against the index, and bounds its memory cache at 256 MiB.
HEAD probes return the same status as GET without a response body, so the viewer
can detect missing rotated views. This service is for private review only. It never
grants publication approval.

### Private validation workers

Run `v2.build.validation_worker` on an isolated worker with the city bootstrap.
Pin SOURCE_RUN, ARCHIVE_SHA and INDEX_SHA in addition to CITY_INPUTS and CODE_SHA.
Verify the archive manifest and compressed file index, every selected part and each
file before using the subset. Restore only the z0 layers and index needed by C1,
L4.6 and L4.7. Rebuild and check ground cover and assemble the same scene.
Use independent processes for road and layer checks. Keep the memory cost of
independent renderers within the worker limit. Store each report with read-back
verification under the validation run. RESUME_RUN may reuse results only with matching
source, code, inputs, digests and sample. Missing or partial checks remain unfinished.
The city release and its live viewer are read-only during diagnostics.

### Private geometry preview

Append PORT DIRECTORY MANIFEST_SHA256 to the private viewer command for a separate
preview of recomputed buffer tiles. Pin the digest of overlay.json independently.
It binds the source index and each replacement file. Preserve every layer and zoom's
coverage, allow only buffer minima to change in the index, and require all four
buffer channels per replaced tile. Verify the bytes on each read. A preview is
diagnostic only. Dependent layers and city gates still need a new build.

For a private transport trial, run `python -m v2.build.transport_delta OLD_GRAPH NEW_GRAPH`.
Compare every edge by row including added and removed rows because pixels encode the
row number. Include both old and new projected footprints over the profile and
terrain height ranges, with room for shafts, decks, markings and approach sampling.
This list estimates affected transport tiles only. It cannot certify unchanged
dependencies, structures, lighting or a release. Keep all normal build gates.

For the transport-only pilot, set TRIAL_PREFIX and TRIAL_SHA to the private graph
archive and its pinned completion digest. Verify the base, graph gates, files and
recomputed tile scope. Restore ground and transport, draw the selected z0 transport
tiles with the regular renderer and archive them before checking. In a separate
directory combine original and recomputed inputs, including removals. Check L4.6
and L4.7 over the whole city. Neither report certifies dependent layers or a release.

For the private transport comparison, append a second DIRECTORY MANIFEST_SHA256
pair after the geometry preview. Pin this manifest to the geometry preview index.
Allow changes only to transport and matching geometry buffer tiles. Require a
complete list of their parents through the last zoom, all channels for every
replacement and the original buffer coverage. Hide removed roads from fallback
reads. Serve unchanged tiles from the verified base. The lighting, structures,
events and moving vehicles still belong to the original candidate.
After reporting the bridge and crossing checks, the transport pilot runs L4.1
and L4.3 on the same combined city and records them separately as coverage.

Use `python -m v2.build.span_audit BUILDINGS_JSON GRAPH_JSON` to stream surveyed
walls against solved pedestrian bridges. Flag long walls reaching below raised,
nearly level paths that run alongside them. These are review candidates only.
Require an independent view of the opening before testing a paired span.

For a private architecture comparison append one more DIRECTORY MANIFEST_SHA256
pair after the transport comparison. This final manifest can change only buildings
and their corresponding buffers. Use the same coverage, parent and digest checks.
View in daylight. Night rows and light maps from the source remain unchanged.

To recover a comparison after a restart, run
`python -m v2.build.resume_preview RECEIPT RECEIPT_SHA256 DIRECTORY --port 5199`.
Pin the receipt separately. It records the candidate pod and index digest, then
the ordered geometry, transport and optional architecture prefixes with archive
and manifest digests. Download missing comparisons through the resumable archive
reader. Refuse mismatched local manifests. Serve the full city from private ranges.

When surface comparisons are active, bypass old merged colours. Supply a final
merged directory and manifest digest to load new composites. Build both leafy
and bare trees with the usual depth compositor from the individual layers at
each affected zoom. Require matching seasonal positions and all three channels
per season. Verify the base index, preserve coverage and check each file on read.

Place the structures directory and digest after architecture and before the
seasonal composites. The recovery order is geometry, transport, architecture,
structures, merged. Each manifest pins the index produced by the previous one.

Use `--estimate` with resume_preview to calculate the complete comparison size,
or `--download NEW_FOLDER` to materialize it on a sufficiently large drive.
Include every unchanged source file, remove superseded entries from the plan
and use the last replacement per path. Verify files against the pinned archive
index or overlay digests, including on resume. Read each needed archive part
once, keep the index for last, refuse edited files and a different receipt.
This is a private comparison with the original simulation and lighting.
The receipt argument can also be the private validation object key ending
in .json. The same pinned SHA-256 is required with either source.

An optional sixth directory and digest after merged supplies verified night panes.
Require the same page set and lamp metadata, with only the window count changing.

For both wall rhythm and opening comparisons, join evidence to the façade by
building, wall ID and length rounded to millimetres. Reject repeated keys on
either side. Require height agreement within rounding tolerance plus one pixel
for rectified images. A single photograph cannot support multiple segments.

Use v2.build.landmark_grid on completed private OBJ surveys to measure frame
spacing and the width of bright horizontal bands. Require at least 60 percent
coverage, three repeat distances and 70 percent agreement. Exclude gaps from
the spacing estimate. Record the wall base and photo number as well as the ID.
The output describes a pattern on one wall. It cannot establish a material
or authorize a building-wide change.

A private correction after the first six comparisons is a complete ordered
triple of architecture, both seasonal composites and night windows. Number
each triple in order from 1. Each replacement pins the preceding index and
all of its own files. Reject incomplete triples. Retain previous releases.
