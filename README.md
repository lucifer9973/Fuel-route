# Fuel Route API

This repository provides a small Django + DRF service that:

- Computes driving routes using OpenRouteService (ORS).
- Recommends fuel stops along the route to minimize fuel cost given vehicle constraints.

Overview
--------
The main HTTP endpoint is `POST /api/route/` which accepts JSON `{ "start": <address|lat,lon>, "end": <address|lat,lon> }` and returns a JSON response that includes:

- `distance_miles` — total route distance in miles
- `fuel_stops` — list of planned stops (city, state, price, gallons, cost, lat/lon, route_coord)
- `total_cost` — sum of all stop costs
- `route_polyline` — encoded geometry
- `route_preview` — first 20 route points for quick rendering

Quickstart
----------
Requirements:

- Python 3.10+
- Install dependencies:

```bash
python -m pip install -r requirements.txt
```

Run locally:

```bash
# from project root
python manage.py migrate
python manage.py runserver
```

Environment:

- Set your ORS API key:

```powershell
$env:ORS_API_KEY = 'your_openrouteservice_key'
```

Usage example (PowerShell):

```powershell
$body = @{ start = 'New York, NY'; end = 'Los Angeles, CA' } | ConvertTo-Json
$res = Invoke-RestMethod -Uri 'http://127.0.0.1:8000/api/route/' -Method Post -ContentType 'application/json' -Body $body
$res | ConvertTo-Json -Depth 6
```

Sample formatted output (PowerShell table):

```powershell
$res | Select-Object distance_miles,total_cost
$res.fuel_stops | Select-Object city,state,distance_from_start,gallons,price,cost,@{Name='route_lat';Expression={$_.route_coord.lat}},@{Name='route_lng';Expression={$_.route_coord.lng}} | Format-Table -AutoSize
```

Files to inspect
----------------
- `api/views/route_view.py` — orchestration of geocode, route, and optimizer (see `post()` method).
- `api/services/routing_service.py` — ORS geocode + routing wrapper and local cache.
- `api/services/fuel_service.py` — CSV loader, city aggregation, and city-coordinate mapping.
- `api/services/optimization_service.py` — optimizer logic, scoring, and stop selection.
- `api/utils/polyline_decoder.py` and `api/utils/distance_utils.py` — geometry and haversine math utilities.
- `api/tests/test_optimization_service.py` — unit tests for the optimizer.

Fuel data
---------
Place your CSV in `data/` or keep it at the workspace path `fuel-prices-for-be-assessment.csv`. If the CSV contains `latitude`, `longitude` and `price` columns, those are used directly. Otherwise the loader aggregates at the city/state level and uses an internal `CITY_COORDS` map for common cities.

Design notes
------------
- Vehicle model: default `10 mpg`, `50 gallon` tank, `500 mile` nominal range with a 20% buffer.
- The optimizer avoids mass geocoding — stations without coordinates are skipped unless a city coordinate can be resolved from the map or cache.
- Warnings (e.g., unreachable destination) are returned at the top-level `warning` field rather than in the `fuel_stops` array.

Testing
-------
Run unit tests (from project root):

```bash
python -m unittest discover -s api/tests -p 'test_*.py' -v
```

There is also a small demo script (`scripts/optimizer_demo.py`) that runs three canned scenarios and prints human-readable output.

Contributing & Next Steps
-------------------------
- Add more unit/integration tests for edge cases and CSV variations.
- Parameterize optimizer settings (tank capacity, buffer, lateral radius) via Django settings or request params.
- Add logging/metrics in `OptimizationService` for candidate counts and skip reasons.

License
-------
This project is provided as-is for demonstration and assessment purposes. No license file included — add one if you want to publish.

