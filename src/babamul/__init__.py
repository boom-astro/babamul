"""Babamul: A Python client for consuming ZTF, LSST and Roman alerts from
Babamul Kafka streams and interacting with the Babamul API.
"""

from importlib.metadata import version

# Read from the installed distribution metadata, so there is no dependency on
# a build-generated file that a source checkout would not have. Must stay
# above the submodule imports: `api` reads `__version__` for its User-Agent.
__version__ = version("babamul")

from . import api, topics
from ._version_check import check_version
from .api import (
    get_alerts,
    get_cutouts,
    get_object,
    get_profile,
    search_objects,
)
from .consumer import AlertConsumer
from .exceptions import (
    APIAuthenticationError,
    APIError,
    APINotFoundError,
    APIPermissionError,
    AuthenticationError,
    BabamulConnectionError,
    BabamulError,
    ConfigurationError,
    DeserializationError,
)
from .models import (
    Alert,
    DecamAlert,
    DecamCandidate,
    LsstAlert,
    LsstCandidate,
    RomanAlert,
    RomanCandidate,
    ZtfAlert,
    ZtfCandidate,
    add_cross_matches,
)

check_version(__version__)

__all__ = [
    "api",
    "topics",
    "get_alerts",
    "get_cutouts",
    "get_object",
    "get_profile",
    "search_objects",
    "AlertConsumer",
    "APIAuthenticationError",
    "APIError",
    "APINotFoundError",
    "APIPermissionError",
    "AuthenticationError",
    "BabamulConnectionError",
    "BabamulError",
    "ConfigurationError",
    "DeserializationError",
    "Alert",
    "DecamAlert",
    "DecamCandidate",
    "LsstAlert",
    "LsstCandidate",
    "RomanAlert",
    "RomanCandidate",
    "ZtfAlert",
    "ZtfCandidate",
    "add_cross_matches",
]
