from app.worker import _allowed_repository


def test_worker_rejects_unlisted_repository(monkeypatch) -> None:
    monkeypatch.setattr("app.worker.settings.build_allowed_repositories", "trusted/mobile-app")
    assert not _allowed_repository("https://github.com/other/mobile-app.git")


def test_worker_accepts_exact_allowlisted_github_repository(monkeypatch) -> None:
    monkeypatch.setattr("app.worker.settings.build_allowed_repositories", "trusted/mobile-app")
    assert _allowed_repository("https://github.com/trusted/mobile-app.git")


def test_worker_rejects_non_github_or_non_https_sources(monkeypatch) -> None:
    monkeypatch.setattr("app.worker.settings.build_allowed_repositories", "trusted/mobile-app")
    assert not _allowed_repository("http://github.com/trusted/mobile-app")
    assert not _allowed_repository("https://evil.example/trusted/mobile-app")
    assert not _allowed_repository("https://github.com/trusted/mobile-app/extra")
    assert not _allowed_repository("https://github.com.evil.example/trusted/mobile-app")
    assert not _allowed_repository("https://github.com:8443/trusted/mobile-app")
