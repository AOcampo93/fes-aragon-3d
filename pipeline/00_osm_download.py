"""Download every OpenStreetMap element (nodes, ways, relations with tags and geometry)
inside the model's bounding box into data/osm_raw.json.

Public Overpass servers fail often under load (502, 504, timeouts), so the query is
retried across several mirrors with a growing pause between rounds.
"""
import json
import time
import urllib.parse
import urllib.request

from common import DATA

BBOX = (19.4709, -99.0487, 19.4787, -99.0378)  # south, west, north, east
QUERY = f"""[out:json][timeout:120];
(
  nwr({BBOX[0]},{BBOX[1]},{BBOX[2]},{BBOX[3]});
);
out tags geom;
"""
ENDPOINTS = (
    "https://overpass-api.de/api/interpreter",
    "https://maps.mail.ru/osm/tools/overpass/api/interpreter",
    "https://overpass.private.coffee/api/interpreter",
)
HEADERS = {"User-Agent": "fes-aragon-3d-pipeline/1.0"}


def fetch():
    body = urllib.parse.urlencode({"data": QUERY}).encode()
    for attempt in range(1, 6):
        for url in ENDPOINTS:
            try:
                req = urllib.request.Request(url, data=body, headers=HEADERS)
                raw = urllib.request.urlopen(req, timeout=150).read()
                data = json.loads(raw)
                if data.get("elements"):
                    print("OK", url)
                    return data
            except Exception as err:  # noqa: BLE001 - any failure means: try the next mirror
                print("fail", url, err)
        time.sleep(attempt * 8)
    raise SystemExit("Overpass did not answer; try again later.")


DATA.mkdir(exist_ok=True)
data = fetch()
(DATA / "osm_raw.json").write_text(json.dumps(data))
print(len(data["elements"]), "elements ->", DATA / "osm_raw.json")
