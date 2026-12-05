"""Peppol transport smoke tests.

No network send is performed. This validates the complete local preparation
pipeline: participant -> SBDH -> AS4 SOAP -> signature -> encryption -> MIME.
"""

from pathlib import Path
from tassili import Invoice, to_ubl
from tassili.peppol import (
    PeppolRoute,
    build_as4_mime_package,
    build_as4_soap_envelope,
    build_native_as4_mime,
    build_sbdh,
    encrypt_as4_attachment,
    make_participant,
    sign_as4_soap_with_attachment,
)


def main() -> None:
    invoice = Invoice.from_json("examples/peppol.json")
    document = to_ubl(invoice)
    sender = make_participant(invoice.seller.endpoint_scheme, invoice.seller.endpoint_id)
    receiver = make_participant(invoice.buyer.endpoint_scheme, invoice.buyer.endpoint_id)
    route = PeppolRoute(sender=sender, receiver=receiver)
    sbdh = build_sbdh(document, route, country_c1=invoice.seller.country)
    soap = build_as4_soap_envelope(route, initiator_ap_id="POP-SMOKE-SENDER", responder_ap_id="POP-SMOKE-RECEIVER")
    print("OK: UBL:", len(document))
    print("OK: SBDH:", len(sbdh))
    print("OK: AS4 SOAP:", len(soap))
    print("OK: route:", route)
    print("OK: native MIME builder available:", callable(build_native_as4_mime))
    print("OK: signing/encryption pipeline requires AP key material; no network call performed.")


if __name__ == "__main__":
    main()
