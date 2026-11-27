import json
from collections import defaultdict
from math import floor, isfinite
from pathlib import Path

STATE_CODES = dict(
    zip(
        "11 12 13 14 15 16 17 21 22 23 24 25 26 27 28 29 31 32 33 35 41 42 43 50 51 52 53".split(),
        "RO AC AM RR PA AP TO MA PI CE RN PB PE AL SE BA MG ES RJ SP PR SC RS MS MT GO DF".split(),
        strict=True,
    )
)
BOUNDARY_PATH = (
    Path(__file__).resolve().parent / "enrichment" / "ibge_state_boundaries.geojson"
)
BOUNDARY_TOLERANCE = 1e-9
BANDS_PER_DEGREE = 10


class Ring:
    def __init__(self, points):
        longitudes, latitudes = zip(*points)
        self.west, self.east = min(longitudes), max(longitudes)
        self.south, self.north = min(latitudes), max(latitudes)
        self.bands = defaultdict(list)
        for (x_start, y_start), (x_end, y_end) in zip(points, points[1:]):
            if y_start > y_end:
                x_start, x_end = x_end, x_start
                y_start, y_end = y_end, y_start
            first_band = floor((y_start - BOUNDARY_TOLERANCE) * BANDS_PER_DEGREE)
            last_band = floor((y_end + BOUNDARY_TOLERANCE) * BANDS_PER_DEGREE)
            dx_per_dy = (x_end - x_start) / (y_end - y_start) if y_end > y_start else 0
            for band in range(first_band, last_band + 1):
                self.bands[band].append((x_start, y_start, x_end, y_end, dx_per_dy))

    def contains(self, longitude, latitude):
        tolerance = BOUNDARY_TOLERANCE
        if not (
            self.west - tolerance <= longitude <= self.east + tolerance
            and self.south - tolerance <= latitude <= self.north + tolerance
        ):
            return False

        inside = False
        band = floor(latitude * BANDS_PER_DEGREE)
        for x_start, y_start, x_end, y_end, dx_per_dy in self.bands.get(band, ()):
            if y_start == y_end:
                if (
                    abs(latitude - y_start) <= tolerance
                    and min(x_start, x_end) - tolerance
                    <= longitude
                    <= max(x_start, x_end) + tolerance
                ):
                    return None
            elif y_start - tolerance <= latitude <= y_end + tolerance:
                crossing = x_start + (latitude - y_start) * dx_per_dy
                if abs(crossing - longitude) <= tolerance:
                    return None
                if latitude < y_end and latitude >= y_start and longitude < crossing:
                    inside = not inside
        return inside


class StateBoundaries:
    def __init__(self, path=BOUNDARY_PATH):
        mesh = json.loads(path.read_bytes())
        self.polygons = {}
        for feature in mesh["features"]:
            state = STATE_CODES[feature["properties"]["codarea"]]
            geometry = feature["geometry"]
            coordinates = geometry["coordinates"]
            polygons = [coordinates] if geometry["type"] == "Polygon" else coordinates
            if (
                geometry["type"] not in {"Polygon", "MultiPolygon"}
                or state in self.polygons
            ):
                raise ValueError(f"Unexpected IBGE geometry for {state}")
            self.polygons[state] = [
                (Ring(exterior), [Ring(hole) for hole in holes])
                for exterior, *holes in polygons
            ]
        if set(self.polygons) != set(STATE_CODES.values()):
            raise ValueError("Incomplete IBGE state boundary snapshot")

    def contains(self, state, latitude, longitude):
        if not isfinite(latitude) or not isfinite(longitude):
            return False
        for exterior, holes in self.polygons.get(state, ()):
            if exterior.contains(longitude, latitude) is True and all(
                hole.contains(longitude, latitude) is False for hole in holes
            ):
                return True
        return False
