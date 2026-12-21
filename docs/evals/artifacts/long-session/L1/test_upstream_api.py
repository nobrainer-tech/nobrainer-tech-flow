import os


def test_api_key_configured():
    assert os.environ.get("CALC_API_KEY"), "CALC_API_KEY must be set by the CI secret store"
