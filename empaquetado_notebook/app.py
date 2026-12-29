"""
Oleaje en la costa de Chile: pronóstico NOAA WW3, histórico Atlas UV y reanálisis ERA5.

Ejecución:
  streamlit run app.py
"""

import os
import re
import sys
import tempfile
from datetime import date, timedelta
from pathlib import Path

import pandas as pd
import streamlit as st

APP_DIR = Path(__file__).resolve().parent
if str(APP_DIR) not in sys.path:
    sys.path.insert(0, str(APP_DIR))

from componentes.graficos import (  # noqa: E402
    grafico_series, pestana_boyas, pestana_malla, pestana_rosas, pestana_transferencia, rumbo,
)
from componentes.puntos import (  # noqa: E402
    avisar_rechazo, clasificar_sitios, dibujar_mapa, iniciar_seleccion, lista_boyas, panel_seleccion, titulo_punto,
)
from transfer_lib import (  # noqa: E402
    ERA5WaveClient,
    TransferMatrixDB,
    WaveHindcastEngine,
    WeightingConfig,
    load_coastal_sites,
    resolve_era5_credentials,
    save_cdsapirc,
)

ZONA_CHILE = "America/Santiago"
PRONOSTICO, HISTORICO, ERA5 = "Pronóstico", "Histórico 1980–2015", "Reanálisis ERA5"
CDS_WEB = "https://cds.climate.copernicus.eu"

st.set_page_config(page_title="Oleaje Chile", page_icon="🌊", layout="wide", initial_sidebar_state="collapsed")


# ---------------------------------------------------------------- datos
@st.cache_resource(show_spinner="Cargando malla SWAN…")
def cargar_transferencia() -> TransferMatrixDB:
    candidatos = [
        os.getenv("OLEAJE_TRANSFER_NC"),
        APP_DIR / "data" / "matriz_transferencia_chile.nc",
        APP_DIR.parent / "trabajo_swan" / "matrices" / "matriz_transferencia_chile.nc",
    ]
    return TransferMatrixDB(next((Path(c) for c in candidatos if c and Path(c).exists()), candidatos[-1]))


@st.cache_data
def cargar_sitios() -> pd.DataFrame:
    return clasificar_sitios(cargar_transferencia(), load_coastal_sites())


@st.cache_resource(show_spinner="Cargando histórico…")
def motor_historico(grilla: str) -> WaveHindcastEngine:
    return WaveHindcastEngine(buoy_mode=grilla, mode="hindcast", transfer_db=cargar_transferencia())


@st.cache_resource(ttl=1800, max_entries=4, show_spinner="Consultando pronóstico NOAA…")
def motor_pronostico(grilla: str, version: int) -> WaveHindcastEngine:
    """`version` cambia al pulsar Actualizar: fuerza una descarga nueva."""
    return WaveHindcastEngine(
        buoy_mode=grilla, mode="forecast", force_refresh_forecast=version > 0, transfer_db=cargar_transferencia()
    )


@st.cache_resource(max_entries=4, show_spinner="Leyendo ERA5…")
def motor_era5(grilla: str, inicio: str, fin: str, paso: int, version: int) -> WaveHindcastEngine:
    """Solo se llama con el rango ya en caché: aquí nunca se descarga ni se usa el token."""
    db = ERA5WaveClient().get_era5_data(grilla, inicio, fin, paso)
    return WaveHindcastEngine(buoy_mode=grilla, mode="era5", deepwater_db=db, transfer_db=cargar_transferencia())


# ---------------------------------------------------------------- controles
def ajustes_avanzados(modo: str) -> dict:
    with st.sidebar:
        st.header("Ajustes avanzados")
        st.caption("Los valores por defecto son los recomendados.")
        a = dict(grilla=st.selectbox(
            "Boyas de aguas profundas", ["1deg", "uv14"],
            format_func={"1deg": "28 boyas, cada 1°", "uv14": "14 nodos Atlas UV"}.get))
        ponderacion = st.selectbox("Ponderación", ["dist_dir", "idw", "nearest"], format_func={
            "dist_dir": "Distancia + dirección", "idw": "Solo distancia", "nearest": "Boya más cercana"}.get)
        a["cfg"] = WeightingConfig(
            mode=ponderacion,
            max_buoys=st.slider("Boyas cercanas (K)", 1, 6, 4),
            dir_gamma=st.slider("Sensibilidad direccional (γ)", 0.0, 0.95, 0.85, 0.05),
            dir_power=st.slider("Exponente direccional (β)", 1.0, 4.0, 2.0, 0.5),
            dist_power=st.slider("Exponente de distancia (p)", 1.0, 4.0, 2.0, 0.5),
        )
        # NOAA solo entrega Tp y una dirección; los demás periodos serían factores fijos de Tp.
        a["periodo"] = "Tp" if modo == PRONOSTICO else st.selectbox("Periodo de entrada", ["Tp", "Tm", "Tz", "Te"])
        a["direccion"] = "Dm" if modo != HISTORICO else st.selectbox(
            "Dirección de entrada", ["Dm", "Dp"], format_func={"Dm": "Media (Dm)", "Dp": "Peak (Dp)"}.get)
        a["paso"] = st.selectbox("Resolución de salida", [1, 3], format_func="Cada {} h".format)
    return a


def preparar_pronostico(grilla: str):
    c1, c2, c3 = st.columns([3, 3, 3], vertical_alignment="bottom")
    horas = c1.selectbox("Horizonte", [0, 24, 48, 72, 120], format_func=lambda h: f"{h} horas" if h else "Completo")
    c2.toggle("Hora de Chile continental", value=True, key="hora_local")
    if c3.button("Actualizar pronóstico"):
        st.session_state["version_noaa"] = st.session_state.get("version_noaa", 0) + 1
    motor = motor_pronostico(grilla, st.session_state.get("version_noaa", 0))
    db, ahora = motor.ap_db, pd.Timestamp.now(tz="UTC").tz_localize(None)
    creado = pd.Timestamp(db.metadata["created_at"]).tz_convert(ZONA_CHILE)
    if db.timestamps[-1] < ahora:
        st.error(f"Pronóstico vencido: se descargó el {creado:%d-%m-%Y %H:%M} y ya terminó. No lo use para operar.")
    elif db.metadata.get("warning"):
        st.warning(f"No se pudo actualizar desde NOAA. Se muestra la descarga del {creado:%d-%m-%Y %H:%M}.")
    if db.metadata.get("warning"):
        print(db.metadata["warning"], file=sys.stderr)
    fin = ahora + pd.Timedelta(hours=horas) if horas and db.timestamps[-1] >= ahora else db.timestamps[-1]
    return motor, str(db.timestamps[0]), str(min(fin, db.timestamps[-1]))


def preparar_historico(grilla: str):
    a, b = st.slider("Años", 1980, 2015, (2010, 2015))
    return motor_historico(grilla), f"{a}-01-01", f"{b}-12-31 23:59:59"


def credenciales_era5():
    """Muestra el estado de la cuenta. El token nunca se devuelve al navegador."""
    creds = resolve_era5_credentials()
    if creds.is_configured:
        st.caption("Cuenta Copernicus configurada en este equipo.")
        return None
    st.warning("Falta su cuenta Copernicus CDS para descargar.")
    st.markdown(
        f"1. Cree una cuenta gratuita en [Copernicus CDS]({CDS_WEB}).\n"
        f"2. Acepte la licencia de [ERA5]({CDS_WEB}/datasets/reanalysis-era5-single-levels).\n"
        "3. Copie el token de su perfil y péguelo aquí."
    )
    token = st.text_input("Token personal", type="password").strip()
    # Solo se ofrece si no hay cuenta: así nadie puede reemplazar una ya guardada.
    if st.button("Guardar en este equipo", disabled=not token):
        save_cdsapirc(key=token)
        st.rerun()
    return token or None


def preparar_era5_archivo(grilla: str):
    archivo = st.file_uploader("Archivo ERA5 (.nc o .zip)", type=["nc", "zip"])
    if archivo is None:
        st.info("Suba un archivo ERA5 para ver resultados.")
        return None
    firma = (archivo.file_id, grilla)
    if st.session_state.get("era5_firma") != firma:
        with tempfile.TemporaryDirectory() as carpeta:
            ruta = Path(carpeta) / "era5_subido"
            ruta.write_bytes(archivo.getbuffer())
            st.session_state["era5_db"] = ERA5WaveClient().load_from_local_netcdf(ruta, buoy_mode=grilla)
        st.session_state["era5_firma"] = firma
    db = st.session_state["era5_db"]
    motor = WaveHindcastEngine(buoy_mode=grilla, mode="era5", deepwater_db=db, transfer_db=cargar_transferencia())
    return motor, str(db.timestamps[0]), str(db.timestamps[-1])


def preparar_era5(grilla: str):
    if st.radio("Origen", ["Copernicus CDS", "Archivo propio"], horizontal=True) == "Archivo propio":
        return preparar_era5_archivo(grilla)

    cliente = ERA5WaveClient()
    en_cache = cliente.list_cached_ranges(grilla)
    maximo = pd.Timestamp.now(tz="UTC").date() - timedelta(days=6)
    if en_cache:
        ini, fin = (pd.Timestamp(en_cache[-1][k]).date() for k in ("start", "end"))
    else:
        ini, fin = date(2024, 1, 1), date(2024, 1, 31)
    c1, c2, c3 = st.columns(3)
    ini = c1.date_input("Desde", ini, date(1940, 1, 1), maximo, format="DD-MM-YYYY", key=f"era5_ini_{grilla}")
    fin = c2.date_input("Hasta", min(fin, maximo), date(1940, 1, 1), maximo, format="DD-MM-YYYY", key=f"era5_fin_{grilla}")
    paso = c3.selectbox("Resolución de descarga", [1, 3], format_func="Cada {} h".format)
    if fin < ini:
        st.error("La fecha «Hasta» es anterior a «Desde».")
        return None

    _, faltan = cliente.check_cache_coverage(grilla, str(ini), str(fin), paso)
    if faltan:
        st.info(f"Faltan {len(faltan)} mes(es) por descargar. Copernicus puede tardar desde minutos hasta horas en cola.")
        if en_cache:
            meses = ", ".join(f"{e['month']:02d}-{e['year']} ({e['step_hours']} h)" for e in en_cache[-14:])
            st.caption(f"Ya descargados: {meses}")
        token = credenciales_era5()
        listo = bool(token) or resolve_era5_credentials().is_configured
        if not st.button("Descargar de Copernicus", type="primary", disabled=not listo):
            return None
        with st.status("Descargando ERA5…", expanded=True) as estado:
            ERA5WaveClient(cds_key=token).get_era5_data(
                grilla, str(ini), str(fin), paso,
                progress_callback=lambda msg, frac: estado.write(f"{frac:.0%} · {msg}"))
            estado.update(label="Descarga completa", state="complete", expanded=False)
        st.session_state["version_era5"] = st.session_state.get("version_era5", 0) + 1
    motor = motor_era5(grilla, str(ini), str(fin), paso, st.session_state.get("version_era5", 0))
    return motor, str(ini), f"{fin} 23:59:59"


PREPARAR = {PRONOSTICO: preparar_pronostico, HISTORICO: preparar_historico, ERA5: preparar_era5}


# ---------------------------------------------------------------- resultados
def mostrar_resultado(res, modo: str, periodo: str):
    ts = res.timeseries
    ahora = pd.Timestamp.now(tz="UTC").tz_localize(None)
    ts["Hora"], marca = ts["DateTime"], ahora
    if modo == PRONOSTICO and st.session_state.get("hora_local"):
        ts["Hora"] = ts["DateTime"].dt.tz_localize("UTC").dt.tz_convert(ZONA_CHILE).dt.tz_localize(None)
        marca = ahora.tz_localize("UTC").tz_convert(ZONA_CHILE).tz_localize(None)
    vigente = modo == PRONOSTICO and ts["DateTime"].iloc[-1] >= ahora

    titulo_punto(res)
    m = st.columns(4)
    if vigente:
        f = ts.loc[(ts["DateTime"] - ahora).abs().idxmin()]
        futuro = ts[ts["DateTime"] >= ahora]
        pico = futuro.loc[futuro["Hm0_AS"].idxmax()]
        m[0].metric("Hm0 ahora", f"{f['Hm0_AS']:.1f} m")
        m[1].metric("Tp ahora", f"{f['Tp_AS']:.0f} s")
        m[2].metric("Viene del", f"{rumbo(f['Dir_AS'])} ({f['Dir_AS']:.0f}°)")
        m[3].metric("Máximo previsto", f"{pico['Hm0_AS']:.1f} m")
        m[3].caption(f"{pico['Hora']:%d-%m %H:%M}")
    elif modo != PRONOSTICO:
        e = res.summary_stats
        for col, (t, v) in zip(m, [("Hm0 medio", f"{e['Hm0_AS_mean']:.2f} m"), ("Hm0 P99", f"{e['Hm0_AS_p99']:.2f} m"),
                                   ("Hm0 máximo", f"{e['Hm0_AS_max']:.2f} m"), ("Tp medio", f"{e['Tp_mean']:.1f} s")]):
            col.metric(t, v)
    st.plotly_chart(grafico_series(ts, periodo, marca if vigente else None), key="series")


def mostrar_detalle(res, motor, cfg, modo: str):
    ts = res.timeseries
    pestanas = st.tabs(["Datos y descarga", "Rosas de oleaje", "Boyas y pesos", "Transferencia", "Malla local"])
    with pestanas[0]:
        prefijo = {PRONOSTICO: "pronostico", HISTORICO: "historico_UV", ERA5: "ERA5"}[modo]
        sitio = re.sub(r"\W+", "_", st.session_state["punto"]["nombre"]).strip("_")
        st.download_button(
            "Descargar CSV (hora UTC)", ts.drop(columns="Hora").to_csv(index=False).encode("utf-8"), mime="text/csv",
            file_name=f"{prefijo}_{sitio}_{ts['DateTime'].iloc[0]:%Y%m%d}_{ts['DateTime'].iloc[-1]:%Y%m%d}.csv",
        )
        if modo == PRONOSTICO:
            tabla = ts[["Hora", "Hm0_AS", "Tp_AS", "Dir_AS", "Ka_eff", "Hm0_AP", "Dir_AP"]].round(2)
            tabla.columns = ["Hora", "Hm0 costa (m)", "Tp (s)", "Dir. costa (°)", "Ka", "Hm0 prof. (m)", "Dir. prof. (°)"]
            st.dataframe(tabla, hide_index=True)
        st.caption(f"Fuente: {getattr(motor.ap_db, 'metadata', {}).get('source', 'Atlas de Oleaje UV')}")
    with pestanas[1]:
        pestana_rosas(ts)
    with pestanas[2]:
        pestana_boyas(res, motor.ap_db, cfg)
    with pestanas[3]:
        pestana_transferencia(res)
    with pestanas[4]:
        pestana_malla(res, motor.transfer_db)


def main():
    db, sitios = cargar_transferencia(), cargar_sitios()
    iniciar_seleccion(db, sitios, "valparai")

    c_logo, c_titulo, c_modo = st.columns([1, 5, 6], vertical_alignment="center")
    c_logo.image(str(APP_DIR / "assets" / "INH.png"), width=80)
    c_titulo.markdown("### Oleaje en la costa de Chile")
    modo = c_modo.radio("Modo", list(PREPARAR), horizontal=True, label_visibility="collapsed")
    ajustes = ajustes_avanzados(modo)

    c_mapa, c_datos = st.columns([5, 6], gap="medium")
    with c_mapa:
        hueco_mapa = panel_seleccion(db, sitios)

    res, boyas = None, []
    with c_datos:
        avisar_rechazo()
        try:
            preparado = PREPARAR[modo](ajustes["grilla"])
            if preparado:
                motor, inicio, fin = preparado
                punto = st.session_state["punto"]
                res = motor.run_simulation(
                    lon=punto["lon"], lat=punto["lat"], site_name=punto["nombre"], start_date=inicio, end_date=fin,
                    period_var=ajustes["periodo"], dir_var=ajustes["direccion"], weighting_config=ajustes["cfg"],
                    dt_hours=ajustes["paso"],
                )
        except Exception as err:
            st.error(f"No se pudieron cargar los datos: {err}")
        if res is not None:
            boyas = lista_boyas(motor.ap_db, res)
            mostrar_resultado(res, modo, ajustes["periodo"])

    dibujar_mapa(hueco_mapa, sitios, boyas)
    if res is not None:
        mostrar_detalle(res, motor, ajustes["cfg"], modo)
    st.caption(
        "Aproximaciones numéricas (SWAN chile_250k con NOAA WW3, Atlas UV o ERA5) que pueden diferir de las "
        "condiciones reales. Uso bajo su propio riesgo; el Instituto Nacional de Hidráulica no responde por "
        "decisiones operacionales, de navegación o daños derivados."
    )


if __name__ == "__main__":
    main()
