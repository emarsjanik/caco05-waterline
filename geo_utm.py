#!/usr/bin/env python3
"""
UTM <-> Latitude/Longitude For The Aerial Photo And The Google Earth File
============================================================================
The DEM grids are in a UTM frame (CACO-05: EPSG:6348, NAD83(2011) / UTM 19N;
another station: GEOTIFF_EPSG, station_env.py). fetch_aerial.py needs
latitude/longitude to place web-map tiles, and dem_aerial.py needs it to
write the Google Earth file (KML is WGS 84 longitude/latitude).

HOW. pyproj when it is installed (the projection only: EPSG:6348 to its
own geographic frame, NAD83(2011) EPSG:6318); otherwise the Krueger series
of the transverse Mercator projection (Karney 2011, to n^4), which agrees
with it to well under a millimetre inside a UTM zone. Pure numpy, so the
station (Python 3.8, no pyproj, a scipy that does not import) runs it.

THE DATUM. Latitude/longitude here are in the grid's own datum
(NAD83(2011) for 6348) and are used as WGS 84 without a shift. On Cape Cod
the two differ by about 1-1.5 m (asc_to_geotiff.py's note); web maps and
Google Earth publish their imagery with errors of that size or larger, so
the shift is left out and the pages and the KMZ say so. Applying it needs
a time-dependent transformation (NAD83(2011) to ITRF2014/WGS 84 G2139) that
neither pyproj's default pipeline nor this series makes.

Supported frames: NAD83(2011) / UTM 1N-19N (6330-6348) and 59N-60N
(6328-6329), NAD83 / UTM 1N-23N (26901-26923), WGS 84 / UTM N and S
(32601-32660, 32701-32760): station_env.frame_name's list. Any other code
raises ValueError (pyproj would be needed).

    python3 geo_utm.py 420100 4638400        # prints lon, lat for EPSG:6348
"""

import math
import sys

import numpy as np

GRS80 = (6378137.0, 1 / 298.257222101)     # NAD83, NAD83(2011)
WGS84 = (6378137.0, 1 / 298.257223563)
K0 = 0.9996
E0 = 500000.0
DATUM_NOTE = ("latitude/longitude in the grid's own datum (NAD83(2011)), used as WGS 84 without a shift: "
              "about 1-1.5 m apart on Cape Cod")


def utm_zone(epsg):
    """(zone, north, ellipsoid (a, f), geographic EPSG) of a UTM EPSG code; ValueError for any other code."""
    epsg = int(epsg)
    if 6330 <= epsg <= 6348:
        return epsg - 6329, True, GRS80, 6318
    if epsg in (6328, 6329):
        return epsg - 6269, True, GRS80, 6318
    if 26901 <= epsg <= 26923:
        return epsg - 26900, True, GRS80, 4269
    if 32601 <= epsg <= 32660:
        return epsg - 32600, True, WGS84, 4326
    if 32701 <= epsg <= 32760:
        return epsg - 32700, False, WGS84, 4326
    raise ValueError(f"EPSG:{epsg} is not a UTM frame this converter knows (NAD83(2011), NAD83 or WGS 84 UTM); "
                     f"install pyproj or use one of those")


def _series(f):
    n = f / (2 - f)
    n2, n3, n4 = n * n, n ** 3, n ** 4
    A = 1 / (1 + n) * (1 + n2 / 4 + n4 / 64)
    alpha = (n / 2 - 2 * n2 / 3 + 5 * n3 / 16 + 41 * n4 / 180,
             13 * n2 / 48 - 3 * n3 / 5 + 557 * n4 / 1440,
             61 * n3 / 240 - 103 * n4 / 140,
             49561 * n4 / 161280)
    beta = (n / 2 - 2 * n2 / 3 + 37 * n3 / 96 - n4 / 360,
            n2 / 48 + n3 / 15 - 437 * n4 / 1440,
            17 * n3 / 480 - 37 * n4 / 840,
            4397 * n4 / 161280)
    delta = (2 * n - 2 * n2 / 3 - 2 * n3 + 116 * n4 / 45,
             7 * n2 / 3 - 8 * n3 / 5 - 227 * n4 / 45,
             56 * n3 / 15 - 136 * n4 / 35,
             4279 * n4 / 630)
    return n, A, alpha, beta, delta


def _pyproj(epsg, inverse):
    """A pyproj transformer between the UTM frame and its own geographic frame, or None without pyproj."""
    try:
        from pyproj import Transformer
    except Exception:
        return None
    geo = utm_zone(epsg)[3]
    src, dst = (f"EPSG:{int(epsg)}", f"EPSG:{geo}") if inverse else (f"EPSG:{geo}", f"EPSG:{int(epsg)}")
    try:
        return Transformer.from_crs(src, dst, always_xy=True)
    except Exception:
        return None


def utm_to_lonlat(E, N, epsg=6348, use_pyproj=True):
    """Easting, northing (m) in UTM frame `epsg` -> longitude, latitude (deg) in its own datum. Arrays or floats."""
    zone, north, (a, f), _ = utm_zone(epsg)
    t = _pyproj(epsg, inverse=True) if use_pyproj else None
    if t is not None:
        lon, lat = t.transform(np.asarray(E, float), np.asarray(N, float))
        return lon, lat
    n, A, _, beta, delta = _series(f)
    lon0 = math.radians(zone * 6 - 183)
    N0 = 0.0 if north else 10000000.0
    xi = (np.asarray(N, float) - N0) / (K0 * a * A)
    eta = (np.asarray(E, float) - E0) / (K0 * a * A)
    xp, ep = xi.copy(), eta.copy()
    for j, b in enumerate(beta, start=1):
        xp = xp - b * np.sin(2 * j * xi) * np.cosh(2 * j * eta)
        ep = ep - b * np.cos(2 * j * xi) * np.sinh(2 * j * eta)
    chi = np.arcsin(np.sin(xp) / np.cosh(ep))
    phi = chi.copy()
    for j, d in enumerate(delta, start=1):
        phi = phi + d * np.sin(2 * j * chi)
    lam = lon0 + np.arctan2(np.sinh(ep), np.cos(xp))
    return np.degrees(lam), np.degrees(phi)


def lonlat_to_utm(lon, lat, epsg=6348, use_pyproj=True):
    """Longitude, latitude (deg, the frame's own datum) -> easting, northing (m) in UTM frame `epsg`."""
    zone, north, (a, f), _ = utm_zone(epsg)
    t = _pyproj(epsg, inverse=False) if use_pyproj else None
    if t is not None:
        E, N = t.transform(np.asarray(lon, float), np.asarray(lat, float))
        return E, N
    n, A, alpha, _, _ = _series(f)
    lon0 = math.radians(zone * 6 - 183)
    N0 = 0.0 if north else 10000000.0
    phi = np.radians(np.asarray(lat, float))
    dlam = np.radians(np.asarray(lon, float)) - lon0
    c = 2 * math.sqrt(n) / (1 + n)
    t = np.sinh(np.arctanh(np.sin(phi)) - c * np.arctanh(c * np.sin(phi)))
    xp = np.arctan2(t, np.cos(dlam))
    ep = np.arctanh(np.sin(dlam) / np.sqrt(1 + t * t))
    xi, eta = xp.copy(), ep.copy()
    for j, al in enumerate(alpha, start=1):
        xi = xi + al * np.sin(2 * j * xp) * np.cosh(2 * j * ep)
        eta = eta + al * np.cos(2 * j * xp) * np.sinh(2 * j * ep)
    return E0 + K0 * a * A * eta, N0 + K0 * a * A * xi


def grid_convergence_deg(E, N, epsg=6348):
    """The angle (deg) from grid north to true north at (E, N): positive when true north lies to the right
    (east) of grid north on a north-up map, as west of the central meridian in the northern hemisphere
    (CACO-05: about +0.6 deg), negative when to the left."""
    lon, lat = utm_to_lonlat(E, N, epsg)
    E2, N2 = lonlat_to_utm(lon, lat + 0.001, epsg)       # a step due north
    return math.degrees(math.atan2(float(E2) - E, float(N2) - N))


def lonlat_to_mercator(lon, lat):
    """Longitude, latitude (deg) -> Web Mercator x, y (m, EPSG:3857), the tile frame of web maps."""
    R = 6378137.0
    lat = np.clip(np.asarray(lat, float), -85.05112878, 85.05112878)
    return R * np.radians(np.asarray(lon, float)), R * np.log(np.tan(np.pi / 4 + np.radians(lat) / 2))


if __name__ == "__main__":
    if len(sys.argv) not in (3, 4):
        sys.exit("usage: python3 geo_utm.py EASTING NORTHING [EPSG]   (default 6348)")
    ep = int(sys.argv[3]) if len(sys.argv) == 4 else 6348
    lo, la = utm_to_lonlat(float(sys.argv[1]), float(sys.argv[2]), ep)
    print(f"lon {float(lo):.8f}  lat {float(la):.8f}  ({DATUM_NOTE})")
