import pathlib
import pytest
import custom_components
# pytest-homeassistant-custom-component importe son propre paquet custom_components :
# on y ajoute celui du projet pour que l'intégration soit trouvée.
_OURS = str(pathlib.Path(__file__).parent / "custom_components")
if _OURS not in list(custom_components.__path__):
    if isinstance(custom_components.__path__, list):
        custom_components.__path__.insert(0, _OURS)
    else:
        custom_components.__path__._path.insert(0, _OURS)

@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations):
    yield

@pytest.fixture(autouse=True)
def mock_bluetooth_adapters():
    yield
