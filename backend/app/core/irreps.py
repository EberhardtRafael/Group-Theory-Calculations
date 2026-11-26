"""
Irreducible representations: construction, dimension and naming.

Implements sections 3.2 and 3.3 of the dissertation on top of
``app.core.algebra.LieAlgebra``.
"""

from __future__ import annotations

from fractions import Fraction
from functools import lru_cache
from typing import Dict, List, Optional, Sequence, Tuple

from .algebra import LieAlgebra, Weight, get_algebra
from .cartan import InvalidGroupError, cartan_matrix, parse_group_name, physics_name

# Irreps larger than this are not built weight by weight (the dimension and
# name are still available through the Weyl formula).
MAX_IRREP_DIMENSION = 50_000
# Limit on the search used to find same-dimension irreps for naming.
_NAMING_SEARCH_LIMIT = 20_000
_HASSE_EDGE_LIMIT = 2_000


def resolve_group(name: str) -> Tuple[str, int]:
    """
    Parse a group identifier. Accepts plain names ('SU3', 'SO(10)', 'E6') and
    the ids returned by the groups API ('a2-2', 'su3-2').
    """
    try:
        return parse_group_name(name)
    except InvalidGroupError:
        if "-" in name:
            return parse_group_name(name.rsplit("-", 1)[0])
        raise


def simple_algebra(series: str, rank: int) -> LieAlgebra:
    return get_algebra(cartan_matrix(series, rank))


# ---------------------------------------------------------------------------
# Naming (dimension, bar, primes)
# ---------------------------------------------------------------------------

def _is_barred(series: str, rank: int, alg: LieAlgebra, hw: Weight) -> bool:
    """
    Decide which member of a conjugate pair carries the bar.

    * Default (SU(N), SO(4k+2)): the irrep whose Dynkin labels are
      lexicographically larger is unbarred: 3 = (1,0), 3bar = (0,1);
      10 of SU(5) = (0,1,0,0); 16 of SO(10) = (0,0,0,1,0).
    * E6 (Slansky convention): irreps in the congruency class of the 27 = (1,0,0,0,0,0)
      are unbarred, those in the class of the 27bar are barred.
    """
    conj = alg.conjugate(hw)
    if conj == hw:
        return False
    if series == "E" and rank == 6:
        cls = alg.congruency_class(hw)
        c27 = alg.congruency_class((1, 0, 0, 0, 0, 0))
        c27bar = alg.congruency_class((0, 0, 0, 0, 0, 1))
        if cls == c27:
            return False
        if cls == c27bar:
            return True
    return hw < conj


@lru_cache(maxsize=4096)
def _same_dimension_irreps(series: str, rank: int, dim: int) -> Optional[Tuple[Weight, ...]]:
    """
    All highest weights with Weyl dimension ``dim`` (None if the search is too
    large). The Weyl dimension strictly grows with every Dynkin label, so a
    breadth-first search pruned at ``dim`` is exhaustive.
    """
    alg = simple_algebra(series, rank)
    start = alg.zero
    seen = {start}
    frontier = [start]
    found = []
    while frontier:
        nxt = []
        for w in frontier:
            for i in range(rank):
                v = tuple(x + (k == i) for k, x in enumerate(w))
                if v in seen:
                    continue
                seen.add(v)
                if len(seen) > _NAMING_SEARCH_LIMIT:
                    return None
                dv = alg.weyl_dimension(v)
                if dv < dim:
                    nxt.append(v)
                elif dv == dim:
                    found.append(v)
                # dv > dim: adding more labels only increases the dimension
        frontier = nxt
    return tuple(sorted(found, reverse=True))


def _prime_count(series: str, rank: int, alg: LieAlgebra, hw: Weight, dim: int) -> int:
    """
    Number of primes: irreps of equal dimension (other than conjugates) are
    ordered by Dynkin index; the lowest index gets no prime.
    """
    same = _same_dimension_irreps(series, rank, dim)
    if not same:
        return 0
    classes: Dict[Weight, Tuple[Fraction, Tuple[int, ...]]] = {}
    for w in same:
        conj = alg.conjugate(w)
        rep = max(w, conj)
        classes[rep] = (alg.dynkin_index(rep), tuple(-x for x in rep))
    order = sorted(classes, key=lambda r: classes[r])
    return order.index(max(hw, alg.conjugate(hw)))


def irrep_name(series: str, rank: int, hw: Sequence[int]) -> Dict[str, object]:
    """Name of an irrep of a simple algebra: dimension + bar + primes."""
    alg = simple_algebra(series, rank)
    hw = alg.check_highest_weight(hw)
    dim = alg.weyl_dimension(hw)
    bar = _is_barred(series, rank, alg, hw)
    primes = _prime_count(series, rank, alg, hw, dim)
    latex = str(dim)
    if bar:
        latex = f"\\overline{{{latex}}}"
    if primes:
        latex += "^{" + "\\prime" * primes + "}"
    plain = str(dim) + ("̄" if bar else "") + "′" * primes
    return {"dimension": dim, "barred": bar, "primes": primes, "latex": latex, "name": plain}


# ---------------------------------------------------------------------------
# Irrep construction
# ---------------------------------------------------------------------------

def _fraction_str(x: Fraction) -> str:
    return str(x.numerator) if x.denominator == 1 else f"{x.numerator}/{x.denominator}"


class IrrepCalculator:
    """Calculator for irreducible representations of a simple Lie algebra."""

    def __init__(self, group_name: str, highest_weight: Sequence[int]):
        self.group_name = group_name
        self.series, self.rank_ = resolve_group(group_name)
        self.algebra = simple_algebra(self.series, self.rank_)
        self.highest_weight: Weight = self.algebra.check_highest_weight(highest_weight)
        self.rank = self.rank_

    # -- cheap quantities (no weight system needed) -----------------------

    def calculate_dimension_weyl(self) -> int:
        return self.algebra.weyl_dimension(self.highest_weight)

    def get_name(self) -> Dict[str, object]:
        return irrep_name(self.series, self.rank_, self.highest_weight)

    def get_latex_name(self) -> str:
        return self.get_name()["latex"]  # type: ignore[return-value]

    def get_conjugate(self) -> Weight:
        return self.algebra.conjugate(self.highest_weight)

    # -- full construction --------------------------------------------------

    def _check_size(self):
        dim = self.calculate_dimension_weyl()
        if dim > MAX_IRREP_DIMENSION:
            raise InvalidGroupError(
                f"Irrep of dimension {dim} is too large to build weight by weight "
                f"(limit {MAX_IRREP_DIMENSION})"
            )

    def calculate_weights(self, method: str = "weyl_reflection") -> Tuple[List[List[int]], List[int]]:
        """All weights (ordered by depth from the highest weight) and multiplicities."""
        self._check_size()
        alg = self.algebra
        layers = alg.weight_system(self.highest_weight)
        mult = alg.multiplicities(self.highest_weight, method)
        weights = [w for layer in layers for w in layer]
        total = sum(mult[w] for w in weights)
        expected = self.calculate_dimension_weyl()
        if total != expected:
            raise ArithmeticError(
                f"Multiplicities sum to {total}, Weyl dimension is {expected}"
            )
        return [list(w) for w in weights], [mult[w] for w in weights]

    # Backwards-compatible names used by older callers
    def calculate_weights_weyl_reflection(self):
        return self.calculate_weights("weyl_reflection")

    def calculate_weights_freudenthal(self):
        return self.calculate_weights("freudenthal")

    def hasse_diagram(self) -> Dict[str, object]:
        """Layers and edges (mu -> mu - alpha_i) of the irrep's Hasse diagram."""
        self._check_size()
        alg = self.algebra
        layers = alg.weight_system(self.highest_weight)
        index = {w: k for k, w in enumerate(w for layer in layers for w in layer)}
        if len(index) > _HASSE_EDGE_LIMIT:
            return {"layers": [[list(w) for w in layer] for layer in layers], "edges": None}
        edges = []
        for w, k in index.items():
            for i, alpha in enumerate(alg.simple_roots):
                target = tuple(a - b for a, b in zip(w, alpha))
                if target in index:
                    edges.append({"from": k, "to": index[target], "simple_root": i})
        return {"layers": [[list(w) for w in layer] for layer in layers], "edges": edges}

    def get_irrep_data(self, method: str = "weyl_reflection") -> Dict:
        weights, multiplicities = self.calculate_weights(method)
        name = self.get_name()
        alg = self.algebra
        hw = self.highest_weight
        conj = alg.conjugate(hw)
        return {
            "highest_weight": list(hw),
            "dimension": name["dimension"],
            "weights": weights,
            "multiplicities": multiplicities,
            "latex_name": name["latex"],
            "name": name["name"],
            "group": physics_name(self.series, self.rank_),
            "conjugate": list(conj),
            "self_conjugate": conj == hw,
            "dynkin_index": _fraction_str(alg.dynkin_index(hw)),
            "casimir": _fraction_str(alg.casimir(hw)),
            "congruency_class": [_fraction_str(c) for c in alg.congruency_class(hw)],
            "num_distinct_weights": len(weights),
            "method": method,
        }
