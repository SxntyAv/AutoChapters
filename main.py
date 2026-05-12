"""
main.py — Entry point de AutoChapters
"""
import sys
import os

# Asegurar que el directorio raíz esté en el path de Python
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

# Configurar PATH del sistema ANTES de importar nada más
# (necesario para que FFmpeg y yt-dlp sean encontrables)
from core.paths import setup_paths
setup_paths()

from ui.app import AutoChaptersApp


import utils.transport
import utils.session
def main():
    app = AutoChaptersApp()
    app.mainloop()


if __name__ == "__main__":
    main()
