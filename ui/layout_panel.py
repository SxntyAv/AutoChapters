"""
layout_panel.py — Editor visual de layout con selector de crop sobre frame real del video
"""
import io
import threading
import customtkinter as ctk
import tkinter as tk
from PIL import Image, ImageTk
from core.ffmpeg_handler import LayoutConfig
from core.video_utils import get_thumbnail


PRESETS = {
    "50/50 Vertical":     {"cam_ratio": 0.5,  "description": "Mitades iguales"},
    "30/70 (mas video)":  {"cam_ratio": 0.3,  "description": "Camara pequena, video grande"},
    "70/30 (mas camara)": {"cam_ratio": 0.7,  "description": "Camara grande, video pequeno"},
    "Personalizado":      {"cam_ratio": None, "description": "Coordenadas manuales"},
}

SELECT_MODES = ["Camara (zona roja)", "Contenido (zona verde)"]

# Canvas de seleccion visual: dimensiones fijas
CANVAS_W = 640
CANVAS_H = 360


class LayoutPanel(ctk.CTkFrame):
    def __init__(self, master, **kwargs):
        super().__init__(master, fg_color="transparent", **kwargs)
        self.video_meta = {}
        self.video_path = None
        self._layout_config = LayoutConfig()
        self._frame_img = None          # PIL Image del frame del video
        self._frame_tk = None           # PhotoImage para el canvas
        self._draw_start = None         # (x, y) inicio del drag
        self._rect_id = None            # ID del rectángulo en canvas
        self._cam_rect = None           # (x1,y1,x2,y2) px del canvas
        self._content_rect = None
        self._cam_rect_id = None
        self._content_rect_id = None
        self._cam_label_id = None
        self._content_label_id = None
        self._build_ui()

    def set_video_meta(self, meta: dict, video_path: str = None):
        self.video_meta = meta
        if video_path:
            self.video_path = video_path
        self._load_frame()

    def get_layout(self) -> LayoutConfig:
        try:
            self._layout_config.cam_w = int(self.cam_w_var.get())
            self._layout_config.cam_h = int(self.cam_h_var.get())
            self._layout_config.cam_x = int(self.cam_x_var.get())
            self._layout_config.cam_y = int(self.cam_y_var.get())
            self._layout_config.content_w = int(self.content_w_var.get())
            self._layout_config.content_h = int(self.content_h_var.get())
            self._layout_config.content_x = int(self.content_x_var.get())
            self._layout_config.content_y = int(self.content_y_var.get())
            self._layout_config.cam_on_top = self.cam_on_top_var.get()
            self._layout_config.cam_height_ratio = getattr(self, "cam_ratio_var", ctk.DoubleVar(value=0.35)).get()
        except ValueError:
            pass
        return self._layout_config

    def _build_ui(self):
        ctk.CTkLabel(
            self, text="🎬 Editor de Layout",
            font=ctk.CTkFont(family="Segoe UI", size=22, weight="bold"),
            anchor="w"
        ).pack(fill="x", padx=32, pady=(28, 4))

        ctk.CTkLabel(
            self,
            text="Arrastra sobre el frame del video para marcar la zona de Camara y la zona de Contenido",
            font=ctk.CTkFont(family="Segoe UI", size=13),
            text_color="#8899AA",
            anchor="w"
        ).pack(fill="x", padx=32, pady=(0, 16))

        # ── Bloque principal: canvas arriba, configuracion abajo
        outer = ctk.CTkFrame(self, fg_color="transparent")
        outer.pack(fill="both", expand=True, padx=32, pady=(0, 24))

        # ── Selector visual (canvas)
        self._build_visual_selector(outer)

        # ── Configuracion debajo
        bottom = ctk.CTkFrame(outer, fg_color="transparent")
        bottom.pack(fill="x", pady=(16, 0))
        bottom.columnconfigure(0, weight=1)
        bottom.columnconfigure(1, weight=1)
        bottom.columnconfigure(2, weight=0)

        self._build_coords_section(bottom)
        self._build_order_section(bottom)
        self._build_result_preview(bottom)

    def _build_visual_selector(self, parent):
        frame = ctk.CTkFrame(parent, fg_color="#1A2030", corner_radius=12)
        frame.pack(fill="x", pady=(0, 0))

        # Header con modo de selección
        header = ctk.CTkFrame(frame, fg_color="transparent")
        header.pack(fill="x", padx=16, pady=(12, 8))

        ctk.CTkLabel(
            header, text="Seleccionar zona sobre el video:",
            font=ctk.CTkFont(family="Segoe UI", size=13, weight="bold"),
        ).pack(side="left")

        self.mode_var = ctk.StringVar(value=SELECT_MODES[0])
        for mode in SELECT_MODES:
            color = "#1E3A5F" if "Camara" in mode else "#1E3A2A"
            border = "#2563EB" if "Camara" in mode else "#22C55E"
            rb = ctk.CTkRadioButton(
                header,
                text=mode,
                font=ctk.CTkFont(size=12),
                variable=self.mode_var,
                value=mode,
                fg_color=border,
                hover_color=border,
            )
            rb.pack(side="left", padx=(16, 0))

        # Botones de acción
        btn_frame = ctk.CTkFrame(header, fg_color="transparent")
        btn_frame.pack(side="right")

        ctk.CTkButton(
            btn_frame, text="🔄 Recargar frame",
            font=ctk.CTkFont(size=11),
            width=120, height=28,
            fg_color="#1E3A5F", hover_color="#2563EB",
            command=self._load_frame,
        ).pack(side="left", padx=(0, 8))

        ctk.CTkButton(
            btn_frame, text="🗑 Limpiar seleccion",
            font=ctk.CTkFont(size=11),
            width=130, height=28,
            fg_color="#2A1A1A", hover_color="#7F1D1D",
            command=self._clear_selections,
        ).pack(side="left")

        # Canvas de video
        canvas_container = ctk.CTkFrame(frame, fg_color="#060B12", corner_radius=8)
        canvas_container.pack(fill="x", padx=16, pady=(0, 8))

        self.canvas = tk.Canvas(
            canvas_container,
            width=CANVAS_W,
            height=CANVAS_H,
            bg="#060B12",
            highlightthickness=0,
            cursor="crosshair",
        )
        self.canvas.pack()

        # Instrucciones
        self.hint_label = ctk.CTkLabel(
            frame,
            text="Carga un video primero (pestana Importar), luego arrastra para seleccionar las zonas",
            font=ctk.CTkFont(size=11),
            text_color="#445566",
        )
        self.hint_label.pack(pady=(0, 12))

        # Eventos del canvas
        self.canvas.bind("<ButtonPress-1>", self._on_drag_start)
        self.canvas.bind("<B1-Motion>", self._on_drag_move)
        self.canvas.bind("<ButtonRelease-1>", self._on_drag_end)

        self._draw_placeholder()

    def _build_coords_section(self, parent):
        frame = ctk.CTkFrame(parent, fg_color="#1A2030", corner_radius=12)
        frame.grid(row=0, column=0, sticky="nsew", padx=(0, 12), pady=(0, 0))

        ctk.CTkLabel(
            frame, text="📐 Coordenadas de Crop",
            font=ctk.CTkFont(family="Segoe UI", size=13, weight="bold"),
            anchor="w"
        ).pack(fill="x", padx=14, pady=(12, 4))

        ctk.CTkLabel(
            frame,
            text="W=ancho  H=alto  X=inicio horizontal  Y=inicio vertical",
            font=ctk.CTkFont(size=10),
            text_color="#445566",
            anchor="w"
        ).pack(fill="x", padx=14, pady=(0, 8))

        # Cámara
        cam_f = ctk.CTkFrame(frame, fg_color="#0D1828", corner_radius=8)
        cam_f.pack(fill="x", padx=12, pady=(0, 8))

        ctk.CTkLabel(cam_f, text="🔴 Camara", font=ctk.CTkFont(size=12, weight="bold"), text_color="#60A5FA", anchor="w").pack(fill="x", padx=10, pady=(8, 4))

        cam_grid = ctk.CTkFrame(cam_f, fg_color="transparent")
        cam_grid.pack(fill="x", padx=10, pady=(0, 8))
        self.cam_w_var = ctk.StringVar(value="400")
        self.cam_h_var = ctk.StringVar(value="300")
        self.cam_x_var = ctk.StringVar(value="0")
        self.cam_y_var = ctk.StringVar(value="0")
        self._make_coord_entries(cam_grid, self.cam_w_var, self.cam_h_var, self.cam_x_var, self.cam_y_var, "#1E3A5F")

        # Contenido
        cont_f = ctk.CTkFrame(frame, fg_color="#0D1A0D", corner_radius=8)
        cont_f.pack(fill="x", padx=12, pady=(0, 12))

        ctk.CTkLabel(cont_f, text="🟢 Contenido", font=ctk.CTkFont(size=12, weight="bold"), text_color="#4ADE80", anchor="w").pack(fill="x", padx=10, pady=(8, 4))

        cont_grid = ctk.CTkFrame(cont_f, fg_color="transparent")
        cont_grid.pack(fill="x", padx=10, pady=(0, 8))
        self.content_w_var = ctk.StringVar(value="1280")
        self.content_h_var = ctk.StringVar(value="720")
        self.content_x_var = ctk.StringVar(value="0")
        self.content_y_var = ctk.StringVar(value="0")
        self._make_coord_entries(cont_grid, self.content_w_var, self.content_h_var, self.content_x_var, self.content_y_var, "#1E3A2A")

    def _make_coord_entries(self, parent, w_var, h_var, x_var, y_var, border_color):
        for col, (label, var) in enumerate([("W", w_var), ("H", h_var), ("X", x_var), ("Y", y_var)]):
            ctk.CTkLabel(parent, text=label, font=ctk.CTkFont(size=11), text_color="#8899AA").grid(row=0, column=col, padx=(0, 2))
            entry = ctk.CTkEntry(
                parent, textvariable=var,
                width=65, font=ctk.CTkFont(family="Consolas", size=12),
                fg_color="#0D1117",
                border_color=border_color,
                border_width=1,
            )
            entry.grid(row=1, column=col, padx=(0, 8))
            var.trace_add("write", lambda *_: self._refresh_result_preview())

    def _build_order_section(self, parent):
        frame = ctk.CTkFrame(parent, fg_color="#1A2030", corner_radius=12)
        frame.grid(row=0, column=1, sticky="nsew", padx=(0, 12), pady=(0, 0))

        ctk.CTkLabel(
            frame, text="📋 Orden de Apilado",
            font=ctk.CTkFont(size=13, weight="bold"),
            anchor="w"
        ).pack(fill="x", padx=14, pady=(12, 8))

        self.cam_on_top_var = ctk.BooleanVar(value=True)
        for text, val in [
            ("🎥 Camara arriba\n📺 Contenido abajo", True),
            ("📺 Contenido arriba\n🎥 Camara abajo", False),
        ]:
            ctk.CTkRadioButton(
                frame,
                text=text,
                font=ctk.CTkFont(size=12),
                variable=self.cam_on_top_var,
                value=val,
                command=self._refresh_result_preview,
            ).pack(anchor="w", padx=14, pady=6)

        # Control de Proporción de Output
        ctk.CTkLabel(
            frame, text="↕ Altura Cámara en Exportación:",
            font=ctk.CTkFont(size=12, weight="bold"),
            anchor="w"
        ).pack(fill="x", padx=14, pady=(12, 4))
        
        self.cam_ratio_var = ctk.DoubleVar(value=0.35)
        
        def _update_ratio_lbl(v):
            pct = int(float(v)*100)
            self._ratio_lbl.configure(text=f"Cámara: {pct}% | Contenido: {100-pct}%")
            self._enforce_aspect_ratios()
            self._redraw_rects()
            self._refresh_result_preview()
            
        self.cam_ratio_slider = ctk.CTkSlider(
            frame, from_=0.15, to=0.85, 
            variable=self.cam_ratio_var, 
            command=_update_ratio_lbl
        )
        self.cam_ratio_slider.pack(fill="x", padx=14, pady=(0, 4))
        
        self._ratio_lbl = ctk.CTkLabel(frame, text="Cámara: 35% | Contenido: 65%", font=ctk.CTkFont(size=11), text_color="#8899AA")
        self._ratio_lbl.pack(pady=(0, 12))

        # Presets
        ctk.CTkLabel(frame, text="Presets rapidos (Afecta las Zonas):", font=ctk.CTkFont(size=11), text_color="#445566", anchor="w").pack(fill="x", padx=14, pady=(0, 4))
        for name, config in PRESETS.items():
            if config["cam_ratio"] is not None:
                ctk.CTkButton(
                    frame,
                    text=f"{name} — {config['description']}",
                    font=ctk.CTkFont(size=11),
                    height=28,
                    fg_color="#1E2A3A",
                    hover_color="#2563EB",
                    anchor="w",
                    command=lambda r=config["cam_ratio"]: self._apply_preset(r),
                ).pack(fill="x", padx=14, pady=2)

    def _build_result_preview(self, parent):
        frame = ctk.CTkFrame(parent, fg_color="#1A2030", corner_radius=12)
        frame.grid(row=0, column=2, sticky="nsew", pady=(0, 0))

        ctk.CTkLabel(
            frame, text="Vista Final",
            font=ctk.CTkFont(size=13, weight="bold"),
        ).pack(pady=(12, 6))

        self.preview_canvas = tk.Canvas(
            frame,
            width=130,
            height=230,
            bg="#0D1117",
            highlightthickness=0,
        )
        self.preview_canvas.pack(padx=16, pady=(0, 6))

        ctk.CTkLabel(
            frame,
            text="1080x1920",
            font=ctk.CTkFont(size=10),
            text_color="#445566",
        ).pack(pady=(0, 12))

        self._refresh_result_preview()

    # ──────────────────────────────────────── Canvas visual
    def _draw_placeholder(self):
        self.canvas.delete("all")
        self.canvas.create_rectangle(0, 0, CANVAS_W, CANVAS_H, fill="#111827", outline="")
        self.canvas.create_text(
            CANVAS_W // 2, CANVAS_H // 2,
            text="Carga un video en la pestaña Importar\npara ver el frame aquí",
            fill="#2A3A50",
            font=("Segoe UI", 14),
            justify="center",
        )

    def _load_frame(self):
        if not self.video_path:
            return
        self.hint_label.configure(text="Cargando frame del video...")

        def _fetch():
            img = get_thumbnail(self.video_path, time_seconds=5.0, size=(CANVAS_W, CANVAS_H))
            self.after(0, lambda: self._set_frame(img))

        threading.Thread(target=_fetch, daemon=True).start()

    def _set_frame(self, img: Image.Image | None):
        if img is None:
            self.hint_label.configure(text="No se pudo extraer frame. Verifica que FFmpeg este en PATH.")
            return
        # Ajustar al canvas manteniendo relacion de aspecto
        img.thumbnail((CANVAS_W, CANVAS_H), Image.LANCZOS)
        self._frame_img = img
        self._frame_w = img.width
        self._frame_h = img.height
        self._frame_tk = ImageTk.PhotoImage(img)

        self.canvas.delete("all")
        # Centrar imagen en el canvas
        self._img_offset_x = (CANVAS_W - self._frame_w) // 2
        self._img_offset_y = (CANVAS_H - self._frame_h) // 2
        self.canvas.create_image(
            self._img_offset_x, self._img_offset_y,
            anchor="nw", image=self._frame_tk
        )
        self._redraw_rects()
        self.hint_label.configure(
            text="Selecciona el modo (Camara / Contenido) y arrastra un rectangulo sobre el video"
        )

    def _on_drag_start(self, event):
        self._draw_start = (event.x, event.y)
        if self._rect_id:
            self.canvas.delete(self._rect_id)
            self._rect_id = None

    def _on_drag_move(self, event):
        if not self._draw_start:
            return
        if self._rect_id:
            self.canvas.delete(self._rect_id)
        mode = self.mode_var.get()
        color = "#2563EB" if "Camara" in mode else "#22C55E"
        x0, y0 = self._draw_start
        x1, y1 = event.x, event.y
        self._rect_id = self.canvas.create_rectangle(
            x0, y0, x1, y1,
            outline=color, width=2,
            dash=(4, 2),
        )

    def _on_drag_end(self, event):
        if not self._draw_start:
            return
        x0, y0 = self._draw_start
        x1, y1 = event.x, event.y
        self._draw_start = None

        if self._rect_id:
            self.canvas.delete(self._rect_id)
            self._rect_id = None

        # Normalizar (min/max)
        rx0, ry0 = min(x0, x1), min(y0, y1)
        rx1, ry1 = max(x0, x1), max(y0, y1)

        # Ignorar selecciones muy pequeñas
        if abs(rx1 - rx0) < 10 or abs(ry1 - ry0) < 10:
            return

        mode = self.mode_var.get()
        if "Camara" in mode:
            self._cam_rect = (rx0, ry0, rx1, ry1)
            self._canvas_rect_to_coords(
                rx0, ry0, rx1, ry1,
                self.cam_w_var, self.cam_h_var, self.cam_x_var, self.cam_y_var
            )
        else:
            self._content_rect = (rx0, ry0, rx1, ry1)
            self._canvas_rect_to_coords(
                rx0, ry0, rx1, ry1,
                self.content_w_var, self.content_h_var, self.content_x_var, self.content_y_var
            )

        self._enforce_aspect_ratios()
        self._redraw_rects()
        self._refresh_result_preview()

    def _enforce_aspect_ratios(self):
        """Ajusta la altura de los rectángulos dibujados para que coincidan con la proporción de salida obligatoria."""
        if not hasattr(self, "_cam_rect") and not hasattr(self, "_content_rect"):
            return
            
        try:
            cam_ratio = self.cam_ratio_var.get()
        except Exception:
            cam_ratio = 0.35
            
        out_w = int(self.output_width_var.get())
        out_h = int(out_w * 16 / 9)
        
        target_cam_h = out_h * cam_ratio
        target_cam_ar = out_w / target_cam_h if target_cam_h > 0 else 1
        
        target_content_h = out_h * (1 - cam_ratio)
        target_content_ar = out_w / target_content_h if target_content_h > 0 else 1
        
        # Ajustar cámara
        if getattr(self, "_cam_rect", None):
            cx0, cy0, cx1, cy1 = self._cam_rect
            w = cx1 - cx0
            h = cy1 - cy0
            center_y = cy0 + h / 2
            
            new_h = w / target_cam_ar
            self._cam_rect = (cx0, center_y - new_h / 2, cx1, center_y + new_h / 2)
            self._canvas_rect_to_coords(
                self._cam_rect[0], self._cam_rect[1], self._cam_rect[2], self._cam_rect[3],
                self.cam_w_var, self.cam_h_var, self.cam_x_var, self.cam_y_var
            )
            
        # Ajustar contenido
        if getattr(self, "_content_rect", None):
            cx0, cy0, cx1, cy1 = self._content_rect
            w = cx1 - cx0
            h = cy1 - cy0
            center_y = cy0 + h / 2
            
            new_h = w / target_content_ar
            self._content_rect = (cx0, center_y - new_h / 2, cx1, center_y + new_h / 2)
            self._canvas_rect_to_coords(
                self._content_rect[0], self._content_rect[1], self._content_rect[2], self._content_rect[3],
                self.content_w_var, self.content_h_var, self.content_x_var, self.content_y_var
            )

    def _canvas_rect_to_coords(self, cx0, cy0, cx1, cy1, w_var, h_var, x_var, y_var):
        """Convierte coordenadas del canvas a coordenadas reales del video."""
        if not hasattr(self, "_frame_w") or not self._frame_w:
            return

        vid_w = self.video_meta.get("width", 1920)
        vid_h = self.video_meta.get("height", 1080)

        # Quitar offset de la imagen en el canvas
        ox = getattr(self, "_img_offset_x", 0)
        oy = getattr(self, "_img_offset_y", 0)

        # Clamp a los límites del frame mostrado
        fx0 = max(0, cx0 - ox)
        fy0 = max(0, cy0 - oy)
        fx1 = min(self._frame_w, cx1 - ox)
        fy1 = min(self._frame_h, cy1 - oy)

        # Escalar a coordenadas del video real
        scale_x = vid_w / self._frame_w
        scale_y = vid_h / self._frame_h

        vx = int(fx0 * scale_x)
        vy = int(fy0 * scale_y)
        vw = int((fx1 - fx0) * scale_x)
        vh = int((fy1 - fy0) * scale_y)

        # Asegurar valores válidos
        vw = max(1, vw)
        vh = max(1, vh)

        w_var.set(str(vw))
        h_var.set(str(vh))
        x_var.set(str(vx))
        y_var.set(str(vy))

    def _redraw_rects(self):
        """Redibuja los rectángulos guardados sobre el canvas."""
        for rid in [self._cam_rect_id, self._content_rect_id, self._cam_label_id, self._content_label_id]:
            if rid:
                self.canvas.delete(rid)
        self._cam_rect_id = None
        self._content_rect_id = None
        self._cam_label_id = None
        self._content_label_id = None

        if self._cam_rect:
            x0, y0, x1, y1 = self._cam_rect
            # Tkinter no soporta alpha en colores hex — usamos stipple para semitransparencia
            self._cam_rect_id = self.canvas.create_rectangle(
                x0, y0, x1, y1,
                outline="#2563EB", width=2,
                fill="#1E3A5F", stipple="gray25"
            )
            self._cam_label_id = self.canvas.create_text(
                (x0+x1)//2, y0+14,
                text="CAMARA",
                fill="#60A5FA",
                font=("Segoe UI", 9, "bold")
            )

        if self._content_rect:
            x0, y0, x1, y1 = self._content_rect
            self._content_rect_id = self.canvas.create_rectangle(
                x0, y0, x1, y1,
                outline="#22C55E", width=2,
                fill="#1E3A2A", stipple="gray25"
            )
            self._content_label_id = self.canvas.create_text(
                (x0+x1)//2, y0+14,
                text="CONTENIDO",
                fill="#4ADE80",
                font=("Segoe UI", 9, "bold")
            )

    def _clear_selections(self):
        self._cam_rect = None
        self._content_rect = None
        if self._frame_tk:
            self.canvas.delete("all")
            self.canvas.create_image(
                getattr(self, "_img_offset_x", 0),
                getattr(self, "_img_offset_y", 0),
                anchor="nw", image=self._frame_tk
            )
        else:
            self._draw_placeholder()
        self._cam_rect_id = None
        self._content_rect_id = None

    def _apply_preset(self, cam_ratio: float):
        w = self.video_meta.get("width", 1920)
        h = self.video_meta.get("height", 1080)
        cam_h = int(h * cam_ratio)
        content_h = h - cam_h

        self.cam_w_var.set(str(w))
        self.cam_h_var.set(str(cam_h))
        self.cam_x_var.set("0")
        self.cam_y_var.set("0")
        self.content_w_var.set(str(w))
        self.content_h_var.set(str(content_h))
        self.content_x_var.set("0")
        self.content_y_var.set(str(cam_h))

        self._refresh_result_preview()

    def _refresh_result_preview(self):
        canvas = self.preview_canvas
        canvas.delete("all")

        cw = 130
        ch = 230

        cam_on_top = self.cam_on_top_var.get()

        try:
            cam_frac = getattr(self, "cam_ratio_var", ctk.DoubleVar(value=0.35)).get()
        except Exception:
            cam_frac = 0.35

        cam_ph = int(ch * cam_frac)
        content_ph = ch - cam_ph

        if cam_on_top:
            cam_y0, cam_y1 = 0, cam_ph
            cont_y0, cont_y1 = cam_ph, ch
        else:
            cont_y0, cont_y1 = 0, content_ph
            cam_y0, cam_y1 = content_ph, ch

        canvas.create_rectangle(2, cam_y0+1, cw-2, cam_y1-1, fill="#1E3A5F", outline="#2563EB", width=2)
        canvas.create_text(cw//2, (cam_y0+cam_y1)//2, text="Cam", fill="#7EB3FF", font=("Segoe UI", 9, "bold"))

        canvas.create_rectangle(2, cont_y0+1, cw-2, cont_y1-1, fill="#1E3A2A", outline="#22C55E", width=2)
        canvas.create_text(cw//2, (cont_y0+cont_y1)//2, text="Video", fill="#7EC899", font=("Segoe UI", 9, "bold"))
