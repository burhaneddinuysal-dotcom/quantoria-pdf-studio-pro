"""Generate Microsoft Store MSIX manifest icons and Partner Center listing icons from master icon."""
from __future__ import annotations

from pathlib import Path
from PIL import Image


ROOT = Path(__file__).resolve().parents[1]
MASTER_ICON = ROOT / "assets" / "quantoria-app-icon.png"
STORE_ASSETS_DIR = ROOT / "store" / "assets"
STORE_LISTING_DIR = ROOT / "store" / "listing"


def generate_store_assets() -> list[tuple[Path, tuple[int, int], int]]:
    if not MASTER_ICON.is_file():
        raise FileNotFoundError(f"Ana ikon bulunamadı: {MASTER_ICON}")

    STORE_ASSETS_DIR.mkdir(parents=True, exist_ok=True)
    STORE_LISTING_DIR.mkdir(parents=True, exist_ok=True)

    results: list[tuple[Path, tuple[int, int], int]] = []
    with Image.open(MASTER_ICON) as raw:
        master = raw.convert("RGBA")

        square_targets = [
            (STORE_ASSETS_DIR / "StoreLogo.png", (50, 50)),
            (STORE_ASSETS_DIR / "Square44x44Logo.png", (44, 44)),
            (STORE_ASSETS_DIR / "Square150x150Logo.png", (150, 150)),
            (STORE_LISTING_DIR / "AppIcon_300x300.png", (300, 300)),
            (STORE_LISTING_DIR / "StoreTile_1080x1080.png", (1080, 1080)),
        ]
        for target_path, size in square_targets:
            resized = master.resize(size, Image.Resampling.LANCZOS)
            resized.save(target_path, format="PNG", optimize=True)
            results.append((target_path, resized.size, target_path.stat().st_size))

        # Wide tile (310x150): deep navy background matching icon palette with centered icon
        wide_path = STORE_LISTING_DIR / "Wide310x150Logo.png"
        wide_canvas = Image.new("RGBA", (310, 150), (15, 23, 42, 255))
        icon_side = 122
        wide_icon = master.resize((icon_side, icon_side), Image.Resampling.LANCZOS)
        ox = (310 - icon_side) // 2
        oy = (150 - icon_side) // 2
        wide_canvas.paste(wide_icon, (ox, oy), wide_icon)
        wide_canvas.save(wide_path, format="PNG", optimize=True)
        results.append((wide_path, wide_canvas.size, wide_path.stat().st_size))

    return results


if __name__ == "__main__":
    generated = generate_store_assets()
    for path, dims, nbytes in generated:
        print(f"{path.relative_to(ROOT)} -> {dims[0]}x{dims[1]} RGBA ({nbytes} bytes)")
