import difflib
import pathlib
import subprocess

ROOT = pathlib.Path(__file__).resolve().parents[2]
BASE = "31ffd94ea56ce4b287e205d12049f89f49d18b17"
OUT = ROOT / "lab4" / "analyze"


def main():
    for folder in ("baseline", "seeded"):
        target = OUT / folder / "campus"
        target.mkdir(parents=True, exist_ok=True)
        for source in (ROOT / "lab3/code/campus").glob("*"):
            if source.suffix not in {".py", ".sql"}:
                continue
            name = f"lab3/code/campus/{source.name}"
            data = subprocess.check_output(["git", "show", f"{BASE}:{name}"],
                                           cwd=ROOT)
            (target / source.name).write_bytes(data)
    target = OUT / "seeded/campus"
    path = target / "domain.py"
    text = path.read_text(encoding="utf-8")
    start = text.index('    if not re.fullmatch', text.index('def price_cents'))
    end = text.index('\n\n\ndef account_name', start)
    text = text[:start] + '    return int(eval(value) * 100)\n' + text[end:]
    path.write_text(text, encoding="utf-8")
    path = target / "auth.py"
    text = path.read_text(encoding="utf-8")
    start = text.index('    return hashlib.pbkdf2_hmac(')
    end = text.index('\n\n\ndef _hash_token', start)
    text = text[:start] + '    return hashlib.md5(password.encode("utf-8")).hexdigest()\n' + text[end:]
    path.write_text(text, encoding="utf-8")
    path = target / "mobile_api.py"
    text = path.read_text(encoding="utf-8")
    start = text.index('def _integer(')
    text = text[:start] + text[start:].replace('data.get(key, default)',
                                             'data.get(field, default)', 1)
    path.write_text(text, encoding="utf-8")
    patches = OUT / "patches"
    patches.mkdir(exist_ok=True)
    for name in ("domain.py", "auth.py", "mobile_api.py"):
        before = (target / name).read_text(encoding="utf-8").splitlines(True)
        after = (ROOT / "lab3/code/campus" / name).read_text(encoding="utf-8").splitlines(True)
        patch = difflib.unified_diff(before, after, f"seeded/{name}", f"fixed/{name}")
        (patches / f"{name}.diff").write_text("".join(patch), encoding="utf-8")


if __name__ == "__main__":
    main()
