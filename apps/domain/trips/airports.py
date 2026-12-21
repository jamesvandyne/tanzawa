"""
Find the airport, if any, that a place is at.

airports.csv is the large and medium airports with scheduled service and an IATA
code from OurAirports (https://ourairports.com/data/, public domain). To refresh
it, download airports.csv from there and keep rows whose type is large_airport or
medium_airport, scheduled_service is "yes" and iata_code is set.
"""

import csv
import dataclasses
import functools
import math
import pathlib
from collections import abc

from data.post import models as post_models

# How close a place must be to an airport's listed position to count as being at
# it. The position is usually on the runways, and terminals can be a couple of
# kilometres from it.
AIRPORT_RADIUS_KM = 3.0

_AIRPORTS_CSV = pathlib.Path(__file__).parent / "airports.csv"
_EARTH_RADIUS_KM = 6371.0
# Airports are grouped into 1° by 1° cells (see _cell). A search radius far
# smaller than a cell can only reach the place's own cell and the cells next to
# it, so search one cell either side of it in each direction.
_NEIGHBOURING_CELL_OFFSETS = (-1, 0, 1)


@dataclasses.dataclass(frozen=True)
class Airport:
    iata_code: str
    name: str
    latitude: float
    longitude: float


def get_airport_near(latitude: float, longitude: float, radius_km: float = AIRPORT_RADIUS_KM) -> Airport | None:
    """
    Get the nearest airport within radius_km of a place, or None.
    """
    airports_by_cell = _get_airports_by_cell()
    cell_latitude, cell_longitude = _cell(latitude, longitude)
    nearest = None
    nearest_distance = radius_km
    for latitude_offset in _NEIGHBOURING_CELL_OFFSETS:
        for longitude_offset in _NEIGHBOURING_CELL_OFFSETS:
            cell = (cell_latitude + latitude_offset, (cell_longitude + longitude_offset + 180) % 360 - 180)
            for airport in airports_by_cell.get(cell, []):
                distance = _distance_km(latitude, longitude, airport.latitude, airport.longitude)
                if distance <= nearest_distance:
                    nearest = airport
                    nearest_distance = distance
    return nearest


def get_airport_codes_for_posts(t_posts: abc.Iterable[post_models.TPost]) -> dict[int, str]:
    """
    Get the IATA code of the airport each post was made at, keyed by post id.
    Posts without a location, or not at an airport, are left out.
    """
    codes = {}
    for t_post in t_posts:
        t_location = getattr(t_post.ref_t_entry, "t_location", None)
        if t_location is None:
            continue
        airport = get_airport_near(t_location.point.y, t_location.point.x)
        if airport:
            codes[t_post.id] = airport.iata_code
    return codes


@functools.cache
def _get_airports_by_cell() -> dict[tuple[int, int], list[Airport]]:
    airports_by_cell: dict[tuple[int, int], list[Airport]] = {}
    with _AIRPORTS_CSV.open(encoding="utf-8", newline="") as airports_file:
        for row in csv.DictReader(airports_file):
            airport = Airport(
                iata_code=row["iata_code"],
                name=row["name"],
                latitude=float(row["latitude"]),
                longitude=float(row["longitude"]),
            )
            airports_by_cell.setdefault(_cell(airport.latitude, airport.longitude), []).append(airport)
    return airports_by_cell


def _cell(latitude: float, longitude: float) -> tuple[int, int]:
    return math.floor(latitude), math.floor(longitude)


def _distance_km(latitude1: float, longitude1: float, latitude2: float, longitude2: float) -> float:
    """
    The distance between two places along the earth's surface, by the haversine
    formula: work out the angle between them as seen from the earth's centre,
    then multiply it by the earth's radius to get the length of that arc.
    """
    lat1, lng1, lat2, lng2 = map(math.radians, (latitude1, longitude1, latitude2, longitude2))
    haversine = math.sin((lat2 - lat1) / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin((lng2 - lng1) / 2) ** 2
    return 2 * _EARTH_RADIUS_KM * math.asin(math.sqrt(haversine))
