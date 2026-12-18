"""B · parking HTTP routes. Placeholder until the parking merge.

Only the fixture comparison is served (labeled source=fixture); every other parking
path falls through to the app's 503 feature_pending catch-all.
"""

from fastapi import APIRouter, Depends, Query

from ..core import auth
from ..core.auth import Owner
from . import service

router = APIRouter()


@router.get("/parking/compare")
def compare(lat: float | None = Query(None, ge=-90, le=90), lon: float | None = Query(None, ge=-180, le=180),
            radius_m: int = Query(1000, ge=50, le=5000), days: int = Query(90),
            category: str = Query("both", pattern="^(theft|from_vehicle|both)$"),
            sort: str = Query("recommended", pattern="^(recommended|coverage|reports|distance)$"),
            who: Owner = Depends(auth.owner)):
    query = {"lat": lat, "lon": lon, "radius_m": radius_m, "days": days, "category": category, "sort": sort}
    return service.compare_parking(who.owner_id, query)
