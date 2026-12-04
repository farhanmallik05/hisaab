from __future__ import annotations

import random
from pathlib import Path
from PIL import Image, ImageDraw, ImageFilter, ImageFont


def _load_font(size: int, mono: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = (
        ["C:/Windows/Fonts/consola.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf"]
        if mono
        else [
            "C:/Windows/Fonts/Nirmala.ttc",
            "/usr/share/fonts/truetype/noto/NotoSansDevanagari-Regular.ttf",
            "C:/Windows/Fonts/arial.ttf",
        ]
    )
    for path in candidates:
        if Path(path).exists():
            try:
                return ImageFont.truetype(path, size=size)
            except OSError:
                continue
    return ImageFont.load_default()


def render_kanta_parchi(
    out_path: Path,
    *,
    slip_no: str,
    slip_date: str,
    vehicle_no: str,
    commodity: str,
    gross_kg: int | None,
    tare_kg: int | None,
    net_kg: int | None,
    moisture_pct: str | None,
    seed: int = 7,
    smudge_net: bool = False,
    clean: bool = False,
) -> Path:
    """Render a realistic thermal weighbridge slip (kanta parchi) JPEG."""
    rng = random.Random(seed)
    w, h = 680, 480
    bg_shade = 248 if clean else rng.randint(232, 246)
    img = Image.new("RGB", (w, h), (bg_shade, bg_shade - 2, bg_shade - 6))
    draw = ImageDraw.Draw(img)

    title_font = _load_font(22, mono=False)
    mono_font = _load_font(20, mono=True)
    small_font = _load_font(15, mono=True)

    ink = (25, 25, 30) if clean else (rng.randint(35, 65), rng.randint(35, 65), rng.randint(40, 70))

    draw.rectangle([20, 16, w - 20, h - 16], outline=ink, width=2)
    draw.text((40, 28), "SHREE GANESH DHARAM KANTA / धर्म कांटा पर्ची", fill=ink, font=title_font)
    draw.line([(30, 64), (w - 30, 64)], fill=ink, width=1)

    lines = [
        ("Slip No   :", slip_no),
        ("Date      :", slip_date),
        ("Vehicle   :", vehicle_no),
        ("Commodity :", commodity),
        ("Gross Wt  :", f"{gross_kg} kg" if gross_kg is not None else "----"),
        ("Tare Wt   :", f"{tare_kg} kg" if tare_kg is not None else "----"),
        ("Net Wt    :", f"{net_kg} kg" if net_kg is not None else "----"),
        ("Moisture  :", f"{moisture_pct} %" if moisture_pct is not None else "-- %"),
    ]

    y = 84
    net_y = y
    for label, val in lines:
        draw.text((44, y), f"{label} {val}", fill=ink, font=mono_font)
        if label.startswith("Net Wt"):
            net_y = y
        y += 40

    draw.line([(30, h - 62), (w - 30, h - 62)], fill=ink, width=1)
    draw.text((44, h - 48), "Operator Sign: ____________   Mandi Gate Copy", fill=ink, font=small_font)

    # Deterministic smudge box over one net-weight digit for ask_weight
    if smudge_net:
        draw.rectangle([228, net_y + 2, 254, net_y + 26], fill=(155, 150, 145))

    if not clean:
        angle = rng.uniform(-3.5, 3.5)
        img = img.rotate(angle, resample=Image.Resampling.BICUBIC, fillcolor=(bg_shade, bg_shade - 2, bg_shade - 6))
        blur_r = rng.uniform(0.2, 1.2)
        if blur_r > 0.35:
            img = img.filter(ImageFilter.GaussianBlur(radius=blur_r))

    out_path.parent.mkdir(parents=True, exist_ok=True)
    quality = 88 if clean else rng.randint(42, 78)
    img.save(out_path, format="JPEG", quality=quality)
    return out_path
