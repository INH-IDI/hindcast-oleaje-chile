"""Gráficos y pestañas técnicas comunes."""

import numpy as np
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import streamlit as st

from transfer_lib.buoy_weighting import MultiBuoyWeighter

AZUL, GRIS, ROJO = "#0b5fa5", "#98a4ab", "#d6293e"
RUMBOS = ["N", "NE", "E", "SE", "S", "SO", "O", "NO"]


def rumbo(grados: float) -> str:
    return RUMBOS[int((grados % 360 + 22.5) // 45) % 8]


def _base(fig, alto, **kw):
    fig.update_layout(template="plotly_white", height=alto, margin=dict(l=10, r=10, t=30, b=10), **kw)
    return fig


def grafico_series(ts: pd.DataFrame, periodo: str = "Tp", ahora=None) -> go.Figure:
    """Hm0, periodo y dirección (y nivel del mar si existe). Usa la columna 'Hora' en el eje x."""
    if f"{periodo}_AS" not in ts.columns:  # el motor no entrega Te en la costa
        periodo = "Tp"
    con_nivel = "SLR_m" in ts.columns
    titulos = ["Altura significativa Hm0 (m)", f"Periodo {periodo} (s)", "Dirección de procedencia"]
    altos = [0.5, 0.25, 0.25]
    if con_nivel:
        titulos.append("Aumento del nivel del mar (m)")
        altos = [0.4, 0.2, 0.2, 0.2]
    fig = make_subplots(rows=len(titulos), cols=1, shared_xaxes=True, vertical_spacing=0.08,
                        row_heights=altos, subplot_titles=titulos)
    puntos = dict(mode="markers", marker_size=4 if len(ts) < 2000 else 2)
    filas = [
        (1, "Hm0_AP", "Aguas profundas", GRIS, dict(mode="lines", line_width=1.5)),
        (1, "Hm0_AS", "Costa", AZUL, dict(mode="lines", line_width=2)),
        (2, f"{periodo}_AS", periodo, AZUL, dict(mode="lines", line_width=1.5)),
        (3, "Dir_AP", "Dir. profundas", GRIS, puntos),
        (3, "Dir_AS", "Dir. costa", AZUL, puntos),
    ]
    if con_nivel:
        filas.append((4, "SLR_m", "Nivel", AZUL, dict(mode="lines", line_width=2)))
    for fila, col, nombre, color, estilo in filas:
        fig.add_trace(
            go.Scattergl(x=ts["Hora"].to_numpy(), y=ts[col], name=nombre, line_color=color, marker_color=color,
                         showlegend=fila == 1, hovertemplate="%{y:.2f}", **estilo),
            row=fila, col=1,
        )
    largo = ts["Hora"].iloc[-1] - ts["Hora"].iloc[0] > pd.Timedelta(days=60)
    fig.update_xaxes(tickformat="%m-%Y" if largo else "%d-%m")
    fig.update_yaxes(rangemode="tozero", row=1, col=1)
    fig.update_yaxes(tickvals=[0, 90, 180, 270, 360], ticktext=["N", "E", "S", "O", "N"], range=[0, 360], row=3, col=1)
    if ahora is not None:
        fig.add_shape(type="line", x0=ahora, x1=ahora, y0=0, y1=1, yref="paper", line=dict(color=ROJO, dash="dot"))
        fig.add_annotation(x=ahora, y=1, yref="paper", text="ahora", showarrow=False, xanchor="left", font_color=ROJO)
    return _base(fig, 580 if con_nivel else 470, hovermode="x unified", legend=dict(orientation="h", y=1.12, x=0))


def grafico_rosa(ts: pd.DataFrame, sufijo: str, titulo: str) -> go.Figure:
    """Rosa de 24 sectores; `sufijo` es 'AS' (costa) o 'AP' (aguas profundas)."""
    hm0, sector = ts[f"Hm0_{sufijo}"], (((ts[f"Dir_{sufijo}"] % 360) + 7.5) // 15 % 24).astype(int)
    fig = go.Figure()
    for a, b, color in [(0, 1, "#c6dbef"), (1, 2, "#85b9dc"), (2, 3, "#4292c6"), (3, 4, "#1361a9"), (4, np.inf, "#08306b")]:
        n = np.bincount(sector[(hm0 >= a) & (hm0 < b)], minlength=24)
        fig.add_trace(go.Barpolar(r=100 * n / len(ts), theta=np.arange(24) * 15, marker_color=color,
                                  name=f"{a}–{b} m" if np.isfinite(b) else f"> {a} m"))
    return _base(fig, 420, title=titulo, polar=dict(
        angularaxis=dict(direction="clockwise", rotation=90, tickvals=list(range(0, 360, 45)), ticktext=RUMBOS),
        radialaxis=dict(ticksuffix="%")))


def pestana_rosas(ts):
    c1, c2 = st.columns(2)
    c1.plotly_chart(grafico_rosa(ts, "AS", "Costa"), key="rosa_as")
    c2.plotly_chart(grafico_rosa(ts, "AP", "Aguas profundas"), key="rosa_ap")


def pestana_boyas(res, ap_db, cfg):
    st.dataframe(pd.DataFrame({
        "Boya": res.buoy_info["buoy_names"],
        "Latitud (°)": res.buoy_info["lats"],
        "Longitud (°)": res.buoy_info["lons"],
        "Distancia (km)": np.round(res.buoy_info["distances_km"], 0),
        "Acimut desde el punto (°)": np.round(res.buoy_info["azimuths_deg"], 0),
        "Peso solo distancia (%)": np.round(res.buoy_info["w_dist_norm"] * 100, 1),
        "Peso medio (%)": np.round(res.weights_mean * 100, 1),
    }), hide_index=True)
    dirs = np.linspace(180, 360, 91)
    w, info = MultiBuoyWeighter(ap_db.lons, ap_db.lats, ap_db.ids, ap_db.names, cfg).compute_weights(res.lon, res.lat, dirs)
    fig = go.Figure([go.Scatter(x=dirs, y=100 * w[i], name=n) for i, n in enumerate(info["buoy_names"])])
    st.plotly_chart(_base(fig, 340, xaxis_title="Dirección en aguas profundas (°): 180 = S, 270 = O, 360 = N",
                          yaxis_title="Peso (%)"), key="pesos")


def pestana_transferencia(res):
    tf = res.local_tf
    ejes = dict(xaxis_title="Dirección en aguas profundas (°)", yaxis_title="Periodo (s)")
    c1, c2 = st.columns(2)
    c1.plotly_chart(_base(go.Figure(go.Heatmap(z=tf.ka_matrix, x=tf.directions, y=tf.periods, colorscale="Blues")),
                          380, title="Coeficiente Ka", **ejes), key="ka")
    c2.plotly_chart(_base(go.Figure(go.Heatmap(z=tf.dir_matrix, x=tf.directions, y=tf.periods, colorscale="Twilight",
                                               zmin=0, zmax=360)), 380, title="Dirección en la costa (°)", **ejes), key="dir")
    st.markdown("**Calculadora**")
    c = st.columns(4)
    hs = c[0].number_input("Hm0 profundas (m)", 0.1, 15.0, 2.5, 0.1)
    tp = c[1].number_input("Periodo (s)", 4.0, 24.0, 13.0, 0.5)
    d = c[2].number_input("Dirección profundas (°)", 180.0, 360.0, 240.0, 2.5)
    e = tf.evaluate(np.array([tp]), np.array([d]), np.array([hs]))
    c[3].metric("Hm0 en la costa", f"{e['Hm0_AS'][0]:.2f} m")
    c[3].caption(f"Ka {e['Ka'][0]:.3f} · dirección {e['Dir_AS'][0]:.0f}°")


def pestana_malla(res, db):
    for caja in (0.15, 0.45):
        m = (np.abs(db.lon - res.lon) <= caja) & (np.abs(db.lat - res.lat) <= caja)
        if m.sum() >= 30:
            break
    nodos = res.local_tf.spatial_info["node_indices"]
    fig = go.Figure([
        go.Scattergl(x=db.lon[m], y=db.lat[m], mode="markers", name="Nodos de la malla", hovertemplate="%{marker.color:.0f} m",
                     marker=dict(size=5, color=db.depth[m], colorscale="Viridis", colorbar_title="Prof. (m)")),
        go.Scattergl(x=db.lon[nodos], y=db.lat[nodos], mode="markers", name="Nodos usados",
                     text=[f"peso {w:.2f}" for w in res.local_tf.spatial_info["weights"]],
                     marker=dict(size=12, color="#e08a00", symbol="diamond")),
        go.Scattergl(x=[res.lon], y=[res.lat], mode="markers", name="Punto", marker=dict(size=13, color=ROJO)),
    ])
    st.plotly_chart(_base(fig, 520, legend=dict(orientation="h", y=1.08), xaxis_title="Longitud (°)",
                          yaxis=dict(title="Latitud (°)", scaleanchor="x", scaleratio=1.2)), key="malla")
