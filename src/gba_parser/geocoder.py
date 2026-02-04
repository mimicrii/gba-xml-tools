"""Geocoding module for hospital addresses using Nominatim (OpenStreetMap)."""

import logging
from decimal import Decimal
from time import sleep

from geopy.geocoders import Nominatim
from geopy.extra.rate_limiter import RateLimiter
from geopy.exc import GeocoderTimedOut, GeocoderServiceError
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from .schema import Qualitaetsbericht, get_engine

logger = logging.getLogger(__name__)


def create_geocoder() -> RateLimiter:
    """Create a rate-limited Nominatim geocoder.
    
    Returns:
        RateLimiter wrapping Nominatim with 1 request/second limit.
    """
    geolocator = Nominatim(
        user_agent="gba-qualitaetsbericht-parser/1.0 (https://github.com/gba-parser)",
        timeout=10
    )
    # Nominatim requires max 1 request per second
    return RateLimiter(geolocator.geocode, min_delay_seconds=1.1)


def build_address(hospital: Qualitaetsbericht) -> str | None:
    """Build a geocodable address string from hospital data.
    
    Args:
        hospital: Qualitaetsbericht record.
        
    Returns:
        Address string or None if insufficient data.
    """
    parts = []
    
    # Street + house number
    if hospital.strasse:
        street = hospital.strasse
        if hospital.hausnummer:
            street += f" {hospital.hausnummer}"
        parts.append(street)
    
    # PLZ + Ort
    if hospital.plz and hospital.ort:
        parts.append(f"{hospital.plz} {hospital.ort}")
    elif hospital.ort:
        parts.append(hospital.ort)
    
    # Always add Germany for better results
    parts.append("Germany")
    
    if len(parts) < 2:  # Need at least city + country
        return None
    
    return ", ".join(parts)


def geocode_hospital(geocode: RateLimiter, hospital: Qualitaetsbericht) -> tuple[Decimal, Decimal] | None:
    """Geocode a single hospital.
    
    Args:
        geocode: Rate-limited geocoder function.
        hospital: Qualitaetsbericht record.
        
    Returns:
        Tuple of (latitude, longitude) or None if geocoding failed.
    """
    address = build_address(hospital)
    if not address:
        logger.warning(f"Insufficient address data for {hospital.name} (ID: {hospital.id})")
        return None
    
    try:
        location = geocode(address)
        if location:
            return (Decimal(str(location.latitude)), Decimal(str(location.longitude)))
        else:
            # Try fallback with just PLZ + Ort
            fallback = f"{hospital.plz} {hospital.ort}, Germany" if hospital.plz and hospital.ort else None
            if fallback and fallback != address:
                location = geocode(fallback)
                if location:
                    logger.info(f"Used fallback address for {hospital.name}")
                    return (Decimal(str(location.latitude)), Decimal(str(location.longitude)))
            
            logger.warning(f"Could not geocode: {address}")
            return None
            
    except (GeocoderTimedOut, GeocoderServiceError) as e:
        logger.error(f"Geocoding error for {hospital.name}: {e}")
        return None


def geocode_hospitals(
    connection_string: str = "postgresql://gba:gba_secret@localhost:5432/qualitaetsberichte",
    limit: int | None = None,
    skip_existing: bool = True
) -> dict:
    """Geocode all hospitals in the database.
    
    Args:
        connection_string: Database connection string.
        limit: Maximum number of hospitals to geocode.
        skip_existing: Skip hospitals that already have coordinates.
        
    Returns:
        Statistics dictionary with counts.
    """
    engine = get_engine(connection_string)
    SessionLocal = sessionmaker(bind=engine)
    
    geocode = create_geocoder()
    
    stats = {
        "total": 0,
        "success": 0,
        "failed": 0,
        "skipped": 0,
    }
    
    with SessionLocal() as session:
        # Build query
        stmt = select(Qualitaetsbericht)
        if skip_existing:
            stmt = stmt.where(Qualitaetsbericht.latitude.is_(None))
        
        hospitals = session.execute(stmt).scalars().all()
        
        if limit:
            hospitals = hospitals[:limit]
        
        stats["total"] = len(hospitals)
        logger.info(f"Starting geocoding of {len(hospitals)} hospitals...")
        
        for i, hospital in enumerate(hospitals, 1):
            if i % 50 == 0:
                logger.info(f"Progress: {i}/{len(hospitals)} ({i*100//len(hospitals)}%)")
                session.commit()
            
            coords = geocode_hospital(geocode, hospital)
            
            if coords:
                hospital.latitude = coords[0]
                hospital.longitude = coords[1]
                stats["success"] += 1
                logger.debug(f"Geocoded {hospital.name}: {coords[0]}, {coords[1]}")
            else:
                stats["failed"] += 1
        
        session.commit()
    
    logger.info(f"Geocoding completed: {stats}")
    return stats
