export interface Box {
  left: number;
  top: number;
  right: number;
  bottom: number;
}

const GAP = 8;

/**
 * The shortest move, in pixels right and down, that shows a popup in full.
 *
 * The legend is in the map's top left corner and the zoom buttons in its top right, so the
 * free part of the map is made of four overlapping boxes. The popup has to fit in one.
 */
export function moveIntoView(popup: Box, map: Box, legend: Box, zoom: Box): [number, number] {
  const belowBoth = { ...map, top: Math.max(legend.bottom, zoom.bottom) };
  const free: Box[] = [
    belowBoth,
    { ...map, right: zoom.left, top: legend.bottom },
    { ...map, left: legend.right, top: zoom.bottom },
    { ...map, left: legend.right, right: zoom.left },
  ];
  const moves = free
    .filter((box) => fits(popup, box))
    .map((box): [number, number] => [
      shift(popup.left, popup.right, box.left, box.right),
      shift(popup.top, popup.bottom, box.top, box.bottom),
    ]);
  const [shortest] = moves.toSorted((a, b) => Math.hypot(...a) - Math.hypot(...b));
  // On a very small map nothing is free. Then at least the top of the popup shows.
  return (
    shortest ?? [
      shift(popup.left, popup.right, map.left, map.right),
      belowBoth.top + GAP - popup.top,
    ]
  );
}

const fits = (popup: Box, box: Box): boolean =>
  popup.right - popup.left + 2 * GAP <= box.right - box.left &&
  popup.bottom - popup.top + 2 * GAP <= box.bottom - box.top;

/** How far to move a span so that it lies between two limits. Zero if it already does. */
function shift(start: number, end: number, from: number, to: number): number {
  if (start < from + GAP) return from + GAP - start;
  if (end > to - GAP) return to - GAP - end;
  return 0;
}
