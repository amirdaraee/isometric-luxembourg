#!/bin/bash
# On a rented machine (spec: v2/docs/specs/away.md). /work holds: repo/v2, data/v2 (what the job needs), hub (the
# networks), job.json, sample/ (walls the laptop has read).
#   away_pod.sh guard             delete this machine at the time in /work/deadline (seconds since 1970), whatever happens
#   away_pod.sh setup <url>       the libraries, and the raw building file from its publisher
#   away_pod.sh sample            time the two networks on the sample
#   away_pod.sh run               the job
#   away_pod.sh setup-draw        the libraries for drawing: no graphics card, no networks
#   away_pod.sh draw              the drawing job (/work/job_draw.json) on V2_WORKERS processors, all of them by default
set -eu
export ISOLUX_DATA=/work/data HF_HOME=/work/hf HF_HUB_CACHE="${HUB:-/work/hub}" HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 PYTHONDONTWRITEBYTECODE=1
export V2_TORCH_PYTHON=/work/bin/uv PATH=/work/bin:$PATH V2_GPU_PROCS="${V2_GPU_PROCS:-3}" OMP_NUM_THREADS="${OMP:-4}" OPENBLAS_NUM_THREADS="${OMP:-4}" V2_HEADING=0
BATI=/work/data/raw/bati3d/act2023v2-bati3d-luxembourg.zip
LIBS="numpy==2.5.4 scipy==1.18.1 shapely==2.2.0 pillow==13.0.0 lxml==6.1.3 pyproj==3.8.0 mapbox_earcut==2.1.0 matplotlib==3.11.2 tifffile imagecodecs"
case "$1" in
guard)
  export $(tr "\0" "\n" < /proc/1/environ | grep -E "^RUNPOD_(API_KEY|POD_ID)=" | xargs)
  while [ "$(date +%s)" -lt "$(cat /work/deadline)" ]; do sleep 20; done
  for q in "podTerminate(input:{podId:\\\"$RUNPOD_POD_ID\\\"})" "podStop(input:{podId:\\\"$RUNPOD_POD_ID\\\"}) { id }"; do
    curl -s -m 30 -H "Content-Type: application/json" -H "Authorization: Bearer $RUNPOD_API_KEY" -d "{\"query\":\"mutation { $q }\"}" https://api.runpod.io/graphql
    sleep 20
  done ;;
setup)
  mkdir -p /work/bin "$(dirname $BATI)"
  curl -sf -C - --retry 5 -A map-tile-fetch/1.0 -o $BATI "$2" &
  python3 -m pip install -q --break-system-packages --root-user-action=ignore $LIBS transformers==5.22.2
  printf '#!/bin/bash\nexec python3 /work/repo/v2/build/away_gpu.py "$@"\n' > /work/bin/uv
  chmod +x /work/bin/uv
  wait
  python3 -c "import torch, transformers; print('torch', torch.__version__, 'cuda', torch.cuda.is_available(), torch.cuda.get_device_name(0))"
  ls -l $BATI; nproc; free -g | sed -n 2p; df -h /work | tail -1 ;;
sample)
  cd /work/repo && python3 v2/build/away_sample.py /work/sample ;;
run)
  cd /work/repo
  for s in scene_wall_photos scene_wall_chances; do
    ( python3 -m v2.build.away run /work/job_$s.json > /work/$s.log 2>&1 && echo "FINISHED $s" >> /work/$s.log || echo "FAILED $s" >> /work/$s.log ) &
  done
  wait ;;
setup-draw)
  python3 -m pip install -q --break-system-packages --root-user-action=ignore $LIBS
  nproc; free -g | sed -n 2p; df -h /work | tail -1 ;;
draw)
  cd /work/repo
  export V2_WORKERS="${V2_WORKERS:-$(nproc)}" OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
  python3 -m v2.build.away run /work/job_draw.json > /work/draw.log 2>&1 && echo "FINISHED draw" >> /work/draw.log || echo "FAILED draw" >> /work/draw.log ;;
esac
