"""Non-LLM CLI.  Examples:
python cli.py --city "Anna Nagar, Chennai" -c gyms -c "jewellery shops" -r 3000
python cli.py --coords 13.0827,80.2707 -c restaurants
python cli.py --here -c gyms
"""
import argparse
import core

p = argparse.ArgumentParser()
g = p.add_mutually_exclusive_group(required=True)
g.add_argument("--city"); g.add_argument("--coords"); g.add_argument("--here", action="store_true")
p.add_argument("-c", "--category", action="append", required=True)
p.add_argument("-r", "--radius", type=int, default=5000, help="metres (max 50000)")
p.add_argument("-n", "--max", type=int, default=40, help="per category")
p.add_argument("-o", "--out", default="businesses")
a = p.parse_args()

if a.city: lat, lng, label = core.geocode(a.city)
elif a.coords: lat, lng = map(float, a.coords.split(",")); label = a.coords
else: lat, lng, label = core.ip_location()

print(f"Searching near {label} ({lat:.4f}, {lng:.4f})")
df = core.collect(a.category, lat, lng, a.radius, a.max)
paths = core.save_all(df, a.out)
print(df.head(10).to_string(index=False))
print(f"\n{len(df)} businesses saved:", *paths.values())