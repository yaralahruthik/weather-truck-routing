"""Build the Demo Route geometry from US Census TIGER/Line primary roads.

The input is public domain. Download it once, then run this offline from apps/api:

    curl -O https://www2.census.gov/geo/tiger/TIGER2025/PRIMARYROADS/tl_2025_us_primaryroads.zip
    uv run python scripts/build-demo-routes.py tl_2025_us_primaryroads.zip

It needs only the standard library, takes about 15 seconds, and always writes the same file
for the same input.
"""

import argparse
import heapq
import json
import math
import struct
import zipfile
from collections import defaultdict
from collections.abc import Iterator, Sequence
from itertools import pairwise
from pathlib import Path

type Position = tuple[float, float]
"""Latitude and longitude, in degrees."""
type RoadGraph = defaultdict[Position, dict[Position, float]]
"""Each road vertex, with the cost in miles of reaching its neighbours."""

OUTPUT = Path(__file__).parent.parent / "src/truck_routing/features/simulation/demo-routes.json"
SOURCE = (
    "US Census Bureau, TIGER/Line Shapefiles 2025, primary roads (public domain), "
    "https://www2.census.gov/geo/tiger/TIGER2025/PRIMARYROADS/tl_2025_us_primaryroads.zip. "
    "Simplified to about 100 m by apps/api/scripts/build-demo-routes.py. "
    "Illustrative only, not for navigation."
)

DENVER = (39.7392, -104.9903)
CHICAGO = (41.8781, -87.6298)
ATLANTA = (33.7490, -84.3880)
# Places on the open road where possible: a place inside a city can pull the path off the
# through road and back again.
OMAHA = (41.22, -96.0)
KANSAS_CITY = (39.1, -94.6)
I_70_WEST_OF_ST_LOUIS = (38.79, -90.6)
I_64_EAST_OF_ST_LOUIS = (38.59, -89.98)
LOUISVILLE = (38.23, -85.75)
I_75_SOUTH_OF_CINCINNATI = (38.9, -84.63)
I_24_SOUTH_OF_NASHVILLE = (36.05, -86.66)

# Each Demo Route is the shortest road path through these places, in order.
TRIPS: dict[str, list[list[Position]]] = {
    "denver-chicago": [
        [DENVER, OMAHA, CHICAGO],
        [DENVER, KANSAS_CITY, CHICAGO],
        [DENVER, KANSAS_CITY, I_70_WEST_OF_ST_LOUIS, CHICAGO],
    ],
    "chicago-atlanta": [
        [CHICAGO, LOUISVILLE, I_24_SOUTH_OF_NASHVILLE, ATLANTA],
        [CHICAGO, I_75_SOUTH_OF_CINCINNATI, ATLANTA],
        [CHICAGO, I_64_EAST_OF_ST_LOUIS, I_24_SOUTH_OF_NASHVILLE, ATLANTA],
    ],
}

_EARTH_RADIUS_MILES = 3958.8
_MAX_BRIDGE_MILES = 0.3
_TOLERANCE_DEGREES = 0.001  # about 100 m
_POLYLINE = 3


def miles_between(a: Position, b: Position) -> float:
    """Accurate over short distances and never much too long, which A* relies on."""
    north = math.radians(b[0] - a[0])
    east = math.radians(b[1] - a[1]) * math.cos(math.radians((a[0] + b[0]) / 2))
    return _EARTH_RADIUS_MILES * math.hypot(north, east)


def read_lines(archive: Path) -> Iterator[list[Position]]:
    """Every line in the zip's shapefile. The format is ESRI's "Shapefile Technical Description"."""
    with zipfile.ZipFile(archive) as files:
        [name] = [n for n in files.namelist() if n.endswith(".shp")]
        data = files.read(name)
    offset = 100
    while offset < len(data):
        (words,) = struct.unpack_from(">4xi", data, offset)
        offset += 8
        (shape_type,) = struct.unpack_from("<i", data, offset)
        if shape_type != _POLYLINE:
            raise ValueError(f"expected only lines, got shape type {shape_type}")
        part_count, point_count = struct.unpack_from("<2i", data, offset + 36)
        starts = struct.unpack_from(f"<{part_count}i", data, offset + 44)
        numbers = struct.unpack_from(f"<{point_count * 2}d", data, offset + 44 + part_count * 4)
        points = [(round(y, 5), round(x, 5)) for x, y in zip(*[iter(numbers)] * 2, strict=True)]
        for start, end in pairwise((*starts, point_count)):
            yield points[start:end]
        offset += words * 2


def build_graph(lines: Iterator[list[Position]]) -> RoadGraph:
    graph: RoadGraph = defaultdict(dict)
    for line in lines:
        for a, b in pairwise(line):
            if a != b:
                graph[a][b] = graph[b][a] = miles_between(a, b)
    _bridge_gaps(graph)
    return graph


def _bridge_gaps(graph: RoadGraph) -> None:
    """Join loose ends to nearby roads, because the file omits ramps and other short links."""
    cells: defaultdict[tuple[int, int], list[Position]] = defaultdict(list)
    for node in graph:
        cells[_cell(node)].append(node)
    for end in [node for node, neighbours in graph.items() if len(neighbours) == 1]:
        row, column = _cell(end)
        nearby = sorted(
            (miles_between(end, node), node)
            for r in (row - 1, row, row + 1)
            for c in (column - 1, column, column + 1)
            for node in cells.get((r, c), ())
            if node != end and node not in graph[end]
        )
        for miles, node in nearby[:6]:
            if miles < _MAX_BRIDGE_MILES:
                # Costs more than its length, so that real road is preferred.
                graph[end][node] = graph[node][end] = miles * 1.5 + 0.01


def _cell(node: Position) -> tuple[int, int]:
    return math.floor(node[0] * 100), math.floor(node[1] * 100)


def shortest_path(graph: RoadGraph, start: Position, goal: Position) -> list[Position]:
    """A* search."""
    queue = [(miles_between(start, goal), 0.0, start, start)]
    previous: dict[Position, Position] = {}
    while queue:
        _, cost, node, came_from = heapq.heappop(queue)
        if node in previous:
            continue
        previous[node] = came_from
        if node == goal:
            path = [goal]
            while path[-1] != start:
                path.append(previous[path[-1]])
            return path[::-1]
        for neighbour, miles in graph[node].items():
            if neighbour not in previous:
                so_far = cost + miles
                estimate = so_far + miles_between(neighbour, goal)
                heapq.heappush(queue, (estimate, so_far, neighbour, node))
    raise ValueError(f"no road path from {start} to {goal}")


def path_through(graph: RoadGraph, places: Sequence[Position]) -> list[Position]:
    nodes = [min(graph, key=lambda node: miles_between(node, place)) for place in places]
    path = nodes[:1]
    for start, goal in pairwise(nodes):
        path += shortest_path(graph, start, goal)[1:]
    return path


def simplify(points: Sequence[Position]) -> list[Position]:
    """Douglas-Peucker: drop every point within the tolerance of the line that remains."""
    kept = {0, len(points) - 1}
    spans = [(0, len(points) - 1)]
    while spans:
        first, last = spans.pop()
        distance, farthest = max(
            ((_offset(points[i], points[first], points[last]), i) for i in range(first + 1, last)),
            default=(0.0, first),
        )
        if distance > _TOLERANCE_DEGREES:
            kept.add(farthest)
            spans += [(first, farthest), (farthest, last)]
    return [points[i] for i in sorted(kept)]


def _offset(point: Position, a: Position, b: Position) -> float:
    """Distance from the point to the line a-b, in degrees of latitude."""
    lon_scale = math.cos(math.radians(a[0]))
    ab = (b[0] - a[0], (b[1] - a[1]) * lon_scale)
    ap = (point[0] - a[0], (point[1] - a[1]) * lon_scale)
    length_squared = ab[0] ** 2 + ab[1] ** 2
    share = (ap[0] * ab[0] + ap[1] * ab[1]) / length_squared if length_squared else 0.0
    share = max(0.0, min(1.0, share))
    return math.hypot(ap[0] - share * ab[0], ap[1] - share * ab[1])


def write(trips: dict[str, list[list[Position]]], output: Path) -> None:
    """One Route per line, to keep the file small and its diffs readable."""
    parts = []
    for name, routes in trips.items():
        rows = ",\n".join(
            json.dumps([[round(lat, 4), round(lon, 4)] for lat, lon in r], separators=(",", ":"))
            for r in routes
        )
        parts.append(f'"{name}": [\n{rows}\n]')
    body = ",\n".join(parts)
    output.write_text(f'{{"source": {json.dumps(SOURCE)},\n"trips": {{\n{body}\n}}}}\n')


def main() -> None:
    parser = argparse.ArgumentParser(description="Build the Demo Route geometry.")
    parser.add_argument("archive", type=Path, help="tl_2025_us_primaryroads.zip")
    parser.add_argument("--output", type=Path, default=OUTPUT)
    arguments = parser.parse_args()

    graph = build_graph(read_lines(arguments.archive))
    trips = {
        name: [simplify(path_through(graph, places)) for places in routes]
        for name, routes in TRIPS.items()
    }
    write(trips, arguments.output)
    for name, routes in trips.items():
        for route in routes:
            miles = sum(miles_between(a, b) for a, b in pairwise(route))
            print(f"{name}: {miles:.0f} miles, {len(route)} points")


if __name__ == "__main__":
    main()
