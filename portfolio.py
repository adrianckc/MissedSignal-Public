"""Assemble or check the portable synthetic interview kit without walking a workspace."""

import argparse
from hashlib import sha256
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from engine import RELEASE
from interview import interview_html
from readiness import BRIEFS, is_pdf
from showcase import demo_html

ROOT = Path(__file__).resolve().parent
KIT = ROOT / "samples" / "portfolio" / f"MissedSignal-v{RELEASE}-interview.zip"
README = """MissedSignal  /  Interview demo  /  面試示範
Adrian Choy (@adrianckc) · PolyForm Noncommercial 1.0.0 · LICENSE + NOTICE

Extract the entire ZIP, then open index.html in a modern browser. No service, credentials,
model or internet connection is needed. The PDF and HTML speaking notes are in briefs/.
Choose 01, 02, then 03. Compare +120s and +121s at 10 min. Recorded alerts remain zero.
The controls select precomputed replays of one synthetic sign-in. This kit cannot import
a case, reach a SIEM, deploy a rule or verify alert delivery.

先解壓整個 ZIP，再用瀏覽器開啟 index.html。毋須安裝服務、輸入憑證、連接模型或上網。
按「繁體中文」切換語言。briefs/ 內有中英文 PDF 同 HTML 講稿。
依次選擇 01、02、03。用十分鐘時段比較 +120 秒同 +121 秒，實際告警紀錄維持零。
所有結果都由合成案例預先重播。呢個示範唔會匯入個案、連接 SIEM、部署規則或核實送達。

To verify the extracted files on Linux, run sha256sum -c SHA256SUMS in this folder.
Checksums detect file changes. Verify the original ZIP against a trusted copy separately.
"""


def assets():
    """Only these named files can enter the archive. Normalize text on Windows and Linux."""
    contents = {"index.html": demo_html().encode(), "README.txt": README.encode()}
    for name in ("static/demo.js", "static/demo.css"):
        contents[name] = (ROOT / name).read_text(encoding="utf8").encode()
    notices = (ROOT / "THIRD_PARTY_NOTICES.md").read_text(encoding="utf8")
    contents["NOTICES.txt"] = notices[notices.index("## react\n") :].encode()
    for filename in ("LICENSE", "NOTICE"):
        contents[filename] = (ROOT / filename).read_text(encoding="utf8").encode()
    for lang, path in BRIEFS.items():
        pdf = (ROOT / path).read_bytes()
        if not is_pdf(pdf):
            raise ValueError("Missing or invalid interview PDF")
        contents[f"briefs/{lang}.html"] = interview_html(lang).encode()
        contents[f"briefs/{lang}.pdf"] = pdf
    contents["SHA256SUMS"] = "".join(
        f"{sha256(value).hexdigest()}  {name}\n" for name, value in sorted(contents.items())
    ).encode()
    return contents


def build(path=KIT):
    contents = assets()
    with ZipFile(path, "w") as archive:
        for name, data in sorted(contents.items()):
            entry = ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
            entry.create_system = 3
            entry.external_attr = 0o100644 << 16
            archive.writestr(entry, data, compress_type=ZIP_DEFLATED, compresslevel=9)


def verify(path=KIT):
    expected = assets()
    with ZipFile(path) as archive:
        if sorted(archive.namelist()) != sorted(expected):
            raise ValueError("Kit contains missing, duplicate or unexpected entries")
        for entry in archive.infolist():
            target = expected[entry.filename]
            if (
                entry.external_attr >> 16 != 0o100644
                or entry.file_size != len(target)
                or archive.read(entry) != target
            ):
                raise ValueError(f"Unexpected content in {entry.filename}")
    return sha256(path.read_bytes()).hexdigest()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["build", "check"])
    args = parser.parse_args()
    if args.action == "build":
        build()
    print(verify(), KIT.name)
