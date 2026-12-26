"""List every translatable string in the source, and what each catalogue is missing.

Usage: .venv/bin/python scripts/i18n_keys.py             # report; exit 1 if anything is missing
       .venv/bin/python scripts/i18n_keys.py --update    # add missing keys (empty) and drop unused ones
       .venv/bin/python scripts/i18n_keys.py --keys      # print the keys as JSON

A key is the English text passed to tr("...") or marked with N_("..."). Adding a
string is: write tr("New text") in the code, run --update, then fill in the empty
values in sound_workshop/locales/<language>.json. An empty value falls back to English.
"""
import ast
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PACKAGE = ROOT / "sound_workshop"


def keys() -> list[str]:
    found: dict[str, None] = {}
    for path in sorted(PACKAGE.glob("*.py")):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if (isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in ("tr", "N_")
                    and node.args and isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, str)):
                found[node.args[0].value] = None
    return list(found)


if __name__ == "__main__":
    all_keys = keys()
    if "--keys" in sys.argv:
        print(json.dumps(all_keys, ensure_ascii=False, indent=1))
        sys.exit(0)
    status = 0
    for catalogue in sorted((PACKAGE / "locales").glob("*.json")):
        data = json.loads(catalogue.read_text(encoding="utf-8"))
        missing = [k for k in all_keys if not data.get(k)]
        unused = [k for k in data if k not in all_keys]
        if "--update" in sys.argv:
            data = {k: data.get(k, "") for k in all_keys}
            catalogue.write_text(json.dumps(data, ensure_ascii=False, indent=1, sort_keys=True) + "\n",
                                 encoding="utf-8")
            print(f"{catalogue.name}: {len(missing)} to translate, {len(unused)} removed")
            for k in missing:
                print("  translate:", json.dumps(k, ensure_ascii=False))
            continue
        print(f"{catalogue.name}: {len(all_keys) - len(missing)}/{len(all_keys)} translated, {len(unused)} unused")
        for k in missing:
            print("  missing:", json.dumps(k, ensure_ascii=False))
        for k in unused:
            print("  unused: ", json.dumps(k, ensure_ascii=False))
        status |= bool(missing or unused)
    sys.exit(status)
