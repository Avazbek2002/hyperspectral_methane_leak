# 🛰️ Uzbekistan Methane Leak Monitor

[![Python](https://img.shields.io/badge/Python-3.9+-blue.svg?style=flat-square&logo=python&logoColor=white)](https://www.python.org/)
[![Streamlit](https://img.shields.io/badge/Streamlit-1.32+-red.svg?style=flat-square&logo=streamlit&logoColor=white)](https://streamlit.io/)
[![Google Earth Engine](https://img.shields.io/badge/Google_Earth_Engine-Active-green.svg?style=flat-square&logo=google&logoColor=white)](https://earthengine.google.com/)
[![License](https://img.shields.io/badge/License-MIT-purple.svg?style=flat-square)](https://opensource.org/licenses/MIT)

A high-performance remote sensing dashboard designed to detect, visualize, and monitor localized methane ($CH_4$) concentration anomalies in the atmosphere over Uzbekistan. By combining Copernicus Sentinel-5P TROPOMI satellite data with spatial infrastructure GIS layers, this application detects methane anomalies (leaks/venting) and correlates them with oil/gas refineries, pipelines, and extraction fields.

---

## 🎯 Key Capabilities & Features

*   **Sentinel-5P Satellite Ingestion:** Real-time analysis of the Sentinel-5 TROPOMI (Tropospheric Monitoring Instrument) methane dataset (`COPERNICUS/S5P/OFFL/L3_CH4`).
*   **Local Background Subtraction Engine:** Isolates specific localized emission plumes/anomalies from regional atmospheric backgrounds using a spatial neighborhood filter.
*   **Custom Quality Control (QA) Masking:** Implements server-side Earth Engine filtering to discard low-quality pixels (`qa_value < 0.3`), removing scan-line artifacts and cloud-corrupted data.
*   **GIS Infrastructure Overlay:** Integrates localized oil & gas infrastructure datasets (refineries, pipelines color-coded by commodity, and fields) from the Oil and Gas Infrastructure Map (OGIM).
*   **Dynamic Temporal Time-Lapse:** Chronologically renders monthly propagation trends, dynamically burning spatial layers and date stamps onto Earth Engine-derived GIF assets.
*   **Interactive Maps:** A rich, responsive UI utilizing `folium` and custom HSL CSS styling for a dark-themed, premium visual layout.

---

## 🏗️ Architecture & Processing Pipeline

The system uses a cloud-hybrid processing architecture. Heavy geospatial calculations (spatial median calculations, neighborhood analysis, and vector-to-raster painting) are offloaded to **Google Earth Engine's server clusters**, while filtering, interactive mapping, and layout rendering are handled locally in **Streamlit**.

```mermaid
graph TD
    A[User Inputs: Date, Threshold, Layers] -->|Streamlit Sidebar| B(Query Earth Engine API)
    B --> C[Sentinel-5P Offline CH4 Collection]
    C -->|QA Filter qa_value >= 0.3| D[Filter & Temporal Median Image]
    D --> E[Compute Local Background 50km Kernel]
    D --> F[Subtract Background: Compute CH4 Delta Anomaly]
    E --> F
    F -->|Threshold Filter| G[Visualize CH4 Enhancement Layer]
    H[(OGIM v2.7 GeoPackage)] -->|GeoPandas SQL Filter| I[Local GIS Layers: Pipelines, Fields, Refineries]
    G -->|Interactive Layer| J[Folium Map & st-folium Canvas]
    I -->|Interactive Layers| J
    J --> K[Premium Dark-Themed UI Dashboard]
```

---

## 🔬 Algorithmic Overview: Local Background Subtraction

Raw column-averaged methane mixing ratios ($XCH_4$) from satellite readings include broad regional background variations due to atmospheric transport and topography. To identify **point-source leaks and venting anomalies**, we implement a **spatial neighborhood subtraction filter**:

1.  **Temporal Aggregation:** Compute the median pixel values over the selected date range to reduce instrument noise and fill cloud gaps.
2.  **Neighborhood Kernel:** Run a sliding square spatial kernel with a radius of $50\text{ km}$ ($50,000\text{ meters}$) across the aggregated image:
    $$\text{Local Background} = \text{Median}_{50\text{km}}(\text{Image})$$
3.  **Anomaly Isolation (Enhancement):** Subtract the local background from the original image to obtain the local enhancement ($\Delta CH_4$):
    $$\Delta CH_4 = \text{Image} - \text{Local Background}$$
4.  **Thresholding:** Display only enhancements that exceed the user-selected threshold (e.g., $> 5.0\text{ ppb}$), successfully highlighting local plumes over infrastructure nodes.

---

## 💻 Tech Stack

*   **Frontend & Dashboard:** [Streamlit](https://streamlit.io/) with custom HTML/CSS glassmorphic styling (Outfit typography, custom sidebar, and metric card wrappers).
*   **Earth Engine Engine:** Google Earth Engine Python API (`earthengine-api`) for scalable server-side geospatial raster processing.
*   **Geospatial Visualization:** `folium`, `geemap`, and `streamlit-folium` for high-fidelity interactive map layers.
*   **Vector Spatial Analysis:** `geopandas` for processing and querying specific layers of the `OGIM_v2.7.gpkg` database.
*   **Numerical & Temporal Analysis:** `pandas` and `numpy`.
*   **Image Processing & Stamp Overlay:** `Pillow` (PIL) for frame processing and dynamic timestamp embedding.

---

## 🚀 Setup & Installation

### Prerequisites

*   Python 3.9 or higher.
*   A **Google Earth Engine account** with service account access (recommended) or user authentication active.
*   The **OGIM database** file (`OGIM_v2.7.gpkg`) downloaded and placed in the project root directory.

### 1. Clone & Set Up Virtual Environment

```bash
# Clone the repository
git clone https://github.com/YourUsername/leak-detection.git
cd leak-detection

# Create a virtual environment
python3 -m venv .venv

# Activate virtual environment
source .venv/bin/activate  # On Windows: .venv\Scripts\activate
```

### 2. Install Dependencies

```bash
pip install -r requirements.txt
```

### 3. Add Credentials

This app expects a `credentials.json` file in the root directory. Obtain a service account key from the Google Cloud Console with the **Earth Engine API Resource Viewer/User** permissions:

1.  Create a Service Account.
2.  Create and download a JSON Private Key.
3.  Rename the downloaded file to `credentials.json` and place it in the project root folder.

### 4. Run the Application

```bash
streamlit run app.py
```

---

## 🛡️ Security Best Practices

> [!WARNING]
> **Never commit your `credentials.json` or personal API keys to GitHub.** 
> Ensure `credentials.json` and your virtual environment folder (`.venv`) are added to your `.gitignore` file before pushing code to a public repository.

A standard `.gitignore` template is provided below:
```text
# Credentials & Keys
credentials.json
*.gpkg

# Environments
.venv/
venv/
ENV/

# Python caching
__pycache__/
*.py[cod]
```

---

## 📈 Portfolio Showcase Value

This project highlights several key competencies for engineering and data science roles:
*   **Cloud Geospatial Architecture:** Demonstrates integration with Google Earth Engine for cloud-native parallel processing of gigabytes of satellite imagery.
*   **Signal Processing & Filtering:** Showcases the ability to design spatial-temporal filters to extract clean signal anomalies from noisy background data.
*   **GIS Database Optimization:** Integrates massive local databases (like the 3GB OGIM GeoPackage) efficiently using selective SQLite queries through GeoPandas.
*   **User-Centric UI Design:** Reflects attention to detail with premium dark-themed design systems, custom fonts, visual hierarchy, and responsive layouts.
