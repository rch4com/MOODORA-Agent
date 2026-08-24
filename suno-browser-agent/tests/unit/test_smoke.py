from suno_browser_agent.core import __version__


def test_version():
    assert __version__ == "0.1.0"


def test_packages_importable():
    import suno_browser_agent.application as application
    import suno_browser_agent.browser as browser
    import suno_browser_agent.persistence as persistence
    import suno_browser_agent.tools as tools

    assert all([application, browser, persistence, tools])
