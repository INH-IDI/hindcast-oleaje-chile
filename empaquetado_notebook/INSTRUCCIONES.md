# Instrucciones Operativas: Sistema de Oleaje Chile (Hindcast & Forecast)
### Instituto Nacional de Hidráulica (INH) — Ministerio de Obras Públicas

Este documento reúne todas las instrucciones de uso, actualización de pronósticos de la NOAA, empaquetamiento y despliegue en computadores portátiles (**notebooks** con Windows nativo o WSL Linux).

---

## 1. Instrucción de Ejecución en Servidor o Máquina Principal

Para iniciar la aplicación gráfica completa:

```bash
streamlit run aplicacion_hindcast/app.py --server.port 8501 --server.address localhost
```

La aplicación abrirá la interfaz en `http://localhost:8501` mostrando:
- **Cabecera Institucional:** Logotipo oficial del INH y título adaptativo.
- **Pie de página:** Aviso legal (*disclaimer*) que indica que los datos son aproximaciones numéricas bajo propio riesgo.

---

## 2. Instrucción de Uso de la Interfaz Gráfica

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

## 3. Instrucción de Empaquetamiento para Notebook (Windows y WSL Linux)

Para generar el paquete portátil distribuible:

1. Ejecute el script de empaquetamiento:
   ```bash
   python3 empaquetar.py --zip
   ```
2. El script generará:
   - La carpeta autónoma: [`empaquetado_notebook/`](empaquetado_notebook/)
   - El archivo comprimido liviano listo para transferir: **`oleaje_chile_notebook.zip`** (~80 KB).
3. Transfiera `oleaje_chile_notebook.zip` (o la carpeta `empaquetado_notebook/`) a su notebook mediante pendrive, correo, OneDrive o red local.

---

## 4. Instrucción de Instalación y Ejecución en el Notebook o PC

Una vez descomprimido el paquete en el notebook o computador de destino:

### En Linux Nativo (Ubuntu, Debian, Fedora, Arch):
1. Asegúrese de tener Python 3 y venv (`sudo apt install python3-venv`, `sudo dnf install python3`, etc.).
2. En la terminal dentro de la carpeta del paquete, ejecute:
   ```bash
   bash iniciar_linux.sh
   ```
3. El script creará `.venv`, instalará dependencias, verificará datos y levantará Streamlit en `http://localhost:8501`.

### En Windows Nativo (Sin WSL):
1. Asegúrese de tener instalado Python 3.10 o superior (con la opción *"Add python.exe to PATH"* marcada al instalar).
2. Haga doble clic en el archivo:
   ```cmd
   iniciar_windows.bat
   ```
3. El script creará automáticamente el entorno virtual `.venv`, instalará las dependencias necesarias de `requirements.txt`, verificará las bases de datos y abrirá el navegador en `http://localhost:8501`.

### En WSL Linux (Ubuntu / Debian en Windows):
1. Abra la terminal en la carpeta del paquete y ejecute:
   ```bash
   bash iniciar_wsl_linux.sh
   ```
2. Ingrese desde su navegador en Windows o WSL a `http://localhost:8501`.

---

## 5. Instrucción de Manejo de Bases de Datos NetCDF (`data/`)

El modelo costero requiere archivos NetCDF pesados dentro de la carpeta `data/`:

| Archivo | Tamaño | Propósito | Requerimiento |
| :--- | :--- | :--- | :--- |
| `matriz_transferencia_chile.nc` | ~985 MB | Matriz de transferencia SWAN `chile_250k` | **Obligatorio** para propagación costera |
| `hindcast_ap_1deg_chile.nc` | ~91 MB | Serie histórica de aguas profundas (1980–2015) | **Solo requerido si usa Hindcasting** |
| `hindcast_uv_14nodos.nc` | ~46 MB | Nodos originales del Atlas UV | Opcional |

### ¿Cómo obtener estos archivos en el notebook?
- **Descarga automática:** En la consola de Windows o terminal WSL ejecute:
  ```bash
  python descargar_datos.py
  ```
  El script descargará con barra de progreso los archivos faltantes desde los *Releases* oficiales de GitHub.
- **Copia manual:** Si ya tiene los archivos en disco o pendrive, cópielos directamente en la subcarpeta `data/` del paquete.

> [!TIP]
> Si en su notebook **solo utilizará el modo Forecasting (Pronóstico NOAA WW3)**, no necesita descargar la base histórica de 91 MB; el pronóstico se descarga automáticamente en vivo desde los servidores de la NOAA.

---

## 6. Instrucción de Uso Programático en Scripts Python

```python
from transfer_lib import WaveHindcastEngine, WeightingConfig

# A. Para ejecutar Pronóstico Operacional NOAA WW3:
engine_fc = WaveHindcastEngine(mode="forecast", buoy_mode="1deg")
res_fc = engine_fc.run_forecast(
    lon=-71.6145,
    lat=-33.0325,
    site_name="Valparaiso",
)
print("Pronóstico en costa:")
print(res_fc.timeseries[["DateTime", "Hm0_AP", "Hm0_AS", "Tp_AS", "Dir_AS", "Ka_eff"]].head())

# B. Para ejecutar Hindcasting Histórico Atlas UV:
engine_hc = WaveHindcastEngine(mode="hindcast", buoy_mode="1deg")
res_hc = engine_hc.run_hindcast(
    lon=-71.6145,
    lat=-33.0325,
    site_name="Valparaiso",
    start_date="2010-01-01",
    end_date="2015-12-31",
)
print("Resumen histórico:", res_hc.summary_stats)

# C. Para ejecutar Hindcasting Histórico ERA5 (requiere ~/.cdsapirc o era5_cds_key):
engine_e5 = WaveHindcastEngine(
    mode="era5",
    buoy_mode="1deg",
    era5_start_date="2024-01-01",
    era5_end_date="2024-01-31",
)
res_e5 = engine_e5.run_era5(lon=-71.6145, lat=-33.0325, site_name="Valparaiso")
print("Resumen ERA5:", res_e5.summary_stats)
```
