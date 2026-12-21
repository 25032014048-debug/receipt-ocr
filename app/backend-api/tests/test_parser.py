import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from receipt_parser import parse_amount, parse_date, parse_receipt


def L(*rows):  # baris sederhana tanpa box -> urutan input = urutan baris
    return [{"text": t, "score": s} for t, s in rows]


def test_amount():
    assert parse_amount("Rp 12.500") == 12500
    assert parse_amount("1.234.567") == 1234567
    assert parse_amount("9.00") == 9.0
    assert parse_amount("1,234.50") == 1234.5
    assert parse_amount("12,50") == 12.5
    assert parse_amount("abc") is None


def test_date():
    assert parse_date("Tgl 05/03/2024 14:33") == "2024-03-05"
    assert parse_date("2024-03-05") == "2024-03-05"
    assert parse_date("5 Mei 2024") == "2024-05-05"
    assert parse_date("31/02/2024") is None


def test_receipt():
    r = parse_receipt(L(
        ("WARUNG BU SITI", .98), ("Jl. Merdeka No. 5", .95), ("05/03/2024 14:33", .97),
        ("NASI GORENG 2 x 15.000 30.000", .96), ("ES TEH 5.000", .90), ("KOPI HITAM 8.000", .60),
        ("SUBTOTAL 43.000", .95), ("TOTAL 43.000", .99), ("TUNAI 50.000", .9), ("KEMBALI 7.000", .9)))
    f = r["fields"]
    assert f["store"]["value"] == "WARUNG BU SITI"
    assert f["date"]["value"] == "2024-03-05"
    assert f["total"]["value"] == 43000
    assert [(i["name"], i["qty"], i["price"]) for i in f["items"]] == [
        ("NASI GORENG", 2.0, 30000), ("ES TEH", 1.0, 5000), ("KOPI HITAM", 1.0, 8000)]
    assert f["items"][2]["confidence"] < r["threshold"]


def test_empty():
    r = parse_receipt([])
    assert r["fields"]["total"]["value"] is None and "total" in r["low_confidence"]
