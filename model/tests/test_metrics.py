import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from metrics import cer, wer, token_f1, items_f1, exact_amount, percentile


def test_cer_wer():
    assert cer("abcd", "abcd") == 0
    assert cer("abcd", "abxd") == 0.25
    assert wer("a b c d", "a b x d") == 0.25
    assert cer("", "") == 0


def test_f1():
    assert token_f1("warung bu siti", "warung bu siti") == 1
    assert 0 < token_f1("warung bu siti", "warung siti") < 1
    assert items_f1([{"name": "ES TEH", "price": 5000}], [{"name": "es teh", "price": 5000}]) == 1
    assert items_f1([{"name": "ES TEH", "price": 5000}], [{"name": "es teh", "price": 6000}]) == 0


def test_misc():
    assert exact_amount(9.0, 9.0) and not exact_amount(9.0, None)
    assert percentile([1, 2, 3, 4, 5], 50) == 3
