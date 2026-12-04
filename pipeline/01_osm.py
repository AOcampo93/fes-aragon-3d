"""Turn the OpenStreetMap download (data/osm_raw.json) into data/campus.json:
buildings with heights and facade style, ground areas by material,
the campus fence with its openings, and labels."""
import json
import random
import re

from shapely.geometry import LineString, Point, Polygon, MultiPolygon, mapping
from shapely.geometry.polygon import orient
from shapely.ops import unary_union

from common import CAMPUS_WAY, DATA, XMAX, XMIN, YMAX, YMIN, to_xy

random.seed(7)
raw = json.load(open(DATA / "osm_raw.json"))
els = raw["elements"]
CLIP = Polygon([(XMIN, YMIN), (XMAX, YMIN), (XMAX, YMAX), (XMIN, YMAX)])


def ring(geom):
    return [to_xy(p["lat"], p["lon"]) for p in geom if p]


def way_poly(e):
    pts = ring(e["geometry"])
    if len(pts) < 4:
        return None
    p = Polygon(pts)
    return p if p.is_valid else p.buffer(0)


def rel_poly(e):
    outers, inners = [], []
    for m in e.get("members", []):
        if m.get("type") != "way" or not m.get("geometry"):
            continue
        (inners if m.get("role") == "inner" else outers).append(LineString(ring(m["geometry"])))
    if not outers:
        return None
    from shapely.ops import polygonize
    outer = unary_union(list(polygonize(unary_union(outers))))
    if inners:
        inner = unary_union(list(polygonize(unary_union(inners))))
        outer = outer.difference(inner)
    return outer


campus_el = next(e for e in els if e["type"] == "way" and e["id"] == CAMPUS_WAY)
campus = way_poly(campus_el)

# ---------------------------------------------------------------- buildings
# Facade overrides for campus buildings, from public photos and the satellite view.
OVERRIDES = {
    "Teatro José Vasconcelos": dict(height=12.0, windows="none"),
    "Gimnasio de parquet": dict(height=10.0, windows="clerestory"),
    "Biblioteca Jesús Reyes Heroles": dict(levels=2, floor=4.2),
    "CIMA": dict(height=14.0, levels=3, floor=4.4, color="tan"),
    "Edificio de Actividades Deportivas": dict(height=7.0, windows="clerestory"),
    "Usos Multiples": dict(height=6.5, windows="clerestory"),
    "Enfermeria": dict(levels=1),
    "Centro Técnologico": dict(height=6.0),
}
A_BLOCK = re.compile(r"A\d{1,2}\b")  # A1 ... A12, also "A12 Posgrado Campus Fes Aragón"

member_ways = set()
for e in els:
    if e["type"] == "relation" and "building" in e.get("tags", {}):
        for m in e.get("members", []):
            if m.get("type") == "way":
                member_ways.add(m["ref"])

buildings = []
for e in els:
    t = e.get("tags", {})
    if "building" not in t or t.get("building") in ("roof",):
        continue
    if e["type"] == "way":
        if e["id"] in member_ways:
            continue
        poly = way_poly(e)
    elif e["type"] == "relation":
        poly = rel_poly(e)
    else:
        continue
    if poly is None or poly.is_empty or not poly.intersects(CLIP):
        continue
    polys = list(poly.geoms) if isinstance(poly, MultiPolygon) else [poly]
    on_campus = campus.contains(poly.representative_point())
    name = t.get("name", "")
    for p in polys:
        if p.area < 6:
            continue
        p = orient(p, 1.0)  # exterior counter-clockwise, holes clockwise
        try:
            levels = int(float(t.get("building:levels", "0")))
        except ValueError:
            levels = 0
        if on_campus:
            spec = dict(levels=levels or (1 if p.area < 150 else 2), floor=3.6, windows="bands", color="grey")
            if A_BLOCK.match(name):
                spec["levels"] = 3  # OSM says 2; the classroom blocks have a ground floor and two upper floors
            spec.update(OVERRIDES.get(name, {}))
            height = spec.get("height", spec["levels"] * spec["floor"] + 0.9)
            style = "campus"
        else:
            lv = levels or random.choices([1, 2, 3], [3, 5, 2])[0]
            spec = dict(levels=lv, floor=2.8, windows="house", color=random.randrange(8))
            height = lv * 2.8 + random.choice([0.0, 0.3, 0.6])
            style = "house"
        buildings.append(dict(
            id=f"{e['type'][0]}{e['id']}",
            name=name,
            style=style,
            levels=spec["levels"],
            floor=spec["floor"],
            height=round(height, 2),
            windows=spec["windows"],
            color=spec["color"],
            outer=[list(map(lambda v: round(v, 2), c)) for c in p.exterior.coords[:-1]],
            holes=[[list(map(lambda v: round(v, 2), c)) for c in h.coords[:-1]] for h in p.interiors],
        ))

# ---------------------------------------------------------------- ground areas
WIDTH = {"tertiary": 12, "tertiary_link": 8, "secondary": 14, "primary": 16, "residential": 8,
         "unclassified": 7, "living_street": 6, "service": 5, "pedestrian": 5, "footway": 2.5,
         "steps": 2.5, "path": 2, "cycleway": 2.5}
PAVED_DEFAULT = {"pedestrian", "footway", "steps", "path"}

areas = {"asphalt": [], "paving": [], "grass": [], "concrete": [], "pitch": []}
pitches = []
road_lines = []
for e in els:
    t = e.get("tags", {})
    if e["type"] != "way" or not e.get("geometry"):
        continue
    pts = ring(e["geometry"])
    closed = len(pts) > 3 and pts[0] == pts[-1]
    hw = t.get("highway")
    if hw in WIDTH:
        surf = t.get("surface", "")
        if surf == "asphalt":
            mat = "asphalt"
        elif surf in ("paving_stones", "sett", "cobblestone", "bricks"):
            mat = "paving"
        elif surf == "concrete":
            mat = "concrete"
        else:
            mat = "paving" if hw in PAVED_DEFAULT else "asphalt"
        if hw == "pedestrian" and closed and (t.get("area") == "yes" or Polygon(pts).area > 150):
            areas[mat].append(Polygon(pts).buffer(0))
            continue
        w = WIDTH[hw]
        if t.get("service") == "alley":
            w = 3.5
        try:
            w = float(t.get("width", w))
        except ValueError:
            pass
        line = LineString(pts)
        areas[mat].append(line.buffer(w / 2, cap_style=2 if hw not in PAVED_DEFAULT else 1, join_style=1))
        road_lines.append(dict(kind=hw, mat=mat, width=w, on_campus=campus.intersects(line),
                               pts=[[round(x, 2), round(y, 2)] for x, y in pts]))
        continue
    if not closed:
        continue
    poly = Polygon(pts).buffer(0)
    if t.get("amenity") == "parking" or t.get("parking") == "surface":
        areas["asphalt"].append(poly)
    elif t.get("leisure") == "pitch":
        pitches.append(dict(sport=t.get("sport", ""), surface=t.get("surface", ""),
                            outer=[[round(x, 2), round(y, 2)] for x, y in poly.exterior.coords[:-1]]))
    elif t.get("landuse") in ("grass", "meadow", "village_green") or t.get("leisure") in ("garden", "park"):
        areas["grass"].append(poly)

ground = {}
for k, polys in areas.items():
    u = unary_union([p for p in polys if not p.is_empty]).intersection(CLIP)
    ground[k] = mapping(u)

# ---------------------------------------------------------------- fence with openings
openings = []
boundary = campus.exterior
for r in road_lines:
    hit = boundary.intersection(LineString(r["pts"]))
    if not hit.is_empty:
        for g in getattr(hit, "geoms", [hit]):
            openings.append(Point(g.coords[0]).buffer(max(r["width"] / 2 + 1.0, 2.5)))
for e in els:
    t = e.get("tags", {})
    if e["type"] == "node" and t.get("barrier") in ("gate", "lift_gate", "entrance"):
        p = Point(to_xy(e["lat"], e["lon"]))
        if p.distance(boundary) < 6:
            openings.append(p.buffer(4.0))
fence = boundary.difference(unary_union(openings)) if openings else boundary
fence_lines = [[[round(x, 2), round(y, 2)] for x, y in g.coords] for g in getattr(fence, "geoms", [fence])]

labels = []
for b in buildings:
    if b["style"] == "campus" and b["name"]:
        c = Polygon(b["outer"]).representative_point()
        if not any(l["name"] == b["name"] for l in labels):
            labels.append(dict(name=b["name"], x=round(c.x, 1), y=round(c.y, 1), h=b["height"]))

out = dict(
    bounds=[XMIN, YMIN, XMAX, YMAX],
    campus=[[round(x, 2), round(y, 2)] for x, y in campus.exterior.coords[:-1]],
    buildings=buildings,
    ground=ground,
    pitches=pitches,
    roads=road_lines,
    fence=fence_lines,
    labels=labels,
)
json.dump(out, open(DATA / "campus.json", "w"))
nc = sum(b["style"] == "campus" for b in buildings)
print(f"buildings: {len(buildings)} ({nc} campus), roads: {len(road_lines)}, pitches: {len(pitches)}, "
      f"fence pieces: {len(fence_lines)}, openings: {len(openings)}, labels: {len(labels)}")
for k, polys in areas.items():
    print(f"  ground {k}: {len(polys)} pieces")
