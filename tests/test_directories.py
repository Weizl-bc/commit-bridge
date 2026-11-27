import pytest
from fastapi.testclient import TestClient
from bridge.directories import browse_directory
from bridge.api import create_app


def test_directory_browser(tmp_path):
    (tmp_path / "仓库目录").mkdir()
    (tmp_path / "another").mkdir()
    (tmp_path / "file.txt").write_text("file")
    result = browse_directory(str(tmp_path))
    assert result["path"] == str(tmp_path.resolve())
    assert result["parent"] == str(tmp_path.parent)
    assert [entry["name"] for entry in result["directories"]] == ["another", "仓库目录"]
    assert result["locations"]


def test_directory_errors(tmp_path):
    with pytest.raises(ValueError, match="绝对路径"):
        browse_directory("relative")
    with pytest.raises(ValueError, match="无法访问"):
        browse_directory(str(tmp_path / "missing"))
    file = tmp_path / "file.txt"
    file.touch()
    with pytest.raises(ValueError, match="文件夹"):
        browse_directory(str(file))


def test_directory_api_and_cross_origin(tmp_path):
    with TestClient(create_app(tmp_path / "data", background=False)) as client:
        response = client.get("/api/directories", params={"path": str(tmp_path)})
        assert response.status_code == 200
        assert response.json()["path"] == str(tmp_path.resolve())
        assert client.get("/api/directories", params={"path": "relative"}).status_code == 400
        assert client.get("/api/directories", headers={"Origin": "https://example.com"}).status_code == 403
