from datetime import datetime, timedelta, timezone

from tassili.peppol import (
    PeppolRoute,
    build_as4_soap_envelope,
    build_sbdh,
    encrypt_as4_attachment,
    make_participant,
    sign_as4_soap_with_attachment,
    validate_peppol_certificate,
    validate_x509_material,
)


def _cert_pair():
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import rsa
    from cryptography.x509.oid import NameOID

    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "test-ap")])
    cert = (
        x509.CertificateBuilder()
        .subject_name(name).issuer_name(name).public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(datetime.now(timezone.utc) - timedelta(minutes=1))
        .not_valid_after(datetime.now(timezone.utc) + timedelta(days=30))
        .sign(key, hashes.SHA256())
    )
    return (
        cert.public_bytes(serialization.Encoding.PEM),
        key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()),
    )


def test_as4_signature_and_encryption_material():
    cert, key = _cert_pair()
    validate_x509_material(cert, key)
    validate_peppol_certificate(cert)
    sender = make_participant("0088", "9876543210982")
    route = PeppolRoute(sender=sender, receiver=sender)
    document = b'<Invoice xmlns="urn:oasis:names:specification:ubl:schema:xsd:Invoice-2"/>'
    sbdh = build_sbdh(document, route, instance_identifier="urn:test:security", country_c1="FR")
    soap = build_as4_soap_envelope(route, initiator_ap_id="POP-SENDER", responder_ap_id="POP-RECEIVER")
    signed = sign_as4_soap_with_attachment(soap, sbdh, cert, key)
    assert b"BinarySecurityToken" in signed
    assert b"Attachment-Content-Only" in signed
    encrypted = encrypt_as4_attachment(signed, sbdh, cert)
    assert encrypted.attachment != sbdh
    assert b"EncryptedKey" in encrypted.soap_envelope
    assert b"EncryptedData" in encrypted.soap_envelope
    assert b"aes128-gcm" in encrypted.soap_envelope
    assert b"rsa-oaep" in encrypted.soap_envelope
    assert encrypted.attachment != sbdh
    assert b"Attachment-Content-Only" in signed
