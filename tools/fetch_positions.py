#!/usr/bin/env python3
"""
Recorded bus positions (SIRI) for one day, from Hasadna's Open Bus Stride API,
for the bus lines in the map's data.json, inside the map's box.

Usage: python3 fetch_positions.py --data data.json --date 2026-12-22 --out positions/
Writes positions/2026-12-22.json:
  {"date":..., "rides":[[line_index, variant_index, t0, [dt...], [dlat...], [dlon...]], ...]}
  t0 = seconds after local midnight of the first point, dt = seconds between points,
  lat/lon in 1e-5 degrees, first value absolute, then differences.
Source: https://open-bus-stride-api.hasadna.org.il (Hasadna, the Public Knowledge Workshop)
"""
import argparse, datetime as dt, json, os, sys, time, urllib.request, urllib.parse
from collections import defaultdict
from zoneinfo import ZoneInfo

API = "https://open-bus-stride-api.hasadna.org.il/siri_vehicle_locations/list"
TZ = ZoneInfo("Asia/Jerusalem")
PAGE = 10000

def get(params, tries=5):
    url = API + "?" + urllib.parse.urlencode(params)
    for k in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "bus-map/1.0"}), timeout=300) as r:
                return json.loads(r.read())
        except Exception as e:
            print("retry", k + 1, e, file=sys.stderr, flush=True)
            time.sleep(10 * (k + 1))
    raise SystemExit("failed: " + url)

def refs_box(D, m=0.02):
    la = [s[0] for s in D["stops"] if s[5] >= 0]; lo = [s[1] for s in D["stops"] if s[5] >= 0]
    return dict(lat__greater_or_equal=round(min(la) - m, 4), lat__lower_or_equal=round(max(la) + m, 4),
                lon__greater_or_equal=round(min(lo) - m, 4), lon__lower_or_equal=round(max(lo) + m, 4))

def write_refs(data_path, out_path):
    D = json.load(open(data_path, encoding="utf-8"))
    refs = {v["route_id"]: [li, vi] for li, L in enumerate(D["lines"]) for vi, v in enumerate(L["variants"])}
    json.dump(dict(built=D["built"], box=refs_box(D), refs=refs), open(out_path, "w"), separators=(",", ":"))

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", required=True)
    ap.add_argument("--date", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--workers", type=int, default=2)
    a = ap.parse_args()
    D = json.load(open(a.data, encoding="utf-8"))
    if "refs" in D:          # refs.json: route ids and box only (what the repo keeps)
        ref = {int(k): tuple(v) for k, v in D["refs"].items()}
        box = D["box"]
    else:                    # the map's full data.json
        ref = {}
        for li, L in enumerate(D["lines"]):
            for vi, v in enumerate(L["variants"]):
                ref[int(v["route_id"])] = (li, vi)
        box = refs_box(D)
    day = dt.date.fromisoformat(a.date)
    mid = dt.datetime(day.year, day.month, day.day, tzinfo=TZ)
    rides = defaultdict(list)
    n_all = 0
    def window(k):
        t1 = (mid + dt.timedelta(minutes=10 * k)).astimezone(dt.timezone.utc)
        t2 = t1 + dt.timedelta(minutes=10)
        got, off = [], 0
        while True:
            rows = get(dict(limit=PAGE, offset=off, recorded_at_time_from=t1.isoformat(), recorded_at_time_to=t2.isoformat(), **box))
            got += rows
            if len(rows) < PAGE:
                return got
            off += PAGE
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(a.workers) as ex:
        for k, rows in enumerate(ex.map(window, range(144))):
            n_all += len(rows)
            for r in rows:
                lv = ref.get(r.get("siri_route__line_ref"))
                if not lv or r.get("lat") is None:
                    continue
                t = dt.datetime.fromisoformat(r["recorded_at_time"]).astimezone(TZ)
                sec = int((t - mid).total_seconds())
                rides[(r["siri_ride__id"], lv)].append((sec, round(r["lat"] * 1e5), round(r["lon"] * 1e5)))
            if k % 12 == 11:
                print(a.date, f"{(k + 1) // 6:02d}h rows so far {n_all} rides {len(rides)}", file=sys.stderr, flush=True)
    out = []
    pts = 0
    for (rid, (li, vi)), ps in rides.items():
        ps = sorted(set(ps))
        if len(ps) < 2:
            continue
        dts, dla, dlo = [], [], []
        prev = None
        for s, x, y in ps:
            if prev is None:
                dla.append(x); dlo.append(y)
            else:
                dts.append(s - prev[0]); dla.append(x - prev[1]); dlo.append(y - prev[2])
            prev = (s, x, y)
        out.append([li, vi, ps[0][0], dts, dla, dlo])
        pts += len(ps)
    out.sort(key=lambda r: r[2])
    os.makedirs(a.out, exist_ok=True)
    path = os.path.join(a.out, a.date + ".json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(dict(date=a.date, source="Hasadna Open Bus Stride (SIRI)", rides=out), f, separators=(",", ":"))
    print(f"{a.date}: rows in box {n_all}, rides {len(out)}, points {pts}, file {os.path.getsize(path)//1024} KB", file=sys.stderr)

if __name__ == "__main__":
    main()
