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
    sbdh = build_sbdh(document, route, instance_identifier="urn:test:1", country_c1="FR")
    soap = build_as4_soap_envelope(route, initiator_ap_id="POP-SENDER", responder_ap_id="POP-RECEIVER")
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


def test_native_as4_mime_uses_rfc2046_crlf_and_two_parts():
    from tassili.peppol import build_native_as4_mime

    payload = build_native_as4_mime(b"<soap/>", b"ciphertext")
    assert b"Content-Type: multipart/related;" in payload
    assert b"\r\n\r\n" in payload
    assert payload.count(b"Content-ID:") == 2
    assert payload.endswith(b"\r\n")
    assert b"<soap/>" in payload
    assert b"ciphertext" in payload


def test_ap_certificate_id_is_subject_common_name():
    from tassili.peppol import extract_ap_certificate_id
    from tests.test_peppol_security import _cert_pair

    cert, _ = _cert_pair()
    assert extract_ap_certificate_id(cert) == "test-ap"


def test_sbdh_uses_peppol_identifier_policy():
    from tassili.peppol import build_sbdh, make_participant, PeppolRoute
    import xml.etree.ElementTree as ET

    sender = make_participant("0088", "9876543210982")
    receiver = make_participant("0088", "9876543210982")
    route = PeppolRoute(sender=sender, receiver=receiver)
    xml = ET.fromstring(build_sbdh(b'<Invoice xmlns="urn:oasis:names:specification:ubl:schema:xsd:Invoice-2"/>', route, "urn:test:message", "FR"))
    ns = {"s": "http://www.unece.org/cefact/namespaces/StandardBusinessDocumentHeader"}
    assert xml.findtext(".//s:Sender/s:Identifier", namespaces=ns) == "0088:9876543210982"
    assert xml.find(".//s:Sender/s:Identifier", ns).attrib["Authority"] == "iso6523-actorid-upis"
    scopes = xml.findall(".//s:BusinessScope/s:Scope", ns)
    assert scopes[0].findtext("s:Type", namespaces=ns) == "DOCUMENTID"
    assert scopes[0].findtext("s:Identifier", namespaces=ns) == "busdox-docid-qns"
    assert scopes[0].findtext("s:InstanceIdentifier", namespaces=ns) == route.document_type_id
    assert scopes[1].findtext("s:Identifier", namespaces=ns) == "cenbii-procid-ubl"
    assert scopes[1].findtext("s:InstanceIdentifier", namespaces=ns) == route.process_id


def test_smp_signature_verification_fails_closed_without_trust():
    from tassili.peppol import verify_smp_metadata_signature
    import pytest

    with pytest.raises(ValueError, match="trusted CA bundle"):
        verify_smp_metadata_signature(b"<root/>", b"")

def test_sbdh_2026_required_header_fields():
    from tassili.peppol import build_sbdh
    import xml.etree.ElementTree as ET
    sender = make_participant("0088", "9876543210982")
    receiver = make_participant("0088", "9876543210982")
    route = PeppolRoute(sender=sender, receiver=receiver)
    xml = ET.fromstring(build_sbdh(
        b'<Invoice xmlns="urn:oasis:names:specification:ubl:schema:xsd:Invoice-2"/>',
        route, "urn:test:sbdh", "FR"
    ))
    ns = {"s": "http://www.unece.org/cefact/namespaces/StandardBusinessDocumentHeader"}
    header = xml.find("s:StandardBusinessDocumentHeader", ns)
    assert header is not None
    assert header.findtext("s:HeaderVersion", namespaces=ns) == "1.0"
    assert header.find("s:DocumentIdentification/s:CreationDateAndTime", ns) is not None
    assert header.findtext("s:DocumentIdentification/s:Type", namespaces=ns) == "Invoice"
    assert header.findtext("s:BusinessScope/s:Scope[3]/s:Type", namespaces=ns) == "COUNTRY_C1"
    assert header.findtext("s:BusinessScope/s:Scope[3]/s:InstanceIdentifier", namespaces=ns) == "FR"


def test_as4_party_ids_are_access_point_ids():
    sender = make_participant("0088", "9876543210982")
    receiver = make_participant("0088", "9876543210982")
    route = PeppolRoute(sender=sender, receiver=receiver)
    soap = build_as4_soap_envelope(
        route, initiator_ap_id="POP-SENDER", responder_ap_id="POP-RECEIVER"
    )
    assert b'PartyId type="urn:fdc:peppol.eu:2017:identifiers:ap">POP-SENDER' in soap
    assert b'PartyId type="urn:fdc:peppol.eu:2017:identifiers:ap">POP-RECEIVER' in soap


def test_sbdh_rejects_missing_or_malformed_country_c1():
    import pytest

    route = PeppolRoute(
        sender=make_participant("0088", "9876543210982"),
        receiver=make_participant("0088", "9876543210982"),
    )
    doc = b'<Invoice xmlns="urn:oasis:names:specification:ubl:schema:xsd:Invoice-2"/>'
    for bad in (None, "", "F", "FRA", "1A", "A1"):
        with pytest.raises(ValueError, match="country_c1"):
            build_sbdh(doc, route, country_c1=bad)


def test_as4_soap_requires_access_point_ids():
    import pytest

    route = PeppolRoute(
        sender=make_participant("0088", "9876543210982"),
        receiver=make_participant("0088", "9876543210982"),
    )
    with pytest.raises(ValueError, match="ap_id"):
        build_as4_soap_envelope(route)
    with pytest.raises(ValueError, match="ap_id"):
        build_as4_soap_envelope(route, initiator_ap_id="POP-SENDER")

def test_smp_endpoint_metadata_parses_activation_expiration_and_signature():
    from tassili.peppol import parse_smp_service_metadata, endpoint_is_active
    from datetime import datetime, timezone
    xml = b"""<?xml version="1.0"?>
    <ServiceMetadata xmlns="http://busdox.org/serviceMetadata/publishing/1.0/">
      <ServiceInformation>
        <ProcessList>
          <Process>
            <ProcessIdentifier scheme="cenbii-procid-ubl">urn:test:process</ProcessIdentifier>
            <ServiceEndpointList>
              <Endpoint transportProfile="peppol-transport-as4-v2_0">
                <EndpointReference xmlns="http://www.w3.org/2005/08/addressing">
                  <Address>https://ap.example.test/as4</Address>
                </EndpointReference>
                <RequireBusinessLevelSignature>true</RequireBusinessLevelSignature>
                <ServiceActivationDate>2026-01-01T00:00:00Z</ServiceActivationDate>
                <ServiceExpirationDate>2027-01-01T00:00:00Z</ServiceExpirationDate>
                <Certificate>PEM-CERT</Certificate>
              </Endpoint>
            </ServiceEndpointList>
          </Process>
        </ProcessList>
      </ServiceInformation>
    </ServiceMetadata>"""
    endpoints = parse_smp_service_metadata(xml, process_id="urn:test:process", document_type_id="doc:test")
    assert len(endpoints) == 1
    endpoint = endpoints[0]
    assert endpoint.require_business_level_signature is True
    assert endpoint.service_activation_date == "2026-01-01T00:00:00Z"
    assert endpoint.service_expiration_date == "2027-01-01T00:00:00Z"
    assert endpoint.certificate == "PEM-CERT"
    assert endpoint_is_active(endpoint, datetime(2026, 12, 14, tzinfo=timezone.utc))


def test_peppol_0208_endpoint_validates_belgian_enterprise_number():
    from tassili.model import validate_eas_endpoint
    assert validate_eas_endpoint("0123456749", "0208") == "0123456749"
    with pytest.raises(ValueError):
        validate_eas_endpoint("2123456749", "0208")


def test_peppol_0217_endpoint_requires_12_digits():
    from tassili.model import validate_eas_endpoint
    assert validate_eas_endpoint("123456789012", "0217") == "123456789012"
    with pytest.raises(ValueError):
        validate_eas_endpoint("12345678901", "0217")


def test_peppol_0007_endpoint_validates_swedish_organization_number():
    from tassili.model import validate_eas_endpoint
    assert validate_eas_endpoint("5560160680", "0007") == "5560160680"
    with pytest.raises(ValueError):
        validate_eas_endpoint("5560160681", "0007")


def test_peppol_0192_endpoint_validates_norwegian_organization_number():
    from tassili.model import validate_eas_endpoint
    assert validate_eas_endpoint("984661185", "0192") == "984661185"
    with pytest.raises(ValueError):
        validate_eas_endpoint("984661186", "0192")


def test_peppol_0184_endpoint_validates_danish_cvr_number():
    from tassili.model import validate_eas_endpoint
    assert validate_eas_endpoint("33766995", "0184") == "33766995"
    assert validate_eas_endpoint("DK33766995", "0184") == "33766995"
    with pytest.raises(ValueError):
        validate_eas_endpoint("1234567", "0184")


def test_peppol_danish_and_dutch_identifier_formats():
    from tassili.model import validate_eas_endpoint
    assert validate_eas_endpoint("DK12345678", "0184") == "DK12345678"
    assert validate_eas_endpoint("12345678", "0184") == "12345678"
    assert validate_eas_endpoint("1234567890", "0096") == "1234567890"
    assert validate_eas_endpoint("DK12345678", "0198") == "DK12345678"
    assert validate_eas_endpoint("12345678", "0106") == "12345678"
    assert validate_eas_endpoint("12345678901234567890", "0190") == "12345678901234567890"
    assert validate_eas_endpoint("NL123456789B12", "9944") == "NL123456789B12"
    for value, scheme in [
        ("DK1234567", "0184"),
        ("123456789", "0096"),
        ("SE12345678", "0198"),
        ("1234567", "0106"),
        ("1234567890123456789", "0190"),
        ("NL123456789012", "9944"),
    ]:
        import pytest
        with pytest.raises(ValueError):
            validate_eas_endpoint(value, scheme)


def test_peppol_danish_and_dutch_identifier_formats():
    from tassili.model import validate_eas_endpoint
    import pytest
    assert validate_eas_endpoint("DK12345678", "0184") == "DK12345678"
    assert validate_eas_endpoint("12345678", "0184") == "12345678"
    assert validate_eas_endpoint("1234567890", "0096") == "1234567890"
    assert validate_eas_endpoint("DK12345678", "0198") == "DK12345678"
    assert validate_eas_endpoint("12345678", "0106") == "12345678"
    assert validate_eas_endpoint("12345678901234567890", "0190") == "12345678901234567890"
    assert validate_eas_endpoint("NL123456789B12", "9944") == "NL123456789B12"
    for value, scheme in [
        ("DK1234567", "0184"),
        ("123456789", "0096"),
        ("SE12345678", "0198"),
        ("1234567", "0106"),
        ("1234567890123456789", "0190"),
        ("NL123456789012", "9944"),
    ]:
        with pytest.raises(ValueError):
            validate_eas_endpoint(value, scheme)
