"""Extrae el contorno de la malla SWAN a dominio.json (ejecutar solo si cambia la malla).

Uso: python3 generar_dominio.py RUTA/matriz_transferencia_chile.nc
"""
import json
import sys
from pathlib import Path

import netCDF4 as nc
import numpy as np


def anillos_borde(tri: np.ndarray) -> list:
    """Encadena las aristas que pertenecen a un solo triángulo."""
    aristas = np.sort(np.vstack([tri[:, [0, 1]], tri[:, [1, 2]], tri[:, [2, 0]]]), axis=1)
    unicas, n = np.unique(aristas, axis=0, return_counts=True)
    vecinos = {}
    for a, b in unicas[n == 1].tolist():
        vecinos.setdefault(a, []).append(b)
        vecinos.setdefault(b, []).append(a)
    pendientes, anillos = set(vecinos), []
    while pendientes:
        actual = pendientes.pop()
        anillo = [actual]
        while True:
            sig = next((v for v in vecinos[actual] if v in pendientes), None)
            if sig is None:
                break
            pendientes.remove(sig)
            anillo.append(sig)
            actual = sig
        anillos.append(anillo)
    return sorted(anillos, key=len, reverse=True)


if __name__ == "__main__":
    with nc.Dataset(sys.argv[1]) as ds:
        lon, lat = np.array(ds["lon"][:]), np.array(ds["lat"][:])
        tri = np.array(ds["triangles"][:], dtype=int)
    anillos = [[[round(float(lat[i]), 4), round(float(lon[i]), 4)] for i in a] for a in anillos_borde(tri)]
    salida = Path(__file__).with_name("dominio.json")
    salida.write_text(json.dumps(anillos, separators=(",", ":")))
    print(f"{salida}: {len(anillos)} anillos, {sum(map(len, anillos))} vértices")
