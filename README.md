# Fuel Route API

Simple Django + DRF service that computes an OpenRouteService route and recommends cost-effective fuel stops.

Prereqs:
- Python 3.10+
- pip install -r requirements.txt
- Set environment variable `ORS_API_KEY` with your OpenRouteService API key.

Run (development):

```bash
python manage.py migrate
python manage.py runserver
```

Endpoint:
- POST /api/route/ with JSON {"start": "New York, NY", "end": "Los Angeles, CA"}

Notes:
- Uses OpenRouteService geocode and directions (up to 3 API calls: 2 geocodes + 1 route).
- Fuel dataset is loaded from the provided `fuel-prices-for-be-assessment.csv` in the workspace (cached in memory).
- Greedy optimization selects cheapest station within next 500 miles and within 20 miles lateral radius.

Fuel Data Source:

- The fuel prices are sourced from the provided dataset `fuel-prices-for-be-assessment.csv` (placed in the workspace root or `data/` folder). The service loads this file into memory at startup for efficient lookup. The code expects columns named `latitude`, `longitude`, and `price` (falls back to `lat`/`lon` if needed).

How the file is used:

- `FuelService` looks for `c:\Users\Shobhit Raj\Documents\Projects\Django\fuel-prices-for-be-assessment.csv` first, then `data/fuel-prices-for-be-assessment.csv`, then `data/fuel_data.csv` as a fallback. If the CSV provides `latitude`/`longitude` and `price` fields those are used directly.

- If latitude/longitude are not present, the loader aggregates prices at the city level (one record per `City,State`) and stores prices in memory. Coordinates for cities are approximated using a built-in `CITY_COORDS` map for major cities. Additional city coordinates are resolved lazily and cached in memory only when needed during route processing to avoid mass geocoding.

Optimization explanation:

- **Greedy strategy**: At each step the algorithm selects the cheapest fuel station that is reachable within the vehicle's maximum range (500 miles) and within the lateral radius along the route. It purchases the gallons needed to reach that station. This minimizes cost locally and performs well for constraint-based route planning where purchase quantity and station prices are the main objective.

Performance optimizations:

- **One routing API call**: If the client provides coordinates (or if addresses are cached), only the directions API is called. Geocoding is avoided or cached to minimize external calls.
- **Lazy cached geocoding (no mass lookups)**: Station coordinates are approximated at the city level. A small set of common city coordinates is included; additional city coordinates are resolved lazily and cached in memory only when needed during route processing. This avoids thousands of upfront geocode requests.
- **In-memory fuel dataset**: The CSV is loaded once and cached in `FuelService` for O(1) repeated lookups.
- **Efficient math**: Distance calculations use the haversine formula; no heavy spatial libraries required.
- **No repeated external calls**: Only minimal ORS usage; all station matching and optimization are local computations.

Design Decisions:

- Fuel data is aggregated at the city level for efficiency and to avoid heavy external lookups.
- Coordinates are approximated using a predefined `CITY_COORDS` map for major cities. Additional city coordinates can be resolved lazily (disabled by default) and cached in memory when explicitly enabled.
- To ensure fast response times and minimal external API usage, lazy geocoding is disabled by default; the optimizer only considers stations with known coordinates. This keeps the API deterministic and avoids rate-limit/timeouts during demos.
- Stations are processed deterministically (sorted by `state`, then `city`) to produce repeatable results.
