"""Rules for the dashboard, which is TypeScript in apps/web/src/lab. Its pages are tested in apps/web/tests."""
import re
from pathlib import Path

CNR = Path(__file__).resolve().parents[4]
PAGES = {p.name: p.read_text() for p in (CNR / "apps/web/src/lab").iterdir()}


def test_it_is_typescript_only():
    assert PAGES and all(name.endswith((".ts", ".tsx")) for name in PAGES)


def test_it_names_no_server_secret():
    for name, text in PAGES.items():
        for secret in ("consumer_key", "groq_api_key", "llm_use_surveillance_key", "chakudya_api_url", "gsk_", "cnr_admin_"):
            assert secret not in text.lower(), (name, secret)


def test_it_keeps_nothing_but_the_access_key_and_only_for_the_tab():
    for name, text in PAGES.items():
        assert not re.search(r"lasting|localStorage|sessionStorage|indexedDB|dangerouslySetInnerHTML|innerHTML", text), name
        assert name == "main.tsx" or "thisTab" not in text, name
    assert set(re.findall(r"thisTab\.set\((\w+)", PAGES["main.tsx"])) == {"KEY"}


def test_the_example_settings_hold_no_secret():
    for name in (".env.example", "lab.env.example"):
        for line in (CNR / name).read_text().splitlines():
            if re.match(r"#? ?[A-Z0-9_]*(KEY|SECRET|PASSWORD|TOKEN|PASSPHRASE)=", line):
                assert line.split("=", 1)[1] in ("", "CHANGE_ME"), line
