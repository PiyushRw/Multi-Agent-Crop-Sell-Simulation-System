"""Optional saved road-distance profiles; runtime simulations need no routing service."""
from dataclasses import dataclass, asdict
from datetime import datetime, timezone
import json
from math import isfinite
from pathlib import Path

import requests

from ..agents.models import Country


@dataclass(frozen=True)
class RoadRoute:
    country: str
    label: str
    distance_km: float
    driving_seconds: float
    source: str
    fetched_at: str = ''

    def __post_init__(self):
        Country(self.country)
        if not self.label or not self.source or not all(type(x) in (int, float) and isfinite(x) and x > 0
                                                        for x in (self.distance_km, self.driving_seconds)):
            raise ValueError('Specify a valid route label, distance, duration, and source.')


def load_road_route(path: Path) -> RoadRoute:
    return RoadRoute(**json.loads(path.read_text(encoding='utf-8')))


def fetch_road_route(country: str, label: str, origin: tuple[float, float],
                     destination: tuple[float, float]) -> RoadRoute:
    """Fetch a public OSRM car route for (latitude, longitude) endpoints."""
    Country(country)
    if not all(isfinite(lat) and -90 <= lat <= 90 and isfinite(lon) and -180 <= lon <= 180
               for lat, lon in (origin, destination)) or origin == destination:
        raise ValueError('Select two distinct, valid geographic coordinates.')
    coords = ';'.join(f'{lon:.6f},{lat:.6f}' for lat, lon in (origin, destination))
    url = f'https://routing.openstreetmap.de/routed-car/route/v1/driving/{coords}?overview=false'
    response = requests.get(url, headers={'User-Agent': 'CropSellAdvisor/1.0 (one-off route snapshot)'}, timeout=16)
    response.raise_for_status()
    data = response.json()
    if data.get('code') != 'Ok' or not data.get('routes'):
        raise ValueError('OSRM did not return a road route.')
    selected = data['routes'][0]
    return RoadRoute(country, label, selected['distance'] / 1000, selected['duration'],
                     'OSRM / OpenStreetMap car route', datetime.now(timezone.utc).isoformat())


def save_road_route(route: RoadRoute, path: Path) -> None:
    path.write_text(json.dumps(asdict(route), indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
