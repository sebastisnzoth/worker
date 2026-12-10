#!/usr/bin/env python3
"""Punto de entrada CLI de WORKER (compatibilidad: `python3 agent.py`)."""
import sys
from worker.cli import main

if __name__ == "__main__":
    # Sin argumentos: ciclo único (comportamiento histórico de agent.py)
    sys.exit(main(sys.argv[1:] or ["run"]))
