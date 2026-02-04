# gba-xml-tools

Parser für **G-BA Qualitätsberichte** (Gemeinsamer Bundesausschuss) im XML-Format mit Import in PostgreSQL.

## Features

- 📋 **XML-Parsing** aller Qualitätsbericht-Daten (Stammdaten, Fachabteilungen, Diagnosen, Prozeduren)
- 🗄️ **PostgreSQL-Import** mit vollständigem Datenbankschema
- 📍 **Geocoding** von Krankenhaus-Adressen für Kartenvisualisierung
- 📊 **ICD-10 & OPS Katalog-Import** für Diagnose- und Prozedurbezeichnungen
- ✅ **XSD-Validierung** der XML-Dateien

## Voraussetzungen

- Python 3.13+
- Docker (für PostgreSQL)
- [uv](https://docs.astral.sh/uv/) (empfohlen) oder pip

## Installation

```bash
# Repository klonen
git clone https://github.com/your-username/gba-xml-parser.git
cd gba-xml-parser

# Dependencies installieren
uv sync

# PostgreSQL starten
docker compose up -d
```

## Daten beschaffen

Die XML-Dateien der Qualitätsberichte können vom G-BA heruntergeladen werden:
- [G-BA Qualitätsberichte](https://www.g-ba.de/themen/qualitaetssicherung/datenerhebung-zur-qualitaetssicherung/datenerhebung-qualitaetsbericht/)

Für den Import werden die Dateien in `data/xml/` abgelegt.

## Verwendung

### XML-Import

```bash
# Einzelne Datei testen (Dry-Run)
uv run gba-import --file data/xml/260100147-773063000-2023-xml.xml --dry-run

# Alle Dateien importieren
uv run gba-import

# Mit Limit (für Tests)
uv run gba-import --limit 10

# Mit XSD-Validierung
uv run gba-import --xsd Berichtsjahr-2023_XML-Schema-C1.xsd
```

### Geocoding

Krankenhaus-Adressen mit Koordinaten anreichern:

```bash
# Alle Krankenhäuser geocodieren (~30 Minuten)
uv run gba-import --geocode

# Nur einige zum Testen
uv run gba-import --geocode --geocode-limit 10
```

### Katalog-Import

ICD-10 und OPS Kataloge importieren:

```bash
uv run gba-import --import-catalogs
```

## Datenbankschema

| Tabelle | Beschreibung |
|---------|-------------|
| `qualitaetsbericht` | Krankenhaus-Stammdaten (inkl. Geo-Koordinaten) |
| `fachabteilung` | Organisationseinheiten |
| `diagnose` | Hauptdiagnosen nach ICD-10 |
| `prozedur` | Prozeduren nach OPS |
| `leistungsangebot` | Medizinische Leistungen |
| `personal_aerzte` | Ärztliches Personal |
| `personal_pflege` | Pflegepersonal |
| `icd_entry` | ICD-10 Katalog |
| `ops_entry` | OPS Katalog |

## Entwicklung

```bash
# Datenbank-CLI
docker exec -it gba-postgres psql -U gba -d qualitaetsberichte

# Beispielabfrage: Krankenhäuser mit Koordinaten
SELECT name, ort, latitude, longitude 
FROM qualitaetsbericht 
WHERE latitude IS NOT NULL 
LIMIT 10;
```

## Lizenz

MIT License - siehe [LICENSE](LICENSE)
