import argparse
import io
import json
import pathlib
import random
import sys
from types import SimpleNamespace

from hypothesis import find, settings, strategies as st
from hypothesis.errors import NoSuchExample


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    sys.path.insert(0, str(pathlib.Path(args.source).resolve()))
    from campus.mobile import Handler

    output = pathlib.Path(args.output)
    output.mkdir(parents=True, exist_ok=True)
    calls = 0

    def crashes(depth):
        nonlocal calls
        calls += 1
        payload = b'{"x":' + b'[' * depth + b'0' + b']' * depth + b'}'
        request = SimpleNamespace(
            headers={"Content-Length": str(len(payload))},
            rfile=io.BytesIO(payload),
        )
        try:
            Handler._body(request)
        except RecursionError:
            return True
        except (ValueError, UnicodeError):
            return False
        return False

    config = settings(max_examples=500, deadline=None, database=None)
    try:
        depth = find(st.integers(0, 4096), crashes, settings=config,
                     random=random.Random(20261215))
    except NoSuchExample:
        result = {"crash_found": False, "calls": calls}
    else:
        payload = b'{"x":' + b'[' * depth + b'0' + b']' * depth + b'}'
        (output / "deep-json.bin").write_bytes(payload)
        result = {"crash_found": True, "calls": calls, "depth": depth,
                  "bytes": len(payload), "exception": "RecursionError"}
    result.update({"seed": 20261215, "range": [0, 4096],
                   "max_examples": 500, "recursion_limit": sys.getrecursionlimit()})
    (output / "result.json").write_text(json.dumps(result, indent=2),
                                         encoding="utf-8")
    print(json.dumps(result))


if __name__ == "__main__":
    main()
