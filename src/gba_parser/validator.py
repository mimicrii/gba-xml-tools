"""XML Validator for GBA Qualitätsberichte against XSD Schema."""

from pathlib import Path

from lxml import etree


class XMLValidator:
    """Validates XML files against XSD schema."""
    
    def __init__(self, xsd_path: str | Path):
        """Initialize validator with XSD schema path.
        
        Args:
            xsd_path: Path to the XSD schema file.
        """
        self.xsd_path = Path(xsd_path)
        self._schema = None
        self._load_schema()
    
    def _load_schema(self) -> None:
        """Load and parse the XSD schema."""
        with open(self.xsd_path, "rb") as f:
            schema_doc = etree.parse(f)
        self._schema = etree.XMLSchema(schema_doc)
    
    def validate(self, xml_path: str | Path) -> tuple[bool, str | None]:
        """Validate an XML file against the schema.
        
        Args:
            xml_path: Path to the XML file to validate.
            
        Returns:
            Tuple of (is_valid, error_message). error_message is None if valid.
        """
        xml_path = Path(xml_path)
        
        try:
            with open(xml_path, "rb") as f:
                xml_doc = etree.parse(f)
            
            is_valid = self._schema.validate(xml_doc)
            
            if is_valid:
                return True, None
            else:
                # Get validation errors
                errors = self._schema.error_log
                error_messages = [str(e) for e in errors]
                return False, "; ".join(error_messages[:5])  # Limit to first 5 errors
                
        except etree.XMLSyntaxError as e:
            return False, f"XML Syntax Error: {e}"
        except Exception as e:
            return False, f"Validation Error: {e}"
    
    def validate_string(self, xml_content: bytes) -> tuple[bool, str | None]:
        """Validate XML content from bytes.
        
        Args:
            xml_content: XML content as bytes.
            
        Returns:
            Tuple of (is_valid, error_message). error_message is None if valid.
        """
        try:
            xml_doc = etree.fromstring(xml_content)
            is_valid = self._schema.validate(xml_doc)
            
            if is_valid:
                return True, None
            else:
                errors = self._schema.error_log
                error_messages = [str(e) for e in errors]
                return False, "; ".join(error_messages[:5])
                
        except etree.XMLSyntaxError as e:
            return False, f"XML Syntax Error: {e}"
        except Exception as e:
            return False, f"Validation Error: {e}"
