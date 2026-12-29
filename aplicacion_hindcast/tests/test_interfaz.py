"""Pruebas de la interfaz, de la vigencia del pronóstico y de los controles de seguridad."""

import os
import stat
import sys
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

APP_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP_DIR))

from streamlit.testing.v1 import AppTest  # noqa: E402

from transfer_lib import ERA5WaveClient, NOAAWaveForecastClient, save_cdsapirc, validate_cds_url  # noqa: E402
from transfer_lib import era5_engine, forecast_engine, load_buoy_catalog  # noqa: E402
from transfer_lib.era5_engine import DeepWaterERA5DB  # noqa: E402
from transfer_lib.forecast_engine import DeepWaterForecastDB  # noqa: E402


def _db(clase, tiempos, **meta):
    b = load_buoy_catalog("1deg")
    forma = (len(b), len(tiempos))
    datos = {v: np.full(forma, x, dtype=np.float32) for v, x in
             dict(Hm0=2.0, Tp=12.0, Tm=10.0, Tz=9.0, Te=11.0, Dm=230.0, Dp=230.0, s=10.0).items()}
    return clase(b["id"], b["lat"], b["lon"], b["name"].tolist(), tiempos, datos, meta)


def _pronostico(carpeta, inicio, creado, tz=None):
    db = _db(DeepWaterForecastDB, pd.date_range(inicio, periods=41, freq="3h", tz=tz), created_at=creado.isoformat())
    db.save_npz(Path(carpeta) / "forecast_latest_1deg.npz")
    return db


@pytest.fixture
def ahora():
    return pd.Timestamp.now(tz="UTC").floor("h")


@pytest.fixture
def app(tmp_path, monkeypatch, ahora):
    """App sin red ni cuenta: cachés temporales con datos sintéticos."""
    monkeypatch.setattr(forecast_engine, "DEFAULT_CACHE_DIR", tmp_path)
    monkeypatch.setattr(era5_engine, "DEFAULT_ERA5_CACHE_DIR", tmp_path)
    monkeypatch.setenv("CDSAPI_RC", str(tmp_path / "sin_cuenta"))
    monkeypatch.delenv("CDSAPI_KEY", raising=False)
    _pronostico(tmp_path, ahora.tz_localize(None), ahora)
    _db(DeepWaterERA5DB, pd.date_range("2024-01-01", "2024-01-31 23:00", freq="1h")).save_npz(
        tmp_path / "era5_1deg_2024_01_1h.npz")
    import streamlit as st
    st.cache_resource.clear()
    yield AppTest.from_file(str(APP_DIR / "app.py"), default_timeout=60)
    st.cache_resource.clear()


# ---------------------------------------------------------------- interfaz
def _sin_errores(at):
    assert not at.exception and not at.error, [e.value for e in at.error] + [e.value for e in at.exception]


def test_los_tres_modos_funcionan(app):
    at = app.run()
    _sin_errores(at)
    assert "Hm0 ahora" in [m.label for m in at.metric]
    for modo in ("Histórico 1980–2015", "Reanálisis ERA5"):
        at.radio[0].set_value(modo).run()
        _sin_errores(at)
        assert "Hm0 P99" in [m.label for m in at.metric]


def test_sitios_sin_cobertura_no_se_pueden_elegir(app):
    at = app.run()
    opciones = at.selectbox(key="buscador").options
    assert not any("Hanga Roa" in o for o in opciones)
    assert len(opciones) == 25 + 57 + 158 + 116


@pytest.mark.parametrize("clic", [
    {"id": 1, "lon": -70.65, "lat": -33.45},             # Santiago
    {"id": 2, "lon": "x", "lat": None},
    {"id": 3, "lon": float("nan"), "lat": -33.0},
    {"id": 4, "indice": 10**9},
    "basura",
])
def test_clic_invalido_mantiene_el_punto(app, clic):
    at = app.run()
    previo = dict(at.session_state["punto"])
    at.session_state["mapa"] = clic
    at.run()
    _sin_errores(at)
    assert at.session_state["punto"] == previo


def test_clic_en_el_mar_cambia_el_punto(app):
    at = app.run()
    at.session_state["mapa"] = {"id": 9, "lon": -71.75, "lat": -33.0, "nombre": "<b>x</b>"}
    at.run()
    _sin_errores(at)
    assert at.session_state["punto"]["lon"] == -71.75
    assert at.session_state["punto"]["nombre"] == "Punto libre"  # el texto del navegador no se usa


def test_era5_sin_cuenta_no_descarga(app):
    at = app.run()
    at.radio[0].set_value("Reanálisis ERA5").run()
    at.date_input[0].set_value(pd.Timestamp("2023-12-01").date()).run()
    _sin_errores(at)
    boton = next(b for b in at.button if b.label.startswith("Descargar de Copernicus"))
    assert boton.disabled and not at.metric


# ---------------------------------------------------------------- vigencia
def test_cache_copiado_no_parece_nuevo(tmp_path, ahora):
    """El archivo es de recién, pero su contenido se descargó hace 10 h."""
    _pronostico(tmp_path, ahora.tz_localize(None), ahora - pd.Timedelta(hours=10))
    assert not NOAAWaveForecastClient(tmp_path).is_cache_valid("1deg")
    _pronostico(tmp_path, ahora.tz_localize(None), ahora - pd.Timedelta(hours=1))
    assert NOAAWaveForecastClient(tmp_path).is_cache_valid("1deg")


def test_tiempos_siempre_sin_zona(tmp_path, ahora):
    assert _pronostico(tmp_path, ahora.tz_localize(None), ahora, tz="UTC").timestamps.tz is None


def test_pronostico_vencido_se_avisa(app, tmp_path, monkeypatch, ahora):
    viejo = ahora - pd.Timedelta(days=30)
    _pronostico(tmp_path, viejo.tz_localize(None), viejo)
    monkeypatch.setattr(NOAAWaveForecastClient, "download_from_erddap",
                        lambda *a, **k: (_ for _ in ()).throw(RuntimeError("sin red")))
    at = app.run()
    assert "vencido" in at.error[0].value
    assert "Hm0 ahora" not in [m.label for m in at.metric]


# ---------------------------------------------------------------- seguridad
@pytest.mark.parametrize("url", [
    "http://cds.climate.copernicus.eu/api", "https://atacante.cl/api", "https://copernicus.eu.atacante.cl",
    "https://xcopernicus.eu/api", "https://cds.climate.copernicus.eu@atacante.cl/api", "file:///etc/passwd", "",
])
def test_el_token_solo_viaja_a_copernicus(url, tmp_path):
    with pytest.raises(ValueError):
        validate_cds_url(url)
    if url:
        with pytest.raises(ValueError):
            ERA5WaveClient(cds_url=url, cds_key="secreto", cache_dir=tmp_path).get_era5_data()


@pytest.mark.skipif(os.name == "nt", reason="permisos POSIX")
def test_credenciales_solo_legibles_por_el_usuario(tmp_path):
    rc = tmp_path / "rc"
    rc.write_text("viejo")
    rc.chmod(0o644)
    save_cdsapirc("token", rc_path=rc)
    assert stat.S_IMODE(rc.stat().st_mode) == 0o600
    with pytest.raises(ValueError):
        save_cdsapirc("a\nurl: https://atacante.cl", rc_path=rc)


def test_zip_enorme_o_con_rutas_externas(tmp_path, monkeypatch):
    z = tmp_path / "a.zip"
    with zipfile.ZipFile(z, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("../../fuera.nc", b"0" * 5000)
    with pytest.raises(Exception):
        era5_engine.parse_era5_netcdf_to_db(z)
    assert not (tmp_path.parent.parent / "fuera.nc").exists()
    monkeypatch.setattr(era5_engine, "MAX_ZIP_BYTES", 1000)
    with pytest.raises(ValueError, match="2 GB"):
        era5_engine.parse_era5_netcdf_to_db(z)
