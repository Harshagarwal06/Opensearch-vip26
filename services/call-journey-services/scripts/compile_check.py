from pathlib import Path
import py_compile

ROOT = Path(__file__).resolve().parents[1]
errors = []
for f in ROOT.rglob("*.py"):
    if ".venv" in f.parts:
        continue
    try:
        py_compile.compile(str(f), doraise=True)
    except Exception as exc:
        errors.append((str(f), str(exc)))
if errors:
    for item in errors:
        print("COMPILE_ERROR", item)
    raise SystemExit(1)
print("compile_check=OK")
