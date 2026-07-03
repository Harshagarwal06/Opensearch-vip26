from pathlib import Path
import py_compile

root = Path(__file__).resolve().parents[1]
errors = []
for py_file in root.rglob('*.py'):
    try:
        py_compile.compile(str(py_file), doraise=True)
    except Exception as exc:
        errors.append((str(py_file.relative_to(root)), str(exc)))
if errors:
    for path, err in errors:
        print(path, err)
    raise SystemExit(1)
print('compile validation passed')
