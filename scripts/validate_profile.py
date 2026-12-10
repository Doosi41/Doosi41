#!/usr/bin/env python3
"""Validate repository-owned SVGs and the two profile README references."""
from pathlib import Path
import re
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
SVG_NS = "{http://www.w3.org/2000/svg}"

def main() -> int:
    errors = []
    for path in sorted((ROOT / "assets").rglob("*.svg")) + sorted((ROOT / "profile-3d-contrib").glob("*.svg")):
        try:
            tree = ET.parse(path)
            root = tree.getroot()
            if root.tag != SVG_NS + "svg":
                errors.append(f"{path.relative_to(ROOT)}: root element is not SVG")
            if any(node.tag.endswith("script") for node in root.iter()):
                errors.append(f"{path.relative_to(ROOT)}: script element is forbidden")
            if "<foreignObject" in path.read_text(encoding="utf-8"):
                errors.append(f"{path.relative_to(ROOT)}: foreignObject is not GitHub README safe")
        except (ET.ParseError, OSError) as exc:
            errors.append(f"{path.relative_to(ROOT)}: {exc}")

    for readme in (ROOT / "README.md", ROOT / "README.ru.md"):
        content = readme.read_text(encoding="utf-8")
        for image in re.findall(r'<img\s+[^>]*src="([^"]+\.svg)"', content):
            if not (ROOT / image).is_file():
                errors.append(f"{readme.name}: missing SVG asset {image}")
        for href in re.findall(r'href="(https://github\.com/Doosi41/[^"#]+)"', content):
            if " " in href:
                errors.append(f"{readme.name}: malformed repository link {href}")

    if errors:
        print("Profile validation failed:\n" + "\n".join(errors))
        return 1
    print("Profile validation passed: SVG XML, safe embedded content, and README SVG paths are valid.")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
