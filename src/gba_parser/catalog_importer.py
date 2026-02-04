"""Importer for ICD-10 and OPS catalogs."""

import logging
import csv
from pathlib import Path

from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from .schema import (
    ICDEntry, OPSEntry, 
    ICDKapitel, ICDGruppe,
    OPSKapitel, OPSGruppe,
    get_engine, create_tables
)

logger = logging.getLogger(__name__)


class CatalogImporter:
    """Imports ICD-10 and OPS catalogs from BfArM format text files."""

    def __init__(
        self,
        icd_path: Path | None = None,
        ops_path: Path | None = None,
        connection_string: str = "postgresql://gba:gba_secret@localhost:5432/qualitaetsberichte",
    ):
        self.icd_path = Path(icd_path) if icd_path else None
        self.ops_path = Path(ops_path) if ops_path else None
        self.engine = get_engine(connection_string)

    def run(self) -> None:
        """Run the import process."""
        create_tables(self.engine)
        
        from sqlalchemy.orm import sessionmaker
        SessionLocal = sessionmaker(bind=self.engine)
        
        with SessionLocal() as session:
            if self.icd_path:
                self._import_icd_hierarchy(session, self.icd_path.parent)
                self._import_catalog(session, self.icd_path, ICDEntry, "ICD-10")
            
            if self.ops_path:
                self._import_ops_hierarchy(session, self.ops_path.parent)
                self._import_catalog(session, self.ops_path, OPSEntry, "OPS")
            
            session.commit()

    def _import_icd_hierarchy(self, session: Session, base_dir: Path) -> None:
        """Import ICD chapters and groups."""
        # Chapters
        kapitel_file = base_dir / "icd10gm2023syst_kapitel.txt"
        if kapitel_file.exists():
            logger.info(f"Importing ICD Chapters from {kapitel_file}...")
            with open(kapitel_file, "r", encoding="utf-8-sig") as f:
                reader = csv.reader(f, delimiter=";")
                for row in reader:
                    # 0: Number, 1: Text
                    stmt = insert(ICDKapitel).values(
                        nummer=row[0].strip(),
                        bezeichnung=row[1].strip()
                    ).on_conflict_do_update(
                        index_elements=["nummer"], set_=dict(bezeichnung=row[1].strip())
                    )
                    session.execute(stmt)
        
        # Groups
        gruppen_file = base_dir / "icd10gm2023syst_gruppen.txt"
        if gruppen_file.exists():
            logger.info(f"Importing ICD Groups from {gruppen_file}...")
            with open(gruppen_file, "r", encoding="utf-8-sig") as f:
                reader = csv.reader(f, delimiter=";")
                for row in reader:
                    # 0: Von, 1: Bis, 2: KapNummer, 3: Text
                    stmt = insert(ICDGruppe).values(
                        von_code=row[0].strip(),
                        bis_code=row[1].strip(),
                        kapitel_nummer=row[2].strip(),
                        bezeichnung=row[3].strip()
                    ).on_conflict_do_update(
                        index_elements=["von_code"], 
                        set_=dict(
                            bis_code=row[1].strip(),
                            kapitel_nummer=row[2].strip(),
                            bezeichnung=row[3].strip()
                        )
                    )
                    session.execute(stmt)

    def _import_ops_hierarchy(self, session: Session, base_dir: Path) -> None:
        """Import OPS chapters and groups."""
        # Chapters
        kapitel_file = base_dir / "ops2023syst_kapitel.txt"
        if kapitel_file.exists():
            logger.info(f"Importing OPS Chapters from {kapitel_file}...")
            with open(kapitel_file, "r", encoding="utf-8-sig") as f:
                reader = csv.reader(f, delimiter=";")
                for row in reader:
                    stmt = insert(OPSKapitel).values(
                        nummer=row[0].strip(),
                        bezeichnung=row[1].strip()
                    ).on_conflict_do_update(
                        index_elements=["nummer"], set_=dict(bezeichnung=row[1].strip())
                    )
                    session.execute(stmt)
        
        # Groups
        gruppen_file = base_dir / "ops2023syst_gruppen.txt"
        if gruppen_file.exists():
            logger.info(f"Importing OPS Groups from {gruppen_file}...")
            with open(gruppen_file, "r", encoding="utf-8-sig") as f:
                reader = csv.reader(f, delimiter=";")
                for row in reader:
                    # 0: Kap, 1: Von, 2: Bis, 3: Text
                    stmt = insert(OPSGruppe).values(
                        von_code=row[1].strip(),
                        bis_code=row[2].strip(),
                        kapitel_nummer=row[0].strip(),
                        bezeichnung=row[3].strip()
                    ).on_conflict_do_update(
                        index_elements=["von_code"],
                        set_=dict(
                            bis_code=row[2].strip(),
                            kapitel_nummer=row[0].strip(),
                            bezeichnung=row[3].strip()
                        )
                    )
                    session.execute(stmt)

    def _import_catalog(self, session: Session, file_path: Path, model_class, name: str) -> None:
        """Import a specific catalog file codes."""
        if not file_path.exists():
            logger.error(f"{name} file not found: {file_path}")
            return
            
        logger.info(f"Importing {name} Codes from {file_path}...")
        
        count = 0
        try:

            with open(file_path, "r", encoding="utf-8-sig", newline="") as f:
                reader = csv.reader(f, delimiter=";")
                for row in reader:
                    if len(row) < 9:
                        continue
                        
                    # Index 5: Code (formatted), Index 8: Text
                    code = row[5].strip()
                    text = row[8].strip()
                    
                    # Hierarchy keys
                    # ICD: Col 3 (Index 3) = Kap, Col 4 (Index 4) = Group
                    # OPS: Col 3 (Index 3) = Kap, Col 4 (Index 4) = Group
                    kapitel_nr = row[3].strip()
                    gruppe_code = row[4].strip()
                    
                    if not code or not text:
                        continue
                        
                    stmt = insert(model_class).values(
                        code=code,
                        text=text,
                        kapitel_nummer=kapitel_nr,
                        gruppe_code=gruppe_code
                    ).on_conflict_do_update(
                        index_elements=["code"],
                        set_=dict(
                            text=text,
                            kapitel_nummer=kapitel_nr,
                            gruppe_code=gruppe_code
                        )
                    )
                    
                    session.execute(stmt)
                    count += 1
                    
                    if count % 5000 == 0:
                        session.commit()
                        logger.info(f"  Processed {count} entries...")
                        
            logger.info(f"Completed {name} import: {count} entries.")
            
        except Exception as e:
            logger.error(f"Error importing {name}: {e}")
