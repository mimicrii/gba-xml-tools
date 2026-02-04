"""SQLAlchemy 2.0+ Database Models for GBA Qualitätsberichte."""

from datetime import date, datetime
from decimal import Decimal
from typing import Optional

from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    create_engine,
)
from sqlalchemy.orm import (
    DeclarativeBase,
    Mapped,
    mapped_column,
    relationship,
)


class Base(DeclarativeBase):
    """Base class for all models."""
    pass


class Qualitaetsbericht(Base):
    """Haupttabelle - Stammdaten des Krankenhauses (1 Zeile pro XML-Datei)."""
    
    __tablename__ = "qualitaetsbericht"
    __table_args__ = (
        UniqueConstraint("ik_nummer", "standortnummer", "berichtsjahr", name="uq_bericht"),
    )
    
    id: Mapped[int] = mapped_column(primary_key=True)
    ik_nummer: Mapped[str] = mapped_column(String(9), index=True)
    standortnummer: Mapped[str] = mapped_column(String(9), index=True)
    berichtsjahr: Mapped[int] = mapped_column(Integer)
    
    # Krankenhaus-Stammdaten
    name: Mapped[Optional[str]] = mapped_column(String(500))
    strasse: Mapped[Optional[str]] = mapped_column(String(100))
    hausnummer: Mapped[Optional[str]] = mapped_column(String(20))
    plz: Mapped[Optional[str]] = mapped_column(String(5))
    ort: Mapped[Optional[str]] = mapped_column(String(100))
    bundesland: Mapped[Optional[str]] = mapped_column(String(2))
    
    # Träger
    traeger_name: Mapped[Optional[str]] = mapped_column(Text)
    traeger_art: Mapped[Optional[str]] = mapped_column(String(50))
    
    # Kennzahlen
    anzahl_betten: Mapped[Optional[int]] = mapped_column(Integer)
    fallzahl_vollstationaer: Mapped[Optional[int]] = mapped_column(Integer)
    fallzahl_teilstationaer: Mapped[Optional[int]] = mapped_column(Integer)
    fallzahl_ambulant: Mapped[Optional[int]] = mapped_column(Integer)
    
    # Metadaten
    url_krankenhaus: Mapped[Optional[str]] = mapped_column(String(500))
    erstellungsdatum: Mapped[Optional[date]] = mapped_column(Date)
    quelldatei: Mapped[str] = mapped_column(String(255))
    
    # Geo-Koordinaten (für Kartenvisualisierung)
    latitude: Mapped[Optional[Decimal]] = mapped_column(Numeric(10, 7))
    longitude: Mapped[Optional[Decimal]] = mapped_column(Numeric(10, 7))
    
    # Relationships
    fachabteilungen: Mapped[list["Fachabteilung"]] = relationship(
        back_populates="qualitaetsbericht", cascade="all, delete-orphan"
    )
    diagnosen: Mapped[list["Diagnose"]] = relationship(
        back_populates="qualitaetsbericht", cascade="all, delete-orphan"
    )
    prozeduren: Mapped[list["Prozedur"]] = relationship(
        back_populates="qualitaetsbericht", cascade="all, delete-orphan"
    )
    leistungsangebote: Mapped[list["Leistungsangebot"]] = relationship(
        back_populates="qualitaetsbericht", cascade="all, delete-orphan"
    )
    personal_aerzte: Mapped[Optional["PersonalAerzte"]] = relationship(
        back_populates="qualitaetsbericht", cascade="all, delete-orphan"
    )
    personal_pflege: Mapped[Optional["PersonalPflege"]] = relationship(
        back_populates="qualitaetsbericht", cascade="all, delete-orphan"
    )



class Fachabteilung(Base):
    """Organisationseinheiten/Fachabteilungen des Krankenhauses."""
    
    __tablename__ = "fachabteilung"
    
    id: Mapped[int] = mapped_column(primary_key=True)
    qualitaetsbericht_id: Mapped[int] = mapped_column(
        ForeignKey("qualitaetsbericht.id", ondelete="CASCADE"), index=True
    )
    
    gliederungsnummer: Mapped[Optional[int]] = mapped_column(Integer)
    name: Mapped[Optional[str]] = mapped_column(String(500))
    fa_schluessel: Mapped[Optional[str]] = mapped_column(String(10), index=True)
    fallzahl_vollstationaer: Mapped[Optional[int]] = mapped_column(Integer)
    fallzahl_teilstationaer: Mapped[Optional[int]] = mapped_column(Integer)
    
    # Relationships
    qualitaetsbericht: Mapped["Qualitaetsbericht"] = relationship(
        back_populates="fachabteilungen"
    )
    diagnosen: Mapped[list["Diagnose"]] = relationship(
        back_populates="fachabteilung", cascade="all, delete-orphan"
    )
    prozeduren: Mapped[list["Prozedur"]] = relationship(
        back_populates="fachabteilung", cascade="all, delete-orphan"
    )


class Diagnose(Base):
    """Hauptdiagnosen nach ICD-10."""
    
    __tablename__ = "diagnose"
    
    id: Mapped[int] = mapped_column(primary_key=True)
    qualitaetsbericht_id: Mapped[int] = mapped_column(
        ForeignKey("qualitaetsbericht.id", ondelete="CASCADE"), index=True
    )
    fachabteilung_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("fachabteilung.id", ondelete="CASCADE"), index=True
    )
    
    icd_10: Mapped[str] = mapped_column(String(10), index=True)
    fallzahl: Mapped[Optional[int]] = mapped_column(Integer)
    datenschutz: Mapped[bool] = mapped_column(Boolean, default=False)
    
    # Relationships
    qualitaetsbericht: Mapped["Qualitaetsbericht"] = relationship(
        back_populates="diagnosen"
    )
    fachabteilung: Mapped[Optional["Fachabteilung"]] = relationship(
        back_populates="diagnosen"
    )


class Prozedur(Base):
    """Durchgeführte Prozeduren nach OPS."""
    
    __tablename__ = "prozedur"
    
    id: Mapped[int] = mapped_column(primary_key=True)
    qualitaetsbericht_id: Mapped[int] = mapped_column(
        ForeignKey("qualitaetsbericht.id", ondelete="CASCADE"), index=True
    )
    fachabteilung_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("fachabteilung.id", ondelete="CASCADE"), index=True
    )
    
    ops_code: Mapped[str] = mapped_column(String(15), index=True)
    anzahl: Mapped[Optional[int]] = mapped_column(Integer)
    datenschutz: Mapped[bool] = mapped_column(Boolean, default=False)
    
    # Relationships
    qualitaetsbericht: Mapped["Qualitaetsbericht"] = relationship(
        back_populates="prozeduren"
    )
    fachabteilung: Mapped[Optional["Fachabteilung"]] = relationship(
        back_populates="prozeduren"
    )


class Leistungsangebot(Base):
    """Medizinisch-pflegerische & nicht-medizinische Angebote."""
    
    __tablename__ = "leistungsangebot"
    
    id: Mapped[int] = mapped_column(primary_key=True)
    qualitaetsbericht_id: Mapped[int] = mapped_column(
        ForeignKey("qualitaetsbericht.id", ondelete="CASCADE"), index=True
    )
    
    typ: Mapped[str] = mapped_column(String(10))  # "MP" oder "NM"
    schluessel: Mapped[str] = mapped_column(String(10), index=True)
    erlaeuterungen: Mapped[Optional[str]] = mapped_column(Text)
    
    # Relationships
    qualitaetsbericht: Mapped["Qualitaetsbericht"] = relationship(
        back_populates="leistungsangebote"
    )


class PersonalAerzte(Base):
    """Ärztliches Personal (aggregiert pro Krankenhaus)."""
    
    __tablename__ = "personal_aerzte"
    
    id: Mapped[int] = mapped_column(primary_key=True)
    qualitaetsbericht_id: Mapped[int] = mapped_column(
        ForeignKey("qualitaetsbericht.id", ondelete="CASCADE"), unique=True
    )
    
    aerzte_ohne_belegaerzte_vk: Mapped[Optional[Decimal]] = mapped_column(
        Numeric(10, 2)
    )
    fachaerzte_vk: Mapped[Optional[Decimal]] = mapped_column(Numeric(10, 2))
    belegaerzte_anzahl: Mapped[Optional[int]] = mapped_column(Integer)
    wochenarbeitszeit: Mapped[Optional[Decimal]] = mapped_column(Numeric(5, 2))
    
    # Relationships
    qualitaetsbericht: Mapped["Qualitaetsbericht"] = relationship(
        back_populates="personal_aerzte"
    )


class PersonalPflege(Base):
    """Pflegepersonal (aggregiert pro Krankenhaus)."""
    
    __tablename__ = "personal_pflege"
    
    id: Mapped[int] = mapped_column(primary_key=True)
    qualitaetsbericht_id: Mapped[int] = mapped_column(
        ForeignKey("qualitaetsbericht.id", ondelete="CASCADE"), unique=True
    )
    
    gesundheits_krankenpfleger_vk: Mapped[Optional[Decimal]] = mapped_column(
        Numeric(10, 2)
    )
    altenpfleger_vk: Mapped[Optional[Decimal]] = mapped_column(Numeric(10, 2))
    krankenpflegehelfer_vk: Mapped[Optional[Decimal]] = mapped_column(Numeric(10, 2))
    pflegehelfer_vk: Mapped[Optional[Decimal]] = mapped_column(Numeric(10, 2))
    med_fachangestellte_vk: Mapped[Optional[Decimal]] = mapped_column(Numeric(10, 2))
    wochenarbeitszeit: Mapped[Optional[Decimal]] = mapped_column(Numeric(5, 2))
    
    # Relationships
    qualitaetsbericht: Mapped["Qualitaetsbericht"] = relationship(
        back_populates="personal_pflege"
    )


class MetadataLookup(Base):
    """Generischer Katalog für Metadaten aus Excel-Listen."""
    
    __tablename__ = "metadata_lookup"
    __table_args__ = (
        UniqueConstraint("katalog", "code", name="uq_metadata_code"),
    )
    
    id: Mapped[int] = mapped_column(primary_key=True)
    katalog: Mapped[str] = mapped_column(String(50), index=True)  # z.B. "A-5"
    code: Mapped[str] = mapped_column(String(50), index=True)     # z.B. "MP01"
    bezeichnung: Mapped[Optional[str]] = mapped_column(Text)
    kommentar: Mapped[Optional[str]] = mapped_column(Text)


class ICDKapitel(Base):
    """ICD-10-GM Kapitel."""
    
    __tablename__ = "icd_kapitel"
    
    nummer: Mapped[str] = mapped_column(String(10), primary_key=True)
    bezeichnung: Mapped[str] = mapped_column(Text)
    
    gruppen: Mapped[list["ICDGruppe"]] = relationship(back_populates="kapitel")
    entries: Mapped[list["ICDEntry"]] = relationship(back_populates="kapitel")


class ICDGruppe(Base):
    """ICD-10-GM Gruppe."""
    
    __tablename__ = "icd_gruppe"
    
    von_code: Mapped[str] = mapped_column(String(20), primary_key=True)
    bis_code: Mapped[str] = mapped_column(String(20))
    kapitel_nummer: Mapped[str] = mapped_column(ForeignKey("icd_kapitel.nummer"))
    bezeichnung: Mapped[str] = mapped_column(Text)
    
    kapitel: Mapped["ICDKapitel"] = relationship(back_populates="gruppen")
    entries: Mapped[list["ICDEntry"]] = relationship(back_populates="gruppe")


class ICDEntry(Base):
    """ICD-10-GM Hauptkatalog."""
    
    __tablename__ = "icd_entry"
    
    code: Mapped[str] = mapped_column(String(20), primary_key=True)
    text: Mapped[str] = mapped_column(Text)
    kapitel_nummer: Mapped[Optional[str]] = mapped_column(ForeignKey("icd_kapitel.nummer"))
    gruppe_code: Mapped[Optional[str]] = mapped_column(ForeignKey("icd_gruppe.von_code"))
    
    kapitel: Mapped["ICDKapitel"] = relationship(back_populates="entries")
    gruppe: Mapped["ICDGruppe"] = relationship(back_populates="entries")


class OPSKapitel(Base):
    """OPS Kapitel."""
    
    __tablename__ = "ops_kapitel"
    
    nummer: Mapped[str] = mapped_column(String(10), primary_key=True)
    bezeichnung: Mapped[str] = mapped_column(Text)
    
    gruppen: Mapped[list["OPSGruppe"]] = relationship(back_populates="kapitel")
    entries: Mapped[list["OPSEntry"]] = relationship(back_populates="kapitel")


class OPSGruppe(Base):
    """OPS Gruppe."""
    
    __tablename__ = "ops_gruppe"
    
    von_code: Mapped[str] = mapped_column(String(20), primary_key=True)
    bis_code: Mapped[str] = mapped_column(String(20))
    kapitel_nummer: Mapped[str] = mapped_column(ForeignKey("ops_kapitel.nummer"))
    bezeichnung: Mapped[str] = mapped_column(Text)
    
    kapitel: Mapped["OPSKapitel"] = relationship(back_populates="gruppen")
    entries: Mapped[list["OPSEntry"]] = relationship(back_populates="gruppe")


class OPSEntry(Base):
    """OPS Katalog."""
    
    __tablename__ = "ops_entry"
    
    code: Mapped[str] = mapped_column(String(20), primary_key=True)
    text: Mapped[str] = mapped_column(Text)
    kapitel_nummer: Mapped[Optional[str]] = mapped_column(ForeignKey("ops_kapitel.nummer"))
    gruppe_code: Mapped[Optional[str]] = mapped_column(ForeignKey("ops_gruppe.von_code"))
    
    kapitel: Mapped["OPSKapitel"] = relationship(back_populates="entries")
    gruppe: Mapped["OPSGruppe"] = relationship(back_populates="entries")


class ImportLog(Base):
    """Protokoll für Fehlerbehandlung."""
    
    __tablename__ = "import_log"
    
    id: Mapped[int] = mapped_column(primary_key=True)
    dateiname: Mapped[str] = mapped_column(String(255))
    status: Mapped[str] = mapped_column(String(20))  # success/error/skipped
    fehler_nachricht: Mapped[Optional[str]] = mapped_column(Text)
    importiert_am: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow
    )




def get_engine(connection_string: str = "postgresql://gba:gba_secret@localhost:5432/qualitaetsberichte"):
    """Create database engine."""
    return create_engine(connection_string, echo=False)


def create_tables(engine):
    """Create all tables in the database."""
    Base.metadata.create_all(engine)


def drop_tables(engine):
    """Drop all tables from the database."""
    Base.metadata.drop_all(engine)
