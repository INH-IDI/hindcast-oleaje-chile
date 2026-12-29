"""Selección del punto costero: buscador y mapa sincronizados, con control de cobertura de la malla."""

import math

import pandas as pd
import streamlit as st

from transfer_lib.mesh_interpolator import TransferMatrixDB

from .mapa_selector import mapa_selector

CATEGORIAS = {"Puerto": "Puerto", "Nodo_Interes": "Nodo de interés", "Caleta_DOP": "Caleta / obra",
              "Golfo_Arauco_KMZ": "Golfo de Arauco"}


def clasificar_sitios(db: TransferMatrixDB, sitios: pd.DataFrame) -> pd.DataFrame:
    """Agrega nombre legible y cobertura ('dentro' | 'borde' | 'fuera') a cada sitio."""
    df = sitios.reset_index(drop=True).copy()
    df["etiqueta"] = df["name"].astype(str).str.replace("_", " ").str.strip()
    df["cobertura"] = [db.coverage(x, y)[0] for x, y in zip(df["lon"], df["lat"])]
    return df


def _fijar(db: TransferMatrixDB, lon: float, lat: float, nombre: str, indice=None):
    """Único lugar que cambia el punto: el buscador y el mapa quedan sincronizados."""
    estado, km = db.coverage(lon, lat)
    if estado == "fuera":
        st.session_state["rechazo"] = (
            f"Ese punto está a {km:,.0f} km de la malla del modelo: no hay resultado válido ahí. "
            "Se mantiene el punto anterior."
        )
        st.session_state["buscador"] = st.session_state["punto"]["indice"]
        return
    st.session_state["punto"] = dict(lon=lon, lat=lat, nombre=nombre, indice=indice, cobertura=estado, km=km)
    st.session_state["buscador"] = indice


def _fijar_sitio(db: TransferMatrixDB, sitios: pd.DataFrame, i: int):
    s = sitios.loc[i]
    _fijar(db, float(s["lon"]), float(s["lat"]), s["etiqueta"], int(i))


def _leer_clic(db: TransferMatrixDB, sitios: pd.DataFrame):
    """Procesa el último clic. Lo que llega del navegador no es confiable: se valida."""
    clic = st.session_state.get("mapa")
    if not isinstance(clic, dict) or clic.get("id") == st.session_state.get("clic_visto"):
        return
    st.session_state["clic_visto"] = clic.get("id")
    indice = clic.get("indice")
    if isinstance(indice, int) and indice in sitios.index:
        _fijar_sitio(db, sitios, indice)
        return
    try:
        lon, lat = float(clic["lon"]), float(clic["lat"])
    except (KeyError, TypeError, ValueError):
        return
    if math.isfinite(lon) and math.isfinite(lat) and abs(lon) <= 360 and abs(lat) <= 90:
        _fijar(db, lon, lat, "Punto libre")


def iniciar_seleccion(db: TransferMatrixDB, sitios: pd.DataFrame, predeterminado: str):
    """Llamar antes de crear widgets. `predeterminado`: inicio del nombre del sitio inicial."""
    if "punto" not in st.session_state:
        validos = sitios[sitios["cobertura"] != "fuera"]
        coincide = validos.index[validos["name"].str.lower().str.startswith(predeterminado.lower())]
        _fijar_sitio(db, sitios, int(coincide[0] if len(coincide) else validos.index[0]))
    _leer_clic(db, sitios)


def panel_seleccion(db: TransferMatrixDB, sitios: pd.DataFrame):
    """Dibuja el buscador y reserva el lugar del mapa. Devuelve el contenedor para `dibujar_mapa`."""
    def al_buscar():
        i = st.session_state["buscador"]
        if i is not None:
            _fijar_sitio(db, sitios, i)

    st.selectbox(
        "Busque un sitio o haga clic en el mapa",
        sitios.index[sitios["cobertura"] != "fuera"].tolist(),
        key="buscador", on_change=al_buscar, placeholder="Punto libre elegido en el mapa",
        format_func=lambda i: f"{sitios.at[i, 'etiqueta']} · "
                              f"{CATEGORIAS.get(sitios.at[i, 'category'], sitios.at[i, 'category'])}",
    )
    with st.expander("Ingresar coordenadas"):
        with st.form("coordenadas", border=False):
            c1, c2, c3 = st.columns([2, 2, 1], vertical_alignment="bottom")
            c1.number_input("Latitud", -45.0, -17.7, -33.0, 0.01, format="%.4f", key="coord_lat")
            c2.number_input("Longitud", -76.2, -70.0, -71.7, 0.01, format="%.4f", key="coord_lon")
            c3.form_submit_button("Ir", on_click=lambda: _fijar(
                db, st.session_state["coord_lon"], st.session_state["coord_lat"], "Punto libre"))
    # Contenedor fijo: si el mapa cambiara de posición se recargaría y perdería el zoom.
    return st.container()


def avisar_rechazo():
    """Va en la columna de resultados para no desplazar el mapa bajo el cursor."""
    if "rechazo" in st.session_state:
        st.warning(st.session_state.pop("rechazo"))


def lista_boyas(ap_db, res) -> list:
    pesos = dict(zip(res.buoy_info["buoy_names"], res.weights_mean))
    return [dict(nombre=str(n).replace("_", " "), lon=float(x), lat=float(y), peso=float(pesos.get(n, 0)))
            for n, x, y in zip(ap_db.names, ap_db.lons, ap_db.lats)]


def dibujar_mapa(hueco, sitios: pd.DataFrame, boyas: list, alto: int = 640):
    punto = st.session_state["punto"]
    # Los sitios sin cobertura van primero para quedar debajo de los demás.
    orden = sitios.assign(_k=sitios["cobertura"] != "fuera").sort_values("_k", kind="stable")
    with hueco:
        mapa_selector(
            sitios=[dict(indice=int(i), etiqueta=s.etiqueta, categoria=s.category, lon=float(s.lon),
                         lat=float(s.lat), cobertura=s.cobertura) for i, s in zip(orden.index, orden.itertuples())],
            boyas=boyas, seleccion={k: punto[k] for k in ("lon", "lat", "nombre")}, alto=alto,
            key="mapa", default=None,
        )


def titulo_punto(res):
    punto = st.session_state["punto"]
    st.markdown(f"#### {punto['nombre']}")
    st.caption(f"{punto['lat']:.4f}°, {punto['lon']:.4f}° · profundidad en malla {res.depth:.0f} m")
    if punto["cobertura"] == "borde":
        st.info(f"Punto fuera de la malla, a {punto['km']:.1f} km: se usan los tres nodos más cercanos.")
