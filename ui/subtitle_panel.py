"""
subtitle_panel.py — Panel de subtítulos con progreso real, preview visual, texto e imagen
"""
import os
import threading
import customtkinter as ctk
import tkinter as tk
from tkinter import ttk, colorchooser, filedialog
from PIL import Image, ImageTk, ImageDraw, ImageFont
from core.whisper_handler import WhisperHandler, MODELOS_DISPONIBLES, IDIOMAS
from core.ffmpeg_handler import SubtitleStyle, TextOverlay, ImageOverlay, COLORES_PREDEFINIDOS, ChapterTextConfig
from core.video_utils import get_thumbnail

# Canvas para preview de subtítulos (vertical TikTok 9:16)
SUB_W = 240
SUB_H = 427   # 240 * 16/9

# Video de salida (referencia para mapear marginV)
VID_H = 1920

ALIGNMENT_MAP = {
    "Abajo centro": 2, "Arriba centro": 8, "Centro": 5,
    "Abajo izquierda": 1, "Abajo derecha": 3,
}


def hex_to_ffmpeg_bgr(hex_color: str) -> str:
    hex_color = hex_color.lstrip("#")
    r = int(hex_color[0:2], 16)
    g = int(hex_color[2:4], 16)
    b = int(hex_color[4:6], 16)
    return f"&H00{b:02X}{g:02X}{r:02X}"


class SubtitlePanel(ctk.CTkFrame):
    def __init__(self, master, get_layout_fn=None, **kwargs):
        super().__init__(master, fg_color="transparent", **kwargs)
        self.get_layout = get_layout_fn
        self.video_path = None
        self.srt_path = None
        self.segments = []
        self._handler = WhisperHandler()
        self._text_overlays: list[TextOverlay] = []
        self._image_overlays: list[ImageOverlay] = []
        self._frame_img: Image.Image | None = None
        self._frame_tk = None

        # Subtitle style vars
        self.model_var = ctk.StringVar(value="base")
        self.lang_var = ctk.StringVar(value="es")
        self.font_var = ctk.StringVar(value="Arial")
        self.size_var = ctk.StringVar(value="24")
        self.bold_var = ctk.BooleanVar(value=True)
        self.italic_var = ctk.BooleanVar(value=False)
        self.primary_color_hex = "#FFFFFF"
        self.outline_color_hex = "#000000"
        self.alignment_var = ctk.StringVar(value="Abajo centro")
        self.margin_v_var = ctk.IntVar(value=20)
        self.margin_l_var = ctk.IntVar(value=10)
        self.margin_r_var = ctk.IntVar(value=10)
        self.srt_path_var = ctk.StringVar(value="(carga un video primero)")

        # Chapter text config vars
        self.chapter_enabled_var = ctk.BooleanVar(value=False)
        self.chapter_format_var = ctk.StringVar(value="Capítulo {N}")
        self.chapter_font_var = ctk.StringVar(value="Arial")
        self.chapter_size_var = ctk.StringVar(value="48")
        self.chapter_color_var = ctk.StringVar(value="white")
        self.chapter_outline_var = ctk.StringVar(value="black")
        self.chapter_x_var = ctk.StringVar(value="50")
        self.chapter_y_var = ctk.StringVar(value="50")
        self.chapter_duration_var = ctk.StringVar(value="5")
        self.chapter_bold_var = ctk.BooleanVar(value=True)

        # Estado del drag del subtítulo en el preview
        self._sub_drag_active = False
        self._sub_y_px = int(SUB_H * 0.82)   # Posición Y inicial en canvas

        self._build_ui()
        self.size_var.trace_add("write", lambda *_: self.after(10, self._update_preview))

    # ──────── Getters públicos
    def set_video_path(self, path: str):
        if path != getattr(self, "video_path", None):
            self.video_path = path
            self._img_top_cache = None
            self._img_bot_cache = None
            default_srt = os.path.splitext(path)[0] + "_subtitulos.srt"
            self.srt_path = default_srt
            self.srt_path_var.set(default_srt)
            self._load_preview_frame()

    def get_srt_path(self) -> str | None:
        return self.srt_path if self.srt_path and os.path.exists(self.srt_path) else None

    def get_style(self) -> SubtitleStyle:
        return self._build_style()

    def get_text_overlays(self) -> list[TextOverlay]:
        return [o for o in self._text_overlays if o.enabled]

    def get_image_overlays(self) -> list[ImageOverlay]:
        return [o for o in self._image_overlays if o.enabled and o.image_path]

    def get_chapter_config(self) -> 'ChapterTextConfig | None':
        if not self.chapter_enabled_var.get():
            return None
        try:
            size = int(self.chapter_size_var.get())
        except ValueError:
            size = 48
        try:
            duration = float(self.chapter_duration_var.get())
        except ValueError:
            duration = 5.0
        return ChapterTextConfig(
            enabled=True,
            text_format=self.chapter_format_var.get(),
            font_name=self.chapter_font_var.get(),
            font_size=size,
            color=self.chapter_color_var.get(),
            outline_color=self.chapter_outline_var.get(),
            x=self.chapter_x_var.get(),
            y=self.chapter_y_var.get(),
            duration_sec=duration,
            bold=self.chapter_bold_var.get(),
        )

    def _build_style(self) -> SubtitleStyle:
        try:
            size_px = int(self.size_var.get())
        except ValueError:
            size_px = 48
            
        return SubtitleStyle(
            font_name=self.font_var.get(),
            font_size=size_px,
            primary_color=hex_to_ffmpeg_bgr(self.primary_color_hex),
            outline_color=hex_to_ffmpeg_bgr(self.outline_color_hex),
            bold=self.bold_var.get(),
            italic=self.italic_var.get(),
            alignment=ALIGNMENT_MAP.get(self.alignment_var.get(), 2),
            margin_v=self.margin_v_var.get(),
            margin_l=self.margin_l_var.get(),
            margin_r=self.margin_r_var.get(),
        )

    # ──────── Build UI
    def _build_ui(self):
        ctk.CTkLabel(
            self, text="💬 Subtítulos y Elementos",
            font=ctk.CTkFont(family="Segoe UI", size=22, weight="bold"),
            anchor="w"
        ).pack(fill="x", padx=32, pady=(28, 4))

        ctk.CTkLabel(
            self,
            text="Genera subtítulos automáticos, agrega textos, logos e imágenes con vista previa en tiempo real",
            font=ctk.CTkFont(family="Segoe UI", size=13),
            text_color="#8899AA", anchor="w"
        ).pack(fill="x", padx=32, pady=(0, 10))

        # Sub-tabs
        tab_bar = ctk.CTkFrame(self, fg_color="#0D1320", height=44, corner_radius=0)
        tab_bar.pack(fill="x", padx=32)
        tab_bar.pack_propagate(False)

        self._active_sub_tab = 0
        self._sub_tab_btns = []
        sub_tabs = ["🤖  Subtítulos IA", "✏️  Texto", "🖼  Imágenes"]
        self._sub_panels = []

        for i, label in enumerate(sub_tabs):
            active = (i == 0)
            btn = ctk.CTkButton(
                tab_bar, text=label,
                font=ctk.CTkFont(size=12),
                width=160, height=36,
                fg_color="#1A2535" if active else "transparent",
                hover_color="#1A2535",
                border_width=1 if active else 0,
                border_color="#7C3AED" if active else "#0D1320",
                text_color="#FFFFFF" if active else "#6688AA",
                command=lambda idx=i: self._switch_sub_tab(idx),
            )
            btn.pack(side="left", padx=(8 if i == 0 else 4, 0), pady=4)
            self._sub_tab_btns.append(btn)

        self._content = ctk.CTkFrame(self, fg_color="transparent")
        self._content.pack(fill="both", expand=True, padx=32, pady=(12, 24))

        self._subs_panel = ctk.CTkFrame(self._content, fg_color="transparent")
        self._text_panel = ctk.CTkFrame(self._content, fg_color="transparent")
        self._img_panel = ctk.CTkFrame(self._content, fg_color="transparent")
        self._sub_panels = [self._subs_panel, self._text_panel, self._img_panel]

        self._build_subtitles_tab(self._subs_panel)
        self._build_text_tab(self._text_panel)
        self._build_images_tab(self._img_panel)

        self._subs_panel.pack(fill="both", expand=True)

    def _switch_sub_tab(self, idx: int):
        self._active_sub_tab = idx
        for i, btn in enumerate(self._sub_tab_btns):
            if i == idx:
                btn.configure(fg_color="#1A2535", text_color="#FFFFFF",
                              border_width=1, border_color="#7C3AED")
            else:
                btn.configure(fg_color="transparent", text_color="#6688AA",
                              border_width=0, border_color="#0D1320")
        for i, panel in enumerate(self._sub_panels):
            if i == idx:
                panel.pack(fill="both", expand=True)
            else:
                panel.pack_forget()

    # ──────── Tab 1: Subtítulos IA
    def _build_subtitles_tab(self, parent):
        main = ctk.CTkFrame(parent, fg_color="transparent")
        main.pack(fill="both", expand=True)
        main.columnconfigure(0, weight=0)
        main.columnconfigure(1, weight=1)

        left = ctk.CTkFrame(main, fg_color="transparent")
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 12))
        left.configure(width=340)

        right = ctk.CTkFrame(main, fg_color="transparent")
        right.grid(row=0, column=1, sticky="nsew")

        self._build_generation_section(left)
        self._build_style_section(left)
        self._build_chapter_section(left)
        self._build_preview_section(right)
        self._build_editor_section(right)

    def _build_generation_section(self, parent):
        frame = ctk.CTkFrame(parent, fg_color="#1A2030", corner_radius=12)
        frame.pack(fill="x", pady=(0, 12))

        ctk.CTkLabel(frame, text="🤖 Generación con IA Whisper",
                     font=ctk.CTkFont(size=14, weight="bold"), anchor="w").pack(fill="x", padx=16, pady=(14, 8))

        ctk.CTkLabel(frame, text="Modelo:", font=ctk.CTkFont(size=12), text_color="#8899AA", anchor="w").pack(fill="x", padx=16)
        ctk.CTkOptionMenu(
            frame, values=list(MODELOS_DISPONIBLES.keys()), variable=self.model_var,
            font=ctk.CTkFont(size=13), fg_color="#0D1117",
            button_color="#7C3AED", button_hover_color="#6D28D9",
        ).pack(fill="x", padx=16, pady=(4, 10))

        ctk.CTkLabel(frame, text="Idioma:", font=ctk.CTkFont(size=12), text_color="#8899AA", anchor="w").pack(fill="x", padx=16)
        self._lang_display_var = ctk.StringVar(value=IDIOMAS.get("es", "Español (Latino)"))
        ctk.CTkOptionMenu(
            frame, values=list(IDIOMAS.values()), variable=self._lang_display_var,
            font=ctk.CTkFont(size=13), fg_color="#0D1117",
            button_color="#7C3AED", button_hover_color="#6D28D9",
        ).pack(fill="x", padx=16, pady=(4, 10))

        ctk.CTkLabel(frame, text="Guardar .srt en:", font=ctk.CTkFont(size=12), text_color="#8899AA", anchor="w").pack(fill="x", padx=16)
        ctk.CTkEntry(frame, textvariable=self.srt_path_var, font=ctk.CTkFont(size=10),
                     fg_color="#0D1117", state="disabled").pack(fill="x", padx=16, pady=(4, 10))

        self.gen_btn = ctk.CTkButton(
            frame, text="🤖  Generar Subtítulos con IA",
            font=ctk.CTkFont(size=13, weight="bold"),
            fg_color="#7C3AED", hover_color="#6D28D9",
            height=44, corner_radius=10,
            command=self._start_transcription,
        )
        self.gen_btn.pack(fill="x", padx=16, pady=(4, 0))

        self.gen_cancel_btn = ctk.CTkButton(
            frame, text="Cancelar Generación",
            font=ctk.CTkFont(size=12),
            fg_color="#7F1D1D", hover_color="#991B1B",
            height=32, corner_radius=8,
            state="disabled",
            command=self._cancel_transcription,
        )
        self.gen_cancel_btn.pack(fill="x", padx=16, pady=(4, 8))

        # ── Progreso detallado
        self.status_label = ctk.CTkLabel(
            frame, text="Listo",
            font=ctk.CTkFont(size=11), text_color="#8899AA", wraplength=300, anchor="w"
        )
        self.status_label.pack(fill="x", padx=16, pady=(0, 4))

        self.gen_progress = ctk.CTkProgressBar(
            frame, height=8, fg_color="#0D1117", progress_color="#7C3AED"
        )
        self.gen_progress.set(0)
        self.gen_progress.pack(fill="x", padx=16, pady=(0, 6))

        # Stats row: % | tiempo actual / total | último texto transcrito
        stats = ctk.CTkFrame(frame, fg_color="transparent")
        stats.pack(fill="x", padx=16, pady=(0, 4))
        self.pct_label = ctk.CTkLabel(stats, text="0%", font=ctk.CTkFont(family="Consolas", size=12, weight="bold"), text_color="#A78BFA", width=45, anchor="w")
        self.pct_label.pack(side="left")
        self.time_label = ctk.CTkLabel(stats, text="00:00 / 00:00", font=ctk.CTkFont(family="Consolas", size=11), text_color="#445566")
        self.time_label.pack(side="left", padx=(4, 0))

        # Live text: lo que se está transcribiendo ahora
        ctk.CTkLabel(frame, text="Transcribiendo:", font=ctk.CTkFont(size=11), text_color="#445566", anchor="w").pack(fill="x", padx=16)
        self.live_text = ctk.CTkTextbox(
            frame, height=48, fg_color="#060B12",
            font=ctk.CTkFont(family="Segoe UI", size=11, slant="italic"),
            state="disabled", corner_radius=6,
        )
        self.live_text.pack(fill="x", padx=16, pady=(2, 14))

    def _build_style_section(self, parent):
        frame = ctk.CTkFrame(parent, fg_color="#1A2030", corner_radius=12)
        frame.pack(fill="x", pady=(0, 12))

        ctk.CTkLabel(frame, text="🎨 Estilo y Posición",
                     font=ctk.CTkFont(size=14, weight="bold"), anchor="w").pack(fill="x", padx=16, pady=(14, 8))

        grid = ctk.CTkFrame(frame, fg_color="transparent")
        grid.pack(fill="x", padx=16)

        ctk.CTkLabel(grid, text="Fuente:", font=ctk.CTkFont(size=12), text_color="#8899AA", anchor="w").grid(row=0, column=0, sticky="w")
        ctk.CTkEntry(grid, textvariable=self.font_var, width=130, font=ctk.CTkFont(size=13), fg_color="#0D1117").grid(row=0, column=1, padx=(8, 0), pady=4)

        ctk.CTkLabel(grid, text="Tamaño:", font=ctk.CTkFont(size=12), text_color="#8899AA", anchor="w").grid(row=1, column=0, sticky="w")
        size_entry = ctk.CTkEntry(grid, textvariable=self.size_var, width=60, font=ctk.CTkFont(size=13), fg_color="#0D1117")
        size_entry.grid(row=1, column=1, sticky="w", padx=(8, 0), pady=4)
        self.size_var.trace_add("write", lambda *_: self._update_preview())

        chk = ctk.CTkFrame(grid, fg_color="transparent")
        chk.grid(row=2, column=0, columnspan=2, sticky="w", pady=4)
        ctk.CTkCheckBox(chk, text="Negrita", variable=self.bold_var, font=ctk.CTkFont(size=12), command=self._update_preview).pack(side="left", padx=(0, 12))
        ctk.CTkCheckBox(chk, text="Cursiva", variable=self.italic_var, font=ctk.CTkFont(size=12), command=self._update_preview).pack(side="left")

        ctk.CTkLabel(grid, text="Posición:", font=ctk.CTkFont(size=12), text_color="#8899AA", anchor="w").grid(row=3, column=0, sticky="w", pady=4)
        ctk.CTkOptionMenu(
            grid, values=list(ALIGNMENT_MAP.keys()), variable=self.alignment_var, width=140,
            font=ctk.CTkFont(size=12), fg_color="#0D1117", button_color="#7C3AED",
            command=lambda _: self._update_preview(),
        ).grid(row=3, column=1, padx=(8, 0), pady=4)

        # MarginV slider
        ctk.CTkFrame(frame, fg_color="#1E2A3A", height=1).pack(fill="x", padx=16, pady=6)
        ctk.CTkLabel(frame, text="Margen vertical (sube/baja el texto):",
                     font=ctk.CTkFont(size=12), text_color="#8899AA", anchor="w").pack(fill="x", padx=16)

        mv_row = ctk.CTkFrame(frame, fg_color="transparent")
        mv_row.pack(fill="x", padx=16, pady=(4, 4))
        self.mv_val_label = ctk.CTkLabel(mv_row, text="20 px", font=ctk.CTkFont(size=12), width=55)
        mv_slider = ctk.CTkSlider(mv_row, from_=0, to=300, variable=self.margin_v_var,
                                  progress_color="#7C3AED", button_color="#7C3AED",
                                  command=lambda v: (self.mv_val_label.configure(text=f"{int(v)} px"),
                                                     self._update_preview()))
        mv_slider.pack(side="left", fill="x", expand=True)
        self.mv_val_label.pack(side="left", padx=(8, 0))

        ctk.CTkLabel(frame, text="0 = borde pantalla   300 = más al centro",
                     font=ctk.CTkFont(size=10), text_color="#445566").pack(anchor="w", padx=16, pady=(0, 8))

        # Colores
        ctk.CTkFrame(frame, fg_color="#1E2A3A", height=1).pack(fill="x", padx=16, pady=4)
        self._build_color_row(frame, "Color del texto:", "primary", "#FFFFFF")
        self._build_color_row(frame, "Color del borde:", "outline", "#000000")

        # Colores rápidos
        quick = ctk.CTkFrame(frame, fg_color="transparent")
        quick.pack(fill="x", padx=16, pady=(4, 14))
        for name, hex_val in [("Blanco","#FFFFFF"),("Amarillo","#FFFF00"),("Cian","#00FFFF"),
                               ("Verde","#00FF00"),("Naranja","#FF8000"),("Rosa","#FF69B4")]:
            dark = name in ("Blanco", "Amarillo", "Cian", "Verde")
            ctk.CTkButton(quick, text=name, font=ctk.CTkFont(size=10), width=55, height=24,
                          fg_color=hex_val, text_color="#000000" if dark else "#FFFFFF",
                          hover_color=hex_val, corner_radius=6,
                          command=lambda h=hex_val: self._set_color("primary", h)).pack(side="left", padx=2)

    def _build_color_row(self, parent, label_text, kind, default_hex):
        row = ctk.CTkFrame(parent, fg_color="transparent")
        row.pack(fill="x", padx=16, pady=3)
        ctk.CTkLabel(row, text=label_text, font=ctk.CTkFont(size=12), text_color="#8899AA", width=120, anchor="w").pack(side="left")
        preview = ctk.CTkFrame(row, width=28, height=28, corner_radius=6, fg_color=default_hex)
        preview.pack(side="left", padx=8)
        setattr(self, f"_{kind}_preview", preview)
        ctk.CTkButton(row, text="Elegir", font=ctk.CTkFont(size=11), width=72, height=26,
                      fg_color="#1E3A5F", hover_color="#2563EB",
                      command=lambda k=kind: self._pick_color(k)).pack(side="left")

    def _build_preview_section(self, parent):
        outer = ctk.CTkFrame(parent, fg_color="#1A2030", corner_radius=12)
        outer.pack(fill="x", pady=(0, 12))

        header = ctk.CTkFrame(outer, fg_color="transparent")
        header.pack(fill="x", padx=16, pady=(12, 4))
        ctk.CTkLabel(header, text="📱 Vista Previa  (9:16 TikTok)",
                     font=ctk.CTkFont(size=14, weight="bold"), anchor="w").pack(side="left")
        ctk.CTkButton(header, text="↺ Reset", font=ctk.CTkFont(size=11), width=70, height=26,
                      fg_color="#1E3A5F", hover_color="#2563EB",
                      command=self._reset_subtitle_pos).pack(side="right")

        ctk.CTkLabel(outer,
                     text="Arrastra el subtítulo con el mouse para posicionarlo",
                     font=ctk.CTkFont(size=11), text_color="#4A6A8A", anchor="w"
                     ).pack(fill="x", padx=16, pady=(0, 6))

        # Layout horizontal: canvas 9:16 | controles de texto
        body = ctk.CTkFrame(outer, fg_color="transparent")
        body.pack(fill="x", padx=16, pady=(0, 8))

        # ── Canvas vertical
        canvas_outer = ctk.CTkFrame(body, fg_color="#060B12", corner_radius=8)
        canvas_outer.pack(side="left", padx=(0, 12))

        self.prev_canvas = tk.Canvas(
            canvas_outer,
            width=SUB_W, height=SUB_H,
            bg="#060B12", highlightthickness=0,
            cursor="hand2",
        )
        self.prev_canvas.pack(padx=0, pady=0)

        # Bindings para drag
        self.prev_canvas.bind("<Button-1>",       self._on_sub_click)
        self.prev_canvas.bind("<B1-Motion>",      self._on_sub_drag)
        self.prev_canvas.bind("<ButtonRelease-1>", self._on_sub_release)

        # ── Panel de info a la derecha
        info = ctk.CTkFrame(body, fg_color="transparent")
        info.pack(side="left", fill="both", expand=True)

        # Texto de prueba
        ctk.CTkLabel(info, text="Texto de prueba:",
                     font=ctk.CTkFont(size=11), text_color="#445566", anchor="w").pack(fill="x")
        self.preview_subtitle_var = ctk.StringVar(value="Ejemplo de subtítulo aquí")
        ctk.CTkEntry(info, textvariable=self.preview_subtitle_var,
                     font=ctk.CTkFont(size=12), fg_color="#0D1117"
                     ).pack(fill="x", pady=(4, 10))
        self.preview_subtitle_var.trace_add("write", lambda *_: self._update_preview())

        # Etiqueta de posición Y
        self.pos_info_label = ctk.CTkLabel(
            info,
            text="Posición: Abajo  |  Margen: 20 px",
            font=ctk.CTkFont(family="Consolas", size=11),
            text_color="#7C3AED", anchor="w",
        )
        self.pos_info_label.pack(fill="x", pady=(0, 6))

        ctk.CTkLabel(info,
                     text="↑ arrastrar arriba = margen menor\n↓ arrastrar abajo = margen mayor",
                     font=ctk.CTkFont(size=10), text_color="#2A3A50",
                     justify="left", anchor="w").pack(fill="x")

        self._draw_preview_placeholder()

    def _build_editor_section(self, parent):
        frame = ctk.CTkFrame(parent, fg_color="#1A2030", corner_radius=12)
        frame.pack(fill="both", expand=True)

        header = ctk.CTkFrame(frame, fg_color="transparent")
        header.pack(fill="x", padx=16, pady=(14, 8))
        ctk.CTkLabel(header, text="✏️ Editor de Subtítulos",
                     font=ctk.CTkFont(size=14, weight="bold"), anchor="w").pack(side="left")
        ctk.CTkButton(header, text="💾 Guardar .srt", font=ctk.CTkFont(size=11),
                      fg_color="#064E3B", hover_color="#047857", height=28, corner_radius=6,
                      command=self._save_srt).pack(side="right")

        ctk.CTkLabel(frame,
                     text="Haz clic en un subtítulo para editarlo  •  Doble clic para enfocarlo",
                     font=ctk.CTkFont(size=11), text_color="#445566", anchor="w"
                     ).pack(fill="x", padx=16, pady=(0, 6))

        style = ttk.Style()
        style.theme_use("default")
        style.configure("Subs.Treeview", background="#0D1117", foreground="#E2E8F0",
                        fieldbackground="#0D1117", rowheight=26, font=("Segoe UI", 11))
        style.configure("Subs.Treeview.Heading", background="#1A2030",
                        foreground="#8899AA", font=("Segoe UI", 11, "bold"))
        style.map("Subs.Treeview", background=[("selected", "#7C3AED")])

        table_frame = ctk.CTkFrame(frame, fg_color="#0D1117", corner_radius=8)
        table_frame.pack(fill="both", expand=True, padx=16, pady=(0, 0))

        self.tree = ttk.Treeview(table_frame, columns=("idx","start","end","text"),
                                  show="headings", style="Subs.Treeview", height=7)
        self.tree.heading("idx", text="#", anchor="center")
        self.tree.heading("start", text="Inicio")
        self.tree.heading("end", text="Fin")
        self.tree.heading("text", text="Texto")
        self.tree.column("idx", width=36, stretch=False, anchor="center")
        self.tree.column("start", width=100, stretch=False)
        self.tree.column("end", width=100, stretch=False)
        self.tree.column("text", width=300, stretch=True)

        sb = ttk.Scrollbar(table_frame, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        self.tree.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")

        # Bindings de selección → llenar editor inline
        self.tree.bind("<<TreeviewSelect>>", self._on_tree_select)
        self.tree.bind("<Double-1>",        self._on_tree_double_click)

        # ─── Panel de edición inline (siempre visible)
        self._build_inline_editor(frame)

    def _build_inline_editor(self, parent):
        """Panel de edición que se muestra debajo de la tabla."""
        sep = ctk.CTkFrame(parent, fg_color="#7C3AED", height=2)
        sep.pack(fill="x", padx=16, pady=(6, 0))

        editor = ctk.CTkFrame(parent, fg_color="#0D1320", corner_radius=10)
        editor.pack(fill="x", padx=16, pady=(0, 12))

        # --- Fila superior: índice + tiempos + navegación
        top_row = ctk.CTkFrame(editor, fg_color="transparent")
        top_row.pack(fill="x", padx=12, pady=(10, 4))

        self._edit_idx_label = ctk.CTkLabel(
            top_row, text="─",
            font=ctk.CTkFont(family="Consolas", size=13, weight="bold"),
            text_color="#7C3AED", width=60, anchor="w"
        )
        self._edit_idx_label.pack(side="left")

        # Inicio
        ctk.CTkLabel(top_row, text="Inicio:", font=ctk.CTkFont(size=12),
                     text_color="#8899AA").pack(side="left", padx=(0, 4))
        self._edit_start_var = ctk.StringVar(value="--:--:--,---")
        self._edit_start_entry = ctk.CTkEntry(
            top_row, textvariable=self._edit_start_var,
            font=ctk.CTkFont(family="Consolas", size=12),
            width=120, fg_color="#060B12",
        )
        self._edit_start_entry.pack(side="left", padx=(0, 12))

        # Fin
        ctk.CTkLabel(top_row, text="Fin:", font=ctk.CTkFont(size=12),
                     text_color="#8899AA").pack(side="left", padx=(0, 4))
        self._edit_end_var = ctk.StringVar(value="--:--:--,---")
        self._edit_end_entry = ctk.CTkEntry(
            top_row, textvariable=self._edit_end_var,
            font=ctk.CTkFont(family="Consolas", size=12),
            width=120, fg_color="#060B12",
        )
        self._edit_end_entry.pack(side="left", padx=(0, 16))

        # Botones nav
        nav = ctk.CTkFrame(top_row, fg_color="transparent")
        nav.pack(side="right")
        self._prev_btn = ctk.CTkButton(
            nav, text="◀ Ant", font=ctk.CTkFont(size=11), width=70, height=28,
            fg_color="#1E2A3A", hover_color="#2563EB", corner_radius=6,
            command=self._go_prev_subtitle
        )
        self._prev_btn.pack(side="left", padx=(0, 4))
        self._next_btn = ctk.CTkButton(
            nav, text="Sig ▶", font=ctk.CTkFont(size=11), width=70, height=28,
            fg_color="#1E2A3A", hover_color="#2563EB", corner_radius=6,
            command=self._go_next_subtitle
        )
        self._next_btn.pack(side="left")

        # --- Área de texto editable
        text_row = ctk.CTkFrame(editor, fg_color="transparent")
        text_row.pack(fill="x", padx=12, pady=(0, 4))
        ctk.CTkLabel(text_row, text="Texto:", font=ctk.CTkFont(size=12),
                     text_color="#8899AA", width=50, anchor="w").pack(side="left", anchor="n", pady=4)

        self._edit_text_box = ctk.CTkTextbox(
            text_row,
            height=52,
            fg_color="#060B12",
            font=ctk.CTkFont(family="Segoe UI", size=13),
            corner_radius=6,
        )
        self._edit_text_box.pack(side="left", fill="x", expand=True, padx=(8, 0))

        # --- Barra inferior: contador + botón guardar
        bot_row = ctk.CTkFrame(editor, fg_color="transparent")
        bot_row.pack(fill="x", padx=12, pady=(0, 10))

        self._edit_counter_label = ctk.CTkLabel(
            bot_row, text="",
            font=ctk.CTkFont(size=11), text_color="#2A3A50", anchor="w"
        )
        self._edit_counter_label.pack(side="left")

        ctk.CTkButton(
            bot_row, text="✅ Guardar cambio",
            font=ctk.CTkFont(size=12, weight="bold"),
            fg_color="#7C3AED", hover_color="#6D28D9",
            height=32, corner_radius=8, width=160,
            command=self._save_inline_edit,
        ).pack(side="right")

        ctk.CTkButton(
            bot_row, text="🗑 Eliminar",
            font=ctk.CTkFont(size=11),
            fg_color="#2A1A1A", hover_color="#7F1D1D",
            height=32, corner_radius=8, width=100,
            command=self._delete_selected_subtitle,
        ).pack(side="right", padx=(0, 8))

        # Estado interno del editor
        self._current_edit_iid = None

        self._edit_text_box.bind("<KeyRelease>", self._on_edit_key)


    # ──────── Tab 2: Texto personalizado
    def _build_text_tab(self, parent):
        ctk.CTkLabel(parent,
                     text="Agrega textos fijos sobre el video. Usa la vista previa para posicionarlos.",
                     font=ctk.CTkFont(size=13), text_color="#8899AA", anchor="w").pack(fill="x", pady=(0, 12))

        # Split: lista izquierda | preview derecha
        main = ctk.CTkFrame(parent, fg_color="transparent")
        main.pack(fill="both", expand=True)
        main.columnconfigure(0, weight=1)
        main.columnconfigure(1, weight=0)

        left = ctk.CTkFrame(main, fg_color="transparent")
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 12))

        right = ctk.CTkFrame(main, fg_color="transparent")
        right.grid(row=0, column=1, sticky="nsew")

        # Botón agregar
        ctk.CTkButton(
            left, text="➕ Agregar texto",
            font=ctk.CTkFont(size=13, weight="bold"),
            fg_color="#2563EB", hover_color="#1D4ED8",
            height=40, corner_radius=8,
            command=self._add_text_overlay,
        ).pack(fill="x", pady=(0, 10))

        self._overlays_list_frame = ctk.CTkScrollableFrame(
            left, fg_color="#0D1117", corner_radius=10, height=400,
        )
        self._overlays_list_frame.pack(fill="both", expand=True)
        self._refresh_overlay_list()

        # Preview de texto
        self._build_text_preview(right)

    def _build_text_preview(self, parent):
        frame = ctk.CTkFrame(parent, fg_color="#1A2030", corner_radius=12)
        frame.pack(fill="both", expand=True)

        ctk.CTkLabel(frame, text="👁 Vista Previa",
                     font=ctk.CTkFont(size=13, weight="bold"), anchor="w").pack(fill="x", padx=16, pady=(12, 6))

        canvas_frame = ctk.CTkFrame(frame, fg_color="#060B12", corner_radius=8)
        canvas_frame.pack(padx=16, pady=(0, 8))

        self.text_prev_canvas = tk.Canvas(
            canvas_frame, width=SUB_W, height=SUB_H,
            bg="#060B12", highlightthickness=0,
        )
        self.text_prev_canvas.pack()

        ctk.CTkButton(frame, text="Actualizar preview",
                      font=ctk.CTkFont(size=11), height=28,
                      fg_color="#1E3A5F", hover_color="#2563EB",
                      command=self._update_text_preview).pack(padx=16, pady=(0, 12))

        self._draw_placeholder_on(self.text_prev_canvas, "Los textos aparecerán aquí")

    def _build_chapter_section(self, parent):
        frame = ctk.CTkFrame(parent, fg_color="#1A2030", corner_radius=12)
        frame.pack(fill="x", pady=(0, 16))

        header_row = ctk.CTkFrame(frame, fg_color="transparent")
        header_row.pack(fill="x", padx=16, pady=(14, 4))

        ctk.CTkLabel(
            header_row, text="📝 Texto de Capítulo",
            font=ctk.CTkFont(size=14, weight="bold"), anchor="w"
        ).pack(side="left")

        ctk.CTkSwitch(
            header_row,
            text="Activar",
            variable=self.chapter_enabled_var,
            command=lambda: (self._update_preview(), self._update_text_preview()),
            font=ctk.CTkFont(size=12),
            progress_color="#16A34A",
        ).pack(side="right")

        ctk.CTkLabel(
            frame,
            text="Muestra un texto automático (ej. el número de capítulo) en cada parte",
            font=ctk.CTkFont(size=11), text_color="#445566", anchor="w"
        ).pack(fill="x", padx=16, pady=(0, 8))

        grid = ctk.CTkFrame(frame, fg_color="transparent")
        grid.pack(fill="x", padx=16, pady=(0, 8))

        ctk.CTkLabel(grid, text="Formato:", font=ctk.CTkFont(size=12), text_color="#8899AA").grid(row=0, column=0, sticky="w")
        ctk.CTkEntry(grid, textvariable=self.chapter_format_var, width=160, font=ctk.CTkFont(size=13), fg_color="#0D1117").grid(row=0, column=1, padx=(8, 0), pady=3)
        ctk.CTkLabel(grid, text="  {N} = número", font=ctk.CTkFont(size=10), text_color="#445566").grid(row=0, column=2, padx=4)

        ctk.CTkLabel(grid, text="Fuente:", font=ctk.CTkFont(size=12), text_color="#8899AA").grid(row=1, column=0, sticky="w")
        ctk.CTkEntry(grid, textvariable=self.chapter_font_var, width=120, font=ctk.CTkFont(size=13), fg_color="#0D1117").grid(row=1, column=1, sticky="w", padx=(8, 0), pady=3)

        ctk.CTkLabel(grid, text="Tamaño:", font=ctk.CTkFont(size=12), text_color="#8899AA").grid(row=2, column=0, sticky="w")
        ctk.CTkEntry(grid, textvariable=self.chapter_size_var, width=60, font=ctk.CTkFont(size=13), fg_color="#0D1117").grid(row=2, column=1, sticky="w", padx=(8, 0), pady=3)

        ctk.CTkLabel(grid, text="Color:", font=ctk.CTkFont(size=12), text_color="#8899AA").grid(row=3, column=0, sticky="w")
        ctk.CTkEntry(grid, textvariable=self.chapter_color_var, width=100, font=ctk.CTkFont(size=12), fg_color="#0D1117").grid(row=3, column=1, sticky="w", padx=(8, 0), pady=3)

        # Posición
        pos_frame = ctk.CTkFrame(frame, fg_color="transparent")
        pos_frame.pack(fill="x", padx=16, pady=(0, 4))
        ctk.CTkLabel(pos_frame, text="Posición:", font=ctk.CTkFont(size=12), text_color="#8899AA").pack(side="left")
        ctk.CTkLabel(pos_frame, text="X:", font=ctk.CTkFont(size=12), text_color="#8899AA").pack(side="left", padx=(12, 0))
        ctk.CTkEntry(pos_frame, textvariable=self.chapter_x_var, width=70, font=ctk.CTkFont(size=12), fg_color="#0D1117").pack(side="left", padx=(4, 8))
        ctk.CTkLabel(pos_frame, text="Y:", font=ctk.CTkFont(size=12), text_color="#8899AA").pack(side="left")
        ctk.CTkEntry(pos_frame, textvariable=self.chapter_y_var, width=70, font=ctk.CTkFont(size=12), fg_color="#0D1117").pack(side="left", padx=(4, 0))

        # Presets de posición rapidos
        pframe = ctk.CTkFrame(frame, fg_color="transparent")
        pframe.pack(fill="x", padx=16, pady=(4, 14))
        for name, px, py in [("Sup. izq", "20", "20"), ("Sup. centro", "(w-tw)/2", "20"), ("Sup. der", "w-tw-20", "20")]:
            ctk.CTkButton(
                pframe, text=name, font=ctk.CTkFont(size=10), width=85, height=24, corner_radius=6,
                fg_color="#1E2A3A", hover_color="#2563EB",
                command=lambda px_=px, py_=py: (self.chapter_x_var.set(px_), self.chapter_y_var.set(py_), self._update_preview(), self._update_text_preview()),
            ).pack(side="left", padx=2)

    # ──────── Tab 3: Imágenes
    def _build_images_tab(self, parent):
        ctk.CTkLabel(parent,
                     text="Agrega logos, marcas de agua e imágenes al video (PNG con transparencia recomendado).",
                     font=ctk.CTkFont(size=13), text_color="#8899AA", anchor="w").pack(fill="x", pady=(0, 12))

        main = ctk.CTkFrame(parent, fg_color="transparent")
        main.pack(fill="both", expand=True)
        main.columnconfigure(0, weight=1)
        main.columnconfigure(1, weight=0)

        left = ctk.CTkFrame(main, fg_color="transparent")
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 12))

        right = ctk.CTkFrame(main, fg_color="transparent")
        right.grid(row=0, column=1, sticky="nsew")

        ctk.CTkButton(
            left, text="➕ Agregar imagen / logo",
            font=ctk.CTkFont(size=13, weight="bold"),
            fg_color="#059669", hover_color="#047857",
            height=40, corner_radius=8,
            command=self._add_image_overlay,
        ).pack(fill="x", pady=(0, 10))

        self._img_list_frame = ctk.CTkScrollableFrame(
            left, fg_color="#0D1117", corner_radius=10, height=400,
        )
        self._img_list_frame.pack(fill="both", expand=True)
        self._refresh_image_list()

        # Preview de imagenes
        self._build_image_preview(right)

    def _build_image_preview(self, parent):
        frame = ctk.CTkFrame(parent, fg_color="#1A2030", corner_radius=12)
        frame.pack(fill="both", expand=True)

        ctk.CTkLabel(frame, text="👁 Vista Previa",
                     font=ctk.CTkFont(size=13, weight="bold"), anchor="w").pack(fill="x", padx=16, pady=(12, 6))

        canvas_frame = ctk.CTkFrame(frame, fg_color="#060B12", corner_radius=8)
        canvas_frame.pack(padx=16, pady=(0, 8))

        self.img_prev_canvas = tk.Canvas(
            canvas_frame, width=SUB_W, height=SUB_H,
            bg="#060B12", highlightthickness=0,
        )
        self.img_prev_canvas.pack()

        ctk.CTkButton(frame, text="Actualizar preview",
                      font=ctk.CTkFont(size=11), height=28,
                      fg_color="#059669", hover_color="#047857",
                      command=self._update_image_preview).pack(padx=16, pady=(0, 12))

        self._draw_placeholder_on(self.img_prev_canvas, "Las imágenes aparecerán aquí")

    def on_show(self):
        if self.video_path:
            self._load_preview_frame()

    def _load_preview_frame(self):
        if not self.video_path:
            return
        def _fetch():
            if not getattr(self, "_img_top_cache", None) or not getattr(self, "_img_bot_cache", None):
                self._img_top_cache = get_thumbnail(self.video_path, time_seconds=2.0, size=None)
                self._img_bot_cache = get_thumbnail(self.video_path, time_seconds=5.0, size=None)
            self.after(0, lambda: self._set_preview_frame(self._img_top_cache, self._img_bot_cache))
        threading.Thread(target=_fetch, daemon=True).start()


    def _set_preview_frame(self, img_top: Image.Image | None, img_bot: Image.Image | None = None):
        layout = self.get_layout() if self.get_layout else None

        if layout and img_top and img_bot:
            # Crop using the exact layout areas
            top_crop = img_top.crop((layout.cam_x, layout.cam_y, layout.cam_x + layout.cam_w, layout.cam_y + layout.cam_h))
            bot_crop = img_bot.crop((layout.content_x, layout.content_y, layout.content_x + layout.content_w, layout.content_y + layout.content_h))
            
            cam_h_px = int(SUB_H * getattr(layout, "cam_height_ratio", 0.35))
            bot_h_px = SUB_H - cam_h_px

            from PIL import ImageOps
            # First, fit them to completely cover their respective boxes (cropping excess)
            top_crop = ImageOps.fit(top_crop, (SUB_W, cam_h_px), Image.LANCZOS)
            bot_crop = ImageOps.fit(bot_crop, (SUB_W, bot_h_px), Image.LANCZOS)

            result = Image.new("RGB", (SUB_W, SUB_H), "#000000")
            
            if layout.cam_on_top:
                # Top box is from 0 to cam_h_px
                y_top = (cam_h_px - top_crop.height) // 2
                x_top = (SUB_W - top_crop.width) // 2
                result.paste(top_crop, (x_top, y_top))
                
                # Bottom box is from cam_h_px to SUB_H
                y_bot = cam_h_px + (bot_h_px - bot_crop.height) // 2
                x_bot = (SUB_W - bot_crop.width) // 2
                result.paste(bot_crop, (x_bot, y_bot))
            else:
                y_bot = (bot_h_px - bot_crop.height) // 2
                x_bot = (SUB_W - bot_crop.width) // 2
                result.paste(bot_crop, (x_bot, y_bot))
                
                y_top = bot_h_px + (cam_h_px - top_crop.height) // 2
                x_top = (SUB_W - top_crop.width) // 2
                result.paste(top_crop, (x_top, y_top))

            # Simulate FFmpeg output dimensions for style converting
            global VID_H
            VID_H = int(layout.output_width * 16 / 9)
        else:
            # Fallback (sin video o sin layout)
            half_h = SUB_H // 2
            result = Image.new("RGB", (SUB_W, SUB_H), "#111827")
            if img_top:
                top = img_top.resize((SUB_W, half_h), Image.LANCZOS)
                result.paste(top, (0, 0))
            if img_bot:
                bot = img_bot.resize((SUB_W, half_h), Image.LANCZOS)
                result.paste(bot, (0, half_h))
            
            from PIL import ImageDraw as _D
            d = _D.Draw(result)
            d.line([(0, half_h), (SUB_W, half_h)], fill="#7C3AED", width=2)

        self._frame_img = result  # frame landscape para previews de texto/imagen
        self._frame_sub_img = result  # frame vertical para subtitle preview
        self._update_preview()
        # Para texto e imagen usamos la misma imagen escalada a landscape
        self._frame_img = result.resize((SUB_W, SUB_H), Image.LANCZOS)
        self._update_text_preview()
        self._update_image_preview()


    def _draw_preview_placeholder(self):
        self._draw_placeholder_on(self.prev_canvas, "Carga un video\npara ver la\nvista previa",
                                  SUB_W, SUB_H)

    def _draw_placeholder_on(self, canvas, text="Sin video", w=SUB_W, h=SUB_H):
        canvas.delete("all")
        canvas.create_rectangle(0, 0, w, h, fill="#111827", outline="")
        canvas.create_text(w//2, h//2, text=text, fill="#2A3A50",
                           font=("Segoe UI", 11), justify="center")

    # ──────────────────────────────── Drag del subtítulo
    def _on_sub_click(self, event):
        """Inicia el drag si el click está cerca del texto del subtítulo."""
        tolerance = 30
        if abs(event.y - self._sub_y_px) < tolerance:
            self._sub_drag_active = True

    def _on_sub_drag(self, event):
        """Mueve el subtítulo con el mouse."""
        if not self._sub_drag_active:
            return
        # Clampar al canvas (dejando margen de 20px en los bordes)
        self._sub_y_px = max(20, min(SUB_H - 20, event.y))
        self._sync_margin_from_y()
        self._update_preview()

    def _on_sub_release(self, event):
        self._sub_drag_active = False

    def _reset_subtitle_pos(self):
        self._sub_y_px = int(SUB_H * 0.82)
        self.alignment_var.set("Abajo centro")
        self.margin_v_var.set(20)
        self._update_preview()

    def _sync_margin_from_y(self):
        """
        Convierte la posición Y del canvas (0-SUB_H) en alignment + marginV.
        Zona superior 1/3 → Arriba
        Zona media → Centro
        Zona inferior 2/3 → Abajo
        """
        y = self._sub_y_px
        if y < SUB_H // 3:
            self.alignment_var.set("Arriba centro")
            margin_v = int(y / SUB_H * VID_H)
        elif y > (2 * SUB_H) // 3:
            self.alignment_var.set("Abajo centro")
            margin_v = int((SUB_H - y) / SUB_H * VID_H)
        else:
            self.alignment_var.set("Centro")
            margin_v = 0
        margin_v = max(0, min(300, margin_v))
        self.margin_v_var.set(margin_v)
        # Actualizar slider label si existe
        try:
            self.mv_val_label.configure(text=f"{margin_v} px")
        except Exception:
            pass
        # Actualizar info label
        alignment = self.alignment_var.get()
        try:
            self.pos_info_label.configure(
                text=f"Posición: {alignment}  |  Margen: {margin_v} px"
            )
        except Exception:
            pass

    def _style_to_canvas_y(self) -> int:
        """Convierte alignment + marginV actuales a Y en el canvas."""
        alignment = self.alignment_var.get()
        margin_v = self.margin_v_var.get()
        if "Abajo" in alignment:
            return SUB_H - int(margin_v / VID_H * SUB_H) - 20
        elif "Arriba" in alignment:
            return int(margin_v / VID_H * SUB_H) + 20
        else:
            return SUB_H // 2

    def _update_preview(self):
        """Actualiza el preview vertical (9:16) con el subtítulo arrastrable."""
        canvas = self.prev_canvas
        canvas.delete("all")

        # Imagen de fondo
        if hasattr(self, "_frame_sub_img") and self._frame_sub_img:
            base = self._frame_sub_img.copy()
        else:
            base = Image.new("RGB", (SUB_W, SUB_H), "#111827")
            # Simulación visual sin video: mitad superior oscura, inferior más oscura
            draw_bg = ImageDraw.Draw(base)
            draw_bg.rectangle([(0,0),(SUB_W, SUB_H//2)], fill="#1A2535")
            draw_bg.rectangle([(0, SUB_H//2),(SUB_W, SUB_H)], fill="#111827")
            draw_bg.line([(0, SUB_H//2),(SUB_W, SUB_H//2)], fill="#7C3AED", width=2)
            # Etiquetas de zona
            draw_bg.text((SUB_W//2, SUB_H//4), "CAMARA", fill="#2A3A50", anchor="mm")
            draw_bg.text((SUB_W//2, SUB_H*3//4), "CONTENIDO", fill="#2A3A50", anchor="mm")

        # Sincronizar _sub_y_px con los controles si no hay drag activo
        if not self._sub_drag_active:
            self._sub_y_px = self._style_to_canvas_y()

        # Dibujar subtítulo arrastrble sobre la imagen
        text = self.preview_subtitle_var.get() or "Ejemplo de subtítulo"
        try:
            font_size = max(6, int(int(self.size_var.get()) * SUB_H / 1920))
        except Exception:
            font_size = 10

        from PIL import ImageFont
        try:
            # Intentar cargar fuente por defecto si la del sistema de windows no jala exacto
            font = ImageFont.truetype("arial.ttf", font_size)
        except IOError:
            font = ImageFont.load_default()

        # Construir imagen PIL con el subtítulo renderizado
        img = base.copy()
        draw = ImageDraw.Draw(img)

        tx = SUB_W // 2
        ty = self._sub_y_px

        # Fondo semitransparente (caja negra) — simula ASS style
        padding = 6
        
        # Exact bounding box for correct shadow/backing
        left, top, right, bottom = draw.textbbox((0, 0), text, font=font)
        text_w = right - left
        text_h = bottom - top
        
        approx_w = text_w + padding * 2
        approx_h = text_h + padding * 2
        box_x0 = int(tx - approx_w / 2)
        box_y0 = int(ty - approx_h / 2)
        box_x1 = int(tx + approx_w / 2)
        box_y1 = int(ty + approx_h / 2)

        # Dibujamos la caja como semitransparente
        overlay_img = img.copy().convert("RGBA")
        box_layer = Image.new("RGBA", (SUB_W, SUB_H), (0, 0, 0, 0))
        box_draw = ImageDraw.Draw(box_layer)
        box_draw.rectangle([box_x0, box_y0, box_x1, box_y1], fill=(0, 0, 0, 140))
        overlay_img = Image.alpha_composite(overlay_img.convert("RGBA"), box_layer)
        img = overlay_img.convert("RGB")
        draw = ImageDraw.Draw(img)

        # Borde y texto
        outline_c = self.outline_color_hex
        primary_c = self.primary_color_hex
        outline_width = 1 if font_size > 14 else 0
        if outline_width > 0:
            for dx, dy in [(-1,-1),(1,-1),(-1,1),(1,1)]:
                draw.text((tx+dx, ty+dy), text, fill=outline_c, anchor="mm", font=font)
        draw.text((tx, ty), text, fill=primary_c, anchor="mm", font=font)

        # Indicador de drag: línea horizontal y punto
        draw.line([(10, ty), (SUB_W-10, ty)], fill="#7C3AED", width=1)
        draw.ellipse([(tx-5, ty-5), (tx+5, ty+5)], fill="#7C3AED", outline="white", width=1)

        # Draw chapter preview if enabled
        if getattr(self, "chapter_enabled_var", None) and self.chapter_enabled_var.get():
            try:
                c_conf = self.get_chapter_config()
                if c_conf:
                    ext = c_conf.text_format.replace("{N}", "1")
                    cx = self._eval_pos(c_conf.x, 1080, SUB_W, 0)
                    cy = self._eval_pos(c_conf.y, VID_H, SUB_H, 0)
                    
                    font_size = max(6, int(c_conf.font_size * SUB_H / 1920))
                    try:
                        cfont = ImageFont.truetype("arial.ttf", font_size)
                    except IOError:
                        cfont = ImageFont.load_default()
                        
                    color = c_conf.color if c_conf.color.startswith("#") else "#FFFFFF"
                    draw.text((cx, cy), ext, fill=color, anchor="lt", font=cfont)
            except Exception:
                pass

        self._frame_tk = ImageTk.PhotoImage(img)
        canvas.create_image(0, 0, anchor="nw", image=self._frame_tk)

        # Icono de drag hint en la primera vez
        if not hasattr(self, "_frame_sub_img") or not self._frame_sub_img:
            canvas.create_text(SUB_W//2, SUB_H - 18,
                               text="☝ arrastra el subtítulo",
                               fill="#7C3AED", font=("Segoe UI", 9))


    def _update_text_preview(self):
        """Preview de textos personalizados."""
        canvas = self.text_prev_canvas
        canvas.delete("all")

        # Usar imagen landscape para texto/imagen previews
        if hasattr(self, "_land_img") and self._frame_img:
            img = self._frame_img.copy()
        elif self._frame_img:
            img = self._frame_img.resize((SUB_W, SUB_H), Image.LANCZOS)
        else:
            img = Image.new("RGB", (SUB_W, SUB_H), "#111827")

        draw = ImageDraw.Draw(img)

        for overlay in self._text_overlays:
            if not overlay.enabled or not overlay.text.strip():
                continue
            try:
                # Evaluar posición (expresiones simples)
                x = self._eval_pos(overlay.x, 1080, SUB_W, 0)
                y = self._eval_pos(overlay.y, VID_H, SUB_H, 0)
                color = overlay.color if overlay.color.startswith("#") else "#FFFFFF"
                draw.text((x, y), overlay.text, fill=color, anchor="lt")
            except Exception:
                pass

        if getattr(self, "chapter_enabled_var", None) and self.chapter_enabled_var.get():
            try:
                # Dibujar capítulo 1 de ejemplo
                c_conf = self.get_chapter_config()
                if c_conf:
                    ext = c_conf.text_format.replace("{N}", "1")
                    x = self._eval_pos(c_conf.x, 1080, SUB_W, 0)
                    y = self._eval_pos(c_conf.y, VID_H, SUB_H, 0)
                    
                    font_size = max(6, int(c_conf.font_size * SUB_H / 1920))
                    try:
                        font = ImageFont.truetype("arial.ttf", font_size)
                    except IOError:
                        font = ImageFont.load_default()
                        
                    color = c_conf.color if c_conf.color.startswith("#") else "#FFFFFF"
                    draw.text((x, y), ext, fill=color, anchor="lt", font=font)
            except Exception:
                pass

        self._text_prev_tk = ImageTk.PhotoImage(img)
        canvas.create_image(0, 0, anchor="nw", image=self._text_prev_tk)

    def _update_image_preview(self):
        """Preview de imágenes superpuestas."""
        canvas = self.img_prev_canvas
        canvas.delete("all")

        if hasattr(self, "_land_img") and self._frame_img:
            img = self._frame_img.copy().convert("RGBA")
        elif self._frame_img:
            img = self._frame_img.resize((SUB_W, SUB_H), Image.LANCZOS).convert("RGBA")
        else:
            img = Image.new("RGBA", (SUB_W, SUB_H), "#111827FF")

        for ov in self._image_overlays:
            if not ov.enabled or not ov.image_path or not os.path.exists(ov.image_path):
                continue
            try:
                logo = Image.open(ov.image_path).convert("RGBA")
                # Escalar
                if ov.width > 0:
                    scale = ov.width / logo.width * (SUB_W / 1080)
                    logo = logo.resize((int(logo.width * scale), int(logo.height * scale)), Image.LANCZOS)
                else:
                    # Máximo 25% del preview
                    max_w = SUB_W // 4
                    if logo.width > max_w:
                        scale = max_w / logo.width
                        logo = logo.resize((max_w, int(logo.height * scale)), Image.LANCZOS)

                # Opacidad
                if ov.opacity < 1.0:
                    r, g, b, a = logo.split()
                    a = a.point(lambda x: int(x * ov.opacity))
                    logo = Image.merge("RGBA", (r, g, b, a))

                # El tamaño en FFmpeg será el ancho real superpuesto o escalado iterativamente. Asumimos ov.width si especificado.
                out_w = ov.width if ov.width > 0 else logo.width * (1080 / SUB_W) # approx original
                out_h = out_w * (logo.height / logo.width) if logo.width > 0 else 0
                
                x = self._eval_pos(ov.x, 1080, SUB_W, out_w)
                y = self._eval_pos(ov.y, VID_H, SUB_H, out_h)
                img.paste(logo, (x, y), logo)
            except Exception:
                pass

        self._img_prev_tk = ImageTk.PhotoImage(img.convert("RGB"))
        canvas.create_image(0, 0, anchor="nw", image=self._img_prev_tk)

    def _eval_pos(self, expr: str, dim_out: int, dim_local: int, obj_size_out: int) -> int:
        """Evalúa exp en escala del output 1080x1920 y convierte a escala preview local."""
        try:
            expr = str(expr).strip()
            expr = expr.replace("w", str(dim_out)).replace("h", str(dim_out))
            expr = expr.replace("tw", str(obj_size_out)).replace("th", str(obj_size_out))
            val = max(0, int(eval(expr)))
        except Exception:
            try:
                val = int(expr)
            except Exception:
                val = 0
        return int(val * (dim_local / dim_out))

    # ──────── Texto overlays CRUD
    def _add_text_overlay(self):
        overlay = TextOverlay(text="Mi Canal", x="20", y="20", font_size=32, color="white")
        self._text_overlays.append(overlay)
        self._refresh_overlay_list()
        self._edit_overlay(overlay)

    def _refresh_overlay_list(self):
        for w in self._overlays_list_frame.winfo_children():
            w.destroy()
        if not self._text_overlays:
            ctk.CTkLabel(self._overlays_list_frame, text="Sin textos. Haz clic en '➕ Agregar texto'.",
                         font=ctk.CTkFont(size=12), text_color="#445566").pack(pady=30)
            return
        for i, ov in enumerate(self._text_overlays):
            self._build_overlay_row(self._overlays_list_frame, ov, i)

    def _build_overlay_row(self, parent, overlay: TextOverlay, idx: int):
        row = ctk.CTkFrame(parent, fg_color="#1A2030", corner_radius=10)
        row.pack(fill="x", padx=4, pady=4)

        en_var = ctk.BooleanVar(value=overlay.enabled)
        ctk.CTkCheckBox(row, text="", variable=en_var, width=24,
                        command=lambda: setattr(overlay, "enabled", en_var.get())).pack(side="left", padx=8, pady=10)

        info = ctk.CTkFrame(row, fg_color="transparent")
        info.pack(side="left", fill="x", expand=True, padx=4)
        text_color = overlay.color if overlay.color.startswith("#") else "#E2E8F0"
        ctk.CTkLabel(info, text=f'"{overlay.text}"', anchor="w",
                     font=ctk.CTkFont(size=13, weight="bold"), text_color=text_color).pack(anchor="w")
        ctk.CTkLabel(info, text=f"{overlay.font_name} {overlay.font_size}px  X={overlay.x} Y={overlay.y}",
                     font=ctk.CTkFont(size=10), text_color="#445566", anchor="w").pack(anchor="w")

        btns = ctk.CTkFrame(row, fg_color="transparent")
        btns.pack(side="right", padx=8)
        ctk.CTkButton(btns, text="✏️", width=34, height=28, fg_color="#1E3A5F", hover_color="#2563EB",
                      command=lambda ov=overlay: self._edit_overlay(ov)).pack(side="left", padx=(0, 4))
        ctk.CTkButton(btns, text="🗑", width=34, height=28, fg_color="#2A1A1A", hover_color="#7F1D1D",
                      command=lambda ov=overlay: self._delete_overlay(ov)).pack(side="left")

    def _edit_overlay(self, overlay: TextOverlay):
        win = ctk.CTkToplevel(self)
        win.title("Editar Texto")
        win.geometry("500x560")
        win.grab_set()
        win.configure(fg_color="#0D1117")

        scroll = ctk.CTkScrollableFrame(win, fg_color="transparent")
        scroll.pack(fill="both", expand=True)

        ctk.CTkLabel(scroll, text="✏️ Editar Texto", font=ctk.CTkFont(size=16, weight="bold")).pack(pady=(16, 10))

        frame = ctk.CTkFrame(scroll, fg_color="#1A2030", corner_radius=10)
        frame.pack(fill="x", padx=16, pady=(0, 10))

        text_var = ctk.StringVar(value=overlay.text)
        font_var = ctk.StringVar(value=overlay.font_name)
        size_var = ctk.StringVar(value=str(overlay.font_size))
        x_var = ctk.StringVar(value=str(overlay.x))
        y_var = ctk.StringVar(value=str(overlay.y))
        color_var = ctk.StringVar(value=overlay.color)
        bold_var = ctk.BooleanVar(value=overlay.bold)

        def row(label, var, width=240, **kw):
            r = ctk.CTkFrame(frame, fg_color="transparent")
            r.pack(fill="x", padx=14, pady=4)
            ctk.CTkLabel(r, text=label, font=ctk.CTkFont(size=12), text_color="#8899AA", width=110, anchor="w").pack(side="left")
            ctk.CTkEntry(r, textvariable=var, font=ctk.CTkFont(size=13), fg_color="#0D1117", width=width, **kw).pack(side="left")

        ctk.CTkLabel(frame, text="Texto:", font=ctk.CTkFont(size=12), text_color="#8899AA", anchor="w").pack(fill="x", padx=14, pady=(12,2))
        text_entry = ctk.CTkEntry(frame, textvariable=text_var, font=ctk.CTkFont(size=13), fg_color="#0D1117")
        text_entry.pack(fill="x", padx=14, pady=(0, 8))

        row("Fuente:", font_var)
        row("Tamaño (px):", size_var, width=70)
        chk_r = ctk.CTkFrame(frame, fg_color="transparent")
        chk_r.pack(fill="x", padx=14, pady=4)
        ctk.CTkCheckBox(chk_r, text="Negrita", variable=bold_var, font=ctk.CTkFont(size=12)).pack(side="left")

        # Posición
        ctk.CTkFrame(frame, fg_color="#1E2A3A", height=1).pack(fill="x", padx=14, pady=6)
        ctk.CTkLabel(frame, text="📌 Posición", font=ctk.CTkFont(size=13, weight="bold"), anchor="w").pack(fill="x", padx=14)

        pos_f = ctk.CTkFrame(frame, fg_color="transparent")
        pos_f.pack(fill="x", padx=14, pady=4)
        ctk.CTkLabel(pos_f, text="X:", font=ctk.CTkFont(size=12), text_color="#8899AA").pack(side="left")
        ctk.CTkEntry(pos_f, textvariable=x_var, width=130, font=ctk.CTkFont(size=12), fg_color="#0D1117").pack(side="left", padx=(4,12))
        ctk.CTkLabel(pos_f, text="Y:", font=ctk.CTkFont(size=12), text_color="#8899AA").pack(side="left")
        ctk.CTkEntry(pos_f, textvariable=y_var, width=130, font=ctk.CTkFont(size=12), fg_color="#0D1117").pack(side="left", padx=(4,0))

        presets_f = ctk.CTkFrame(frame, fg_color="transparent")
        presets_f.pack(fill="x", padx=14, pady=(4, 10))
        for name, px, py in [("↖ Sup izq","20","20"),("↑ Sup centro","(w-tw)/2","20"),("↗ Sup der","w-tw-20","20"),
                              ("↙ Inf izq","20","h-th-20"),("↓ Inf centro","(w-tw)/2","h-th-20"),("↘ Inf der","w-tw-20","h-th-20")]:
            ctk.CTkButton(presets_f, text=name, font=ctk.CTkFont(size=9), width=90, height=24, corner_radius=6,
                          fg_color="#1E2A3A", hover_color="#2563EB",
                          command=lambda px_=px, py_=py: (x_var.set(px_), y_var.set(py_))).pack(side="left", padx=2, pady=2)

        # Color
        ctk.CTkFrame(frame, fg_color="#1E2A3A", height=1).pack(fill="x", padx=14, pady=6)
        color_preview = ctk.CTkFrame(frame, fg_color="#1A2030", corner_radius=6, height=28)
        color_preview.pack(fill="x", padx=14, pady=(0,10))

        color_swatch = ctk.CTkFrame(color_preview, width=28, height=28, corner_radius=6,
                                     fg_color=overlay.color if overlay.color.startswith("#") else "#FFFFFF")
        color_swatch.pack(side="left", padx=(0,8))

        def pick_color():
            res = colorchooser.askcolor()
            if res and res[1]:
                color_var.set(res[1])
                color_swatch.configure(fg_color=res[1])

        ctk.CTkButton(color_preview, text="🎨 Elegir color", font=ctk.CTkFont(size=11),
                      width=110, height=28, fg_color="#1E3A5F", hover_color="#2563EB",
                      command=pick_color).pack(side="left")
        ctk.CTkEntry(color_preview, textvariable=color_var, width=110,
                     font=ctk.CTkFont(size=11), fg_color="#0D1117").pack(side="left", padx=(8,0))

        def save():
            overlay.text = text_var.get()
            overlay.font_name = font_var.get()
            try: overlay.font_size = int(size_var.get())
            except: pass
            overlay.bold = bold_var.get()
            overlay.x = x_var.get()
            overlay.y = y_var.get()
            overlay.color = color_var.get()
            self._refresh_overlay_list()
            self._update_text_preview()
            win.destroy()

        ctk.CTkButton(scroll, text="✅ Guardar", font=ctk.CTkFont(size=14, weight="bold"),
                      fg_color="#2563EB", hover_color="#1D4ED8", height=44,
                      command=save).pack(fill="x", padx=16, pady=12)

    def _delete_overlay(self, overlay):
        if overlay in self._text_overlays:
            self._text_overlays.remove(overlay)
        self._refresh_overlay_list()
        self._update_text_preview()

    # ──────── Imagen overlays CRUD
    def _add_image_overlay(self):
        path = filedialog.askopenfilename(
            title="Seleccionar imagen",
            filetypes=[("Imágenes", "*.png *.jpg *.jpeg *.webp *.bmp *.gif"), ("Todos", "*.*")]
        )
        if not path:
            return
        overlay = ImageOverlay(image_path=path, x="20", y="20", width=150)
        self._image_overlays.append(overlay)
        self._refresh_image_list()
        self._update_image_preview()
        self._edit_image_overlay(overlay)

    def _refresh_image_list(self):
        for w in self._img_list_frame.winfo_children():
            w.destroy()
        if not self._image_overlays:
            ctk.CTkLabel(self._img_list_frame,
                         text="Sin imágenes. Haz clic en '➕ Agregar imagen'.",
                         font=ctk.CTkFont(size=12), text_color="#445566").pack(pady=30)
            return
        for i, ov in enumerate(self._image_overlays):
            self._build_image_row(self._img_list_frame, ov, i)

    def _build_image_row(self, parent, overlay: ImageOverlay, idx: int):
        row = ctk.CTkFrame(parent, fg_color="#1A2030", corner_radius=10)
        row.pack(fill="x", padx=4, pady=4)

        en_var = ctk.BooleanVar(value=overlay.enabled)
        ctk.CTkCheckBox(row, text="", variable=en_var, width=24,
                        command=lambda: (setattr(overlay, "enabled", en_var.get()),
                                        self._update_image_preview())).pack(side="left", padx=8, pady=10)

        # Thumbnail de la imagen
        try:
            thumb = Image.open(overlay.image_path).convert("RGB")
            thumb.thumbnail((48, 48))
            thumb_tk = ImageTk.PhotoImage(thumb)
            lbl = tk.Label(row, image=thumb_tk, bg="#1A2030")
            lbl.image = thumb_tk
            lbl.pack(side="left", padx=(0, 8))
        except Exception:
            pass

        info = ctk.CTkFrame(row, fg_color="transparent")
        info.pack(side="left", fill="x", expand=True)
        ctk.CTkLabel(info, text=os.path.basename(overlay.image_path),
                     font=ctk.CTkFont(size=12, weight="bold"), anchor="w").pack(anchor="w")
        ctk.CTkLabel(info, text=f"X={overlay.x} Y={overlay.y}  W={overlay.width or 'auto'}  Opacidad={overlay.opacity:.0%}",
                     font=ctk.CTkFont(size=10), text_color="#445566", anchor="w").pack(anchor="w")

        btns = ctk.CTkFrame(row, fg_color="transparent")
        btns.pack(side="right", padx=8)
        ctk.CTkButton(btns, text="✏️", width=34, height=28, fg_color="#1E3A5F", hover_color="#2563EB",
                      command=lambda ov=overlay: self._edit_image_overlay(ov)).pack(side="left", padx=(0,4))
        ctk.CTkButton(btns, text="🗑", width=34, height=28, fg_color="#2A1A1A", hover_color="#7F1D1D",
                      command=lambda ov=overlay: self._delete_image_overlay(ov)).pack(side="left")

    def _edit_image_overlay(self, overlay: ImageOverlay):
        win = ctk.CTkToplevel(self)
        win.title("Configurar Imagen")
        win.geometry("480x460")
        win.grab_set()
        win.configure(fg_color="#0D1117")

        ctk.CTkLabel(win, text="🖼 Configurar Imagen",
                     font=ctk.CTkFont(size=16, weight="bold")).pack(pady=(16, 10))

        frame = ctk.CTkFrame(win, fg_color="#1A2030", corner_radius=10)
        frame.pack(fill="x", padx=16, pady=(0, 10))

        x_var = ctk.StringVar(value=str(overlay.x))
        y_var = ctk.StringVar(value=str(overlay.y))
        w_var = ctk.StringVar(value=str(overlay.width or ""))
        h_var = ctk.StringVar(value=str(overlay.height or ""))
        opacity_var = ctk.DoubleVar(value=overlay.opacity)

        def row(label, var, width=100):
            r = ctk.CTkFrame(frame, fg_color="transparent")
            r.pack(fill="x", padx=14, pady=4)
            ctk.CTkLabel(r, text=label, font=ctk.CTkFont(size=12), text_color="#8899AA", width=130, anchor="w").pack(side="left")
            ctk.CTkEntry(r, textvariable=var, font=ctk.CTkFont(size=13), fg_color="#0D1117", width=width).pack(side="left")

        row("Posición X:", x_var)
        row("Posición Y:", y_var)
        row("Ancho (px, 0=auto):", w_var)
        row("Alto (px, 0=auto):", h_var)

        # Presets posición
        pframe = ctk.CTkFrame(frame, fg_color="transparent")
        pframe.pack(fill="x", padx=14, pady=4)
        for name, px, py in [("↖ Sup izq","10","10"),("↑ Sup centro","(w-tw)/2","10"),("↗ Sup der","w-tw-10","10"),
                              ("↙ Inf izq","10","h-th-10"),("↘ Inf der","w-tw-10","h-th-10")]:
            ctk.CTkButton(pframe, text=name, font=ctk.CTkFont(size=9), width=90, height=24, corner_radius=6,
                          fg_color="#1E2A3A", hover_color="#059669",
                          command=lambda px_=px, py_=py: (x_var.set(px_), y_var.set(py_))).pack(side="left", padx=2, pady=2)

        # Opacidad
        ctk.CTkFrame(frame, fg_color="#1E2A3A", height=1).pack(fill="x", padx=14, pady=6)
        opa_row = ctk.CTkFrame(frame, fg_color="transparent")
        opa_row.pack(fill="x", padx=14, pady=4)
        ctk.CTkLabel(opa_row, text="Opacidad:", font=ctk.CTkFont(size=12), text_color="#8899AA", width=130, anchor="w").pack(side="left")
        opa_label = ctk.CTkLabel(opa_row, text=f"{overlay.opacity:.0%}", font=ctk.CTkFont(size=12), width=50)
        opa_slider = ctk.CTkSlider(opa_row, from_=0.0, to=1.0, variable=opacity_var,
                                    progress_color="#059669", button_color="#059669",
                                    command=lambda v: opa_label.configure(text=f"{v:.0%}"))
        opa_slider.pack(side="left", fill="x", expand=True)
        opa_label.pack(side="left", padx=(8,0))

        ctk.CTkFrame(frame, fg_color="transparent", height=8).pack()

        def save():
            overlay.x = x_var.get()
            overlay.y = y_var.get()
            try: overlay.width = int(w_var.get()) if w_var.get() else 0
            except: overlay.width = 0
            try: overlay.height = int(h_var.get()) if h_var.get() else 0
            except: overlay.height = 0
            overlay.opacity = opacity_var.get()
            self._refresh_image_list()
            self._update_image_preview()
            win.destroy()

        ctk.CTkButton(win, text="✅ Guardar", font=ctk.CTkFont(size=14, weight="bold"),
                      fg_color="#059669", hover_color="#047857", height=44,
                      command=save).pack(fill="x", padx=16, pady=12)

    def _delete_image_overlay(self, overlay):
        if overlay in self._image_overlays:
            self._image_overlays.remove(overlay)
        self._refresh_image_list()
        self._update_image_preview()

    # ──────── Whisper
    def _pick_color(self, kind: str):
        current = self.primary_color_hex if kind == "primary" else self.outline_color_hex
        result = colorchooser.askcolor(color=current, title="Elegir color")
        if result and result[1]:
            self._set_color(kind, result[1].upper())

    def _set_color(self, kind: str, hex_val: str):
        if kind == "primary":
            self.primary_color_hex = hex_val
            self._primary_preview.configure(fg_color=hex_val)
        else:
            self.outline_color_hex = hex_val
            self._outline_preview.configure(fg_color=hex_val)
        self._update_preview()

    def _start_transcription(self):
        if not self.video_path or not os.path.exists(self.video_path):
            self.status_label.configure(text="Primero carga un video", text_color="#FBBF24")
            return

        self.gen_btn.configure(state="disabled", text="Transcribiendo...")
        if hasattr(self, "gen_cancel_btn"):
            self.gen_cancel_btn.configure(state="normal")
        self.gen_progress.set(0)
        self.pct_label.configure(text="0%")
        self.time_label.configure(text="00:00 / 00:00")
        self._set_live_text("Iniciando Whisper...")

        model = self.model_var.get()
        lang_display = self._lang_display_var.get()
        lang_code_map = {v: k for k, v in IDIOMAS.items()}
        lang_code = lang_code_map.get(lang_display, "es")
        srt_out = self.srt_path_var.get()

        def on_progress(msg: str):
            self.after(0, lambda: self.status_label.configure(text=msg, text_color="#8899AA"))

        def on_segment(pct: float, text: str, current_sec: float, total_sec: float):
            from core.video_utils import seconds_to_hms
            def _upd():
                self.gen_progress.set(pct / 100)
                self.pct_label.configure(text=f"{pct:.0f}%")
                self.time_label.configure(
                    text=f"{seconds_to_hms(current_sec)} / {seconds_to_hms(total_sec)}"
                )
                if text:
                    self._set_live_text(text)
            self.after(0, _upd)

        def on_done(srt_path, segs):
            self.after(0, lambda: self._on_transcription_done(srt_path, segs))

        self._handler.transcribe(
            video_path=self.video_path,
            model_name=model, language=lang_code,
            output_srt_path=srt_out,
            progress_callback=on_progress,
            segment_callback=on_segment,
            done_callback=on_done,
        )

    def _cancel_transcription(self):
        self._handler.cancel()
        if hasattr(self, "gen_cancel_btn"):
            self.gen_cancel_btn.configure(state="disabled")
        self.status_label.configure(text="Cancelando... (espera un momento)", text_color="#EF4444")

    def _set_live_text(self, text: str):
        self.live_text.configure(state="normal")
        self.live_text.delete("1.0", "end")
        self.live_text.insert("1.0", text)
        self.live_text.configure(state="disabled")

    def _on_transcription_done(self, srt_path, segments):
        self.gen_btn.configure(state="normal", text="🤖  Generar Subtítulos con IA")
        if hasattr(self, "gen_cancel_btn"):
            self.gen_cancel_btn.configure(state="disabled")
        self.gen_progress.set(1)
        self.pct_label.configure(text="100%")
        if srt_path:
            self.srt_path = srt_path
            self.segments = segments
            self.tree.delete(*self.tree.get_children())
            for seg in segments:
                self.tree.insert("", "end", iid=seg["index"],
                                 values=(seg["index"], seg["start"], seg["end"], seg["text"]))
            self.status_label.configure(
                text=f"✅ {len(segments)} subtítulos generados", text_color="#4ADE80"
            )
            self._set_live_text(f"Completado: {len(segments)} subtítulos")
        else:
            self.status_label.configure(text="❌ Error en transcripción", text_color="#F87171")

    # ────────────────────────────── Inline editor handlers
    def _on_tree_select(self, event=None):
        """Al seleccionar una fila, carga sus datos en el editor inline."""
        selected = self.tree.selection()
        if not selected:
            return
        iid = selected[0]
        self._load_into_editor(iid)

    def _on_tree_double_click(self, event=None):
        """Doble clic: selecciona y pone el foco en el texto."""
        self._on_tree_select()
        if self._current_edit_iid:
            self._edit_text_box.focus_set()
            self._edit_text_box.mark_set("insert", "end")

    def _load_into_editor(self, iid: str):
        """Rellena el editor inline con los datos del ítem iid."""
        values = self.tree.item(iid, "values")
        if not values:
            return
        self._current_edit_iid = iid
        idx, start, end, text = values[0], values[1], values[2], values[3]

        self._edit_idx_label.configure(text=f"#{idx}")
        self._edit_start_var.set(start)
        self._edit_end_var.set(end)

        self._edit_text_box.delete("1.0", "end")
        self._edit_text_box.insert("1.0", text)

        # Actualizar contador de caracteres
        self._update_char_counter(text)

        # Actualizar botones prev/next
        all_iids = self.tree.get_children()
        pos = list(all_iids).index(iid) if iid in all_iids else 0
        total = len(all_iids)
        self._edit_counter_label.configure(
            text=f"Subtítulo {pos+1} de {total}  •  {len(text)} caracteres"
        )
        self._prev_btn.configure(state="normal" if pos > 0 else "disabled")
        self._next_btn.configure(state="normal" if pos < total - 1 else "disabled")

    def _on_edit_key(self, event=None):
        """Actualiza el contador de caracteres mientras se escribe."""
        text = self._edit_text_box.get("1.0", "end").strip()
        if self._current_edit_iid:
            all_iids = self.tree.get_children()
            try:
                pos = list(all_iids).index(self._current_edit_iid)
                total = len(all_iids)
                self._edit_counter_label.configure(
                    text=f"Subtítulo {pos+1} de {total}  •  {len(text)} caracteres"
                )
            except Exception:
                pass

    def _update_char_counter(self, text: str):
        count = len(text)
        color = "#F87171" if count > 120 else "#4ADE80" if count < 80 else "#FBBF24"
        try:
            self._edit_counter_label.configure(text_color=color)
        except Exception:
            pass

    def _save_inline_edit(self):
        """Guarda los cambios del editor inline en el tree y en segments."""
        iid = self._current_edit_iid
        if not iid:
            return
        new_text  = self._edit_text_box.get("1.0", "end").strip()
        new_start = self._edit_start_var.get().strip()
        new_end   = self._edit_end_var.get().strip()

        current_values = self.tree.item(iid, "values")
        if not current_values:
            return
        idx = current_values[0]

        # Actualizar treeview
        self.tree.item(iid, values=(idx, new_start, new_end, new_text))

        # Actualizar segmentos en memoria
        for seg in self.segments:
            if str(seg.get("index")) == str(idx):
                seg["start"] = new_start
                seg["end"]   = new_end
                seg["text"]  = new_text
                break

        # Feedback visual
        self._edit_idx_label.configure(text_color="#4ADE80")
        self.after(800, lambda: self._edit_idx_label.configure(text_color="#7C3AED"))

        # Avanzar al siguiente automáticamente (opcional)
        self._go_next_subtitle()

    def _delete_selected_subtitle(self):
        """Elimina el subtítulo seleccionado."""
        iid = self._current_edit_iid
        if not iid:
            return
        current_values = self.tree.item(iid, "values")
        if not current_values:
            return
        idx = current_values[0]

        # Quitar del tree
        all_iids = list(self.tree.get_children())
        pos = all_iids.index(iid) if iid in all_iids else 0
        self.tree.delete(iid)

        # Quitar de segments
        self.segments = [s for s in self.segments if str(s.get("index")) != str(idx)]

        # Seleccionar el siguiente
        remaining = self.tree.get_children()
        if remaining:
            next_iid = remaining[min(pos, len(remaining)-1)]
            self.tree.selection_set(next_iid)
            self.tree.see(next_iid)
            self._load_into_editor(next_iid)
        else:
            self._current_edit_iid = None
            self._edit_idx_label.configure(text="─")
            self._edit_text_box.delete("1.0", "end")

    def _go_prev_subtitle(self):
        """Navega al subtítulo anterior."""
        iid = self._current_edit_iid
        if not iid:
            return
        all_iids = self.tree.get_children()
        pos = list(all_iids).index(iid) if iid in all_iids else 0
        if pos > 0:
            prev_iid = all_iids[pos - 1]
            self.tree.selection_set(prev_iid)
            self.tree.see(prev_iid)
            self._load_into_editor(prev_iid)

    def _go_next_subtitle(self):
        """Navega al subtítulo siguiente."""
        iid = self._current_edit_iid
        if not iid:
            return
        all_iids = self.tree.get_children()
        pos = list(all_iids).index(iid) if iid in all_iids else 0
        if pos < len(all_iids) - 1:
            next_iid = all_iids[pos + 1]
            self.tree.selection_set(next_iid)
            self.tree.see(next_iid)
            self._load_into_editor(next_iid)

    def _edit_selected(self):
        """Compatibilidad: selecciona y pone foco en editor inline."""
        selected = self.tree.selection()
        if selected:
            self._load_into_editor(selected[0])
            self._edit_text_box.focus_set()

    def _save_srt(self):
        if self.srt_path and self.segments:
            self._handler.save_srt(self.segments, self.srt_path)
            self.status_label.configure(
                text=f"✅ Guardado: {os.path.basename(self.srt_path)}",
                text_color="#4ADE80"
            )
