"""Mapa Leaflet con selección por clic (componente Streamlit sin dependencias extra)."""
from pathlib import Path

import streamlit.components.v1 as components

mapa_selector = components.declare_component("mapa_selector", path=str(Path(__file__).parent))
