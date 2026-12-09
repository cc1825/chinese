"""学习中文 홈 화면 아이콘: 흰 여백 없이 가장자리까지 꽉 찬(full-bleed) 아이콘 생성.

- 바탕: 가장자리까지 이어지는 코발트 그라데이션(밝은 흰색 없음, 알파 없음)
- 글자: 흰 H (기존 아이콘과 같은 자형/비율, 그림자 없음)
- 180/192/512 + 마스커블 512(안전 영역 80%)
"""
from PIL import Image, ImageDraw
import numpy as np

S = 512


def gradient(size=S, light=1.0):
    """대각선 코발트 그라데이션 + 부드러운 하이라이트. 어떤 픽셀도 흰색에 가깝지 않다."""
    y, x = np.mgrid[0:size, 0:size].astype(np.float32)
    xn, yn = x / (size - 1), y / (size - 1)
    t = np.clip((xn * 0.45 + yn * 0.55), 0, 1)

    # 세 정지점: 위/왼쪽 #3E6BE4 -> 가운데 #1D4ED8 -> 아래/오른쪽 #123089
    stops = [(0.0, (62, 107, 228)), (0.55, (29, 78, 216)), (1.0, (18, 48, 137))]
    out = np.zeros((size, size, 3), np.float32)
    for i in range(len(stops) - 1):
        a, ca = stops[i]
        b, cb = stops[i + 1]
        m = (t >= a) & (t <= b)
        f = np.clip((t - a) / (b - a), 0, 1)[..., None]
        for c in range(3):
            out[..., c] = np.where(m, ca[c] + (cb[c] - ca[c]) * f[..., 0], out[..., c])

    # 왼쪽 위 부드러운 빛(최대 +16) — 흰색이 아니라 파란 빛
    r = np.sqrt(((xn - 0.34) * 1.15) ** 2 + ((yn - 0.22) * 1.0) ** 2)
    glow = np.clip(1 - r / 0.62, 0, 1) ** 2 * 16 * light
    out += glow[..., None] * np.array([1.0, 0.92, 0.72], np.float32)

    return Image.fromarray(np.clip(out, 0, 255).astype(np.uint8), "RGB")


def draw_h(size=S, scale=1.0):
    """기존 아이콘에서 잰 H 자형 그대로. scale<1 이면 가운데 기준 축소(마스커블 안전 영역)."""
    im = gradient(size)
    d = ImageDraw.Draw(im)
    # 기준 512 좌표
    x0, x1 = 126, 370
    y0, y1 = 106, 404
    stem = 74
    bar_t, bar_b = 217, 275
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2

    def sc(v, c):
        return c + (v - c) * scale

    def rect(a, b, c, e):
        d.rectangle([round(sc(a, cx)), round(sc(b, cy)), round(sc(c, cx)), round(sc(e, cy))], fill=(255, 255, 255))

    rect(x0, y0, x0 + stem, y1)          # 왼쪽 기둥
    rect(x1 - stem, y0, x1, y1)          # 오른쪽 기둥
    rect(x0, bar_t, x1, bar_b)           # 가로획
    return im


if __name__ == "__main__":
    master = draw_h(512)
    master.save("icon-512.png", optimize=True)
    master.resize((192, 192), Image.LANCZOS).save("icon-192.png", optimize=True)
    master.resize((180, 180), Image.LANCZOS).save("icon-180.png", optimize=True)
    master.resize((180, 180), Image.LANCZOS).save("apple-touch-icon.png", optimize=True)
    draw_h(512, scale=0.78).save("icon-512-maskable.png", optimize=True)
    print("icons written")
