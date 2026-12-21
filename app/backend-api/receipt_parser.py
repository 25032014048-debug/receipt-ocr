"""Ekstraksi field (toko, tanggal, item, total) dari keluaran OCR.

Pendekatan heuristik (regex + posisi baris), sesuai proposal bagian 4.
Input : list of {"text": str, "score": float, "box": [[x,y]*4]}
Output: dict field + confidence per field (confidence = skor OCR baris sumber).
Heuristik ini sengaja sederhana; kegagalannya harus dianalisis, bukan disembunyikan.
"""
import re
from datetime import date
from statistics import mean, median

MONTHS = {
    "jan": 1, "januari": 1, "january": 1, "feb": 2, "februari": 2, "february": 2,
    "mar": 3, "maret": 3, "march": 3, "apr": 4, "april": 4, "mei": 5, "may": 5,
    "jun": 6, "juni": 6, "june": 6, "jul": 7, "juli": 7, "july": 7,
    "agu": 8, "agt": 8, "agustus": 8, "aug": 8, "august": 8,
    "sep": 9, "sept": 9, "september": 9, "okt": 10, "oktober": 10, "oct": 10, "october": 10,
    "nov": 11, "november": 11, "des": 12, "desember": 12, "dec": 12, "december": 12,
}
AMOUNT_RE = re.compile(r"(?<![\w.,])\d[\d.,]*\d(?![\w])|(?<![\w.,])\d(?![\w.,])")
TOTAL_STRONG = re.compile(r"grand\s*total|total\s*bayar|total\s*belanja|total\s*tagihan|amount\s*due|jumlah\s*bayar|total\s*harga|total\s*akhir", re.I)
TOTAL_ANY = re.compile(r"total|jumlah", re.I)
TOTAL_EXCL = re.compile(r"sub\s*total|total\s*item|total\s*qty|total\s*disc|total\s*diskon|jumlah\s*item", re.I)
NON_ITEM = re.compile(r"total|tunai|cash|kembali|change|ppn|tax|pajak|diskon|disc|bayar|kartu|card|debit|qris|service|rounding|pembulatan|kasir|tanggal|date|time|jam|telp|phone|npwp|terima\s*kasih|thank", re.I)
NON_STORE = re.compile(r"telp|tel\b|phone|npwp|jl\.|jalan|alamat|struk|nota|invoice|receipt|kasir|www\.|http|@|no\.|\bhp\b|\bwa\b", re.I)
QTY_RE = re.compile(r"(?<![\w.,])(\d+(?:[.,]\d+)?)\s*[xX@]\s*(?=\S|$)")


def parse_amount(s):
    """'Rp 12.500' -> 12500.0 ; '9.00' -> 9.0 ; '1,234.50' -> 1234.5 ; '12,50' -> 12.5"""
    s = re.sub(r"[^\d.,]", "", s or "").strip(".,")
    if not re.search(r"\d", s):
        return None
    has_dot, has_comma = "." in s, "," in s
    if has_dot and has_comma:
        dec = "." if s.rfind(".") > s.rfind(",") else ","
        thou = "," if dec == "." else "."
        s = s.replace(thou, "").replace(dec, ".")
    elif has_dot or has_comma:
        sep = "." if has_dot else ","
        parts = s.split(sep)
        if len(parts) > 2 or (len(parts[1]) == 3 and 0 < len(parts[0]) <= 3 and parts[0] != "0"):
            s = "".join(parts)          # pemisah ribuan
        else:
            s = parts[0] + "." + parts[1]  # desimal
    try:
        return float(s)
    except ValueError:
        return None


def parse_date(text):
    """Kembalikan tanggal ISO (YYYY-MM-DD) pertama yang valid, atau None. Format lokal: hari-bulan-tahun."""
    cands = []
    for m in re.finditer(r"(?<!\d)(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})(?!\d)", text):
        cands.append((int(m[1]), int(m[2]), int(m[3])))
    for m in re.finditer(r"(?<!\d)(\d{1,2})[-/.](\d{1,2})[-/.](\d{2,4})(?!\d)", text):
        y = int(m[3]); y = y + 2000 if y < 100 else y
        cands.append((y, int(m[2]), int(m[1])))
    for m in re.finditer(r"(?<!\d)(\d{1,2})[\s\-]+([A-Za-z]{3,9})[\s,.\-]+(\d{2,4})(?!\d)", text):
        mon = MONTHS.get(m[2].lower())
        if mon:
            y = int(m[3]); y = y + 2000 if y < 100 else y
            cands.append((y, mon, int(m[1])))
    for y, mo, d in cands:
        try:
            return date(y, mo, d).isoformat()
        except ValueError:
            continue
    return None


def group_rows(lines):
    """Kelompokkan hasil OCR menjadi baris visual (urut atas-bawah, kiri-kanan)."""
    items = []
    for ln in lines:
        box = ln.get("box")
        if box:
            ys = [p[1] for p in box]; xs = [p[0] for p in box]
            items.append({"t": ln["text"], "s": ln.get("score", 1.0), "y": mean(ys), "x": min(xs), "h": max(ys) - min(ys)})
        else:
            items.append({"t": ln["text"], "s": ln.get("score", 1.0), "y": float(len(items)), "x": 0.0, "h": 0.5})
    if not items:
        return []
    items.sort(key=lambda i: (i["y"], i["x"]))
    tol = 0.6 * (median(i["h"] for i in items) or 1.0)
    rows, cur = [], [items[0]]
    for it in items[1:]:
        if abs(it["y"] - mean(c["y"] for c in cur)) <= tol:
            cur.append(it)
        else:
            rows.append(cur); cur = [it]
    rows.append(cur)
    out = []
    for r in rows:
        r.sort(key=lambda i: i["x"])
        out.append({"text": " ".join(i["t"].strip() for i in r).strip(), "conf": float(mean(i["s"] for i in r))})
    return out


def _last_amount(text):
    ms = list(AMOUNT_RE.finditer(text))
    return (parse_amount(ms[-1].group()), ms) if ms else (None, [])


def _find_total(rows):
    strong = [i for i, r in enumerate(rows) if TOTAL_STRONG.search(r["text"]) and not TOTAL_EXCL.search(r["text"])]
    weak = [i for i, r in enumerate(rows) if TOTAL_ANY.search(r["text"]) and not TOTAL_EXCL.search(r["text"])]
    for idxs in (strong, weak):
        for i in reversed(idxs):
            amt, _ = _last_amount(rows[i]["text"])
            conf = rows[i]["conf"]
            if amt is None and i + 1 < len(rows):          # nilai di baris berikutnya
                amt, _ = _last_amount(rows[i + 1]["text"]); conf = min(conf, rows[i + 1]["conf"])
            if amt is not None:
                return amt, conf, i
    best = None                                              # fallback: angka terbesar di separuh bawah
    for i in range(len(rows) // 2, len(rows)):
        a, _ = _last_amount(rows[i]["text"])
        if a is not None and (best is None or a > best[0]):
            best = (a, rows[i]["conf"] * 0.6, i)             # confidence sengaja diturunkan
    return best if best else (None, 0.0, None)


def _find_store(rows):
    for r in rows[:6]:
        t = r["text"]
        letters = sum(c.isalpha() for c in t)
        compact = len(t.replace(" ", "")) or 1
        if letters >= 3 and letters / compact > 0.6 and not NON_STORE.search(t) and not parse_date(t):
            return re.sub(r"\s+", " ", t).strip(), r["conf"]
    return "", 0.0


def _items(rows, end):
    out = []
    for r in rows[:end]:
        t = r["text"]
        if NON_ITEM.search(t) or NON_STORE.search(t) or parse_date(t):
            continue
        amt, ms = _last_amount(t)
        if amt is None or ms[-1].end() < len(t.rstrip()) - 1:
            continue
        head = t[:ms[-1].start()]
        qty = 1.0
        q = QTY_RE.search(head)
        if q:
            qty = parse_amount(q.group(1)) or 1.0
            head = head[:q.start()] + head[q.end():]
        if len(ms) > 1:                                      # harga satuan di depan total baris
            head = re.sub(r"[\s\d.,@xXrRpP]+$", "", head)
        name = re.sub(r"\s+", " ", head).strip(" .:-")
        if sum(c.isalpha() for c in name) >= 2:
            out.append({"name": name, "qty": qty, "price": amt, "confidence": r["conf"]})
    return out


def parse_receipt(lines, threshold=0.85):
    rows = group_rows(lines)
    store, store_c = _find_store(rows)
    d, d_c = None, 0.0
    for r in rows:
        d = parse_date(r["text"])
        if d:
            d_c = r["conf"]; break
    total, total_c, total_i = _find_total(rows)
    first_total = next((i for i, r in enumerate(rows) if TOTAL_ANY.search(r["text"])), None)
    end = first_total if first_total is not None else len(rows)
    items = _items(rows, end)
    fields = {
        "store": {"value": store, "confidence": store_c},
        "date": {"value": d or "", "confidence": d_c},
        "total": {"value": total, "confidence": total_c},
        "items": items,
    }
    low = [k for k in ("store", "date", "total") if not fields[k]["value"] or fields[k]["confidence"] < threshold]
    return {"fields": fields, "low_confidence": low, "threshold": threshold, "rows": [r["text"] for r in rows]}
