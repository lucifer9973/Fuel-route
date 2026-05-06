from api.utils.distance_utils import haversine


class OptimizationService:
    def __init__(self, fuel_service, mpg=10, max_range_miles=500, lateral_radius_km=20, max_lateral_radius_km=250):
        self.fuel_service = fuel_service
        self.mpg = mpg
        self.max_range = max_range_miles
        self.range_buffer = 1.2  # Allow 20% buffer beyond nominal range for feasibility
        self.lateral_radius_km = lateral_radius_km
        self.lateral_radius_miles = lateral_radius_km * 0.621371
        self.max_lateral_radius_km = max_lateral_radius_km
        self.max_lateral_radius_miles = max_lateral_radius_km * 0.621371
        self.tank_capacity = 50  # Standard vehicle tank capacity in gallons
        self.max_lateral_deviation = 150  # Max allowed lateral deviation from route in miles (city-level tolerance)

        # By default we do NOT geocode stations en-masse. The optimizer will only consider stations
        # with known coordinates (from CITY_COORDS or prior cache). This keeps external API usage low.
        self.allow_geocode = False

    def optimize(self, route_points, start_coord=None, end_coord=None):
        # route_points: list of (lat, lon)
        warning_message = None
        if not route_points:
            warning_message = 'Unable to decode route geometry into points.'
            return [], warning_message

        # Compute start and end from route_points if not provided
        if start_coord is None:
            start_coord = route_points[0]
        if end_coord is None:
            end_coord = route_points[-1]

        # compute cumulative distances along route
        cum = [0.0]
        for i in range(1, len(route_points)):
            d = haversine(route_points[i - 1], route_points[i])
            cum.append(cum[-1] + d)

        total_distance = cum[-1]
        straight_line_distance = haversine(start_coord, end_coord)

        # precompute station info: nearest route index and cumulative distance
        stations = self.fuel_service.load_fuel_data()
        station_infos = []
        # Only include stations with resolvable coordinates (either in CITY_COORDS or cached);
        # avoid geocoding all cities up-front.
        for s in stations:
            lat = s.get('lat')
            lon = s.get('lon')
            if lat is None or lon is None:
                coords = self.fuel_service.get_city_coords(s.get('city'), s.get('state'), allow_geocode=self.allow_geocode)
                if coords:
                    lat, lon = coords
                    # persist resolved coords back onto the station dict for downstream use
                    s['lat'] = lat
                    s['lon'] = lon
                else:
                    # skip this station — we don't want to geocode every city
                    continue

            # find nearest route point
            best_idx = 0
            best_latlon_dist = float('inf')
            for idx, rp in enumerate(route_points):
                dlatlon = haversine((lat, lon), rp)
                if dlatlon < best_latlon_dist:
                    best_latlon_dist = dlatlon
                    best_idx = idx

            # Calculate directness: how much does this station deviate from the straight line?
            # Lower is better (station is on/near the direct route)
            dist_to_end = haversine((lat, lon), end_coord)
            dist_from_start_to_station = haversine(start_coord, (lat, lon))
            # Ideally: dist_from_start + dist_to_end ≈ straight_line_distance
            # Deviation = actual path - ideal path
            detour_distance = (dist_from_start_to_station + dist_to_end) - straight_line_distance
            detour_distance = max(0, detour_distance)  # Can't be negative

            station_infos.append({
                'station': s,
                'route_idx': best_idx,
                'route_distance': cum[best_idx],
                'lateral_distance': best_latlon_dist,
                'detour_distance': detour_distance,
            })

        station_infos.sort(key=lambda si: si['route_distance'])

        # greedy selection with directional constraints and realistic fuel model
        stops = []
        current_pos = 0.0
        current_fuel = self.tank_capacity  # Start with full tank
        buffered_range = self.max_range * self.range_buffer
        
        # if destination within range, no stop needed
        while current_pos + self.max_range < total_distance:
            # Constrain to the route corridor; expand only within a bounded max corridor.
            corridor_miles = self.lateral_radius_miles
            candidates = []
            while corridor_miles <= self.max_lateral_radius_miles and not candidates:
                candidates = [
                    si for si in station_infos
                    if (
                        si['route_distance'] > current_pos  # Strictly forward progress only
                        and si['route_distance'] <= current_pos + buffered_range
                        and si['lateral_distance'] <= corridor_miles
                        and si['lateral_distance'] <= self.max_lateral_deviation  # Enforce strict directional constraint
                    )
                ]
                corridor_miles *= 2
            
            if not candidates:
                # Smart fallback: pick the closest forward station with reasonable directness
                forward_stations = [
                    si for si in station_infos
                    if si['route_distance'] > current_pos
                    and si['lateral_distance'] <= self.max_lateral_deviation
                ]
                if not forward_stations:
                    # No acceptable stations ahead (staying on-route)
                    break
                # Pick the one closest to current position
                best = min(forward_stations, key=lambda x: x['route_distance'] - current_pos)
            else:
                # Prefer the CLOSEST reasonable stop on the route, not the farthest
                # Sort by distance, then apply scoring to rank nearby candidates
                candidates.sort(key=lambda x: x['route_distance'])
                
                # Group candidates into "nearby" (within 100 miles) and "farther"
                nearest_distance = candidates[0]['route_distance']
                nearby_candidates = [c for c in candidates if c['route_distance'] <= nearest_distance + 100]
                
                if nearby_candidates:
                    # Choose best among nearby candidates
                    def score_station(si):
                        detour = si['detour_distance']
                        price = float(si['station']['price'])
                        
                        # For nearby candidates, prioritize directness and price
                        directness_score = max(0, 1.0 - (detour / 400.0))
                        price_score = price / 5.0
                        
                        combined = (0.7 * directness_score - 0.3 * price_score)
                        return combined
                    
                    best = max(nearby_candidates, key=score_station)
                else:
                    # Fallback to nearest if all are far
                    best = candidates[0]
            
            # Realistic fuel refilling logic
            segment_miles = best['route_distance'] - current_pos
            gallons_needed_for_segment = segment_miles / self.mpg
            
            # At each stop, refuel based on distance to next segment
            # Longer distances = bigger refill (closer to full tank)
            # Shorter distances = smaller refill (just top off)
            if gallons_needed_for_segment >= self.tank_capacity * 0.8:
                # Long segment ahead: refill to near-full
                gallons_refilled = self.tank_capacity - 2  # Account for starting nearly empty
            elif gallons_needed_for_segment >= self.tank_capacity * 0.5:
                # Medium segment: refill to 3/4 tank
                gallons_refilled = self.tank_capacity * 0.75
            else:
                # Short segment: partial refill
                gallons_refilled = min(self.tank_capacity, max(15, gallons_needed_for_segment * 1.2))
            
            gallons_refilled = round(gallons_refilled, 2)
            
            dist_from_start = round(best['route_distance'], 2)
            price = round(float(best['station']['price']), 3)
            cost = round(gallons_refilled * price, 2)
            
            # Sanity check: gallons refilled should not exceed tank capacity
            if gallons_refilled > self.tank_capacity * 1.2:
                break
            # Skip incomplete/null stations (prevents empty/null stop bug)
            station_city = (best['station'].get('city') or '').strip()
            # Skip if no city or invalid distance (prevents null/empty stop bug)
            if not station_city or dist_from_start is None or dist_from_start <= 0:
                # advance position to avoid infinite loop and skip this candidate
                current_pos = best['route_distance']
                continue

            stops.append({
                'city': station_city,
                'state': best['station'].get('state') or '',
                'price': price,
                'location': best['station'].get('name') or f"{best['station']['lat']:.4f},{best['station']['lon']:.4f}",
                'price_per_gallon': price,
                'distance_from_start': dist_from_start,
                'gallons': gallons_refilled,
                'cost': cost,
                'lat': best['station'].get('lat'),
                'lon': best['station'].get('lon'),
                'route_index': best.get('route_idx'),
            })
            
            current_pos = best['route_distance']

        # If there is remaining distance from last stop to destination, we may need fuel at last stop to reach destination;
        # if we ended loop because no station found and current_pos + max_range < total_distance, we cannot reach destination.
        if current_pos + self.max_range < total_distance:
            # Cannot reach destination with available stations — return a warning separate from stops
            warning_message = 'Unable to find reachable fuel stops to complete route with given range.'

        return stops, warning_message
