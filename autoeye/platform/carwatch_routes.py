"""A · Car watch routes: mark a car in a public camera picture and follow it."""

from fastapi import APIRouter, Depends, Path, Query
from fastapi.responses import FileResponse
from pydantic import Field, field_validator

from ..contracts import Strict
from ..core import auth
from ..core.auth import Owner
from . import carsim, carwatch

router = APIRouter(tags=["car watch"])


class CarWatchCreate(Strict):
    camera_id: str = Field(min_length=1, max_length=200)
    camera_name: str = Field(min_length=1, max_length=200)
    lat: float | None = Field(default=None, ge=-90, le=90)
    lon: float | None = Field(default=None, ge=-180, le=180)
    roi: list[float] = Field(min_length=4, max_length=4)
    label: str | None = Field(default=None, max_length=60)

    @field_validator("roi")
    @classmethod
    def inside_frame(cls, roi):
        x, y, w, h = roi
        if not (0 <= x < 1 and 0 <= y < 1 and 0.005 <= w <= 1 and 0.005 <= h <= 1
                and x + w <= 1.001 and y + h <= 1.001):
            raise ValueError("Draw the box inside the picture")
        return roi


@router.post("/car-watches", status_code=201)
async def create(body: CarWatchCreate, who: Owner = Depends(auth.owner)):
    return await carwatch.create(who.owner_id, body)


@router.get("/car-watches")
def list_watches(who: Owner = Depends(auth.owner)):
    return {"items": carwatch.list_for(who.owner_id), "poll_seconds": carwatch.poll_seconds()}


@router.get("/car-watches/simulations")
def simulations(who: Owner = Depends(auth.owner)):
    return {"items": carsim.scenarios()}


@router.post("/car-watches/simulations/{name}/start", status_code=201)
async def start_simulation(name: str = Path(pattern=r"^[a-z0-9-]{1,40}$"), who: Owner = Depends(auth.owner)):
    return await carsim.start(who.owner_id, name)


@router.get("/car-watches/simulations/{name}/clip")
def simulation_clip(name: str = Path(pattern=r"^[a-z0-9-]{1,40}$"), who: Owner = Depends(auth.owner)):
    return FileResponse(carsim.clip_path(name), media_type="video/mp4",
                        headers={"Cache-Control": "private, max-age=300", "X-Content-Type-Options": "nosniff"})


@router.get("/car-watches/{watch_id}")
def get_watch(watch_id: str, who: Owner = Depends(auth.owner)):
    return carwatch.get(who.owner_id, watch_id)


@router.get("/car-watches/{watch_id}/image")
def image(watch_id: str, kind: str = Query("latest", pattern="^(reference|latest|cutout)$"),
          who: Owner = Depends(auth.owner)):
    path = carwatch.image_path(who.owner_id, watch_id, kind)
    return FileResponse(path, media_type="image/png" if kind == "cutout" else "image/jpeg",
                        headers={"Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"})


@router.post("/car-watches/{watch_id}/check")
async def check_now(watch_id: str, who: Owner = Depends(auth.owner)):
    return await carwatch.check(who.owner_id, watch_id, force=True)


@router.post("/car-watches/{watch_id}/stop")
def stop(watch_id: str, who: Owner = Depends(auth.owner)):
    return carwatch.stop(who.owner_id, watch_id)
