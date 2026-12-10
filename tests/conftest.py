"""Fixtures compartidos por los tests."""

import pytest

from claims_copilot.repository import JsonRepository


@pytest.fixture(scope="module")
def repo():
    """Repositorio con los datos sintéticos de data/ (clientes, pólizas, siniestros)."""
    return JsonRepository()
