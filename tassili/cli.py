"""tassili check|convert|batch|extract — EN 16931 invoices as CII/Factur-X, UBL 2.1 or Peppol BIS Billing 3.0."""
import argparse
import os
import sys

from .cii import to_cii
from .csv_import import load_csv
from .model import Invoice
from .ubl import to_peppol, to_ubl
from .validate import validate

FORMATS = ("cii", "ubl", "peppol")
_LABELS = {"en": ("Invoice", "Credit note", "ERROR"), "fr": ("Facture", "Avoir", "ERREUR")}


def _report(inv, res, lang):
    doc_i, doc_c, err = _LABELS[lang]
    status = "\033[32mOK\033[0m" if res["ok"] else f"\033[31m{err}\033[0m"
    label = doc_c if inv.is_credit_note else doc_i
    print(f"{label} {inv.number} [{res['profile']}]: {status}  "
          f"net {inv.total_net} · VAT {inv.total_vat} · gross {inv.total_gross} {inv.currency}")
    for e in res["errors"]:
        print("  ✗", e)
    for w in res["warnings"]:
        print("  ⚠", w)


def _pdf_deps_error(what):
    sys.exit(f"{what} needs the optional dependencies: pip install 'tassili[pdf]'")


def _write(inv, outdir, formats, pdf=False):
    os.makedirs(outdir, exist_ok=True)
    cii_xml = None
    for fmt in formats:
        if fmt == "cii":
            data, name = to_cii(inv), f"{inv.number}.xml"
            cii_xml = data
        elif fmt == "ubl":
            data, name = to_ubl(inv), f"{inv.number}.ubl.xml"
        else:
            data, name = to_peppol(inv), f"{inv.number}.peppol.xml"
        path = os.path.join(outdir, name)
        with open(path, "wb") as fh:
            fh.write(data)
        print("  →", path)
    if pdf:
        try:
            from .pdf import make_facturx
        except ImportError:
            _pdf_deps_error("Factur-X PDF output")
        path = os.path.join(outdir, f"{inv.number}.pdf")
        with open(path, "wb") as fh:
            fh.write(make_facturx(inv, cii_xml if cii_xml is not None else to_cii(inv)))
        print("  →", path)


def _extract(path):
    try:
        from .pdf import extract_xml
    except ImportError:
        _pdf_deps_error("Extraction")
    with open(path, "rb") as fh:
        xml = extract_xml(fh.read())
    if xml is None:
        print("No Factur-X XML found in this PDF.", file=sys.stderr)
        return 1
    sys.stdout.buffer.write(xml)
    return 0


def _formats(value):
    fmts = list(FORMATS) if value == "all" else [f.strip() for f in value.split(",") if f.strip()]
    bad = [f for f in fmts if f not in FORMATS]
    if bad or not fmts:
        raise argparse.ArgumentTypeError(f"formats: {', '.join(FORMATS)}, comma-separated, or 'all'")
    return fmts


def main(argv=None):
    p = argparse.ArgumentParser(prog="tassili", description="European e-invoicing core: EN 16931 · CII/Factur-X · UBL 2.1 · Peppol BIS Billing 3.0")
    p.add_argument("--lang", choices=("en", "fr"), default=os.environ.get("TASSILI_LANG", "en"),
                   help="language of messages (default: en, or $TASSILI_LANG)")
    sub = p.add_subparsers(dest="cmd", required=True)

    c = sub.add_parser("check", help="validate an invoice JSON")
    c.add_argument("file")
    c.add_argument("--profile", choices=("en16931", "peppol"), default="en16931")

    def output_args(sp):
        sp.add_argument("-o", "--outdir", default="out")
        sp.add_argument("-f", "--format", type=_formats, default=["cii"], metavar="FMT",
                        help="cii (default), ubl, peppol — comma-separated, or 'all'")
        sp.add_argument("--pdf", action="store_true", help="also write the Factur-X PDF (needs tassili[pdf])")

    v = sub.add_parser("convert", help="invoice JSON → XML")
    v.add_argument("file")
    output_args(v)
    v.add_argument("--force", action="store_true", help="write even if validation fails")
    b = sub.add_parser("batch", help="CSV → one invoice per number")
    b.add_argument("file")
    b.add_argument("--seller", required=True, help="seller profile JSON")
    output_args(b)
    x = sub.add_parser("extract", help="print the XML embedded in a Factur-X PDF")
    x.add_argument("file")
    a = p.parse_args(argv)

    if a.cmd == "extract":
        return _extract(a.file)

    invoices = load_csv(a.file, a.seller) if a.cmd == "batch" else [Invoice.from_json(a.file)]
    failed = 0
    for inv in invoices:
        formats = getattr(a, "format", [])
        profile = getattr(a, "profile", "peppol" if "peppol" in formats else "en16931")
        res = validate(inv, lang=a.lang, profile=profile)
        _report(inv, res, a.lang)
        if not res["ok"]:
            failed += 1
        if a.cmd != "check" and (res["ok"] or getattr(a, "force", False)):
            _write(inv, a.outdir, formats, pdf=a.pdf)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
