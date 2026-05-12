"""
app.py — Ventana principal de AutoChapters con navegación por tabs
"""
import customtkinter as ctk
from ui.import_panel import ImportPanel
from ui.layout_panel import LayoutPanel
from ui.subtitle_panel import SubtitlePanel
from ui.export_panel import ExportPanel
from ui.downloader_panel import DownloaderPanel


TABS = [
    ("📥", "Descargar"),
    ("📁", "Importar"),
    ("🎬", "Layout"),
    ("💬", "Subtítulos"),
    ("✂️", "Exportar"),
]


class AutoChaptersApp(ctk.CTk):
    def __init__(self):
        super().__init__()

        self.title("AutoChapters — Reaction Video Editor")
        self.geometry("1280x860")
        self.minsize(960, 680)
        self.configure(fg_color="#0D1117")

        ctk.set_appearance_mode("dark")
        ctk.set_default_color_theme("blue")

        self._video_path = None
        self._video_meta = {}
        self._active_tab = 1  # Empieza en "Importar"

        self._build_ui()

    def _build_ui(self):
        # ── Header bar
        header = ctk.CTkFrame(self, fg_color="#090E18", height=64, corner_radius=0)
        header.pack(fill="x", side="top")
        header.pack_propagate(False)

        logo_frame = ctk.CTkFrame(header, fg_color="transparent")
        logo_frame.pack(side="left", padx=20, pady=12)

        ctk.CTkLabel(
            logo_frame,
            text="⚡ AutoChapters",
            font=ctk.CTkFont(family="Segoe UI", size=20, weight="bold"),
            text_color="#FFFFFF",
        ).pack(side="left")

        ctk.CTkLabel(
            logo_frame,
            text="  Reaction Video Editor",
            font=ctk.CTkFont(family="Segoe UI", size=13),
            text_color="#4A6A8A",
        ).pack(side="left")

        self.status_dot = ctk.CTkLabel(
            header,
            text="● Sin video cargado",
            font=ctk.CTkFont(family="Segoe UI", size=12),
            text_color="#445566",
        )
        self.status_dot.pack(side="right", padx=20)

        # ── Tab navigation
        nav = ctk.CTkFrame(self, fg_color="#0D1320", height=56, corner_radius=0)
        nav.pack(fill="x", side="top")
        nav.pack_propagate(False)

        self._tab_buttons = []
        nav_inner = ctk.CTkFrame(nav, fg_color="transparent")
        nav_inner.pack(side="left", padx=12, pady=8)

        tab_colors = {
            0: "#2563EB",   # Descargar — azul
            1: "#2563EB",   # Importar — azul
            2: "#2563EB",   # Layout — azul
            3: "#7C3AED",   # Subtítulos — púrpura
            4: "#16A34A",   # Exportar — verde
        }

        for i, (icon, label) in enumerate(TABS):
            active = (i == self._active_tab)
            accent = tab_colors.get(i, "#2563EB")
            btn = ctk.CTkButton(
                nav_inner,
                text=f" {icon}  {label} ",
                font=ctk.CTkFont(family="Segoe UI", size=13),
                width=140,
                height=38,
                corner_radius=8,
                fg_color="#1A2535" if active else "transparent",
                hover_color="#1A2535",
                border_width=1 if active else 0,
                border_color=accent if active else "#0D1320",
                text_color="#FFFFFF" if active else "#6688AA",
                command=lambda idx=i: self._switch_tab(idx),
            )
            btn.pack(side="left", padx=4)
            self._tab_buttons.append(btn)
            # Guardar el accent de cada tab
            btn._accent_color = accent

        step_frame = ctk.CTkFrame(nav, fg_color="transparent")
        step_frame.pack(side="right", padx=20)
        ctk.CTkLabel(
            step_frame,
            text="Descargar → Importar → Layout → Subtítulos → Exportar",
            font=ctk.CTkFont(family="Segoe UI", size=10),
            text_color="#2A3A50",
        ).pack()

        # ── Content area
        self.content_frame = ctk.CTkScrollableFrame(
            self,
            fg_color="#0D1117",
            corner_radius=0,
            scrollbar_button_color="#1E2A3A",
            scrollbar_button_hover_color="#2563EB",
        )
        self.content_frame.pack(fill="both", expand=True)

        # ── Build all panels
        self.downloader_panel = DownloaderPanel(
            self.content_frame,
            on_download_complete=self._on_download_complete,
        )

        self.import_panel = ImportPanel(
            self.content_frame,
            on_video_loaded=self._on_video_loaded,
        )

        self.layout_panel = LayoutPanel(self.content_frame)

        self.subtitle_panel = SubtitlePanel(
            self.content_frame,
            get_layout_fn=self.layout_panel.get_layout
        )

        self.export_panel = ExportPanel(
            self.content_frame,
            get_layout_fn=self.layout_panel.get_layout,
            get_srt_fn=self.subtitle_panel.get_srt_path,
            get_style_fn=self.subtitle_panel.get_style,
            get_video_meta_fn=lambda: self._video_meta,
            get_overlays_fn=self.subtitle_panel.get_text_overlays,
            get_images_fn=self.subtitle_panel.get_image_overlays,
            get_chapter_fn=self.subtitle_panel.get_chapter_config,
        )

        # Show default tab (Importar)
        self._show_panel(self._active_tab)

    def _switch_tab(self, idx: int):
        self._active_tab = idx
        for i, btn in enumerate(self._tab_buttons):
            accent = getattr(btn, "_accent_color", "#2563EB")
            if i == idx:
                btn.configure(
                    fg_color="#1A2535",
                    text_color="#FFFFFF",
                    border_width=1,
                    border_color=accent,
                )
            else:
                btn.configure(
                    fg_color="transparent",
                    text_color="#6688AA",
                    border_width=0,
                    border_color="#0D1320",
                )
        self._show_panel(idx)

    def _show_panel(self, idx: int):
        panels = [
            self.downloader_panel,
            self.import_panel,
            self.layout_panel,
            self.subtitle_panel,
            self.export_panel,
        ]
        for i, panel in enumerate(panels):
            if i == idx:
                panel.pack(fill="both", expand=True)
                if hasattr(panel, "on_show"):
                    panel.on_show()
            else:
                panel.pack_forget()

    def _on_download_complete(self, filepath: str):
        """Callback: video descargado. Carga automáticamente en el panel Importar."""
        self._switch_tab(1)  # Ir a Importar
        self.import_panel._load_video(filepath)

    def _on_video_loaded(self, path: str, meta: dict):
        self._video_path = path
        self._video_meta = meta

        # Notificar a todos los paneles
        self.layout_panel.set_video_meta(meta, video_path=path)
        self.subtitle_panel.set_video_path(path)
        self.export_panel.set_video_path(path)

        # Actualizar status
        import os
import utils.transport
import utils.session
        filename = os.path.basename(path)
        duration = meta.get("duration_str", "?")
        self.status_dot.configure(
            text=f"● {filename}  ({duration})",
            text_color="#4ADE80",
        )
