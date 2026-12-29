# Layer 8: Geometry buffers

**Purpose.** The invisible layer that makes the map behave like 3D: depth, surface direction, height above ground
and object ids for every pixel, from the same scene and camera as the art. It drives light, shadows, occlusion of
vehicles, snow and hover. **Made by:** code (a renderer of the scene).

**Inputs.** The whole scene: terrain, buildings mesh, structures, transport decks, tree crowns, water.

**Output.** Tile sets, lossless:
- `depth`: 16-bit view depth (conventions.md), nearest surface per pixel;
- `normal`: octahedral 2 × 8 bit, world normal of that surface;
- `height`: 16-bit height above the terrain (cm), for "is this a roof or a road";
- `id`: 24-bit object id (building index, edge id, tree index, place) + 8-bit class.
At far zooms, buffers are down-sampled by the nearest surface (min depth), never averaged.

**Rules.** One render, one camera (camera.md), the same art pixel grid as the colour layers; every colour
layer's own depth must equal this buffer where that layer is the nearest surface.

**Checks.**
- L8.1 (gate) Alignment: for every colour layer, its depth equals layer 8's depth within 1 cm wherever it is the
  nearest surface (no offset between art and geometry; v1's 6.8 px shift cannot recur).
- L8.2 (gate) Normals are unit length (±1%) and face the camera.
- L8.3 (gate) Every id in the id tiles exists in the scene, and every scene object in view has ≥ 1 id pixel.
- L8.4 (gate) Seams: depth continuous across tile borders where the surface is.

For L8.4 measure a step in both directions across a border and at the same control lines. All three
depths for a comparison must be finite and have the same object and class. A transition from trim to
glass is not a slope on glass. Keep the 3 times local slope plus 5 cm test and the 1.5 rate ratio.

Compute file deltas in unsigned bytes, with subtraction wrapping modulo 256. For large Linux runs,
split the checks into ordered batches. Each border belongs to the batch of its first tile. Look up
its neighbour in the full index even when the neighbour belongs to another batch.

### Private validation of imported buildings

For verified approved interiors, use the remapped city building depth, normals, class
and IDs as the building input to the standard geometry job. Supply only the interior
that the job writes. The other layers still render from the city scene. Resolve depth,
height above terrain, normals and IDs together before writing. Reject missing imported
geometry. Never infer class IDs from colour files or overwrite the approved release.
Compare each rebuilt z0 tile with the corresponding stored layers under L8.1. Rebuild
the dependent zooms and rerun the gates before promoting a new candidate.

For replay from saved layers, keep the old winner of equal centimetre depths if
it is an unchanged surface. Recompute the building comparison using the approved
geometry and remapped IDs. Ground and water have fixed classes. Get newly exposed
wall IDs from the scene's relief renderer and fail on an unresolved wall. Retain
the existing IDs of unchanged visible walls. Check for changes between unrelated
surfaces and compare the rebuilt buffer to every saved colour layer on read-back.

For a private transport replay, start with the verified building replay in the
overlap. Reopen centimetre ties for transport only where its depth changed. If
transport was the old winner there, compare all layers again and recover exposed
wall IDs from relief. Preserve the old order among unchanged surfaces. Check
L8.1 and report any changed IDs between unrelated surfaces before previewing.

Apply the same saved-surface procedure to structure changes in the private
walkway trial. Start from the verified architecture comparison, including the
paired building buffers. Include positions where a structure tile becomes empty.
