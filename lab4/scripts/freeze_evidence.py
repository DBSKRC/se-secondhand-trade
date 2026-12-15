import difflib
import json
import pathlib
import shutil
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
LAB = ROOT / "lab4"


def main():
    target = LAB / "analyze/repaired/campus"
    target.mkdir(parents=True, exist_ok=True)
    for path in (ROOT / "lab3/code/campus").iterdir():
        if path.suffix in {".py", ".sql"}:
            shutil.copy2(path, target / path.name)
    source = subprocess.check_output(
        ["git", "show", "f2a6317:lab3/code/tests/test_lab4_unit.py"],
        cwd=ROOT).decode("utf-8")
    start = source.index("def test_sql_table_name_must_be_allowlisted():")
    end = source.index('@pytest.mark.parametrize("payload"', start)
    source = source[:start] + source[end:]
    source = source.replace("mobile_api, storage", "mobile_api")
    (LAB / "test/before_cases.py").write_text(source, encoding="utf-8")
    before = (LAB / "analyze/baseline/campus/mobile.py").read_text(
        encoding="utf-8").splitlines(True)
    after = (target / "mobile.py").read_text(encoding="utf-8").splitlines(True)
    patch = difflib.unified_diff(before, after, "baseline/mobile.py",
                                 "fixed/mobile.py")
    (LAB / "analyze/patches/mobile.py.diff").write_text("".join(patch),
                                                       encoding="utf-8")
    versions = subprocess.check_output([sys.executable, "-m", "pip", "freeze"],
                                       text=True)
    (LAB / "test/results/environment.txt").write_text(
        sys.version + "\n" + versions, encoding="utf-8")
    summary = {"baseline_commit": "31ffd94", "planted_defects": ["D1", "D2", "D3"],
               "natural_defects": ["D4"], "selected_findings": {}}
    for tool in ("Pylint", "Bandit", "LLM"):
        folder = LAB / "analyze" / tool
        true = json.loads((folder / "true_positive.json").read_text(encoding="utf-8"))
        false = json.loads((folder / "false_positive.json").read_text(encoding="utf-8"))
        summary["selected_findings"][tool] = {
            "true_positive": len(true), "false_positive": len(false),
            "false_report_fraction": len(false) / (len(true) + len(false))}
    (LAB / "analyze/evaluation.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
