"""Embed the licensed, self-hosted font in the published Persian HTML."""
import base64
from pathlib import Path
import sys

site = Path(sys.argv[1])
page = site / "fa/index.html"
font = (site / "assets/fonts/Vazirmatn-Variable.woff2").read_bytes()
if font[:4] != b"wOF2" or int.from_bytes(font[8:12], "big") != len(font):
    raise SystemExit("Invalid Vazirmatn WOFF2 file")
source = 'url("../assets/fonts/Vazirmatn-Variable.woff2") format("woff2")'
text = page.read_text(encoding="utf-8")
if text.count(source) != 1:
    raise SystemExit("Missing or duplicated Persian font declaration")
encoded = base64.b64encode(font).decode("ascii")
embedded = 'url("data:font/woff2;base64,' + encoded + '") format("woff2"), ' + source
text = text.replace(source, embedded, 1)
page.write_text(text, encoding="utf-8")
print(f"Embedded {len(font):,} bytes of real Vazirmatn in Persian HTML.")
