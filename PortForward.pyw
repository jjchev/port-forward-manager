"""
Lanzador sin consola. Doble click en este archivo para abrir la app.
La extensión .pyw hace que Windows use pythonw.exe automáticamente.
"""
import os
import sys

# Asegurar que el directorio del script sea el working directory y esté en el path
app_dir = os.path.dirname(os.path.abspath(__file__))
os.chdir(app_dir)
sys.path.insert(0, app_dir)

from main import PortForwardApp

PortForwardApp().run()
