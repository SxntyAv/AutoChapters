"""
whisper_handler.py — Manejo de transcripción con OpenAI Whisper (local)
con progreso real por segmento via hook interno.
"""
import os
import sys
import io
import threading
import whisper
from whisper.utils import get_writer

class CancelledError(Exception):
    pass


MODELOS_DISPONIBLES = {
    "tiny":   "Tiny — Muy rápido, menos preciso",
    "base":   "Base — Rápido y decente (recomendado)",
    "small":  "Small — Bueno, requiere más RAM",
    "medium": "Medium — Muy bueno, lento",
    "large":  "Large — El mejor, muy lento",
}

IDIOMAS = {
    "es": "Español (Latino)",
    "en": "English",
    "auto": "Auto-detectar",
}


class _ProgressWriter(io.StringIO):
    """
    Reemplaza stdout temporalmente para interceptar las líneas de progreso
    que Whisper imprime en modo verbose.
    Formato típico: "[00:00.000 --> 00:03.000]  Hola, bienvenidos..."
    """
    def __init__(self, segment_callback, total_duration: float, handler=None):
        super().__init__()
        self._cb = segment_callback
        self._total = total_duration
        self._last_pct = 0
        self._handler = handler

    def write(self, text: str):
        if self._handler and getattr(self._handler, "_is_cancelled", False):
            raise CancelledError("Cancelado por el usuario")

        text = text.strip()
        if not text:
            return len(text)

        # Whisper verbose imprime: [SS.SSS --> SS.SSS]  texto...
        import re
        m = re.match(r"\[(\d+):(\d+\.\d+) -->.*?\]\s*(.*)", text)
        if m and self._cb:
            minutes = int(m.group(1))
            seconds = float(m.group(2))
            current = minutes * 60 + seconds
            pct = min(99, (current / self._total * 100)) if self._total > 0 else 0
            subtext = m.group(3).strip()
            self._cb(pct, subtext, current, self._total)
        return len(text)

    def flush(self):
        pass


class WhisperHandler:
    def __init__(self):
        self._model = None
        self._model_name = None
        self._is_cancelled = False

    def load_model(self, model_name: str, progress_callback=None):
        """Carga el modelo Whisper. Descarga si no está en caché."""
        if self._model_name == model_name and self._model is not None:
            return

        if progress_callback:
            progress_callback(f"Cargando modelo '{model_name}'...")

        self._model = whisper.load_model(model_name)
        self._model_name = model_name

        if progress_callback:
            progress_callback(f"Modelo '{model_name}' listo.")

    def transcribe(
        self,
        video_path: str,
        model_name: str = "base",
        language: str = "es",
        output_srt_path: str = None,
        progress_callback=None,       # fn(mensaje: str) para mensajes de texto
        segment_callback=None,        # fn(pct, texto_seg, current_sec, total_sec) por segmento
        done_callback=None,
    ):
        """
        Transcribe el audio del video y guarda un .srt.
        - progress_callback(msg): llamado con mensajes de estado
        - segment_callback(pct, texto, sec_actual, sec_total): por cada segmento transcrito
        Corre en hilo separado para no bloquear la UI.
        """
        def _run():
            try:
                if progress_callback:
                    progress_callback("Cargando modelo de IA...")

                self.load_model(model_name, progress_callback)

                if progress_callback:
                    progress_callback("Analizando audio del video...")

                # Obtener duración para calcular progreso
                total_duration = self._get_audio_duration(video_path)

                # Construir kwargs
                kwargs = {"verbose": True, "fp16": False}
                if language != "auto":
                    kwargs["language"] = language

                # Interceptar stdout de Whisper para capturar progreso
                if segment_callback and total_duration > 0:
                    writer_hook = _ProgressWriter(segment_callback, total_duration, self)
                    old_stdout = sys.stdout
                    sys.stdout = writer_hook
                    try:
                        resultado = self._model.transcribe(video_path, **kwargs)
                    finally:
                        sys.stdout = old_stdout
                else:
                    # En caso de auto-detect cancelado, revisamos tambien el flag ocasionalmente
                    resultado = self._model.transcribe(video_path, **kwargs)
                
                if self._is_cancelled:
                    raise CancelledError("Cancelado")

                if progress_callback:
                    progress_callback("Guardando archivo de subtítulos...")

                # Determinar ruta de salida
                if output_srt_path is None:
                    base = os.path.splitext(video_path)[0]
                    srt_path = base + "_subtitulos.srt"
                else:
                    srt_path = output_srt_path

                # Guardar como .srt
                output_dir = os.path.dirname(srt_path) or "."
                srt_name = os.path.splitext(os.path.basename(srt_path))[0]
                writer = get_writer("srt", output_dir)
                writer(resultado, srt_name)

                segments = self._parse_srt(srt_path)

                if progress_callback:
                    progress_callback(f"Completado: {len(segments)} subtítulos generados")

                if done_callback:
                    done_callback(srt_path, segments)

            except CancelledError:
                if progress_callback:
                    progress_callback("Transcripción cancelada.")
                if done_callback:
                    done_callback(None, [])
            except Exception as e:
                if progress_callback:
                    progress_callback(f"Error: {e}")
                if done_callback:
                    done_callback(None, [])

        self._is_cancelled = False
        thread = threading.Thread(target=_run, daemon=True)
        thread.start()
        return thread

    def cancel(self):
        self._is_cancelled = True

    def _get_audio_duration(self, video_path: str) -> float:
        """Obtiene la duración del video usando ffprobe."""
        try:
            import subprocess, json
            cmd = [
                "ffprobe", "-v", "quiet", "-print_format", "json",
                "-show_format", video_path
            ]
            r = subprocess.run(cmd, capture_output=True, text=True, timeout=10)
            data = json.loads(r.stdout)
            return float(data.get("format", {}).get("duration", 0))
        except Exception:
            return 0.0

    def _parse_srt(self, srt_path: str) -> list[dict]:
        """Parsea un archivo .srt y devuelve lista de segmentos."""
        segments = []
        if not os.path.exists(srt_path):
            return segments

        with open(srt_path, "r", encoding="utf-8") as f:
            content = f.read()

        blocks = content.strip().split("\n\n")
        for block in blocks:
            lines = block.strip().split("\n")
            if len(lines) >= 3:
                try:
                    idx = lines[0].strip()
                    times = lines[1].strip()
                    text = " ".join(lines[2:]).strip()
                    start, end = times.split(" --> ")
                    segments.append({
                        "index": idx,
                        "start": start.strip(),
                        "end": end.strip(),
                        "text": text,
                    })
                except Exception:
                    continue

        return segments

    def save_srt(self, segments: list[dict], srt_path: str):
        """Guarda segmentos editados como nuevo .srt."""
        lines = []
        for seg in segments:
            lines.append(seg["index"])
            lines.append(f"{seg['start']} --> {seg['end']}")
            lines.append(seg["text"])
            lines.append("")
        with open(srt_path, "w", encoding="utf-8") as f:
            f.write("\n".join(lines))
