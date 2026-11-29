"""Check locale coverage and the passport's source strings."""
import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

from hub.paths import BASE_DIR


def test_locales_complete():
    tool = os.path.join(BASE_DIR, "tools", "check_locales.py")
    res = subprocess.run([sys.executable, "-X", "utf8", tool], cwd=BASE_DIR, capture_output=True, text=True,
                         encoding="utf-8")
    assert res.returncode == 0, res.stdout + res.stderr


@pytest.mark.parametrize("prefix", ["passport.", "tags."])
def test_passport_locale_keys_match(prefix):
    locales = json.loads((Path(BASE_DIR) / "locales.json").read_text(encoding="utf-8"))
    russian = {key for key in locales["ru-RU"] if key.startswith(prefix)}
    english = {key for key in locales["en-US"] if key.startswith(prefix)}
    assert russian
    assert russian == english


@pytest.mark.parametrize("filename", ["templates/print_card.html", "static/passport.js"])
def test_passport_source_has_no_cyrillic_literals(filename):
    source = (Path(BASE_DIR) / filename).read_text(encoding="utf-8")
    assert not re.search(r"[\u0400-\u052f]", source), filename
