"""Shared settings for the FES Aragón 3D pipeline.

World coordinates are metres on a local plane centred on the campus:
x = east, y = north (Blender, Z up). three.js uses x = east, y = up, z = -north.
"""
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
TEX = ROOT / "textures"
MODELS = ROOT / "models"

# Campus centre (centre of the OSM campus outline, way 83589558)
LAT0 = 19.4748027
LON0 = -99.0432446
CAMPUS_WAY = 83589558

KX = 111320.0 * math.cos(math.radians(LAT0))  # metres per degree of longitude
KY = 110574.0                                  # metres per degree of latitude

# Extent of the modelled area (campus plus a ring of the surrounding blocks)
XMIN, XMAX = -560.0, 560.0
YMIN, YMAX = -420.0, 420.0


def to_xy(lat, lon):
    return ((lon - LON0) * KX, (lat - LAT0) * KY)


def to_latlon(x, y):
    return (LAT0 + y / KY, LON0 + x / KX)


def bounds_latlon(margin=0.0):
    s, w = to_latlon(XMIN - margin, YMIN - margin)
    n, e = to_latlon(XMAX + margin, YMAX + margin)
    return s, w, n, e
