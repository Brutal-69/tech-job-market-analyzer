import pytest
from app import create_app


@pytest.fixture
def app(tmp_path):
    application = create_app(f"sqlite:///{tmp_path / 'test.db'}")
    application.config.update(TESTING=True)
    yield application
    application.config["ENGINE"].dispose()


@pytest.fixture
def client(app):
    return app.test_client()
