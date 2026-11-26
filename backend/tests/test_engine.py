"""
Tests for the Cartan-matrix based engine (app.core).

Expected values are standard results (Slansky, Phys. Rep. 79 (1981); LieART
tables) and the examples worked out in the dissertation.
"""

import pytest
from fastapi.testclient import TestClient

from app.core.algebra import LieAlgebra
from app.core.cartan import InvalidGroupError, cartan_matrix, classify, parse_group_name
from app.core.irreps import IrrepCalculator, irrep_name
from app.core.lie_algebra import LieAlgebraCalculator
from app.core.symmetry_breaking import break_symmetry
from app.core.tensor_products import TensorProductCalculator
from app.core.weight_systems import calculate_weight_diagram_data
from app.main import app


def names(decomposition):
    """{name: multiplicity} from a tensor product result."""
    return {t["name"]: t["multiplicity"] for t in decomposition}


# ---------------------------------------------------------------------------
# Algebras
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("group,cartan,rank,dim,roots", [
    ("SU2", "A1", 1, 3, 2), ("SU3", "A2", 2, 8, 6), ("SU5", "A4", 4, 24, 20),
    ("SO7", "B3", 3, 21, 18), ("Sp6", "C3", 3, 21, 18), ("SO10", "D5", 5, 45, 40),
    ("G2", "G2", 2, 14, 12), ("F4", "F4", 4, 52, 48), ("E6", "E6", 6, 78, 72),
    ("E7", "E7", 7, 133, 126), ("E8", "E8", 8, 248, 240),
])
def test_algebra_structure(group, cartan, rank, dim, roots):
    calc = LieAlgebraCalculator(group)
    assert calc.cartan_type == cartan
    assert calc.get_rank() == rank
    assert calc.get_dimension() == dim
    assert len(calc.get_all_roots()) == roots


@pytest.mark.parametrize("name,expected", [
    ("SU(5)", ("A", 4)), ("so10", ("D", 5)), ("SO(7)", ("B", 3)), ("Sp(6)", ("C", 3)),
    ("USp(4)", ("C", 2)), ("SO(6)", ("A", 3)), ("SO3", ("A", 1)), ("E6", ("E", 6)),
])
def test_parse_group_name(name, expected):
    assert parse_group_name(name) == expected


@pytest.mark.parametrize("bad", ["E9", "F3", "SU(1)", "SO(4)", "XYZ", "SU(100)", "D2"])
def test_invalid_groups_rejected(bad):
    with pytest.raises(InvalidGroupError):
        parse_group_name(bad)


def test_adjoint_is_highest_root():
    for series, n in [("A", 4), ("B", 3), ("C", 3), ("D", 5), ("G", 2), ("F", 4), ("E", 6), ("E", 8)]:
        alg = LieAlgebra(cartan_matrix(series, n))
        assert alg.weyl_dimension(alg.highest_root) == alg.dimension


@pytest.mark.parametrize("series,n", [("A", 5), ("B", 4), ("C", 4), ("D", 6), ("E", 6),
                                      ("E", 7), ("E", 8), ("F", 4), ("G", 2)])
def test_classification_roundtrip(series, n):
    (s, r, order), = classify(cartan_matrix(series, n))
    assert (s, r) == (series, n)
    assert order == list(range(n))


# ---------------------------------------------------------------------------
# Irreps: dimensions, multiplicities, names
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("group,hw,dim", [
    ("SU3", [1, 0], 3), ("SU3", [1, 1], 8), ("SU3", [3, 0], 10), ("SU3", [2, 2], 27),
    ("SU4", [1, 0, 1], 15), ("SU5", [0, 1, 0, 0], 10), ("SU5", [1, 1, 0, 0], 40),
    ("SO7", [0, 0, 1], 8), ("Sp6", [0, 0, 1], 14), ("G2", [1, 0], 7), ("G2", [0, 1], 14),
    ("F4", [0, 0, 0, 1], 26), ("F4", [1, 0, 0, 0], 52),
    ("SO10", [0, 0, 0, 1, 0], 16), ("SO10", [0, 0, 0, 2, 0], 126), ("SO10", [0, 1, 0, 0, 0], 45),
    ("E6", [1, 0, 0, 0, 0, 0], 27), ("E6", [0, 1, 0, 0, 0, 0], 78), ("E6", [1, 0, 0, 0, 0, 1], 650),
    ("E7", [0, 0, 0, 0, 0, 0, 1], 56), ("E8", [1, 0, 0, 0, 0, 0, 0, 0], 3875),
])
def test_dimensions(group, hw, dim):
    calc = IrrepCalculator(group, hw)
    assert calc.calculate_dimension_weyl() == dim
    weights, mults = calc.calculate_weights()
    assert sum(mults) == dim  # Freudenthal agrees with Weyl


def test_dissertation_su4_example():
    """Section 3.2.1: Lambda_max = (1,0,1) of SU(4) is the 15 with (0,0,0) three times."""
    weights, mults = IrrepCalculator("SU4", [1, 0, 1]).calculate_weights()
    table = dict(zip(map(tuple, weights), mults))
    assert len(weights) == 13
    assert table[(0, 0, 0)] == 3
    assert table[(-1, 0, -1)] == 1


def test_su3_triplet_weights():
    weights, mults = IrrepCalculator("SU3", [1, 0]).calculate_weights()
    assert weights == [[1, 0], [-1, 1], [0, -1]]
    assert mults == [1, 1, 1]


@pytest.mark.parametrize("group,hw", [("SU4", [1, 0, 1]), ("SO10", [0, 0, 0, 2, 0]),
                                      ("F4", [1, 0, 0, 0]), ("E6", [0, 1, 0, 0, 0, 0]),
                                      ("G2", [2, 1])])
def test_both_multiplicity_methods_agree(group, hw):
    calc = IrrepCalculator(group, hw)
    assert calc.calculate_weights("freudenthal") == calc.calculate_weights("weyl_reflection")


@pytest.mark.parametrize("group,hw,name", [
    ("SU3", [1, 0], "3"), ("SU3", [0, 1], "3̄"), ("SU3", [3, 0], "10"), ("SU3", [0, 3], "10̄"),
    ("SU5", [0, 0, 0, 1], "5̄"), ("SU5", [0, 1, 0, 0], "10"),
    ("SO10", [0, 0, 0, 1, 0], "16"), ("SO10", [0, 0, 0, 0, 1], "16̄"),
    ("E6", [1, 0, 0, 0, 0, 0], "27"), ("E6", [0, 0, 0, 0, 0, 1], "27̄"),
    ("SU3", [1, 1], "8"), ("Sp6", [0, 1, 0], "14"), ("Sp6", [0, 0, 1], "14′"),
    ("SU3", [4, 0], "15′"), ("SU3", [2, 1], "15"),
])
def test_names(group, hw, name):
    assert IrrepCalculator(group, hw).get_name()["name"] == name


def test_dynkin_index_normalisation():
    calc = IrrepCalculator("SU5", [1, 0, 0, 0])
    assert calc.get_irrep_data()["dynkin_index"] == "1"
    assert IrrepCalculator("SU5", [1, 0, 0, 1]).get_irrep_data()["dynkin_index"] == "10"


def test_irrep_size_limit():
    with pytest.raises(InvalidGroupError):
        IrrepCalculator("E8", [0, 0, 0, 0, 0, 0, 3, 0]).calculate_weights()


# ---------------------------------------------------------------------------
# Tensor products
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("group,a,b,expected", [
    ("SU3", [1, 0], [1, 0], {"6": 1, "3̄": 1}),
    ("SU3", [1, 0], [0, 1], {"8": 1, "1": 1}),
    ("SU3", [1, 1], [1, 1], {"27": 1, "10": 1, "10̄": 1, "8": 2, "1": 1}),
    ("SU5", [1, 0, 0, 0], [0, 1, 0, 0], {"40": 1, "10̄": 1}),
    ("SU5", [1, 0, 0, 0], [0, 0, 0, 1], {"24": 1, "1": 1}),
    ("SO10", [0, 0, 0, 1, 0], [0, 0, 0, 1, 0], {"126": 1, "120": 1, "10": 1}),
    ("SO10", [0, 0, 0, 1, 0], [0, 0, 0, 0, 1], {"210": 1, "45": 1, "1": 1}),
    ("G2", [1, 0], [1, 0], {"27": 1, "14": 1, "7": 1, "1": 1}),
    ("E6", [1, 0, 0, 0, 0, 0], [1, 0, 0, 0, 0, 0], {"27̄": 1, "351̄": 1, "351̄′": 1}),
    ("E6", [1, 0, 0, 0, 0, 0], [0, 0, 0, 0, 0, 1], {"650": 1, "78": 1, "1": 1}),
])
def test_tensor_products(group, a, b, expected):
    calc = TensorProductCalculator(group)
    assert names(calc.decompose(a, b)) == expected


def test_triple_product_e6():
    """Dissertation example: 27^3 = 1 + 2(78) + 3(650) + 2925 + 3003 + 2(5824)."""
    calc = TensorProductCalculator("E6")
    e = [1, 0, 0, 0, 0, 0]
    assert names(calc.decompose(e, e, e)) == {
        "1": 1, "78": 2, "650": 3, "2925": 1, "3003": 1, "5824": 2}


def test_e8_adjoint_squared():
    calc = TensorProductCalculator("E8")
    adj = [0, 0, 0, 0, 0, 0, 0, 1]
    assert names(calc.decompose(adj, adj)) == {
        "1": 1, "248": 1, "3875": 1, "27000": 1, "30380": 1}


# ---------------------------------------------------------------------------
# Symmetry breaking
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("group,node,method,groups", [
    ("SU5", 1, "standard", ["SU(3)", "SU(2)", "U(1)"]),
    ("SU5", 0, "standard", ["SU(4)", "U(1)"]),
    ("SO10", 4, "standard", ["SU(5)", "U(1)"]),
    ("SO10", 0, "standard", ["SO(8)", "U(1)"]),
    ("E6", 0, "standard", ["SO(10)", "U(1)"]),
    ("E6", 1, "extended", ["SU(6)", "SU(2)"]),
    ("E6", 3, "extended", ["SU(3)", "SU(3)", "SU(3)"]),
    ("E8", 7, "extended", ["E7", "SU(2)"]),
    ("E8", 0, "extended", ["SO(16)"]),
    ("SO10", 2, "extended", ["SU(4)", "SU(2)", "SU(2)"]),
    ("F4", 0, "extended", ["Sp(6)", "SU(2)"]),
    ("G2", 0, "extended", ["SU(3)"]),
    ("G2", 1, "extended", ["SU(2)", "SU(2)"]),
])
def test_breaking_patterns(group, node, method, groups):
    assert break_symmetry(group, node, method).subgroup_names == groups


def branching(group, node, method, hw):
    result = break_symmetry(group, node, method).branch_irrep(hw)
    return sorted(
        (tuple(p["name"] for p in t["components"]), t["u1_charge"], t["multiplicity"])
        for t in result["decomposition"]
    )


def test_so10_16_to_su5():
    """Dissertation chapter 4: 16 -> 10 + 5bar + 1."""
    assert branching("SO10", 4, "standard", [0, 0, 0, 1, 0]) == sorted([
        (("5̄",), 3, 1), (("10",), -1, 1), (("1",), -5, 1)])


def test_su5_to_standard_model():
    """Dissertation chapter 4: 5bar -> (3bar,1) + (1,2); 10 -> (3,2) + (3bar,1) + (1,1)."""
    assert branching("SU5", 1, "standard", [0, 0, 0, 1]) == sorted([
        (("3̄", "1"), 2, 1), (("1", "2"), -3, 1)])
    assert branching("SU5", 1, "standard", [0, 1, 0, 0]) == sorted([
        (("1", "1"), 6, 1), (("3", "2"), 1, 1), (("3̄", "1"), -4, 1)])


def test_e8_adjoint_under_e7_su2():
    assert branching("E8", 7, "extended", [0, 0, 0, 0, 0, 0, 0, 1]) == sorted([
        (("133", "1"), None, 1), (("56", "2"), None, 1), (("1", "3"), None, 1)])


def test_invalid_node():
    with pytest.raises(InvalidGroupError):
        break_symmetry("SU5", 4, "standard")


# ---------------------------------------------------------------------------
# Multiplet diagrams
# ---------------------------------------------------------------------------

def test_su3_octet_is_regular_hexagon():
    data = calculate_weight_diagram_data("SU3", [1, 1])
    pts = [(round(w["position"][0], 9), round(w["position"][1], 9)) for w in data["weights"]]
    radii = {round((x * x + y * y) ** 0.5, 9) for x, y in pts if (x, y) != (0, 0)}
    assert radii == {1.0}
    centre = [w for w in data["weights"] if w["dynkin"] == [0, 0]][0]
    assert centre["multiplicity"] == 2
    assert data["dimension"] == 8


def test_su3_quantum_numbers():
    data = calculate_weight_diagram_data("SU3", [1, 0])
    qn = sorted((w["i3"], round(w["y"], 9)) for w in data["weights"])
    assert qn == sorted([(0.5, round(1 / 3, 9)), (-0.5, round(1 / 3, 9)), (0.0, round(-2 / 3, 9))])


# ---------------------------------------------------------------------------
# API
# ---------------------------------------------------------------------------

client = TestClient(app)


def test_api_tensor_product():
    r = client.post("/api/v1/irreps/tensor-product", json={"group": "SU3", "irrep1": [1, 0], "irrep2": [1, 0]})
    assert r.status_code == 200
    assert r.json()["latex"] == "3 \\otimes 3 = 6 \\oplus \\overline{3}"


def test_api_create_irrep():
    r = client.post("/api/v1/irreps/", json={"group_id": "SO10", "highest_weight": [0, 0, 0, 1, 0]})
    assert r.status_code == 201
    body = r.json()
    assert body["dimension"] == 16 and sum(body["multiplicities"]) == 16


def test_api_break_symmetry_ui_id_format():
    # The UI sends ids like "su5-1"
    r = client.post("/api/v1/groups/su5-1/break-symmetry", json={"node_index": 1, "method": "standard"})
    assert r.status_code == 200
    assert r.json()["broken_groups"] == ["SU(3)", "SU(2)", "U(1)"]


def test_api_branching():
    r = client.post("/api/v1/irreps/branching",
                    json={"group": "SO10", "irrep": [0, 0, 0, 1, 0], "node_index": 4})
    assert r.status_code == 200
    assert sum(t["dimension"] * t["multiplicity"] for t in r.json()["decomposition"]) == 16


def test_api_rejects_huge_group():
    assert client.get("/api/v1/groups/SU(601)").status_code == 404
    r = client.post("/api/v1/irreps/tensor-product", json={"group": "SU(601)", "irrep1": [1], "irrep2": [1]})
    assert r.status_code == 400
