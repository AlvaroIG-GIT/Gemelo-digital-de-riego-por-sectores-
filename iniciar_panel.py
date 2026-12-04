"""Atajo para abrir el panel web desde la raíz del repositorio:  python iniciar_panel.py"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))
from gemelo.panel import main

if __name__ == "__main__":
    main()
