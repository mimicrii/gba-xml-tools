"""Main importer for GBA Qualitätsberichte XML files."""

import argparse
import logging
import sys
from datetime import datetime
from pathlib import Path

from sqlalchemy.orm import Session

from .parser import QualitaetsberichtParser
from .schema import (
    Base,
    Diagnose,
    Fachabteilung,
    ImportLog,
    Leistungsangebot,
    PersonalAerzte,
    PersonalPflege,
    Prozedur,
    Qualitaetsbericht,
    create_tables,
    get_engine,
)

from .validator import XMLValidator
from .metadata import MetadataImporter
from .catalog_importer import CatalogImporter


# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s",
    handlers=[
        logging.StreamHandler(sys.stdout),
    ],
)
logger = logging.getLogger(__name__)


class QualitaetsberichtImporter:
    """Imports GBA Qualitätsbericht XML files into PostgreSQL database."""
    
    def __init__(
        self,
        xml_dir: Path,
        xsd_path: Path | None = None,
        connection_string: str = "postgresql://gba:gba_secret@localhost:5432/qualitaetsberichte",
        validate: bool = True,
    ):
        """Initialize importer.
        
        Args:
            xml_dir: Directory containing XML files.
            xsd_path: Path to XSD schema for validation (optional).
            connection_string: PostgreSQL connection string.
            validate: Whether to validate XML against XSD schema.
        """
        self.xml_dir = Path(xml_dir)
        self.xsd_path = Path(xsd_path) if xsd_path else None
        self.connection_string = connection_string
        self.validate = validate and self.xsd_path is not None
        
        self.engine = get_engine(connection_string)
        self.validator = XMLValidator(self.xsd_path) if self.validate else None
        
        # Statistics
        self.stats = {
            "total": 0,
            "success": 0,
            "error": 0,
            "skipped": 0,
        }
    
    def setup_database(self) -> None:
        """Create database tables if they don't exist."""
        logger.info("Creating database tables...")
        create_tables(self.engine)
        logger.info("Database tables created.")
    
    def get_xml_files(self, pattern: str = "*-xml.xml") -> list[Path]:
        """Get list of XML files to import."""
        files = list(self.xml_dir.glob(pattern))
        logger.info(f"Found {len(files)} XML files matching pattern '{pattern}'")
        return sorted(files)
    
    def import_file(self, xml_path: Path, session: Session, dry_run: bool = False) -> bool:
        """Import a single XML file.
        
        Args:
            xml_path: Path to XML file.
            session: SQLAlchemy session.
            dry_run: If True, don't commit to database.
            
        Returns:
            True if import was successful, False otherwise.
        """
        filename = xml_path.name
        
        try:
            # Validate XML if validator is available
            if self.validator:
                is_valid, error = self.validator.validate(xml_path)
                if not is_valid:
                    logger.warning(f"Validation failed for {filename}: {error}")
                    self._log_import(session, filename, "error", f"Validation: {error}")
                    return False
            
            # Parse XML
            parser = QualitaetsberichtParser(xml_path)
            data = parser.parse_all()
            stammdaten = data["stammdaten"]
            
            # Check for duplicates
            ik = stammdaten.get("ik_nummer")
            standort = stammdaten.get("standortnummer")
            jahr = stammdaten.get("berichtsjahr", 2023)
            
            if not dry_run and ik and standort:
                existing = session.query(Qualitaetsbericht).filter_by(
                    ik_nummer=ik,
                    standortnummer=standort,
                    berichtsjahr=jahr
                ).first()
                
                if existing:
                    logger.info(f"Skipped (already exists): {filename}")
                    self._log_import(session, filename, "skipped", "Already imported")
                    self.stats["skipped"] += 1
                    self.stats["success"] -= 1  # Will be incremented by caller, so compensate
                    return True
            
            if dry_run:
                logger.info(f"[DRY RUN] Would import: {filename}")
                logger.debug(f"  Stammdaten: {stammdaten.get('name')}")
                logger.debug(f"  Fachabteilungen: {len(data['fachabteilungen'])}")
                logger.debug(f"  Diagnosen: {sum(len(fa.get('diagnosen', [])) for fa in data['fachabteilungen'])}")
                return True
            
            # Create database objects
            bericht = self._create_bericht(data, session)
            session.add(bericht)
            session.flush()  # Get the ID
            
            # Log success
            self._log_import(session, filename, "success", None)
            
            logger.info(f"Imported: {filename} (ID: {bericht.id})")
            return True
            
        except Exception as e:
            logger.error(f"Error importing {filename}: {e}")
            session.rollback()  # Rollback failed transaction to allow continued processing
            self._log_import(session, filename, "error", str(e)[:500])  # Truncate error message
            return False
    
    def _create_bericht(self, data: dict, session: Session) -> Qualitaetsbericht:
        """Create Qualitaetsbericht and related objects from parsed data."""
        stammdaten = data["stammdaten"]
        
        # Main record
        bericht = Qualitaetsbericht(
            ik_nummer=stammdaten.get("ik_nummer"),
            standortnummer=stammdaten.get("standortnummer"),
            berichtsjahr=stammdaten.get("berichtsjahr", 2023),
            name=stammdaten.get("name"),
            strasse=stammdaten.get("strasse"),
            hausnummer=stammdaten.get("hausnummer"),
            plz=stammdaten.get("plz"),
            ort=stammdaten.get("ort"),
            traeger_name=stammdaten.get("traeger_name"),
            traeger_art=stammdaten.get("traeger_art"),
            anzahl_betten=stammdaten.get("anzahl_betten"),
            fallzahl_vollstationaer=stammdaten.get("fallzahl_vollstationaer"),
            fallzahl_teilstationaer=stammdaten.get("fallzahl_teilstationaer"),
            fallzahl_ambulant=stammdaten.get("fallzahl_ambulant"),
            url_krankenhaus=stammdaten.get("url_krankenhaus"),
            erstellungsdatum=stammdaten.get("erstellungsdatum"),
            quelldatei=stammdaten.get("quelldatei"),
        )
        
        # Fachabteilungen with Diagnosen and Prozeduren
        for fa_data in data.get("fachabteilungen", []):
            fa = Fachabteilung(
                gliederungsnummer=fa_data.get("gliederungsnummer"),
                name=fa_data.get("name"),
                fa_schluessel=fa_data.get("fa_schluessel"),
                fallzahl_vollstationaer=fa_data.get("fallzahl_vollstationaer"),
                fallzahl_teilstationaer=fa_data.get("fallzahl_teilstationaer"),
            )
            bericht.fachabteilungen.append(fa)
            
            # Diagnosen for this Fachabteilung
            for diag_data in fa_data.get("diagnosen", []):
                diag = Diagnose(
                    icd_10=diag_data.get("icd_10"),
                    fallzahl=diag_data.get("fallzahl"),
                    datenschutz=diag_data.get("datenschutz", False),
                )
                fa.diagnosen.append(diag)
                bericht.diagnosen.append(diag)
            
            # Prozeduren for this Fachabteilung
            for proc_data in fa_data.get("prozeduren", []):
                proc = Prozedur(
                    ops_code=proc_data.get("ops_code"),
                    anzahl=proc_data.get("anzahl"),
                    datenschutz=proc_data.get("datenschutz", False),
                )
                fa.prozeduren.append(proc)
                bericht.prozeduren.append(proc)
        
        # Leistungsangebote
        for la_data in data.get("leistungsangebote", []):
            la = Leistungsangebot(
                typ=la_data.get("typ"),
                schluessel=la_data.get("schluessel"),
                erlaeuterungen=la_data.get("erlaeuterungen"),
            )
            bericht.leistungsangebote.append(la)
        
        # Personal Ärzte
        pa_data = data.get("personal_aerzte")
        if pa_data:
            pa = PersonalAerzte(
                aerzte_ohne_belegaerzte_vk=pa_data.get("aerzte_ohne_belegaerzte_vk"),
                fachaerzte_vk=pa_data.get("fachaerzte_vk"),
                belegaerzte_anzahl=pa_data.get("belegaerzte_anzahl"),
                wochenarbeitszeit=pa_data.get("wochenarbeitszeit"),
            )
            bericht.personal_aerzte = pa
        
        # Personal Pflege
        pp_data = data.get("personal_pflege")
        if pp_data:
            pp = PersonalPflege(
                gesundheits_krankenpfleger_vk=pp_data.get("gesundheits_krankenpfleger_vk"),
                altenpfleger_vk=pp_data.get("altenpfleger_vk"),
                krankenpflegehelfer_vk=pp_data.get("krankenpflegehelfer_vk"),
                pflegehelfer_vk=pp_data.get("pflegehelfer_vk"),
                med_fachangestellte_vk=pp_data.get("med_fachangestellte_vk"),
                wochenarbeitszeit=pp_data.get("wochenarbeitszeit"),
            )
            bericht.personal_pflege = pp
        
        return bericht
    
    def _log_import(self, session: Session, filename: str, status: str, error: str | None) -> None:
        """Log import result to database."""
        log = ImportLog(
            dateiname=filename,
            status=status,
            fehler_nachricht=error,
            importiert_am=datetime.utcnow(),
        )
        session.add(log)
    
    def run(
        self,
        limit: int | None = None,
        dry_run: bool = False,
        single_file: Path | None = None,
    ) -> dict:
        """Run the import process.
        
        Args:
            limit: Maximum number of files to import.
            dry_run: If True, don't commit to database.
            single_file: Import only this file.
            
        Returns:
            Statistics dictionary.
        """
        if not dry_run:
            self.setup_database()
        
        if single_file:
            files = [single_file]
        else:
            files = self.get_xml_files()
        
        if limit:
            files = files[:limit]
        
        self.stats["total"] = len(files)
        
        from sqlalchemy.orm import sessionmaker
        SessionLocal = sessionmaker(bind=self.engine)
        
        with SessionLocal() as session:
            for i, xml_path in enumerate(files, 1):
                logger.info(f"Processing {i}/{len(files)}: {xml_path.name}")
                
                success = self.import_file(xml_path, session, dry_run)
                
                if success:
                    self.stats["success"] += 1
                else:
                    self.stats["error"] += 1
                
                # Commit in batches
                if not dry_run and i % 100 == 0:
                    session.commit()
                    logger.info(f"Committed batch at {i} files")
            
            if not dry_run:
                session.commit()


        
        logger.info(f"Import completed: {self.stats}")
        return self.stats


def main():
    """Main entry point for CLI."""
    parser = argparse.ArgumentParser(
        description="Import GBA Qualitätsbericht XML files into PostgreSQL"
    )
    parser.add_argument(
        "--xml-dir",
        type=Path,
        default=Path("data/xml_2023"),
        help="Directory containing XML files (default: data/xml_2023)",
    )
    parser.add_argument(
        "--xsd",
        type=Path,
        default=None,
        help="Path to XSD schema for validation (optional)",
    )
    parser.add_argument(
        "--db",
        type=str,
        default="postgresql://gba:gba_secret@localhost:5432/qualitaetsberichte",
        help="PostgreSQL connection string",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=None,
        help="Maximum number of files to import",
    )
    parser.add_argument(
        "--file",
        type=Path,
        default=None,
        help="Import only this single file",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Parse files without writing to database",
    )
    parser.add_argument(
        "--no-validate",
        action="store_true",
        help="Skip XSD validation",
    )
    parser.add_argument(
        "-v", "--verbose",
        action="store_true",
        help="Enable verbose logging",
    )

    parser.add_argument(
        "--import-metadata",
        type=Path,
        default=None,
        help="Path to Excel metadata file to import (skips XML import if set)",
    )
    parser.add_argument(
        "--import-catalogs",
        action="store_true",
        help="Import ICD-10 and OPS catalogs from data/icd-10 and data/ops (skips XML import)",
    )
    parser.add_argument(
        "--geocode",
        action="store_true",
        help="Geocode hospital addresses to add latitude/longitude coordinates",
    )
    parser.add_argument(
        "--geocode-limit",
        type=int,
        default=None,
        help="Limit number of hospitals to geocode (for testing)",
    )
    
    args = parser.parse_args()
    
    if args.verbose:
        logging.getLogger().setLevel(logging.DEBUG)
    

    if args.import_metadata:
        meta_importer = MetadataImporter(args.import_metadata, args.db)
        meta_importer.run()
        return 0

    if args.import_catalogs:
        icd_path = Path("data/icd-10/icd10gm2023syst_kodes_20221206.txt")
        ops_path = Path("data/ops/ops2023syst_kodes.txt")
        cat_importer = CatalogImporter(icd_path, ops_path, args.db)
        cat_importer.run()
        return 0

    if args.geocode:
        from .geocoder import geocode_hospitals
        stats = geocode_hospitals(
            connection_string=args.db,
            limit=args.geocode_limit,
            skip_existing=True
        )
        print(f"\nGeocoding Summary:")
        print(f"  Total:   {stats['total']}")
        print(f"  Success: {stats['success']}")
        print(f"  Failed:  {stats['failed']}")
        return 0
    
    importer = QualitaetsberichtImporter(
        xml_dir=args.xml_dir,
        xsd_path=args.xsd,
        connection_string=args.db,
        validate=not args.no_validate,
    )
    
    stats = importer.run(
        limit=args.limit,
        dry_run=args.dry_run,
        single_file=args.file,
    )
    
    print(f"\nImport Summary:")
    print(f"  Total:   {stats['total']}")
    print(f"  Success: {stats['success']}")
    print(f"  Errors:  {stats['error']}")
    print(f"  Skipped: {stats['skipped']}")
    
    return 0 if stats["error"] == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
