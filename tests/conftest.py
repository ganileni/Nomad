import pytest


def pytest_addoption(parser):
    parser.addoption(
        "--api-test", action="store_true", default=False, help="run api tests"
    )


def pytest_collection_modifyitems(config, items):
    if config.getoption("--api-test"):
        # --api-test given in cli: do not skip api tests
        return
    skip_api_test = pytest.mark.skip(reason="need --api-test option to run")
    for item in items:
        if "api_test" in item.keywords:
            item.add_marker(skip_api_test)


def pytest_configure(config):
    config.addinivalue_line("markers", "api_test: mark test as requiring API access")
