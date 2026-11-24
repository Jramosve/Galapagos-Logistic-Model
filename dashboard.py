"""Arranque del dashboard: python dashboard.py [opciones de streamlit]

En algunos Windows con Python 3.12, cualquier consulta de `platform` (que hacen Streamlit y pip al arrancar)
se queda colgada esperando al servicio WMI. Aquí se desactiva esa consulta antes de importar Streamlit:
`platform` usa entonces su método alternativo, sin WMI. En Linux y macOS no cambia nada.
"""
import platform
import sys
from pathlib import Path

if sys.platform == "win32":
    def _sin_wmi(*_args, **_kwargs):
        raise OSError("Consulta WMI desactivada por dashboard.py")

    platform._wmi_query = _sin_wmi

from streamlit.web import cli  # noqa: E402

if __name__ == "__main__":
    app = Path(__file__).resolve().parent / "app" / "Inicio.py"
    sys.argv = ["streamlit", "run", str(app), *sys.argv[1:]]
    sys.exit(cli.main())
