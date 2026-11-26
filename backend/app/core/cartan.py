"""
Cartan matrices, group-name parsing and Dynkin-diagram classification.

Conventions
-----------
* Nodes are numbered following Bourbaki (0-based in code, 1-based in text).
* ``A[i][j] = 2 (alpha_i, alpha_j) / (alpha_j, alpha_j)``, so that **row i of the
  Cartan matrix is the simple root alpha_i written in the Dynkin basis**. This is
  the property the dissertation's "go down subtracting simple roots" algorithm
  relies on (section 3.2.1).
* A Cartan matrix may be block diagonal (semisimple algebra); every algorithm in
  ``app.core.algebra`` works on such matrices, which is what makes the subalgebras
  produced by symmetry breaking usable directly.
"""

from __future__ import annotations

import re
from typing import Dict, List, Sequence, Tuple

CartanMatrix = Tuple[Tuple[int, ...], ...]

# Hard limit on the rank of the algebras accepted from user input. Every
# algorithm is polynomial in the rank, but unbounded input would let a single
# request run for minutes (e.g. SU(600)).
MAX_RANK = 16


class InvalidGroupError(ValueError):
    """Raised when a group name or Cartan matrix cannot be understood."""


# ---------------------------------------------------------------------------
# Cartan matrices of the simple Lie algebras
# ---------------------------------------------------------------------------

def _chain(n: int) -> List[List[int]]:
    """Cartan matrix of a simply-laced chain (A_n)."""
    m = [[0] * n for _ in range(n)]
    for i in range(n):
        m[i][i] = 2
        if i + 1 < n:
            m[i][i + 1] = m[i + 1][i] = -1
    return m


def cartan_matrix(series: str, n: int) -> CartanMatrix:
    """
    Cartan matrix of the simple Lie algebra ``series_n`` (Bourbaki numbering).

    Raises InvalidGroupError for non-existent algebras (e.g. E9, D2).
    """
    series = series.upper()
    if n < 1:
        raise InvalidGroupError(f"Rank must be positive, got {series}{n}")
    if n > MAX_RANK:
        raise InvalidGroupError(
            f"{series}{n} has rank {n}; the maximum supported rank is {MAX_RANK}"
        )

    if series == "A":
        m = _chain(n)
    elif series == "B":
        if n < 2:
            raise InvalidGroupError("B_n requires n >= 2 (B1 = A1)")
        m = _chain(n)
        # alpha_n is short: (alpha_{n-1}, alpha_n) = -1, |alpha_n|^2 = 1
        m[n - 2][n - 1] = -2
        m[n - 1][n - 2] = -1
    elif series == "C":
        if n < 2:
            raise InvalidGroupError("C_n requires n >= 2 (C1 = A1)")
        m = _chain(n)
        # alpha_n is long: |alpha_n|^2 = 4, |alpha_{n-1}|^2 = 2
        m[n - 2][n - 1] = -1
        m[n - 1][n - 2] = -2
    elif series == "D":
        if n < 3:
            raise InvalidGroupError("D_n requires n >= 3 (D2 = A1+A1 is not simple)")
        m = _chain(n)
        # Fork: alpha_{n-2} connects to both alpha_{n-1} and alpha_n
        m[n - 2][n - 1] = m[n - 1][n - 2] = 0
        m[n - 3][n - 1] = m[n - 1][n - 3] = -1
    elif series == "E":
        if n not in (6, 7, 8):
            raise InvalidGroupError(f"E{n} does not exist (only E6, E7, E8)")
        m = [[0] * n for _ in range(n)]
        for i in range(n):
            m[i][i] = 2
        # Bourbaki: 1-3-4-5-6(-7-8), with 2 attached to 4
        edges = [(0, 2), (2, 3), (3, 4), (1, 3)] + [(k, k + 1) for k in range(4, n - 1)]
        for i, j in edges:
            m[i][j] = m[j][i] = -1
    elif series == "F":
        if n != 4:
            raise InvalidGroupError(f"F{n} does not exist (only F4)")
        m = _chain(4)
        # alpha_1, alpha_2 long; alpha_3, alpha_4 short
        m[1][2] = -2
        m[2][1] = -1
    elif series == "G":
        if n != 2:
            raise InvalidGroupError(f"G{n} does not exist (only G2)")
        # alpha_1 short, alpha_2 long (|alpha_2|^2 = 3 |alpha_1|^2)
        m = [[2, -1], [-3, 2]]
    else:
        raise InvalidGroupError(f"Unknown Cartan series '{series}'")

    return tuple(tuple(row) for row in m)


# ---------------------------------------------------------------------------
# Group names
# ---------------------------------------------------------------------------

def parse_group_name(name: str) -> Tuple[str, int]:
    """Parse a group name into ``(series, rank)`` (see ``_parse``); validates rank limits."""
    series, rank = _parse(name)
    cartan_matrix(series, rank)  # raises for non-existent algebras / rank above MAX_RANK
    return series, rank


def _parse(name: str) -> Tuple[str, int]:
    """
    Parse a group name into ``(series, rank)``.

    Accepts physics notation (SU(5), SO10, Sp(6), USp(4)) and Cartan notation
    (A4, D5, E6, F4, G2). Low-dimensional coincidences are mapped to the
    simple algebra they are isomorphic to: SO(3) = A1, SO(5) = B2, SO(6) = A3.
    """
    clean = name.strip().upper().replace(" ", "").replace("_", "")
    if not clean:
        raise InvalidGroupError("Empty group name")

    m = re.fullmatch(r"SU\(?(\d+)\)?", clean)
    if m:
        n = int(m.group(1))
        if n < 2:
            raise InvalidGroupError("SU(n) requires n >= 2")
        return "A", n - 1

    m = re.fullmatch(r"SO\(?(\d+)\)?", clean)
    if m:
        d = int(m.group(1))
        if d == 3:
            return "A", 1
        if d == 4:
            raise InvalidGroupError("SO(4) = SU(2) x SU(2) is not simple")
        if d == 6:
            return "A", 3
        if d < 3:
            raise InvalidGroupError(f"SO({d}) is not a simple Lie group")
        return ("B", (d - 1) // 2) if d % 2 else ("D", d // 2)

    m = re.fullmatch(r"U?SP\(?(\d+)\)?", clean)
    if m:
        d = int(m.group(1))
        if d % 2 or d < 2:
            raise InvalidGroupError(f"Sp({d}) requires an even dimension >= 2")
        return ("A", 1) if d == 2 else ("C", d // 2)

    m = re.fullmatch(r"([A-G])\(?(\d+)\)?", clean)
    if m:
        return m.group(1), int(m.group(2))

    raise InvalidGroupError(f"Cannot parse group name '{name}'")


def cartan_name(series: str, n: int) -> str:
    return f"{series}{n}"


def physics_name(series: str, n: int) -> str:
    """Conventional physics name of the simple algebra ``series_n``."""
    if series == "A":
        return f"SU({n + 1})"
    if series == "B":
        return f"SO({2 * n + 1})"
    if series == "C":
        return f"Sp({2 * n})"
    if series == "D":
        return f"SO({2 * n})"
    return f"{series}{n}"


def dimension_of_simple(series: str, n: int) -> int:
    """Dimension (number of generators) of the simple algebra, closed formula."""
    return {
        "A": n * (n + 2),
        "B": n * (2 * n + 1),
        "C": n * (2 * n + 1),
        "D": n * (2 * n - 1),
    }.get(series) or {("E", 6): 78, ("E", 7): 133, ("E", 8): 248,
                      ("F", 4): 52, ("G", 2): 14}[(series, n)]


# ---------------------------------------------------------------------------
# Classification: Cartan matrix -> list of simple components
# ---------------------------------------------------------------------------

def connected_components(matrix: Sequence[Sequence[int]]) -> List[List[int]]:
    """Connected components of the Dynkin diagram (sorted node index lists)."""
    n = len(matrix)
    seen = [False] * n
    comps = []
    for start in range(n):
        if seen[start]:
            continue
        stack, comp = [start], []
        seen[start] = True
        while stack:
            i = stack.pop()
            comp.append(i)
            for j in range(n):
                if j != i and matrix[i][j] != 0 and not seen[j]:
                    seen[j] = True
                    stack.append(j)
        comps.append(sorted(comp))
    return comps


def classify_component(matrix: Sequence[Sequence[int]], nodes: Sequence[int]) -> Tuple[str, int, List[int]]:
    """
    Identify the simple algebra spanned by ``nodes`` (a connected component).

    Returns ``(series, rank, order)`` where ``order`` lists the original node
    indices in Bourbaki order, so that Dynkin labels can be permuted into the
    canonical labelling of the identified algebra. When the diagram has a
    symmetry (A_n reversal, D_n fork, E6 reflection) the orientation that keeps
    the original node order is chosen.
    """
    nodes = list(nodes)
    k = len(nodes)
    if k == 1:
        return "A", 1, nodes

    adj: Dict[int, List[int]] = {i: [j for j in nodes if j != i and matrix[i][j] != 0] for i in nodes}
    # Bond multiplicity = max(|A_ij|, |A_ji|)
    def bond(i, j):
        return max(abs(matrix[i][j]), abs(matrix[j][i]))

    multi = [(i, j) for i in nodes for j in adj[i] if i < j and bond(i, j) > 1]
    branch = [i for i in nodes if len(adj[i]) >= 3]
    ends = [i for i in nodes if len(adj[i]) == 1]

    def walk(start, avoid=None):
        """Follow a path from ``start`` until it ends or hits ``avoid``."""
        path, prev, cur = [start], None, start
        while True:
            nxt = [j for j in adj[cur] if j != prev and j != avoid]
            if len(nxt) != 1:
                return path
            prev, cur = cur, nxt[0]
            path.append(cur)

    if not branch:
        # A chain: A_n, B_n, C_n, F4 or G2
        start = min(ends)
        path = walk(start)
        if not multi:
            return "A", k, path
        i, j = multi[0]
        b = bond(i, j)
        if b == 3:
            # G2: alpha_1 short, alpha_2 long. Long root has |A_ij| = 1 in its row.
            short, long_ = (i, j) if abs(matrix[i][j]) == 1 else (j, i)
            return "G", 2, [short, long_]
        # Double bond
        if k == 4 and path.index(i) in (1, 2) and path.index(j) in (1, 2):
            # F4: long-long => short-short. Orient so the long roots come first.
            long_end = i if abs(matrix[i][j]) == 2 else j
            if path.index(long_end) != 1:
                path = path[::-1]
            return "F", 4, path
        # B_n / C_n: double bond at the end of the chain. Orient chain so the
        # double bond is last.
        if {path[-1], path[-2]} != {i, j}:
            path = path[::-1]
        last, prev = path[-1], path[-2]
        # In row ``prev``: -2 at ``last`` means alpha_last is short -> B_n
        if abs(matrix[prev][last]) == 2:
            series = "B"
        else:
            series = "C"
        if k == 2:
            # B2 = C2; report as B2 (SO(5)) with the short root last
            return "B", 2, path if series == "B" else path[::-1]
        return series, k, path

    # One branch node: D_n or E_n
    if len(branch) != 1 or multi:
        raise InvalidGroupError("Dynkin diagram is not of finite type")
    c = branch[0]
    arms = sorted((walk(nb, avoid=c) for nb in adj[c]), key=lambda a: (len(a), a[0]))
    lengths = [len(a) for a in arms]
    if lengths[0] == 1 and lengths[1] == 1:
        # D_n: long arm, branch node, two short arms
        long_arm = arms[2]
        return "D", k, long_arm[::-1] + [c] + sorted([arms[0][0], arms[1][0]])
    if lengths[:2] == [1, 2] and lengths[2] in (2, 3, 4):
        n = k
        node2 = arms[0][0]
        if lengths[2] == 2:
            # E6: two arms of length 2; choose orientation by original order
            a1, a2 = sorted([arms[1], arms[2]], key=lambda a: a[-1])
        else:
            a1, a2 = arms[1], arms[2]
        # Bourbaki: 1-3-4-5-6-..., 2 attached to 4
        order = [a1[1], node2, a1[0], c] + a2
        return "E", n, order
    raise InvalidGroupError("Dynkin diagram is not of finite type")


def classify(matrix: Sequence[Sequence[int]]) -> List[Tuple[str, int, List[int]]]:
    """Classify a (possibly semisimple) Cartan matrix into simple components."""
    return [classify_component(matrix, comp) for comp in connected_components(matrix)]
