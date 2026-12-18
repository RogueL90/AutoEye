# Parking fixtures

Original, computer-rendered test media. No real people, vehicles, registration plates, locations or camera footage were used. The parking space positions and timestamps are illustrative. Keep this dataset labeled **synthetic replay**. These files exercise the actual video decoder, tracker and recorder. They provide no real-world accuracy evidence.

| Input | Purpose |
|---|---|
| west-session.mp4 | 960 × 540 H.264, 25 fps, 40 seconds. A passerby at 7–10 s, a door interaction at 14–17 s, departure at 25–29 s and an empty stall until the end. |
| front.jpg and rear.jpg | Two independent render angles of the silver SUV with black roof bars and a blue sticker. |
| exit-01.jpg and exit-02.jpg | A similar vehicle with a bare roof at T+45 s, followed by the roof rack vehicle at T+95 s on the replay clock. |
| west-secondary.jpg | Preview-only snapshot. This camera cannot arm a recorder. |
| east-session.mp4 | Stationary 40 s replay for the E2 negative control. |
| reports.json | Synthetic report identifiers and relative occurrence days. A duplicate is intentional. |

The manifest uses meters east and north from each WGS84 lot center. Stalls are 5.6 m × 3 m. The normalized W3 box on the upright main frame is [0.24, 0.31, 0.34, 0.39]. The second angle and east footprint are illustrative estimates. Visibility and the right to record are distinct. W2 is an empty space in a recordable view.

## Rebuild from original geometry

The prebuilt files work without Blender. To regenerate from the repository root, use a separate Python 3.11 environment for Blender, then the project's normal Python environment for Pillow. FFmpeg with libx264 must be on PATH.

```sh
python3.11 -m venv .autoeye/scene-tools
.autoeye/scene-tools/bin/python -m pip install bpy==4.5.18
.autoeye/scene-tools/bin/python fixtures/parking/scene.py .autoeye/frames
python fixtures/parking/encode.py .autoeye/frames
```

Use an empty output folder for a new scene. Existing PNGs allow an interrupted render to resume. Frame numbers are zero-based. Encoding preserves the 1,000 frame timeline. Pixel hashes can vary with the render device or codec version.

The AutoEye team may use and redistribute these original synthetic fixtures with the project, demos and test suite. No third-party imagery or external model weights are bundled.
