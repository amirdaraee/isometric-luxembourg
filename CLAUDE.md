@AGENTS.md

# Working in this repository

- **One folder.** Work in the main checkout on `v2`. Do not start a new worktree unless asked.
- **After moving or renaming anything,** run `.venv/bin/python -m v2.build commune g0 --list` and look that the stages
  `g0` needs are still `ok`. A key that changes means hours of building again.
- **Before a long build:** finish the code, run the unit tests, try it on `square`, and say how long it will take.
- **Before showing a picture,** look at it at three times its size, and mend or name what is wrong.
- **A finished step** has its tests run, its spec changed with it, and an owner's decision recorded in
  `research/v2/DECISIONS.md`.
- **What is where, quickly:**
  - what comes next, and known faults: `ROADMAP.md`
  - technologies, stages, layers, viewer files, address parameters: `v2/docs/ARCHITECTURE.md`
  - what was tried and dropped: `v2/docs/HISTORY.md`
  - all limits and settings: `v2/config/params.json`
