# Rubik’s Cube Solver

A C++ Rubik’s Cube solver using pattern-database-guided IDA*, with a Python
OpenCV front end. Six face images become a 54-character sticker string, which
the solver converts into a move sequence. The command-line bridge replays the
moves to verify that they solve the supplied cube.

## Try the OpenCV demo

From the repository root, with Python 3 and a C++17 compiler:

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r vision/requirements.txt
c++ -std=c++17 -O2 vision/cube_cli.cpp \
  Model/RubiksCube.cpp Model/RubiksCube_Bitboard.cpp \
  Model/RubiksCube_1DArray.cpp Model/RubiksCube_3DArray.cpp \
  Solver/IDAStarSolver.cpp PatternDatabase/PatternDatabase.cpp \
  PatternDatabase/NibbleArray.cpp PatternDatabase/CornerPatternDatabase.cpp \
  PatternDatabase/EdgePatternDatabase.cpp PatternDatabase/Math.cpp \
  -o vision/cube_cli
.venv/bin/python vision/recognize.py selftest
```

This renders a short scramble as six PNGs in `vision/out/selftest/`, reads them back,
checks that all 54 sticker labels match, and prints a verified solution.
See [the vision guide](vision/README.md) for photo capture and input details.
The included pattern tables guide search. Solution lengths may be non-minimal.
