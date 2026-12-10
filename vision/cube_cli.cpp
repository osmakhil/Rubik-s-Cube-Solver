// cube_cli.cpp
// A tiny command-line bridge between the OpenCV recognition stage (Python) and
// the existing Korf IDA* solver. It speaks a canonical 54-character "facelet"
// string so the vision code never has to know how the cube is encoded inside
// the solver.
//
// Facelet string format (54 chars, no spaces), face order U L F R B D, and
// within each face row-major (r0c0 r0c1 r0c2 r1c0 r1c1 r1c2 r2c0 r2c1 r2c2):
//
//        U U U
//        U U U
//        U U U
//  L L L F F F R R R B B B
//  ...
//        D D D
//
// Colors are single letters: W G R B O Y  (matching RubiksCube::COLOR order).
//
// Usage:
//   cube_cli scramble <N> [dbDir]     -> prints a canonical string for a random
//                                        N-move scramble (moves go to stderr)
//   cube_cli solve    <STATE> [dbDir] -> prints the solution moves
//
// dbDir defaults to "PatternDatabase". Run from the repository root so the
// default .dat paths resolve.

#include "../Model/RubiksCube_Bitboard.hpp"
#include "../Solver/IDAStarSolver.hpp"
#include <algorithm>
#include <array>
#include <exception>
#include <iostream>
#include <string>

using namespace std;

// (row,col) -> stored sticker index; 8 is the (unstored) center.
static const int kArr[3][3] = {{0, 1, 2}, {7, 8, 3}, {6, 5, 4}};

static int letterToColor(char c) {
  switch (c) {
  case 'W':
    return 0; // WHITE
  case 'G':
    return 1; // GREEN
  case 'R':
    return 2; // RED
  case 'B':
    return 3; // BLUE
  case 'O':
    return 4; // ORANGE
  case 'Y':
    return 5; // YELLOW
  default:
    return -1;
  }
}

// Serialize a cube to the canonical 54-char string.
static string toFacelets(const RubiksCubeBitboard &cube) {
  using F = RubiksCube::FACE;
  const F order[6] = {F::UP, F::LEFT, F::FRONT, F::RIGHT, F::BACK, F::DOWN};
  string s;
  s.reserve(54);
  for (F face : order)
    for (int r = 0; r < 3; ++r)
      for (int c = 0; c < 3; ++c)
        s += RubiksCube::getColorLetter(cube.getColor(face, r, c));
  return s;
}

// Build a bitboard cube from a canonical 54-char string. Returns false if the
// string is malformed (wrong length or an unknown color letter).
static bool fromFacelets(const string &s, RubiksCubeBitboard &cube) {
  if (s.size() != 54)
    return false;
  for (int f = 0; f < 6; ++f) {
    uint64_t fb = 0;
    for (int r = 0; r < 3; ++r) {
      for (int c = 0; c < 3; ++c) {
        char ch = s[f * 9 + r * 3 + c];
        int color = letterToColor(ch);
        if (color < 0)
          return false;
        int idx = kArr[r][c];
        if (idx == 8) {
          if (color != f)
            return false;
          continue;
        }
        fb |= (uint64_t)(1u << color) << (8 * idx);
      }
    }
    cube.bitboard[f] = fb;
  }
  return true;
}

// Cheap sanity check: each of the 6 colors must appear exactly 9 times.
static bool colorsBalanced(const string &s) {
  int count[6] = {0, 0, 0, 0, 0, 0};
  for (char ch : s) {
    int c = letterToColor(ch);
    if (c < 0)
      return false;
    count[c]++;
  }
  for (int i = 0; i < 6; ++i)
    if (count[i] != 9)
      return false;
  return true;
}

// Check cubie identities before using them to index the pattern tables.
static bool hasUniqueCubies(const RubiksCubeBitboard &cube) {
  RubiksCubeBitboard solved;
  auto sorted = [](string colors) {
    sort(colors.begin(), colors.end());
    return colors;
  };

  array<string, 8> expectedCorners;
  for (int slot = 0; slot < 8; ++slot)
    expectedCorners[solved.getCornerIndex(slot)] =
        sorted(solved.getCornerColorString(slot));

  array<bool, 8> corners{};
  for (int slot = 0; slot < 8; ++slot) {
    auto colors = sorted(cube.getCornerColorString(slot));
    int piece = cube.getCornerIndex(slot);
    if (corners[piece] || colors != expectedCorners[piece])
      return false;
    corners[piece] = true;
  }

  array<bool, 12> edges{};
  for (int slot = 0; slot < 12; ++slot) {
    unsigned piece = cube.getEdgeIndex(slot);
    if (piece >= edges.size() || edges[piece])
      return false;
    edges[piece] = true;
  }
  return true;
}

int main(int argc, char **argv) try {
  if (argc < 3) {
    cerr << "usage:\n"
         << "  cube_cli scramble <N> [dbDir]\n"
         << "  cube_cli solve <STATE> [dbDir]\n";
    return 2;
  }

  string cmd = argv[1];
  string dbDir = (argc >= 4) ? argv[3] : "PatternDatabase";

  if (cmd == "scramble") {
    size_t parsed = 0;
    int n = stoi(argv[2], &parsed);
    if (parsed != string(argv[2]).size() || n < 0 || n > 1000) {
      cerr << "ERROR: scramble length must be an integer from 0 to 1000.\n";
      return 2;
    }
    RubiksCubeBitboard cube;
    auto moves = cube.randomShuffleCube(n);
    cerr << "scramble moves:";
    for (auto m : moves)
      cerr << " " << RubiksCube::getMove(m);
    cerr << "\n";
    cout << toFacelets(cube) << "\n";
    return 0;
  }

  if (cmd == "solve") {
    string state = argv[2];
    if (!colorsBalanced(state)) {
      cerr << "ERROR: invalid cube state (each color must appear 9 times; "
              "check the recognition step).\n";
      return 1;
    }
    RubiksCubeBitboard cube;
    if (!fromFacelets(state, cube)) {
      cerr << "ERROR: malformed state string.\n";
      return 1;
    }

    if (!hasUniqueCubies(cube)) {
      cerr << "ERROR: sticker colors do not form the expected cube pieces.\n";
      return 1;
    }

    IDAstarSolver<RubiksCubeBitboard, HashBitboard> solver(
        cube, dbDir + "/cornerDepth8.dat", dbDir + "/edgeDepth10_1.dat",
        dbDir + "/edgeDepth10_2.dat");

    auto solution = solver.solve();

    // Verify before trusting the output.
    RubiksCubeBitboard check = cube;
    for (auto m : solution)
      check.move(m);
    if (!check.isSolved()) {
      cerr << "ERROR: produced moves do not solve the cube.\n";
      return 1;
    }

    for (size_t i = 0; i < solution.size(); ++i)
      cout << RubiksCube::getMove(solution[i]) << (i + 1 < solution.size() ? " " : "");
    cout << "\n";
    cerr << "solution length: " << solution.size() << "\n";
    return 0;
  }

  cerr << "unknown command: " << cmd << "\n";
  return 2;
} catch (const std::exception &err) {
  cerr << "ERROR: " << err.what() << "\n";
  return 1;
} catch (const char *err) {
  cerr << "ERROR: " << err << "\n";
  return 1;
}
