import streamlit as st
import ee
import folium
from streamlit_folium import st_folium
import pandas as pd
import numpy as np
from datetime import date, timedelta
from google.oauth2 import service_account
import geopandas as gpd
import requests
import io
from PIL import Image as PILImage, ImageDraw

# ── Page config ────────────────────────────────────────────────────────────────
st.set_page_config(
    page_title="Uzbekistan Methane Monitor",
    page_icon="🛰️",
    layout="wide"
)

# Custom premium styling
st.markdown("""
    <style>
    @import url('https://fonts.googleapis.com/css2?family=Outfit:wght=300;400;600;700;800&display=swap');
    html, body, [class*="css"] { font-family: 'Outfit', sans-serif; }
    .main { background: radial-gradient(circle at top right, #0f1c3f 0%, #030712 100%); }
    div[data-testid="stSidebar"] { background-color: rgba(3, 7, 18, 0.9) !important; backdrop-filter: blur(12px); border-right: 1px solid rgba(255, 255, 255, 0.05); }
    div[data-testid="stMetric"] { background: rgba(255, 255, 255, 0.02) !important; border: 1px solid rgba(255, 255, 255, 0.06) !important; border-radius: 16px !important; padding: 20px !important; box-shadow: 0 10px 30px rgba(0, 0, 0, 0.2) !important; backdrop-filter: blur(8px) !important; }
    h1, h2, h3, .stMarkdown { color: #ffffff; }
    div.stButton > button { background: linear-gradient(135deg, #00c6ff 0%, #0072ff 100%) !important; color: white !important; border: none !important; border-radius: 10px !important; font-weight: 600 !important; padding: 0.6rem 2.5rem !important; width: 100%; }
    </style>
""", unsafe_allow_html=True)

st.title("🛰️ Uzbekistan Methane Leak Monitor")

# ── GEE Authentication ─────────────────────────────────────────────────────────
@st.cache_resource
def initialize_gee():
    try:
        import json
        with open('credentials.json', 'r') as f:
            credentials_dict = json.load(f)
        
        credentials = service_account.Credentials.from_service_account_info(
            credentials_dict,
            scopes=["https://www.googleapis.com/auth/earthengine"]
        )
        ee.Initialize(credentials=credentials, project=credentials_dict['project_id'])
        return True, "GEE initialized successfully"
    except Exception as e:
        return False, str(e)

gee_ready, gee_message = initialize_gee()

if gee_ready:
    st.sidebar.success("✅ GEE Connected")
else:
    st.sidebar.error(f"❌ GEE Failed: {gee_message}")
    st.stop()

# ── Load Infrastructure Data ──────────────────────────────────────────────────
@st.cache_resource
def load_infrastructure():
    gpkg_path = 'OGIM_v2.7.gpkg'
    infra = {}
    
    try:
        sql = "SELECT * FROM Crude_Oil_Refineries WHERE COUNTRY LIKE '%UZBEKISTAN%'"
        infra['refineries'] = gpd.read_file(gpkg_path, sql=sql)
    except Exception as e:
        infra['refineries'] = None

    try:
        sql = "SELECT * FROM Oil_Natural_Gas_Pipelines WHERE COUNTRY LIKE '%UZBEKISTAN%'"
        infra['pipelines'] = gpd.read_file(gpkg_path, sql=sql)
    except Exception as e:
        infra['pipelines'] = None

    try:
        sql = "SELECT * FROM Oil_and_Natural_Gas_Fields WHERE COUNTRY LIKE '%UZBEKISTAN%'"
        infra['fields'] = gpd.read_file(gpkg_path, sql=sql)
    except Exception as e:
        infra['fields'] = None
        
    return infra

infra_data = load_infrastructure()

# ── Sidebar Parameters ─────────────────────────────────────────────────────────
st.sidebar.header("Analysis Parameters")

date_start = st.sidebar.date_input("Start Date", value=date(2024, 1, 1))
date_end   = st.sidebar.date_input("End Date",   value=date(2024, 6, 1))

st.sidebar.subheader("Infrastructure Layers")
show_refineries = st.sidebar.checkbox("Show Refineries", value=True)
show_pipelines = st.sidebar.checkbox("Show Pipelines", value=True)
show_fields = st.sidebar.checkbox("Show Oil & Gas Fields", value=True)

st.sidebar.subheader("Visualization Settings")
threshold = st.sidebar.slider("Min Enhancement Threshold (ppb)", min_value=0.0, max_value=15.0, value=5.0, step=0.5)
max_val = st.sidebar.slider("Max Visualization Value (ppb)", min_value=10.0, max_value=50.0, value=20.0, step=1.0)

st.sidebar.subheader("Animation Settings")
enable_animation = st.sidebar.checkbox("Generate Time-Lapse Animation", value=False)
fps = st.sidebar.slider("Animation Speed (Frames Per Second)", min_value=1, max_value=5, value=2)

run_button = st.sidebar.button("Run Analysis", type="primary")

if 'has_run' not in st.session_state:
    st.session_state.has_run = False
if 'roi_size' not in st.session_state:
    st.session_state.roi_size = 0
if 'img_count' not in st.session_state:
    st.session_state.img_count = 0

if run_button:
    st.session_state.has_run = True

# ── Failsafe Copernicus Quality Control Filter ────────────────────────────────
def apply_copernicus_qa_filter(image):
    """
    Safely checks for the presence of the qa_value band.
    If present, it masks out low-quality data (qa_value < 0.5) to clear noise lines.
    If missing, it masks out the entire image layer to prevent API failures.
    """
    bands = image.bandNames()
    has_qa = bands.contains('qa_value')
    
    # Conditional logic executed entirely on Earth Engine's servers
    conditional_mask = ee.Algorithms.If(
        has_qa,
        image.select('qa_value').gte(0.3),
        ee.Image.constant(0) # Blank fallback mask
    )
    
    methane_band = image.select('CH4_column_volume_mixing_ratio_dry_air_bias_corrected')
    return methane_band.updateMask(ee.Image(conditional_mask))

# ── Core Processing Engine ─────────────────────────────────────────────────────
if st.session_state.has_run:
    try:
        # Load Country Level ROI
        uz_roi = ee.FeatureCollection("USDOS/LSIB_SIMPLE/2017").filter(ee.Filter.eq('country_na', 'Uzbekistan'))
        
        # Load Regional (Admin 1) Boundaries for Uzbekistan from FAO GAUL
        uz_regions = ee.FeatureCollection("FAO/GAUL/2015/level1").filter(ee.Filter.eq('adm0_name', 'Uzbekistan'))
        
        # Ingest collection and apply the failsafe filtering function
        methane_coll = (ee.ImageCollection("COPERNICUS/S5P/OFFL/L3_CH4")
                   .filterDate(str(date_start), str(date_end))
                   .filterBounds(uz_roi)
                   .map(apply_copernicus_qa_filter))
        
        if st.session_state.img_count == 0:
            st.session_state.img_count = methane_coll.size().getInfo()
            st.session_state.roi_size = uz_roi.size().getInfo()

        # ── Optimized Local Background Engine ──────────────────────────────────
        methane_img = methane_coll.median()
        
        local_bg = methane_img.reduceNeighborhood(
            reducer=ee.Reducer.median(),
            kernel=ee.Kernel.square(radius=50000, units="meters"),
            optimization="window"
        ).reproject(crs=methane_img.projection(), scale=10000)
        
        delta = methane_img.subtract(local_bg).clip(uz_roi)
        
        # ── Visual UI Cards ────────────────────────────────────────────────────
        st.subheader("🛰️ Analysis Results & Visualization")
        col1, col2 = st.columns(2)
        col1.metric(label="Uzbekistan Boundary Features", value=f"{st.session_state.roi_size}")
        col2.metric(label="Sentinel-5P Satellite Overpasses", value=f"{st.session_state.img_count} images")
        
        # ── Time-Lapse Animation Engine ────────────────────────────────────────
        if enable_animation:
            st.write("---")
            st.subheader("🎞️ Monthly Methane Propagation Time-Lapse")
            
            with st.spinner("Compiling clean chronological frames with assets..."):
                try:
                    start_dt = pd.to_datetime(date_start)
                    end_dt = pd.to_datetime(date_end)
                    months = pd.date_range(start=start_dt, end=end_dt, freq='MS')
                    
                    frame_list = []
                    frame_labels = []
                    
                    # Parse oil/gas facility points
                    ee_points = []
                    if infra_data.get('refineries') is not None and not infra_data['refineries'].empty:
                        for _, row in infra_data['refineries'].iterrows():
                            if row.geometry and row.geometry.geom_type == 'Point':
                                ee_points.append(ee.Feature(ee.Geometry.Point([row.geometry.x, row.geometry.y])))
                    asset_collection = ee.FeatureCollection(ee_points)
                    
                    # Paint vector layers into standalone rasters
                    region_edges = ee.Image().paint(uz_regions, 1, 1)      
                    country_edges = ee.Image().paint(uz_roi, 1, 2)         
                    facility_markers = ee.Image().paint(asset_collection, 1, 5) 
                    
                    for m_start in months:
                        m_end = m_start + pd.offsets.MonthEnd(1)
                        label_text = m_start.strftime('%b %Y')
                        
                        monthly_coll = (ee.ImageCollection("COPERNICUS/S5P/OFFL/L3_CH4")
                                       .filterDate(m_start.strftime('%Y-%m-%d'), m_end.strftime('%Y-%m-%d'))
                                       .filterBounds(uz_roi)
                                       .map(apply_copernicus_qa_filter))
                        
                        if monthly_coll.size().getInfo() > 0:
                            m_img = monthly_coll.median()
                            
                            m_local_bg = m_img.reduceNeighborhood(
                                reducer=ee.Reducer.median(),
                                kernel=ee.Kernel.square(radius=50000, units="meters"),
                                optimization="window"
                            ).reproject(crs=m_img.projection(), scale=10000)
                            
                            m_delta = m_img.subtract(m_local_bg).clip(uz_roi)
                            m_masked = m_delta.updateMask(m_delta.gt(threshold))
                            
                            visualized_layer = m_masked.visualize(
                                min=threshold,
                                max=max_val,
                                palette=["yellow", "orange", "red", "darkred"]
                            )
                            
                            final_frame = visualized_layer \
                                .blend(region_edges.visualize(palette=["#555555"])) \
                                .blend(country_edges.visualize(palette=["#ffffff"])) \
                                .blend(facility_markers.visualize(palette=["#e15759"]))
                            
                            frame_list.append(final_frame)
                            frame_labels.append(label_text)
                    
                    if len(frame_list) > 1:
                        animation_collection = ee.ImageCollection.fromImages(frame_list)
                        geo_info = uz_roi.geometry().bounds().getInfo()
                        bbox_coords = geo_info['coordinates'][0]
                        
                        video_url = animation_collection.getVideoThumbURL({
                            'dimensions': 720,
                            'region': bbox_coords,
                            'framesPerSecond': fps,
                            'crs': 'EPSG:4326',
                            'format': 'gif'
                        })
                        
                        response = requests.get(video_url)
                        gif_img = PILImage.open(io.BytesIO(response.content))
                        
                        processed_frames = []
                        frame_idx = 0
                        
                        try:
                            while True:
                                current_frame = gif_img.convert('RGBA')
                                width, height = current_frame.size
                                
                                txt_canvas = PILImage.new('RGBA', current_frame.size, (255, 255, 255, 0))
                                draw = ImageDraw.Draw(txt_canvas)
                                
                                display_date = frame_labels[min(frame_idx, len(frame_labels)-1)]
                                text_string = f" {display_date} "
                                
                                text_x = width - 130
                                text_y = 25
                                
                                draw.rectangle([text_x - 10, text_y - 5, width - 25, text_y + 25], fill=(3, 7, 18, 200))
                                draw.text((text_x, text_y), text_string, fill=(255, 255, 255, 255))
                                
                                combined = PILImage.alpha_composite(current_frame, txt_canvas)
                                processed_frames.append(combined.convert('RGB'))
                                
                                frame_idx += 1
                                gif_img.seek(gif_img.tell() + 1)
                        except EOFError:
                            pass

                        output_gif = io.BytesIO()
                        processed_frames[0].save(
                            output_gif,
                            format='GIF',
                            save_all=True,
                            append_images=processed_frames[1:],
                            duration=int(1000 / fps),
                            loop=0
                        )
                        st.image(output_gif.getvalue(), caption="Temporal Local Methane Pulse Anomaly Monitor", use_container_width=True)
                    else:
                        st.warning("⚠️ Insufficient data points passed the quality mask to build animation frames.")
                except Exception as anim_err:
                    st.error(f"Could not build stamp animation overlay: {anim_err}")

        # ── Generating Static Interactive Map Layers ──────────────────────────
        st.write("---")
        st.subheader("🗺️ Operational Infrastructure & Asset Mapping")
        
        with st.spinner("Generating Earth Engine static interactive overlay..."):
            delta_masked = delta.updateMask(delta.gt(threshold))
            delta_vis = {"min": threshold, "max": max_val, "palette": ["yellow", "orange", "red", "darkred"]}
            map_id = delta_masked.getMapId(delta_vis)
            tile_url = map_id['tile_fetcher'].url_format
        
        m = folium.Map(location=[41.3, 64.5], zoom_start=6, tiles="CartoDB positron")

        folium.TileLayer(
            tiles=tile_url,
            attr="Google Earth Engine",
            name=f"CH4 Local Anomaly (>{threshold} ppb)",
            overlay=True
        ).add_to(m)

        # Infrastructure Overlay Processing Loops
        if show_fields and infra_data.get('fields') is not None and not infra_data['fields'].empty:
            fg_fields = folium.FeatureGroup(name="Oil & Gas Fields")
            for idx, row in infra_data['fields'].iterrows():
                geom = row.geometry
                if geom is None or geom.is_empty: continue
                tooltip_html = f"<div style=\"font-family: 'Outfit', sans-serif; font-size: 12px;\"><strong>Field:</strong> {row.get('NAME', 'N/A')}</div>"
                if geom.geom_type in ['Polygon', 'MultiPolygon']:
                    folium.GeoJson(geom, style_function=lambda x: {'fillColor': '#2ca02c', 'color': '#2ca02c', 'weight': 1.5, 'fillOpacity': 0.15}, tooltip=folium.Tooltip(tooltip_html)).add_to(fg_fields)
            fg_fields.add_to(m)

        if show_pipelines and infra_data.get('pipelines') is not None and not infra_data['pipelines'].empty:
            fg_pipelines = folium.FeatureGroup(name="Pipelines")
            for idx, row in infra_data['pipelines'].iterrows():
                geom = row.geometry
                if geom is None or geom.is_empty: continue
                commodity = str(row.get('COMMODITY', '')).upper()
                color = "#00f2fe" if "GAS" in commodity else "#ffb347" if "OIL" in commodity else "#a1a8b8"
                tooltip_html = f"<div style=\"font-family: 'Outfit', sans-serif; font-size: 12px;\"><strong>Pipeline:</strong> {row.get('FAC_NAME', 'N/A')}</div>"
                folium.GeoJson(geom, style_function=lambda x, col=color: {'color': col, 'weight': 3, 'opacity': 0.85}, tooltip=folium.Tooltip(tooltip_html)).add_to(fg_pipelines)
            fg_pipelines.add_to(m)

        if show_refineries and infra_data.get('refineries') is not None and not infra_data['refineries'].empty:
            fg_refineries = folium.FeatureGroup(name="Refineries")
            for idx, row in infra_data['refineries'].iterrows():
                geom = row.geometry
                if geom is None or geom.is_empty: continue
                tooltip_html = f"<div style=\"font-family: 'Outfit', sans-serif; font-size: 12px;\"><strong>Refinery:</strong> {row.get('FAC_NAME', 'N/A')}</div>"
                if geom.geom_type == 'Point':
                    folium.CircleMarker(location=[geom.y, geom.x], radius=7, fill=True, fill_color="#e15759", color="#ffffff", weight=1.5, fill_opacity=0.9, tooltip=folium.Tooltip(tooltip_html)).add_to(fg_refineries)
            fg_refineries.add_to(m)

        folium.LayerControl().add_to(m)
        st_folium(m, use_container_width=True, height=600, key="gee_map")
        
    except Exception as e:
        st.error(f"Computation failed: {e}")
else:
    st.info("👈 Set dates and click **Run Analysis** in the sidebar to fetch and calculate satellite layers.")