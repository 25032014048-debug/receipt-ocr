"""Metrik evaluasi: CER, WER, exact match, F1 token/item, persentil latensi."""
import re
import unicodedata


def _lev(a, b):
    if len(a) < len(b):
        a, b = b, a
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


def norm_text(s):
    s = unicodedata.normalize("NFKC", s or "").lower()
    return re.sub(r"\s+", " ", s).strip()


def cer(ref, hyp):
    ref, hyp = norm_text(ref), norm_text(hyp)
    return _lev(ref, hyp) / max(len(ref), 1)


def wer(ref, hyp):
    r, h = norm_text(ref).split(), norm_text(hyp).split()
    return _lev(r, h) / max(len(r), 1)


def token_f1(ref, hyp):
    r, h = norm_text(ref).split(), norm_text(hyp).split()
    if not r and not h:
        return 1.0
    if not r or not h:
        return 0.0
    rc = {}
    for t in r:
        rc[t] = rc.get(t, 0) + 1
    common = 0
    for t in h:
        if rc.get(t, 0) > 0:
            rc[t] -= 1; common += 1
    if common == 0:
        return 0.0
    p, rec = common / len(h), common / len(r)
    return 2 * p * rec / (p + rec)


def exact_text(ref, hyp):
    return norm_text(ref) == norm_text(hyp)


def exact_amount(ref, hyp, tol=0.01):
    return ref is not None and hyp is not None and abs(float(ref) - float(hyp)) <= tol


def items_f1(ref_items, hyp_items):
    """F1 himpunan item: item cocok bila nama ternormalisasi sama DAN harga sama."""
    key = lambda i: (norm_text(i.get("name", "")), round(float(i.get("price", 0)), 2))
    r, h = [key(i) for i in ref_items], [key(i) for i in hyp_items]
    if not r and not h:
        return 1.0
    pool, tp = list(r), 0
    for k in h:
        if k in pool:
            pool.remove(k); tp += 1
    if tp == 0:
        return 0.0
    p, rec = tp / len(h), tp / len(r)
    return 2 * p * rec / (p + rec)


def percentile(values, q):
    if not values:
        return float("nan")
    v = sorted(values)
    k = (len(v) - 1) * q / 100
    lo, hi = int(k), min(int(k) + 1, len(v) - 1)
    return v[lo] + (v[hi] - v[lo]) * (k - lo)
