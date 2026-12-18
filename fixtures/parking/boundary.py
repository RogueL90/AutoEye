"""Derive a conservative land mask from DataSF's public-domain SF Shoreline and Islands."""

import json
from pathlib import Path

import httpx
from pyproj import Transformer
from shapely import from_geojson, to_geojson
from shapely.ops import transform


def project(a, b, geometry):
    return transform(Transformer.from_crs(a, b, always_xy=True).transform, geometry)


def build():
    response = httpx.get("https://data.sf.gov/resource/txuc-3kzm.geojson", timeout=30)
    response.raise_for_status()
    geometry = from_geojson(response.content)
    local = project(4326, 26910, geometry)
    # A small inland margin avoids claiming coverage over shoreline simplification errors.
    mask = local.buffer(-8).simplify(6, preserve_topology=True)
    output = json.loads(to_geojson(project(26910, 4326, mask)))
    Path(__file__).with_name("sf-land.geojson").write_text(
        json.dumps(output, separators=(",", ":")) + "\n"
    )


if __name__ == "__main__":
    build()
