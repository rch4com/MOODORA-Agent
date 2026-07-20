from core import __version__


def test_version():
    assert __version__ == "0.1.0"


def test_packages_importable():
    import application
    import browser
    import persistence
    import tools

    assert all([application, browser, persistence, tools])
