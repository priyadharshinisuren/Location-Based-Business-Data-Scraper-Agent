"""Streamlit UI:  streamlit run app.py"""
import io
import pandas as pd
import streamlit as st
import core

st.set_page_config(page_title="Location-Based Business Data Scraper Agent", page_icon="📍", layout="wide")
st.title("📍 Location-Based Business Data Scraper Agent")
st.caption("Business data and ratings from Google Maps .")

with st.sidebar:
    mode = st.radio("Location", ["City", "Live location"])
    lat = lng = None; label = ""
    if mode == "City":
        q = st.text_input("City", "Kanchipuram, Tamil Nadu, India", placeholder="Enter a city or address")
        if q: label = q
    
    else:
        from streamlit_js_eval import get_geolocation
        loc = get_geolocation()  # browser asks permission
        if loc and "coords" in loc:
            lat, lng = loc["coords"]["latitude"], loc["coords"]["longitude"]
            label = f"your location ({lat:.4f}, {lng:.4f})"
            st.success(label)
        else:
            st.info("Allow location access in your browser…")

    cats = st.multiselect("Categories",
        ["gyms", "jewellery shops", "restaurants", "cafes", "pharmacies", "salons",
         "supermarkets", "hospitals", "hotels", "bakeries"], ["gyms", "jewellery shops"])
    extra = st.text_input("Custom categories (comma separated)")
    radius = st.slider("Radius (km)", 1, 50, 5)
    max_n = st.slider("Max results per category", 10, 60, 40, step=10)
    min_rating = st.slider("Minimum rating", 0.0, 5.0, 0.0, 0.1)
    go = st.button("Search", type="primary", use_container_width=True)

if go:
    categories = cats + [c.strip() for c in extra.split(",") if c.strip()]
    try:
        if mode == "City":
            lat, lng, label = core.geocode(q)
        if lat is None:
            st.error("No location yet."); st.stop()
        with st.spinner(f"Searching {len(categories)} categories near {label}…"):
            df = core.collect(categories, lat, lng, radius * 1000, max_n)
        st.session_state["df"] = df
    except Exception as e:
        st.error(str(e))

df = st.session_state.get("df")
if df is not None:
    df = df[(df["Rating"].fillna(0) >= min_rating)]
    c1, c2, c3 = st.columns(3)
    c1.metric("Businesses", len(df))
    c2.metric("Avg rating", f'{df["Rating"].mean():.2f}' if len(df) else "–")
    c3.metric("Categories", df["Category"].nunique())
    st.dataframe(df, use_container_width=True, hide_index=True,
                 column_config={"Website": st.column_config.LinkColumn(),
                                "Google Maps URL": st.column_config.LinkColumn("Map", display_text="Open")})
    mp = df.copy()
    st.download_button("⬇️ Excel", data=(lambda b: (core.to_excel(df, "_tmp.xlsx"), open("_tmp.xlsx", "rb").read())[1])(None),
                       file_name="businesses.xlsx",
                       mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    st.download_button("⬇️ CSV", df.to_csv(index=False), "businesses.csv", "text/csv")
    st.download_button("⬇️ JSON", df.to_json(orient="records", indent=2), "businesses.json")