from math import radians, sin, cos, atan2, sqrt


def haversine(a, b):
    # a and b are (lat, lon)
    lat1, lon1 = a
    lat2, lon2 = b
    R = 3958.8  # miles
    phi1 = radians(lat1)
    phi2 = radians(lat2)
    dphi = radians(lat2 - lat1)
    dlambda = radians(lon2 - lon1)
    x = sin(dphi / 2) ** 2 + cos(phi1) * cos(phi2) * sin(dlambda / 2) ** 2
    c = 2 * atan2(sqrt(x), sqrt(1 - x))
    return R * c
