"""
downloader_panel.py — Descargador de VODs de Twitch/YouTube con yt-dlp
"""
import os
import re
import threading
import subprocess
import customtkinter as ctk
from tkinter import filedialog
from core.video_utils import hms_to_seconds, seconds_to_hms
from core.paths import find_ytdlp


class DownloaderPanel(ctk.CTkFrame):
    def __init__(self, master, on_download_complete=None, **kwargs):
        super().__init__(master, fg_color="transparent", **kwargs)
        self.on_download_complete = on_download_complete
        self._process = None
        self._is_downloading = False

        self.url_var = ctk.StringVar()
        self.start_var = ctk.StringVar(value="00:00:00")
        self.end_var = ctk.StringVar(value="00:10:00")
        self.output_dir_var = ctk.StringVar(
            value=os.path.join(os.path.expanduser("~"), "Downloads")
        )
        self.output_name_var = ctk.StringVar(value="vod_descargado")
        self.quality_var = ctk.StringVar(value="Mejor disponible (1080p)")

        self._build_ui()

    def _build_ui(self):
        ctk.CTkLabel(
            self, text="📥 Descargar VOD de Twitch / YouTube",
            font=ctk.CTkFont(family="Segoe UI", size=22, weight="bold"),
            anchor="w"
        ).pack(fill="x", padx=32, pady=(28, 4))

        ctk.CTkLabel(
            self,
            text="Pega el enlace del VOD y define la sección que quieres descargar",
            font=ctk.CTkFont(family="Segoe UI", size=13),
            text_color="#8899AA",
            anchor="w"
        ).pack(fill="x", padx=32, pady=(0, 20))

        main = ctk.CTkFrame(self, fg_color="transparent")
        main.pack(fill="both", expand=True, padx=32, pady=(0, 24))
        main.columnconfigure(0, weight=1)
        main.columnconfigure(1, weight=1)

        left = ctk.CTkFrame(main, fg_color="transparent")
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 12))

        right = ctk.CTkFrame(main, fg_color="transparent")
        right.grid(row=0, column=1, sticky="nsew", padx=(12, 0))

        self._build_url_section(left)
        self._build_time_section(left)
        self._build_output_section(left)
        self._build_download_section(left)
        self._build_log_section(right)
        self._build_info_section(right)

    def _build_url_section(self, parent):
        frame = ctk.CTkFrame(parent, fg_color="#1A2030", corner_radius=12)
        frame.pack(fill="x", pady=(0, 16))

        ctk.CTkLabel(
            frame, text="🔗 Enlace del VOD",
            font=ctk.CTkFont(family="Segoe UI", size=14, weight="bold"),
            anchor="w"
        ).pack(fill="x", padx=16, pady=(14, 8))

        ctk.CTkLabel(
            frame,
            text="Twitch: https://www.twitch.tv/videos/123456789\nYouTube: https://www.youtube.com/watch?v=xxxxx",
            font=ctk.CTkFont(family="Segoe UI", size=11),
            text_color="#445566",
            justify="left",
            anchor="w"
        ).pack(fill="x", padx=16, pady=(0, 6))

        url_row = ctk.CTkFrame(frame, fg_color="transparent")
        url_row.pack(fill="x", padx=16, pady=(0, 14))

        self.url_entry = ctk.CTkEntry(
            url_row,
            textvariable=self.url_var,
            placeholder_text="Pega aquí el enlace del VOD...",
            font=ctk.CTkFont(family="Segoe UI", size=13),
            fg_color="#0D1117",
            height=40,
        )
        self.url_entry.pack(side="left", fill="x", expand=True)

        ctk.CTkButton(
            url_row,
            text="✕",
            width=36, height=40,
            fg_color="#2A1A1A",
            hover_color="#7F1D1D",
            font=ctk.CTkFont(size=14),
            command=lambda: self.url_var.set(""),
        ).pack(side="left", padx=(8, 0))

    def _build_time_section(self, parent):
        frame = ctk.CTkFrame(parent, fg_color="#1A2030", corner_radius=12)
        frame.pack(fill="x", pady=(0, 16))

        ctk.CTkLabel(
            frame, text="⏱ Sección a Descargar",
            font=ctk.CTkFont(family="Segoe UI", size=14, weight="bold"),
            anchor="w"
        ).pack(fill="x", padx=16, pady=(14, 8))

        ctk.CTkLabel(
            frame,
            text="Define el rango de tiempo que quieres (HH:MM:SS)",
            font=ctk.CTkFont(size=11),
            text_color="#445566",
            anchor="w"
        ).pack(fill="x", padx=16, pady=(0, 8))

        time_grid = ctk.CTkFrame(frame, fg_color="transparent")
        time_grid.pack(fill="x", padx=16, pady=(0, 12))

        # Inicio
        ctk.CTkLabel(time_grid, text="Desde:", font=ctk.CTkFont(size=12), text_color="#8899AA", anchor="w").grid(row=0, column=0, sticky="w")
        start_entry = ctk.CTkEntry(
            time_grid, textvariable=self.start_var,
            width=110, font=ctk.CTkFont(family="Consolas", size=14),
            fg_color="#0D1117", justify="center",
        )
        start_entry.grid(row=0, column=1, padx=(8, 24))

        # Fin
        ctk.CTkLabel(time_grid, text="Hasta:", font=ctk.CTkFont(size=12), text_color="#8899AA", anchor="w").grid(row=0, column=2, sticky="w")
        end_entry = ctk.CTkEntry(
            time_grid, textvariable=self.end_var,
            width=110, font=ctk.CTkFont(family="Consolas", size=14),
            fg_color="#0D1117", justify="center",
        )
        end_entry.grid(row=0, column=3, padx=(8, 0))

        # Duración estimada
        self.duration_label = ctk.CTkLabel(
            frame,
            text="Duración: 00:10:00",
            font=ctk.CTkFont(size=12),
            text_color="#4ADE80",
        )
        self.duration_label.pack(padx=16, pady=(0, 12), anchor="w")

        # Actualizar duración cuando cambian los campos
        self.start_var.trace_add("write", self._update_duration)
        self.end_var.trace_add("write", self._update_duration)

        # Presets de tiempo
        presets_frame = ctk.CTkFrame(frame, fg_color="transparent")
        presets_frame.pack(fill="x", padx=16, pady=(0, 14))

        ctk.CTkLabel(presets_frame, text="Presets:", font=ctk.CTkFont(size=11), text_color="#445566").pack(side="left")

        for label, start, end in [
            ("Primeros 3 min", "00:00:00", "00:03:00"),
            ("Primeros 10 min", "00:00:00", "00:10:00"),
            ("Primeros 30 min", "00:00:00", "00:30:00"),
            ("1h completa", "00:00:00", "01:00:00"),
        ]:
            ctk.CTkButton(
                presets_frame,
                text=label,
                font=ctk.CTkFont(size=10),
                width=90, height=26,
                fg_color="#1E3A5F",
                hover_color="#2563EB",
                corner_radius=6,
                command=lambda s=start, e=end: self._set_time_preset(s, e),
            ).pack(side="left", padx=(6, 0))

    def _build_output_section(self, parent):
        frame = ctk.CTkFrame(parent, fg_color="#1A2030", corner_radius=12)
        frame.pack(fill="x", pady=(0, 16))

        ctk.CTkLabel(
            frame, text="📂 Configuración de Descarga",
            font=ctk.CTkFont(family="Segoe UI", size=14, weight="bold"),
            anchor="w"
        ).pack(fill="x", padx=16, pady=(14, 8))

        # Nombre
        ctk.CTkLabel(frame, text="Nombre del archivo:", font=ctk.CTkFont(size=12), text_color="#8899AA", anchor="w").pack(fill="x", padx=16)
        ctk.CTkEntry(
            frame, textvariable=self.output_name_var,
            font=ctk.CTkFont(size=13), fg_color="#0D1117",
        ).pack(fill="x", padx=16, pady=(4, 10))

        # Calidad
        ctk.CTkLabel(frame, text="Calidad:", font=ctk.CTkFont(size=12), text_color="#8899AA", anchor="w").pack(fill="x", padx=16)
        ctk.CTkOptionMenu(
            frame,
            values=[
                "Mejor disponible (1080p)",
                "1080p (preferido)",
                "720p",
                "480p (más rápido)",
                "Solo audio (MP3)",
            ],
            variable=self.quality_var,
            font=ctk.CTkFont(size=12),
            fg_color="#0D1117",
            button_color="#2563EB",
        ).pack(fill="x", padx=16, pady=(4, 10))

        # Directorio
        ctk.CTkLabel(frame, text="Guardar en:", font=ctk.CTkFont(size=12), text_color="#8899AA", anchor="w").pack(fill="x", padx=16)
        dir_row = ctk.CTkFrame(frame, fg_color="transparent")
        dir_row.pack(fill="x", padx=16, pady=(4, 14))

        ctk.CTkEntry(dir_row, textvariable=self.output_dir_var, font=ctk.CTkFont(size=11), fg_color="#0D1117").pack(side="left", fill="x", expand=True)
        ctk.CTkButton(
            dir_row, text="📁",
            width=36, height=32,
            fg_color="#1E3A5F", hover_color="#2563EB",
            command=self._browse_dir,
        ).pack(side="left", padx=(8, 0))

    def _build_download_section(self, parent):
        frame = ctk.CTkFrame(parent, fg_color="#1A2030", corner_radius=12)
        frame.pack(fill="x", pady=(0, 16))

        self.dl_btn = ctk.CTkButton(
            frame,
            text="Descargar Seccion",
            font=ctk.CTkFont(family="Segoe UI", size=15, weight="bold"),
            fg_color="#2563EB",
            hover_color="#1D4ED8",
            height=50,
            corner_radius=12,
            command=self._start_download,
        )
        self.dl_btn.pack(fill="x", padx=16, pady=(16, 8))

        self.cancel_btn = ctk.CTkButton(
            frame,
            text="Cancelar descarga",
            font=ctk.CTkFont(size=13),
            fg_color="#7F1D1D",
            hover_color="#991B1B",
            height=36,
            corner_radius=10,
            command=self._cancel_download,
            state="disabled",
        )
        self.cancel_btn.pack(fill="x", padx=16, pady=(0, 10))

        # Barra de progreso
        self.progress_bar = ctk.CTkProgressBar(
            frame, height=10,
            fg_color="#0D1117",
            progress_color="#2563EB",
        )
        self.progress_bar.set(0)
        self.progress_bar.pack(fill="x", padx=16, pady=(0, 6))

        # Fila de stats: % | MB descargado / total | velocidad | ETA
        stats_row = ctk.CTkFrame(frame, fg_color="transparent")
        stats_row.pack(fill="x", padx=16, pady=(0, 4))
        stats_row.columnconfigure(0, weight=1)
        stats_row.columnconfigure(1, weight=1)
        stats_row.columnconfigure(2, weight=1)
        stats_row.columnconfigure(3, weight=1)

        self.stat_pct   = ctk.CTkLabel(stats_row, text="0%",          font=ctk.CTkFont(family="Consolas", size=13, weight="bold"), text_color="#60A5FA")
        self.stat_size  = ctk.CTkLabel(stats_row, text="0 MB / ? MB", font=ctk.CTkFont(family="Consolas", size=11), text_color="#8899AA")
        self.stat_speed = ctk.CTkLabel(stats_row, text="-- MB/s",     font=ctk.CTkFont(family="Consolas", size=11), text_color="#8899AA")
        self.stat_eta   = ctk.CTkLabel(stats_row, text="ETA --:--",   font=ctk.CTkFont(family="Consolas", size=11), text_color="#8899AA")

        self.stat_pct.grid(row=0, column=0, sticky="w")
        self.stat_size.grid(row=0, column=1)
        self.stat_speed.grid(row=0, column=2)
        self.stat_eta.grid(row=0, column=3, sticky="e")

        self.progress_label = ctk.CTkLabel(
            frame, text="Listo para descargar",
            font=ctk.CTkFont(size=11), text_color="#445566",
        )
        self.progress_label.pack(pady=(2, 14))

    def _build_log_section(self, parent):
        frame = ctk.CTkFrame(parent, fg_color="#1A2030", corner_radius=12)
        frame.pack(fill="both", expand=True, pady=(0, 16))

        ctk.CTkLabel(
            frame, text="📋 Progreso de Descarga",
            font=ctk.CTkFont(family="Segoe UI", size=14, weight="bold"),
            anchor="w"
        ).pack(fill="x", padx=16, pady=(14, 8))

        self.log_box = ctk.CTkTextbox(
            frame,
            fg_color="#060B12",
            font=ctk.CTkFont(family="Consolas", size=11),
            corner_radius=8,
            state="disabled",
        )
        self.log_box.pack(fill="both", expand=True, padx=16, pady=(0, 14))

    def _build_info_section(self, parent):
        frame = ctk.CTkFrame(parent, fg_color="#1A2030", corner_radius=12)
        frame.pack(fill="x")

        ctk.CTkLabel(
            frame, text="ℹ️ Información",
            font=ctk.CTkFont(family="Segoe UI", size=14, weight="bold"),
            anchor="w"
        ).pack(fill="x", padx=16, pady=(14, 8))

        info_lines = [
            "• Compatible con Twitch VODs, YouTube, y más de 1000 sitios.",
            "• Los VODs de Twitch deben ser públicos o tener los permisos correctos.",
            "• La descarga puede tardar varios minutos según la duración y tu conexión.",
            "• Al terminar, el video se cargará automáticamente en el panel Importar.",
            "• yt-dlp descarga en la mejor calidad disponible por defecto.",
        ]
        for line in info_lines:
            ctk.CTkLabel(
                frame, text=line,
                font=ctk.CTkFont(size=11),
                text_color="#4A6A8A",
                anchor="w",
                justify="left",
            ).pack(fill="x", padx=16, pady=1)

        ctk.CTkFrame(frame, fg_color="transparent", height=12).pack()

    # ──────────────────────────────────────────── Lógica
    def _update_duration(self, *_):
        try:
            s = hms_to_seconds(self.start_var.get())
            e = hms_to_seconds(self.end_var.get())
            dur = max(0, e - s)
            self.duration_label.configure(text=f"Duración: {seconds_to_hms(dur)}")
        except Exception:
            pass

    def _set_time_preset(self, start: str, end: str):
        self.start_var.set(start)
        self.end_var.set(end)

    def _browse_dir(self):
        d = filedialog.askdirectory(title="Carpeta de descarga")
        if d:
            self.output_dir_var.set(d)

    def _get_format_string(self) -> str:
        q = self.quality_var.get()
        if "1080p (preferido)" in q:
            return "bestvideo[height<=1080]+bestaudio/best[height<=1080]"
        elif "720p" in q:
            return "bestvideo[height<=720]+bestaudio/best[height<=720]"
        elif "480p" in q:
            return "bestvideo[height<=480]+bestaudio/best[height<=480]"
        elif "Solo audio" in q:
            return "bestaudio"
        else:
            return "bestvideo+bestaudio/best"

    def _log(self, msg: str):
        def _upd():
            self.log_box.configure(state="normal")
            self.log_box.insert("end", msg + "\n")
            self.log_box.see("end")
            self.log_box.configure(state="disabled")
        self.after(0, _upd)

    def _set_progress(self, pct: float, downloaded_mb: float = 0,
                       total_mb: float = 0, speed: str = "", eta: str = ""):
        """Actualiza barra de progreso y todos los labels de stats."""
        def _upd():
            self.progress_bar.set(pct / 100)
            self.stat_pct.configure(text=f"{pct:.1f}%")

            if total_mb > 0:
                self.stat_size.configure(text=f"{downloaded_mb:.1f} MB / {total_mb:.1f} MB")
            elif downloaded_mb > 0:
                self.stat_size.configure(text=f"{downloaded_mb:.1f} MB descargados")

            if speed:
                self.stat_speed.configure(text=speed)
            if eta:
                self.stat_eta.configure(text=f"ETA {eta}")

        self.after(0, _upd)

    def _parse_ytdlp_line(self, line: str):
        """
        Parsea una linea de yt-dlp para extraer progreso.
        Formato tipico:
          [download]   5.2% of ~  1.23GiB at  5.23MiB/s ETA 03:42
          [download] 100% of    1.23GiB in 00:03:45 at  5.23MiB/s
        """
        if "[download]" not in line or "%" not in line:
            return

        try:
            # Porcentaje
            pct_m = re.search(r"([\d.]+)%", line)
            pct = float(pct_m.group(1)) if pct_m else 0.0

            # Tamano total: "of ~  1.23GiB" o "of    1.23GiB"
            total_mb = 0.0
            total_m = re.search(r"of\s+~?\s+([\d.]+)\s*(GiB|MiB|KiB|GB|MB|KB)", line)
            if total_m:
                val = float(total_m.group(1))
                unit = total_m.group(2)
                if "GiB" in unit or "GB" in unit:
                    total_mb = val * 1024
                elif "MiB" in unit or "MB" in unit:
                    total_mb = val
                elif "KiB" in unit or "KB" in unit:
                    total_mb = val / 1024

            downloaded_mb = (pct / 100) * total_mb if total_mb > 0 else 0.0

            # Velocidad: "at  5.23MiB/s"
            speed = ""
            speed_m = re.search(r"at\s+([\d.]+\s*(?:GiB|MiB|KiB|GB|MB|KB)/s)", line)
            if speed_m:
                speed = speed_m.group(1).replace("MiB", "MB").replace("GiB", "GB").replace("KiB", "KB")

            # ETA: "ETA 03:42"
            eta = ""
            eta_m = re.search(r"ETA\s+([\d:]+)", line)
            if eta_m:
                eta = eta_m.group(1)

            self._set_progress(pct, downloaded_mb, total_mb, speed, eta)

        except Exception:
            pass

    def _start_download(self):
        url = self.url_var.get().strip()
        if not url:
            self._log("Pega un enlace primero.")
            return
        if self._is_downloading:
            return

        try:
            start_str = self.start_var.get().strip()
            end_str = self.end_var.get().strip()
            output_dir = self.output_dir_var.get().strip()
            output_name = self.output_name_var.get().strip() or "vod_descargado"

            os.makedirs(output_dir, exist_ok=True)
            output_template = os.path.join(output_dir, f"{output_name}.%(ext)s")

            # Formato de sección: *HH:MM:SS-HH:MM:SS
            section = f"*{start_str}-{end_str}"
            fmt = self._get_format_string()

            ytdlp_cmd = find_ytdlp()
            if not ytdlp_cmd:
                self._log("[ERROR] yt-dlp no encontrado. Ejecuta: pip install yt-dlp")
                return

            cmd = ytdlp_cmd + [
                "--download-sections", section,
                "-f", fmt,
                "--merge-output-format", "mp4",
                "-o", output_template,
                "--newline",
                url,
            ]

            self._is_downloading = True
            self.dl_btn.configure(state="disabled", text="Descargando...")
            self.cancel_btn.configure(state="normal")
            self.progress_bar.set(0)
            self.progress_label.configure(text="Iniciando descarga...")

            self._log(f"Descargando seccion {start_str} -> {end_str}")
            self._log(f"URL: {url}")
            self._log(f"CMD: {' '.join(cmd)}\n")
        except Exception as e:
            self._is_downloading = False
            self.dl_btn.configure(state="normal", text="Descargar Seccion")
            self.cancel_btn.configure(state="disabled")
            self._log(f"❌ Error interno de preparacion: {e}")
            return

        def _run():
            try:
                self._process = subprocess.Popen(
                    cmd,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    # Crear nuevo grupo de procesos en Windows para poder
                    # cancelar correctamente con taskkill
                    creationflags=subprocess.CREATE_NEW_PROCESS_GROUP,
                )

                downloaded_file = None

                for line in self._process.stdout:
                    line = line.rstrip()
                    if line:
                        self._log(line)

                    # Parsear progreso enriquecido
                    self._parse_ytdlp_line(line)

                    # Detectar archivo de destino
                    if "Destination:" in line:
                        parts = line.split("Destination:")
                        if len(parts) > 1:
                            downloaded_file = parts[1].strip()

                self._process.wait()
                ok = self._process.returncode == 0

                # Si fue cancelado manualmente, returncode != 0 pero
                # _is_downloading ya es False — no mostrar error
                if not self._is_downloading:
                    return

                # Buscar MP4 generado si no lo detectamos en el log
                if ok and not downloaded_file:
                    for f in os.listdir(output_dir):
                        if f.startswith(output_name) and (f.endswith(".mp4") or f.endswith(".mkv")):
                            downloaded_file = os.path.join(output_dir, f)
                            break

                self.after(0, lambda: self._on_download_done(ok, downloaded_file))

            except Exception as e:
                if self._is_downloading:  # Solo mostrar error si no fue cancelacion manual
                    self._log(f"Error fatal: {e}")
                    self.after(0, lambda: self._on_download_done(False, None))

        threading.Thread(target=_run, daemon=True).start()

    def _on_download_done(self, ok: bool, filepath: str | None):
        self._is_downloading = False
        self.dl_btn.configure(state="normal", text="⬇️  Descargar Sección")
        self.cancel_btn.configure(state="disabled")

        if ok and filepath and os.path.exists(filepath):
            self.progress_bar.set(1)
            self.progress_label.configure(
                text=f"✅ Descargado: {os.path.basename(filepath)}", 
            )
            self._log(f"\n✅ Descarga completada: {filepath}")
            if self.on_download_complete:
                self.on_download_complete(filepath)
        elif ok:
            self.progress_bar.set(1)
            self.progress_label.configure(text="✅ Descarga completada")
            self._log("\n✅ Descarga completada (busca el archivo en la carpeta de salida)")
        else:
            self.progress_bar.set(0)
            self.progress_label.configure(text="❌ Error en la descarga")
            self._log("\n❌ La descarga falló. Revisa la URL y el log.")

    def _cancel_download(self):
        """Cancela la descarga terminando el arbol de procesos completo (Windows)."""
        self._is_downloading = False  # Marcar ANTES de matar el proceso

        if self._process and self._process.poll() is None:
            pid = self._process.pid
            try:
                # En Windows, taskkill /T mata el arbol completo (yt-dlp + ffmpeg hijos)
                subprocess.run(
                    ["taskkill", "/F", "/T", "/PID", str(pid)],
                    capture_output=True, timeout=5
                )
            except Exception:
                # Fallback: terminate normal
                try:
                    self._process.kill()
                except Exception:
                    pass

        self.dl_btn.configure(state="normal", text="Descargar Seccion")
        self.cancel_btn.configure(state="disabled")
        self.progress_bar.set(0)
        self.stat_pct.configure(text="0%")
        self.stat_size.configure(text="0 MB / ? MB")
        self.stat_speed.configure(text="-- MB/s")
        self.stat_eta.configure(text="ETA --:--")
        self.progress_label.configure(text="Cancelado por el usuario")
        self._log("\nDescarga cancelada.")
