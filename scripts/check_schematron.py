"""Run the official EN 16931 CII Schematron (compiled XSLT) on XML files.

usage: python scripts/check_schematron.py <validation.xslt> <file.xml>...
Exits 1 if any file has a failed assertion (fatal/error flag).
Requires: pip install saxonche
"""
import sys
from xml.etree import ElementTree as ET

from saxonche import PySaxonProcessor

SVRL = "{http://purl.oclc.org/dsdl/svrl}"


def main(xslt: str, files: list[str]) -> int:
    bad = 0
    with PySaxonProcessor(license=False) as proc:
        exe = proc.new_xslt30_processor().compile_stylesheet(stylesheet_file=xslt)
        for f in files:
            out = exe.transform_to_string(source_file=f)
            root = ET.fromstring(out)
            fails = [
                el for el in root.iter(f"{SVRL}failed-assert")
                if el.get("flag", "fatal") in ("fatal", "error")
            ]
            if fails:
                bad += 1
                print(f"FAIL {f}")
                for el in fails:
                    text = (el.findtext(f"{SVRL}text") or "").strip()
                    print(f"  [{el.get('id')}] {text}")
            else:
                print(f"OK   {f}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1], sys.argv[2:]))
