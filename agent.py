"""Agent mode: Claude plans the work and calls tools (geocode, search, export).
Example: python agent.py "gyms and jewellery shops within 3 km of T Nagar, Chennai"
"""
import json, sys
import anthropic
import pandas as pd
import core

MODEL = "claude-sonnet-4-6"
client = anthropic.Anthropic()
STATE = {"frames": []}

TOOLS = [
    {"name": "geocode", "description": "Convert a place name/address/city to lat,lng.",
     "input_schema": {"type": "object", "properties": {"address": {"type": "string"}},
                      "required": ["address"]}},
    {"name": "get_current_location", "description": "Approximate current location of the user (IP based).",
     "input_schema": {"type": "object", "properties": {}}},
    {"name": "search_businesses",
     "description": "Search Google Maps for one business category near a coordinate. Results are stored; "
                    "returns a short summary. Call once per category.",
     "input_schema": {"type": "object", "properties": {
         "category": {"type": "string", "description": "e.g. 'gyms', 'jewellery shops'"},
         "lat": {"type": "number"}, "lng": {"type": "number"},
         "radius_m": {"type": "integer", "default": 5000},
         "max_results": {"type": "integer", "default": 40}},
         "required": ["category", "lat", "lng"]}},
    {"name": "export_results", "description": "Write all collected results to xlsx/csv/json. Call last.",
     "input_schema": {"type": "object", "properties": {"base_name": {"type": "string"}}}},
]


def run_tool(name: str, args: dict) -> str:
    try:
        if name == "geocode":
            lat, lng, addr = core.geocode(args["address"])
            return json.dumps({"lat": lat, "lng": lng, "address": addr})
        if name == "get_current_location":
            lat, lng, label = core.ip_location()
            return json.dumps({"lat": lat, "lng": lng, "label": label})
        if name == "search_businesses":
            rows = core.search_category(args["category"], args["lat"], args["lng"],
                                        args.get("radius_m", 5000), args.get("max_results", 40))
            STATE["frames"].append(pd.DataFrame(rows))
            top = sorted([r for r in rows if r["Rating"]], key=lambda r: -r["Rating"])[:3]
            return json.dumps({"found": len(rows),
                               "top_rated": [(r["Business Name"], r["Rating"]) for r in top]})
        if name == "export_results":
            if not STATE["frames"]:
                return "Nothing to export yet."
            df = pd.concat(STATE["frames"]).drop_duplicates(["place_id", "Category"])
            df = df.drop(columns="place_id")[core.COLUMNS]
            paths = core.save_all(df, args.get("base_name") or "businesses")
            return json.dumps({k: str(v) for k, v in paths.items()})
    except Exception as e:  # let the model see and recover from errors
        return f"ERROR: {e}"
    return "Unknown tool"


def run_agent(request: str) -> str:
    msgs = [{"role": "user", "content": request}]
    system = ("You collect local business data from Google Maps. Resolve the location (use "
              "get_current_location if the user says 'near me'), search each requested category, "
              "then export_results, then summarise briefly.")
    while True:
        r = client.messages.create(model=MODEL, max_tokens=1500, system=system,
                                   tools=TOOLS, messages=msgs)
        msgs.append({"role": "assistant", "content": r.content})
        if r.stop_reason != "tool_use":
            return "".join(b.text for b in r.content if b.type == "text")
        results = [{"type": "tool_result", "tool_use_id": b.id,
                    "content": run_tool(b.name, b.input)}
                   for b in r.content if b.type == "tool_use"]
        msgs.append({"role": "user", "content": results})


if __name__ == "__main__":
    print(run_agent(" ".join(sys.argv[1:]) or "gyms and restaurants near me"))