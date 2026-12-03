import xml.etree.ElementTree as ET
from tassili import Invoice, Party, to_ubl

def inv():
    s=Party("Seller",vat_id="FR11123456782",address="1 Rue A",postcode="75001",city="Paris",country="FR",endpoint_id="1234567890128",endpoint_scheme="0088")
    b=Party("Buyer",vat_id="FR14987654324",address="2 Rue B",postcode="69001",city="Lyon",country="FR",endpoint_id="9876543210987",endpoint_scheme="0088")
    return Invoice.from_dict({"number":"INV-1","issue_date":"2026-12-03","seller":s.__dict__,"buyer":b.__dict__,"lines":[{"description":"Service","quantity":2,"unit_price":100,"vat_rate":20}],"buyer_reference":"BR-1","payment_iban":"FR7630006000011234567890189","profile":"peppol"})
def test_peppol_ubl():
    r=ET.fromstring(to_ubl(inv())); n={"cbc":"urn:oasis:names:specification:ubl:schema:xsd:CommonBasicComponents-2","cac":"urn:oasis:names:specification:ubl:schema:xsd:CommonAggregateComponents-2"}
    assert r.find("cbc:CustomizationID",n).text.startswith("urn:cen.eu:en16931:2017#compliant#urn:fdc:peppol.eu:2017:poacc:billing:3.0")
    assert r.find("cbc:ProfileID",n).text.endswith(":billing:01:1.0")
    assert {x.attrib["schemeID"] for x in r.findall(".//cbc:EndpointID",n)}=={"0088"}
    assert r.find("cbc:BuyerReference",n).text=="BR-1"
def test_order_reference():
    x=inv(); x.buyer_reference=None; x.order_reference="PO-42"; r=ET.fromstring(to_ubl(x)); n={"cbc":"urn:oasis:names:specification:ubl:schema:xsd:CommonBasicComponents-2","cac":"urn:oasis:names:specification:ubl:schema:xsd:CommonAggregateComponents-2"}; assert r.find("cac:OrderReference/cbc:ID",n).text=="PO-42"
def test_reference_required():
    x=inv(); x.buyer_reference=None; x.order_reference=None
    try: to_ubl(x); assert False
    except ValueError as e: assert "buyer_reference or order_reference" in str(e)
