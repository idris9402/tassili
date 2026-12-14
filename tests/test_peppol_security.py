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
    # Verify the XML Signature cryptographically and re-check both signed digests.
    from lxml import etree
    import base64
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric import padding
    from cryptography import x509

    signed_root = etree.fromstring(signed)
    ds = "http://www.w3.org/2000/09/xmldsig#"
    sig = signed_root.find(".//{%s}Signature" % ds)
    signed_info = sig.find("{%s}SignedInfo" % ds)
    canonical = etree.tostring(signed_info, method="c14n", exclusive=True, with_comments=False)
    signature_value = base64.b64decode(sig.findtext("{%s}SignatureValue" % ds))
    x509.load_pem_x509_certificate(cert).public_key().verify(
        signature_value, canonical, padding.PKCS1v15(), hashes.SHA256()
    )
    for reference in signed_info.findall("{%s}Reference" % ds):
        uri = reference.get("URI")
        expected = reference.findtext("{%s}DigestValue" % ds)
        if uri == "cid:tassili-payload":
            actual_data = sbdh
        else:
            target = signed_root.xpath(
                "//*[@wsu:Id=$id]",
                namespaces={"wsu": "http://docs.oasis-open.org/wss/2004/01/oasis-200401-wss-wssecurity-utility-1.0.xsd"},
                id=uri[1:],
            )[0]
            actual_data = etree.tostring(target, method="c14n", exclusive=True, with_comments=False)
        digest = hashes.Hash(hashes.SHA256())
        digest.update(actual_data)
        assert base64.b64encode(digest.finalize()).decode("ascii") == expected

    encrypted = encrypt_as4_attachment(signed, sbdh, cert)
    assert encrypted.attachment != sbdh
    assert b"EncryptedKey" in encrypted.soap_envelope
    assert b"EncryptedData" in encrypted.soap_envelope
    assert b"aes128-gcm" in encrypted.soap_envelope
    assert b"rsa-oaep" in encrypted.soap_envelope
    assert b"mgf1sha256" in encrypted.soap_envelope
    assert b"CipherReference" in encrypted.soap_envelope
    assert encrypted.attachment != sbdh
    assert len(encrypted.attachment) > 12
    assert encrypted.attachment[:12] != encrypted.attachment[12:24]
    assert b"Attachment-Content-Only" in signed

    # Prove the emitted AES-GCM payload is actually decryptable with the
    # recipient private key and the XML Encryption key wrapping metadata.
    from lxml import etree
    from cryptography import x509
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import padding
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    from cryptography.hazmat.primitives import hashes

    root = etree.fromstring(encrypted.soap_envelope)
    xenc = "http://www.w3.org/2001/04/xmlenc#"
    ds = "http://www.w3.org/2000/09/xmldsig#"
    encrypted_key = root.find(".//{%s}EncryptedKey" % xenc)
    cipher_value = encrypted_key.find("{%s}CipherData/{%s}CipherValue" % (xenc, xenc))
    wrapped_key = __import__("base64").b64decode(cipher_value.text)
    private_key = serialization.load_pem_private_key(key, password=None)
    aes_key = private_key.decrypt(
        wrapped_key,
        padding.OAEP(
            mgf=padding.MGF1(algorithm=hashes.SHA256()),
            algorithm=hashes.SHA256(),
            label=None,
        ),
    )
    nonce = encrypted.attachment[:12]
    ciphertext_and_tag = encrypted.attachment[12:]
    assert AESGCM(aes_key).decrypt(nonce, ciphertext_and_tag, None) == sbdh


def test_sbdh_credit_note_document_identification():
    import xml.etree.ElementTree as ET
    from tassili.peppol import (
        PEPPOL_BILLING_CREDIT_NOTE_DOCUMENT_TYPE,
        PeppolRoute,
        build_sbdh,
        make_participant,
    )

    route = PeppolRoute(
        sender=make_participant("0088", "9876543210982"),
        receiver=make_participant("0088", "9876543210982"),
        document_type_id=PEPPOL_BILLING_CREDIT_NOTE_DOCUMENT_TYPE,
    )
    xml = ET.fromstring(build_sbdh(b'<CreditNote xmlns="urn:oasis:names:specification:ubl:schema:xsd:CreditNote-2"/>', route, "urn:test:credit-note", "FR"))
    ns = {"s": "http://www.unece.org/cefact/namespaces/StandardBusinessDocumentHeader"}
    doc = xml.find("s:StandardBusinessDocumentHeader/s:DocumentIdentification", ns)
    assert doc is not None
    assert doc.findtext("s:Standard", namespaces=ns).endswith("CreditNote-2")
    assert doc.findtext("s:Type", namespaces=ns) == "CreditNote"
    assert doc.findtext("s:TypeVersion", namespaces=ns) == "2.1"
