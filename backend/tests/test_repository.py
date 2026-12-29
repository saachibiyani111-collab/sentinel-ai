"""Housekeeping that is easy to break without noticing."""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SOURCE = [
    path
    for folder in ("backend", "ML", "frontend/app")
    for path in (ROOT / folder).rglob("*")
    if path.suffix in {".py", ".ts", ".tsx", ".js", ".mjs"} and "node_modules" not in path.parts and "venv" not in path.parts
]


def test_no_key_is_written_into_the_code():
    # A key belongs in backend/.env, which is not committed.
    # A key looks like a long run of letters and digits in quotes. Names such as
    # "modeled_cpcb_method_aqi_context" have underscores and are not matched.
    quoted_long_string = re.compile(r"""["']([A-Za-z0-9]{28,})["']""")

    def looks_like_a_key(line):
        return any(
            re.search(r"[0-9]", text) and re.search(r"[A-Za-z]", text)
            for text in quoted_long_string.findall(line)
        )

    found = [
        f"{path.relative_to(ROOT)}:{number}"
        for path in SOURCE
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1)
        if looks_like_a_key(line)
    ]
    assert found == []
    assert len(SOURCE) > 15                               # the search really looked at the code


def test_the_example_settings_hold_names_only():
    for line in (ROOT / "backend" / ".env.example").read_text(encoding="utf-8").splitlines():
        if line and not line.startswith("#"):
            name, _, value = line.partition("=")
            assert value == "", f"{name} has a value in .env.example"


def test_requirements_are_plain_text_and_list_what_the_backend_imports():
    text = (ROOT / "backend" / "requirements.txt").read_bytes().decode("utf-8")   # fails on UTF-16
    for package in ("fastapi", "uvicorn", "pydantic", "requests", "python-dotenv"):
        assert f"{package}==" in text
