import argparse
import contextlib
import http.client
import json
import pathlib
import sys
import tempfile
import threading


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", required=True)
    parser.add_argument("--input", required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    sys.path.insert(0, str(pathlib.Path(args.source).resolve()))
    from campus import mobile, mobile_api, storage

    payload = pathlib.Path(args.input).read_bytes()
    with tempfile.TemporaryDirectory() as directory:
        database = storage.Database(pathlib.Path(directory) / "replay.db")
        database.initialize()
        with mobile.LocalServer(("127.0.0.1", 0), mobile_api.Api(database)) as server:
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            result = {"bytes": len(payload)}
            try:
                with contextlib.closing(http.client.HTTPConnection(
                        "127.0.0.1", server.server_port, timeout=5)) as connection:
                    connection.request("POST", "/api/register", payload, {
                        "Content-Type": "application/json",
                        "Origin": f"http://127.0.0.1:{server.server_port}",
                    })
                    try:
                        response = connection.getresponse()
                        result["status"] = response.status
                        result["body"] = json.loads(response.read())
                    except http.client.RemoteDisconnected as error:
                        result["exception"] = type(error).__name__
                with contextlib.closing(http.client.HTTPConnection(
                        "127.0.0.1", server.server_port, timeout=5)) as connection:
                    connection.request("GET", "/api/session")
                    response = connection.getresponse()
                    result["next_request_status"] = response.status
                    response.read()
            finally:
                server.shutdown()
                thread.join()
    pathlib.Path(args.output).write_text(json.dumps(result, indent=2,
                                                    ensure_ascii=False),
                                        encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
