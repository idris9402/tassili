"""XSD validation for French e-reporting Flux 10.

The bundled schemas mirror the public France_RFE Flux10 XSD set. This module
uses the optional ``lxml`` dependency so the core package remains dependency
free.
"""

from pathlib import Path
from typing import List, Union

DEFAULT_SCHEMA_DIR = Path(__file__).with_name("schemas") / "france_flux10"


def validate_flux10_xml(
    data: bytes,
    schema_dir: Union[str, Path] = DEFAULT_SCHEMA_DIR,
) -> List[str]:
    """Return XSD validation errors for a Flux 10 XML document.

    An empty list means the document passed XML Schema validation. ``lxml`` is
    intentionally optional; callers receive a clear error when validation
    support is not installed.
    """
    try:
        from lxml import etree
    except ImportError as exc:
        raise RuntimeError(
            "Flux 10 XSD validation requires the optional validation dependency"
        ) from exc

    schema_path = Path(schema_dir) / "ereporting.xsd"
    if not schema_path.is_file():
        raise FileNotFoundError(f"Flux 10 schema not found: {schema_path}")

    schema_doc = etree.parse(str(schema_path))
    schema = etree.XMLSchema(schema_doc)
    document = etree.fromstring(data)
    if schema.validate(document):
        return []
    return [str(error) for error in schema.error_log]


def is_valid_flux10_xml(
    data: bytes,
    schema_dir: Union[str, Path] = DEFAULT_SCHEMA_DIR,
) -> bool:
    """Return True when ``data`` passes the Flux 10 XSD."""
    return not validate_flux10_xml(data, schema_dir)