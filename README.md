# AutoChapters — Reaction Video Editor

App de escritorio para Windows que te permite editar videos de reacción, agregar subtítulos automáticos con IA y exportar en segmentos.

## 🚀 Cómo iniciar

### Opción 1 (más fácil): Doble clic en el .bat
```
Iniciar AutoChapters.bat
```

### Opción 2: Desde PowerShell/CMD
```powershell
$env:PATH += ";$env:LOCALAPPDATA\FFmpeg"
python main.py
```

---

## ⚙️ Instalación (primera vez)

### 1. Instalar dependencias Python
```powershell
pip install customtkinter openai-whisper Pillow imageio imageio-ffmpeg
```

### 2. Instalar FFmpeg
```powershell
python setup_ffmpeg.py
```
Responde `s` cuando pregunte si deseas descargarlo.

---

## 📖 Flujo de uso

```
1. Importar video → 2. Configurar Layout → 3. Generar Subtítulos → 4. Exportar
```

### Tab 1: Importar Video
- Selecciona tu VOD/grabación (MP4, MKV, MOV, AVI, etc.)
- Verás el thumbnail y la metadata del video

### Tab 2: Layout
- Elige un preset (50/50, 30/70, 70/30) o configura manualmente
- Define las coordenadas de crop para la cámara y el contenido
- Vista previa en tiempo real del layout vertical

### Tab 3: Subtítulos
- Elige el modelo Whisper (base = bueno y rápido)
- Haz clic en "Generar Subtítulos con IA"
- Edita subtítulos incorrectos directamente en la tabla
- Personaliza fuente, tamaño, color, posición

### Tab 4: Exportar
- **Modo automático**: corta cada N minutos (ej: 3 minutos para YouTube Shorts/TikTok)
- **Modo manual**: haz clic en el timeline para agregar puntos de corte
- Elige la calidad y la carpeta de salida
- Haz clic en "Iniciar Renderizado"

---

## 📁 Estructura del proyecto

```
AutoChapters/
├── main.py                      # Entry point
├── setup_ffmpeg.py              # Instalador de FFmpeg
├── Iniciar AutoChapters.bat     # Lanzador fácil
├── requirements.txt
├── ui/
│   ├── app.py                   # Ventana principal
│   ├── import_panel.py          # Panel de importación
│   ├── layout_panel.py          # Editor de layout
│   ├── subtitle_panel.py        # Panel de subtítulos
│   └── export_panel.py          # Panel de exportación
└── core/
    ├── ffmpeg_handler.py        # Comandos FFmpeg
    ├── whisper_handler.py       # Transcripción Whisper
    └── video_utils.py           # Utilidades de video
```

---

## 💡 Tips

- **Primer uso**: el modelo `base` de Whisper (≈140MB) se descarga automáticamente la primera vez
- **Calidad**: usa CRF 18 para subir a YouTube/Twitch, CRF 23 para borrador rápido
- **Coordenadas de crop**: W:H son el tamaño, X:Y son el punto de inicio desde la esquina superior izquierda
- **Idioma**: el default es Español Latinoamericano (modelo Whisper `base`)
