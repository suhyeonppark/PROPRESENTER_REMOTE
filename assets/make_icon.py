"""리모컨 앱 아이콘(assets/icon.ico) 생성.

인디고 라운드 사각형 배경 위에 흰색 리모컨 모양을 그린다.
"""
import os
from PIL import Image, ImageDraw

S = 256
img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
d = ImageDraw.Draw(img)

INDIGO = (99, 102, 241, 255)
WHITE = (255, 255, 255, 255)

# 배경: 인디고 라운드 사각형
d.rounded_rectangle([6, 6, S - 6, S - 6], radius=58, fill=INDIGO)

# 리모컨 몸체: 흰색 세로 라운드 사각형
bw, bh = 104, 168
x0 = (S - bw) // 2
y0 = (S - bh) // 2
d.rounded_rectangle([x0, y0, x0 + bw, y0 + bh], radius=38, fill=WHITE)

# 상단 원형 버튼(인디고)
cx = S // 2
cy = y0 + 46
r = 24
d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=INDIGO)

# 하단 버튼 3줄(인디고 바)
barw, barh, gap = 56, 15, 22
bx = cx - barw // 2
by = cy + 40
for i in range(3):
    yy = by + i * (barh + gap)
    d.rounded_rectangle([bx, yy, bx + barw, yy + barh], radius=barh // 2, fill=INDIGO)

out = os.path.join(os.path.dirname(__file__), "icon.ico")
img.save(out, sizes=[(16, 16), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
print("wrote", out)
