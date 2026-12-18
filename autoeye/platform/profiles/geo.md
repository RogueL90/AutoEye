# AutoEye Geo

Bounds where a missing car could have travelled since it was last seen. AutoEye uses this to decide which permitted cameras are worth checking.

## Try it

- “Show a 15-minute search area at the demo lot.”
- “Search area for 1 hour from the east lot at 15 mph.”
- “30 minute area from Exit 02.”

## What the public sample does

It computes an **illustrative radius**: assumed average speed × elapsed time (default 25 km/h). It draws a 48-vertex geodesic circle on WGS84 around a bundled demo location and reports the radius, the measured area and every assumption. 15 minutes at 25 km/h gives 6.25 km.

## Limitations

- The result is **not a sighting** and not the car's location. It is not a probability map and implies no route.
- The public sample only accepts bundled demo locations (West lot, East lot, Exit 01, Exit 02). It does not accept coordinates or addresses. Windows are limited to 1–120 minutes and speeds to 5–130 km/h.
- Private cases use road-based reachability (openrouteservice) when it is configured. They fall back to this labeled radius otherwise.
