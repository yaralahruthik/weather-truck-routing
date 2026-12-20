"""Build the time zone table of the lower 48 states from the US National Weather Service's zones.

The input is public domain. Download it once, then run this offline from apps/api:

    curl -O https://www.weather.gov/source/gis/Shapefiles/WSOM/z_16ap26.zip
    uv run python scripts/build_time_zones.py z_16ap26.zip

The table slices the country into rows of latitude. Each row lists stretches of longitude and
their time zone, so a lookup needs no geometry. It needs only the standard library, and always
writes the same file for the same input.
"""

import argparse
import json
import math
import struct
import zipfile
from array import array
from collections import defaultdict
from collections.abc import Iterator
from itertools import pairwise
from pathlib import Path

OUTPUT = Path(__file__).parent.parent / "src/truck_routing/time_zones.json"
SOURCE = (
    "US National Weather Service public forecast zones, 16 April 2026 (public domain), "
    "https://www.weather.gov/source/gis/Shapefiles/WSOM/z_16ap26.zip. "
    "Simplified by apps/api/scripts/build_time_zones.py."
)
ZONES = [
    "America/New_York",
    "America/Chicago",
    "America/Denver",
    "America/Phoenix",
    "America/Los_Angeles",
]
CODES = {"E": 0, "C": 1, "M": 2, "m": 3, "P": 4}

# The source marks these forecast zones as split between two time zones without saying where.
# Each is given the time zone of its main roads. All others take the first one named.
SPLIT = {
    "Orofino/Grangeville Region": "P",
    "Southern Clearwater Mountains": "P",
    "Coconino Plateau": "m",
    "Little Colorado River Valley in Coconino County": "m",
    "Little Colorado River Valley in Navajo County": "m",
    "Little Colorado River Valley in Apache County": "m",
    "Northeast Plateaus and Mesas South of Hwy 264": "m",
    "Coastal Gulf": "C",
    "Inland Gulf": "C",
}
NOT_LOWER_48 = {"AK", "HI", "PR", "VI", "GU", "AS", "MP", "FM", "PW", "MH"}

SOUTH, NORTH, ROWS_PER_DEGREE = 24.55, 49.35, 20
_MERGE_DEGREES = 0.3  # joins a zone across bays and rivers


def read_zones(path: Path) -> Iterator[tuple[int, list[array[float]]]]:
    """The time zone and rings of each forecast zone. A ring is x, y, x, y and so on."""
    with zipfile.ZipFile(path) as archive:
        stem = next(n for n in archive.namelist() if n.endswith(".shp")).removesuffix(".shp")
        shapes, table = archive.read(f"{stem}.shp"), archive.read(f"{stem}.dbf")

    header_size, row_size = struct.unpack("<HH", table[8:12])
    columns = {}
    start, at = 1, 32
    while table[at] != 0x0D:
        name = table[at : at + 11].split(b"\0")[0].decode()
        columns[name] = (start, start + table[at + 16])
        start += table[at + 16]
        at += 32

    row, at = header_size, 100
    while at < len(shapes):
        (size,) = struct.unpack(">i", shapes[at + 4 : at + 8])
        shape = shapes[at + 8 : at + 8 + size * 2]
        at += 8 + size * 2
        values = {
            name: table[row + a : row + b].decode("latin1").strip()
            for name, (a, b) in columns.items()
        }
        row += row_size
        if values["STATE"] in NOT_LOWER_48 or len(shape) < 44:
            continue
        code = values["TIME_ZONE"]
        zone = CODES[SPLIT.get(values["NAME"], code[0]) if len(code) > 1 else code]
        part_count, _ = struct.unpack("<ii", shape[36:44])
        parts = struct.unpack(f"<{part_count}i", shape[44 : 44 + 4 * part_count])
        points = array("d", shape[44 + 4 * part_count :])
        edges = [*(p * 2 for p in parts), len(points)]
        yield zone, [points[a:b] for a, b in pairwise(edges)]


def build_rows(path: Path) -> list[list[float]]:
    count = round((NORTH - SOUTH) * ROWS_PER_DEGREE)
    stretches: list[list[tuple[float, float, int]]] = [[] for _ in range(count)]
    for zone, rings in read_zones(path):
        crossings: defaultdict[int, list[float]] = defaultdict(list)
        for ring in rings:
            for i in range(0, len(ring) - 2, 2):
                x1, y1, x2, y2 = ring[i : i + 4]
                low, high = sorted((y1, y2))
                # A row sits at the middle of its band: SOUTH + (row + 0.5) / ROWS_PER_DEGREE.
                first = math.ceil((low - SOUTH) * ROWS_PER_DEGREE - 0.5)
                last = math.ceil((high - SOUTH) * ROWS_PER_DEGREE - 0.5)
                for row in range(max(first, 0), min(last, count)):
                    y = SOUTH + (row + 0.5) / ROWS_PER_DEGREE
                    crossings[row].append(x1 + (x2 - x1) * (y - y1) / (y2 - y1))
        for row, xs in crossings.items():
            xs.sort()
            stretches[row] += [
                (a, b, zone) for a, b in zip(xs[::2], xs[1::2], strict=True)
            ]
    rows: list[list[float]] = []
    for row_stretches in stretches:
        # A few rows between the Florida Keys and the mainland hold only water.
        rows.append(_flatten(row_stretches) or rows[-1])
    return rows


def _flatten(stretches: list[tuple[float, float, int]]) -> list[float]:
    merged: list[tuple[float, float, int]] = []
    for west, east, zone in sorted(stretches):
        if merged and merged[-1][2] == zone and west - merged[-1][1] < _MERGE_DEGREES:
            merged[-1] = (merged[-1][0], max(east, merged[-1][1]), zone)
        elif east - west > 0.01:
            merged.append((west, east, zone))
    return [v for west, east, zone in merged for v in (round(west, 2), round(east, 2), zone)]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("zones", type=Path)
    rows = build_rows(parser.parse_args().zones)
    lines = ",\n".join(json.dumps(row, separators=(",", ":")) for row in rows)
    head = {
        "source": SOURCE,
        "zones": ZONES,
        "south": SOUTH,
        "rows_per_degree": ROWS_PER_DEGREE,
    }
    OUTPUT.write_text(f'{json.dumps(head, indent=1)[:-2]},\n "rows": [\n{lines}\n]}}\n')


if __name__ == "__main__":
    main()
