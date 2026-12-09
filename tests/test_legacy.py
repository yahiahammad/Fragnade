"""Run the original script-style extractor checks under pytest."""
import runpy
from pathlib import Path

import pytest

ROOT = Path(__file__).parent.parent


@pytest.mark.parametrize("script", ["test_fragrantica_parse.py", "test_parfumo_parse.py", "test_emarati_parse.py"])
def test_legacy_script(script, monkeypatch):
    monkeypatch.chdir(ROOT)
    runpy.run_path(str(ROOT / script), run_name="__main__")
