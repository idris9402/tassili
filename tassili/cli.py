"""tassili check | convert | batch | batch-xlsx | extract | validate."""
import argparse
import json
import os
import re
import sys

from .model import Invoice
from .validate import validate
from .validation import validate_file
from .cii import to_cii
from .csv_import import load_csv


def _report(inv, res):
    status = "\033[32mOK\033[0m" if res["ok"] else "\033[31mERREUR\033[0m"
    print(f"Facture {inv.number}: {status}  HT {inv.total_net} · TVA {inv.total_vat} · TTC {inv.total_gross} {inv.currency}"
          + (f" · net à payer {inv.amount_due}" if inv.prepaid_amount else ""))
    for e in res["errors"]:
        print("  ✗", e)
    for w in res["warnings"]:
        print("  ⚠", w)


def safe_filename(number: str) -> str:
    """Turn an invoice number into a file name that cannot leave the output folder."""
    name = re.sub(r"[^\w.\-]", "_", number.strip(), flags=re.UNICODE).lstrip(".")
    return name or "facture"


def _write(inv, outdir, pdf=False, fmt="cii"):
    os.makedirs(outdir, exist_ok=True)
    base = safe_filename(inv.number)
    cii = to_cii(inv)
    if fmt == "ubl":
        from .ubl import to_ubl
        try:
            xml = to_ubl(inv)
        except ValueError as exc:
            print(f"  ✗ UBL impossible pour {inv.number} : {exc}")
            return False
        path = os.path.join(outdir, f"{base}.ubl.xml")
    else:
        xml = cii
        path = os.path.join(outdir, f"{base}.xml")
    with open(path, "wb") as fh:
        fh.write(xml)
    print("  →", path)
    xml = cii          # a Factur-X PDF always embeds the CII XML
    if pdf:
        try:
            from .pdf import make_facturx
        except ImportError:
            sys.exit("Le PDF Factur-X demande les dépendances optionnelles : pip install 'tassili[pdf]'")
        path = os.path.join(outdir, f"{base}.pdf")
        with open(path, "wb") as fh:
            fh.write(make_facturx(inv, xml))
        print("  →", path)
    return True


def _extract(path):
    try:
        from .pdf import extract_xml
    except ImportError:
        sys.exit("L'extraction demande les dépendances optionnelles : pip install 'tassili[pdf]'")
    with open(path, "rb") as fh:
        xml = extract_xml(fh.read())
    if xml is None:
        print("Aucun XML Factur-X trouvé dans ce PDF.", file=sys.stderr)
        return 1
    sys.stdout.buffer.write(xml)
    return 0


def _validate_xml(args):
    report = validate_file(args.file, xsd=args.xsd, cen_xslt=args.cen_xslt, peppol_xslt=args.peppol_xslt)
    if args.json:
        print(json.dumps({
            "valid": report.valid,
            "complete": report.complete,
            "stages": report.stages,
            "findings": [{"rule_id": f.rule_id, "severity": f.severity, "message": f.message, "location": f.location}
                         for f in report.findings],
        }, ensure_ascii=False, indent=2))
    else:
        print(report.text())
    return 0 if report.valid else 1


def main(argv=None):
    p = argparse.ArgumentParser(prog="tassili", description="Factures électroniques EN 16931 / Factur-X")
    sub = p.add_subparsers(dest="cmd", required=True)

    c = sub.add_parser("check", help="vérifier une facture JSON")
    c.add_argument("file")

    v = sub.add_parser("convert", help="JSON → XML EN 16931 (CII par défaut, UBL avec --format ubl)")
    v.add_argument("file")
    v.add_argument("-o", "--outdir", default="out")
    v.add_argument("--force", action="store_true")
    v.add_argument("--pdf", action="store_true")
    v.add_argument("--format", choices=["cii", "ubl"], default="cii",
        help="syntaxe XML : cii (défaut) ou ubl (le PDF Factur-X embarque toujours du CII)")

    b = sub.add_parser("batch", help="CSV → une facture XML par numéro")
    b.add_argument("file")
    b.add_argument("--seller", required=True)
    b.add_argument("-o", "--outdir", default="out")
    b.add_argument("--pdf", action="store_true")
    b.add_argument("--format", choices=["cii", "ubl"], default="cii",
        help="syntaxe XML : cii (défaut) ou ubl (le PDF Factur-X embarque toujours du CII)")

    bx = sub.add_parser("batch-xlsx", help="Excel → une facture XML par numéro")
    bx.add_argument("file")
    bx.add_argument("--seller", required=True)
    bx.add_argument("-o", "--outdir", default="out")
    bx.add_argument("--pdf", action="store_true")
    bx.add_argument("--format", choices=["cii", "ubl"], default="cii",
        help="syntaxe XML : cii (défaut) ou ubl (le PDF Factur-X embarque toujours du CII)")

    x = sub.add_parser("extract", help="extraire le XML embarqué d'un PDF Factur-X")
    x.add_argument("file")

    z = sub.add_parser("validate", aliases=["validate-xml"], help="valider un UBL ou CII XML avec les artefacts officiels")
    z.add_argument("file")
    z.add_argument("--xsd", help="XSD de la syntaxe du document")
    z.add_argument("--cen-xslt", help="EN 16931 precompiled Schematron XSLT")
    z.add_argument("--peppol-xslt", help="Peppol BIS Schematron XSLT")
    z.add_argument("--json", action="store_true", help="produire un rapport JSON")

    a = p.parse_args(argv)

    if a.cmd == "extract":
        return _extract(a.file)
    if a.cmd in {"validate", "validate-xml"}:
        return _validate_xml(a)

    try:
        if a.cmd == "batch":
            invoices = load_csv(a.file, a.seller)
        elif a.cmd == "batch-xlsx":
            from .xlsx_import import load_xlsx
            invoices = load_xlsx(a.file, a.seller)
        else:
            invoices = [Invoice.from_json(a.file)]
    except OSError as exc:
        sys.exit(f"Impossible de lire le fichier : {exc.filename or a.file}")
    except json.JSONDecodeError as exc:
        sys.exit(f"JSON invalide, ligne {exc.lineno}, colonne {exc.colno} : vérifiez les virgules et les guillemets.")

    failed = 0
    for inv in invoices:
        res = validate(inv)
        _report(inv, res)
        if not res["ok"]:
            failed += 1
        if a.cmd != "check" and (res["ok"] or getattr(a, "force", False)):
            if not _write(inv, a.outdir, pdf=getattr(a, "pdf", False), fmt=getattr(a, "format", "cii")):
                failed += 1
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
