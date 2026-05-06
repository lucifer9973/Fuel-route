import os
import json
import requests

ORS_API_KEY = os.environ.get('ORS_API_KEY')
GEOCODE_URL = 'https://api.openrouteservice.org/geocode/search'
ROUTE_URL = 'https://api.openrouteservice.org/v2/directions/driving-car'


class RoutingService:
    def __init__(self, api_key=None, cache_path=None):
        self.api_key = api_key or ORS_API_KEY
        # geocode cache to avoid repeated geocode API calls
        project_root = os.path.normpath(os.path.join(os.path.dirname(__file__), '..', '..'))
        default_cache = os.path.join(project_root, 'data', 'geocode_cache.json')
        self.cache_path = cache_path or default_cache
        self._cache = None

    def _load_cache(self):
        if self._cache is not None:
            return self._cache
        try:
            with open(self.cache_path, 'r', encoding='utf-8') as fh:
                self._cache = json.load(fh)
        except Exception:
            self._cache = {}
        return self._cache

    def _save_cache(self):
        try:
            os.makedirs(os.path.dirname(self.cache_path), exist_ok=True)
            with open(self.cache_path, 'w', encoding='utf-8') as fh:
                json.dump(self._cache, fh)
        except Exception:
            pass

    def geocode_address(self, address):
        # If address is already coordinates string "lat,lon" return directly
        if isinstance(address, (list, tuple)) and len(address) == 2:
            return (float(address[0]), float(address[1]))
        if isinstance(address, str):
            s = address.strip()
            if ',' in s:
                parts = [p.strip() for p in s.split(',')]
                if len(parts) >= 2:
                    try:
                        lat = float(parts[0])
                        lon = float(parts[1])
                        return (lat, lon)
                    except Exception:
                        pass

        cache = self._load_cache()
        if address in cache:
            c = cache[address]
            return (c[0], c[1])

        # fallback to ORS geocode (rare)
        params = {'api_key': self.api_key, 'text': address, 'size': 1}
        r = requests.get(GEOCODE_URL, params=params)
        if r.status_code >= 400:
            raise RuntimeError(f'ORS geocode failed ({r.status_code}): {r.text}')
        data = r.json()
        features = data.get('features') or []
        if not features:
            raise ValueError('Geocode failed for %s' % address)
        coords = features[0]['geometry']['coordinates']
        # ORS returns [lon, lat]
        latlon = (coords[1], coords[0])
        cache[address] = [latlon[0], latlon[1]]
        self._save_cache()
        return latlon

    def get_route(self, start_coord, end_coord):
        headers = {'Authorization': self.api_key, 'Content-Type': 'application/json'}
        body = {
            'coordinates': [[float(start_coord[1]), float(start_coord[0])], [float(end_coord[1]), float(end_coord[0])]],
            'instructions': False,
            'geometry': True
        }
        r = requests.post(ROUTE_URL, json=body, headers=headers)
        if r.status_code >= 400:
            raise RuntimeError(f'ORS route failed ({r.status_code}): {r.text}')
        data = r.json()
        routes = data.get('routes') or []
        if not routes:
            raise RuntimeError(f'ORS route returned no routes: {data}')
        route = routes[0]
        summary = route['summary']
        geometry = route.get('geometry')
        geom = geometry
        return {
            'distance': summary['distance'],
            'geometry': geom
        }
