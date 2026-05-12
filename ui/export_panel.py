"""
export_panel.py — Panel de configuración y exportación de segmentos de video
"""
import os
import customtkinter as ctk
import tkinter as tk
from tkinter import filedialog
from core.ffmpeg_handler import FFmpegHandler, PRESETS_CALIDAD, ChapterTextConfig
from core.video_utils import seconds_to_hms, hms_to_seconds


class ExportPanel(ctk.CTkFrame):
    def __init__(self, master, get_layout_fn, get_srt_fn, get_style_fn, get_video_meta_fn,
                 get_overlays_fn=None, get_images_fn=None, get_chapter_fn=None, **kwargs):
        super().__init__(master, fg_color="transparent", **kwargs)
        self.get_layout = get_layout_fn
        self.get_srt = get_srt_fn
        self.get_style = get_style_fn
        self.get_video_meta = get_video_meta_fn
        self.get_overlays = get_overlays_fn
        self.get_images = get_images_fn
        self.get_chapter = get_chapter_fn

        self.video_path = None
        self._handler = FFmpegHandler()
        self._cut_points = []
        self._is_rendering = False

        self.mode_var = ctk.StringVar(value="auto")
        self.segment_min_var = ctk.StringVar(value="3")
        self.output_dir_var = ctk.StringVar(value="")
        self.output_name_var = ctk.StringVar(value="reaccion")
        self.quality_var = ctk.StringVar(value="Buena (normal)")



        self._build_ui()

    def set_video_path(self, path: str):
        self.video_path = path
        meta = self.get_video_meta()
        dur = meta.get("duration", 0)
        self.timeline_canvas.delete("all")
        self._cut_points = []
        self._redraw_timeline()
        # Default output dir
        if not self.output_dir_var.get():
            default_dir = os.path.join(os.path.dirname(path), "clips_terminados")
            self.output_dir_var.set(default_dir)

    def _build_ui(self):
        ctk.CTkLabel(
            self, text="✂️ Exportar Segmentos",
            font=ctk.CTkFont(family="Segoe UI", size=22, weight="bold"),
            anchor="w"
        ).pack(fill="x", padx=32, pady=(28, 4))

        ctk.CTkLabel(
            self,
            text="Corta y exporta tu video en partes. Elige modo automático o define los puntos de corte tú mismo.",
            font=ctk.CTkFont(family="Segoe UI", size=13),
            text_color="#8899AA",
            anchor="w"
        ).pack(fill="x", padx=32, pady=(0, 20))

        main = ctk.CTkFrame(self, fg_color="transparent")
        main.pack(fill="both", expand=True, padx=32, pady=(0, 24))
        main.columnconfigure(0, weight=0)
        main.columnconfigure(1, weight=1)

        left = ctk.CTkFrame(main, fg_color="transparent")
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 16))
        left.configure(width=280)

        right = ctk.CTkFrame(main, fg_color="transparent")
        right.grid(row=0, column=1, sticky="nsew")

        self._build_mode_section(left)

        self._build_quality_section(left)
        self._build_output_section(left)
        self._build_render_section(left)

        self._build_timeline_section(right)
        self._build_log_section(right)

    def _build_mode_section(self, parent):
        frame = ctk.CTkFrame(parent, fg_color="#1A2030", corner_radius=12)
        frame.pack(fill="x", pady=(0, 16))

        ctk.CTkLabel(
            frame, text="📏 Modo de Corte",
            font=ctk.CTkFont(family="Segoe UI", size=14, weight="bold"),
            anchor="w"
        ).pack(fill="x", padx=16, pady=(14, 8))

        # Automático
        ctk.CTkRadioButton(
            frame,
            text="Automático (cada N minutos)",
            font=ctk.CTkFont(size=13),
            variable=self.mode_var,
            value="auto",
            command=self._on_mode_change,
        ).pack(anchor="w", padx=16, pady=4)

        self.auto_frame = ctk.CTkFrame(frame, fg_color="transparent")
        self.auto_frame.pack(fill="x", padx=24)

        auto_row = ctk.CTkFrame(self.auto_frame, fg_color="transparent")
        auto_row.pack(fill="x", pady=4)
        ctk.CTkLabel(auto_row, text="Duración por parte:", font=ctk.CTkFont(size=12), text_color="#8899AA").pack(side="left")
        ctk.CTkEntry(auto_row, textvariable=self.segment_min_var, width=50, font=ctk.CTkFont(size=13), fg_color="#0D1117").pack(side="left", padx=8)
        ctk.CTkLabel(auto_row, text="minutos", font=ctk.CTkFont(size=12), text_color="#8899AA").pack(side="left")

        # Manual
        ctk.CTkRadioButton(
            frame,
            text="Manual (timeline con marcadores)",
            font=ctk.CTkFont(size=13),
            variable=self.mode_var,
            value="manual",
            command=self._on_mode_change,
        ).pack(anchor="w", padx=16, pady=(8, 12))



    def _build_quality_section(self, parent):
        frame = ctk.CTkFrame(parent, fg_color="#1A2030", corner_radius=12)
        frame.pack(fill="x", pady=(0, 16))

        ctk.CTkLabel(
            frame, text="🎚 Calidad de Exportación",
            font=ctk.CTkFont(family="Segoe UI", size=14, weight="bold"),
            anchor="w"
        ).pack(fill="x", padx=16, pady=(14, 8))

        ctk.CTkOptionMenu(
            frame,
            values=list(PRESETS_CALIDAD.keys()),
            variable=self.quality_var,
            font=ctk.CTkFont(size=13),
            fg_color="#0D1117",
            button_color="#2563EB",
            button_hover_color="#1D4ED8",
        ).pack(fill="x", padx=16, pady=(0, 14))

        ctk.CTkLabel(
            frame,
            text="Alta = mejor calidad pero más lento\nRápida = menor tamaño pero peor calidad",
            font=ctk.CTkFont(size=11),
            text_color="#445566",
            justify="left",
        ).pack(fill="x", padx=16, pady=(0, 12))

    def _build_output_section(self, parent):
        frame = ctk.CTkFrame(parent, fg_color="#1A2030", corner_radius=12)
        frame.pack(fill="x", pady=(0, 16))

        ctk.CTkLabel(
            frame, text="📂 Salida",
            font=ctk.CTkFont(family="Segoe UI", size=14, weight="bold"),
            anchor="w"
        ).pack(fill="x", padx=16, pady=(14, 8))

        # Nombre base
        ctk.CTkLabel(frame, text="Nombre base de los archivos:", font=ctk.CTkFont(size=12), text_color="#8899AA", anchor="w").pack(fill="x", padx=16)
        ctk.CTkEntry(frame, textvariable=self.output_name_var, font=ctk.CTkFont(size=13), fg_color="#0D1117").pack(fill="x", padx=16, pady=(4, 10))

        # Directorio
        ctk.CTkLabel(frame, text="Directorio de salida:", font=ctk.CTkFont(size=12), text_color="#8899AA", anchor="w").pack(fill="x", padx=16)
        dir_row = ctk.CTkFrame(frame, fg_color="transparent")
        dir_row.pack(fill="x", padx=16, pady=(4, 14))

        ctk.CTkEntry(dir_row, textvariable=self.output_dir_var, font=ctk.CTkFont(size=11), fg_color="#0D1117").pack(side="left", fill="x", expand=True)
        ctk.CTkButton(
            dir_row, text="📁",
            width=36, height=32,
            fg_color="#1E3A5F",
            hover_color="#2563EB",
            command=self._browse_output_dir,
        ).pack(side="left", padx=(8, 0))

    def _build_render_section(self, parent):
        frame = ctk.CTkFrame(parent, fg_color="#1A2030", corner_radius=12)
        frame.pack(fill="x", pady=(0, 16))

        self.render_btn = ctk.CTkButton(
            frame,
            text="🚀  Iniciar Renderizado",
            font=ctk.CTkFont(family="Segoe UI", size=15, weight="bold"),
            fg_color="#16A34A",
            hover_color="#15803D",
            height=50,
            corner_radius=12,
            command=self._start_render,
        )
        self.render_btn.pack(fill="x", padx=16, pady=(16, 8))

        self.cancel_btn = ctk.CTkButton(
            frame,
            text="⏹ Cancelar",
            font=ctk.CTkFont(family="Segoe UI", size=13),
            fg_color="#7F1D1D",
            hover_color="#991B1B",
            height=36,
            corner_radius=10,
            command=self._cancel_render,
            state="disabled",
        )
        self.cancel_btn.pack(fill="x", padx=16, pady=(0, 8))

        self.progress_bar = ctk.CTkProgressBar(
            frame, height=10,
            fg_color="#0D1117",
            progress_color="#16A34A",
        )
        self.progress_bar.set(0)
        self.progress_bar.pack(fill="x", padx=16, pady=(4, 8))

        self.progress_label = ctk.CTkLabel(
            frame,
            text="Listo",
            font=ctk.CTkFont(family="Segoe UI", size=12),
            text_color="#8899AA",
        )
        self.progress_label.pack(pady=(0, 16))

    def _build_timeline_section(self, parent):
        frame = ctk.CTkFrame(parent, fg_color="#1A2030", corner_radius=12)
        frame.pack(fill="x", pady=(0, 16))

        header = ctk.CTkFrame(frame, fg_color="transparent")
        header.pack(fill="x", padx=16, pady=(14, 8))

        ctk.CTkLabel(
            header, text="⏱ Timeline (modo manual)",
            font=ctk.CTkFont(family="Segoe UI", size=14, weight="bold"),
        ).pack(side="left")

        add_btn = ctk.CTkButton(
            header, text="+ Agregar corte",
            font=ctk.CTkFont(size=12),
            width=120, height=28,
            fg_color="#1E3A5F", hover_color="#2563EB",
            corner_radius=6,
            command=self._add_cut_manual,
        )
        add_btn.pack(side="right")

        clear_btn = ctk.CTkButton(
            header, text="🗑 Limpiar",
            font=ctk.CTkFont(size=12),
            width=80, height=28,
            fg_color="#3F1A1A", hover_color="#7F1D1D",
            corner_radius=6,
            command=self._clear_cuts,
        )
        clear_btn.pack(side="right", padx=(0, 8))

        # Canvas del timeline
        self.timeline_canvas = tk.Canvas(
            frame,
            height=80,
            bg="#0D1117",
            highlightthickness=0,
            cursor="crosshair",
        )
        self.timeline_canvas.pack(fill="x", padx=16, pady=(0, 8))
        self.timeline_canvas.bind("<Button-1>", self._on_timeline_click)
        self.timeline_canvas.bind("<Configure>", lambda e: self._redraw_timeline())

        # Lista de puntos de corte
        self.cuts_frame = ctk.CTkScrollableFrame(frame, fg_color="#0D1117", height=100, corner_radius=8)
        self.cuts_frame.pack(fill="x", padx=16, pady=(0, 14))

        self.cuts_label = ctk.CTkLabel(
            self.cuts_frame,
            text="Sin cortes definidos. Haz clic en el timeline para agregar.",
            font=ctk.CTkFont(size=11),
            text_color="#445566",
        )
        self.cuts_label.pack(pady=8)

    def _build_log_section(self, parent):
        frame = ctk.CTkFrame(parent, fg_color="#1A2030", corner_radius=12)
        frame.pack(fill="both", expand=True)

        ctk.CTkLabel(
            frame, text="📋 Consola de Progreso",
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

    # ──────────────────────────────────────────── Timeline
    def _on_timeline_click(self, event):
        if self.mode_var.get() != "manual":
            return
        meta = self.get_video_meta()
        duration = meta.get("duration", 0)
        if duration <= 0:
            return
        w = self.timeline_canvas.winfo_width()
        frac = event.x / w
        secs = frac * duration
        self._add_cut(secs)

    def _add_cut_manual(self):
        win = ctk.CTkToplevel(self)
        win.title("Agregar punto de corte")
        win.geometry("300x180")
        win.grab_set()
        win.configure(fg_color="#0D1117")

        ctk.CTkLabel(win, text="Tiempo del corte (HH:MM:SS):", font=ctk.CTkFont(size=13)).pack(pady=20)
        var = ctk.StringVar(value="00:03:00")
        ctk.CTkEntry(win, textvariable=var, font=ctk.CTkFont(size=14), justify="center").pack(padx=32, fill="x")

        def ok():
            secs = hms_to_seconds(var.get())
            self._add_cut(secs)
            win.destroy()

        ctk.CTkButton(win, text="Agregar", fg_color="#2563EB", command=ok).pack(pady=16)

    def _add_cut(self, secs: float):
        meta = self.get_video_meta()
        duration = meta.get("duration", 0)
        if secs <= 0 or secs >= duration:
            return
        if secs not in self._cut_points:
            self._cut_points.append(secs)
            self._cut_points.sort()
        self._redraw_timeline()
        self._update_cuts_list()

    def _clear_cuts(self):
        self._cut_points.clear()
        self._redraw_timeline()
        self._update_cuts_list()

    def _redraw_timeline(self):
        canvas = self.timeline_canvas
        canvas.delete("all")
        w = canvas.winfo_width()
        h = canvas.winfo_height()
        if w <= 1:
            return

        meta = self.get_video_meta()
        duration = meta.get("duration", 0)

        # Fondo
        canvas.create_rectangle(0, 0, w, h, fill="#111827", outline="")

        if duration <= 0:
            canvas.create_text(w//2, h//2, text="Carga un video para ver el timeline", fill="#445566", font=("Segoe UI", 11))
            return

        # Barra base
        bar_y1, bar_y2 = 30, 60
        canvas.create_rectangle(10, bar_y1, w-10, bar_y2, fill="#1E3A5F", outline="")

        # Marcas de tiempo (cada minuto)
        mins = int(duration // 60)
        for m in range(0, mins+1):
            x = int(10 + (m * 60 / duration) * (w-20))
            canvas.create_line(x, bar_y1-6, x, bar_y1, fill="#2563EB", width=1)
            canvas.create_text(x, bar_y1-14, text=f"{m}m", fill="#445566", font=("Consolas", 9))

        # Segmentos entre cortes
        all_cuts = [0] + self._cut_points + [duration]
        colors = ["#1E3A5F", "#1E3A2A", "#3A1E1E", "#2A1E3A"]
        for i in range(len(all_cuts)-1):
            x1 = int(10 + (all_cuts[i] / duration) * (w-20))
            x2 = int(10 + (all_cuts[i+1] / duration) * (w-20))
            canvas.create_rectangle(x1, bar_y1, x2, bar_y2, fill=colors[i % len(colors)], outline="")
            mid = (x1 + x2) // 2
            canvas.create_text(mid, (bar_y1+bar_y2)//2, text=f"Parte {i+1}", fill="#6688AA", font=("Segoe UI", 9))

        # Marcadores de corte
        for cut in self._cut_points:
            x = int(10 + (cut / duration) * (w-20))
            canvas.create_line(x, 0, x, h, fill="#EF4444", width=2)
            canvas.create_text(x, h-10, text=seconds_to_hms(cut), fill="#EF4444", font=("Consolas", 8))

    def _update_cuts_list(self):
        for w in self.cuts_frame.winfo_children():
            w.destroy()

        if not self._cut_points:
            ctk.CTkLabel(
                self.cuts_frame,
                text="Sin cortes definidos.",
                font=ctk.CTkFont(size=11),
                text_color="#445566",
            ).pack(pady=8)
            return

        for i, cut in enumerate(self._cut_points):
            row = ctk.CTkFrame(self.cuts_frame, fg_color="transparent")
            row.pack(fill="x", pady=2)

            ctk.CTkLabel(
                row,
                text=f"✂ Corte {i+1}: {seconds_to_hms(cut)}",
                font=ctk.CTkFont(family="Consolas", size=12),
            ).pack(side="left", padx=8)

            ctk.CTkButton(
                row, text="✕",
                width=24, height=24,
                fg_color="#3F1A1A", hover_color="#7F1D1D",
                command=lambda s=cut: self._remove_cut(s),
            ).pack(side="right", padx=4)

    def _remove_cut(self, secs: float):
        if secs in self._cut_points:
            self._cut_points.remove(secs)
        self._redraw_timeline()
        self._update_cuts_list()

    def _on_mode_change(self):
        self._redraw_timeline()

    def _browse_output_dir(self):
        d = filedialog.askdirectory(title="Seleccionar carpeta de salida")
        if d:
            self.output_dir_var.set(d)

    def _log(self, msg: str):
        def _upd():
            self.log_box.configure(state="normal")
            self.log_box.insert("end", msg + "\n")
            self.log_box.see("end")
            self.log_box.configure(state="disabled")
        self.after(0, _upd)

    def _set_progress(self, pct: float):
        self.after(0, lambda: self.progress_bar.set(pct / 100))
        self.after(0, lambda: self.progress_label.configure(text=f"{pct:.1f}%"))

    def _start_render(self):
        if not self.video_path or not os.path.exists(self.video_path):
            self._log("⚠️ Primero carga un video")
            return

        if self._is_rendering:
            return

        output_dir = self.output_dir_var.get()
        os.makedirs(output_dir, exist_ok=True)

        layout = self.get_layout()
        srt_path = self.get_srt()
        style = self.get_style()
        meta = self.get_video_meta()
        total_duration = meta.get("duration", 0)
        quality_key = self.quality_var.get()
        crf_str, preset = PRESETS_CALIDAD.get(quality_key, ("23", "fast"))
        crf = int(crf_str)
        base_name = self.output_name_var.get() or "reaccion"

        self._is_rendering = True
        self.render_btn.configure(state="disabled", text="⏳ Renderizando...")
        self.cancel_btn.configure(state="normal")
        self.progress_bar.set(0)
        self.progress_label.configure(text="Iniciando...")

        def on_done(ok):
            self._is_rendering = False
            if ok:
                self.after(0, lambda: self.render_btn.configure(state="normal", text="🚀  Iniciar Renderizado"))
                self.after(0, lambda: self.cancel_btn.configure(state="disabled"))
                self.after(0, lambda: self.progress_bar.set(1))
                self.after(0, lambda: self.progress_label.configure(text="✅ ¡Exportación completada!", text_color="#4ADE80"))
                self._log("✅ ¡Exportación completada!")
                self._log(f"📂 Archivos en: {output_dir}")
            else:
                self.after(0, lambda: self.render_btn.configure(state="normal", text="🚀  Iniciar Renderizado"))
                self.after(0, lambda: self.cancel_btn.configure(state="disabled"))
                self._log("❌ Error en la exportación")

        try:
            image_overlays = self.get_images() if self.get_images else []
            extra_inputs = [ov.image_path for ov in image_overlays if ov.enabled and ov.image_path]

            if self.mode_var.get() == "auto":
                try:
                    mins = float(self.segment_min_var.get())
                except ValueError:
                    mins = 3
                seg_secs = int(mins * 60)
                pattern = os.path.join(output_dir, f"{base_name}_parte_%03d.mp4")

                self._handler.render_segments(
                    input_path=self.video_path,
                    output_pattern=pattern,
                    layout=layout,
                    srt_path=srt_path,
                    subtitle_style=style if srt_path else None,
                    text_overlays=self.get_overlays() if self.get_overlays else [],
                    chapter_config=self._get_chapter_config(),
                    image_overlays=image_overlays,
                    extra_inputs=extra_inputs,
                    segment_duration=seg_secs,
                    crf=crf,
                    preset=preset,
                    total_duration=total_duration,
                    progress_callback=self._set_progress,
                    log_callback=self._log,
                    done_callback=on_done,
                )
            else:
                self._handler.render_custom_segments(
                    input_path=self.video_path,
                    output_dir=output_dir,
                    output_base=base_name,
                    cut_points=self._cut_points,
                    layout=layout,
                    srt_path=srt_path,
                    subtitle_style=style if srt_path else None,
                    text_overlays=self.get_overlays() if self.get_overlays else [],
                    chapter_config=self.get_chapter() if self.get_chapter else None,
                    image_overlays=image_overlays,
                    extra_inputs=extra_inputs,
                    crf=crf,
                    preset=preset,
                    total_duration=total_duration,
                    progress_callback=self._set_progress,
                    log_callback=self._log,
                    done_callback=on_done,
                )
        except Exception as e:
            self._is_rendering = False
            self.render_btn.configure(state="normal", text="🚀  Iniciar Renderizado")
            self.cancel_btn.configure(state="disabled")
            self._log(f"❌ Error interno al preparar exportación: {str(e)}")


    def _cancel_render(self):
        self._handler.cancel()
        self._is_rendering = False
        self.render_btn.configure(state="normal", text="🚀  Iniciar Renderizado")
        self.cancel_btn.configure(state="disabled")
        self._log("⏹ Renderizado cancelado por el usuario")
