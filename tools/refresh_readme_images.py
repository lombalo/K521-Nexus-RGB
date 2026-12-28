"""Give README screenshots content-specific URLs so old CDN copies cannot linger."""
from hashlib import sha1
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
IMAGE = re.compile(
    r'(?P<prefix>src="docs/screenshots/)(?:readme/)?'
    r'(?P<name>[a-z][a-z-]*?)(?:-[0-9a-f]{12})?\.png"'
)
GENERATED = re.compile(r"[a-z][a-z-]*-[0-9a-f]{12}\.png")


def refresh(root=ROOT):
    screenshots = root / "docs" / "screenshots"
    gallery = screenshots / "readme"
    copies = {}
    readmes = {}

    def replace(match):
        name = match["name"]
        source = screenshots / (name + ".png")
        raw = source.read_bytes()
        if not raw.startswith(b"\x89PNG\r\n\x1a\n"):
            raise ValueError(f"Invalid PNG: {source}")
        # Match Git's blob object ID for these exact image bytes.
        digest = sha1(f"blob {len(raw)}\0".encode("ascii") + raw).hexdigest()[:12]
        target = gallery / f"{name}-{digest}.png"
        copies[target] = raw
        return match["prefix"] + "readme/" + target.name + '"'

    for name in ("README.md", "README_FA.md"):
        path = root / name
        original = path.read_text(encoding="utf-8")
        updated, count = IMAGE.subn(replace, original)
        if not count:
            raise ValueError(f"No screenshot links in {name}")
        readmes[path] = updated

    gallery.mkdir(parents=True, exist_ok=True)
    for target, raw in copies.items():
        if not target.exists() or target.read_bytes() != raw:
            target.write_bytes(raw)
    for path, updated in readmes.items():
        if path.read_text(encoding="utf-8") != updated:
            path.write_text(updated, encoding="utf-8", newline="\n")
    for old in gallery.glob("*.png"):
        if GENERATED.fullmatch(old.name) and old not in copies:
            old.unlink()
    print(f"README screenshot URLs verified: {len(copies)} images")


if __name__ == "__main__":
    refresh()
