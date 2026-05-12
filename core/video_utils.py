"""
video_utils.py — Utilidades para obtener metadata de video y generar thumbnails
"""
import subprocess
import json
import os
import threading
from PIL import Image, ImageTk
import io


def get_video_metadata(video_path: str) -> dict:
    """Obtiene metadata del video usando ffprobe."""
    cmd = [
        "ffprobe",
        "-v", "quiet",
        "-print_format", "json",
        "-show_streams",
        "-show_format",
        video_path
    ]
    try:
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=15)
        data = json.loads(result.stdout)

        video_stream = None
        audio_stream = None
        for stream in data.get("streams", []):
            if stream.get("codec_type") == "video" and video_stream is None:
                video_stream = stream
            elif stream.get("codec_type") == "audio" and audio_stream is None:
                audio_stream = stream

        fmt = data.get("format", {})
        duration = float(fmt.get("duration", 0))
        size_bytes = int(fmt.get("size", 0))

        width = int(video_stream.get("width", 0)) if video_stream else 0
        height = int(video_stream.get("height", 0)) if video_stream else 0

        # Parse framerate (puede venir como "30000/1001")
        fps_str = video_stream.get("avg_frame_rate", "0/1") if video_stream else "0/1"
        try:
            num, den = fps_str.split("/")
            fps = round(int(num) / int(den), 2) if int(den) != 0 else 0
        except Exception:
            fps = 0

        return {
            "duration": duration,
            "duration_str": seconds_to_hms(duration),
            "width": width,
            "height": height,
            "fps": fps,
            "size_mb": round(size_bytes / (1024 * 1024), 1),
            "codec": video_stream.get("codec_name", "desconocido") if video_stream else "desconocido",
            "has_audio": audio_stream is not None,
        }
    except Exception as e:
        return {"error": str(e)}


def get_thumbnail(video_path: str, time_seconds: float = 5.0, size: tuple | None = (320, 180)) -> Image.Image | None:
    """Extrae un frame del video y lo devuelve como imagen PIL."""
    cmd = [
        "ffmpeg",
        "-ss", str(time_seconds),
        "-i", video_path,
        "-frames:v", "1",
        "-f", "image2pipe",
        "-vcodec", "png",
    ]
    if size:
        cmd.extend(["-vf", f"scale={size[0]}:{size[1]}:force_original_aspect_ratio=decrease"])
    cmd.append("pipe:1")
    try:
        result = subprocess.run(cmd, capture_output=True, timeout=10)
        if result.returncode == 0 and result.stdout:
            img = Image.open(io.BytesIO(result.stdout))
            return img
    except Exception:
        pass
    return None


def seconds_to_hms(seconds: float) -> str:
    """Convierte segundos a formato HH:MM:SS."""
    seconds = int(seconds)
    h = seconds // 3600
    m = (seconds % 3600) // 60
    s = seconds % 60
    return f"{h:02d}:{m:02d}:{s:02d}"


def hms_to_seconds(hms: str) -> float:
    """Convierte HH:MM:SS a segundos."""
    try:
        parts = hms.strip().split(":")
        if len(parts) == 3:
            return int(parts[0]) * 3600 + int(parts[1]) * 60 + float(parts[2])
        elif len(parts) == 2:
            return int(parts[0]) * 60 + float(parts[1])
        else:
            return float(parts[0])
    except Exception:
        return 0.0


def parse_ffmpeg_progress(line: str, total_duration: float) -> float | None:
    """
    Parsea líneas de progreso de FFmpeg para obtener porcentaje.
    Retorna float 0-100 o None si no se puede parsear.
    """
    if "time=" in line and total_duration > 0:
        try:
            time_part = line.split("time=")[1].split(" ")[0]
            current_secs = hms_to_seconds(time_part)
            return min(100.0, (current_secs / total_duration) * 100)
        except Exception:
            pass
    return None
