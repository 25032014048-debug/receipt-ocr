#!/usr/bin/env python3
"""Buat nota sintetis berukuran bervariasi untuk profiling/load test (cadangan bila nota asli belum ada).
Hasil profiling lebih bermakna bila --images diarahkan ke foto nota asli dataset lokal."""
import argparse, pathlib, random, shutil
from PIL import Image, ImageDraw, ImageFont

ITEMS = ["NASI GORENG", "MIE AYAM", "ES TEH", "KOPI HITAM", "AYAM BAKAR", "TEMPE", "AIR MINERAL", "SOTO"]
SIZES = {"s": 800, "m": 1600, "l": 3200}


def receipt(width, seed):
    rnd = random.Random(seed)
    scale = width / 800
    font = ImageFont.load_default(size=int(26 * scale))
    rows = ["WARUNG BU SITI", "Jl. Merdeka No. 5", f"{rnd.randint(1,28):02d}/0{rnd.randint(1,9)}/2024 14:33", ""]
    total = 0
    for _ in range(rnd.randint(4, 9)):
        q, p = rnd.randint(1, 3), rnd.choice([5, 8, 12, 15, 20]) * 1000
        rows.append(f"{rnd.choice(ITEMS)} {q} x {p:,} {q*p:,}".replace(",", ".")); total += q * p
    rows += ["", f"TOTAL {total:,}".replace(",", "."), f"TUNAI {total + 5000:,}".replace(",", "."), "TERIMA KASIH"]
    img = Image.new("RGB", (width, int((len(rows) * 44 + 80) * scale)), "white")
    d = ImageDraw.Draw(img)
    for i, r in enumerate(rows):
        d.text((int(30 * scale), int((30 + i * 44) * scale)), r, fill="black", font=font)
    return img


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="experiments/samples")
    ap.add_argument("--n", type=int, default=4, help="jumlah gambar per ukuran")
    ap.add_argument("--copy-to", default=None, help="salin satu gambar ukuran sedang ke path ini")
    a = ap.parse_args()
    out = pathlib.Path(a.out); out.mkdir(parents=True, exist_ok=True)
    for tag, w in SIZES.items():
        for i in range(a.n):
            receipt(w, i).save(out / f"{tag}_{i}.jpg", quality=88)
    if a.copy_to:
        shutil.copy(out / "m_0.jpg", a.copy_to)
    print(f"{a.n * len(SIZES)} gambar di {out}")
