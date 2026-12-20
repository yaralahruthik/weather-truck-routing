const FAR = 1e12;

/**
 * Distance in pixels from every pixel to the nearest marked one. Exact, in linear time
 * (Felzenszwalb and Huttenlocher, 2012). Marked pixels have a non-zero value.
 */
export function distanceToMarked(marked: Uint8Array, width: number, height: number): Float32Array {
  const squared = Float64Array.from(marked, (mark) => (mark ? 0 : FAR));
  const longest = Math.max(width, height);
  const scratch = {
    line: new Float64Array(longest),
    parabola: new Int32Array(longest),
    edge: new Float64Array(longest + 1),
  };
  for (let x = 0; x < width; x++) transformLine(squared, x, width, height, scratch);
  for (let y = 0; y < height; y++) transformLine(squared, y * width, 1, width, scratch);
  return Float32Array.from(squared, Math.sqrt);
}

interface Scratch {
  line: Float64Array;
  parabola: Int32Array;
  edge: Float64Array;
}

/** Replaces each value with the lowest parabola above it, along one row or column. */
function transformLine(
  values: Float64Array,
  start: number,
  stride: number,
  length: number,
  { line, parabola, edge }: Scratch,
): void {
  for (let i = 0; i < length; i++) line[i] = values[start + i * stride]!;

  let last = 0;
  parabola[0] = 0;
  edge[0] = -Infinity;
  edge[1] = Infinity;
  for (let i = 1; i < length; i++) {
    let crossing: number;
    do {
      const p = parabola[last]!;
      crossing = (line[i]! + i * i - line[p]! - p * p) / (2 * (i - p));
    } while (crossing <= edge[last]! && --last >= 0);
    last++;
    parabola[last] = i;
    edge[last] = crossing;
    edge[last + 1] = Infinity;
  }

  let current = 0;
  for (let i = 0; i < length; i++) {
    while (edge[current + 1]! < i) current++;
    const p = parabola[current]!;
    values[start + i * stride] = (i - p) ** 2 + line[p]!;
  }
}
