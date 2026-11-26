"""
Symmetry breaking (section 3.5 of the dissertation).

Two procedures are implemented, exactly as described:

* **standard** (3.5.1): eliminate one node of the Dynkin diagram. The remaining
  nodes form one or more Dynkin diagrams (a semisimple subalgebra) and the
  eliminated node becomes a U(1) factor: G -> H x U(1).
* **extended** (3.5.2): add the node -theta (theta = highest root, the highest
  weight of the adjoint) to obtain the extended Dynkin diagram, then eliminate
  one node. The result is a semisimple subalgebra of maximal rank.

Breaking an irrep (3.5.3): each weight of the irrep is projected onto the
subalgebra (its Dynkin labels with respect to the remaining simple roots, plus
the U(1) charge), and the projected weights are split into irreps of the
subalgebra with the same "take the highest weight, remove its irrep" procedure
used for tensor products.
"""

from __future__ import annotations

from fractions import Fraction
from functools import lru_cache
from math import lcm
from typing import Dict, List, Sequence, Tuple

from .algebra import LieAlgebra, Weight, as_cartan, get_algebra
from .cartan import InvalidGroupError, classify, dimension_of_simple, physics_name
from .irreps import irrep_name, resolve_group, simple_algebra, IrrepCalculator
from .tensor_products import decompose_dominant_character

METHODS = ("standard", "extended")


def extended_cartan_matrix(alg: LieAlgebra) -> List[List[int]]:
    """
    Cartan matrix of the extended (affine) Dynkin diagram. The extra node
    alpha_0 = -theta is placed last (index = rank).
    """
    roots = list(alg.simple_roots) + [tuple(-x for x in alg.highest_root)]
    return _cartan_of(alg, roots)


def _cartan_of(alg: LieAlgebra, roots: Sequence[Weight]) -> List[List[int]]:
    """A_ab = 2 (beta_a, beta_b) / (beta_b, beta_b) for a list of roots."""
    out = []
    for a in roots:
        row = []
        for b in roots:
            v = 2 * alg.inner(a, b) / alg.inner(b, b)
            if v.denominator != 1:
                raise ArithmeticError("Non-integer Cartan matrix entry")
            row.append(int(v))
        out.append(row)
    return out


def extended_marks(alg: LieAlgebra) -> List[int]:
    """Marks: theta = sum_i m_i alpha_i (the extended node has mark 1)."""
    return list(alg.positive_root_coords[-1]) + [1]


class SymmetryBreaking:
    """Result of eliminating ``node`` from the (extended) Dynkin diagram of G."""

    def __init__(self, group_name: str, node: int, method: str = "standard"):
        if method not in METHODS:
            raise InvalidGroupError(f"Unknown breaking method '{method}' (use {METHODS})")
        self.series, self.rank = resolve_group(group_name)
        self.algebra = simple_algebra(self.series, self.rank)
        self.method = method
        alg = self.algebra

        all_roots: List[Weight] = list(alg.simple_roots)
        max_node = self.rank - 1
        if method == "extended":
            all_roots.append(tuple(-x for x in alg.highest_root))
            max_node = self.rank
        if not 0 <= node <= max_node:
            raise InvalidGroupError(f"Invalid node index {node}. Must be between 0 and {max_node}")
        self.node = node
        self.kept_nodes = [i for i in range(len(all_roots)) if i != node]
        self.kept_roots: List[Weight] = [all_roots[i] for i in self.kept_nodes]
        self.has_u1 = method == "standard"

        if self.kept_roots:
            self.sub_cartan = as_cartan(_cartan_of(alg, self.kept_roots))
            self.subalgebra = get_algebra(self.sub_cartan)
            # (series, rank, order) with order = positions in kept_roots, Bourbaki order
            # Largest factor first, as physicists write SU(3) x SU(2) x U(1)
            self.components = sorted(
                classify(self.sub_cartan),
                key=lambda c: (-dimension_of_simple(c[0], c[1]), c[2]),
            )
        else:  # SU(2) with its only node removed -> U(1)
            self.sub_cartan = ()
            self.subalgebra = None
            self.components = []

        # U(1) charge = coefficient of alpha_node in the simple-root expansion,
        # scaled so every weight of every irrep gets an integer charge.
        if self.has_u1:
            col = [alg._inverse[j][node] for j in range(self.rank)]
            self._u1_scale = lcm(*(c.denominator for c in col))
            self._u1_col = col

    # ------------------------------------------------------------------

    @property
    def subgroup_names(self) -> List[str]:
        names = [physics_name(s, r) for s, r, _ in self.components]
        if self.has_u1:
            names.append("U(1)")
        return names

    @property
    def original_name(self) -> str:
        return physics_name(self.series, self.rank)

    def latex(self) -> str:
        rhs = " \\otimes ".join(self.subgroup_names) or "\\{e\\}"
        return f"{self.original_name} \\rightarrow {rhs}"

    def describe(self) -> Dict:
        return {
            "original_group": self.original_name,
            "broken_groups": self.subgroup_names,
            "latex": self.latex(),
            "method": self.method,
            "removed_node": self.node,
            "components": [
                {
                    "group": physics_name(s, r),
                    "cartan_type": f"{s}{r}",
                    # original node indices (extended node = rank) in Bourbaki order
                    "nodes": [self.kept_nodes[k] for k in order],
                }
                for s, r, order in self.components
            ],
            "subalgebra_cartan_matrix": [list(row) for row in self.sub_cartan],
        }

    # ------------------------------------------------------------------
    # Branching of irreps
    # ------------------------------------------------------------------

    def _project(self, weight: Weight) -> Tuple[Weight, int]:
        """Dynkin labels w.r.t. the kept roots, and the integer U(1) charge."""
        alg = self.algebra
        labels = []
        for beta in self.kept_roots:
            v = 2 * alg.inner(weight, beta) / alg.inner(beta, beta)
            labels.append(int(v))
        charge = 0
        if self.has_u1:
            q = sum((weight[j] * self._u1_col[j] for j in range(self.rank)), Fraction(0))
            charge = int(q * self._u1_scale)
        return tuple(labels), charge

    def branch_irrep(self, highest_weight: Sequence[int]) -> Dict:
        """Decompose the irrep of G with the given highest weight."""
        calc = IrrepCalculator(f"{self.series}{self.rank}", highest_weight)
        weights, mults = calc.calculate_weights()
        grouped: Dict[int, Dict[Weight, int]] = {}
        for w, m in zip(weights, mults):
            labels, q = self._project(tuple(w))
            if all(x >= 0 for x in labels):
                bucket = grouped.setdefault(q, {})
                bucket[labels] = bucket.get(labels, 0) + m

        terms = []
        for q in sorted(grouped, reverse=True):
            if self.subalgebra is None:
                pieces = [((), grouped[q][()])]
            else:
                pieces = decompose_dominant_character(self.subalgebra, grouped[q])
            for sub_hw, n in pieces:
                terms.append(self._describe_term(sub_hw, n, q))

        total = sum(t["multiplicity"] * t["dimension"] for t in terms)
        dim = calc.calculate_dimension_weyl()
        if total != dim:
            raise ArithmeticError(f"Branching dimensions sum to {total}, expected {dim}")

        name = calc.get_name()
        lhs = name["latex"]
        rhs = " \\oplus ".join(
            (f"{t['multiplicity']}\\times " if t["multiplicity"] > 1 else "") + t["latex"]
            for t in terms
        )
        return {
            **self.describe(),
            "irrep": list(calc.highest_weight),
            "irrep_latex": lhs,
            "irrep_dimension": dim,
            "decomposition": terms,
            "decomposition_latex": f"{lhs} \\rightarrow {rhs}",
            "u1_normalization": (
                f"charge = {self._u1_scale} x (coefficient of alpha_{self.node + 1})"
                if self.has_u1 else None
            ),
        }

    def _describe_term(self, sub_hw: Weight, n: int, charge: int) -> Dict:
        parts = []
        for s, r, order in self.components:
            labels = [sub_hw[k] for k in order]
            name = irrep_name(s, r, labels)
            parts.append({
                "group": physics_name(s, r),
                "highest_weight": labels,
                "dimension": name["dimension"],
                "latex_name": name["latex"],
                "name": name["name"],
            })
        dim = 1
        for p in parts:
            dim *= p["dimension"]
        inner = ", ".join(p["latex_name"] for p in parts)
        if len(parts) > 1:
            latex = f"({inner})"
        else:
            latex = inner or "1"
        if self.has_u1:
            latex += f"_{{{charge}}}"
        return {
            "multiplicity": n,
            "dimension": dim,
            "components": parts,
            "u1_charge": charge if self.has_u1 else None,
            "latex": latex,
        }


@lru_cache(maxsize=256)
def break_symmetry(group_name: str, node: int, method: str = "standard") -> SymmetryBreaking:
    return SymmetryBreaking(group_name, node, method)
