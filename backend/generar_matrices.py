"""Calcula las matrices de confusión de 2025 y las guarda en resultados/matrices_confusion_2025.json.

Uso: python backend/generar_matrices.py
La página lee ese archivo pequeño: así no carga las predicciones ni el panel preparado en cada visita.
Si una matriz no reproduce las métricas de modelos_metadata.json, no se escribe nada.
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from backend import comparacion_modelos as C  # noqa: E402


def main() -> int:
    datos = C.calcular_matrices()
    ok = C.verificar(datos, C.leer_meta())
    print("Coincide con las métricas publicadas:", ok)
    if not all(ok.values()):
        print("No se escribe el archivo: alguna matriz no reproduce las métricas del modelo.")
        return 1
    C.RUTA_MATRICES.write_text(json.dumps(datos, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("Escrito", C.RUTA_MATRICES)
    return 0


if __name__ == "__main__":
    sys.exit(main())
