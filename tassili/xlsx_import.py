"""Optional Excel importer compatible with the CSV batch format."""
from __future__ import annotations

from collections import OrderedDict
from typing import List

from .model import Invoice


def load_xlsx(path: str, seller_json: str) -> List[Invoice]:
    try:
        import json
        from openpyxl import load_workbook
    except ImportError as exc:
        raise RuntimeError("Excel import requires: pip install 'tassili[excel]'") from exc

    with open(seller_json, encoding="utf-8") as fh:
        seller = json.load(fh)

    wb = load_workbook(path, read_only=True, data_only=True)
    ws = wb.active
    rows = ws.iter_rows(values_only=True)
    try:
        headers = [str(x).strip() if x is not None else "" for x in next(rows)]
    except StopIteration:
        return []

    groups: "OrderedDict[str, dict]" = OrderedDict()
    for values in rows:
        row = dict(zip(headers, values))
        n = str(row.get("number") or "").strip()
        if not n:
            continue
        if n not in groups:
            groups[n] = {
                "number": n,
                "issue_date": row.get("issue_date"),
                "due_date": row.get("due_date") or None,
                "seller": seller.get("seller", seller),
                "payment_iban": seller.get("payment_iban"),
                "buyer": {
                    "name": row.get("buyer_name") or "",
                    "siren": row.get("buyer_siren") or None,
                    "vat_id": row.get("buyer_vat") or None,
                    "address": row.get("buyer_address") or "",
                    "postcode": row.get("buyer_postcode") or "",
                    "city": row.get("buyer_city") or "",
                    "country": row.get("buyer_country") or "FR",
                    "email": row.get("buyer_email") or None,
                },
                "lines": [],
            }
        groups[n]["lines"].append({
            "description": str(row.get("description") or ""),
            "quantity": row.get("quantity") or 1,
            "unit_price": row.get("unit_price") or 0,
            "vat_rate": row.get("vat_rate") if row.get("vat_rate") is not None else 20,
        })

    return [Invoice.from_dict(d) for d in groups.values()]
