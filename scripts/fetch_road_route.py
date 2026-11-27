"""Fetch an OSRM road-distance snapshot using public or consented coordinates."""
import argparse
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.data.road_routes import fetch_road_route, save_road_route


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--country', required=True)
    cli.add_argument('--label', required=True)
    cli.add_argument('--origin', nargs=2, type=float, required=True, metavar=('LAT','LON'))
    cli.add_argument('--destination', nargs=2, type=float, required=True, metavar=('LAT','LON'))
    cli.add_argument('--output', required=True, type=Path)
    args = cli.parse_args()
    try:
        route = fetch_road_route(args.country, args.label, tuple(args.origin), tuple(args.destination))
        save_road_route(route, args.output)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        cli.exit(1, f'Could not save the road profile: {exc}\n')
    print(f'{route.label}: {route.distance_km:.1f} km by OSRM. Saved {args.output}.')


if __name__ == '__main__':
    main()
