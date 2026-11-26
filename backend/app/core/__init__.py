"""
Core calculation modules for Lie algebra and group theory.
"""

from .algebra import LieAlgebra, get_algebra
from .cartan import InvalidGroupError, cartan_matrix, parse_group_name
from .lie_algebra import LieAlgebraCalculator
from .irreps import IrrepCalculator, irrep_name
from .tensor_products import TensorProductCalculator
from .symmetry_breaking import SymmetryBreaking, break_symmetry

__all__ = [
    "LieAlgebra",
    "get_algebra",
    "InvalidGroupError",
    "cartan_matrix",
    "parse_group_name",
    "LieAlgebraCalculator",
    "IrrepCalculator",
    "irrep_name",
    "TensorProductCalculator",
    "SymmetryBreaking",
    "break_symmetry",
]
