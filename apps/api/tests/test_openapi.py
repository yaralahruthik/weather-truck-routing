from scripts.export_openapi import OUTPUT, render


def test_the_committed_openapi_document_is_up_to_date() -> None:
    assert OUTPUT.read_text() == render(), "run: uv run python scripts/export_openapi.py"
