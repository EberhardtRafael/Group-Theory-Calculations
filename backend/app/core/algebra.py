"""
Lie algebra engine built from a Cartan matrix.

This module implements the algorithms described in the dissertation
"A Python Library for Group Theory Calculations in Particle Physics":

* everything is generated from the Cartan matrix (section 2.3.4);
* positive roots are generated from the simple roots using root strings;
* irreps are built by "going down" from the maximal weight, subtracting simple
  roots (section 3.2.1);
* weight multiplicities are computed with Freudenthal's recurrence formula, or
  with Freudenthal on dominant weights plus the Weyl group symmetry
  (section 3.2.2);
* dimensions use the Weyl dimension formula (section 3.3);
* irreps are named by dimension, conjugation (bar) and Dynkin index (primes)
  (section 3.3, "The Nomenclature Problem").

Weights are tuples of integers in the Dynkin basis. All arithmetic is exact
(integers and Fractions); no floating point is involved in any result.
"""

from __future__ import annotations

from collections import deque
from fractions import Fraction
from functools import lru_cache
from math import lcm
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

from .cartan import CartanMatrix, InvalidGroupError, classify

Weight = Tuple[int, ...]


def _add(a: Weight, b: Weight) -> Weight:
    return tuple(x + y for x, y in zip(a, b))


def _sub(a: Weight, b: Weight) -> Weight:
    return tuple(x - y for x, y in zip(a, b))


def _scale(a: Weight, k: int) -> Weight:
    return tuple(k * x for x in a)


def _invert(matrix: Sequence[Sequence[int]]) -> List[List[Fraction]]:
    """Exact inverse via Gauss-Jordan elimination over the rationals."""
    n = len(matrix)
    aug = [[Fraction(x) for x in row] + [Fraction(int(i == j)) for j in range(n)]
           for i, row in enumerate(matrix)]
    for col in range(n):
        pivot = next((r for r in range(col, n) if aug[r][col] != 0), None)
        if pivot is None:
            raise InvalidGroupError("Cartan matrix is singular")
        aug[col], aug[pivot] = aug[pivot], aug[col]
        p = aug[col][col]
        aug[col] = [x / p for x in aug[col]]
        for r in range(n):
            if r != col and aug[r][col] != 0:
                f = aug[r][col]
                aug[r] = [x - f * y for x, y in zip(aug[r], aug[col])]
    return [row[n:] for row in aug]


class LieAlgebra:
    """
    A semisimple Lie algebra defined by its Cartan matrix.

    Use :func:`get_algebra` to obtain cached instances.
    """

    def __init__(self, cartan_matrix: Sequence[Sequence[int]]):
        A = tuple(tuple(int(x) for x in row) for row in cartan_matrix)
        n = len(A)
        if n == 0 or any(len(row) != n for row in A):
            raise InvalidGroupError("Cartan matrix must be square and non-empty")
        for i in range(n):
            if A[i][i] != 2:
                raise InvalidGroupError("Cartan matrix diagonal must be 2")
            for j in range(n):
                if i != j and (A[i][j] > 0 or (A[i][j] == 0) != (A[j][i] == 0)):
                    raise InvalidGroupError("Invalid off-diagonal Cartan matrix entries")

        self.cartan_matrix: CartanMatrix = A
        self.rank = n
        self.components = classify(A)

        self._compute_root_lengths()
        self._inverse = _invert(A)
        # Fundamental-weight metric (omega_i, omega_j) = (A^-1)_{ji} d_i,
        # scaled to integers for fast exact arithmetic.
        G = [[self._inverse[j][i] * self._d[i] for j in range(n)] for i in range(n)]
        self._scale = lcm(*(x.denominator for row in G for x in row))
        self._G = [[int(x * self._scale) for x in row] for row in G]
        self.metric = G

        self.simple_roots: List[Weight] = [tuple(row) for row in A]
        self.zero: Weight = (0,) * n
        self.weyl_vector: Weight = (1,) * n
        self._generate_positive_roots()

    # ------------------------------------------------------------------
    # Basic structure
    # ------------------------------------------------------------------

    def _compute_root_lengths(self):
        """
        Half squared lengths d_i = (alpha_i, alpha_i)/2 from the symmetrizability
        condition A_ij d_j = A_ji d_i, with long roots normalised to d = 1 in
        each simple component.
        """
        A, n = self.cartan_matrix, self.rank
        d: List[Optional[Fraction]] = [None] * n
        for _, _, nodes in self.components:
            d[nodes[0]] = Fraction(1)
            queue = deque([nodes[0]])
            while queue:
                i = queue.popleft()
                for j in nodes:
                    if j != i and A[i][j] != 0:
                        dj = Fraction(A[j][i]) * d[i] / A[i][j]
                        if d[j] is None:
                            d[j] = dj
                            queue.append(j)
                        elif d[j] != dj:
                            raise InvalidGroupError("Cartan matrix is not symmetrizable")
            longest = max(d[i] for i in nodes)
            for i in nodes:
                d[i] = d[i] / longest
        self._d: List[Fraction] = d  # type: ignore[assignment]

    def _generate_positive_roots(self):
        """
        Generate positive roots layer by layer (by height) using root strings:
        for a root beta and simple root alpha_j, with q the number of times
        alpha_j can be subtracted, beta + alpha_j is a root iff
        q - <beta, alpha_j^vee> > 0.
        """
        n = self.rank
        coords_to_dynkin: Dict[Weight, Weight] = {}
        layer = []
        for i in range(n):
            c = tuple(int(i == k) for k in range(n))
            coords_to_dynkin[c] = self.simple_roots[i]
            layer.append(c)
        while layer:
            nxt = []
            for c in layer:
                b = coords_to_dynkin[c]
                for j in range(n):
                    q = 0
                    probe = list(c)
                    while True:
                        probe[j] -= 1
                        if tuple(probe) in coords_to_dynkin:
                            q += 1
                        else:
                            break
                    if q - b[j] > 0:
                        new = list(c)
                        new[j] += 1
                        new = tuple(new)
                        if new not in coords_to_dynkin:
                            coords_to_dynkin[new] = _add(b, self.simple_roots[j])
                            nxt.append(new)
            layer = nxt
        ordered = sorted(coords_to_dynkin, key=lambda c: (sum(c), c))
        self.positive_root_coords: List[Weight] = ordered
        self.positive_roots: List[Weight] = [coords_to_dynkin[c] for c in ordered]
        self.highest_root: Weight = self.positive_roots[-1]

    @property
    def dimension(self) -> int:
        """Number of generators: rank + number of roots."""
        return self.rank + 2 * len(self.positive_roots)

    @property
    def root_lengths_squared(self) -> List[Fraction]:
        """(alpha_i, alpha_i) for each simple root (long roots = 2)."""
        return [2 * x for x in self._d]

    def inner(self, a: Weight, b: Weight) -> Fraction:
        """Scalar product of two weights given in the Dynkin basis."""
        return Fraction(self._inner_scaled(a, b), self._scale)

    def _inner_scaled(self, a: Weight, b: Weight) -> int:
        G = self._G
        return sum(a[i] * G[i][j] * b[j] for i in range(self.rank) if a[i] for j in range(self.rank) if b[j])

    def to_root_coords(self, weight: Weight) -> List[Fraction]:
        """Components of a weight in the simple-root basis: c = lambda A^-1."""
        inv = self._inverse
        return [sum((weight[j] * inv[j][i] for j in range(self.rank)), Fraction(0))
                for i in range(self.rank)]

    def height(self, weight: Weight) -> Fraction:
        return sum(self.to_root_coords(weight), Fraction(0))

    # ------------------------------------------------------------------
    # Weyl group
    # ------------------------------------------------------------------

    def reflect(self, weight: Weight, i: int) -> Weight:
        """Simple Weyl reflection s_i(lambda) = lambda - lambda_i alpha_i."""
        return _sub(weight, _scale(self.simple_roots[i], weight[i]))

    def dominant(self, weight: Weight) -> Weight:
        """Dominant representative of the Weyl orbit of ``weight``."""
        w = weight
        while True:
            for i, a in enumerate(w):
                if a < 0:
                    w = self.reflect(w, i)
                    break
            else:
                return w

    def conjugate(self, highest_weight: Weight) -> Weight:
        """Highest weight of the conjugate irrep: -w0(Lambda)."""
        return self.dominant(tuple(-x for x in highest_weight))

    def is_dominant(self, weight: Weight) -> bool:
        return all(x >= 0 for x in weight)

    # ------------------------------------------------------------------
    # Irreps
    # ------------------------------------------------------------------

    def check_highest_weight(self, hw: Sequence[int]) -> Weight:
        hw = tuple(int(x) for x in hw)
        if len(hw) != self.rank:
            raise InvalidGroupError(
                f"Highest weight must have {self.rank} Dynkin labels, got {len(hw)}"
            )
        if any(x < 0 for x in hw):
            raise InvalidGroupError("Dynkin labels of a highest weight must be non-negative")
        return hw

    def weyl_dimension(self, hw: Weight) -> int:
        """
        Weyl dimension formula:
            dim = prod_{alpha > 0} (alpha, Lambda + delta) / (alpha, delta)
        using (lambda, alpha) = sum_k c_k lambda_k d_k for alpha = sum c_k alpha_k.
        """
        d = self._d
        num = Fraction(1)
        for c in self.positive_root_coords:
            top = sum(ck * (hw[k] + 1) * d[k] for k, ck in enumerate(c) if ck)
            bottom = sum(ck * d[k] for k, ck in enumerate(c) if ck)
            num *= Fraction(top) / bottom
        assert num.denominator == 1
        return int(num)

    def weight_system(self, hw: Weight) -> List[List[Weight]]:
        """
        Build all weights of the irrep with maximal weight ``hw`` (section 3.2.1).

        Starting from Lambda_max we "go down" subtracting simple roots: alpha_i
        can be subtracted from mu whenever mu_i + p > 0, where p is the number of
        times alpha_i can be *added* to mu without leaving the irrep (p = 0 for
        the first steps, which is the case described in the dissertation).
        Repeating layer by layer yields the Hasse diagram of the irrep.

        Returns the weights grouped by depth (number of simple roots subtracted).
        """
        seen = {hw}
        layers = [[hw]]
        while True:
            nxt: List[Weight] = []
            for mu in layers[-1]:
                for i, alpha in enumerate(self.simple_roots):
                    p = 0
                    up = _add(mu, alpha)
                    while up in seen:
                        p += 1
                        up = _add(up, alpha)
                    if mu[i] + p > 0:
                        down = _sub(mu, alpha)
                        if down not in seen:
                            seen.add(down)
                            nxt.append(down)
            if not nxt:
                return layers
            layers.append(nxt)

    def multiplicities(self, hw: Weight, method: str = "weyl_reflection") -> Dict[Weight, int]:
        """
        Multiplicity of every weight of the irrep (section 3.2.2).

        Freudenthal's formula:
            [(L+d, L+d) - (mu+d, mu+d)] m(mu) = 2 sum_{a>0} sum_{k>=1} (mu + k a, a) m(mu + k a)

        method="freudenthal": apply the formula to every weight.
        method="weyl_reflection": apply it only to dominant weights and obtain
        the rest from the Weyl symmetry m(w mu) = m(mu).
        """
        if method not in ("freudenthal", "weyl_reflection"):
            raise InvalidGroupError(f"Unknown multiplicity method '{method}'")
        layers = self.weight_system(hw)
        if method == "freudenthal":
            return self._freudenthal(hw, [w for layer in layers for w in layer], lambda w: w)
        dominant = [w for layer in layers for w in layer if self.is_dominant(w)]
        dom_mult = self._freudenthal(hw, dominant, self.dominant)
        return {w: dom_mult[self.dominant(w)] for layer in layers for w in layer}

    def _freudenthal(self, hw: Weight, ordered: List[Weight], key) -> Dict[Weight, int]:
        """Freudenthal recursion over ``ordered`` (decreasing depth order)."""
        delta = self.weyl_vector
        top = _add(hw, delta)
        top_norm = self._inner_scaled(top, top)
        mult: Dict[Weight, int] = {hw: 1}
        # (mu + k a, a) = (mu, a) + k (a, a): precompute (a, a) and the metric rows
        roots = self.positive_roots
        root_norms = [self._inner_scaled(a, a) for a in roots]
        for mu in ordered:
            if mu == hw:
                continue
            md = _add(mu, delta)
            denom = top_norm - self._inner_scaled(md, md)
            total = 0
            for a, aa in zip(roots, root_norms):
                mu_a = self._inner_scaled(mu, a)
                k = 1
                nu = _add(mu, a)
                while True:
                    m = mult.get(key(nu))
                    if m is None:
                        break
                    total += (mu_a + k * aa) * m
                    k += 1
                    nu = _add(nu, a)
            value, rem = divmod(2 * total, denom)
            if rem:
                raise ArithmeticError("Freudenthal recursion produced a non-integer multiplicity")
            mult[mu] = value
        return mult

    def dominant_multiplicities(self, hw: Weight) -> Dict[Weight, int]:
        """Multiplicities of the dominant weights only (cheap)."""
        layers = self.weight_system(hw)
        dominant = [w for layer in layers for w in layer if self.is_dominant(w)]
        return self._freudenthal(hw, dominant, self.dominant)

    # ------------------------------------------------------------------
    # Classification of irreps (section 3.3, nomenclature)
    # ------------------------------------------------------------------

    def casimir(self, hw: Weight) -> Fraction:
        """Quadratic Casimir (Lambda, Lambda + 2 delta)."""
        return self.inner(hw, _add(hw, _scale(self.weyl_vector, 2)))

    def dynkin_index(self, hw: Weight) -> Fraction:
        """
        Dynkin index l(Lambda) = dim(Lambda) (Lambda, Lambda + 2 delta) / dim(G),
        normalised so the fundamental of SU(N) has index 1 (Slansky convention).
        Only meaningful for simple algebras.
        """
        return Fraction(self.weyl_dimension(hw)) * self.casimir(hw) / self.dimension

    def congruency_class(self, hw: Weight) -> Tuple[Fraction, ...]:
        """
        Congruency class: the class of Lambda in (weight lattice / root lattice),
        given by the fractional parts of its simple-root coordinates. All weights
        of an irrep share its class, and classes add under tensor products.
        """
        return tuple(c - (c.numerator // c.denominator) for c in self.to_root_coords(hw))


@lru_cache(maxsize=64)
def get_algebra(cartan_matrix: CartanMatrix) -> LieAlgebra:
    """Cached LieAlgebra constructor (Cartan matrix must be a tuple of tuples)."""
    return LieAlgebra(cartan_matrix)


def as_cartan(matrix: Iterable[Iterable[int]]) -> CartanMatrix:
    return tuple(tuple(int(x) for x in row) for row in matrix)
