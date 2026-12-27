// Window pages in map pixels (layer-10-night.md). A margin covers windows and their halos across boundaries.
export function visiblePages(grid: { side: number; pages: string[] }, cx: number, cy: number, w: number, h: number) {
  const { side } = grid;
  // At overview scale individual windows are smaller than a pixel. The colour tiles still show the buildings.
  if (Math.max(w, h) > 4 * side) return [];
  const left = Math.floor((cx - w / 2 - 512) / side), right = Math.floor((cx + w / 2 + 512) / side);
  const top = Math.floor((cy - h / 2 - 512) / side), bottom = Math.floor((cy + h / 2 + 512) / side);
  return grid.pages.filter(name => {
    const [x, y] = name.split("_").map(Number);
    return x >= left && x <= right && y >= top && y <= bottom;
  });
}
