"""European invoice data model (EN 16931 business terms)."""
import re
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, ROUND_HALF_UP
from typing import List, Optional, Dict
import json

TWO = Decimal("0.01")

# Peppol BIS Billing / EN 16931 VAT category subset (UN/CEFACT 5305).
VALID_VAT_CATEGORIES = {"AE", "E", "S", "Z", "G", "O", "K", "L", "M"}

def validate_vat_category(category: str) -> str:
    value = str(category).strip().upper()
    if value not in VALID_VAT_CATEGORIES:
        raise ValueError(f"invalid VAT category code: {category}")
    return value

# UN/CEFACT 4461 D.16B payment means codes allowed by Peppol BIS Billing.
PEPPOL_INVOICE_TYPE_CODES = {
    "71", "80", "82", "84", "102", "218", "219", "326", "331", "380", "382",
    "383", "384", "386", "388", "389", "393", "395", "553", "575", "623",
    "780", "817", "870", "875", "876", "877",
}
PEPPOL_CREDIT_NOTE_TYPE_CODES = {"381", "396", "81", "83", "532"}

def is_credit_note_type(type_code: str) -> bool:
    return str(type_code).strip() in PEPPOL_CREDIT_NOTE_TYPE_CODES


EXEMPT_CATEGORIES = frozenset({"E", "AE", "K", "G", "O"})   # categories that need an exemption reason
VATEX_CATEGORY = {   # VATEX code (BT-121) -> the only VAT category (BT-118) it is valid with
    "VATEX-EU-G": "G", "VATEX-EU-O": "O", "VATEX-EU-IC": "K", "VATEX-EU-AE": "AE",
    "VATEX-EU-D": "E", "VATEX-EU-F": "E", "VATEX-EU-I": "E", "VATEX-EU-J": "E",
}
# Peppol 3.1.0 Spanish codes: "exempt" grounds -> category E, "not subject" (N1, N2) -> category O.
VATEX_CATEGORY.update({code: "E" for code in (
    "VATEX-ES-IGIC1TR", "VATEX-ES-IGIC11", "VATEX-ES-IGIC12", "VATEX-ES-IGIC13", "VATEX-ES-IGIC25",
    "VATEX-ES-IGIC47", "VATEX-ES-IGIC90", "VATEX-ES-IPSI7", "VATEX-ES-IPSI8", "VATEX-ES-IVA20",
    "VATEX-ES-IVA21", "VATEX-ES-IVA22", "VATEX-ES-IVA23/24", "VATEX-ES-IVA25", "VATEX-ES-IVA140BIS",
    "VATEX-ES-OTROS")})
VATEX_CATEGORY.update({"VATEX-ES-N1": "O", "VATEX-ES-N2": "O"})
DEFAULT_EXEMPTION_TEXT = {"AE": "Reverse charge", "K": "Intra-community supply",
                          "G": "Export outside the EU", "O": "Not subject to VAT"}


PEPPOL_ALLOWANCE_REASON_CODES = frozenset({
    "41", "42", "60", "62", "63", "64", "65", "66", "67", "68", "70", "71",
    "88", "95", "100", "102", "103", "104", "105",
})  # UNCL5189 subset allowed by Peppol BIS Billing 3.0 (document/line allowance, BT-98/BT-140)


def validate_peppol_allowance_charge_reason_codes(invoice) -> None:
    """Peppol restricts allowance reason codes to a UNCL5189 subset; charge codes are UNCL7161 (2-3 alphanumerics)."""
    for ac in list(invoice.allowances) + list(invoice.charges):
        code = ac.reason_code
        if not code:
            continue
        if ac.charge_indicator:
            if not re.fullmatch(r"[A-Z0-9]{2,3}", code):
                raise ValueError(f"charge reason_code {code!r} is not a UNCL7161 code")
        elif code not in PEPPOL_ALLOWANCE_REASON_CODES:
            raise ValueError(f"allowance reason_code {code!r} is not allowed by Peppol (UNCL5189 subset)")


def validate_vat_category_o_identifiers(invoice) -> None:
    """EN 16931 BR-O-02/03/04: with VAT category O no seller or buyer VAT identifier may be present."""
    cats = {ln.vat_category for ln in invoice.lines}
    cats.update(ac.vat_category for ac in list(invoice.allowances) + list(invoice.charges))
    if "O" in cats and (invoice.seller.vat_id or invoice.buyer.vat_id):
        raise ValueError("VAT category O (not subject to VAT) forbids seller and buyer VAT identifiers (BR-O-02..04)")
    if not (invoice.seller.vat_id or invoice.seller.siren):
        raise ValueError("seller needs a VAT identifier or legal registration identifier (BR-CO-26)")


def validate_peppol_type_code_countries(invoice) -> None:
    """Peppol rule P0112 (release 3.0.22): 384 only DE/DE or SK/SK; 326 and 389 only DE/DE."""
    code = str(getattr(invoice, "type_code", "") or "")
    pair = (invoice.seller.country, invoice.buyer.country)
    if code in {"326", "389"} and pair != ("DE", "DE"):
        raise ValueError(f"Peppol invoice type code {code} is only allowed between two German parties (PEPPOL-EN16931-P0112)")
    if code == "384" and pair not in {("DE", "DE"), ("SK", "SK")}:
        raise ValueError("Peppol invoice type code 384 is only allowed between two German or two Slovak parties (PEPPOL-EN16931-P0112)")


def validate_peppol_type_code(type_code: str) -> str:
    value = str(type_code).strip()
    if value not in PEPPOL_INVOICE_TYPE_CODES and value not in PEPPOL_CREDIT_NOTE_TYPE_CODES:
        raise ValueError(f"invalid Peppol invoice type code: {type_code}")
    return value

VALID_PAYMENT_MEANS_CODES = {
    "1", "2", "3", "4", "5", "6", "7", "8", "9", "10", "11", "12", "13", "14",
    "15", "16", "17", "18", "19", "20", "21", "22", "23", "24", "25", "26", "27",
    "28", "29", "30", "31", "32", "33", "34", "35", "36", "37", "38", "39", "40",
    "41", "42", "43", "44", "45", "46", "47", "48", "49", "50", "51", "52", "53",
    "54", "55", "56", "57", "58", "59", "60", "61", "62", "63", "64", "65", "66",
    "67", "68", "69", "70", "74", "75", "76", "77", "78", "91", "92", "93", "94",
    "95", "96", "97", "98", "ZZZ",
}

def validate_payment_means_code(code: str) -> str:
    value = str(code).strip().upper()
    if value not in VALID_PAYMENT_MEANS_CODES:
        raise ValueError(f"invalid payment means code: {code}")
    return value


# Peppol ISO 3166-1 alpha-2 country codelist (OpenPeppol billing release).
VALID_COUNTRY_CODES = {
    "1A", "AD", "AE", "AF", "AG", "AI", "AL", "AM", "AO", "AQ", "AR", "AS", "AT", "AU", "AW", "AX", "AZ", "BA", "BB", "BD", "BE", "BF", "BG", "BH", "BI", "BJ", "BL", "BM", "BN", "BO", "BQ", "BR", "BS", "BT", "BV", "BW", "BY", "BZ", "CA", "CC", "CD", "CF", "CG", "CH", "CI", "CK", "CL", "CM", "CN", "CO", "CR", "CU", "CV", "CW", "CX", "CY", "CZ", "DE", "DJ", "DK", "DM", "DO", "DZ", "EC", "EE", "EG", "EH", "ER", "ES", "ET", "FI", "FJ", "FK", "FM", "FO", "FR", "GA", "GB", "GD", "GE", "GF", "GG", "GH", "GI", "GL", "GM", "GN", "GP", "GQ", "GR", "GS", "GT", "GU", "GW", "GY", "HK", "HM", "HN", "HR", "HT", "HU", "ID", "IE", "IL", "IM", "IN", "IO", "IQ", "IR", "IS", "IT", "JE", "JM", "JO", "JP", "KE", "KG", "KH", "KI", "KM", "KN", "KP", "KR", "KW", "KY", "KZ", "LA", "LB", "LC", "LI", "LK", "LR", "LS", "LT", "LU", "LV", "LY", "MA", "MC", "MD", "ME", "MF", "MG", "MH", "MK", "ML", "MM", "MN", "MO", "MP", "MQ", "MR", "MS", "MT", "MU", "MV", "MW", "MX", "MY", "MZ", "NA", "NC", "NE", "NF", "NG", "NI", "NL", "NO", "NP", "NR", "NU", "NZ", "OM", "PA", "PE", "PF", "PG", "PH", "PK", "PL", "PM", "PN", "PR", "PS", "PT", "PW", "PY", "QA", "RE", "RO", "RS", "RU", "RW", "SA", "SB", "SC", "SD", "SE", "SG", "SH", "SI", "SJ", "SK", "SL", "SM", "SN", "SO", "SR", "SS", "ST", "SV", "SX", "SY", "SZ", "TC", "TD", "TF", "TG", "TH", "TJ", "TK", "TL", "TM", "TN", "TO", "TR", "TT", "TV", "TW", "TZ", "UA", "UG", "UM", "US", "UY", "UZ", "VA", "VC", "VE", "VG", "VI", "VN", "VU", "WF", "WS", "XI", "YE", "YT", "ZA", "ZM", "ZW",
}

def validate_country_code(code: str) -> str:
    value = str(code).strip().upper()
    if value not in VALID_COUNTRY_CODES:
        raise ValueError(f"invalid country code: {code}")
    return value


def validate_peppol_vat_id(vat_id: str) -> str:
    """Validate the country prefix required by EN 16931/Peppol VAT identifiers."""
    value = str(vat_id).strip().upper()
    if len(value) < 3 or not value[:2].isalpha():
        raise ValueError("VAT identifier must start with a country prefix")
    prefix = value[:2]
    if prefix == "EL":
        return value
    if prefix not in VALID_COUNTRY_CODES:
        raise ValueError("VAT identifier has an invalid country prefix")
    digits = value[2:]
    if prefix == "BE":  # PEPPOL-COMMON-R062: 10 digits, leading 0 or 1, mod-97 check on the last two
        if not (digits.isdigit() and len(digits) == 10 and digits[0] in "01"
                and 97 - int(digits[:8]) % 97 == int(digits[8:])):
            raise ValueError("invalid Belgian VAT number (PEPPOL-COMMON-R062)")
    elif prefix == "LU":  # PEPPOL-COMMON-R058: 8 digits, last two = first six mod 89
        if not (digits.isdigit() and len(digits) == 8 and int(digits[:6]) % 89 == int(digits[6:])):
            raise ValueError("invalid Luxembourg VAT number (PEPPOL-COMMON-R058)")
    return value

# Peppol CEF Electronic Address Scheme (EAS) codelist.
VALID_EAS_SCHEMES = {
    "0002", "0007", "0009", "0037", "0060", "0088", "0096", "0097", "0106",
    "0130", "0135", "0142", "0147", "0151", "0154", "0158", "0170", "0177",
    "0183", "0184", "0188", "0190", "0191", "0192", "0193", "0194", "0195",
    "0196", "0198", "0199", "0200", "0201", "0202", "0203", "0204", "0205",
    "0208", "0209", "0210", "0211", "0212", "0213", "0215", "0216", "0217",
    "0218", "0221", "0225", "0230", "0235", "0240", "0242", "0244", "0245",
    "0246", "0248", "9910", "9913", "9914", "9915", "9918", "9919", "9920",
    "9922", "9923", "9924", "9925", "9926", "9927", "9928", "9929", "9930",
    "9931", "9932", "9933", "9934", "9935", "9936", "9937", "9938", "9939",
    "9940", "9941", "9942", "9943", "9944", "9945", "9946", "9947", "9948",
    "9949", "9950", "9951", "9952", "9953", "9957", "9959", "9960", "AN", "AQ",
    "AS", "AU", "EM",
}

def validate_eas_scheme(scheme: str) -> str:
    value = str(scheme).strip().upper()
    if value not in VALID_EAS_SCHEMES:
        raise ValueError(f"invalid EAS scheme: {scheme}")
    return value

def validate_peppol_scheme_identifier(identifier: str, scheme: str) -> str:
    """Validate common Peppol identifier formats for schemes with structural rules."""
    value = str(identifier).strip()
    scheme_value = validate_eas_scheme(scheme)
    if scheme_value == "0208":
        if not value.isdigit() or len(value) != 10 or value[0] not in "01":
            raise ValueError("invalid Belgian enterprise number for scheme 0208")
        if int(value[:8]) == 0:
            raise ValueError("invalid Belgian enterprise number for scheme 0208")
        check = 97 - (int(value[:8]) % 97)
        if check != int(value[8:]):
            raise ValueError("invalid Belgian enterprise number for scheme 0208")
    elif scheme_value == "0217":
        if not value.isdigit() or len(value) != 12:
            raise ValueError("invalid Dutch Chamber of Commerce establishment number for scheme 0217")
    elif scheme_value == "0096":
        if not value.isdigit() or len(value) != 10:
            raise ValueError("invalid Danish chamber of commerce number for scheme 0096")
    elif scheme_value == "0198":
        if not (len(value) == 10 and value.startswith("DK") and value[2:].isdigit()):
            raise ValueError("invalid Danish ERSTORG number for scheme 0198")
    elif scheme_value == "0106":
        if not value.isdigit() or len(value) != 8:
            raise ValueError("invalid Dutch Chamber of Commerce number for scheme 0106")
    elif scheme_value == "0190":
        if not value.isdigit() or len(value) != 20:
            raise ValueError("invalid Dutch organization identification number for scheme 0190")
    elif scheme_value == "9944":
        if not (len(value) == 14 and value.startswith("NL") and value[2:11].isdigit() and value[11] == "B" and value[12:].isdigit()):
            raise ValueError("invalid Dutch VAT number for scheme 9944")
    elif scheme_value == "0192":
        if not value.isdigit() or len(value) != 9:
            raise ValueError("invalid Norwegian organization number for scheme 0192")
        weights = (3, 2, 7, 6, 5, 4, 3, 2)
        total = sum(int(d) * w for d, w in zip(value[:8], weights))
        remainder = 11 - (total % 11)
        check = 0 if remainder == 11 else remainder
        if check == 10 or check != int(value[8]):
            raise ValueError("invalid Norwegian organization number for scheme 0192")
    elif scheme_value == "0184":
        value = value[2:] if value.upper().startswith("DK") else value
        if not value.isdigit() or len(value) != 8:
            raise ValueError("invalid Danish CVR number for scheme 0184")
    elif scheme_value == "0007":
        if not value.isdigit() or len(value) != 10:
            raise ValueError("invalid Swedish organization number for scheme 0007")
        total = 0
        for index, digit in enumerate(value[:-1]):
            n = int(digit) * (2 if index % 2 == 0 else 1)
            total += n // 10 + n % 10
        check = (10 - total % 10) % 10
        if check != int(value[-1]):
            raise ValueError("invalid Swedish organization number for scheme 0007")
    return value


def validate_eas_endpoint(endpoint_id: str, scheme: str) -> str:
    """Validate an electronic address value for its EAS scheme.

    Peppol requires GLN values (scheme 0088) to be 13 digits with a valid
    GS1 modulo-10 check digit.
    """
    value = str(endpoint_id).strip()
    scheme_value = validate_eas_scheme(scheme)
    if scheme_value in {"0007", "0096", "0106", "0184", "0190", "0192", "0198", "0208", "0217", "9944"}:
        return validate_peppol_scheme_identifier(value, scheme_value)
    if scheme_value == "0088":
        if not value.isdigit() or len(value) != 13:
            raise ValueError("invalid GLN for EAS scheme 0088")
        total = 0
        for index, digit in enumerate(reversed(value[:-1])):
            n = int(digit)
            total += n * (3 if index % 2 == 0 else 1)
        check_digit = (10 - total % 10) % 10
        if check_digit != int(value[-1]):
            raise ValueError("invalid GLN for EAS scheme 0088")
    return value



# Peppol ISO 4217 currency codelist (OpenPeppol billing release).
VALID_UNIT_CODES = ['10','11','13','14','15','1I','20','21','22','23','24','25','27','28','2A','2B','2C','2G','2H','2I','2J','2K','2L','2M','2N','2P','2Q','2R','2U','2X','2Y','2Z','33','34','35','37','38','3B','3C','40','41','4C','4G','4H','4K','4L','4M','4N','4O','4P','4Q','4R','4T','4U','4W','4X','56','57','58','59','5A','5B','5E','5J','60','61','74','77','80','81','85','87','89','91','A10','A11','A12','A13','A14','A15','A16','A17','A18','A19','A2','A20','A21','A22','A23','A24','A26','A27','A28','A29','A3','A30','A31','A32','A33','A34','A35','A36','A37','A38','A39','A4','A40','A41','A42','A43','A44','A45','A47','A48','A49','A5','A53','A54','A55','A56','A59','A6','A68','A69','A7','A70','A71','A73','A74','A75','A76','A8','A84','A85','A86','A87','A88','A89','A9','A90','A91','A93','A94','A95','A96','A97','A98','A99','AA','AB','ACR','ACT','AD','AE','AH','AI','AK','AL','AMH','AMP','ANN','APZ','AQ','AS','ASM','ASU','ATM','AWG','AY','AZ','B1','B10','B11','B12','B13','B14','B15','B16','B17','B18','B19','B20','B21','B22','B23','B24','B25','B26','B27','B28','B29','B3','B30','B31','B32','B33','B34','B35','B4','B41','B42','B43','B44','B45','B46','B47','B48','B49','B50','B52','B53','B54','B55','B56','B57','B58','B59','B60','B61','B62','B63','B64','B66','B67','B68','B69','B7','B70','B71','B72','B73','B74','B75','B76','B77','B78','B79','B8','B80','B81','B82','B83','B84','B85','B86','B87','B88','B89','B90','B91','B92','B93','B94','B95','B96','B97','B98','B99','BAR','BB','BFT','BHP','BIL','BLD','BLL','BP','BPM','BQL','BTU','BUA','BUI','C0','C10','C11','C12','C13','C14','C15','C16','C17','C18','C19','C20','C21','C22','C23','C24','C25','C26','C27','C28','C29','C3','C30','C31','C32','C33','C34','C35','C36','C37','C38','C39','C40','C41','C42','C43','C44','C45','C46','C47','C48','C49','C50','C51','C52','C53','C54','C55','C56','C57','C58','C59','C60','C61','C62','C63','C64','C65','C66','C67','C68','C69','C7','C70','C71','C72','C73','C74','C75','C76','C78','C79','C8','C80','C81','C82','C83','C84','C85','C86','C87','C88','C89','C9','C90','C91','C92','C93','C94','C95','C96','C97','C99','CCT','CDL','CEL','CEN','CG','CGM','CKG','CLF','CLT','CMK','CMQ','CMT','CNP','CNT','COU','CTG','CTM','CTN','CUR','CWA','CWI','D03','D04','D1','D10','D11','D12','D13','D15','D16','D17','D18','D19','D2','D20','D21','D22','D23','D24','D25','D26','D27','D29','D30','D31','D32','D33','D34','D36','D41','D42','D43','D44','D45','D46','D47','D48','D49','D5','D50','D51','D52','D53','D54','D55','D56','D57','D58','D59','D6','D60','D61','D62','D63','D65','D68','D69','D73','D74','D77','D78','D80','D81','D82','D83','D85','D86','D87','D88','D89','D91','D93','D94','D95','DAA','DAD','DAY','DB','DBM','DBW','DD','DEC','DG','DJ','DLT','DMA','DMK','DMO','DMQ','DMT','DN','DPC','DPR','DPT','DRA','DRI','DRL','DT','DTN','DWT','DZN','DZP','E01','E07','E08','E09','E10','E12','E14','E15','E16','E17','E18','E19','E20','E21','E22','E23','E25','E27','E28','E30','E31','E32','E33','E34','E35','E36','E37','E38','E39','E4','E40','E41','E42','E43','E44','E45','E46','E47','E48','E49','E50','E51','E52','E53','E54','E55','E56','E57','E58','E59','E60','E61','E62','E63','E64','E65','E66','E67','E68','E69','E70','E71','E72','E73','E74','E75','E76','E77','E78','E79','E80','E81','E82','E83','E84','E85','E86','E87','E88','E89','E90','E91','E92','E93','E94','E95','E96','E97','E98','E99','EA','EB','EQ','F01','F02','F03','F04','F05','F06','F07','F08','F10','F11','F12','F13','F14','F15','F16','F17','F18','F19','F20','F21','F22','F23','F24','F25','F26','F27','F28','F29','F30','F31','F32','F33','F34','F35','F36','F37','F38','F39','F40','F41','F42','F43','F44','F45','F46','F47','F48','F49','F50','F51','F52','F53','F54','F55','F56','F57','F58','F59','F60','F61','F62','F63','F64','F65','F66','F67','F68','F69','F70','F71','F72','F73','F74','F75','F76','F77','F78','F79','F80','F81','F82','F83','F84','F85','F86','F87','F88','F89','F90','F91','F92','F93','F94','F95','F96','F97','F98','F99','FAH','FAR','FBM','FC','FF','FH','FIT','FL','FNU','FOT','FP','FR','FS','FTK','FTQ','G01','G04','G05','G06','G08','G09','G10','G11','G12','G13','G14','G15','G16','G17','G18','G19','G2','G20','G21','G23','G24','G25','G26','G27','G28','G29','G3','G30','G31','G32','G33','G34','G35','G36','G37','G38','G39','G40','G41','G42','G43','G44','G45','G46','G47','G48','G49','G50','G51','G52','G53','G54','G55','G56','G57','G58','G59','G60','G61','G62','G63','G64','G65','G66','G67','G68','G69','G70','G71','G72','G73','G74','G75','G76','G77','G78','G79','G80','G81','G82','G83','G84','G85','G86','G87','G88','G89','G90','G91','G92','G93','G94','G95','G96','G97','G98','G99','GB','GBQ','GDW','GE','GF','GFI','GGR','GIA','GIC','GII','GIP','GJ','GL','GLD','GLI','GLL','GM','GO','GP','GQ','GRM','GRN','GRO','GV','GWH','H03','H04','H05','H06','H07','H08','H09','H10','H11','H12','H13','H14','H15','H16','H18','H19','H20','H21','H22','H23','H24','H25','H26','H27','H28','H29','H30','H31','H32','H33','H34','H35','H36','H37','H38','H39','H40','H41','H42','H43','H44','H45','H46','H47','H48','H49','H50','H51','H52','H53','H54','H55','H56','H57','H58','H59','H60','H61','H62','H63','H64','H65','H66','H67','H68','H69','H70','H71','H72','H73','H74','H75','H76','H77','H79','H80','H81','H82','H83','H84','H85','H87','H88','H89','H90','H91','H92','H93','H94','H95','H96','H98','H99','HA','HAD','HBA','HBX','HC','HDW','HEA','HGM','HH','HIU','HKM','HLT','HM','HMO','HMQ','HMT','HPA','HTZ','HUR','HWE','IA','IE','INH','INK','INQ','ISD','IU','IUG','IV','J10','J12','J13','J14','J15','J16','J17','J18','J19','J2','J20','J21','J22','J23','J24','J25','J26','J27','J28','J29','J30','J31','J32','J33','J34','J35','J36','J38','J39','J40','J41','J42','J43','J44','J45','J46','J47','J48','J49','J50','J51','J52','J53','J54','J55','J56','J57','J58','J59','J60','J61','J62','J63','J64','J65','J66','J67','J68','J69','J70','J71','J72','J73','J74','J75','J76','J78','J79','J81','J82','J83','J84','J85','J87','J90','J91','J92','J93','J95','J96','J97','J98','J99','JE','JK','JM','JNT','JOU','JPS','JWL','K1','K10','K11','K12','K13','K14','K15','K16','K17','K18','K19','K2','K20','K21','K22','K23','K26','K27','K28','K3','K30','K31','K32','K33','K34','K35','K36','K37','K38','K39','K40','K41','K42','K43','K45','K46','K47','K48','K49','K50','K51','K52','K53','K54','K55','K58','K59','K6','K60','K61','K62','K63','K64','K65','K66','K67','K68','K69','K70','K71','K73','K74','K75','K76','K77','K78','K79','K80','K81','K82','K83','K84','K85','K86','K87','K88','K89','K90','K91','K92','K93','K94','K95','K96','K97','K98','K99','KA','KAT','KB','KBA','KCC','KDW','KEL','KGM','KGS','KHY','KHZ','KI','KIC','KIP','KJ','KJO','KL','KLK','KLX','KMA','KMH','KMK','KMQ','KMT','KNI','KNM','KNS','KNT','KO','KPA','KPH','KPO','KPP','KR','KSD','KSH','KT','KTN','KUR','KVA','KVR','KVT','KW','KWH','KWN','KWO','KWS','KWT','KWY','KX','L10','L11','L12','L13','L14','L15','L16','L17','L18','L19','L2','L20','L21','L23','L24','L25','L26','L27','L28','L29','L30','L31','L32','L33','L34','L35','L36','L37','L38','L39','L40','L41','L42','L43','L44','L45','L46','L47','L48','L49','L50','L51','L52','L53','L54','L55','L56','L57','L58','L59','L60','L63','L64','L65','L66','L67','L68','L69','L70','L71','L72','L73','L74','L75','L76','L77','L78','L79','L80','L81','L82','L83','L84','L85','L86','L87','L88','L89','L90','L91','L92','L93','L94','L95','L96','L98','L99','LA','LAC','LBR','LBT','LD','LEF','LF','LH','LK','LM','LN','LO','LP','LPA','LR','LS','LTN','LTR','LUB','LUM','LUX','LY','M1','M10','M11','M12','M13','M14','M15','M16','M17','M18','M19','M20','M21','M22','M23','M24','M25','M26','M27','M29','M30','M31','M32','M33','M34','M35','M36','M37','M38','M39','M4','M40','M41','M42','M43','M44','M45','M46','M47','M48','M49','M5','M50','M51','M52','M53','M55','M56','M57','M58','M59','M60','M61','M62','M63','M64','M65','M66','M67','M68','M69','M7','M70','M71','M72','M73','M74','M75','M76','M77','M78','M79','M80','M81','M82','M83','M84','M85','M86','M87','M88','M89','M9','M90','M91','M92','M93','M94','M95','M96','M97','M98','M99','MAH','MAL','MAM','MAR','MAW','MBE','MBF','MBR','MC','MCU','MD','MGM','MHZ','MIK','MIL','MIN','MIO','MIU','MKD','MKM','MKW','MLD','MLT','MMK','MMQ','MMT','MND','MNJ','MON','MPA','MQD','MQH','MQM','MQS','MQW','MRD','MRM','MRW','MSK','MTK','MTQ','MTR','MTS','MTZ','MVA','MWH','N1','N10','N11','N12','N13','N14','N15','N16','N17','N18','N19','N20','N21','N22','N23','N24','N25','N26','N27','N28','N29','N3','N30','N31','N32','N33','N34','N35','N36','N37','N38','N39','N40','N41','N42','N43','N44','N45','N46','N47','N48','N49','N50','N51','N52','N53','N54','N55','N56','N57','N58','N59','N60','N61','N62','N63','N64','N65','N66','N67','N68','N69','N70','N71','N72','N73','N74','N75','N76','N77','N78','N79','N80','N81','N82','N83','N84','N85','N86','N87','N88','N89','N90','N91','N92','N93','N94','N95','N96','N97','N98','N99','NA','NAR','NCL','NEW','NF','NIL','NIU','NL','NM3','NMI','NMP','NPT','NT','NTU','NU','NX','OA','ODE','ODG','ODK','ODM','OHM','ON','ONZ','OPM','OT','OZA','OZI','P1','P10','P11','P12','P13','P14','P15','P16','P17','P18','P19','P2','P20','P21','P22','P23','P24','P25','P26','P27','P28','P29','P30','P31','P32','P33','P34','P35','P36','P37','P38','P39','P40','P41','P42','P43','P44','P45','P46','P47','P48','P49','P5','P50','P51','P52','P53','P54','P55','P56','P57','P58','P59','P60','P61','P62','P63','P64','P65','P66','P67','P68','P69','P70','P71','P72','P73','P74','P75','P76','P77','P78','P79','P80','P81','P82','P83','P84','P85','P86','P87','P88','P89','P90','P91','P92','P93','P94','P95','P96','P97','P98','P99','PAL','PD','PFL','PGL','PI','PLA','PO','PQ','PR','PS','PTD','PTI','PTL','PTN','Q10','Q11','Q12','Q13','Q14','Q15','Q16','Q17','Q18','Q19','Q20','Q21','Q22','Q23','Q24','Q25','Q26','Q27','Q28','Q29','Q3','Q30','Q31','Q32','Q33','Q34','Q35','Q36','Q37','Q38','Q39','Q40','Q41','Q42','QA','QAN','QB','QR','QTD','QTI','QTL','QTR','R1','R9','RH','RM','ROM','RP','RPM','RPS','RT','S3','S4','SAN','SCO','SCR','SEC','SET','SG','SIE','SM3','SMI','SQ','SQR','SR','STC','STI','STK','STL','STN','STW','SW','SX','SYR','T0','T3','TAH','TAN','TI','TIC','TIP','TKM','TMS','TNE','TP','TPI','TPR','TQD','TRL','TST','TTS','U1','U2','UB','UC','VA','VLT','VP','W2','WA','WB','WCD','WE','WEB','WEE','WG','WHR','WM','WSD','WTT','X1','X1A','X1B','X1D','X1F','X1G','X1W','X2C','X3A','X3H','X43','X44','X4A','X4B','X4C','X4D','X4F','X4G','X4H','X5H','X5L','X5M','X6H','X6P','X7A','X7B','X8A','X8B','X8C','XAA','XAB','XAC','XAD','XAE','XAF','XAG','XAH','XAI','XAJ','XAL','XAM','XAP','XAT','XAV','XB4','XBA','XBB','XBC','XBD','XBE','XBF','XBG','XBH','XBI','XBJ','XBK','XBL','XBM','XBN','XBO','XBP','XBQ','XBR','XBS','XBT','XBU','XBV','XBW','XBX','XBY','XBZ','XCA','XCB','XCC','XCD','XCE','XCF','XCG','XCH','XCI','XCJ','XCK','XCL','XCM','XCN','XCO','XCP','XCQ','XCR','XCS','XCT','XCU','XCV','XCW','XCX','XCY','XCZ','XDA','XDB','XDC','XDG','XDH','XDI','XDJ','XDK','XDL','XDM','XDN','XDP','XDR','XDS','XDT','XDU','XDV','XDW','XDX','XDY','XEC','XED','XEE','XEF','XEG','XEH','XEI','XEN','XFB','XFC','XFD','XFE','XFI','XFL','XFO','XFP','XFR','XFT','XFW','XFX','XGB','XGI','XGL','XGR','XGU','XGY','XGZ','XHA','XHB','XHC','XHG','XHN','XHR','XIA','XIB','XIC','XID','XIE','XIF','XIG','XIH','XIK','XIL','XIN','XIZ','XJB','XJC','XJG','XJR','XJT','XJY','XKG','XKI','XLE','XLG','XLT','XLU','XLV','XLZ','XMA','XMB','XMC','XME','XMR','XMS','XMT','XMW','XMX','XNA','XNE','XNF','XNG','XNS','XNT','XNU','XNV','XO1','XO2','XO3','XO4','XO5','XO6','XO7','XO8','XO9','XOA','XOB','XOC','XOD','XOE','XOF','XOG','XOH','XOI','XOJ','XOK','XOL','XOM','XON','XOP','XOQ','XOR','XOS','XOT','XOU','XOV','XOW','XOX','XOY','XOZ','XP1','XP2','XP3','XP4','XPA','XPB','XPC','XPD','XPE','XPF','XPG','XPH','XPI','XPJ','XPK','XPL','XPN','XPO','XPP','XPR','XPT','XPU','XPV','XPX','XPY','XPZ','XQA','XQB','XQC','XQD','XQF','XQG','XQH','XQJ','XQK','XQL','XQM','XQN','XQP','XQQ','XQR','XQS','XRD','XRG','XRJ','XRK','XRL','XRO','XRT','XRZ','XSA','XSB','XSC','XSD','XSE','XSH','XSI','XSK','XSL','XSM','XSO','XSP','XSS','XST','XSU','XSV','XSW','XSX','XSY','XSZ','XT1','XTB','XTC','XTD','XTE','XTG','XTI','XTK','XTL','XTN','XTO','XTR','XTS','XTT','XTU','XTV','XTW','XTY','XTZ','XUC','XUN','XVA','XVG','XVI','XVK','XVL','XVN','XVO','XVP','XVQ','XVR','XVS','XVY','XWA','XWB','XWC','XWD','XWF','XWG','XWH','XWJ','XWK','XWL','XWM','XWN','XWP','XWQ','XWR','XWS','XWT','XWU','XWV','XWW','XWX','XWY','XWZ','XXA','XXB','XXC','XXD','XXF','XXG','XXH','XXJ','XXK','XYA','XYB','XYC','XYD','XYF','XYG','XYH','XYJ','XYK','XYL','XYM','XYN','XYP','XYQ','XYR','XYS','XYT','XYV','XYW','XYX','XYY','XYZ','XZA','XZB','XZC','XZD','XZF','XZG','XZH','XZJ','XZK','XZL','XZM','XZN','XZP','XZQ','XZR','XZS','XZT','XZU','XZV','XZW','XZX','XZY','XZZ','YDK','YDQ','YRD','Z11','Z9','ZP','ZZ']



def validate_unit_code(code: str) -> str:
    value = str(code).strip().upper()
    if value not in VALID_UNIT_CODES:
        raise ValueError(f"invalid unit code: {code}")
    return value

VALID_CURRENCY_CODES = {
    "AED", "AFN", "ALL", "AMD", "AOA", "ARS", "AUD", "AWG", "AZN", "BAM", "BBD", "BDT", "BHD", "BIF", "BMD", "BND", "BOB", "BOV", "BRL", "BSD", "BTN", "BWP", "BYN", "BZD", "CAD", "CDF", "CHE", "CHF", "CHW", "CLF", "CLP", "CNH", "CNY", "COP", "COU", "CRC", "CUP", "CVE", "CZK", "DJF", "DKK", "DOP", "DZD", "EGP", "ERN", "ETB", "EUR", "FJD", "FKP", "GBP", "GEL", "GHS", "GIP", "GMD", "GNF", "GTQ", "GYD", "HKD", "HNL", "HTG", "HUF", "IDR", "ILS", "INR", "IQD", "IRR", "ISK", "JMD", "JOD", "JPY", "KES", "KGS", "KHR", "KMF", "KPW", "KRW", "KWD", "KYD", "KZT", "LAK", "LBP", "LKR", "LRD", "LSL", "LYD", "MAD", "MDL", "MGA", "MKD", "MMK", "MNT", "MOP", "MRU", "MUR", "MVR", "MWK", "MXN", "MXV", "MYR", "MZN", "NAD", "NGN", "NIO", "NOK", "NPR", "NZD", "OMR", "PAB", "PEN", "PGK", "PHP", "PKR", "PLN", "PYG", "QAR", "RON", "RSD", "RUB", "RWF", "SAR", "SBD", "SCR", "SDG", "SEK", "SGD", "SHP", "SLE", "SOS", "SRD", "SSP", "STN", "SVC", "SYP", "SZL", "THB", "TJS", "TMT", "TND", "TOP", "TRY", "TTD", "TWD", "TZS", "UAH", "UGX", "USD", "USN", "UYI", "UYU", "UYW", "UZS", "VED", "VES", "VND", "VUV", "WST", "XAF", "XAG", "XAU", "XBA", "XBB", "XBC", "XBD", "XCD", "XCG", "XDR", "XOF", "XPD", "XPF", "XPT", "XSU", "XTS", "XUA", "XXX", "YER", "ZAR", "ZMW", "ZWG",
}

def validate_currency_code(code: str) -> str:
    value = str(code).strip().upper()
    if value not in VALID_CURRENCY_CODES:
        raise ValueError(f"invalid currency code: {code}")
    return value



def money(x) -> Decimal:
    return Decimal(str(x)).quantize(TWO, rounding=ROUND_HALF_UP)


@dataclass
class Party:
    name: str
    siren: Optional[str] = None
    siret: Optional[str] = None
    vat_id: Optional[str] = None
    tax_registration_identifier: Optional[str] = None
    address: str = ""
    postcode: str = ""
    city: str = ""
    country: str = "FR"
    email: Optional[str] = None
    endpoint_id: Optional[str] = None
    endpoint_scheme: Optional[str] = None



@dataclass
class AllowanceCharge:
    amount: Decimal
    charge_indicator: bool
    base_amount: Optional[Decimal] = None
    percentage: Optional[Decimal] = None
    vat_rate: Decimal = Decimal("20")
    vat_category: str = "S"
    reason: Optional[str] = None
    reason_code: Optional[str] = None

    def __post_init__(self):
        self.amount = money(self.amount)
        if self.amount < 0:
            raise ValueError("allowance/charge amount must not be negative")
        if not isinstance(self.charge_indicator, bool):
            raise ValueError("charge_indicator must be a boolean")
        if (self.base_amount is None) != (self.percentage is None):
            raise ValueError("base_amount and percentage must be provided together")
        if self.base_amount is not None:
            self.base_amount = money(self.base_amount)
            if self.base_amount <= 0:
                raise ValueError("allowance/charge base_amount must be greater than zero")
            self.percentage = Decimal(self.percentage)
            if self.percentage < 0:
                raise ValueError("allowance/charge percentage must not be negative")
            if abs(self.amount - self.base_amount * self.percentage / 100) > Decimal("0.02"):
                raise ValueError("allowance/charge amount must equal base amount * percentage/100")
        self.vat_rate = Decimal(self.vat_rate)
        if self.vat_rate < 0:
            raise ValueError("allowance/charge vat_rate must not be negative")
        self.vat_category = validate_vat_category(self.vat_category)
        if self.vat_category == "S" and self.vat_rate <= 0:
            raise ValueError("VAT category S must have a positive VAT rate")
        if self.vat_category in {"E", "G", "K", "AE", "L", "M", "Z", "O"} and self.vat_rate != 0:
            raise ValueError(f"VAT category {self.vat_category} must have a zero VAT rate")
        if self.reason is None or not str(self.reason).strip():
            raise ValueError("allowance/charge reason is required")
        self.reason = str(self.reason).strip()
        if self.reason_code is not None:
            self.reason_code = str(self.reason_code).strip().upper()
            if not self.reason_code:
                raise ValueError("allowance/charge reason_code must not be empty")

    @property
    def signed_amount(self):
        return self.amount if self.charge_indicator else -self.amount


@dataclass
class Line:
    description: str
    quantity: Decimal
    unit_price: Decimal
    vat_rate: Decimal = Decimal("20")
    unit: str = "C62"
    price_base_quantity: Optional[Decimal] = None
    price_base_unit: Optional[str] = None
    gross_price: Optional[Decimal] = None
    vat_category: str = "S"
    allowances: List[AllowanceCharge] = None
    charges: List[AllowanceCharge] = None
    item_classification_code: Optional[str] = None
    item_classification_scheme: Optional[str] = None
    item_classification_version: Optional[str] = None

    def __post_init__(self):
        if not str(self.description).strip():
            raise ValueError("line description must not be empty")
        if self.item_classification_code is not None:
            self.item_classification_code = str(self.item_classification_code).strip()
            if not self.item_classification_code:
                raise ValueError("item_classification_code must not be empty")
        if self.item_classification_scheme is not None:
            self.item_classification_scheme = str(self.item_classification_scheme).strip().upper()
            if not self.item_classification_scheme:
                raise ValueError("item_classification_scheme must not be empty")
        if self.item_classification_version is not None:
            self.item_classification_version = str(self.item_classification_version).strip()
            if not self.item_classification_version:
                raise ValueError("item_classification_version must not be empty")
        self.unit_price = Decimal(self.unit_price)
        if self.unit_price < 0:
            raise ValueError("unit_price must not be negative")
        if self.gross_price is not None and Decimal(self.gross_price) < 0:
            raise ValueError("gross_price must not be negative")
        self.allowances = list(self.allowances or [])
        self.charges = list(self.charges or [])
        if any(ac.charge_indicator for ac in self.allowances):
            raise ValueError("line allowances must have charge_indicator=false")
        if any(not ac.charge_indicator for ac in self.charges):
            raise ValueError("line charges must have charge_indicator=true")
        line_category = validate_vat_category(self.vat_category)
        line_rate = Decimal(self.vat_rate)
        if line_category == "O" and line_rate != 0:
            raise ValueError("VAT category O must have a zero VAT rate")
        if line_category in {"G", "Z"} and line_rate != 0:
            raise ValueError(f"VAT category {line_category} must have a zero VAT rate")
        if line_category == "S" and line_rate <= 0:
            raise ValueError("VAT category S must have a positive VAT rate")
        if line_category in {"E", "G", "K", "AE", "L", "M"} and line_rate != 0:
            raise ValueError(f"VAT category {line_category} must have a zero VAT rate")
        for ac in self.allowances + self.charges:
            if ac.vat_category != line_category or Decimal(ac.vat_rate) != line_rate:
                raise ValueError("line allowance/charge VAT category and rate must match the line")
        if self.gross_price is not None:
            self.gross_price = money(self.gross_price)
            if self.gross_price < self.unit_price:
                raise ValueError("gross_price must be greater than or equal to unit_price")
        if self.price_base_quantity is not None:
            self.price_base_quantity = Decimal(self.price_base_quantity)
            if self.price_base_quantity <= 0:
                raise ValueError("price_base_quantity must be greater than zero")
            if self.price_base_unit is not None and self.price_base_unit != self.unit:
                raise ValueError("price_base_unit must match unit")
            if self.price_base_unit is None:
                self.price_base_unit = self.unit

    @property
    def net(self) -> Decimal:
        base = self.price_base_quantity or Decimal("1")
        # Peppol 10.2.2: round the quantity × unit-price/base-quantity
        # calculation separately before applying already-rounded line
        # allowances and charges.
        line_base = money(self.quantity * (self.unit_price / base))
        return money(
            line_base
            + sum((ac.amount for ac in self.charges), Decimal("0"))
            - sum((ac.amount for ac in self.allowances), Decimal("0"))
        )


@dataclass
class Invoice:
    number: str
    issue_date: date
    seller: Party
    buyer: Party
    lines: List[Line]
    currency: str = "EUR"
    tax_currency: Optional[str] = None
    tax_vat_amount: Optional[Decimal] = None
    type_code: str = "380"
    due_date: Optional[date] = None
    buyer_reference: Optional[str] = None
    order_reference: Optional[str] = None
    payment_iban: Optional[str] = None
    payment_means_code: Optional[str] = None
    payment_id: Optional[str] = None
    mandate_reference: Optional[str] = None
    payment_bic: Optional[str] = None
    payment_proprietary_id: Optional[str] = None  # BT-84 when no IBAN is used
    payment_terms: Optional[str] = None
    note: Optional[str] = None
    profile: str = "eu"
    prepaid_amount: Decimal = Decimal("0")            # BT-113: already paid (deposit, settled at issue)
    preceding_invoice: Optional[str] = None           # BT-25: number of the invoice a credit note refers to
    preceding_invoice_date: Optional[date] = None     # BT-26
    vat_exemption_reason: Optional[str] = None        # BT-120, falls back to note
    operation_category: Optional[str] = None          # French reform: S (services), G (goods), M (mixed)
    vat_on_debits: Optional[bool] = None              # French reform: option for VAT on debits
    delivery_address: Optional[str] = None            # BT-75: delivery address line 1
    delivery_postcode: Optional[str] = None           # BT-78: delivery post code
    delivery_city: Optional[str] = None               # BT-77: delivery city
    delivery_country: Optional[str] = None            # BT-80: ISO 3166-1 alpha-2 country code
    actual_delivery_date: Optional[date] = None        # BT-72
    allowances: List[AllowanceCharge] = None
    charges: List[AllowanceCharge] = None

    def __post_init__(self):
        if not str(self.number).strip():
            raise ValueError("invoice number must not be empty")
        self.currency = validate_currency_code(self.currency)
        self.type_code = str(self.type_code).strip()
        if not self.lines:
            raise ValueError("invoice must contain at least one line")
        self.prepaid_amount = money(self.prepaid_amount)
        if self.prepaid_amount < 0:
            raise ValueError("prepaid_amount must not be negative")
        self.allowances = list(self.allowances or [])
        self.charges = list(self.charges or [])
        if any(ac.charge_indicator for ac in self.allowances):
            raise ValueError("invoice allowances must have charge_indicator=false")
        if any(not ac.charge_indicator for ac in self.charges):
            raise ValueError("invoice charges must have charge_indicator=true")
        if self.tax_currency is None and self.tax_vat_amount is not None:
            raise ValueError("tax_currency is required when tax_vat_amount is provided")
        if self.tax_currency is not None and self.tax_vat_amount is None:
            raise ValueError("tax_vat_amount is required when tax_currency is provided")

    def vat_breakdown(self) -> Dict[tuple, Dict[str, Decimal]]:
        groups: Dict[tuple, Dict[str, Decimal]] = {}
        for ln in self.lines:
            category = validate_vat_category(ln.vat_category)
            rate = Decimal(ln.vat_rate)
            key = (category, rate)
            g = groups.setdefault(key, {"base": Decimal("0")})
            # Line-level allowances/charges are already included in ln.net.
            g["base"] += ln.net
        for ac in self.allowances + self.charges:
            key = (validate_vat_category(ac.vat_category), Decimal(ac.vat_rate))
            groups.setdefault(key, {"base": Decimal("0")})["base"] += ac.signed_amount
        if any(cat == "O" for cat, _ in groups) and len(groups) > 1:
            raise ValueError("VAT category O cannot be combined with other VAT categories")
        for (cat, rate), g in groups.items():
            g["base"] = money(g["base"])
            g["tax"] = Decimal("0") if cat == "O" else money(g["base"] * rate / 100)
        return groups

    @property
    def total_net(self) -> Decimal:
        return money(sum((ln.net for ln in self.lines), Decimal("0")) + sum((ac.signed_amount for ac in self.allowances + self.charges), Decimal("0")))

    @property
    def total_vat(self) -> Decimal:
        return money(sum((g["tax"] for g in self.vat_breakdown().values()), Decimal("0")))

    @property
    def total_gross(self) -> Decimal:
        return money(self.total_net + self.total_vat)

    @property
    def amount_due(self) -> Decimal:
        """BT-115: amount due for payment (total with VAT minus what is already paid)."""
        return money(self.total_gross - self.prepaid_amount)

    @property
    def exemption_text(self) -> Optional[str]:
        return self.vat_exemption_reason or self.note

    @classmethod
    def from_dict(cls, d: dict) -> "Invoice":
        def party(p):
            return Party(**p)

        def ln(l):
            return Line(
                description=l["description"],
                quantity=Decimal(str(l["quantity"])),
                unit_price=Decimal(str(l["unit_price"])),
                vat_rate=Decimal(str(l.get("vat_rate", 20))),
                unit=l.get("unit", "C62"),
                price_base_quantity=(Decimal(str(l["price_base_quantity"])) if l.get("price_base_quantity") is not None else None),
                price_base_unit=l.get("price_base_unit"),
                gross_price=(Decimal(str(l["gross_price"])) if l.get("gross_price") is not None else None),
                vat_category=validate_vat_category(l.get("vat_category", "S")),
                allowances=[AllowanceCharge(**ac) for ac in l.get("allowances", [])],
                charges=[AllowanceCharge(**ac) for ac in l.get("charges", [])],
            )

        return cls(
            number=str(d["number"]),
            issue_date=date.fromisoformat(d["issue_date"]),
            seller=party(d["seller"]),
            buyer=party(d["buyer"]),
            lines=[ln(l) for l in d["lines"]],
            currency=validate_currency_code(d.get("currency", "EUR")),
            type_code=str(d.get("type_code", "380")),
            due_date=date.fromisoformat(d["due_date"]) if d.get("due_date") else None,
            buyer_reference=d.get("buyer_reference"),
            order_reference=d.get("order_reference"),
            payment_iban=d.get("payment_iban"),
            payment_means_code=(validate_payment_means_code(d["payment_means_code"]) if d.get("payment_means_code") is not None else None),
            payment_id=d.get("payment_id"),
            mandate_reference=d.get("mandate_reference"),
            payment_bic=d.get("payment_bic"),
            payment_proprietary_id=d.get("payment_proprietary_id"),
            payment_terms=d.get("payment_terms"),
            note=d.get("note"),
            profile=d.get("profile", "eu"),
            prepaid_amount=money(Decimal(str(d.get("prepaid_amount", 0)))),
            preceding_invoice=d.get("preceding_invoice"),
            preceding_invoice_date=(date.fromisoformat(d["preceding_invoice_date"])
                                    if d.get("preceding_invoice_date") else None),
            vat_exemption_reason=d.get("vat_exemption_reason"),
            operation_category=d.get("operation_category"),
            vat_on_debits=d.get("vat_on_debits"),
            delivery_address=d.get("delivery_address"),
            delivery_postcode=d.get("delivery_postcode"),
            delivery_city=d.get("delivery_city"),
            delivery_country=d.get("delivery_country"),
            actual_delivery_date=(date.fromisoformat(d["actual_delivery_date"])
                                   if d.get("actual_delivery_date") else None),
            tax_currency=validate_currency_code(d["tax_currency"]) if d.get("tax_currency") else None,
            tax_vat_amount=(money(Decimal(str(d["tax_vat_amount"]))) if d.get("tax_vat_amount") is not None else None),
            allowances=[AllowanceCharge(**ac) for ac in d.get("allowances", [])],
            charges=[AllowanceCharge(**ac) for ac in d.get("charges", [])],
        )

    @classmethod
    def from_json(cls, path: str) -> "Invoice":
        with open(path, encoding="utf-8") as fh:
            return cls.from_dict(json.load(fh))

def validate_swedish_vat_id(vat_id: str) -> str:
    value = str(vat_id).strip().upper()
    if not value.startswith("SE") or len(value) != 14 or not value[2:].isdigit():
        raise ValueError("invalid Swedish VAT number")
    return value


def validate_swedish_domestic_vat_rates(invoice) -> None:
    """Enforce SE-R-006 for Swedish Peppol domestic transactions."""
    if str(invoice.seller.country).upper() != "SE" or str(invoice.buyer.country).upper() != "SE":
        return
    for line in invoice.lines:
        if str(line.vat_category).upper() == "S" and Decimal(line.vat_rate) not in {Decimal("6"), Decimal("12"), Decimal("25")}:
            raise ValueError("Swedish domestic standard VAT rate must be 6, 12, or 25")
    for adjustment in [*(invoice.allowances or []), *(invoice.charges or [])]:
        if str(adjustment.vat_category).upper() == "S" and Decimal(adjustment.vat_rate) not in {Decimal("6"), Decimal("12"), Decimal("25")}:
            raise ValueError("Swedish domestic standard VAT rate must be 6, 12, or 25")
