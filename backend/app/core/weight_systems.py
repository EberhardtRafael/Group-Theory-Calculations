"""
Weight systems for multiplet diagrams (section 3.6 of the dissertation).

The simple roots are drawn as Euclidean vectors with the lengths and angles
fixed by the Cartan matrix: alpha_1 along the x axis, alpha_2 in the xy plane,
alpha_3 adding the z direction, and so on (for SU(3) this gives exactly
alpha = (1, 0), beta = (-1/2, sqrt(3)/2)). Every weight is a combination of
simple roots, so its position follows; multiplicities come from Freudenthal's
formula.

For SU(3) the physical quantum numbers (I3, Y) are also returned.
"""

from __future__ import annotations

from math import sqrt
from typing import Dict, List

from .irreps import IrrepCalculator
from .cartan import physics_name


def _cholesky(K: List[List[float]]) -> List[List[float]]:
    n = len(K)
    L = [[0.0] * n for _ in range(n)]
    for i in range(n):
        for j in range(i + 1):
            s = K[i][j] - sum(L[i][k] * L[j][k] for k in range(j))
            L[i][j] = sqrt(s) if i == j else s / L[j][j]
    return L


class WeightSystemCalculator:
    """Weight system of an irrep with plotting coordinates."""

    def __init__(self, group_name: str, dynkin_labels: List[int]):
        self.irrep = IrrepCalculator(group_name, dynkin_labels)
        self.algebra = self.irrep.algebra
        self.dynkin_labels = list(self.irrep.highest_weight)
        self.group_name = physics_name(self.irrep.series, self.irrep.rank)
        self.is_su3 = (self.irrep.series, self.irrep.rank) == ("A", 2)

    def _simple_root_vectors(self) -> List[List[float]]:
        """Euclidean simple roots, scaled so that |alpha_1| = 1."""
        alg = self.algebra
        roots = alg.simple_roots
        K = [[float(alg.inner(a, b)) for b in roots] for a in roots]
        L = _cholesky(K)
        unit = L[0][0]
        return [[x / unit for x in row] for row in L]

    def get_weight_system(self) -> Dict:
        weights, mults = self.irrep.calculate_weights()
        alg = self.algebra
        basis = self._simple_root_vectors()
        n = alg.rank
        points = []
        for w, m in zip(weights, mults):
            c = [float(x) for x in alg.to_root_coords(tuple(w))]
            pos = [sum(c[i] * basis[i][k] for i in range(n)) for k in range(n)]
            pos = [round(x, 12) + 0.0 for x in pos]
            point = {
                "dynkin": w,
                "multiplicity": m,
                "position": pos[:3],
                "h1": w[0],
                "h2": w[1] if n > 1 else 0,
            }
            if self.is_su3:
                # Physical quantum numbers: I3 = a1/2, Y = (a1 + 2 a2)/3
                point["i3"] = w[0] / 2
                point["y"] = (w[0] + 2 * w[1]) / 3
            else:
                point["i3"] = pos[0]
                point["y"] = pos[1] if n > 1 else 0.0
            points.append(point)

        return {
            "group": self.group_name,
            "dynkin_labels": self.dynkin_labels,
            "dimension": sum(mults),
            "num_weights": len(points),
            "weights": points,
            # For SU(3), i3/y are (I3, Y); "position" is always the Euclidean
            # plot position (2D or the first 3 coordinates).
            "coordinate_system": "i3_y" if self.is_su3 else "euclidean",
            "latex_name": self.irrep.get_latex_name(),
        }


def calculate_weight_diagram_data(group: str, irrep: List[int]) -> Dict:
    return WeightSystemCalculator(group, irrep).get_weight_system()
