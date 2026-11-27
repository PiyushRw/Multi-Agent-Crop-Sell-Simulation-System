"""Bounded, read-only sources for the explicitly selected Ludhiana evidence scope."""
import re
from datetime import datetime, timedelta, timezone
from math import isfinite

from bs4 import BeautifulSoup
import requests

from ..agents.models import CropType, INDIA_MSP_2026_27, MSP_SEASON

WEATHER_URL = 'https://api.open-meteo.com/v1/forecast'
WEATHER_SOURCE = 'https://open-meteo.com/en/docs#current_weather'
POLICY_SOURCE = 'https://www.pib.gov.in/PressReleasepage.aspx?PRID=2316941&reg=48&lang=1'
MARKET_SOURCE = 'https://www.data.gov.in/resource/current-daily-price-various-commodities-various-markets-mandi'
MARKET_API = 'https://api.data.gov.in/resource/9ef84268-d588-465a-a308-a864a43d0070'
MARKET_COMMODITIES = {'wheat': 'Wheat', 'rice_paddy': 'Paddy(Dhan)(Common)', 'maize': 'Maize'}


def fetch_weather():
    response = requests.get(WEATHER_URL, params={'latitude': 30.90, 'longitude': 75.85,
                          'current': 'temperature_2m,precipitation', 'timezone': 'GMT'}, timeout=8)
    response.raise_for_status()
    return response.json()


def fetch_policy():
    response = requests.get(POLICY_SOURCE, timeout=8)
    response.raise_for_status()
    return response.text


def market_fetcher(api_key):
    if not api_key:
        return None
    def fetch(commodity):
        params = {'api-key': api_key, 'format': 'json', 'limit': 100, 'filters[state]': 'Punjab',
                  'filters[district]': 'Ludhiana', 'filters[market]': 'Ludhiana', 'filters[commodity]': commodity}
        try:
            response = requests.get(MARKET_API, params=params, timeout=8)
            if response.status_code != 200:
                raise ValueError('Market feed unavailable.')
            data = response.json()
            if not isinstance(data.get('records'), list):
                raise ValueError('Unexpected market feed response.')
            if data.get('count', 0) and int(data.get('total', 0)) > len(data['records']):
                raise ValueError('The bounded market response was incomplete.')
            return data['records']
        except (requests.RequestException, AttributeError, TypeError, ValueError):
            raise ValueError('Market source unavailable or incomplete.') from None
    return fetch


def weather_evidence(data, now):
    current, units = data['current'], data['current_units']
    if data['utc_offset_seconds'] != 0 or units['temperature_2m'] != '°C' or units['precipitation'] != 'mm':
        raise ValueError('Unexpected units or timezone.')
    if abs(float(data['latitude']) - 30.90) > .25 or abs(float(data['longitude']) - 75.85) > .25:
        raise ValueError('Unexpected weather location.')
    at = datetime.fromisoformat(current['time'])
    if at.tzinfo is not None and at.utcoffset() != timedelta():
        raise ValueError('Unexpected weather timestamp offset.')
    at = at.replace(tzinfo=timezone.utc)
    temperature, precipitation = float(current['temperature_2m']), float(current['precipitation'])
    interval = int(current['interval'])
    if not isfinite(temperature) or not isfinite(precipitation) or precipitation < 0 or not 0 < interval <= 3600:
        raise ValueError('Invalid weather values.')
    age = now - at
    if age < -timedelta(minutes=20):
        raise ValueError('Weather timestamp too far in the future.')
    return {'status': 'stale' if age > timedelta(hours=2) else 'current_context',
            'source': WEATHER_SOURCE, 'at': at.isoformat(), 'temperature_c': temperature,
            'precipitation_mm': precipitation, 'interval_minutes': interval / 60}


def market_evidence(rows, commodity, now):
    local_day = now.astimezone(timezone(timedelta(hours=5, minutes=30))).date()
    accepted = set()
    scope = {'state': 'punjab', 'district': 'ludhiana', 'market': 'ludhiana', 'commodity': commodity.casefold()}
    for row in rows:
        if not isinstance(row, dict) or any(str(row.get(k, '')).strip().casefold() != v for k, v in scope.items()):
            continue
        try:
            day = datetime.strptime(str(row['arrival_date']), '%d/%m/%Y').date()
            value = float(str(row['modal_price']).replace(',', ''))
            grade, variety = (str(row[k]).strip() for k in ('grade', 'variety'))
        except (KeyError, ValueError):
            continue
        if day <= local_day and isfinite(value) and value > 0 and 0 < len(grade) <= 60 and 0 < len(variety) <= 60:
            accepted.add((day, grade, variety, value))
    if not accepted:
        return {'status': 'no_match', 'source': MARKET_SOURCE}
    newest = max(record[0] for record in accepted)
    latest = [record for record in accepted if record[0] == newest]
    if len(latest) != 1:
        return {'status': 'ambiguous', 'source': MARKET_SOURCE, 'at': newest.isoformat()}
    _, grade, variety, value = latest[0]
    return {'status': 'stale' if local_day - newest > timedelta(days=3) else 'recent_reference',
            'source': MARKET_SOURCE, 'at': newest.isoformat(), 'grade': grade, 'variety': variety,
            'commodity': commodity, 'value_inr_per_quintal': value}


def policy_evidence(page, crop):
    found = set()
    soup = BeautifulSoup(page, 'html.parser')
    for table in soup.find_all('table'):
        columns = {}
        for tr in table.find_all('tr'):
            if tr.find_parent('table') is not table:
                continue
            values = [cell.get_text(' ', strip=True) for cell in tr.find_all(('td','th'), recursive=False)]
            headers = {m[1]: i for i,v in enumerate(values) if (m := re.fullmatch(r'MSP\s+RMS\s+(20\d\d-\d\d)', v, re.I))}
            if headers:
                columns = headers
            elif columns.keys() >= {'2026-27', '2027-28'} and crop.casefold() in [s.casefold() for s in values]:
                try:
                    rates = tuple(sorted((year, int(values[i].replace(',', ''))) for year,i in columns.items()))
                except (IndexError, ValueError):
                    continue
                if all(0 < amount < 10000 for _, amount in rates):
                    found.add(rates)
    if len(found) != 1:
        return {'status': 'unverified_policy', 'source': POLICY_SOURCE}
    rates = dict(found.pop())
    configured = INDIA_MSP_2026_27.get(CropType(crop))
    status = 'policy_reference' if configured is None else (
        'matches_model_reference' if rates.get(MSP_SEASON) == configured else 'differs_from_model_reference')
    return {'status': status, 'source': POLICY_SOURCE, 'rates_inr_per_quintal': rates,
            'model_season': MSP_SEASON, 'model_reference_inr_per_quintal': configured}
