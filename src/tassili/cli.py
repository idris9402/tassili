"""Command-line interface: ``tassili create | validate | extract``."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import __version__
from .cii import build_xml, read_summary
from .model import Invoice
from .pdf import extract_xml, make_facturx
from .validate import validate


def _load(path: str) -> Invoice:
    return Invoice.from_dict(json.loads(Path(path).read_text(encoding="utf-8")))


def _report(issues) -> int:
    errors = [i for i in issues if i.level == "error"]
    for issue in issues:
        print(issue, file=sys.stderr)
    return 1 if errors else 0


def cmd_create(args) -> int:
    inv = _load(args.invoice)
    issues = validate(inv)
    if _report(issues) and not args.force:
        print("Invoice not created: fix the errors above (or use --force).", file=sys.stderr)
        return 1
    xml = build_xml(inv)
    out = Path(args.output or f"{inv.number}.pdf")
    if out.suffix.lower() == ".xml":
        out.write_bytes(xml)
    else:
        out.write_bytes(make_facturx(inv, xml))
    print(f"OK  {out}  ({inv.grand_total} {inv.currency} TTC)")
    return 0


def cmd_validate(args) -> int:
    issues = validate(_load(args.invoice))
    code = _report(issues)
    if code == 0:
        print("OK  no blocking errors")
    return code


def cmd_extract(args) -> int:
    xml = extract_xml(Path(args.pdf).read_bytes())
    if xml is None:
        print("No Factur-X XML found in this PDF.", file=sys.stderr)
        return 1
    if args.output:
        Path(args.output).write_bytes(xml)
        print(f"OK  {args.output}")
    else:
        print(json.dumps(read_summary(xml), indent=2, ensure_ascii=False))
    return 0


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="tassili", description="Factur-X / EN 16931 e-invoicing toolkit")
    p.add_argument("--version", action="version", version=f"tassili {__version__}")
    sub = p.add_subparsers(dest="command", required=True)

    c = sub.add_parser("create", help="create a Factur-X PDF (or .xml) from a JSON invoice")
    c.add_argument("invoice", help="path to invoice JSON")
    c.add_argument("-o", "--output", help="output file (.pdf or .xml); default <number>.pdf")
    c.add_argument("--force", action="store_true", help="create even if validation fails")
    c.set_defaults(func=cmd_create)

    v = sub.add_parser("validate", help="check a JSON invoice against EN 16931 business rules")
    v.add_argument("invoice")
    v.set_defaults(func=cmd_validate)

    e = sub.add_parser("extract", help="read the embedded XML from a Factur-X PDF")
    e.add_argument("pdf")
    e.add_argument("-o", "--output", help="write the XML to this file instead of printing a summary")
    e.set_defaults(func=cmd_extract)

    args = p.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
