import math
import re
from dataclasses import dataclass
from typing import Optional

from fastapi import HTTPException, status


GEOFENCE_ERROR = "DabbaDrop is currently live only in Dehradun, Chandigarh & Bangalore"


@dataclass(frozen=True)
class CityBounds:
    key: str
    name: str
    prefix: str
    center_lat: float
    center_lng: float
    min_lat: float
    max_lat: float
    min_lng: float
    max_lng: float
    avg_pickup_minutes: int


CITIES: dict[str, CityBounds] = {
    "dehradun": CityBounds(
        key="dehradun",
        name="Dehradun",
        prefix="248",
        center_lat=30.3165,
        center_lng=78.0322,
        min_lat=30.15,
        max_lat=30.50,
        min_lng=77.80,
        max_lng=78.25,
        avg_pickup_minutes=22,
    ),
    "chandigarh": CityBounds(
        key="chandigarh",
        name="Chandigarh",
        prefix="160",
        center_lat=30.7333,
        center_lng=76.7794,
        min_lat=30.58,
        max_lat=30.86,
        min_lng=76.62,
        max_lng=76.95,
        avg_pickup_minutes=18,
    ),
    "bangalore": CityBounds(
        key="bangalore",
        name="Bangalore",
        prefix="560",
        center_lat=12.9716,
        center_lng=77.5946,
        min_lat=12.75,
        max_lat=13.20,
        min_lng=77.35,
        max_lng=77.85,
        avg_pickup_minutes=26,
    ),
}

PREFIX_TO_CITY = {cfg.prefix: key for key, cfg in CITIES.items()}


def haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    """Return great-circle distance in kilometers between two WGS-84 coordinates."""
    r = 6371.0
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    d_phi = math.radians(lat2 - lat1)
    d_lambda = math.radians(lng2 - lng1)
    a = math.sin(d_phi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(d_lambda / 2) ** 2
    return 2 * r * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def infer_city_from_pincode(pincode: str) -> str:
    clean = pincode.strip()
    if not re.fullmatch(r"(248|160|560)\d{3}", clean):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=GEOFENCE_ERROR)
    return PREFIX_TO_CITY[clean[:3]]


def verify_serviceable_location(
    pincode: str,
    city: Optional[str] = None,
    lat: Optional[float] = None,
    lng: Optional[float] = None,
) -> tuple[str, float, float]:
    """
    Validate 3-city geo-fence guardrail:
      1) Pincode prefix must be 248xxx, 160xxx, or 560xxx.
      2) Optional city must match the pincode's city.
      3) Optional (lat, lng) must fall inside the city's bounding box; defaults to city center when omitted.
    """
    resolved_city = infer_city_from_pincode(pincode)
    if city is not None:
        normalized_city = city.strip().lower()
        if normalized_city not in CITIES:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=GEOFENCE_ERROR)
        if normalized_city != resolved_city:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Pincode {pincode} belongs to {CITIES[resolved_city].name}, not {CITIES[normalized_city].name}.",
            )

    bounds = CITIES[resolved_city]
    use_lat = bounds.center_lat if lat is None else lat
    use_lng = bounds.center_lng if lng is None else lng

    if not (bounds.min_lat <= use_lat <= bounds.max_lat and bounds.min_lng <= use_lng <= bounds.max_lng):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"GPS coordinates ({use_lat:.4f}, {use_lng:.4f}) lie outside {bounds.name} serviceable bounds.",
        )

    return resolved_city, use_lat, use_lng
