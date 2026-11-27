"""Build the app's translation files.

web/i18n/keys.json      English interface strings (harvested from the running app)
web/i18n/src/<lang>.txt one line per translated string:  <index>|<translation>
web/i18n/<lang>.json    {english: translation}, loaded by the app

Checks: every index exists, no duplicates, every {placeholder} survives.
Missing lines fall back to English in the app.
"""
import json
import re
import sys
from pathlib import Path

I18N = Path(__file__).resolve().parents[1] / "web" / "i18n"


def main():
    keys = json.loads((I18N / "keys.json").read_text())
    ok = True
    for src in sorted((I18N / "src").glob("*.txt")):
        lang = src.stem
        out, seen = {}, set()
        for n, line in enumerate(src.read_text().splitlines(), 1):
            if not line.strip():
                continue
            idx, _, text = line.partition("|")
            i = int(idx)
            if i in seen or not 0 <= i < len(keys):
                print(f"{lang}:{n}: bad or duplicate index {i}")
                ok = False
                continue
            seen.add(i)
            en = keys[i]
            if set(re.findall(r"\{\w+\}", en)) != set(re.findall(r"\{\w+\}", text)):
                print(f"{lang}:{n}: placeholder mismatch in {en!r}")
                ok = False
            if text.strip() and text != en:
                out[en] = text.strip()
        (I18N / f"{lang}.json").write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")))
        print(f"{lang}: {len(seen)}/{len(keys)} lines, {len(out)} differ from English")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
