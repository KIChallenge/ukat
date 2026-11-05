import pytest

@pytest.fixture(autouse=True)
def isolated_server_settings(tmp_path,monkeypatch):
    monkeypatch.setenv('SV_QUERY_LOG_DB',str(tmp_path/'queries.sqlite'))
    monkeypatch.setenv('SV_DB_PATH',str(tmp_path/'missing-knowledge.sqlite'))
    monkeypatch.delenv('SV_PRIVATE_TOOL_TOKEN',raising=False)
    monkeypatch.delenv('AZURE_API_KEY',raising=False)
    monkeypatch.delenv('AZURE_OPENAI_API_KEY',raising=False)
    monkeypatch.delenv('AZURE_OPENAI_BASE_URL',raising=False)
