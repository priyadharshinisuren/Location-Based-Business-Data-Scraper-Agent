"""Core: geocoding, Google Places search, dedupe, export."""
import math, os, time
from pathlib import Path
import requests
import pandas as pd
from dotenv import load_dotenv

load_dotenv()
PLACES_URL = "https://places.googleapis.com/v1/places:searchText"
GEOCODE_URL = "https://maps.googleapis.com/maps/api/geocode/json"
FIELD_MASK = ",".join([
    "nextPageToken",
    "places.id", "places.displayName", "places.formattedAddress",
    "places.nationalPhoneNumber", "places.websiteUri", "places.rating",
    "places.userRatingCount", "places.googleMapsUri", "places.location",
    "places.primaryTypeDisplayName",
])
COLUMNS = ["Business Name", "Category", "Address", "Phone", "Website",
           "Rating", "Reviews", "Distance (km)", "Google Maps URL"]


def _key() -> str:
    k = os.getenv("API_KEY")
    if not k:
        raise RuntimeError("Set API_KEY in your environment or .env file")
    return k


def geocode(address: str) -> tuple[float, float, str]:
    r = requests.get(GEOCODE_URL, params={"address": address, "key": _key()}, timeout=20).json()
    if r.get("status") != "OK":
        raise ValueError(f"Could not geocode '{address}': {r.get('status')}")
    res = r["results"][0]
    loc = res["geometry"]["location"]
    return loc["lat"], loc["lng"], res["formatted_address"]


def ip_location() -> tuple[float, float, str]:
    """Approximate 'current location' for CLI use (city-level accuracy)."""
    d = requests.get("https://ipapi.co/json/", timeout=15).json()
    return d["latitude"], d["longitude"], f'{d.get("city")}, {d.get("region")}'


def _km(lat1, lon1, lat2, lon2) -> float:
    p = math.pi / 180
    a = (0.5 - math.cos((lat2 - lat1) * p) / 2
         + math.cos(lat1 * p) * math.cos(lat2 * p) * (1 - math.cos((lon2 - lon1) * p)) / 2)
    return 12742 * math.asin(math.sqrt(a))


def search_category(category: str, lat: float, lng: float,
                    radius_m: int = 5000, max_results: int = 40) -> list[dict]:
    """Search one category near a point. Pages through results (20 per page)."""
    headers = {"X-Goog-Api-Key": _key(), "X-Goog-FieldMask": FIELD_MASK,
               "Content-Type": "application/json"}
    body = {
        "textQuery": category,
        "pageSize": 20,
        "locationBias": {"circle": {"center": {"latitude": lat, "longitude": lng},
                                    "radius": float(min(radius_m, 50000))}},
    }
    rows, token = [], None
    while len(rows) < max_results:
        if token:
            body["pageToken"] = token
        resp = requests.post(PLACES_URL, json=body, headers=headers, timeout=30)
        if resp.status_code != 200:
            raise RuntimeError(f"Places API error {resp.status_code}: {resp.text[:300]}")
        data = resp.json()
        for p in data.get("places", []):
            loc = p.get("location", {})
            dist = (_km(lat, lng, loc["latitude"], loc["longitude"])
                    if loc else None)
            rows.append({
                "place_id": p.get("id"),
                "Business Name": p.get("displayName", {}).get("text"),
                "Category": category,
                "Address": p.get("formattedAddress"),
                "Phone": p.get("nationalPhoneNumber"),
                "Website": p.get("websiteUri"),
                "Rating": p.get("rating"),
                "Reviews": p.get("userRatingCount"),
                "Distance (km)": round(dist, 2) if dist is not None else None,
                "Google Maps URL": p.get("googleMapsUri"),
            })
        token = data.get("nextPageToken")
        if not token:
            break
        time.sleep(0.3)
    return rows[:max_results]


def collect(categories: list[str], lat: float, lng: float,
            radius_m: int = 5000, max_results: int = 40) -> pd.DataFrame:
    rows = []
    for c in categories:
        rows += search_category(c, lat, lng, radius_m, max_results)
    df = pd.DataFrame(rows)
    if df.empty:
        return pd.DataFrame(columns=COLUMNS)
    df = df.drop_duplicates(subset=["place_id", "Category"]).drop(columns="place_id")
    return df[COLUMNS].sort_values(["Category", "Rating"], ascending=[True, False],
                                   na_position="last").reset_index(drop=True)


def to_excel(df: pd.DataFrame, path: str | Path) -> Path:
    """All results on one sheet + one sheet per category, styled."""
    path = Path(path)
    with pd.ExcelWriter(path, engine="openpyxl") as xw:
        df.to_excel(xw, sheet_name="All", index=False)
        for cat, g in df.groupby("Category"):
            g.to_excel(xw, sheet_name=str(cat)[:31].replace("/", "-"), index=False)
        from openpyxl.styles import Font, PatternFill
        for ws in xw.book.worksheets:
            ws.freeze_panes = "A2"
            ws.auto_filter.ref = ws.dimensions
            for cell in ws[1]:
                cell.font = Font(bold=True, color="FFFFFF")
                cell.fill = PatternFill("solid", fgColor="1F4E78")
            for col in ws.columns:
                w = max(len(str(c.value or "")) for c in col)
                ws.column_dimensions[col[0].column_letter].width = min(max(w + 2, 10), 55)
    return path


def save_all(df: pd.DataFrame, base: str = "businesses") -> dict:
    out = {"xlsx": to_excel(df, f"{base}.xlsx")}
    df.to_csv(f"{base}.csv", index=False); out["csv"] = Path(f"{base}.csv")
    df.to_json(f"{base}.json", orient="records", indent=2, force_ascii=False)
    out["json"] = Path(f"{base}.json")
    return out