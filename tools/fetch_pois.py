#!/usr/bin/env python3
"""
Places for the map from OpenStreetMap (Overpass API): malls, hospitals, schools and
colleges, and named employment areas (industrial / commercial land use), around the city.

Usage: python3 fetch_pois.py --refs refs.json --out pois.json
Data © OpenStreetMap contributors, ODbL. https://www.openstreetmap.org/copyright
"""
import argparse, datetime as dt, json, sys, time, urllib.parse, urllib.request

ENDPOINTS = ["https://overpass-api.de/api/interpreter", "https://overpass.private.coffee/api/interpreter"]

def query(q):
    body = urllib.parse.urlencode({"data": q}).encode()
    for k in range(6):
        url = ENDPOINTS[k % len(ENDPOINTS)]
        try:
            req = urllib.request.Request(url, data=body, headers={"User-Agent": "bus-map/1.0 (github.com/avikerimov/bus-map)"})
            with urllib.request.urlopen(req, timeout=300) as r:
                return json.loads(r.read())
        except Exception as e:
            print("retry", k + 1, url, e, file=sys.stderr, flush=True)
            time.sleep(20 * (k + 1))
    raise SystemExit("overpass failed")

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--refs", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--margin", type=float, default=0.03)
    a = ap.parse_args()
    b = json.load(open(a.refs))["box"]
    m = a.margin
    bbox = f'{b["lat__greater_or_equal"] - m},{b["lon__greater_or_equal"] - m},{b["lat__lower_or_equal"] + m},{b["lon__lower_or_equal"] + m}'
    q = f"""[out:json][timeout:240];
(
  nwr["shop"="mall"]({bbox});
  nwr["amenity"="hospital"]({bbox});
  nwr["amenity"~"^(school|college|university)$"]({bbox});
  way["landuse"~"^(industrial|commercial)$"]["name"]({bbox});
  relation["landuse"~"^(industrial|commercial)$"]["name"]({bbox});
);
out center tags;"""
    j = query(q)
    out, seen = [], set()
    for e in j.get("elements", []):
        t = e.get("tags", {})
        lat = e.get("lat") or (e.get("center") or {}).get("lat")
        lon = e.get("lon") or (e.get("center") or {}).get("lon")
        if lat is None or lon is None:
            continue
        name = t.get("name:he") or t.get("name") or ""
        if t.get("shop") == "mall":
            cat = "mall"
        elif t.get("amenity") == "hospital":
            cat = "hospital"
        elif t.get("amenity") in ("school", "college", "university"):
            cat = "school"
        elif t.get("landuse") in ("industrial", "commercial"):
            cat = "work"
        else:
            continue
        if not name and cat != "school":
            continue
        key = (cat, name, round(lat, 3), round(lon, 3))
        if key in seen:
            continue
        seen.add(key)
        out.append([round(lat, 6), round(lon, 6), name, cat])
    out.sort(key=lambda p: (p[3], p[2]))
    json.dump(dict(updated=dt.date.today().isoformat(), source="OpenStreetMap contributors (ODbL), via Overpass API", pois=out),
              open(a.out, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    from collections import Counter
    print("pois:", len(out), dict(Counter(p[3] for p in out)), file=sys.stderr)

if __name__ == "__main__":
    main()
