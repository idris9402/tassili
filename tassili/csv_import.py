"""Bulk import: one CSV row per invoice line, grouped by invoice number.

Columns: number,issue_date,due_date,buyer_name,buyer_siren,buyer_vat,buyer_address,
         buyer_postcode,buyer_city,buyer_email,description,quantity,unit_price,vat_rate
Optional columns: buyer_country, buyer_endpoint_id, buyer_endpoint_scheme, buyer_legal_id,
         buyer_legal_id_scheme, order_reference, buyer_reference, type_code, preceding_invoice, payment_terms
The seller is the same for every invoice and comes from a JSON profile.
"""
import csv
import json
from collections import OrderedDict
from typing import List

from .model import Invoice


def load_csv(csv_path: str, seller_json: str) -> List[Invoice]:
    with open(seller_json, encoding="utf-8") as fh:
        seller = json.load(fh)
    groups: "OrderedDict[str, dict]" = OrderedDict()
    with open(csv_path, encoding="utf-8-sig", newline="") as fh:
        for row in csv.DictReader(fh):
            n = row["number"].strip()
            if n not in groups:
                groups[n] = {
                    "number": n, "issue_date": row["issue_date"], "due_date": row.get("due_date") or None,
                    "seller": seller.get("seller", seller),
                    "payment_iban": seller.get("payment_iban"),
                    "buyer": {k: row.get(f"buyer_{k}") or None for k in
                              ("name", "siren", "vat_id", "address", "postcode", "city", "email")},
                    "lines": [],
                }
                groups[n]["buyer"]["vat_id"] = row.get("buyer_vat") or None
                groups[n]["buyer"]["country"] = row.get("buyer_country") or "FR"
                for k in ("endpoint_id", "endpoint_scheme", "legal_id", "legal_id_scheme"):
                    groups[n]["buyer"][k] = row.get(f"buyer_{k}") or None
                for k in ("order_reference", "buyer_reference", "type_code", "preceding_invoice", "payment_terms"):
                    if row.get(k):
                        groups[n][k] = row[k].strip()
                for k in ("address", "postcode", "city", "name"):
                    groups[n]["buyer"][k] = groups[n]["buyer"][k] or ""
            groups[n]["lines"].append({
                "description": row["description"], "quantity": row["quantity"],
                "unit_price": row["unit_price"], "vat_rate": row.get("vat_rate") or 20,
            })
    return [Invoice.from_dict(d) for d in groups.values()]
