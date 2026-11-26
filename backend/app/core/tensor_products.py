"""
Tensor product decomposition (section 3.4 of the dissertation).

The algorithm is the one described in the dissertation: build both irreps, sum
every weight of the first with every weight of the second, then repeatedly take
the highest weight left in the list, build its irrep and remove its weights,
until the list is empty.

Because every irrep is invariant under the Weyl group, it is enough to keep
track of the *dominant* weights of the list (section 3.2.2); this gives the same
result with far less bookkeeping.
"""

from __future__ import annotations

from fractions import Fraction
from functools import lru_cache
from typing import Dict, List, Sequence, Tuple

from .algebra import LieAlgebra, Weight, get_algebra
from .cartan import CartanMatrix, InvalidGroupError
from .irreps import irrep_name, resolve_group, simple_algebra

# Upper bound on (number of weights of irrep 1) x (number of weights of irrep 2)
MAX_WEIGHT_PAIRS = 4_000_000


@lru_cache(maxsize=512)
def _weights_with_multiplicity(cartan: CartanMatrix, hw: Weight) -> Tuple[Tuple[Weight, int], ...]:
    alg = get_algebra(cartan)
    mult = alg.multiplicities(hw)
    return tuple(mult.items())


@lru_cache(maxsize=2048)
def _dominant_multiplicities(cartan: CartanMatrix, hw: Weight) -> Tuple[Tuple[Weight, int], ...]:
    alg = get_algebra(cartan)
    return tuple(alg.dominant_multiplicities(hw).items())


def decompose_dominant_character(alg: LieAlgebra, counts: Dict[Weight, int]) -> List[Tuple[Weight, int]]:
    """
    Split a (Weyl-invariant) multiset of weights, given by its dominant part,
    into irreps: take the highest weight left, remove the irrep it generates,
    repeat. Returns [(highest_weight, multiplicity), ...] in extraction order.
    """
    counts = {w: m for w, m in counts.items() if m}
    inv = alg._inverse
    height_vec = [sum(inv[j], Fraction(0)) for j in range(alg.rank)]

    def height(w: Weight) -> Fraction:
        return sum((x * h for x, h in zip(w, height_vec)), Fraction(0))

    result: List[Tuple[Weight, int]] = []
    while counts:
        hw = max(counts, key=lambda w: (height(w), w))
        n = counts[hw]
        if n < 0:
            raise ArithmeticError(f"Negative multiplicity {n} for weight {hw}")
        result.append((hw, n))
        for w, m in _dominant_multiplicities(alg.cartan_matrix, hw):
            left = counts.get(w, 0) - n * m
            if left:
                counts[w] = left
            else:
                counts.pop(w, None)
    return result


def tensor_product(alg: LieAlgebra, hw1: Weight, hw2: Weight) -> List[Tuple[Weight, int]]:
    """Decompose V(hw1) x V(hw2) into irreps of ``alg``."""
    w1 = _weights_with_multiplicity(alg.cartan_matrix, hw1)
    w2 = _weights_with_multiplicity(alg.cartan_matrix, hw2)
    if len(w1) * len(w2) > MAX_WEIGHT_PAIRS:
        raise InvalidGroupError(
            f"Tensor product too large ({len(w1)} x {len(w2)} weight pairs, "
            f"limit {MAX_WEIGHT_PAIRS})"
        )
    if len(w1) > len(w2):
        w1, w2 = w2, w1
    counts: Dict[Weight, int] = {}
    for mu, m in w1:
        for nu, n in w2:
            s = tuple(a + b for a, b in zip(mu, nu))
            if all(x >= 0 for x in s):
                counts[s] = counts.get(s, 0) + m * n
    return decompose_dominant_character(alg, counts)


def tensor_product_many(alg: LieAlgebra, highest_weights: Sequence[Weight]) -> List[Tuple[Weight, int]]:
    """Decompose V(hw_1) x V(hw_2) x ... x V(hw_k) by repeated products."""
    if not highest_weights:
        raise InvalidGroupError("At least one irrep is required")
    current: Dict[Weight, int] = {tuple(highest_weights[0]): 1}
    for nxt in highest_weights[1:]:
        acc: Dict[Weight, int] = {}
        for hw, n in current.items():
            for w, m in tensor_product(alg, hw, tuple(nxt)):
                acc[w] = acc.get(w, 0) + n * m
        current = acc
    return list(current.items())


class TensorProductCalculator:
    """Tensor product decompositions for a simple Lie algebra."""

    def __init__(self, group_name: str):
        self.group_name = group_name
        self.series, self.rank = resolve_group(group_name)
        self.algebra = simple_algebra(self.series, self.rank)
        self.cartan_type = f"{self.series}{self.rank}"

    def _name(self, hw: Weight) -> Dict[str, object]:
        return irrep_name(self.series, self.rank, hw)

    def decompose(self, irrep1: Sequence[int], irrep2: Sequence[int], *more: Sequence[int]) -> List[Dict]:
        """
        Decompose irrep1 x irrep2 (x more...).

        Returns a list of dicts with keys 'weight', 'multiplicity', 'dimension',
        'latex_name', 'name', sorted by decreasing dimension.
        """
        alg = self.algebra
        hws = [alg.check_highest_weight(w) for w in (irrep1, irrep2, *more)]
        terms = tensor_product_many(alg, hws)

        total = 1
        for hw in hws:
            total *= alg.weyl_dimension(hw)
        check = sum(n * alg.weyl_dimension(w) for w, n in terms)
        if check != total:
            raise ArithmeticError(f"Decomposition dimension {check} != product dimension {total}")

        out = []
        for hw, n in terms:
            name = self._name(hw)
            out.append({
                "weight": list(hw),
                "multiplicity": n,
                "dimension": name["dimension"],
                "latex_name": name["latex"],
                "name": name["name"],
            })
        out.sort(key=lambda t: (-t["dimension"], [-x for x in t["weight"]]))
        return out

    def get_latex_formula(self, irrep1: Sequence[int], irrep2: Sequence[int],
                          decomposition: List[Dict], *more: Sequence[int]) -> str:
        """LaTeX formula, e.g. '3 \\otimes 3 = 6 \\oplus \\overline{3}'."""
        factors = [self._name(self.algebra.check_highest_weight(w))["latex"]
                   for w in (irrep1, irrep2, *more)]
        lhs = " \\otimes ".join(factors)
        terms = []
        for item in decomposition:
            if item["multiplicity"] > 1:
                terms.append(f"{item['multiplicity']}\\times {item['latex_name']}")
            else:
                terms.append(item["latex_name"])
        rhs = " \\oplus ".join(terms)
        return f"{lhs} = {rhs}"
