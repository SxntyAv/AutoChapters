"""
ffmpeg_handler.py — Constructor y ejecutor de comandos FFmpeg para AutoChapters
"""
import subprocess
import threading
import os
from core.video_utils import parse_ffmpeg_progress, seconds_to_hms


class SubtitleStyle:
    """Configuración de estilo de subtítulos para FFmpeg."""
    def __init__(
        self,
        font_name: str = "Arial",
        font_size: int = 24,
        primary_color: str = "&H00FFFFFF",
        outline_color: str = "&H00000000",
        back_color: str = "&H80000000",
        bold: bool = True,
        italic: bool = False,
        outline: int = 2,
        shadow: int = 1,
        alignment: int = 2,       # 2=abajo centro, 8=arriba centro, 5=medio
        margin_v: int = 20,       # Margen vertical en píxeles
        margin_l: int = 10,       # Margen izquierdo
        margin_r: int = 10,       # Margen derecho
    ):
        self.font_name = font_name
        self.font_size = font_size
        self.primary_color = primary_color
        self.outline_color = outline_color
        self.back_color = back_color
        self.bold = bold
        self.italic = italic
        self.outline = outline
        self.shadow = shadow
        self.alignment = alignment
        self.margin_v = margin_v
        self.margin_l = margin_l
        self.margin_r = margin_r

    def to_force_style(self) -> str:
        parts = [
            f"FontName={self.font_name}",
            f"FontSize={self.font_size}",
            f"PrimaryColour={self.primary_color}",
            f"OutlineColour={self.outline_color}",
            f"BackColour={self.back_color}",
            f"Bold={1 if self.bold else 0}",
            f"Italic={1 if self.italic else 0}",
            f"Outline={self.outline}",
            f"Shadow={self.shadow}",
            f"Alignment={self.alignment}",
            f"MarginV={self.margin_v}",
            f"MarginL={self.margin_l}",
            f"MarginR={self.margin_r}",
        ]
        return ",".join(parts)


class TextOverlay:
    """Texto personalizado superpuesto en el video (nombre de canal, redes, etc.)"""
    def __init__(
        self,
        text: str = "Mi Canal",
        font_name: str = "Arial",
        font_size: int = 36,
        color: str = "white",       # Nombre de color o hex #RRGGBB
        outline_color: str = "black",
        outline_width: int = 2,
        x: str = "50",              # Puede ser número o expresión FFmpeg: "w-tw-20"
        y: str = "50",
        bold: bool = False,
        start_sec: float = 0,       # -1 = todo el video
        end_sec: float = -1,
        enabled: bool = True,
        shadow: int = 1,
    ):
        self.text = text
        self.font_name = font_name
        self.font_size = font_size
        self.color = color
        self.outline_color = outline_color
        self.outline_width = outline_width
        self.x = x
        self.y = y
        self.bold = bold
        self.start_sec = start_sec
        self.end_sec = end_sec
        self.enabled = enabled
        self.shadow = shadow

    def to_drawtext_filter(self, in_label: str, out_label: str) -> str:
        """Genera el filtro drawtext para este overlay."""
        text_escaped = (self.text
                        .replace("\\", "\\\\")
                        .replace("'", "\\'")
                        .replace(":", "\\:")
                        .replace(",", "\\,"))

        import os
        font_path = ""
        # Buscamos en fuentes de Windows la más cercana
        win_fonts = "C:/Windows/Fonts"
        for ext in [".ttf", ".otf"]:
            p = os.path.join(win_fonts, self.font_name.lower() + ext)
            if os.path.exists(p):
                font_path = p.replace("\\", "/").replace(":", "\\:")
                break
        if not font_path:
            # Fallback a un Arial seguro
            font_path = "C\\:/Windows/Fonts/arial.ttf"

        parts = [
            f"text='{text_escaped}'",
            f"fontfile='{font_path}'",
            f"fontsize={self.font_size}",
            f"fontcolor={self.color}",
            f"borderw={self.outline_width}",
            f"bordercolor={self.outline_color}",
            f"shadowx={self.shadow}",
            f"shadowy={self.shadow}",
            f"x={self.x}",
            f"y={self.y}",
        ]

        if self.start_sec >= 0 and self.end_sec > self.start_sec:
            parts.append(f"enable='between(t,{self.start_sec},{self.end_sec})'")

        filter_str = ":".join(parts)
        return f"[{in_label}]drawtext={filter_str}[{out_label}]"


class ImageOverlay:
    """Imagen superpuesta en el video (logo, watermark, etc.)"""
    def __init__(
        self,
        image_path: str = "",
        x: str = "10",           # posicion X (px o expresion)
        y: str = "10",           # posicion Y
        width: int = 0,          # 0 = tamano original
        height: int = 0,
        opacity: float = 1.0,    # 0.0 a 1.0
        start_sec: float = -1,   # -1 = todo el video
        end_sec: float = -1,
        enabled: bool = True,
    ):
        self.image_path = image_path
        self.x = x
        self.y = y
        self.width = width
        self.height = height
        self.opacity = max(0.0, min(1.0, opacity))
        self.start_sec = start_sec
        self.end_sec = end_sec
        self.enabled = enabled

    def get_input_index(self, base_input_index: int) -> int:
        """Retorna el indice de input stream para este overlay."""
        return base_input_index

    def build_scale_filter(self, img_label: str, scaled_label: str) -> str | None:
        """Construye el filtro de escala si es necesario."""
        if self.width > 0 and self.height > 0:
            return f"[{img_label}]scale={self.width}:{self.height}[{scaled_label}]"
        elif self.width > 0:
            return f"[{img_label}]scale={self.width}:-1[{scaled_label}]"
        elif self.height > 0:
            return f"[{img_label}]scale=-1:{self.height}[{scaled_label}]"
        return None  # Sin escala

    def to_overlay_filter(self, video_label: str, img_label: str, out_label: str) -> str:
        """Genera el filtro overlay para esta imagen."""
        x = self.x
        y = self.y

        enable_expr = ""
        if self.start_sec >= 0 and self.end_sec > self.start_sec:
            enable_expr = f":enable='between(t,{self.start_sec},{self.end_sec})'"

        if self.opacity < 1.0:
            # Aplica alpha antes del overlay
            alpha_filter = f"[{img_label}]format=rgba,colorchannelmixer=aa={self.opacity:.2f}[{img_label}_a]"
            overlay = f"[{video_label}][{img_label}_a]overlay=x={x}:y={y}{enable_expr}[{out_label}]"
            return alpha_filter + ";" + overlay
        else:
            return f"[{video_label}][{img_label}]overlay=x={x}:y={y}{enable_expr}[{out_label}]"

class ChapterTextConfig:
    """Configuración del texto de capítulo superpuesto en cada segmento exportado."""
    def __init__(
        self,
        enabled: bool = False,
        text_format: str = "Capítulo {N}",   # {N} se reemplaza con el número
        font_name: str = "Arial",
        font_size: int = 48,
        color: str = "white",
        outline_color: str = "black",
        outline_width: int = 3,
        x: str = "50",             # px desde izquierda
        y: str = "50",             # px desde arriba
        duration_sec: float = 5.0, # Segundos que aparece el texto
        bold: bool = True,
    ):
        self.enabled = enabled
        self.text_format = text_format
        self.font_name = font_name
        self.font_size = font_size
        self.color = color
        self.outline_color = outline_color
        self.outline_width = outline_width
        self.x = x
        self.y = y
        self.duration_sec = duration_sec
        self.bold = bold

    def to_overlay(self, chapter_number: int) -> TextOverlay:
        """Genera un TextOverlay para el número de capítulo dado."""
        text = self.text_format.replace("{N}", str(chapter_number))
        return TextOverlay(
            text=text,
            font_name=self.font_name,
            font_size=self.font_size,
            color=self.color,
            outline_color=self.outline_color,
            outline_width=self.outline_width,
            x=self.x,
            y=self.y,
            bold=self.bold,
            start_sec=0,
            end_sec=self.duration_sec,
            enabled=True,
        )


class LayoutConfig:
    """Configuración del layout de video de reacción."""
    def __init__(
        self,
        cam_w: int = 400, cam_h: int = 300, cam_x: int = 0, cam_y: int = 0,
        content_w: int = 1280, content_h: int = 720, content_x: int = 0, content_y: int = 0,
        cam_on_top: bool = True,
        output_width: int = 1080,
        cam_height_ratio: float = 0.35,
    ):
        self.cam_w = cam_w
        self.cam_h = cam_h
        self.cam_x = cam_x
        self.cam_y = cam_y
        self.content_w = content_w
        self.content_h = content_h
        self.content_x = content_x
        self.content_y = content_y
        self.cam_on_top = cam_on_top
        self.output_width = output_width
        self.cam_height_ratio = cam_height_ratio


class FFmpegHandler:
    def __init__(self):
        self._process = None
        self._is_cancelled = False

    def convert_srt_to_ass(self, srt_path: str, style: SubtitleStyle, out_w: int, out_h: int) -> str:
        """Convierte SRT a ASS directamente asegurando resolución y estilo precisos."""
        import re
        ass_path = srt_path.replace(".srt", ".ass")
        
        # Mapping para ASS alignment [V4+ Styles]
        align = style.alignment
        
        # Color converting (ASS expects &HAABBGGRR o &HBBGGRR)
        # Our hex_to_ffmpeg_bgr produce &H00BBGGRR, which works for ASS.
        
        ass_header = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {out_w}
PlayResY: {out_h}
WrapStyle: 0

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,{style.font_name},{style.font_size},{style.primary_color},&H000000FF,{style.outline_color},{style.back_color},{-1 if style.bold else 0},{-1 if style.italic else 0},0,0,100,100,0,0,1,{style.outline},{style.shadow},{align},{style.margin_l},{style.margin_r},{style.margin_v},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
        
        with open(srt_path, "r", encoding="utf-8") as fsrt:
            content = fsrt.read()

        blocks = re.split(r'\n\n+', content.strip())
        
        def srt_time_to_ass(t_str):
            # SRT: 00:00:01,000 -> ASS: 0:00:01.00
            t_str = t_str.replace(",", ".")
            parts = t_str.split(":")
            if len(parts) == 3:
                h, m, s = parts
                h = str(int(h))
                s_parts = s.split(".")
                if len(s_parts) == 2:
                    s_sec, s_ms = s_parts
                    s = f"{s_sec}.{s_ms[:2]}"
                return f"{h}:{m}:{s}"
            return t_str
            
        ass_events = []
        for block in blocks:
            lines = block.split('\n')
            if len(lines) >= 3:
                times = lines[1].split(' --> ')
                if len(times) == 2:
                    start_t = srt_time_to_ass(times[0].strip())
                    end_t = srt_time_to_ass(times[1].strip())
                    text = "\\N".join(lines[2:])
                    # Remove SRT tags if any
                    text = re.sub(r'<[^>]+>', '', text)
                    ass_events.append(f"Dialogue: 0,{start_t},{end_t},Default,,0,0,0,,{text}")
                    
        with open(ass_path, "w", encoding="utf-8") as fass:
            fass.write(ass_header)
            fass.write("\n".join(ass_events) + "\n")
            
        return ass_path

    def build_filter_complex(
        self,
        layout: LayoutConfig,
        srt_path: str | None,
        subtitle_style: SubtitleStyle | None,
        text_overlays: list | None = None,
        chapter_overlay: TextOverlay | None = None,
        image_overlays: list | None = None,
        extra_inputs: list | None = None,   # rutas de imagenes adicionales
        start_sec: float = 0,
    ) -> tuple[str, str]:
        """Construye el filtro complejo de FFmpeg."""
        cam_crop = f"{layout.cam_w}:{layout.cam_h}:{layout.cam_x}:{layout.cam_y}"
        content_crop = f"{layout.content_w}:{layout.content_h}:{layout.content_x}:{layout.content_y}"
        out_w = layout.output_width
        out_h = int(out_w * 16 / 9)

        filters = []
        cam_h_px = int(out_h * layout.cam_height_ratio)
        content_h_px = out_h - cam_h_px

        filters.append(f"[0:v]crop={cam_crop},scale={out_w}:{cam_h_px}:force_original_aspect_ratio=increase,crop={out_w}:{cam_h_px}[cam]")
        filters.append(f"[0:v]crop={content_crop},scale={out_w}:{content_h_px}:force_original_aspect_ratio=increase,crop={out_w}:{content_h_px}[content]")

        if layout.cam_on_top:
            filters.append(f"[cam][content]vstack[stacked]")
        else:
            filters.append(f"[content][cam]vstack[stacked]")

        current_label = "stacked"
        overlay_counter = 0

        # Subtitulos
        if srt_path and subtitle_style:
            ass_path = self.convert_srt_to_ass(srt_path, subtitle_style, out_w, out_h)
            ass_escaped = ass_path.replace("\\", "/").replace(":", "\\:")
            # Se añade fontsdir para evitar el error 'Cannot load default config file' en Windows libass
            libass_opts = f"fontsdir='C\\:/Windows/Fonts'"
            next_label = f"v{overlay_counter}"
            if start_sec > 0:
                filters.append(
                    f"[{current_label}]setpts=PTS+{start_sec}/TB,subtitles='{ass_escaped}':{libass_opts},setpts=PTS-STARTPTS[{next_label}]"
                )
            else:
                filters.append(
                    f"[{current_label}]subtitles='{ass_escaped}':{libass_opts}[{next_label}]"
                )
            current_label = next_label
            overlay_counter += 1

        # Texto personalizado
        if text_overlays:
            for overlay in text_overlays:
                if overlay.enabled and overlay.text.strip():
                    next_label = f"v{overlay_counter}"
                    filters.append(overlay.to_drawtext_filter(current_label, next_label))
                    current_label = next_label
                    overlay_counter += 1

        # Capitulo
        if chapter_overlay and chapter_overlay.enabled and chapter_overlay.text.strip():
            next_label = f"v{overlay_counter}"
            filters.append(chapter_overlay.to_drawtext_filter(current_label, next_label))
            current_label = next_label
            overlay_counter += 1

        # Imagenes superpuestas
        if image_overlays and extra_inputs:
            img_input_idx = 1  # El input 0 es el video principal
            for img_ov in image_overlays:
                if not img_ov.enabled or not img_ov.image_path:
                    continue

                img_label_raw = f"img{overlay_counter}_raw"
                img_label = f"img{overlay_counter}"

                # Escalar la imagen si es necesario
                scale_filter = img_ov.build_scale_filter(f"{img_input_idx}:v", img_label_raw)
                if scale_filter:
                    filters.append(scale_filter)
                    src_label = img_label_raw
                else:
                    # Renombrar el stream directamente
                    filters.append(f"[{img_input_idx}:v]copy[{img_label_raw}]")
                    src_label = img_label_raw

                next_label = f"v{overlay_counter}"
                filters.append(
                    img_ov.to_overlay_filter(current_label, src_label, next_label)
                )
                current_label = next_label
                overlay_counter += 1
                img_input_idx += 1

        return ";".join(filters), current_label

    def _run_process(self, cmd, total_duration, progress_callback, log_callback, done_callback):
        """Worker interno para ejecutar FFmpeg y reportar progreso."""
        try:
            self._process = subprocess.Popen(
                cmd,
                stderr=subprocess.PIPE,
                stdout=subprocess.DEVNULL,
                text=True,
                encoding="utf-8",
                errors="replace",
            )
            for line in self._process.stderr:
                line = line.rstrip()
                if log_callback:
                    log_callback(line)
                if progress_callback and total_duration > 0:
                    pct = parse_ffmpeg_progress(line, total_duration)
                    if pct is not None:
                        progress_callback(pct)

            self._process.wait()
            code = self._process.returncode
            if done_callback:
                done_callback(code == 0)
        except Exception as e:
            if log_callback:
                log_callback(f"Error: {e}")
            if done_callback:
                done_callback(False)

    def render_segments(
        self,
        input_path: str,
        output_pattern: str,
        layout: LayoutConfig,
        srt_path: str | None,
        subtitle_style: SubtitleStyle | None,
        text_overlays: list | None = None,
        chapter_config: ChapterTextConfig | None = None,
        image_overlays: list | None = None,
        extra_inputs: list | None = None,
        segment_duration: int = 180,
        crf: int = 23,
        preset: str = "fast",
        total_duration: float = 0,
        progress_callback=None,
        log_callback=None,
        done_callback=None,
    ):
        """
        Modo automático: corta en segmentos de N segundos.
        NOTA: en modo automático, el capítulo no puede variar por segmento
        (FFmpeg segment no permite filtros distintos por parte). Se usa el
        capítulo como texto fijo si está habilitado.
        """
        def _run():
            # Si hay capítulo activado en modo auto, usar "Capítulo 1..." como texto fijo inicial
            chapter_ov = None
            if chapter_config and chapter_config.enabled:
                chapter_ov = chapter_config.to_overlay(1)
                # Nota: en modo auto no podemos cambiar el texto por segmento con -f segment
                # Se mostrará "Capítulo 1" en toda la exportación.
                # El modo personalizado sí numera correctamente.

            filter_complex, map_label = self.build_filter_complex(
                layout, srt_path, subtitle_style, text_overlays, chapter_ov,
                image_overlays=image_overlays, extra_inputs=extra_inputs
            )

            cmd = [
                "ffmpeg", "-y",
                "-i", input_path,
            ]
            
            if extra_inputs:
                for img_path in extra_inputs:
                    cmd.extend(["-i", img_path])

            cmd.extend([
                "-filter_complex", filter_complex,
                "-map", f"[{map_label}]",
                "-map", "0:a?",
                "-c:v", "libx264",
                "-crf", str(crf),
                "-preset", preset,
                "-c:a", "aac",
                "-b:a", "192k",
                "-f", "segment",
                "-segment_time", str(segment_duration),
                "-reset_timestamps", "1",
                output_pattern
            ])

            if log_callback:
                log_callback("Iniciando FFmpeg (modo automatico)...")
            self._run_process(cmd, total_duration, progress_callback, log_callback, done_callback)

        thread = threading.Thread(target=_run, daemon=True)
        thread.start()
        return thread

    def render_custom_segments(
        self,
        input_path: str,
        output_dir: str,
        output_base: str,
        cut_points: list,
        layout: LayoutConfig,
        srt_path: str | None,
        subtitle_style: SubtitleStyle | None,
        text_overlays: list | None = None,
        chapter_config: ChapterTextConfig | None = None,
        image_overlays: list | None = None,
        extra_inputs: list | None = None,
        crf: int = 23,
        preset: str = "fast",
        total_duration: float = 0,
        progress_callback=None,
        log_callback=None,
        done_callback=None,
    ):
        """
        Modo manual: renderiza cada segmento por separado con su número de capítulo.
        """
        def _run():
            all_ok = True
            times = [0.0] + sorted(cut_points) + [total_duration]
            segments = [(times[i], times[i+1]) for i in range(len(times) - 1)]

            for idx, (start, end) in enumerate(segments):
                if self._is_cancelled:
                    break
                chapter_num = idx + 1
                out_file = os.path.join(output_dir, f"{output_base}_parte_{chapter_num:03d}.mp4")
                duration = end - start

                # Capítulo individual para este segmento
                chapter_ov = None
                if chapter_config and chapter_config.enabled:
                    chapter_ov = chapter_config.to_overlay(chapter_num)

                filter_complex, map_label = self.build_filter_complex(
                    layout, srt_path, subtitle_style, text_overlays, chapter_ov,
                    image_overlays=image_overlays, extra_inputs=extra_inputs,
                    start_sec=start
                )

                cmd = [
                    "ffmpeg", "-y",
                    "-ss", str(start),
                    "-t", str(duration),
                    "-i", input_path,
                ]

                if extra_inputs:
                    for img_path in extra_inputs:
                        cmd.extend(["-i", img_path])

                cmd.extend([
                    "-filter_complex", filter_complex,
                    "-map", f"[{map_label}]",
                    "-map", "0:a?",
                    "-c:v", "libx264",
                    "-crf", str(crf),
                    "-preset", preset,
                    "-c:a", "aac",
                    "-b:a", "192k",
                    out_file
                ])

                if log_callback:
                    log_callback(
                        f"\nRenderizando parte {chapter_num}/{len(segments)}: "
                        f"{seconds_to_hms(start)} -> {seconds_to_hms(end)}"
                    )

                segment_offset = (idx / len(segments)) * 100

                def _seg_progress(pct):
                    if progress_callback:
                        progress_callback(segment_offset + pct / len(segments))

                def _seg_done(ok):
                    nonlocal all_ok
                    if not ok:
                        all_ok = False

                try:
                    self._process = subprocess.Popen(
                        cmd, stderr=subprocess.PIPE, stdout=subprocess.DEVNULL,
                        text=True, encoding="utf-8", errors="replace",
                    )
                    for line in self._process.stderr:
                        line = line.rstrip()
                        if log_callback:
                            log_callback(line)
                        if duration > 0:
                            seg_pct = parse_ffmpeg_progress(line, duration)
                            if seg_pct is not None:
                                if progress_callback:
                                    progress_callback(segment_offset + seg_pct / len(segments))
                    self._process.wait()
                    if self._process.returncode != 0:
                        all_ok = False
                except Exception as e:
                    if log_callback:
                        log_callback(f"Error en parte {chapter_num}: {e}")
                    all_ok = False

                if self._is_cancelled:
                    all_ok = False
                    break

            if done_callback:
                done_callback(all_ok)

        thread = threading.Thread(target=_run, daemon=True)
        thread.start()
        return thread

    def cancel(self):
        self._is_cancelled = True
        if self._process and self._process.poll() is None:
            self._process.terminate()


# Constantes
COLORES_PREDEFINIDOS = {
    "Blanco":   "&H00FFFFFF",
    "Amarillo": "&H0000FFFF",
    "Cian":     "&H00FFFF00",
    "Verde":    "&H0000FF00",
    "Naranja":  "&H000080FF",
    "Rosa":     "&H00FF69B4",
    "Rojo":     "&H000000FF",
    "Negro":    "&H00000000",
}

PRESETS_CALIDAD = {
    "Alta (lento)":      ("18", "slow"),
    "Buena (normal)":    ("23", "fast"),
    "Rapida (menor MB)": ("28", "veryfast"),
}
