from pathlib import Path


def test_locale_bundle_present():
    bundle = Path(__file__).with_name("locale.json")
    assert bundle.exists(), "locale.json is produced by the release pipeline"
