# AutoEye recovery replay

These three original Blender renders depict a fictional SUV in a synthetic parking lot. They contain no real plates, people or locations. Use the original JPEG bytes for this replay.

| File | Use |
| --- | --- |
| rear.jpg | Reference for the seeded veh-demo SUV with a roof rack and blue sticker |
| exit-01.jpg | Bare-roof lookalike. 50 of 70 known points match |
| exit-02.jpg | Rack and sticker both visible. 70 of 70 known points match |

The local matcher uses OpenCV SIFT in a manually selected single-car region, brightness, roof contrast and sticker color. Only these reviewed poses support the distinctive cues. Other inputs can yield a low-information lead for manual inspection. There is no general vehicle, face or plate detector in this replay. Re-encoded or unknown frames have no approved mask plan and are withheld. Only the exact three reviewed images can produce masked JPEG exports.

The public text comparison uses a separate example with a visible make and unknown sticker. It has 60 known points. A score cannot establish identity.
