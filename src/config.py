"""
Runtime configuration from environment variables.

Everything has a default, so a plain `python app.py` on a laptop needs no setup.
On a home server (Docker, Raspberry Pi, mini PC) the same variables move the
data to a mounted volume and turn on a password.

    BIKEFIT_DATA_DIR   where fits, setups and studies are stored (default: ./output)
    BIKEFIT_HOST       interface to bind (default: 127.0.0.1)
    BIKEFIT_PORT       port (default: 8501)
    BIKEFIT_USER       login name when a password is set (default: bikefit)
    BIKEFIT_PASSWORD   turns on HTTP Basic auth for every page except /api/health
"""
import os

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))


def data_dir():
    return os.path.abspath(os.environ.get('BIKEFIT_DATA_DIR') or os.path.join(ROOT, 'output'))


def host():
    return os.environ.get('BIKEFIT_HOST') or '127.0.0.1'


def port():
    try:
        return int(os.environ.get('BIKEFIT_PORT') or 8501)
    except ValueError:
        return 8501


def credentials():
    """(user, password) when access protection is on, else None."""
    password = os.environ.get('BIKEFIT_PASSWORD')
    if not password:
        return None
    return os.environ.get('BIKEFIT_USER') or 'bikefit', password
