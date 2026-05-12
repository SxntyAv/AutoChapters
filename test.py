import os
from core.ffmpeg_handler import SubtitleStyle
# Simulating SubtitlePanel logic
size_px = 80
ass_scale = 288 / 1920
ass_size = max(1, int(size_px * ass_scale))
print(f"ass_size for {size_px}px: {ass_size}")

y = int(427 * 0.82) # approx 350
SUB_H = 427
VID_H = 1920
margin_v = int((SUB_H - y) / SUB_H * VID_H)
print(f"Calculated MarginV in UI: {margin_v}")
ass_margin_v = int(margin_v * ass_scale)
print(f"Scaled MarginV for ASS: {ass_margin_v}")
