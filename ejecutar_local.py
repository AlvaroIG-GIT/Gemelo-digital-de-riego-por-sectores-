"""Atajo para lanzar la demo local desde la raíz del repositorio:  python ejecutar_local.py --dias 3"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))
from gemelo.ejecutar_local import main

if __name__ == "__main__":
    main()
