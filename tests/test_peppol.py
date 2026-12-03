from tassili.peppol import (
    PEPPOL_AS4_TRANSPORT_PROFILE,
    PeppolRoute,
    build_as4_mime_package,
    build_as4_soap_envelope,
    build_sbdh,
    build_as4_tls_context,
    make_participant,
    parse_as4_receipt,
)


def test_peppol_sbdh_and_as4_mime_use_sbdh_payload():
    sender = make_participant("0088", "9876543210982")
    receiver = make_participant("0088", "9876543210982")
    route = PeppolRoute(sender=sender, receiver=receiver)
    document = b'<Invoice xmlns="urn:oasis:names:specification:ubl:schema:xsd:Invoice-2"/>'
    sbdh = build_sbdh(document, route, instance_identifier="urn:test:1")
    soap = build_as4_soap_envelope(route)
    package = build_as4_mime_package(soap, sbdh, document, boundary="test-boundary")
    assert b"StandardBusinessDocument" in package.body
    assert b"test-boundary" in package.body
    assert b"cid:tassili-payload" in soap
    assert PEPPOL_AS4_TRANSPORT_PROFILE == "peppol-transport-as4-v2_0"


def test_as4_tls_requires_server_certificate():
    context = build_as4_tls_context()
    assert context.minimum_version.name == "TLSv1_2"
    assert context.check_hostname
    assert context.verify_mode.name == "CERT_REQUIRED"


def test_as4_receipt_parser():
    xml = b'''<Envelope xmlns="http://www.w3.org/2003/05/soap-envelope">
      <Header><Messaging xmlns="http://docs.oasis-open.org/ebxml-msg/ebms/v3.0/ns/core/200704/">
        <SignalMessage><MessageInfo><MessageId>urn:uuid:reply</MessageId><RefToMessageId>urn:uuid:req</RefToMessageId></MessageInfo><Receipt/></SignalMessage>
      </Messaging></Header><Body/></Envelope>'''
    receipt = parse_as4_receipt(xml)
    assert receipt.is_receipt
    assert receipt.message_id == "urn:uuid:reply"
    assert receipt.ref_to_message_id == "urn:uuid:req"
