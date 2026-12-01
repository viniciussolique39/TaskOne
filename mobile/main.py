"""Ponto de entrada do APK (``flet build apk``)."""

import os
import sys

# Permite importar o pacote ``shared`` empacotado junto ao aplicativo.
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import flet as ft  # noqa: E402

from mobile.app import main  # noqa: E402

if __name__ == "__main__":
    ft.run(main, assets_dir="assets")
