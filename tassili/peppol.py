"""Peppol transport abstraction.

Tassili prepares Peppol messages and records delivery outcomes, but does not
pretend to be an accredited Peppol Access Point. A real Access Point can be
plugged in through the transport interface.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Dict, Protocol
import uuid
import hashlib
import base64
import os
from urllib.parse import quote
from urllib.request import Request, urlopen
import xml.etree.ElementTree as ET



PEPPOL_BILLING_DOCUMENT_TYPE = (
    "urn:oasis:names:specification:ubl:schema:xsd:Invoice-2::Invoice##"
    "urn:cen.eu:en16931:2017#compliant#"
    "urn:fdc:peppol.eu:2017:poacc:billing:3.0::2.1"
)
PEPPOL_BILLING_CREDIT_NOTE_DOCUMENT_TYPE = (
    "urn:oasis:names:specification:ubl:schema:xsd:CreditNote-2::CreditNote##"
    "urn:cen.eu:en16931:2017#compliant#"
    "urn:fdc:peppol.eu:2017:poacc:billing:3.0::2.1"
)
PEPPOL_BILLING_PROCESS = "urn:fdc:peppol.eu:2017:poacc:billing:01:1.0"
PEPPOL_BILLING_CUSTOMIZATION = "urn:cen.eu:en16931:2017#compliant#urn:fdc:peppol.eu:2017:poacc:billing:3.0"
PEPPOL_AS4_TRANSPORT_PROFILE = "peppol-transport-as4-v2_0"
SBDH_NAMESPACE = "http://www.unece.org/cefact/namespaces/StandardBusinessDocumentHeader"
# Peppol EDN Business Message Envelope 2.0.2, section 2.9: HeaderVersion is the
# fixed value "1.0". (2.0.2 is the version of the specification, not of the header.)
PEPPOL_SBDH_HEADER_VERSION = "1.0"
PEPPOL_AP_PARTY_ID_TYPE = "urn:fdc:peppol.eu:2017:identifiers:ap"

@dataclass(frozen=True)
class PeppolParticipant:
    scheme: str
    value: str

    @property
    def identifier(self) -> str:
        return f"{self.scheme}:{self.value}"

    @property
    def sbdh_identifier(self) -> str:
        return self.identifier

    def dns_hash(self) -> str:
        digest = hashlib.sha256(self.identifier.lower().encode("utf-8")).digest()
        return base64.b32encode(digest).decode("ascii").rstrip("=")

@dataclass(frozen=True)
class PeppolRoute:
    sender: PeppolParticipant
    receiver: PeppolParticipant
    document_type_id: str = PEPPOL_BILLING_DOCUMENT_TYPE
    process_id: str = PEPPOL_BILLING_PROCESS
    customization_id: str = PEPPOL_BILLING_CUSTOMIZATION

    def as_dict(self):
        return {"sender": self.sender.identifier, "receiver": self.receiver.identifier,
                "document_type_id": self.document_type_id, "process_id": self.process_id,
                "customization_id": self.customization_id}

def validate_participant(participant: PeppolParticipant) -> None:
    if not participant.scheme or not participant.value:
        raise ValueError("participant scheme and value are required")
    if any(ch.isspace() for ch in participant.scheme + participant.value):
        raise ValueError("participant identifiers must not contain spaces")
    if participant.scheme == "0088":
        from .validate import gln_ok
        if not gln_ok(participant.value):
            raise ValueError("scheme 0088 requires a valid 13-digit GLN")


def make_participant(scheme: str, value: str) -> PeppolParticipant:
    scheme, value = scheme.strip(), value.strip()
    if not scheme or not value:
        raise ValueError("participant scheme and value are required")
    if any(ch.isspace() for ch in scheme + value):
        raise ValueError("participant identifiers must not contain spaces")
    participant = PeppolParticipant(scheme, value)
    validate_participant(participant)
    return participant

def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass(frozen=True)
class DeliveryResult:
    accepted: bool
    message_id: str
    status: str
    detail: str = ""
    sent_at: str = ""


class PeppolTransport(Protocol):
    def send(self, *, document: bytes, sender_id: str, receiver_id: str,
             document_type_id: str, process_id: str) -> DeliveryResult: ...


class DryRunPeppolTransport:
    """Safe transport for development and integration testing."""

    def send(self, *, document: bytes, sender_id: str, receiver_id: str,
             document_type_id: str, process_id: str) -> DeliveryResult:
        return DeliveryResult(
            accepted=True,
            message_id=str(uuid.uuid4()),
            status="accepted",
            detail="dry-run: no external Access Point was contacted",
            sent_at=_now(),
        )



def build_sbdh(document: bytes, route: PeppolRoute, instance_identifier: str | None = None,
               country_c1: str | None = None) -> bytes:
    """Wrap a UBL payload in the Peppol Business Message Envelope (SBDH).

    ``country_c1`` is the ISO 3166-1 alpha-2 country code of the sender (Corner 1).
    The envelope specification (section 2.5) makes it mandatory in every message.
    """
    import re
    import xml.etree.ElementTree as ET

    if not document:
        raise ValueError("document is required")
    country = (country_c1 or "").strip().upper()
    if not re.fullmatch(r"[A-Z]{2}", country):
        raise ValueError(
            "country_c1 must be a 2-character ISO 3166-1 alpha-2 code such as 'FR' "
            "(mandatory in every Peppol envelope)"
        )
    identifier = instance_identifier or str(uuid.uuid4())
    ET.register_namespace("", SBDH_NAMESPACE)
    root = ET.Element(f"{{{SBDH_NAMESPACE}}}StandardBusinessDocument")
    header = ET.SubElement(root, f"{{{SBDH_NAMESPACE}}}StandardBusinessDocumentHeader")
    ET.SubElement(header, f"{{{SBDH_NAMESPACE}}}HeaderVersion").text = PEPPOL_SBDH_HEADER_VERSION

    authority = "iso6523-actorid-upis"
    sender = ET.SubElement(header, f"{{{SBDH_NAMESPACE}}}Sender")
    ET.SubElement(sender, f"{{{SBDH_NAMESPACE}}}Identifier", Authority=authority).text = (
        f"{route.sender.scheme}:{route.sender.value}"
    )
    receiver = ET.SubElement(header, f"{{{SBDH_NAMESPACE}}}Receiver")
    ET.SubElement(receiver, f"{{{SBDH_NAMESPACE}}}Identifier", Authority=authority).text = (
        f"{route.receiver.scheme}:{route.receiver.value}"
    )

    # The SBDH DocumentIdentification must describe the actual UBL document,
    # not always an Invoice. CreditNote routes use the corresponding UBL
    # CreditNote standard and type.
    is_credit_note = "CreditNote-2::CreditNote" in route.document_type_id
    document_standard = (
        "urn:oasis:names:specification:ubl:schema:xsd:CreditNote-2"
        if is_credit_note
        else "urn:oasis:names:specification:ubl:schema:xsd:Invoice-2"
    )
    document_type = "CreditNote" if is_credit_note else "Invoice"
    doc_id = ET.SubElement(header, f"{{{SBDH_NAMESPACE}}}DocumentIdentification")
    ET.SubElement(doc_id, f"{{{SBDH_NAMESPACE}}}Standard").text = document_standard
    ET.SubElement(doc_id, f"{{{SBDH_NAMESPACE}}}TypeVersion").text = "2.1"
    ET.SubElement(doc_id, f"{{{SBDH_NAMESPACE}}}InstanceIdentifier").text = identifier
    ET.SubElement(doc_id, f"{{{SBDH_NAMESPACE}}}Type").text = document_type
    ET.SubElement(doc_id, f"{{{SBDH_NAMESPACE}}}CreationDateAndTime").text = _now()

    scope = ET.SubElement(header, f"{{{SBDH_NAMESPACE}}}BusinessScope")
    for scope_type, value, scheme in (
        ("DOCUMENTID", route.document_type_id, "busdox-docid-qns"),
        ("PROCESSID", route.process_id, "cenbii-procid-ubl"),
    ):
        sc = ET.SubElement(scope, f"{{{SBDH_NAMESPACE}}}Scope")
        ET.SubElement(sc, f"{{{SBDH_NAMESPACE}}}Type").text = scope_type
        ET.SubElement(sc, f"{{{SBDH_NAMESPACE}}}InstanceIdentifier").text = value
        ET.SubElement(sc, f"{{{SBDH_NAMESPACE}}}Identifier").text = scheme
    country_scope = ET.SubElement(scope, f"{{{SBDH_NAMESPACE}}}Scope")
    ET.SubElement(country_scope, f"{{{SBDH_NAMESPACE}}}Type").text = "COUNTRY_C1"
    ET.SubElement(country_scope, f"{{{SBDH_NAMESPACE}}}InstanceIdentifier").text = country

    try:
        payload = ET.fromstring(document)
    except ET.ParseError as exc:
        raise ValueError("document must be well-formed XML") from exc
    root.append(payload)
    return ET.tostring(root, encoding="utf-8", xml_declaration=True)

EBMS_NAMESPACE = "http://docs.oasis-open.org/ebxml-msg/ebms/v3.0/ns/core/200704/"
WSU_NAMESPACE = "http://docs.oasis-open.org/wss/2004/01/oasis-200401-wss-wssecurity-utility-1.0.xsd"
SOAP_NAMESPACE = "http://www.w3.org/2003/05/soap-envelope"
PEPPOL_AGREEMENT = "urn:fdc:peppol.eu:2017:agreements:tia:ap_provider"
PEPPOL_DEFAULT_MPC = "http://docs.oasis-open.org/ebxml-msg/ebms/v3.0/ns/core/200704/defaultMPC"


def build_as4_soap_envelope(
    route: PeppolRoute,
    payload_content_id: str = "cid:tassili-payload",
    message_id: str | None = None,
    initiator_ap_id: str | None = None,
    responder_ap_id: str | None = None,
    service_type: str | None = None,
    action: str | None = None,
) -> bytes:
    """Build the unsigned/unencrypted ebMS3 SOAP header for a Peppol AS4 message.

    This intentionally stops before WS-Security signing/encryption and MIME
    packaging; those steps require an Access Point's Peppol PKI credentials.

    ``initiator_ap_id`` and ``responder_ap_id`` are the access-point identifiers
    (the common name of each AP's Peppol certificate). The Peppol AS4 profile
    requires them as ``PartyId`` of type ``urn:fdc:peppol.eu:2017:identifiers:ap``;
    participant identifiers must not be used there.
    """
    import xml.etree.ElementTree as ET
    if not (initiator_ap_id and responder_ap_id):
        raise ValueError("initiator_ap_id and responder_ap_id are required (access-point certificate ids)")
    ET.register_namespace("S", SOAP_NAMESPACE)
    ET.register_namespace("eb", EBMS_NAMESPACE)
    ET.register_namespace("wsu", WSU_NAMESPACE)
    mid = message_id or ("urn:uuid:" + str(uuid.uuid4()))
    envelope = ET.Element(f"{{{SOAP_NAMESPACE}}}Envelope")
    header = ET.SubElement(envelope, f"{{{SOAP_NAMESPACE}}}Header")
    messaging = ET.SubElement(header, f"{{{EBMS_NAMESPACE}}}Messaging", mustUnderstand="true", role="http://docs.oasis-open.org/ebxml-msg/ebms/v3.0/role/nextmsh")
    user = ET.SubElement(messaging, f"{{{EBMS_NAMESPACE}}}UserMessage", mpc=PEPPOL_DEFAULT_MPC)
    ET.SubElement(user, f"{{{EBMS_NAMESPACE}}}MessageInfo")
    info = user.find(f"{{{EBMS_NAMESPACE}}}MessageInfo")
    ET.SubElement(info, f"{{{EBMS_NAMESPACE}}}MessageId").text = mid
    ET.SubElement(info, f"{{{EBMS_NAMESPACE}}}Timestamp").text = _now()
    ET.SubElement(user, f"{{{EBMS_NAMESPACE}}}PartyInfo")
    party = user.find(f"{{{EBMS_NAMESPACE}}}PartyInfo")
    from_role = ET.SubElement(party, f"{{{EBMS_NAMESPACE}}}From")
    ET.SubElement(from_role, f"{{{EBMS_NAMESPACE}}}PartyId", type=PEPPOL_AP_PARTY_ID_TYPE).text = initiator_ap_id
    ET.SubElement(from_role, f"{{{EBMS_NAMESPACE}}}Role").text = "http://docs.oasis-open.org/ebxml-msg/ebms/v3.0/ns/core/200704/initiator"
    to_role = ET.SubElement(party, f"{{{EBMS_NAMESPACE}}}To")
    ET.SubElement(to_role, f"{{{EBMS_NAMESPACE}}}PartyId", type=PEPPOL_AP_PARTY_ID_TYPE).text = responder_ap_id
    ET.SubElement(to_role, f"{{{EBMS_NAMESPACE}}}Role").text = "http://docs.oasis-open.org/ebxml-msg/ebms/v3.0/ns/core/200704/responder"
    collaboration = ET.SubElement(user, f"{{{EBMS_NAMESPACE}}}CollaborationInfo")
    ET.SubElement(collaboration, f"{{{EBMS_NAMESPACE}}}AgreementRef").text = PEPPOL_AGREEMENT
    resolved_service_type = service_type or "cenbii-procid-ubl"
    resolved_action = action or ("busdox-docid-qns::" + route.document_type_id)
    service = ET.SubElement(collaboration, f"{{{EBMS_NAMESPACE}}}Service", type=resolved_service_type)
    service.text = route.process_id
    ET.SubElement(collaboration, f"{{{EBMS_NAMESPACE}}}Action").text = resolved_action
    ET.SubElement(collaboration, f"{{{EBMS_NAMESPACE}}}ConversationId").text = mid
    part = ET.SubElement(user, f"{{{EBMS_NAMESPACE}}}PayloadInfo")
    payload = ET.SubElement(part, f"{{{EBMS_NAMESPACE}}}PartInfo", href=payload_content_id)
    ET.SubElement(payload, f"{{{EBMS_NAMESPACE}}}PartProperties")
    body = ET.SubElement(envelope, f"{{{SOAP_NAMESPACE}}}Body")
    body.text = ""
    return ET.tostring(envelope, encoding="utf-8", xml_declaration=True)


@dataclass(frozen=True)
class PeppolMimePackage:
    content_type: str
    body: bytes
    boundary: str


def build_as4_mime_package(
    soap_envelope: bytes,
    sbdh: bytes,
    document: bytes,
    boundary: str | None = None,
) -> PeppolMimePackage:
    """Create AS4 multipart/related packaging with SBDH as the business payload."""
    if not soap_envelope or not sbdh or not document:
        raise ValueError("soap_envelope, sbdh and document are required")
    boundary = boundary or ("tassili-" + uuid.uuid4().hex)
    root_cid = "rootpart@tassili"
    payload_cid = "tassili-payload"
    parts = [
        (
            (
                'Content-Type: application/soap+xml; charset=UTF-8; '
                'action="http://docs.oasis-open.org/ebxml-msg/ebms/v3.0/ns/core/200704/"\r\n'
                f"Content-ID: <{root_cid}>\r\n\r\n"
            ).encode("utf-8") + soap_envelope
        ),
        (
            (
                "Content-Type: application/xml\r\n"
                f"Content-ID: <{payload_cid}>\r\n\r\n"
            ).encode("utf-8") + sbdh
        ),
    ]
    body = b""
    for part in parts:
        body += f"--{boundary}\r\n".encode("utf-8") + part + b"\r\n"
    body += f"--{boundary}--\r\n".encode("utf-8")
    return PeppolMimePackage(
        content_type=f'multipart/related; boundary="{boundary}"; type="application/soap+xml"',
        body=body,
        boundary=boundary,
    )


def verify_smp_metadata_signature(
    xml_bytes: bytes,
    trusted_ca_pem: str | bytes,
) -> None:
    """Verify an SMP XML signature against an explicitly supplied trust anchor.

    Production callers must provide the current OpenPeppol trust bundle. The
    function deliberately fails closed when no trust material is supplied.
    """
    if not trusted_ca_pem:
        raise ValueError("SMP signature verification requires a trusted CA bundle")
    try:
        from signxml import XMLVerifier
    except ImportError as exc:
        raise RuntimeError("SMP signature verification requires signxml") from exc
    try:
        XMLVerifier().verify(
            xml_bytes,
            x509_cert=trusted_ca_pem.encode("ascii") if isinstance(trusted_ca_pem, str) else trusted_ca_pem,
        )
    except Exception as exc:
        raise ValueError("SMP XML signature verification failed") from exc


class PeppolSmpLookupError(RuntimeError):
    pass


def participant_dns_name(participant: PeppolParticipant, sml_domain: str) -> str:
    domain = sml_domain.strip().rstrip(".")
    if not domain:
        raise ValueError("sml_domain is required")
    return f"{participant.dns_hash()}.{participant.scheme.lower()}.{domain}"


def lookup_smp_base_url(participant: PeppolParticipant, sml_domain: str,
                        timeout: float = 10.0) -> str:
    """Resolve an SMP base URL through the Peppol SML U-NAPTR record."""
    try:
        import dns.resolver
    except ImportError as exc:
        raise PeppolSmpLookupError(
            "SMP discovery requires the optional 'dnspython' dependency"
        ) from exc
    qname = participant_dns_name(participant, sml_domain)
    try:
        answers = dns.resolver.resolve(qname, "NAPTR", lifetime=timeout)
    except Exception as exc:
        raise PeppolSmpLookupError(f"SML NAPTR lookup failed for {qname}") from exc
    for answer in sorted(answers, key=lambda item: (int(item.order), int(item.preference))):
        service = str(answer.service).strip('"')
        replacement = str(answer.replacement).strip('"').rstrip(".")
        flags = str(answer.flags).strip('"')
        regexp = str(answer.regexp).strip('"')
        if "Meta:SMP" not in service or flags.upper() != "U":
            continue
        if regexp.startswith("!^.*$!"):
            base = regexp[5:-1] if regexp.endswith("!") else regexp[5:]
            return base
        if replacement:
            return f"https://{replacement}"
    raise PeppolSmpLookupError(f"No usable SMP NAPTR record for {qname}")


def build_smp_service_url(base_url: str, participant: PeppolParticipant,
                          document_type_id: str = PEPPOL_BILLING_DOCUMENT_TYPE) -> str:
    participant_path = quote(participant.identifier, safe="")
    document_path = quote(document_type_id, safe="")
    return f"{base_url.rstrip('/')}/{participant_path}/services/{document_path}"


@dataclass(frozen=True)
class PeppolEndpoint:
    address: str
    transport_profile: str
    certificate: str
    process_id: str
    document_type_id: str
    process_id_type: str = "cenbii-procid-ubl"
    document_id_scheme: str = "busdox-docid-qns"
    require_business_level_signature: bool = False
    service_activation_date: str | None = None
    service_expiration_date: str | None = None


def parse_smp_service_metadata(
    xml_bytes: bytes,
    process_id: str = PEPPOL_BILLING_PROCESS,
    document_type_id: str = PEPPOL_BILLING_DOCUMENT_TYPE,
) -> list[PeppolEndpoint]:
    root = ET.fromstring(xml_bytes)
    endpoints: list[PeppolEndpoint] = []
    for process in root.iter():
        if not process.tag.endswith("Process"):
            continue
        pid = next((node for node in process.iter()
                    if node.tag.endswith("ProcessIdentifier")), None)
        if pid is None or (pid.text or "").strip() != process_id:
            continue
        for endpoint in process.iter():
            if not endpoint.tag.endswith("Endpoint"):
                continue
            address = next(
                ((node.text or "").strip() for node in endpoint.iter()
                 if node.tag.endswith("Address") and (node.text or "").strip()),
                "",
            )
            certificate = next(
                ((node.text or "").strip() for node in endpoint.iter()
                 if node.tag.endswith("Certificate") and (node.text or "").strip()),
                "",
            )
            transport_profile = endpoint.attrib.get("transportProfile", "").strip()
            require_signature = next(
                (
                    (node.text or "").strip().lower() == "true"
                    for node in endpoint.iter()
                    if node.tag.endswith("RequireBusinessLevelSignature")
                ),
                False,
            )
            activation_date = next(
                (
                    (node.text or "").strip()
                    for node in endpoint.iter()
                    if node.tag.endswith("ServiceActivationDate") and (node.text or "").strip()
                ),
                None,
            )
            expiration_date = next(
                (
                    (node.text or "").strip()
                    for node in endpoint.iter()
                    if node.tag.endswith("ServiceExpirationDate") and (node.text or "").strip()
                ),
                None,
            )
            if address and transport_profile:
                endpoints.append(PeppolEndpoint(
                    address=address,
                    transport_profile=transport_profile,
                    certificate=certificate,
                    process_id=process_id,
                    document_type_id=document_type_id,
                    process_id_type=pid.attrib.get("schemeID", pid.attrib.get("scheme", "cenbii-procid-ubl")).strip() or "cenbii-procid-ubl",
                    document_id_scheme="busdox-docid-qns",
                    require_business_level_signature=require_signature,
                    service_activation_date=activation_date,
                    service_expiration_date=expiration_date,
                ))
    if not endpoints:
        raise PeppolSmpLookupError("No matching SMP endpoint found")
    return endpoints


def endpoint_is_active(endpoint: PeppolEndpoint, now: datetime | None = None) -> bool:
    now = now or datetime.now(timezone.utc)
    for value, is_start in ((endpoint.service_activation_date, True), (endpoint.service_expiration_date, False)):
        if not value:
            continue
        try:
            dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
        except ValueError:
            return False
        if is_start and now < dt:
            return False
        if not is_start and now >= dt:
            return False
    return True


class PeppolSmpClient:
    """Fetch and parse Peppol SMP service metadata after SML discovery."""

    def __init__(self, base_url: str | None = None, timeout: float = 10.0):
        self.base_url = base_url
        self.timeout = timeout

    def fetch_as4_endpoint(
        self,
        participant: PeppolParticipant,
        document_type_id: str = PEPPOL_BILLING_DOCUMENT_TYPE,
        process_id: str = PEPPOL_BILLING_PROCESS,
        sml_domain: str | None = None,
        trust_bundle_pem: str | bytes | None = None,
    ) -> PeppolEndpoint:
        endpoints = self.fetch_service_metadata(
            participant, document_type_id, process_id, sml_domain,
            trust_bundle_pem=trust_bundle_pem,
        )
        for endpoint in endpoints:
            if endpoint.transport_profile == PEPPOL_AS4_TRANSPORT_PROFILE and endpoint.certificate and endpoint_is_active(endpoint):
                validate_peppol_certificate(endpoint.certificate, trust_bundle_pem=trust_bundle_pem)
                return endpoint
        raise PeppolSmpLookupError("No active AS4 endpoint with certificate found")

    def fetch_service_metadata(
        self,
        participant: PeppolParticipant,
        document_type_id: str = PEPPOL_BILLING_DOCUMENT_TYPE,
        process_id: str = PEPPOL_BILLING_PROCESS,
        sml_domain: str | None = None,
        trust_bundle_pem: str | bytes | None = None,
    ) -> list[PeppolEndpoint]:
        base = self.base_url or lookup_smp_base_url(
            participant,
            sml_domain or "edelivery.tech.ec.europa.eu",
            self.timeout,
        )
        url = build_smp_service_url(base, participant, document_type_id)
        request = Request(url, headers={"Accept": "application/xml"})
        try:
            with urlopen(request, timeout=self.timeout) as response:
                xml_bytes = response.read()
        except Exception as exc:
            raise PeppolSmpLookupError(f"SMP metadata request failed: {url}") from exc
        trusted_ca = os.environ.get("TASSILI_PEPPOL_SMP_TRUST_BUNDLE")
        if trusted_ca:
            with open(trusted_ca, "rb") as trust_file:
                verify_smp_metadata_signature(xml_bytes, trust_file.read())
        return parse_smp_service_metadata(xml_bytes, process_id, document_type_id)


class HttpPeppolTransport:
    """Generic adapter for an external Access Point HTTP gateway.

    The gateway contract is intentionally small: the adapter sends the
    validated UBL payload and Peppol identifiers. Authentication and the
    provider-specific response mapping stay outside the core engine.
    """

    def __init__(self, url: str, api_key: str = "", timeout: float = 30.0):
        self.url = url.rstrip("/")
        self.api_key = api_key
        self.timeout = timeout

    def send(self, *, document: bytes, sender_id: str, receiver_id: str,
             document_type_id: str, process_id: str) -> DeliveryResult:
        import urllib.request
        import json

        body = json.dumps({
            "document_base64": __import__("base64").b64encode(document).decode("ascii"),
            "sender_id": sender_id,
            "receiver_id": receiver_id,
            "document_type_id": document_type_id,
            "process_id": process_id,
        }).encode("utf-8")
        headers = {"Content-Type": "application/json", "Accept": "application/json"}
        if self.api_key:
            headers["Authorization"] = "Bearer " + self.api_key
        request = urllib.request.Request(self.url, data=body, headers=headers, method="POST")
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                raw = response.read()
                payload: Dict[str, Any] = json.loads(raw.decode("utf-8") or "{}")
                return DeliveryResult(
                    accepted=200 <= response.status < 300,
                    message_id=str(payload.get("message_id") or payload.get("id") or uuid.uuid4()),
                    status=str(payload.get("status") or ("accepted" if 200 <= response.status < 300 else "rejected")),
                    detail=str(payload.get("detail") or ""),
                    sent_at=_now(),
                )
        except Exception as exc:
            return DeliveryResult(
                accepted=False,
                message_id="",
                status="failed",
                detail=str(exc),
                sent_at=_now(),
            )


@dataclass(frozen=True)
class PeppolSecurityMaterial:
    signing_certificate: str
    signing_private_key: str


def validate_x509_material(certificate_pem: bytes, private_key_pem: bytes) -> None:
    """Fail closed before future WS-Security signing integration."""
    if not certificate_pem or b"BEGIN CERTIFICATE" not in certificate_pem:
        raise ValueError("a PEM X.509 signing certificate is required")
    if not private_key_pem or b"PRIVATE KEY" not in private_key_pem:
        raise ValueError("a PEM private key is required")
    try:
        from cryptography import x509
        from cryptography.hazmat.primitives import serialization
        cert = x509.load_pem_x509_certificate(certificate_pem)
        key = serialization.load_pem_private_key(private_key_pem, password=None)
        if cert.public_key().public_numbers() != key.public_key().public_numbers():
            raise ValueError("certificate and private key do not match")
    except ImportError as exc:
        raise RuntimeError("X.509 validation requires the optional 'cryptography' dependency") from exc


def sign_as4_soap_envelope(soap_envelope: bytes, certificate_pem: bytes, private_key_pem: bytes) -> bytes:
    """Create the Peppol WS-Security signature foundation for an AS4 SOAP message."""
    validate_x509_material(certificate_pem, private_key_pem)
    try:
        from lxml import etree
        from signxml import XMLSigner, methods
        from cryptography import x509
        from cryptography.hazmat.primitives import serialization
    except ImportError as exc:
        raise RuntimeError("AS4 XML signing requires the 'peppol' optional dependencies") from exc
    SOAP = SOAP_NAMESPACE
    EBMS = EBMS_NAMESPACE
    WSU = WSU_NAMESPACE
    WSSE = "http://docs.oasis-open.org/wss/2004/01/oasis-200401-wss-wssecurity-secext-1.0.xsd"
    DS = "http://www.w3.org/2000/09/xmldsig#"
    X509_VALUE = "http://docs.oasis-open.org/wss/2004/01/oasis-200401-wss-x509-token-profile-1.0#X509v3"
    BST_ENCODING = "http://docs.oasis-open.org/wss/2004/01/oasis-200401-wss-soap-message-security-1.0#Base64Binary"
    root = etree.fromstring(soap_envelope)
    header = root.find("{%s}Header" % SOAP)
    body = root.find("{%s}Body" % SOAP)
    messaging = header.find("{%s}Messaging" % EBMS) if header is not None else None
    if header is None or body is None or messaging is None:
        raise ValueError("AS4 SOAP envelope must contain Header, Body and eb:Messaging")
    body_id = "id-" + uuid.uuid4().hex
    messaging_id = "id-" + uuid.uuid4().hex
    body.set("{%s}Id" % WSU, body_id)
    messaging.set("{%s}Id" % WSU, messaging_id)
    security = etree.Element("{%s}Security" % WSSE, nsmap={"wsse": WSSE, "wsu": WSU})
    security.set("{%s}mustUnderstand" % SOAP, "true")
    security.set("{%s}role" % SOAP, "http://docs.oasis-open.org/ebxml-msg/ebms/v3.0/role/nextmsh")
    bst_id = "X509-" + uuid.uuid4().hex
    bst = etree.SubElement(security, "{%s}BinarySecurityToken" % WSSE)
    bst.set("{%s}Id" % WSU, bst_id)
    bst.set("EncodingType", BST_ENCODING)
    bst.set("ValueType", X509_VALUE)
    cert = x509.load_pem_x509_certificate(certificate_pem)
    bst.text = base64.b64encode(cert.public_bytes(serialization.Encoding.DER)).decode("ascii")
    header.insert(0, security)
    signer = XMLSigner(method=methods.enveloped, signature_algorithm="rsa-sha256",
                       digest_algorithm="sha256",
                       c14n_algorithm="http://www.w3.org/2001/10/xml-exc-c14n#")
    signed = signer.sign(root, key=private_key_pem, cert=certificate_pem,
                         reference_uri=["#" + messaging_id, "#" + body_id],
                         id_attribute="Id")
    signature = signed.find(".//{%s}Signature" % DS)
    if signature is None:
        raise ValueError("XML signature was not produced")
    key_info = signature.find("{%s}KeyInfo" % DS)
    if key_info is None:
        key_info = etree.SubElement(signature, "{%s}KeyInfo" % DS)
    for child in list(key_info):
        key_info.remove(child)
    token_ref = etree.SubElement(key_info, "{%s}SecurityTokenReference" % WSSE)
    ref = etree.SubElement(token_ref, "{%s}Reference" % WSSE)
    ref.set("URI", "#" + bst_id)
    ref.set("ValueType", X509_VALUE)
    parent = signature.getparent()
    if parent is not security:
        parent.remove(signature)
        security.append(signature)
    return etree.tostring(signed, encoding="utf-8", xml_declaration=True)


def validate_peppol_certificate(certificate_pem: str | bytes, now: datetime | None = None, trust_bundle_pem: str | bytes | None = None) -> None:
    """Validate an SMP-provided Peppol AP certificate before encryption use."""
    raw = certificate_pem.encode("ascii") if isinstance(certificate_pem, str) else certificate_pem
    try:
        from cryptography import x509
    except ImportError as exc:
        raise RuntimeError("Peppol certificate validation requires the 'peppol' optional dependencies") from exc
    try:
        cert = x509.load_pem_x509_certificate(raw)
    except ValueError as exc:
        raise ValueError("SMP endpoint certificate is not valid PEM X.509") from exc
    now = now or datetime.now(timezone.utc)
    if now < cert.not_valid_before_utc or now >= cert.not_valid_after_utc:
        raise ValueError("SMP endpoint certificate is outside its validity period")
    if trust_bundle_pem:
        from cryptography.hazmat.primitives import hashes, serialization
        from cryptography.hazmat.primitives.asymmetric import padding, ec
        import re
        raw_bundle = trust_bundle_pem.encode("ascii") if isinstance(trust_bundle_pem, str) else trust_bundle_pem
        anchors = []
        for block in re.findall(rb"-----BEGIN CERTIFICATE-----.*?-----END CERTIFICATE-----", raw_bundle, re.S):
            try:
                anchors.append(x509.load_pem_x509_certificate(block))
            except ValueError:
                continue
        if not anchors:
            raise ValueError("Peppol PKI trust bundle contains no certificates")
        current = cert
        for _ in range(8):
            if current.issuer == current.subject and any(current.fingerprint(hashes.SHA256()) == a.fingerprint(hashes.SHA256()) for a in anchors):
                return
            issuer = next((a for a in anchors if current.issuer == a.subject), None)
            if issuer is None:
                raise ValueError("Peppol certificate is not issued by a trusted OpenPeppol CA")
            pub = issuer.public_key()
            try:
                if pub.__class__.__name__.startswith("RSA"):
                    pub.verify(current.signature, current.tbs_certificate_bytes, padding.PKCS1v15(), current.signature_hash_algorithm)
                elif pub.__class__.__name__.startswith("EllipticCurve"):
                    pub.verify(current.signature, current.tbs_certificate_bytes, ec.ECDSA(current.signature_hash_algorithm))
                else:
                    pub.verify(current.signature, current.tbs_certificate_bytes)
            except Exception as exc:
                raise ValueError("Peppol certificate signature chain validation failed") from exc
            current = issuer
        raise ValueError("Peppol certificate trust chain is too deep")


def sign_as4_soap_with_attachment(
    soap_envelope: bytes,
    attachment: bytes,
    certificate_pem: bytes,
    private_key_pem: bytes,
    attachment_content_id: str = "cid:tassili-payload",
) -> bytes:
    """Sign ebMS Messaging, SOAP Body, and the MIME payload content.

    Uses the AS4 Attachment-Content-Only transform for the external MIME part.
    """
    validate_x509_material(certificate_pem, private_key_pem)
    try:
        from lxml import etree
        from cryptography import x509
        from cryptography.hazmat.primitives import hashes, serialization
        from cryptography.hazmat.primitives.asymmetric import padding
    except ImportError as exc:
        raise RuntimeError("AS4 signing requires the 'peppol' optional dependencies") from exc

    WSSE = "http://docs.oasis-open.org/wss/2004/01/oasis-200401-wss-wssecurity-secext-1.0.xsd"
    DS = "http://www.w3.org/2000/09/xmldsig#"
    X509_VALUE = "http://docs.oasis-open.org/wss/2004/01/oasis-200401-wss-x509-token-profile-1.0#X509v3"
    BST_ENCODING = "http://docs.oasis-open.org/wss/2004/01/oasis-200401-wss-soap-message-security-1.0#Base64Binary"
    ATTACHMENT_TRANSFORM = "http://docs.oasis-open.org/wss/oasis-wss-SwAProfile-1.1#Attachment-Content-Only"

    root = etree.fromstring(soap_envelope)
    header = root.find("{%s}Header" % SOAP_NAMESPACE)
    body = root.find("{%s}Body" % SOAP_NAMESPACE)
    messaging = header.find("{%s}Messaging" % EBMS_NAMESPACE) if header is not None else None
    if header is None or body is None or messaging is None:
        raise ValueError("AS4 SOAP envelope must contain Header, Body and eb:Messaging")

    body_id = "id-" + uuid.uuid4().hex
    messaging_id = "id-" + uuid.uuid4().hex
    body.set("{%s}Id" % WSU_NAMESPACE, body_id)
    messaging.set("{%s}Id" % WSU_NAMESPACE, messaging_id)

    security = etree.Element("{%s}Security" % WSSE, nsmap={"wsse": WSSE, "wsu": WSU_NAMESPACE})
    security.set("{%s}mustUnderstand" % SOAP_NAMESPACE, "true")
    security.set("{%s}role" % SOAP_NAMESPACE, "http://docs.oasis-open.org/ebxml-msg/ebms/v3.0/role/nextmsh")
    bst_id = "X509-" + uuid.uuid4().hex
    bst = etree.SubElement(security, "{%s}BinarySecurityToken" % WSSE)
    bst.set("{%s}Id" % WSU_NAMESPACE, bst_id)
    bst.set("EncodingType", BST_ENCODING)
    bst.set("ValueType", X509_VALUE)
    cert = x509.load_pem_x509_certificate(certificate_pem)
    bst.text = base64.b64encode(cert.public_bytes(serialization.Encoding.DER)).decode("ascii")
    header.insert(0, security)

    def digest_xml(node):
        data = etree.tostring(node, method="c14n", exclusive=True, with_comments=False)
        h = hashes.Hash(hashes.SHA256())
        h.update(data)
        return base64.b64encode(h.finalize()).decode("ascii")

    def digest_bytes(data):
        h = hashes.Hash(hashes.SHA256())
        h.update(data)
        return base64.b64encode(h.finalize()).decode("ascii")

    signed_info = etree.Element("{%s}SignedInfo" % DS, nsmap={"ds": DS})
    etree.SubElement(
        signed_info, "{%s}CanonicalizationMethod" % DS,
        Algorithm="http://www.w3.org/2001/10/xml-exc-c14n#",
    )
    etree.SubElement(
        signed_info, "{%s}SignatureMethod" % DS,
        Algorithm="http://www.w3.org/2001/04/xmldsig-more#rsa-sha256",
    )
    for uri, digest in (("#" + messaging_id, digest_xml(messaging)), ("#" + body_id, digest_xml(body))):
        ref = etree.SubElement(signed_info, "{%s}Reference" % DS, URI=uri)
        transforms = etree.SubElement(ref, "{%s}Transforms" % DS)
        etree.SubElement(transforms, "{%s}Transform" % DS, Algorithm="http://www.w3.org/2001/10/xml-exc-c14n#")
        etree.SubElement(ref, "{%s}DigestMethod" % DS, Algorithm="http://www.w3.org/2001/04/xmlenc#sha256")
        etree.SubElement(ref, "{%s}DigestValue" % DS).text = digest
    ref = etree.SubElement(signed_info, "{%s}Reference" % DS, URI=attachment_content_id)
    transforms = etree.SubElement(ref, "{%s}Transforms" % DS)
    etree.SubElement(transforms, "{%s}Transform" % DS, Algorithm=ATTACHMENT_TRANSFORM)
    etree.SubElement(ref, "{%s}DigestMethod" % DS, Algorithm="http://www.w3.org/2001/04/xmlenc#sha256")
    etree.SubElement(ref, "{%s}DigestValue" % DS).text = digest_bytes(attachment)

    canonical_signed_info = etree.tostring(signed_info, method="c14n", exclusive=True, with_comments=False)
    key = serialization.load_pem_private_key(private_key_pem, password=None)
    signature_value = key.sign(canonical_signed_info, padding.PKCS1v15(), hashes.SHA256())

    signature = etree.Element("{%s}Signature" % DS, nsmap={"ds": DS})
    signature.append(signed_info)
    etree.SubElement(signature, "{%s}SignatureValue" % DS).text = base64.b64encode(signature_value).decode("ascii")
    key_info = etree.SubElement(signature, "{%s}KeyInfo" % DS)
    token_ref = etree.SubElement(key_info, "{%s}SecurityTokenReference" % WSSE)
    ref = etree.SubElement(token_ref, "{%s}Reference" % WSSE, URI="#" + bst_id, ValueType=X509_VALUE)
    security.append(signature)
    return etree.tostring(root, encoding="utf-8", xml_declaration=True)


@dataclass(frozen=True)
class PeppolAs4Receipt:
    ref_to_message_id: str
    message_id: str
    is_receipt: bool
    errors: tuple[str, ...] = ()


def parse_as4_receipt(xml_bytes: bytes) -> PeppolAs4Receipt:
    """Parse an AS4 SignalMessage receipt or error response."""
    root = ET.fromstring(xml_bytes)
    message_id = next((n.text.strip() for n in root.iter() if n.tag.endswith("MessageId") and n.text), "")
    ref = next((n.text.strip() for n in root.iter() if n.tag.endswith("RefToMessageId") and n.text), "")
    has_receipt = any(n.tag.endswith("Receipt") for n in root.iter())
    errors = tuple(
        (n.text or "").strip()
        for n in root.iter()
        if n.tag.endswith("Error") and (n.text or "").strip()
    )
    return PeppolAs4Receipt(
        ref_to_message_id=ref,
        message_id=message_id,
        is_receipt=has_receipt,
        errors=errors,
    )


def build_as4_tls_context(cafile: str | None = None):
    """Build a strict TLS client context for Peppol AP HTTPS transport."""
    import ssl
    context = ssl.create_default_context(cafile=cafile)
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    context.check_hostname = True
    context.verify_mode = ssl.CERT_REQUIRED
    return context


@dataclass(frozen=True)
class As4EncryptedPayload:
    soap_envelope: bytes
    attachment: bytes
    content_id: str


def encrypt_as4_attachment(
    signed_soap_envelope: bytes,
    attachment: bytes,
    recipient_certificate_pem: str | bytes,
    content_id: str = "cid:tassili-payload",
) -> As4EncryptedPayload:
    """Encrypt the already-signed AS4 MIME payload using Peppol/eDelivery 1.14 algorithms.

    The payload is protected with AES-128-GCM. The generated content-encryption
    key is wrapped with RSA-OAEP using SHA-256 for both the digest and MGF1.
    For XML Encryption 1.1 AES-GCM, the MIME CipherValue is the 12-byte GCM
    nonce followed by the ciphertext and authentication tag.
    """
    validate_peppol_certificate(recipient_certificate_pem)
    raw_cert = (
        recipient_certificate_pem.encode("ascii")
        if isinstance(recipient_certificate_pem, str)
        else recipient_certificate_pem
    )
    try:
        from lxml import etree
        from cryptography import x509
        from cryptography.hazmat.primitives import hashes, serialization
        from cryptography.hazmat.primitives.asymmetric import padding
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    except ImportError as exc:
        raise RuntimeError(
            "AS4 encryption requires the 'peppol' optional dependencies"
        ) from exc

    WSSE = "http://docs.oasis-open.org/wss/2004/01/oasis-200401-wss-wssecurity-secext-1.0.xsd"
    DS = "http://www.w3.org/2000/09/xmldsig#"
    XENC = "http://www.w3.org/2001/04/xmlenc#"
    XENC11 = "http://www.w3.org/2009/xmlenc11#"
    WSU = WSU_NAMESPACE
    X509_VALUE = (
        "http://docs.oasis-open.org/wss/2004/01/"
        "oasis-200401-wss-x509-token-profile-1.0#X509v3"
    )
    BST_ENCODING = (
        "http://docs.oasis-open.org/wss/2004/01/"
        "oasis-200401-wss-soap-message-security-1.0#Base64Binary"
    )
    RSA_OAEP = XENC11 + "#rsa-oaep"
    AES128_GCM = XENC11 + "#aes128-gcm"

    key = AESGCM.generate_key(bit_length=128)
    nonce = os.urandom(12)
    encrypted = AESGCM(key).encrypt(nonce, attachment, None)
    encrypted_payload = nonce + encrypted

    recipient_cert = x509.load_pem_x509_certificate(raw_cert)
    encrypted_key = recipient_cert.public_key().encrypt(
        key,
        padding.OAEP(
            mgf=padding.MGF1(algorithm=hashes.SHA256()),
            algorithm=hashes.SHA256(),
            label=None,
        ),
    )

    root = etree.fromstring(signed_soap_envelope)
    header = root.find("{%s}Header" % SOAP_NAMESPACE)
    if header is None:
        raise ValueError("AS4 SOAP envelope must contain a Header")
    security = header.find("{%s}Security" % WSSE)
    if security is None:
        raise ValueError("AS4 SOAP envelope must contain a wsse:Security header")

    bst_id = "X509-ENC-" + uuid.uuid4().hex
    bst = etree.SubElement(security, "{%s}BinarySecurityToken" % WSSE)
    bst.set("{%s}Id" % WSU, bst_id)
    bst.set("EncodingType", BST_ENCODING)
    bst.set("ValueType", X509_VALUE)
    bst.text = base64.b64encode(
        recipient_cert.public_bytes(serialization.Encoding.DER)
    ).decode("ascii")

    encrypted_data_id = "ED-" + uuid.uuid4().hex
    encrypted_key_id = "EK-" + uuid.uuid4().hex

    encrypted_data = etree.SubElement(
        security, "{%s}EncryptedData" % XENC
    )
    encrypted_data.set("{%s}Id" % WSU, encrypted_data_id)
    encrypted_data.set("Type", "http://www.w3.org/2001/04/xmlenc#Content")
    etree.SubElement(
        encrypted_data,
        "{%s}EncryptionMethod" % XENC,
        Algorithm=AES128_GCM,
    )
    encrypted_key_node = etree.SubElement(
        security, "{%s}EncryptedKey" % XENC
    )
    encrypted_key_node.set("{%s}Id" % WSU, encrypted_key_id)
    oaep = etree.SubElement(
        encrypted_key_node,
        "{%s}EncryptionMethod" % XENC,
        Algorithm=RSA_OAEP,
    )
    etree.SubElement(
        oaep, "{%s}DigestMethod" % DS,
        Algorithm="http://www.w3.org/2001/04/xmlenc#sha256",
    )
    etree.SubElement(
        oaep, "{%s}MGF" % XENC11,
        Algorithm="http://www.w3.org/2009/xmlenc11#mgf1sha256",
    )

    key_info = etree.SubElement(
        encrypted_key_node, "{%s}KeyInfo" % DS
    )
    token_ref = etree.SubElement(
        key_info, "{%s}SecurityTokenReference" % WSSE
    )
    etree.SubElement(
        token_ref, "{%s}Reference" % WSSE,
        URI="#" + bst_id,
        ValueType=X509_VALUE,
    )

    reference_list = etree.SubElement(
        encrypted_key_node, "{%s}ReferenceList" % XENC
    )
    etree.SubElement(
        reference_list, "{%s}DataReference" % XENC,
        URI="#" + encrypted_data_id,
    )

    cipher_data = etree.SubElement(
        encrypted_key_node, "{%s}CipherData" % XENC
    )
    etree.SubElement(
        cipher_data, "{%s}CipherValue" % XENC
    ).text = base64.b64encode(encrypted_key).decode("ascii")

    cipher_data = etree.SubElement(
        encrypted_data, "{%s}CipherData" % XENC
    )
    cipher_reference = etree.SubElement(
        cipher_data, "{%s}CipherReference" % XENC,
        URI=content_id,
    )

    return As4EncryptedPayload(
        soap_envelope=etree.tostring(
            root, encoding="utf-8", xml_declaration=True
        ),
        attachment=encrypted_payload,
        content_id=content_id,
    )

def extract_ap_certificate_id(certificate_pem: str | bytes) -> str:
    """Return the Peppol AP identifier from the certificate subject CNAME."""
    try:
        from cryptography import x509
        from cryptography.x509.oid import NameOID
    except ImportError as exc:
        raise RuntimeError("cryptography is required for Peppol certificate handling") from exc
    raw = certificate_pem.encode("ascii") if isinstance(certificate_pem, str) else certificate_pem
    cert = x509.load_pem_x509_certificate(raw)
    attrs = cert.subject.get_attributes_for_oid(NameOID.COMMON_NAME)
    if not attrs or not attrs[0].value.strip():
        raise ValueError("Peppol AP certificate has no Subject Common Name")
    return attrs[0].value.strip()


def require_business_level_signature(endpoint: "PeppolEndpoint") -> None:
    if endpoint.require_business_level_signature:
        raise ValueError(
            "The discovered Peppol endpoint requires a business-level signature; "
            "Tassili does not yet implement that business signature profile."
        )


def build_native_as4_mime(
    signed_soap: bytes,
    encrypted_payload: bytes,
    content_id: str = "<tassili-payload>",
    action: str = "http://docs.oasis-open.org/ebxml-msg/as4/200902/action",
) -> bytes:
    """Build an AS4 SwA multipart message using RFC 2046 CRLF framing."""
    boundary = "----tassili-" + uuid.uuid4().hex
    crlf = "\r\n"
    headers = (
        f'MIME-Version: 1.0{crlf}'
        f'Content-Type: multipart/related; type="application/soap+xml"; '
        f'start="<tassili-soap>"; start-info="application/soap+xml"; boundary="{boundary}"{crlf}'
        f'{crlf}'
    )
    soap_part = (
        f"--{boundary}{crlf}"
        f'Content-Type: application/soap+xml; charset=UTF-8; action="{action}"{crlf}'
        f'Content-Transfer-Encoding: binary{crlf}'
        f'Content-ID: <tassili-soap>{crlf}'
        f'{crlf}'
    ).encode("ascii") + signed_soap + crlf.encode("ascii")
    payload_part = (
        f"--{boundary}{crlf}"
        f'Content-Type: application/octet-stream{crlf}'
        f'Content-Transfer-Encoding: binary{crlf}'
        f'Content-ID: {content_id}{crlf}'
        f'{crlf}'
    ).encode("ascii") + encrypted_payload + crlf.encode("ascii")
    return (
        headers.encode("ascii")
        + soap_part
        + payload_part
        + f"--{boundary}--{crlf}".encode("ascii")
    )

class NativeAs4Transport:
    """Native Peppol AS4 sender using SMP discovery and Peppol PKI."""

    def __init__(self, signing_certificate: str, signing_private_key: str,
                 pki_trust_bundle: str, *, sml_domain: str | None = None,
                 country_c1: str | None = None, timeout: float = 30.0):
        self.signing_certificate = signing_certificate
        self.signing_private_key = signing_private_key
        self.pki_trust_bundle = pki_trust_bundle
        self.sml_domain = sml_domain
        self.country_c1 = country_c1
        self.timeout = timeout

    def send(self, *, document: bytes, sender_id: str, receiver_id: str,
             document_type_id: str, process_id: str) -> DeliveryResult:
        message_id = "urn:uuid:" + str(uuid.uuid4())
        try:
            sender_scheme, sender_value = sender_id.split(":", 1)
            receiver_scheme, receiver_value = receiver_id.split(":", 1)
            sender = make_participant(sender_scheme, sender_value)
            receiver = make_participant(receiver_scheme, receiver_value)
            route = PeppolRoute(sender=sender, receiver=receiver,
                                document_type_id=document_type_id, process_id=process_id)
            with open(self.pki_trust_bundle, "rb") as f:
                trust = f.read()
            signing_cert = self.signing_certificate.encode("utf-8")
            signing_key = self.signing_private_key.encode("utf-8")
            validate_x509_material(signing_cert, signing_key)
            validate_peppol_certificate(signing_cert, trust_bundle_pem=trust)
            smp = PeppolSmpClient(timeout=self.timeout)
            endpoint = smp.fetch_as4_endpoint(
                receiver, document_type_id, process_id, self.sml_domain,
                trust_bundle_pem=trust,
            )
            require_business_level_signature(endpoint)
            sender_ap_id = extract_ap_certificate_id(signing_cert)
            receiver_ap_id = extract_ap_certificate_id(endpoint.certificate.encode("utf-8"))
            sbdh = build_sbdh(document, route, country_c1=self.country_c1)
            soap = build_as4_soap_envelope(
                route, payload_content_id="cid:tassili-payload", message_id=message_id,
                initiator_ap_id=sender_ap_id, responder_ap_id=receiver_ap_id,
                service_type=endpoint.process_id_type,
                action=f"{endpoint.document_id_scheme}::{endpoint.document_type_id}",
            )
            # Peppol/eDelivery requires message signing before encryption.
            # The signature covers the original SBDH payload; encryption then
            # protects that payload without invalidating the signature.
            signed = sign_as4_soap_with_attachment(
                soap, sbdh, signing_cert, signing_key
            )
            encrypted = encrypt_as4_attachment(
                signed, sbdh, endpoint.certificate
            )
            mime = build_native_as4_mime(
                encrypted.soap_envelope, encrypted.attachment,
                action=f"{endpoint.document_id_scheme}::{endpoint.document_type_id}",
            )
            if not endpoint.address.lower().startswith("https://"):
                raise ValueError("Peppol AS4 endpoint must use HTTPS")
            host = endpoint.address.split("://", 1)[1].split("/", 1)[0]
            if ":" in host and host.rsplit(":", 1)[1] != "443":
                raise ValueError("Peppol AS4 endpoint must use TLS port 443")
            context = build_as4_tls_context()
            content_type = mime.split(b"\r\n", 2)[1].decode("ascii").split(":", 1)[1].strip()
            request = Request(endpoint.address, data=mime,
                              headers={"Content-Type": content_type, "Accept": "application/soap+xml"},
                              method="POST")
            with urlopen(request, timeout=self.timeout, context=context) as response:
                reply = response.read()
                receipt = parse_as4_receipt(reply)
                accepted = response.status in {200, 202} and receipt.is_receipt and not receipt.errors
                return DeliveryResult(
                    accepted=accepted, message_id=message_id,
                    status="accepted" if accepted else "rejected",
                    detail="native Peppol AS4 receipt received" if accepted else "; ".join(receipt.errors),
                    sent_at=_now(),
                )
        except Exception as exc:
            return DeliveryResult(False, message_id, "failed", str(exc), _now())
