import io
import json
from types import SimpleNamespace

from hypothesis import given, seed, settings, strategies as st

from campus.mobile import Handler


def parse(payload):
    request = SimpleNamespace(headers={"Content-Length": str(len(payload))},
                              rfile=io.BytesIO(payload))
    try:
        value = Handler._body(request)
    except (ValueError, UnicodeError):
        return
    assert isinstance(value, dict)


@seed(20261215)
@settings(max_examples=500, deadline=None, database=None)
@given(st.integers(0, 4096))
def test_json_depth_fuzz(depth):
    parse(b'{"x":' + b'[' * depth + b'0' + b']' * depth + b'}')


@seed(20261215)
@settings(max_examples=300, deadline=None, database=None)
@given(st.binary(max_size=2048))
def test_json_byte_fuzz(payload):
    parse(payload)


@seed(20261215)
@settings(max_examples=200, deadline=None, database=None)
@given(st.dictionaries(st.text(max_size=40), st.one_of(
    st.none(), st.booleans(), st.integers(), st.text(max_size=100)),
    max_size=15))
def test_json_object_fuzz(value):
    payload = json.dumps(value).encode()
    request = SimpleNamespace(headers={"Content-Length": str(len(payload))},
                              rfile=io.BytesIO(payload))
    assert Handler._body(request) == value
