"""The repo's text files are UTF-8 with LF line ends, so «€» and «£» reach GitHub and the app as themselves and not as
the mojibake a wrong encoding leaves (UTF-8 bytes read as Windows-1252)."""
import os
import re
import sys
from fnmatch import fnmatch
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PATTERNS = ("*.py", "*.md", "*.toml", "*.txt", "*.json", "*.yml", "*.example", ".gitattributes", ".gitignore")
SKIP = {".git", "runs", "__pycache__", ".pytest_cache", ".venv", "site-packages", "node_modules"}
MOJIBAKE = [c.encode("utf-8").decode("cp1252") for c in "€£é’–"] + [chr(0xFFFD)]


def _text_files():
    """The repo's own text files: never those of a virtual environment made inside the clone, whatever its name
    (`.venv`, `venv`, `env`…: any folder with a `pyvenv.cfg`), whose libraries hold CRLF, e-mails and phones."""
    for top, dirs, files in os.walk(ROOT):
        dirs[:] = [d for d in dirs if d not in SKIP and not (Path(top) / d / "pyvenv.cfg").is_file()]
        for name in files:
            if any(fnmatch(name, pattern) for pattern in PATTERNS):
                yield Path(top) / name


def test_text_files_are_utf8_with_lf_and_no_mojibake():
    files = list(_text_files())
    assert len(files) > 20
    for p in files:
        raw = p.read_bytes()
        text = raw.decode("utf-8")                          # fails on any byte sequence that is not UTF-8
        assert not raw.startswith(b"\xef\xbb\xbf"), f"{p.name} starts with a byte-order mark"
        assert b"\r\n" not in raw, f"{p.name} has CRLF line ends"
        assert not [m for m in MOJIBAKE if m in text], f"{p.name} holds mojibake"


def test_a_virtual_environment_in_the_clone_is_not_read(tmp_path, monkeypatch):
    """README «Run it» makes a virtual environment inside the clone: its libraries are not the repo's text."""
    (tmp_path / "venv" / "Lib").mkdir(parents=True)
    (tmp_path / "venv" / "pyvenv.cfg").write_text("home = x\n", encoding="utf-8")
    (tmp_path / "venv" / "Lib" / "lib.py").write_bytes(b"x = 1\r\n")
    (tmp_path / "app.py").write_text("x = 1\n", encoding="utf-8")
    monkeypatch.setattr(sys.modules[__name__], "ROOT", tmp_path)
    assert [p.name for p in _text_files()] == ["app.py"]


def test_the_currency_signs_survive():
    readme, details = ((ROOT / path).read_text(encoding="utf-8") for path in ("README.md", "docs/DETAILS.md"))
    assert "€85,250" in readme and "£450.7 million" in details and "$2.77 billion" in details
    assert "€85,250" in (ROOT / "app.py").read_text(encoding="utf-8")


def test_invented_addresses_cannot_belong_to_anyone():
    """The repo is public: every e-mail address in it uses a name reserved by RFC 2606, never a real provider."""
    found = {}
    for p in _text_files():
        for m in re.finditer(r"[A-Za-z0-9._%+-]+@([A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+)", p.read_text(encoding="utf-8")):
            host = m.group(1).lower()
            if not (host.endswith((".example", ".test")) or host in ("example.com", "example.org", "example.net")):
                found.setdefault(str(p.relative_to(ROOT)), set()).add(m.group(0))
    assert not found, found


# The Bundesnetzagentur's «Rufnummern für Medienproduktionen» (Drama Numbers): never given to anyone.
# Written with spaces, as on the list, so that no checker reads them as card numbers.
DRAMA_LANDLINE = ("+49 30 23125", "+49 69 90009", "+49 40 66969", "+49 221 4710", "+49 89 99998")   # each + 3 digits
DRAMA_MOBILE = {"+49 152 28817386", "+49 152 28895456", "+49 152 54599371", "+49 172 9925904", "+49 172 9968532",
                "+49 172 9973185", "+49 172 9973186", "+49 172 9980752", "+49 174 9091317", "+49 174 9464308"}
DRAMA_MOBILE_BLOCKS = ("+49 171 39200", "+49 176 040690")                                          # each + 2 digits


def _drama_number(phone: str) -> bool:
    def squash(s: str) -> str:
        return s.replace(" ", "")
    p = squash(phone)
    blocks = [(squash(b), 3) for b in DRAMA_LANDLINE] + [(squash(b), 2) for b in DRAMA_MOBILE_BLOCKS]
    return p in {squash(m) for m in DRAMA_MOBILE} or any(
        p.startswith(b) and len(p) == len(b) + n and p[len(b):].isdigit() for b, n in blocks)


def test_the_story_phones_and_ibans_cannot_reach_anyone():
    """Every phone in the story is a Drama Number; every IBAN has valid check digits around a bank code no bank has."""
    from payee_sentinel.scenario import NO_BANK, iban_is_valid
    from payee_sentinel.story import CREW, VENDORS, VENDORS2, VENDORS2_LOOK_BACK
    vendors = [*VENDORS.values(), *VENDORS2.values(), *VENDORS2_LOOK_BACK.values()]
    phones = [v.phone for v in vendors] + [c["phone"] for c in CREW.values()]
    assert [p for p in phones if not _drama_number(p)] == []
    for iban in [v.iban for v in vendors] + [c["iban"] for c in CREW.values()]:
        a, b, fill = NO_BANK[iban[:2]]
        assert iban_is_valid(iban) and iban[4 + a:4 + b] == fill * (b - a), iban


def test_no_phone_in_the_repo_can_reach_anyone():
    """Every German phone number written in the repo (data, code, tests, docs) is a Drama Number; a number from another
    country appears only where the simulator's random ones are published, numbered instead (round 12)."""
    phone = re.compile(r"\+\d{1,3}(?: \d{2,8}){1,4}(?![\d{])")       # not a block that code completes (`{i:02d}`)
    found = {}
    for p in _text_files():
        if p.name == "test_text.py":                          # the Drama blocks themselves
            continue
        for m in phone.finditer(p.read_text(encoding="utf-8")):
            number = m.group(0).strip()
            if len(re.sub(r"\D", "", number)) >= 9 and not (number.startswith("+49") and _drama_number(number)):
                found.setdefault(str(p.relative_to(ROOT)), set()).add(number)
    assert not found, found

