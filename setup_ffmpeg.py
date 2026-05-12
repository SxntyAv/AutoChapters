"""
setup_ffmpeg.py - Descargador automatico de FFmpeg para Windows
Ejecuta este script una vez para instalar FFmpeg en tu sistema.
"""
import os
import sys
import io
import urllib.request
import zipfile
import shutil
import subprocess

# Forzar UTF-8 en la consola de Windows
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8', errors='replace')


FFMPEG_URL = "https://www.gyan.dev/ffmpeg/builds/ffmpeg-release-essentials.zip"
INSTALL_DIR = os.path.join(os.environ.get("LOCALAPPDATA", "C:\\"), "FFmpeg")


def download_ffmpeg():
    print("=" * 60)
    print("  AutoChapters — Instalador de FFmpeg")
    print("=" * 60)
    print(f"\nDescargando FFmpeg desde: {FFMPEG_URL}")
    print("(Esto puede tardar unos minutos...)\n")

    zip_path = os.path.join(os.environ.get("TEMP", "."), "ffmpeg.zip")

    def progress(block, block_size, total):
        if total > 0:
            pct = block * block_size * 100 / total
            bar = "█" * int(pct / 2) + "░" * (50 - int(pct / 2))
            print(f"\r  [{bar}] {pct:.1f}%", end="", flush=True)

    urllib.request.urlretrieve(FFMPEG_URL, zip_path, reporthook=progress)
    print("\n\n✅ Descarga completada!")

    print("📦 Extrayendo archivos...")
    extract_dir = os.path.join(os.environ.get("TEMP", "."), "ffmpeg_extract")
    if os.path.exists(extract_dir):
        shutil.rmtree(extract_dir)

    with zipfile.ZipFile(zip_path, 'r') as z:
        z.extractall(extract_dir)

    # Buscar la carpeta con los binarios
    bin_dir = None
    for root, dirs, files in os.walk(extract_dir):
        if "ffmpeg.exe" in files:
            bin_dir = root
            break

    if not bin_dir:
        print("❌ No se encontró ffmpeg.exe en el ZIP")
        return False

    # Copiar al directorio de instalación
    print(f"📂 Instalando en: {INSTALL_DIR}")
    os.makedirs(INSTALL_DIR, exist_ok=True)

    for fname in ["ffmpeg.exe", "ffprobe.exe", "ffplay.exe"]:
        src = os.path.join(bin_dir, fname)
        dst = os.path.join(INSTALL_DIR, fname)
        if os.path.exists(src):
            shutil.copy2(src, dst)
            print(f"   ✓ {fname}")

    # Agregar al PATH del usuario
    print("\n🔧 Agregando FFmpeg al PATH del usuario...")
    try:
        result = subprocess.run(
            ["powershell", "-Command",
             f'$p = [System.Environment]::GetEnvironmentVariable("PATH","User");'
             f'if ($p -notlike "*{INSTALL_DIR}*") {{[System.Environment]::SetEnvironmentVariable("PATH","$p;{INSTALL_DIR}","User"); Write-Output "✅ PATH actualizado"}} else {{Write-Output "ℹ️ Ya estaba en PATH"}}'],
            capture_output=True, text=True
        )
        print("   " + result.stdout.strip())
    except Exception as e:
        print(f"   ⚠️ No se pudo actualizar PATH automáticamente: {e}")
        print(f"   Agrega manualmente '{INSTALL_DIR}' a tu PATH de sistema.")

    # Limpiar temporales
    os.unlink(zip_path)
    shutil.rmtree(extract_dir)

    print("\n✅ FFmpeg instalado correctamente!")
    print("\n⚠️  IMPORTANTE: Cierra y vuelve a abrir PowerShell/CMD para que el PATH se actualice.")
    print(f"   O ejecuta: $env:PATH += ';{INSTALL_DIR}'")
    return True


def verify_ffmpeg():
    """Verifica si FFmpeg ya está instalado."""
    try:
        result = subprocess.run(["ffmpeg", "-version"], capture_output=True, text=True)
        if result.returncode == 0:
            version_line = result.stdout.split("\n")[0]
            print(f"✅ FFmpeg ya instalado: {version_line}")
            return True
    except FileNotFoundError:
        pass

    # También verificar en el directorio local
    local_ffmpeg = os.path.join(INSTALL_DIR, "ffmpeg.exe")
    if os.path.exists(local_ffmpeg):
        print(f"✅ FFmpeg encontrado en: {INSTALL_DIR}")
        # Agregar al PATH de la sesión actual
        os.environ["PATH"] = os.environ.get("PATH", "") + ";" + INSTALL_DIR
        return True

    return False


if __name__ == "__main__":
    if verify_ffmpeg():
        print("\nNo es necesario instalar FFmpeg nuevamente.")
        print("Puedes ejecutar la app con: python main.py")
    else:
        print("[X] FFmpeg no esta instalado.")
        resp = input("\nDeseas descargarlo automaticamente? (s/n): ").strip().lower()
        if resp in ("s", "si", "si", "y", "yes"):
            success = download_ffmpeg()
            if success:
                print("\n[OK] Ahora puedes ejecutar: python main.py")
        else:
            print("\n[i] Puedes descargar FFmpeg manualmente desde: https://ffmpeg.org/download.html")
