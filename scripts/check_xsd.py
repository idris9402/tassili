"""Validate UBL 2.1 Invoice / CreditNote files against the OASIS XSD (order-sensitive!).

usage: python scripts/check_xsd.py <UBL-2.1 dir containing xsd/maindoc> <file.xml>...
Requires: pip install lxml
"""
import os
import sys

from lxml import etree


def main(ubl_dir: str, files: list) -> int:
    main_doc = os.path.join(ubl_dir, "xsd", "maindoc")
    schemas = {}
    bad = 0
    for f in files:
        root = etree.parse(f).getroot()
        kind = etree.QName(root).localname            # Invoice | CreditNote
        if kind not in schemas:
            schemas[kind] = etree.XMLSchema(etree.parse(os.path.join(main_doc, f"UBL-{kind}-2.1.xsd")))
        schema = schemas[kind]
        if schema.validate(etree.parse(f)):
            print(f"OK   {f}")
        else:
            bad += 1
            print(f"FAIL {f}")
            for e in list(schema.error_log)[:10]:
                print(f"  line {e.line}: {e.message}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1], sys.argv[2:]))
