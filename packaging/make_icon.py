"""Generate packaging/icon.ico (256px rounded dark gradient + waveform bars)."""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw


def make_icon(out_path: Path) -> None:
    size = 256
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    # Rounded square gradient background
    mask = Image.new("L", (size, size), 0)
    ImageDraw.Draw(mask).rounded_rectangle((8, 8, size - 8, size - 8), radius=48, fill=255)

    grad = Image.new("RGBA", (size, size), (0, 0, 0, 255))
    gdraw = ImageDraw.Draw(grad)
    for y in range(size):
        t = y / (size - 1)
        r = int(20 + 18 * (1 - t))
        g = int(32 + 52 * t)
        b = int(72 + 120 * t)
        gdraw.line((0, y, size, y), fill=(r, g, b, 255))

    img.paste(grad, (0, 0), mask)

    # Stylized waveform bars in the center
    heights = [36, 76, 130, 168, 118, 152, 92, 48]
    bar_w = 16
    gap = 10
    total_w = len(heights) * bar_w + (len(heights) - 1) * gap
    x0 = (size - total_w) // 2
    cy = size // 2

    for i, h in enumerate(heights):
        x = x0 + i * (bar_w + gap)
        color = (96, 165, 250, 255) if i % 2 == 0 else (248, 250, 252, 255)
        draw.rounded_rectangle(
            (x, cy - h // 2, x + bar_w, cy + h // 2),
            radius=bar_w // 2,
            fill=color,
        )

    out_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(
        out_path,
        format="ICO",
        sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)],
    )


if __name__ == "__main__":
    make_icon(Path(__file__).resolve().parent / "icon.ico")
