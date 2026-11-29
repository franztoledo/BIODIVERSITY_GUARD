"""Registro único de páginas y perfiles. Para añadir una página basta con tocar este archivo.

PAGINAS: clave -> (módulo en frontend/paginas, título, ícono, dirección en la URL).
PERFILES: nombre -> descripción corta y lista de claves de PAGINAS, en el orden del menú. La primera es su página inicial.
"""
PAGINAS = {
    "inicio": ("inicio", "Inicio", ":material/home:", "inicio"),
    "mapa_alertas": ("mapa_alertas", "Mapa y alertas", ":material/map:", "mapa-alertas"),
    "que_hacer": ("que_hacer", "Qué hacer", ":material/checklist:", "que-hacer"),
    "indicadores": ("indicadores", "Indicadores", ":material/table_chart:", "indicadores"),
    "confianza": ("confianza", "Confianza del modelo", ":material/verified:", "confianza"),
    "modelo_aceptable": ("modelo_aceptable", "Por qué el modelo es aceptable", ":material/fact_check:", "modelo-aceptable"),
    "detalle_tecnico": ("detalle_tecnico", "Detalle técnico", ":material/build:", "detalle-tecnico"),
    "datos": ("datos", "Datos y carga", ":material/upload_file:", "datos"),
    "ayuda": ("ayuda", "Ayuda", ":material/help:", "ayuda"),
    "resumen": ("resumen", "Resumen semanal y mensual", ":material/calendar_month:", "resumen"),
    "buscar_municipio": ("buscar_municipio", "Buscar municipio", ":material/search:", "buscar-municipio"),
    "incidentes": ("incidentes", "Reportar un incidente", ":material/campaign:", "incidentes"),
}

PERFILES = {
    "Operativo": {"descripcion": "Monitoreo diario: ver alertas, actuar, avisar incidentes y cargar la semana.",
                  "paginas": ["inicio", "mapa_alertas", "que_hacer", "incidentes", "datos", "ayuda"]},
    "Gestión": {"descripcion": "Seguimiento: situación, resumen por periodo, municipios, indicadores y plan de acción.",
                "paginas": ["inicio", "resumen", "buscar_municipio", "indicadores", "que_hacer", "ayuda"]},
    "Técnico": {"descripcion": "Revisión del modelo: confianza, métricas y datos.",
                "paginas": ["confianza", "modelo_aceptable", "indicadores", "detalle_tecnico", "datos", "ayuda"]},
}
PERFIL_DEFECTO = "Operativo"


def titulos(perfil: str) -> list[str]:
    """Títulos de las páginas del menú de un perfil."""
    return [PAGINAS[c][1] for c in PERFILES[perfil]["paginas"]]
