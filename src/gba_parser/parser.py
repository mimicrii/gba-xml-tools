"""XML Parser for GBA Qualitätsberichte."""

from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

from lxml import etree


class QualitaetsberichtParser:
    """Parser for GBA Qualitätsbericht XML files."""
    
    def __init__(self, xml_path: str | Path):
        """Initialize parser with XML file path.
        
        Args:
            xml_path: Path to the XML file to parse.
        """
        self.xml_path = Path(xml_path)
        self._tree = None
        self._root = None
        self._load_xml()
    
    def _load_xml(self) -> None:
        """Load and parse the XML file."""
        with open(self.xml_path, "rb") as f:
            self._tree = etree.parse(f)
        self._root = self._tree.getroot()
    
    def _get_text(self, element: etree._Element | None, xpath: str, default: str | None = None) -> str | None:
        """Get text content from an element via xpath."""
        if element is None:
            return default
        result = element.find(xpath)
        if result is not None and result.text:
            return result.text.strip()
        return default
    
    def _get_int(self, element: etree._Element | None, xpath: str, default: int | None = None) -> int | None:
        """Get integer value from an element via xpath."""
        text = self._get_text(element, xpath)
        if text:
            try:
                # Handle German decimal format (comma as separator)
                text = text.replace(",", ".")
                return int(float(text))
            except (ValueError, TypeError):
                return default
        return default
    
    def _get_decimal(self, element: etree._Element | None, xpath: str, default: Decimal | None = None) -> Decimal | None:
        """Get decimal value from an element via xpath."""
        text = self._get_text(element, xpath)
        if text:
            try:
                # Handle German decimal format (comma as separator)
                text = text.replace(",", ".")
                return Decimal(text)
            except (InvalidOperation, ValueError, TypeError):
                return default
        return default
    
    def _get_date(self, element: etree._Element | None, xpath: str) -> date | None:
        """Get date value from an element via xpath (format: YYYY-MM-DD)."""
        text = self._get_text(element, xpath)
        if text:
            try:
                return date.fromisoformat(text)
            except ValueError:
                return None
        return None
    
    def parse_stammdaten(self) -> dict[str, Any]:
        """Parse main hospital data (Stammdaten)."""
        data = {
            "quelldatei": self.xml_path.name,
        }
        
        # Einleitung / Datensatz
        einleitung = self._root.find(".//Einleitung")
        data["erstellungsdatum"] = self._get_date(einleitung, ".//Datensatz/Datum")
        
        # Krankenhaus Kontaktdaten
        krankenhaus = self._root.find(".//Krankenhaus//Krankenhauskontaktdaten")
        if krankenhaus is not None:
            data["name"] = self._get_text(krankenhaus, "Name")
            data["ik_nummer"] = self._get_text(krankenhaus, "IK")
            data["standortnummer"] = self._get_text(krankenhaus, "Standortnummer")
            
            # Adresse
            kontakt_zugang = krankenhaus.find("Kontakt_Zugang")
            if kontakt_zugang is not None:
                data["strasse"] = self._get_text(kontakt_zugang, "Strasse")
                data["hausnummer"] = self._get_text(kontakt_zugang, "Hausnummer")
                data["plz"] = self._get_text(kontakt_zugang, "Postleitzahl")
                data["ort"] = self._get_text(kontakt_zugang, "Ort")
                data["url_krankenhaus"] = self._get_text(kontakt_zugang, "URL_Zugang")
        
        # Fallback für IK/Standortnummer aus Dateiname
        if not data.get("ik_nummer") or not data.get("standortnummer"):
            parts = self.xml_path.stem.split("-")
            if len(parts) >= 2:
                data["ik_nummer"] = data.get("ik_nummer") or parts[0]
                data["standortnummer"] = data.get("standortnummer") or parts[1]
        
        # Berichtsjahr aus Dateiname
        parts = self.xml_path.stem.split("-")
        if len(parts) >= 3:
            try:
                data["berichtsjahr"] = int(parts[2])
            except ValueError:
                data["berichtsjahr"] = 2023
        else:
            data["berichtsjahr"] = 2023
        
        # Krankenhausträger
        traeger = self._root.find(".//Krankenhaustraeger")
        if traeger is not None:
            data["traeger_name"] = self._get_text(traeger, "Name")
            data["traeger_art"] = self._get_text(traeger, ".//Art")
        
        # Betten und Fallzahlen
        data["anzahl_betten"] = self._get_int(self._root, ".//Anzahl_Betten")
        
        fallzahlen = self._root.find(".//Fallzahlen")
        if fallzahlen is not None:
            data["fallzahl_vollstationaer"] = self._get_int(fallzahlen, "Vollstationaere_Fallzahl")
            data["fallzahl_teilstationaer"] = self._get_int(fallzahlen, "Teilstationaere_Fallzahl")
            data["fallzahl_ambulant"] = self._get_int(fallzahlen, "Ambulante_Fallzahl")
        
        return data
    
    def parse_fachabteilungen(self) -> list[dict[str, Any]]:
        """Parse Fachabteilungen (organizational units)."""
        result = []
        
        for oe in self._root.findall(".//Organisationseinheit_Fachabteilung"):
            fa_data = {
                "gliederungsnummer": self._get_int(oe, "Gliederungsnummer"),
                "name": self._get_text(oe, "Name"),
                "fa_schluessel": self._get_text(oe, ".//FA_Schluessel"),
            }
            
            # Fallzahlen der Abteilung
            fallzahlen_oe = oe.find("Fallzahlen_OE")
            if fallzahlen_oe is not None:
                fa_data["fallzahl_vollstationaer"] = self._get_int(fallzahlen_oe, "Vollstationaere_Fallzahl")
                fa_data["fallzahl_teilstationaer"] = self._get_int(fallzahlen_oe, "Teilstationaere_Fallzahl")
            
            # Parse Diagnosen for this Fachabteilung
            diagnosen = []
            for diag in oe.findall(".//Hauptdiagnose"):
                icd = self._get_text(diag, "ICD_10")
                if icd:
                    fallzahl_ds = diag.find("Fallzahl_Datenschutz")
                    diagnosen.append({
                        "icd_10": icd,
                        "fallzahl": self._get_int(diag, "Fallzahl"),
                        "datenschutz": fallzahl_ds is not None,
                    })
            fa_data["diagnosen"] = diagnosen
            
            # Parse Prozeduren for this Fachabteilung
            prozeduren = []
            for proc in oe.findall(".//Prozedur"):
                ops = self._get_text(proc, "OPS_301")
                if ops:
                    anzahl_ds = proc.find("Anzahl_Datenschutz")
                    prozeduren.append({
                        "ops_code": ops,
                        "anzahl": self._get_int(proc, "Anzahl"),
                        "datenschutz": anzahl_ds is not None,
                    })
            fa_data["prozeduren"] = prozeduren
            
            result.append(fa_data)
        
        return result
    
    def parse_leistungsangebote(self) -> list[dict[str, Any]]:
        """Parse Leistungsangebote (service offerings)."""
        result = []
        
        # Medizinisch-pflegerische Leistungsangebote
        for mp in self._root.findall(".//MP_Leistungsangebot"):
            schluessel = self._get_text(mp, "MP_Schluessel")
            if schluessel:
                result.append({
                    "typ": "MP",
                    "schluessel": schluessel,
                    "erlaeuterungen": self._get_text(mp, "Erlaeuterungen"),
                })
        
        # Nicht-medizinische Leistungsangebote
        for nm in self._root.findall(".//NM_Leistungsangebot"):
            schluessel = self._get_text(nm, "NM_Schluessel")
            if schluessel:
                result.append({
                    "typ": "NM",
                    "schluessel": schluessel,
                    "erlaeuterungen": self._get_text(nm, "Erlaeuterungen"),
                })
        
        return result
    
    def parse_personal_aerzte(self) -> dict[str, Any] | None:
        """Parse ärztliches Personal."""
        aerzte = self._root.find(".//Personal_des_Krankenhauses/Aerzte")
        if aerzte is None:
            return None
        
        result = {}
        
        # Ärzte ohne Belegärzte
        aerzte_ohne = aerzte.find("Aerzte_ohne_Belegaerzte")
        if aerzte_ohne is not None:
            result["aerzte_ohne_belegaerzte_vk"] = self._get_decimal(
                aerzte_ohne, ".//Personalerfassung/Anzahl_VK"
            )
            result["wochenarbeitszeit"] = self._get_decimal(
                aerzte_ohne, "Massgebliche_tarifliche_Wochenarbeitszeit"
            )
            
            # Fachärzte
            fachaerzte = aerzte_ohne.find("Fachaerzte")
            if fachaerzte is not None:
                result["fachaerzte_vk"] = self._get_decimal(
                    fachaerzte, ".//Anzahl_VK"
                )
        
        # Belegärzte
        belegaerzte = aerzte.find("Belegaerzte")
        if belegaerzte is not None:
            result["belegaerzte_anzahl"] = self._get_int(belegaerzte, "Anzahl")
        
        return result if result else None
    
    def parse_personal_pflege(self) -> dict[str, Any] | None:
        """Parse Pflegepersonal."""
        pflege = self._root.find(".//Personal_des_Krankenhauses/Pflegekraefte")
        if pflege is None:
            return None
        
        result = {}
        
        # Gesundheits- und Krankenpfleger
        gkp = pflege.find("Gesundheits_Krankenpfleger")
        if gkp is not None:
            result["gesundheits_krankenpfleger_vk"] = self._get_decimal(
                gkp, ".//Personalerfassung/Anzahl_VK"
            )
        
        # Altenpfleger
        ap = pflege.find("Altenpfleger")
        if ap is not None:
            result["altenpfleger_vk"] = self._get_decimal(ap, ".//Personalerfassung/Anzahl_VK")
        
        # Krankenpflegehelfer
        kph = pflege.find("Krankenpflegehelfer")
        if kph is not None:
            result["krankenpflegehelfer_vk"] = self._get_decimal(kph, ".//Personalerfassung/Anzahl_VK")
        
        # Pflegehelfer
        ph = pflege.find("Pflegehelfer")
        if ph is not None:
            result["pflegehelfer_vk"] = self._get_decimal(ph, ".//Personalerfassung/Anzahl_VK")
        
        # Medizinische Fachangestellte
        mfa = pflege.find("Medizinische_Fachangestellte")
        if mfa is not None:
            result["med_fachangestellte_vk"] = self._get_decimal(mfa, ".//Personalerfassung/Anzahl_VK")
        
        # Wochenarbeitszeit
        result["wochenarbeitszeit"] = self._get_decimal(
            pflege, "Massgebliche_tarifliche_Wochenarbeitszeit"
        )
        
        return result if result else None
    
    def parse_qs_ergebnisse(self) -> list[dict[str, Any]]:
        """Parse QS-Ergebnisse (quality indicators)."""
        result = []
        
        for qs in self._root.findall(".//QS-Ergebnis"):
            qs_data = {
                "leistungsbereich_kuerzel": self._get_text(qs, "Kuerzel_Leistungsbereich"),
                "leistungsbereich_bezeichnung": self._get_text(qs, "Bezeichnung_Leistungsbereich"),
                "ergebnis_id": self._get_text(qs, "Ergebnis_ID"),
                "ergebnis_bezeichnung": self._get_text(qs, "Bezeichnung_Ergebnis"),
                "einheit": self._get_text(qs, "Einheit"),
                "bundesergebnis": self._get_decimal(qs, "Bundesergebnis"),
                "rechnerisches_ergebnis": self._get_decimal(qs, "Rechnerisches_Ergebnis"),
                "referenzbereich": self._get_text(qs, ".//Referenzbereich"),
                "qualitative_bewertung": self._get_text(qs, ".//Qualitative_Bewertung_Berichtsjahr"),
            }
            
            # Fallzahlen
            fallzahl = qs.find("Fallzahl")
            if fallzahl is not None:
                qs_data["grundgesamtheit"] = self._get_int(fallzahl, "Grundgesamtheit")
                qs_data["beobachtete_ereignisse"] = self._get_int(fallzahl, "Beobachtete_Ereignisse")
            
            if qs_data.get("ergebnis_id"):
                result.append(qs_data)
        
        return result
    
    def parse_dokumentationsraten(self) -> list[dict[str, Any]]:
        """Parse Dokumentationsraten."""
        result = []
        
        for lb in self._root.findall(".//Leistungsbereich_DeQS"):
            lb_data = {
                "kuerzel": self._get_text(lb, "Kuerzel"),
                "bezeichnung": self._get_text(lb, "Bezeichnung"),
                "fallzahl": self._get_int(lb, "Fallzahl"),
                "dokumentationsrate": self._get_decimal(lb, "Dokumentationsrate"),
                "anzahl_datensaetze": self._get_int(lb, "Anzahl_Datensaetze_Standort"),
            }
            
            if lb_data.get("kuerzel"):
                result.append(lb_data)
        
        return result
    
    def parse_all(self) -> dict[str, Any]:
        """Parse all data from the XML file."""
        return {
            "stammdaten": self.parse_stammdaten(),
            "fachabteilungen": self.parse_fachabteilungen(),
            "leistungsangebote": self.parse_leistungsangebote(),
            "personal_aerzte": self.parse_personal_aerzte(),
            "personal_pflege": self.parse_personal_pflege(),
            "qs_ergebnisse": self.parse_qs_ergebnisse(),
            "dokumentationsraten": self.parse_dokumentationsraten(),
        }
