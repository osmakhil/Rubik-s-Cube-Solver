# OpenCV cube recognition

Follow the [root README](../README.md) to install the Python dependencies,
compile the C++ bridge, and run the camera-free demo. The demo renders six
images from a legal scramble and compares the recovered 54 sticker labels
against the original string before solving.

## Use your own photos

Put one image per face in a directory, for six images total. Use the solver's
color scheme (U/L/F/R/B/D = white/green/red/blue/orange/yellow). Keep the lighting
consistent and use tightly framed, square-on photos. Photograph the side faces
with the white face above them. In the white face image, the red edge should be
at the bottom of the frame. In the yellow face image, the red edge should be at
the top. Here “red edge” means the border adjoining the red center face,
regardless of its current sticker colors.

```sh
.venv/bin/python vision/recognize.py recognize --dir path/to/photos --solve
```

Omit `--solve` to print only the detected state. The program detects a face
quadrilateral when possible and otherwise samples the full image. It samples a
3×3 grid and matches each sticker to the nearest center color in CIELAB.
Center colors establish face identity. The grid orientation comes from the
photo. Glare and lighting changes can cause misclassification.

Each color must appear nine times. The C++ bridge also checks the centers and
cubie identities before using the pattern tables. Full reachability checking
would additionally require validating twists, flips, and permutation parity.
Hard inputs can hit the Python solver timeout.

## Facelet format

The string lists faces in U, L, F, R, B, D order and stickers in row-major order
within each face. The two bundled edge tables are required. The legacy corner
table is optional. The solver checks the actual cube to identify a solved state
and the bridge checks the returned moves by replaying them.
