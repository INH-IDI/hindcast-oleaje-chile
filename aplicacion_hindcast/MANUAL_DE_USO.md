# Manual de Uso: Sistema de Hindcasting y Forecasting de Oleaje en Chile (`transfer_lib`)

Este manual describe cómo utilizar la librería Python, la interfaz de línea de comandos (CLI) y la aplicación web interactiva para obtener series históricas (Hindcasting 1980–2015) y pronósticos operacionales en tiempo real (Forecasting NOAA WW3) de oleaje en aguas someras (AS) mediante funciones de transferencia SWAN en cualquier punto de la costa de Chile ($-17.7^\circ\text{S}$ a $-45.0^\circ\text{S}$).

---

## 1. Estructura de Archivos del Proyecto

Ruta raíz: `/home/model2/luis/oleaje_chile/superSimple/`

| Carpeta / Archivo | Descripción |
| :--- | :--- |
| `datos_ap_uv/processed/hindcast_ap_1deg_chile.nc` | Base de datos de Aguas Profundas (AP) con **28 boyas cada $1^\circ$ de latitud** ($-18^\circ\text{S}$ a $-45^\circ\text{S}$, $1980\text{–}2015$, resolución 3 h). |
| `datos_ap_uv/processed/hindcast_uv_14nodos.nc` | Base de datos oficial descargada de `oleaje.uv.cl` (**14 nodos cada $2^\circ$**, $1980\text{–}2015$). |
| `trabajo_swan/matrices/matriz_transferencia_chile.nc` | Matriz de transferencia consolidada ($9\text{ periodos} \times 37\text{ direcciones} \times 255\,521\text{ nodos}$) generada con SWAN sobre `chile_250k`. |
| `trabajo_swan/DataSet/` | Los 333 archivos `.mat` individuales de cada corrida estacionaria unitaria ($H_s = 1.0\,\text{m}$). |
| `aplicacion_hindcast/transfer_lib/` | Librería Python principal (`WaveHindcastEngine`, `TransferMatrixDB`, `MultiBuoyWeighter`, `NOAAWaveForecastClient`, `ERA5WaveClient`). |
| `aplicacion_hindcast/transfer_lib/era5_engine.py` | Cliente autenticado Copernicus CDS (`cdsapi`), caché mensual y parser NetCDF para reanálisis ERA5 (1940–presente). |
| `aplicacion_hindcast/transfer_lib/forecast_engine.py` | Cliente de descarga y procesamiento de pronósticos NOAA WW3 (ERDDAP / NOMADS). |
| `aplicacion_hindcast/assets/INH.png` | Logotipo oficial del Instituto Nacional de Hidráulica (Ministerio de Obras Públicas). |
| `aplicacion_hindcast/era5_cache/` | Directorio de caché mensual local para datos ERA5 (.npz). |
| `aplicacion_hindcast/forecast_cache/` | Directorio de caché local para series de pronóstico de aguas profundas (.npz). |
| `aplicacion_hindcast/app.py` | Aplicación web interactiva en **Streamlit + Plotly**. |
| `aplicacion_hindcast/cli.py` | Interfaz de línea de comandos (CLI) para consultas y exportación rápida. |

---

## 2. Uso de la Interfaz Gráfica Web (Streamlit)

Para iniciar la aplicación interactiva en el navegador:

```bash
streamlit run aplicacion_hindcast/app.py --server.port 8501 --server.address localhost
```

### Interfaz

**Elegir el punto (columna izquierda)**
- Haga clic en un sitio o en cualquier lugar del mar, o búsquelo por nombre. También puede ingresar coordenadas.
- Verde: dentro de la malla SWAN. Naranjo: a menos de 2 km; se usan los tres nodos más cercanos. Gris: sin cobertura (lagos, canales, fiordos, islas oceánicas); no se puede elegir.
- El botón de capas cambia el fondo (mapa, satélite, batimetría) y muestra u oculta sitios y boyas. Sin internet se ve solo el contorno de la malla.

**Elegir los datos (arriba)**
- **Pronóstico:** NOAA WW3, unos 6 días. Muestra el valor más cercano a la hora actual y el máximo previsto. Avisa si no pudo actualizar o si el pronóstico ya venció.
- **Histórico 1980–2015:** Atlas UV; elija los años.
- **Reanálisis ERA5:** desde 1940. Requiere una cuenta gratuita de Copernicus CDS (`~/.cdsapirc`, `CDSAPI_KEY` o pegar el token la primera vez) o un archivo propio (`.nc` o `.zip`, hasta 200 MB). Los meses descargados quedan en `era5_cache/`.

**Revisar y descargar (pestañas inferiores)**
- Datos y descarga (CSV en hora UTC), rosas de oleaje, boyas y pesos, transferencia (Ka, dirección y calculadora) y malla local.

**Ajustes avanzados:** barra lateral, con la flecha de la esquina superior izquierda: grilla de boyas, ponderación, periodo y dirección de entrada, y resolución de salida.

> **Acceso desde otros equipos:** la aplicación solo responde en el equipo donde se ejecuta. Para abrirla a la red use `--server.address 0.0.0.0` (o `OLEAJE_HOST=0.0.0.0` con los lanzadores). No tiene usuarios ni contraseñas: cualquiera que llegue al puerto puede usarla y gastar la cuota de su cuenta Copernicus. Publíquela solo en una red de confianza o detrás de un proxy con autenticación.

---

## 3. Uso desde Línea de Comandos (CLI)

El script `cli.py` permite generar series de hindcasting directamente desde la terminal:

### A. Listar los sitios costeros disponibles en el catálogo
```bash
/usr/bin/python3 /home/model2/luis/oleaje_chile/superSimple/aplicacion_hindcast/cli.py --list-sites
```

### B. Ejecutar Hindcasting para un puerto o caleta por nombre
```bash
/usr/bin/python3 /home/model2/luis/oleaje_chile/superSimple/aplicacion_hindcast/cli.py \
    --site "San_Anto" \
    --start 2000-01-01 \
    --end 2015-12-31 \
    --mode dist_dir \
    --max-buoys 4 \
    --out san_antonio_2000_2015.csv
```

### C. Ejecutar Hindcasting para una coordenada `(Lon, Lat)` cualquiera
```bash
/usr/bin/python3 /home/model2/luis/oleaje_chile/superSimple/aplicacion_hindcast/cli.py \
    --lon -71.5558 \
    --lat -32.9975 \
    --buoy-grid 1deg \
    --mode dist_dir \
    --period-var Tp \
    --dir-var Dm \
    --out viña_del_mar_hindcast.csv
```

### D. Ejecutar Hindcasting ERA5 con cuenta Copernicus CDS (o archivo NetCDF local)
```bash
# Vía cuenta Copernicus CDS (usa ~/.cdsapirc o --era5-key)
python3 /home/model2/luis/oleaje_chile/superSimple/aplicacion_hindcast/cli.py \
    --source era5 \
    --site "Valparai" \
    --start 2024-01-01 \
    --end 2024-01-31 \
    --era5-step-hours 1 \
    --out valparaiso_era5_ene2024.csv

# O desde un archivo ERA5 descargado manualmente (.nc o .zip)
python3 /home/model2/luis/oleaje_chile/superSimple/aplicacion_hindcast/cli.py \
    --source era5 \
    --era5-nc ruta/al/archivo_era5.nc \
    --site "Valparai" \
    --out valparaiso_era5_local.csv
```

---

## 4. Uso de la Librería en Python (`transfer_lib`)

Para integrar la librería en tus propios scripts o Jupyter Notebooks, agrega `aplicacion_hindcast` al `sys.path`:

### Caso 1: Obtener la serie de Hindcasting completa (1980–2015) en un punto `(X, Y)`
```python
import sys
sys.path.insert(0, "/home/model2/luis/oleaje_chile/superSimple/aplicacion_hindcast")

from transfer_lib import WaveHindcastEngine, WeightingConfig

# 1. Inicializar motor (buoy_mode='1deg' para 28 boyas cada 1°, o 'uv14' para los 14 nodos UV)
engine = WaveHindcastEngine(buoy_mode="1deg")

# 2. Configurar ponderación multi-boya (Distancia + Dirección AP)
cfg = WeightingConfig(
    mode="dist_dir",      # 'dist_dir', 'idw' o 'nearest'
    max_buoys=4,          # Número de boyas vecinas a combinar
    dist_power=2.0,       # Exponente de decaimiento por distancia
    dir_gamma=0.85,       # Sensibilidad direccional [0..0.95]
    dir_power=2.0,        # Exponente de alineación direccional
)

# 3. Ejecutar hindcasting en cualquier coordenada (ej. Coquimbo)
res = engine.run_hindcast(
    lon=-71.3260,
    lat=-29.9353,
    site_name="Coquimbo",
    start_date="1980-01-01",
    end_date="2015-12-31",
    period_var="Tp",
    dir_var="Dm",
    weighting_config=cfg,
)

# DataFrame con columnas: DateTime, Hm0_AS, Tp_AS, Tm_AS, Tz_AS, Dir_AS, Ka_eff, Hm0_AP, Dir_AP y pesos w_*
df = res.timeseries
print(df.head())
print("Estadísticas climáticas:", res.summary_stats)
```

### Caso 2: Usar sólo la Matriz de Transferencia con condiciones de borde propias
Si tienes tus propios datos de aguas profundas (por ejemplo, de una boya o de otro modelo como ERA5/WW3) y quieres interpolar $K_a$ y $\text{Dir}_{\text{AS}}$ en un punto costero `(lon, lat)`:

```python
import numpy as np
from pathlib import Path
from transfer_lib import TransferMatrixDB

# 1. Cargar la base de datos de transferencia
nc_path = Path("/home/model2/luis/oleaje_chile/superSimple/trabajo_swan/matrices/matriz_transferencia_chile.nc")
db = TransferMatrixDB(nc_path)

# 2. Extraer la función de transferencia local interpolada en (lon, lat)
tf_local = db.get_local_transfer_function(lon_q=-73.1549, lat_q=-36.7360)  # San Vicente

# Matrices discretas (9 periodos x 37 direcciones) en el punto:
print("Periodos (s):", tf_local.periods)
print("Direcciones (°):", tf_local.directions)
print("Matriz Ka shape:", tf_local.ka_matrix.shape)

# 3. Interpolar para cualquier serie o estado de mar arbitrario en AP:
hm0_ap = np.array([2.0, 3.5, 4.2])
tp_ap  = np.array([10.5, 14.2, 16.8])
dir_ap = np.array([225.0, 270.0, 320.0])

out = tf_local.evaluate(periods_ap=tp_ap, dirs_ap=dir_ap, hm0_ap=hm0_ap)
print("Coeficientes Ka :", out["Ka"])
print("Hm0 en costa (m):", out["Hm0_AS"])
print("Periodo AS (s)  :", out["T_AS"])
print("Dir en costa (°):", out["Dir_AS"])
```

### Caso 3: Pronóstico Operacional de Oleaje en Tiempo Real (NOAA WW3)
Para obtener el pronóstico de oleaje para los próximos 5–6 días en cualquier coordenada costera a partir de datos operacionales en vivo de la NOAA (descargados vía ERDDAP o NOMADS):

```python
import sys
sys.path.insert(0, "/home/model2/luis/oleaje_chile/superSimple/aplicacion_hindcast")

from transfer_lib import WaveHindcastEngine, WeightingConfig

# 1. Inicializar motor en modo pronóstico ('forecast')
# Descarga automáticamente o carga desde caché local el pronóstico global WW3
engine = WaveHindcastEngine(mode="forecast", buoy_mode="1deg")

# 2. Configurar ponderación multi-boya
cfg = WeightingConfig(mode="dist_dir", max_buoys=4, dir_gamma=0.85, dir_power=2.0)

# 3. Ejecutar pronóstico en el sitio costero de interés (ej. Valparaíso)
res = engine.run_forecast(
    lon=-71.6145,
    lat=-33.0325,
    site_name="Valparaiso",
    weighting_config=cfg,
    dt_hours=3, # o dt_hours=1 para interpolado horario
)

# 4. Explorar resultados
df_pronostico = res.timeseries
print(f"Pronóstico en {res.site_name} (Profundidad = {res.depth:.1f} m):")
print(df_pronostico[["DateTime", "Hm0_AP", "Hm0_AS", "Tp_AS", "Dir_AS", "Ka_eff"]].head(10))

print("\nEstadísticas del evento pronosticado:")
print(f"- Hm0 Máx previsto: {res.summary_stats['Hm0_AS_max']:.2f} m")
print(f"- Tp Medio previsto : {res.summary_stats['Tp_mean']:.1f} s")
print(f"- Ka promedio       : {res.summary_stats['Ka_mean']:.3f}")
```

---

## 5. Re-ejecución o Ampliación de Casos en SWAN (`trabajo_swan/`)

Si en el futuro deseas agregar más periodos o cambiar la resolución angular en SWAN:

1. **Ejecutar los workers paralelos de SWAN**:
   ```bash
   /usr/bin/python3 /home/model2/luis/oleaje_chile/superSimple/trabajo_swan/run_swan_matrix.py \
       --tmin 6.0 --tmax 22.0 --dt 2.0 \
       --dmin 180.0 --dmax 360.0 --ddir 5.0 \
       --mxitst 10 --threads 3
   ```
2. **Re-ensamblar el archivo maestro NetCDF4**:
   ```bash
   /usr/bin/python3 /home/model2/luis/oleaje_chile/superSimple/trabajo_swan/build_transfer_matrix.py
   ```
