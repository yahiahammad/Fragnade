"""Self-check against a saved Parfumo page (Dior Sauvage Eau de Parfum). Usage: python test_parfumo_parse.py"""
from pathlib import Path

from parfumo_parse import parse

html = (Path(__file__).parent / "fixtures" / "parfumo-sauvage-edp.html").read_text(encoding="utf-8")
assert parse(html) == {
    "scent": {"score": 7.7, "ratings": 3466},
    "longevity": {"score": 8.0, "ratings": 3261},
    "sillage": {"score": 7.8, "ratings": 3255},
    "bottle": {"score": 7.8, "ratings": 3258},
    "value for money": {"score": 7.4, "ratings": 2668},
}, parse(html)
assert parse("<html><body>no ratings here</body></html>") == {}
print("ok")
