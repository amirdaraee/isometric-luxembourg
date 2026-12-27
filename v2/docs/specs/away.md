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
