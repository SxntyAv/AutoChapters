"""
paths.py — Resolución de rutas de herramientas externas (FFmpeg, yt-dlp)
Se importa al inicio de la app para configurar el PATH de la sesión.
"""
import os
import sys
import shutil


def _add_to_path(directory: str):
    """Agrega un directorio al PATH de la sesión si no está ya."""
    if directory and os.path.isdir(directory) and directory not in os.environ.get("PATH", ""):
        os.environ["PATH"] = directory + os.pathsep + os.environ.get("PATH", "")


def setup_paths():
    """
    Configura el PATH para encontrar FFmpeg y yt-dlp.
    Llama esto al inicio de la app.
    """
    # ── FFmpeg: ubicaciones conocidas
    ffmpeg_candidates = [
        os.path.join(os.environ.get("LOCALAPPDATA", ""), "FFmpeg"),
        r"C:\ffmpeg\bin",
        r"C:\Program Files\ffmpeg\bin",
        r"C:\ProgramData\chocolatey\bin",
    ]
    for d in ffmpeg_candidates:
        if os.path.exists(os.path.join(d, "ffmpeg.exe")):
            _add_to_path(d)
            break

    # ── yt-dlp: Scripts de pip usuario
    python_version = f"Python{sys.version_info.major}{sys.version_info.minor}"
    pip_scripts = os.path.join(
        os.environ.get("APPDATA", ""),
        "Python", python_version, "Scripts"
    )
    _add_to_path(pip_scripts)

    # Scripts de instalación global
    if sys.prefix:
        _add_to_path(os.path.join(sys.prefix, "Scripts"))


def find_ffmpeg() -> str | None:
    """Devuelve la ruta a ffmpeg.exe o None si no se encuentra."""
    setup_paths()
    return shutil.which("ffmpeg")


def find_ffprobe() -> str | None:
    """Devuelve la ruta a ffprobe.exe o None."""
    setup_paths()
    return shutil.which("ffprobe")


def find_ytdlp() -> list[str] | None:
    """
    Devuelve el comando para ejecutar yt-dlp como lista,
    o None si no se encuentra de ninguna forma.
    """
    setup_paths()

    # 1. Ejecutable directo en PATH
    found = shutil.which("yt-dlp")
    if found:
        return [found]

    # 2. .exe en Scripts de pip usuario
    python_version = f"Python{sys.version_info.major}{sys.version_info.minor}"
    scripts_dir = os.path.join(os.environ.get("APPDATA", ""), "Python", python_version, "Scripts")
    exe = os.path.join(scripts_dir, "yt-dlp.exe")
    if os.path.exists(exe):
        return [exe]

    # 3. Módulo Python (siempre disponible si pip install yt-dlp funcionó)
    return [sys.executable, "-m", "yt_dlp"]


def check_ffmpeg() -> bool:
    return find_ffmpeg() is not None


def check_ytdlp() -> bool:
    cmd = find_ytdlp()
    if not cmd:
        return False
    try:
        import subprocess
        r = subprocess.run(cmd + ["--version"], capture_output=True, timeout=5)
        return r.returncode == 0
    except Exception:
        return False
