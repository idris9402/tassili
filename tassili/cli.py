"""tassili check FILE.json | tassili convert FILE.json [--format cii|ubl] | tassili batch FILE.csv --seller S.json"""
import argparse
import os
import re
import sys

from .model import Invoice
from .validate import validate
from .cii import to_cii
from .ubl import to_ubl
from .csv_import import load_csv

FORMATS = {
    "cii": (to_cii, ".xml"),
    "ubl": (to_ubl, ".ubl.xml"),
}


def _report(inv, res):
    status = "\033[32mOK\033[0m" if res["ok"] else "\033[31mERREUR\033[0m"
    print(f"Facture {inv.number}: {status}  HT {inv.total_net} · TVA {inv.total_vat} · TTC {inv.total_gross} {inv.currency}")
    for e in res["errors"]:
        print("  ✗", e)
    for w in res["warnings"]:
        print("  ⚠", w)


def safe_filename(number: str) -> str:
    """Turn an invoice number into a file name that cannot leave the output folder."""
    name = re.sub(r"[^\w.\-]", "_", number.strip(), flags=re.UNICODE).lstrip(".")
    return name or "facture"


def _write(inv, outdir, fmt):
    convert, ext = FORMATS[fmt]
    os.makedirs(outdir, exist_ok=True)
    path = os.path.join(outdir, safe_filename(inv.number) + ext)
    with open(path, "wb") as fh:
        fh.write(convert(inv))
    print("  →", path)


def main(argv=None):
    p = argparse.ArgumentParser(prog="tassili", description="Factures électroniques EN 16931 / Factur-X / UBL")
    sub = p.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("check", help="vérifier une facture JSON")
    c.add_argument("file")
    v = sub.add_parser("convert", help="JSON → XML (CII Factur-X ou UBL 2.1, EN 16931)")
    v.add_argument("file")
    v.add_argument("-o", "--outdir", default="out")
    v.add_argument("--format", choices=sorted(FORMATS), default="cii", help="format de sortie (défaut : cii)")
    v.add_argument("--force", action="store_true", help="générer même en cas d'erreur")
    b = sub.add_parser("batch", help="CSV → une facture XML par numéro")
    b.add_argument("file")
    b.add_argument("--seller", required=True, help="profil vendeur JSON")
    b.add_argument("-o", "--outdir", default="out")
    b.add_argument("--format", choices=sorted(FORMATS), default="cii", help="format de sortie (défaut : cii)")
    a = p.parse_args(argv)

    invoices = load_csv(a.file, a.seller) if a.cmd == "batch" else [Invoice.from_json(a.file)]
    failed = 0
    for inv in invoices:
        res = validate(inv)
        _report(inv, res)
        if not res["ok"]:
            failed += 1
        if a.cmd != "check" and (res["ok"] or getattr(a, "force", False)):
            _write(inv, a.outdir, a.format)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
