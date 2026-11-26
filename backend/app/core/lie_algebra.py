"""
Lie algebra properties for the groups API.

Everything is generated from the Cartan matrix by ``app.core.algebra`` (no
external math library is used). Roots are given in the Dynkin basis, where the
simple roots are the rows of the Cartan matrix.
"""

from __future__ import annotations

from typing import Dict, List

from .algebra import LieAlgebra
from .cartan import (
    InvalidGroupError,
    cartan_name,
    parse_group_name,
    physics_name,
)
from .irreps import resolve_group, simple_algebra
from .symmetry_breaking import extended_cartan_matrix, extended_marks


def parse_physics_notation(group_name: str) -> str:
    """Physics or Cartan notation -> Cartan type string (SU(5) -> 'A4')."""
    series, rank = parse_group_name(group_name)
    return cartan_name(series, rank)


def cartan_to_physics(cartan_type: str) -> str:
    """Cartan type -> physics notation ('D5' -> 'SO(10)')."""
    series, rank = parse_group_name(cartan_type)
    return physics_name(series, rank)


class LieAlgebraCalculator:
    """Calculator for the structure of a simple Lie algebra."""

    def __init__(self, group_name: str):
        self.group_name = group_name.strip()
        self.series, self.rank = resolve_group(self.group_name)
        self.cartan_type = cartan_name(self.series, self.rank)
        self.physics_name = physics_name(self.series, self.rank)
        self.algebra: LieAlgebra = simple_algebra(self.series, self.rank)

    def get_rank(self) -> int:
        return self.rank

    def get_dimension(self) -> int:
        return self.algebra.dimension

    def get_cartan_matrix(self) -> List[List[int]]:
        return [list(row) for row in self.algebra.cartan_matrix]

    def get_simple_roots(self) -> List[List[int]]:
        """Simple roots in the Dynkin basis (rows of the Cartan matrix)."""
        return [list(r) for r in self.algebra.simple_roots]

    def get_positive_roots(self) -> List[List[int]]:
        """Positive roots in the Dynkin basis, ordered by height."""
        return [list(r) for r in self.algebra.positive_roots]

    def get_positive_roots_simple_basis(self) -> List[List[int]]:
        """Positive roots as integer combinations of simple roots."""
        return [list(c) for c in self.algebra.positive_root_coords]

    def get_all_roots(self) -> List[List[int]]:
        pos = self.get_positive_roots()
        return pos + [[-x for x in r] for r in pos]

    def get_algebra_info(self) -> Dict:
        alg = self.algebra
        return {
            "cartan_type": self.cartan_type,
            "physics_name": self.physics_name,
            "rank": self.rank,
            "dimension": alg.dimension,
            "num_roots": 2 * len(alg.positive_roots),
            "num_positive_roots": len(alg.positive_roots),
            "highest_root": list(alg.highest_root),
            "weyl_vector": list(alg.weyl_vector),
            "root_lengths_squared": [str(x) for x in alg.root_lengths_squared],
        }

    def get_root_system_data(self) -> Dict:
        return {
            "simple_roots": self.get_simple_roots(),
            "positive_roots": self.get_positive_roots(),
            "positive_roots_simple_basis": self.get_positive_roots_simple_basis(),
            "cartan_matrix": self.get_cartan_matrix(),
            "highest_root": list(self.algebra.highest_root),
        }

    def get_dynkin_diagram(self) -> Dict:
        """
        Dynkin diagram built from the Cartan matrix (section 3.1): nodes are
        simple roots, the number of lines between i and j is
        A_ij * A_ji, and short roots are drawn as filled circles.
        """
        A = self.algebra.cartan_matrix
        rank = self.rank
        lengths = self.algebra.root_lengths_squared
        longest = max(lengths)
        edges = []
        for i in range(rank):
            for j in range(i + 1, rank):
                if A[i][j] != 0:
                    edge = {"from": i, "to": j, "type": A[i][j] * A[j][i]}
                    if A[i][j] != A[j][i]:
                        # arrow points towards the shorter root
                        edge["short_end"] = i if lengths[i] < lengths[j] else j
                    edges.append(edge)

        ext = extended_cartan_matrix(self.algebra)
        ext_edges = [
            {"from": rank, "to": j, "type": ext[rank][j] * ext[j][rank]}
            for j in range(rank) if ext[rank][j] != 0
        ]
        if rank == 1:
            ext_edges = [{"from": 1, "to": 0, "type": 4}]

        return {
            "diagram_string": self._ascii(edges),
            "vertices": list(range(rank)),
            "edges": edges,
            "node_labels": [f"α{i + 1}" for i in range(rank)],
            "short_nodes": [i for i in range(rank) if lengths[i] < longest],
            "cartan_type": self.cartan_type,
            "extended": {
                "extra_node": rank,
                "edges": ext_edges,
                "marks": extended_marks(self.algebra),
            },
        }

    def _ascii(self, edges) -> str:
        """Text drawing for chains (A, B, C, F, G); edge list otherwise."""
        bars = {1: "---", 2: "==", 3: "≡≡"}
        if all(abs(e["from"] - e["to"]) == 1 for e in edges) and len(edges) == self.rank - 1:
            parts = ["O"]
            for e in sorted(edges, key=lambda e: e["from"]):
                link = bars.get(e["type"], "---")
                if "short_end" in e:
                    # the arrow points towards the shorter root
                    link = link + ">" if e["short_end"] == e["to"] else "<" + link
                parts.append(link)
                parts.append("O")
            return "".join(parts) + "\n" + "   ".join(f"{i + 1}" for i in range(self.rank))
        return "\n".join(f"α{e['from'] + 1} -{e['type']}- α{e['to'] + 1}" for e in edges)

    @staticmethod
    def list_available_groups() -> List[Dict]:
        """A selection of commonly used groups (any valid name is accepted)."""
        names = ["SU2", "SU3", "SU4", "SU5", "SU6", "SO7", "Sp6", "SO10", "G2", "F4", "E6", "E7", "E8"]
        out = []
        for n in names:
            s, r = parse_group_name(n)
            out.append({"cartan_type": cartan_name(s, r), "physics_name": physics_name(s, r), "rank": r})
        return out


__all__ = [
    "InvalidGroupError",
    "LieAlgebraCalculator",
    "parse_physics_notation",
    "cartan_to_physics",
]
