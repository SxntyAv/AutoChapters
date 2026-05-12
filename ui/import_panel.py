"""
import_panel.py — Panel para importar video y mostrar metadata
"""
import os
import threading
import customtkinter as ctk
from tkinter import filedialog
from PIL import Image, ImageTk
from core.video_utils import get_video_metadata, get_thumbnail


class ImportPanel(ctk.CTkFrame):
    def __init__(self, master, on_video_loaded=None, **kwargs):
        super().__init__(master, fg_color="transparent", **kwargs)
        self.on_video_loaded = on_video_loaded
        self.video_path = None
        self.metadata = {}
        self._thumbnail_ref = None

        self._build_ui()

    def _build_ui(self):
        # Título
        ctk.CTkLabel(
            self, text="📁 Importar Video",
            font=ctk.CTkFont(family="Segoe UI", size=22, weight="bold"),
            anchor="w"
        ).pack(fill="x", padx=32, pady=(28, 4))

        ctk.CTkLabel(
            self,
            text="Selecciona tu VOD o grabación para comenzar",
            font=ctk.CTkFont(family="Segoe UI", size=13),
            text_color="#8899AA",
            anchor="w"
        ).pack(fill="x", padx=32, pady=(0, 20))

        # Zona de drop / selección
        self.drop_frame = ctk.CTkFrame(
            self,
            fg_color="#1A2030",
            corner_radius=16,
            border_width=2,
            border_color="#2A3A50",
        )
        self.drop_frame.pack(fill="x", padx=32, pady=(0, 20))

        self.drop_inner = ctk.CTkFrame(self.drop_frame, fg_color="transparent")
        self.drop_inner.pack(expand=True, pady=40, padx=40)

        ctk.CTkLabel(
            self.drop_inner,
            text="🎬",
            font=ctk.CTkFont(size=52),
        ).pack()

        ctk.CTkLabel(
            self.drop_inner,
            text="Arrastra un video o haz clic para seleccionar",
            font=ctk.CTkFont(family="Segoe UI", size=14),
            text_color="#8899AA",
        ).pack(pady=(8, 16))

        ctk.CTkButton(
            self.drop_inner,
            text="   Seleccionar Video",
            font=ctk.CTkFont(family="Segoe UI", size=14, weight="bold"),
            fg_color="#2563EB",
            hover_color="#1D4ED8",
            height=44,
            corner_radius=10,
            command=self._browse_file,
        ).pack()

        self.supported_label = ctk.CTkLabel(
            self.drop_inner,
            text="Formatos: MP4, MKV, MOV, AVI, TS, FLV",
            font=ctk.CTkFont(family="Segoe UI", size=11),
            text_color="#445566",
        )
        self.supported_label.pack(pady=(10, 0))

        # Separador
        ctk.CTkFrame(self, fg_color="#1E2A3A", height=1).pack(fill="x", padx=32, pady=4)

        # Panel de info del video (oculto hasta cargar)
        self.info_frame = ctk.CTkFrame(self, fg_color="#1A2030", corner_radius=16)
        # Se muestra después de cargar

        # Canvas de thumbnail
        self.thumb_label = ctk.CTkLabel(self, text="")
        self.meta_frame_inner = None

    def _browse_file(self):
        path = filedialog.askopenfilename(
            title="Seleccionar Video",
            filetypes=[
                ("Videos", "*.mp4 *.mkv *.mov *.avi *.ts *.flv *.webm *.wmv"),
                ("Todos los archivos", "*.*"),
            ]
        )
        if path:
            self._load_video(path)

    def _load_video(self, path: str):
        self.video_path = path
        # Actualizar zona de drop con nombre de archivo
        for widget in self.drop_inner.winfo_children():
            widget.destroy()

        ctk.CTkLabel(
            self.drop_inner,
            text="⏳ Analizando video...",
            font=ctk.CTkFont(family="Segoe UI", size=14),
            text_color="#8899AA",
        ).pack(pady=20)

        # Cargar metadata en hilo
        def _fetch():
            meta = get_video_metadata(path)
            thumb = get_thumbnail(path, time_seconds=5.0, size=(420, 240))
            self.after(0, lambda: self._show_info(path, meta, thumb))

        threading.Thread(target=_fetch, daemon=True).start()

    def _show_info(self, path: str, meta: dict, thumb: Image.Image | None):
        self.metadata = meta

        # Limpiar zona de drop
        for widget in self.drop_inner.winfo_children():
            widget.destroy()

        filename = os.path.basename(path)

        # Thumbnail
        if thumb:
            thumb_ctk = ctk.CTkImage(light_image=thumb, dark_image=thumb, size=(420, 240))
            thumb_lbl = ctk.CTkLabel(self.drop_inner, image=thumb_ctk, text="")
            thumb_lbl.pack(pady=(0, 12))
            self._thumbnail_ref = thumb_ctk

        # Nombre del archivo
        ctk.CTkLabel(
            self.drop_inner,
            text=f"✅  {filename}",
            font=ctk.CTkFont(family="Segoe UI", size=14, weight="bold"),
            text_color="#4ADE80",
        ).pack()

        # Cambiar video
        ctk.CTkButton(
            self.drop_inner,
            text="Cambiar video",
            font=ctk.CTkFont(family="Segoe UI", size=12),
            fg_color="#1E3A5F",
            hover_color="#1D4ED8",
            height=32,
            corner_radius=8,
            command=self._browse_file,
        ).pack(pady=(10, 0))

        # Panel de metadata
        self.info_frame.pack(fill="x", padx=32, pady=(16, 24))
        if self.meta_frame_inner:
            self.meta_frame_inner.destroy()

        self.meta_frame_inner = ctk.CTkFrame(self.info_frame, fg_color="transparent")
        self.meta_frame_inner.pack(fill="x", padx=24, pady=20)

        # Grid de metadata
        fields = [
            ("⏱ Duración",       meta.get("duration_str", "—")),
            ("📐 Resolución",     f"{meta.get('width',0)}x{meta.get('height',0)}"),
            ("🎞 FPS",            str(meta.get("fps", "—"))),
            ("🎬 Codec",          meta.get("codec", "—")),
            ("🔊 Audio",          "Sí" if meta.get("has_audio") else "No"),
            ("💾 Tamaño",         f"{meta.get('size_mb', '—')} MB"),
        ]

        for i, (label, value) in enumerate(fields):
            row = i // 3
            col = (i % 3) * 2
            ctk.CTkLabel(
                self.meta_frame_inner,
                text=label,
                font=ctk.CTkFont(family="Segoe UI", size=12),
                text_color="#6688AA",
                anchor="w",
            ).grid(row=row*2, column=col, sticky="w", padx=(0, 8), pady=(4, 0))
            ctk.CTkLabel(
                self.meta_frame_inner,
                text=value,
                font=ctk.CTkFont(family="Segoe UI", size=13, weight="bold"),
                text_color="#E2E8F0",
                anchor="w",
            ).grid(row=row*2+1, column=col, sticky="w", padx=(0, 32), pady=(0, 8))

        # Notificar al parent
        if self.on_video_loaded:
            self.on_video_loaded(path, meta)
