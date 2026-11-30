#include "IDAStarSolver.hpp"
#include "../Model/RubiksCube_1DArray.hpp"
#include "../Model/RubiksCube_3DArray.hpp"
#include "../Model/RubiksCube_Bitboard.hpp"
#include <algorithm>
#include <string>
#include <climits>
#include <string>
#include <cassert>
#include <queue>
#include <stdexcept>

template <typename T, typename H> void IDAstarSolver<T, H>::resetStructure() {
  moves.clear();
  move_done.clear();
  visited.clear();
}

template <typename T, typename H>
IDAstarSolver<T, H>::IDAstarSolver(T _rubiksCube,
                                   std::string cornerDatabasePath,
                                   std::string edgeDatabasePath1,
                                   std::string edgeDatabasePath2)
    : edgeDB1({0, 2, 4, 7, 8, 10}), edgeDB2({1, 3, 5, 6, 9, 11}) {
    rubiksCube = _rubiksCube;
    if (!cornerDatabasePath.empty())
      hasCornerDB = cornerDB.fromFile(cornerDatabasePath);
    if (!edgeDB1.fromFile(edgeDatabasePath1) ||
        !edgeDB2.fromFile(edgeDatabasePath2))
      throw std::runtime_error("Could not load both edge pattern databases");
}

template <typename T, typename H>
int IDAstarSolver<T, H>::heuristic(const T &cube) const {
  auto known = [](int estimate) { return estimate == 15 ? 0 : estimate; };
  return std::max({hasCornerDB ? known(cornerDB.getNumMoves(cube)) : 0,
                   known(edgeDB1.getNumMoves(cube)),
                   known(edgeDB2.getNumMoves(cube))});
}

template <typename T, typename H>
int IDAstarSolver<T, H>::dfs(T &cube, int depth, int bound, int lastMove) {
  int h = heuristic(cube);
  int f = depth + h;
  if (f > bound)
    return f; // exceeded bound — return new minimum
  if (cube.isSolved())
    return -1;

  int next_bound = INT_MAX;
  for (int i = 0; i < 18; i++) {
    // Same‑face pruning: skip if same face group as last move
    if (lastMove != -1 && (i / 3 == lastMove / 3))
      continue;

    cube.move(RubiksCube::MOVE(i));
    moves.push_back(RubiksCube::MOVE(i));

    int result = dfs(cube, depth + 1, bound, i);
    if (result == -1)
      return -1; // solution found
    if (result < next_bound)
      next_bound = result;

    moves.pop_back();
    cube.invert(RubiksCube::MOVE(i));
  }
  return next_bound;
}

template <typename T, typename H>
std::vector<RubiksCube::MOVE> IDAstarSolver<T, H>::solve() {
  int bound = heuristic(rubiksCube);
  while (true) {
    T cube = rubiksCube; // work on a copy
    moves.clear();
    int result = dfs(cube, 0, bound, -1);
    if (result == -1)
      return moves; // solved
    if (result == INT_MAX)
      return {};    // should never happen
    bound = result; // increase bound and retry
  }
}

// Explicit template instantiations
template class IDAstarSolver<RubiksCube3dArray, Hash3d>;
template class IDAstarSolver<RubiksCube1dArray, Hash1d>;
template class IDAstarSolver<RubiksCubeBitboard, HashBitboard>;
