def decode_polyline(encoded):
    # Supports Google encoded polyline algorithm; returns list of (lat, lon)
    if not isinstance(encoded, str):
        # if input is already coordinates list, return as lat,lon pairs
        try:
            return [(c[1], c[0]) for c in encoded]
        except Exception:
            return []

    coords = []
    index = lat = lng = 0
    length = len(encoded)
    while index < length:
        result = shift = 0
        while True:
            b = ord(encoded[index]) - 63
            index += 1
            result |= (b & 0x1f) << shift
            shift += 5
            if b < 0x20:
                break
        dlat = ~(result >> 1) if (result & 1) else (result >> 1)
        lat += dlat

        result = shift = 0
        while True:
            b = ord(encoded[index]) - 63
            index += 1
            result |= (b & 0x1f) << shift
            shift += 5
            if b < 0x20:
                break
        dlng = ~(result >> 1) if (result & 1) else (result >> 1)
        lng += dlng

        coords.append((lat / 1e5, lng / 1e5))

    return coords


def encode_polyline(points):
    # points are (lat, lon)
    result = []
    prev_lat = 0
    prev_lng = 0

    for lat, lng in points:
        lat = int(round(lat * 1e5))
        lng = int(round(lng * 1e5))

        dlat = lat - prev_lat
        dlng = lng - prev_lng
        prev_lat = lat
        prev_lng = lng

        for value in (dlat, dlng):
            value = ~(value << 1) if value < 0 else (value << 1)
            while value >= 0x20:
                result.append(chr((0x20 | (value & 0x1F)) + 63))
                value >>= 5
            result.append(chr(value + 63))

    return ''.join(result)
