"""Metadata importer for GBA Quality Reports using Excel files."""

import logging
from pathlib import Path

import openpyxl
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from .schema import MetadataLookup, get_engine, create_tables

logger = logging.getLogger(__name__)


class MetadataImporter:
    """Imports metadata from Excel files into PostgreSQL database."""

    def __init__(
        self,
        excel_path: Path,
        connection_string: str = "postgresql://gba:gba_secret@localhost:5432/qualitaetsberichte",
    ):
        """Initialize metadata importer."""
        self.excel_path = Path(excel_path)
        self.engine = get_engine(connection_string)

    def run(self) -> None:
        """Run the import process."""
        if not self.excel_path.exists():
            logger.error(f"Excel file not found: {self.excel_path}")
            return

        logger.info(f"Loading metadata from {self.excel_path}...")
        try:
            wb = openpyxl.load_workbook(self.excel_path, read_only=True, data_only=True)
        except Exception as e:
            logger.error(f"Failed to load Excel file: {e}")
            return

        # Create tables (if MetadataLookup is missing)
        create_tables(self.engine)

        from sqlalchemy.orm import sessionmaker
        SessionLocal = sessionmaker(bind=self.engine)

        with SessionLocal() as session:
            for sheet_name in wb.sheetnames:
                if sheet_name in ["Tabellen", "Hinweise"]:  # Skip structural sheets
                    continue
                
                self._import_sheet(session, wb[sheet_name], sheet_name)
            
            session.commit()
        
        logger.info("Metadata import completed.")

    def _import_sheet(self, session: Session, sheet, catalog_name: str) -> None:
        """Import a single Excel sheet."""
        logger.info(f"Processing sheet: {catalog_name}")
        
        # Determine header row (usually contains 'Nr.' or 'Schlüssel')
        header_row_idx = None
        for i, row in enumerate(sheet.iter_rows(max_row=10, values_only=True), 1):
            if row[0] and str(row[0]).strip().startswith(("Nr.", "Schlüssel", "Code")):
                header_row_idx = i
                break
        
        if not header_row_idx:
            # Fallback: Start at row 4 if no header found (common GBA pattern)
            header_row_idx = 3
        
        count = 0
        for row in sheet.iter_rows(min_row=header_row_idx + 1, values_only=True):
            if not row[0]:  # Skip empty rows or rows without code
                continue
                
            code = str(row[0]).strip()
            bezeichnung = str(row[1]).strip() if len(row) > 1 and row[1] else None
            kommentar = str(row[2]).strip() if len(row) > 2 and row[2] else None
            
            # Upsert into database
            stmt = insert(MetadataLookup).values(
                katalog=catalog_name,
                code=code,
                bezeichnung=bezeichnung,
                kommentar=kommentar
            ).on_conflict_do_update(
                index_elements=["katalog", "code"],
                set_=dict(bezeichnung=bezeichnung, kommentar=kommentar)
            )
            
            session.execute(stmt)
            count += 1
            
        logger.info(f"  Imported {count} entries for {catalog_name}")
