
#include "../Model/RubiksCube.hpp"
#include <unordered_map>
#include <utility>
#include <vector>
#include <string>
// #include "../Model/PatternDatabase/PatternDatabase.h"
#include "../PatternDatabase/CornerPatternDatabase.hpp"
#include "../PatternDatabase/EdgePatternDatabase.hpp"
// // #include <climits>  // moved to cpp  // moved to cpp
#ifndef RUBIKS_CUBE_SOLVER_IDASTARSOLVER_H
#define RUBIKS_CUBE_SOLVER_IDASTARSOLVER_H

template <typename T, typename H> class IDAstarSolver {
private:
  CornerPatternDatabase cornerDB;
  bool hasCornerDB = false;
  EdgePatternDatabase edgeDB1;
  EdgePatternDatabase edgeDB2;

  vector<RubiksCube::MOVE> moves;
  unordered_map<T, RubiksCube::MOVE, H> move_done;
  unordered_map<T, bool, H> visited;

  struct Node {
    T cube;
    int depth;
    int estimate;

    Node(T _cube, int _depth, int _estimate)
        : cube(_cube), depth(_depth), estimate(_estimate) {};
  };

  struct compareCube {
    bool operator()(pair<Node, int> const &p1, pair<Node, int> const &p2) {
      auto n1 = p1.first, n2 = p2.first;
      if (n1.depth + n1.estimate == n2.depth + n2.estimate) {
        return n1.estimate > n2.estimate;
      } else
        return n1.depth + n1.estimate > n2.depth + n2.estimate;
    }
  };

  void resetStructure();

  // The recursive depth‑first search used by IDA*
  int heuristic(const T &cube) const;
  int dfs(T &cube, int depth, int bound, int lastMove);

public:
  T rubiksCube;

  IDAstarSolver(T _rubiksCube, std::string cornerDatabasePath,
                std::string edgeDatabasePath1, std::string edgeDatabasePath2);

  vector<RubiksCube::MOVE> solve();
};

#endif // RUBIKS_CUBE_SOLVER_IDASTARSOLVER_H