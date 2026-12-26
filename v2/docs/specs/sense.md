# Sense: the anomaly rules

**Purpose.** Every other check looks at one part of the scene. These hold two parts against each other and ask what a person
sees at once (the owner, 24 Dec 2026: "in the pipeline do we have a step for anomaly detector? and some rules?").

**Input.** `scene_transport`, `scene_structures`, `scene_buildings`, `scene_facades`, `scene_terrain`; params `sense`.
**Output.** Stage `check_sense`: the gates, and `review.json`, every finding with its place in the viewer, the largest
first. `python -m v2.review_sense <area>` makes the page to look at. Code: `v2/checks/sense_checks.py`.

| Check | Stops the build | Rule |
|---|---|---|
| Z1 | yes | A way stands `air_clear_m` clear of the ground for `air_least_m` with no deck, arch or frame under it |
| Z2 | yes | A viaduct's deck covers `through_m2` of a house that reaches up to it |
| Z3 | yes | A wall faces into its own building: its windows are drawn inside the house |
| Z4 | no | The ground stands over a house's eaves on more than `buried_share` of its sides |
| Z5 | no | A ground way lies `deep_m` under the terrain |
| Z6 | yes | A street front shows `blank_m2` or more over the ground, has no opening, and nothing says why: not blank in its photos, no fortification, no church, no tunnel's mouth in it, not mostly behind a lower house |
| Z7 | yes | A shared wall `facades.over_the_neighbour.least_len_m` or longer shows `least_m2` or more over the lower house beside it, has no opening, and nothing says why: not blank in its photos, not surveyed bare, no fortification, no church |

**Checked on the scene before the fixes** (24 Dec 2026): Z1 found the gap between the two viaducts and the road over the
hole, Z2 the houses in the Clausen viaduct, Z3 773 walls.

**Limits.** Only what a rule describes is found. Parked cars are kept off rock and banks in the viewer
(`vehicles.setParking`), not checked here. Colours that are wrong but plausible are not found.
