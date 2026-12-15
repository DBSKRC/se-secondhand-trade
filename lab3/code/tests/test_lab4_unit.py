import io
import json
from types import SimpleNamespace

import pytest

from campus import auth, domain, mobile, mobile_api, storage


@pytest.mark.parametrize("value,expected", [
    ("0", 0), ("0.00", 0), ("0.01", 1), ("1", 100),
    ("1.1", 110), ("29.50", 2950), (" 2.09 ", 209),
    ("0003.02", 302), ("9999999999.99", 999999999999),
])
def test_valid_prices(value, expected):
    assert domain.price_cents(value) == expected


@pytest.mark.parametrize("value", [
    "", " ", "-1", "+1", "1.001", ".5", "1.", "1e2", "nan",
    "inf", "1/0", "1+1", "10000000000", "１２", "1\n2",
])
def test_invalid_prices(value):
    with pytest.raises(domain.RuleError):
        domain.price_cents(value)


@pytest.mark.parametrize("value,expected", [
    (" ABC_12 ", "abc_12"), ("abc", "abc"), ("a" * 32, "a" * 32),
])
def test_valid_accounts(value, expected):
    assert domain.account_name(value) == expected


@pytest.mark.parametrize("value", ["ab", "a" * 33, "a-b", "用户", "a b"])
def test_invalid_accounts(value):
    with pytest.raises(domain.RuleError):
        domain.account_name(value)


def test_text_and_choice_boundaries():
    assert domain.required("标题", " abc ", 3) == "abc"
    for text in (" ", "abcd"):
        with pytest.raises(domain.RuleError):
            domain.required("标题", text, 3)
    assert domain.choice("分类", "books", domain.CATEGORIES) == "books"
    with pytest.raises(domain.RuleError):
        domain.choice("分类", "invalid", domain.CATEGORIES)


def test_password_uses_independent_salts():
    first = auth._hash_password("test-password", "00" * 16)
    second = auth._hash_password("test-password", "11" * 16)
    assert first != second
    assert len(first) == len(second) == 64


@pytest.mark.parametrize("value", [True, -1, "1", None, 2 ** 63])
def test_integer_rejects_non_identifiers(value):
    with pytest.raises(domain.RuleError):
        mobile_api._integer({"id": value}, "id")


def test_integer_preserves_identifier():
    assert mobile_api._integer({"id": 7}, "id") == 7


def test_sql_table_name_must_be_allowlisted():
    with pytest.raises(ValueError, match="unsupported entity table"):
        storage.fetch(None, "items WHERE 1=1 --", 1, "商品")


@pytest.mark.parametrize("payload", [
    b'{"x":' + b'[' * 4096 + b'0' + b']' * 4096 + b'}',
    b'[]', b'{', b'\xff',
], ids=["deep", "array", "incomplete", "non-utf8"])
def test_body_rejects_invalid_requests(payload):
    request = SimpleNamespace(headers={"Content-Length": str(len(payload))},
                              rfile=io.BytesIO(payload))
    with pytest.raises((ValueError, UnicodeError)):
        mobile.Handler._body(request)


def test_body_accepts_object():
    payload = json.dumps({"title": "教材"}).encode()
    request = SimpleNamespace(headers={"Content-Length": str(len(payload))},
                              rfile=io.BytesIO(payload))
    assert mobile.Handler._body(request) == {"title": "教材"}


@pytest.mark.parametrize("depth,valid", [(0, True), (127, True),
                                       (128, False), (4096, False)])
def test_explicit_depth_boundary(depth, valid):
    text = '{"x":' + '[' * depth + '0' + ']' * depth + '}'
    if valid:
        mobile._check_json_depth(text)
    else:
        with pytest.raises(ValueError, match="nesting"):
            mobile._check_json_depth(text)


@pytest.mark.parametrize("value", ['[' * 500, '\\"[{}]\\' * 100])
def test_brackets_in_strings_do_not_count_as_depth(value):
    payload = json.dumps({"text": value}).encode()
    request = SimpleNamespace(headers={"Content-Length": str(len(payload))},
                              rfile=io.BytesIO(payload))
    assert mobile.Handler._body(request) == {"text": value}
