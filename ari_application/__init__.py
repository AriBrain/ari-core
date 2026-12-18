import os
import sys


def get_package_dir():
    if getattr(sys, 'frozen', False):
        return os.path.join(sys._MEIPASS, 'ari_application')
    return os.path.dirname(os.path.abspath(__file__))


def app_version():
    """The installed ARIbrain version, or None when it can't be found."""
    try:
        from importlib.metadata import version
        return version('aribrain')
    except Exception:
        return None
