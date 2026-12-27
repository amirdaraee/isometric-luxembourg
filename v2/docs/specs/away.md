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
