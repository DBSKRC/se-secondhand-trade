import json
import os
import pathlib
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
OUT = ROOT / "lab4/analyze"


def run(name, command, cwd=ROOT, env=None):
    result = subprocess.run([sys.executable, *command], cwd=cwd, env=env,
                            capture_output=True, text=True, encoding="utf-8",
                            errors="replace", check=False)
    path = ROOT / "lab4" / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(result.stdout, encoding="utf-8")
    path.with_suffix(path.suffix + ".stderr.txt").write_text(
        result.stderr, encoding="utf-8")
    print(name, "exit", result.returncode)
    return result.returncode


def main():
    summary = {}
    for stage in ("baseline", "seeded"):
        package = OUT / stage / "campus"
        for tool, options in (
            ("pylint", ["--rcfile", str(ROOT / "lab3/code/pyproject.toml"),
                        "--output-format=json"]),
            ("bandit", ["-r", "-f", "json"]),
        ):
            name = f"analyze/{tool.capitalize()}/{stage}.json"
            summary[name] = run(name, ["-m", tool, *options, str(package)])
        env = os.environ.copy()
        env["PYTHONPATH"] = str(package.parent)
        name = f"test/results/{stage}-unit.txt"
        summary[name] = run(name, ["-m", "pytest", "-q", "--tb=short",
                                   "--import-mode=importlib",
                                   "lab3/code/tests/test_lab4_unit.py"], env=env)
    path = ROOT / "lab4/test/results/before-exit-codes.json"
    path.write_text(json.dumps(summary, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
