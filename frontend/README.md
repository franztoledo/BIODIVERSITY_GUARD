# Dashboard BIODIVERSITY-GUARD-Predict

Dashboard Streamlit con KPI y umbrales, alertas, proyección, control del modelo e ingesta de una semana nueva.

## Correr

Antes de ejecutar: `pip install -r frontend/requirements.txt`

```bash
pip install -r frontend/requirements.txt
streamlit run frontend/app.py
```

Desde la raíz del repositorio. Por defecto usa el servicio real (`backend/servicio.py`; la primera carga prepara la base de datos). Si falla, cae al stub con un aviso.

## Servicio de ejemplo (stub)

```bash
BG_SERVICIO=stub streamlit run frontend/app.py
```

(PowerShell: `$env:BG_SERVICIO="stub"`). Si `backend/servicio.py` no existe o falla al importar, la app cae al stub y muestra un aviso.

El dashboard solo usa lo que devuelve `conexion.obtener_servicio()`. Funciones extra al contrato: `umbrales_contexto()` e `historial_ingestas()` (opcionales, la app tiene respaldo), `parametros_control()` y `metricas_frentes()`.

Páginas: Inicio, Mapa y alertas, Qué hacer, Indicadores, Confianza del modelo, Datos y carga, Ayuda y Detalle técnico. Cada una tiene su dirección propia (por ejemplo `/indicadores`).

## Semáforo general

Lo deciden el nivel de focos, las alertas frente a la capacidad, la deforestación reciente y la presencia de municipios urgentes. Con un urgente o más nunca es verde; es rojo si alguno de los tres indicadores está en rojo. Los límites están en `docs/fichas_kpi.json`.

## Pruebas

Desde la raíz: `python backend/probar_umbrales.py` y `python backend/probar_frontend.py`, además de `probar_decision`, `probar_servicio`, `probar_kpis`, `probar_flujo` y `probar_api`.
