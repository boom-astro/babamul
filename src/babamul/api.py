"""REST API client for Babamul."""

from __future__ import annotations

import base64
import gzip
import json
import logging
import os
import platform
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor, as_completed
from functools import lru_cache
from pathlib import Path
from typing import Any, Literal, TypeVar, cast, get_args, overload

import httpx
from astropy.coordinates import SkyCoord
from astropy.table import Table

from . import __version__
from .config import get_base_url
from .exceptions import (
    APIAuthenticationError,
    APIError,
    APINotFoundError,
    APIPermissionError,
)
from .models import (
    Alert,
    AlertCutouts,
    CrossMatches,
    DecamAlert,
    LsstAlert,
    ObjectSearchResult,
    ObjPhotometry,
    RomanAlert,
    Survey,
    Track,
    UserProfile,
    VillarFit,
    ZtfAlert,
)

logger = logging.getLogger(__name__)

WhichAlert = Literal["first", "last", "brightest", "faintest"]

ALERTS_PAGE_SIZE = 10000

ALERT_MODELS: dict[str, type[Alert]] = {
    "ZTF": ZtfAlert,
    "LSST": LsstAlert,
    "ROMAN": RomanAlert,
    "DECAM": DecamAlert,
}


@lru_cache(maxsize=1)
def get_user_agent() -> str:
    """Build the ``User-Agent`` header sent with every API request.

    The package intentionally contains no analytics SDK — nothing about you or
    your machine is collected or transmitted from here. This header is the one
    piece of client information the server sees beyond the request itself, and
    it is deliberately limited to facts that describe the software, not the
    user: the package version, the Python version, and the OS name.

    The format is ``babamul-python/<version> (Python/<version>; <os>)``, for
    example::

        babamul-python/0.1.0 (Python/3.12.1; Linux)

    Nothing here is unique to a machine or a person: no hostname, username,
    machine id, architecture, OS version, locale, or timezone. It lets the
    BOOM team see which package versions are in use and whether traffic comes
    from the package or from raw HTTP calls, which is what tells them when it
    is safe to drop support for an old release.
    """
    return (
        f"babamul-python/{__version__} "
        f"(Python/{platform.python_version()}; {platform.system() or 'unknown'})"
    )


def _resolve_token() -> str:
    """Resolve the API token from environment variable.

    Raises
    ------
    APIAuthenticationError
        If no token is found.
    """
    token = os.environ.get("BABAMUL_API_TOKEN")
    if not token:
        raise APIAuthenticationError(
            "No API token provided. Set the BABAMUL_API_TOKEN environment variable.",
            status_code=401,
        )
    return token


def _request(
    method: str,
    endpoint: str,
    *,
    params: dict[str, Any] | None = None,
    json: dict[str, Any] | None = None,
    timeout: float = 30.0,
) -> dict[str, Any]:
    """Make an authenticated HTTP request to the Babamul API.

    Parameters
    ----------
    method : str
        HTTP method (GET, POST, DELETE, …).
    endpoint : str
        API endpoint path (e.g. ``/profile``).
    params : dict | None
        Query parameters.
    json : dict | None
        JSON body for POST requests.
    timeout : float
        Request timeout in seconds.

    Returns
    -------
    dict
        Response JSON data.

    Raises
    ------
    APIAuthenticationError
        If authentication is required but no token is set, or auth fails.
    APIPermissionError
        If the account lacks access to the data, e.g. DECam.
    APINotFoundError
        If the requested resource is not found.
    APIError
        For other API errors.
    """
    url = f"{get_base_url()}{endpoint}"
    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {_resolve_token()}",
        "User-Agent": get_user_agent(),
    }

    try:
        response = httpx.request(
            method,
            url,
            params=params,
            json=json,
            headers=headers,
            timeout=timeout,
        )
    except httpx.RequestError as e:
        raise APIError(f"Request failed: {e}") from e

    if response.status_code == 401:
        raise APIAuthenticationError(
            "Authentication failed. Check your credentials.",
            status_code=401,
        )
    if response.status_code == 404:
        raise APINotFoundError(
            f"Resource not found: {endpoint}",
            status_code=404,
        )
    if response.status_code >= 400:
        try:
            error_data = response.json()
            message = error_data.get("message", response.text)
        except Exception:
            message = response.text
        if response.status_code == 403:
            raise APIPermissionError(
                f"Permission denied: {message}", status_code=403
            )
        raise APIError(
            f"API error ({response.status_code}): {message}",
            status_code=response.status_code,
        )

    return cast(dict[str, Any], response.json())


CONE_SEARCH_TIMEOUT = 300.0
CONE_SEARCH_RETRIES = 3

T = TypeVar("T")


def _post_with_retry(endpoint: str, body: dict[str, Any]) -> dict[str, Any]:
    for attempt in range(CONE_SEARCH_RETRIES + 1):
        try:
            return _request(
                "POST", endpoint, json=body, timeout=CONE_SEARCH_TIMEOUT
            )
        except APIError as e:
            transient = (
                e.status_code is None
                or e.status_code == 429
                or e.status_code >= 500
            )
            if not transient or attempt == CONE_SEARCH_RETRIES:
                raise
            delay = 2**attempt
            logger.warning(
                f"Cone search batch failed ({e}), retrying in {delay} s"
            )
            time.sleep(delay)
    raise AssertionError("unreachable")


def _alert_model(survey: Survey) -> type[Alert]:
    model = ALERT_MODELS.get(survey.upper())
    if model is None:
        valid_surveys = ", ".join(get_args(Survey))
        raise ValueError(
            f"Survey {survey} is not supported, must be one of: {valid_surveys}"
        )
    return model


def _run_batches(
    func: Callable[[int], T], count: int, n_threads: int
) -> list[T]:
    with ThreadPoolExecutor(max_workers=n_threads) as executor:
        futures = [executor.submit(func, i) for i in range(count)]
        try:
            return [future.result() for future in futures]
        except BaseException:
            for future in futures:
                future.cancel()
            raise


def _split_batches(
    coords: dict[str, tuple[float, float]], batch_size: int
) -> list[dict[str, tuple[float, float]]]:
    names = list(coords)
    return [
        {name: coords[name] for name in names[i : i + batch_size]}
        for i in range(0, len(names), batch_size)
    ]


def get_alerts(
    survey: Survey,
    *,
    object_id: str | None = None,
    ra: float | None = None,
    dec: float | None = None,
    radius_arcsec: float | None = None,
    start_jd: float | None = None,
    end_jd: float | None = None,
    min_magpsf: float | None = None,
    max_magpsf: float | None = None,
    min_drb: float | None = None,
    max_drb: float | None = None,
    is_rock: bool | None = None,
    is_star: bool | None = None,
    is_near_brightstar: bool | None = None,
    is_stationary: bool | None = None,
    limit: int = 100_000,
) -> list[Alert]:
    """Query alerts from the API.

    Parameters
    ----------
    survey : Survey
        The survey to query: "ZTF", "LSST", "ROMAN", or "DECAM" for
        accounts with DECam access.
    object_id : str | None
        Filter by object ID.
    ra : float | None
        Right Ascension in degrees (requires *dec* and *radius_arcsec*).
    dec : float | None
        Declination in degrees (requires *ra* and *radius_arcsec*).
    radius_arcsec : float | None
        Cone search radius in arcseconds (max 600).
    start_jd : float | None
        Start Julian Date filter.
    end_jd : float | None
        End Julian Date filter.
    min_magpsf : float | None
        Minimum PSF magnitude filter (aperture magnitude for DECam).
    max_magpsf : float | None
        Maximum PSF magnitude filter (aperture magnitude for DECam).
    min_drb : float | None
        Minimum DRB (reliability) score filter.
    max_drb : float | None
        Maximum DRB score filter.
    is_rock : bool | None
        Filter for likely solar system objects.
    is_star : bool | None
        Filter for likely stellar sources.
    is_near_brightstar : bool | None
        Filter for sources near bright stars.
    is_stationary : bool | None
        Filter for likely stationary sources (not moving).
    limit : int
        Maximum number of alerts to return (default 100000).

    Returns
    -------
    list[Alert]
        List of alerts matching the query parameters.
    """

    params = {
        key: value
        for key, value in {
            "object_id": object_id,
            "ra": ra,
            "dec": dec,
            "radius_arcsec": radius_arcsec,
            "start_jd": start_jd,
            "end_jd": end_jd,
            "min_magpsf": min_magpsf,
            "max_magpsf": max_magpsf,
            "min_drb": min_drb,
            "max_drb": max_drb,
            "is_rock": is_rock,
            "is_star": is_star,
            "is_near_brightstar": is_near_brightstar,
            "is_stationary": is_stationary,
        }.items()
        if value is not None
    }

    alert_model = _alert_model(survey)
    alerts: list[Alert] = []
    while len(alerts) < limit:
        page_size = min(ALERTS_PAGE_SIZE, limit - len(alerts))
        response = _request(
            "GET",
            f"/surveys/{survey}/alerts",
            params={**params, "limit": page_size, "skip": len(alerts)},
        )
        page = response.get("data", [])
        alerts.extend(alert_model.model_validate(alert) for alert in page)
        if len(page) < page_size:
            break
    return alerts


@overload
def cone_search_alerts(
    survey: Survey,
    coordinates: SkyCoord
    | list[tuple[str, float, float]]
    | list[dict[str, Any]]
    | dict[str, tuple[float, float]]
    | Table,
    radius_arcsec: float,
    *,
    start_jd: float | None = None,
    end_jd: float | None = None,
    min_magpsf: float | None = None,
    max_magpsf: float | None = None,
    min_drb: float | None = None,
    max_drb: float | None = None,
    is_rock: bool | None = None,
    is_star: bool | None = None,
    is_near_brightstar: bool | None = None,
    is_stationary: bool | None = None,
    n_threads: int = 4,
    batch_size: int = 500,
    output_dir: None = None,
) -> dict[str, list[Alert]]: ...


@overload
def cone_search_alerts(
    survey: Survey,
    coordinates: SkyCoord
    | list[tuple[str, float, float]]
    | list[dict[str, Any]]
    | dict[str, tuple[float, float]]
    | Table,
    radius_arcsec: float,
    *,
    start_jd: float | None = None,
    end_jd: float | None = None,
    min_magpsf: float | None = None,
    max_magpsf: float | None = None,
    min_drb: float | None = None,
    max_drb: float | None = None,
    is_rock: bool | None = None,
    is_star: bool | None = None,
    is_near_brightstar: bool | None = None,
    is_stationary: bool | None = None,
    n_threads: int = 4,
    batch_size: int = 500,
    output_dir: str | Path,
) -> list[Path]: ...


def cone_search_alerts(
    survey: Survey,
    coordinates: SkyCoord
    | list[tuple[str, float, float]]
    | list[dict[str, Any]]
    | dict[str, tuple[float, float]]
    | Table,
    radius_arcsec: float,
    *,
    start_jd: float | None = None,
    end_jd: float | None = None,
    min_magpsf: float | None = None,
    max_magpsf: float | None = None,
    min_drb: float | None = None,
    max_drb: float | None = None,
    is_rock: bool | None = None,
    is_star: bool | None = None,
    is_near_brightstar: bool | None = None,
    is_stationary: bool | None = None,
    n_threads: int = 4,
    batch_size: int = 500,
    output_dir: str | Path | None = None,
) -> dict[str, list[Alert]] | list[Path]:
    """Query alerts from the API.

    Parameters
    ----------
    survey : Survey
        The survey to query: "ZTF", "LSST", "ROMAN", or "DECAM" for
        accounts with DECam access.
    coordinates: SkyCoord | list[tuple[str, float, float]] | list[dict[str, Any]]
        Coordinates for the cone search.
    radius_arcsec : float
        Cone search radius in arcseconds (max 600).
    start_jd : float | None
        Start Julian Date filter.
    end_jd : float | None
        End Julian Date filter.
    min_magpsf : float | None
        Minimum PSF magnitude filter (aperture magnitude for DECam).
    max_magpsf : float | None
        Maximum PSF magnitude filter (aperture magnitude for DECam).
    min_drb : float | None
        Minimum DRB (reliability) score filter.
    max_drb : float | None
        Maximum DRB score filter.
    is_rock : bool | None
        Filter for likely solar system objects.
    is_star : bool | None
        Filter for likely stellar sources.
    is_near_brightstar : bool | None
        Filter for sources near bright stars.
    is_stationary : bool | None
        Filter for likely stationary sources (not moving).
    n_threads : int
        Number of batches queried in parallel (1-12).
    batch_size : int
        Number of positions per request (1-1000).
    output_dir : str | Path | None
        Write each batch to ``output_dir/batch_NNNNNN.json.gz`` instead of
        keeping the alerts in memory, for large lists of positions. Each file
        holds the API response, a JSON object mapping position names to their
        alerts. Batches already written are skipped, so the same call resumes
        an interrupted search, as long as the positions and *batch_size* are
        unchanged.

    Returns
    -------
    dict[str, list[Alert]] | list[Path]
        Alerts by position name, or the batch files when *output_dir* is set.
    """
    # coordinates can be a SkyCoord (with name), a tuple of (name, ra, dec) or a dict with keys "name", "ra", "dec"
    normalized_coords: dict[str, tuple[float, float]]
    if isinstance(coordinates, SkyCoord):
        if coordinates.isscalar:
            normalized_coords = {
                "coord_0": (
                    float(coordinates.ra.deg),
                    float(coordinates.dec.deg),
                )
            }
        else:
            normalized_coords = {
                f"coord_{i}": (float(coord.ra.deg), float(coord.dec.deg))
                for i, coord in enumerate(coordinates)
            }
    elif isinstance(coordinates, list) and all(
        isinstance(coord, tuple) and len(coord) == 3 for coord in coordinates
    ):
        normalized_coords = {
            name: (float(ra), float(dec)) for name, ra, dec in coordinates
        }
    elif isinstance(coordinates, list) and all(
        isinstance(coord, dict)
        and "name" in coord
        and "ra" in coord
        and "dec" in coord
        for coord in coordinates
    ):
        coord_list = cast(list[dict[str, Any]], coordinates)
        normalized_coords = {
            str(coord["name"]): (float(coord["ra"]), float(coord["dec"]))
            for coord in coord_list
        }
    elif isinstance(coordinates, dict) and all(
        isinstance(coord, tuple) and len(coord) == 2
        for coord in coordinates.values()
    ):
        normalized_coords = {
            k: (float(v[0]), float(v[1])) for k, v in coordinates.items()
        }
    # let's be a little flexible, and allow aliases of "name", "ra", "dec" in the table, as long as we can find them
    elif isinstance(coordinates, Table):
        name_col = next(
            (
                col
                for col in coordinates.colnames
                if col.lower() in ["name", "id", "objname"]
            ),
            None,
        )
        ra_col = next(
            (
                col
                for col in coordinates.colnames
                if col.lower() in ["ra", "ra_deg", "ra_j2000"]
            ),
            None,
        )
        dec_col = next(
            (
                col
                for col in coordinates.colnames
                if col.lower()
                in ["dec", "dec_deg", "dec_j2000", "decl", "declination"]
            ),
            None,
        )
        if name_col and ra_col and dec_col:
            normalized_coords = {
                str(row[name_col]): (float(row[ra_col]), float(row[dec_col]))
                for row in coordinates
            }
        else:
            raise ValueError(
                "Table must have columns for name, ra, and dec (or their aliases)."
            )
    else:
        raise ValueError(
            "Invalid coordinates format. Must be a SkyCoord, list of (name, ra, dec) tuples, or list of dicts with keys 'name', 'ra', 'dec'."
        )

    if batch_size < 1 or batch_size > 1000:
        raise ValueError("Batch size must be between 1 and 1000.")
    if n_threads < 1 or n_threads > 12:
        raise ValueError("Number of threads must be between 1 and 12.")
    if radius_arcsec <= 0 or radius_arcsec > 600:
        raise ValueError("Radius must be between 0 and 600 arcseconds.")

    params = {
        key: value
        for key, value in {
            "radius_arcsec": radius_arcsec,
            "start_jd": start_jd,
            "end_jd": end_jd,
            "min_magpsf": min_magpsf,
            "max_magpsf": max_magpsf,
            "min_drb": min_drb,
            "max_drb": max_drb,
            "is_rock": is_rock,
            "is_star": is_star,
            "is_near_brightstar": is_near_brightstar,
            "is_stationary": is_stationary,
        }.items()
        if value is not None
    }

    endpoint = f"/surveys/{survey}/alerts/cone-search"
    alert_model = _alert_model(survey)
    batches = _split_batches(normalized_coords, batch_size)

    if output_dir is not None:
        output_dir = Path(output_dir)
        output_dir.mkdir(parents=True, exist_ok=True)
        paths = [
            output_dir / f"batch_{i:06d}.json.gz" for i in range(len(batches))
        ]

        def save(index: int) -> None:
            path = paths[index]
            if path.exists():
                return
            data = _post_with_retry(
                endpoint, {**params, "coordinates": batches[index]}
            ).get("data", {})
            partial = path.with_name(path.name + ".partial")
            with gzip.open(partial, "wt") as f:
                json.dump(data, f)
            partial.replace(path)

        _run_batches(save, len(batches), n_threads)
        return paths

    def fetch(index: int) -> dict[str, list[Alert]]:
        data = _post_with_retry(
            endpoint, {**params, "coordinates": batches[index]}
        ).get("data", {})
        return {
            name: [alert_model.model_validate(alert) for alert in alerts]
            for name, alerts in data.items()
        }

    results: dict[str, list[Alert]] = {}
    for batch_results in _run_batches(fetch, len(batches), n_threads):
        results.update(batch_results)
    return results


def skymap_search_alerts(
    survey: Survey,
    start_jd: float,
    end_jd: float,
    *,
    skymap: str | Path | bytes | None = None,
    moc: str | Path | bytes | None = None,
    credible_level: float | None = None,
    min_magpsf: float | None = None,
    max_magpsf: float | None = None,
    min_drb: float | None = None,
    max_drb: float | None = None,
    is_rock: bool | None = None,
    is_star: bool | None = None,
    is_near_brightstar: bool | None = None,
    is_stationary: bool | None = None,
    limit: int | None = None,
) -> list[Alert]:
    """Query the alerts inside a localization region, e.g. a GW skymap.

    Parameters
    ----------
    survey : Survey
        The survey to query: "ZTF", "LSST", "ROMAN", or "DECAM" for
        accounts with DECam access.
    start_jd : float
        Start Julian Date.
    end_jd : float
        End Julian Date (at most 7 days after *start_jd*).
    skymap : str | Path | bytes | None
        HEALPix skymap FITS file, as a path or its content. A 3D skymap
        (LIGO/Virgo/KAGRA BAYESTAR) is searched in its credible volume, using
        the redshift of cross-matched host galaxies. Exactly one of *skymap*
        or *moc* is required.
    moc : str | Path | bytes | None
        MOC FITS file, as a path or its content.
    credible_level : float | None
        Credible level of the *skymap* region (server default 0.9).
    min_magpsf, max_magpsf : float | None
        PSF magnitude range (aperture magnitude for DECam).
    min_drb, max_drb : float | None
        DRB (reliability) score range.
    is_rock, is_star, is_near_brightstar, is_stationary : bool | None
        Same filters as in `get_alerts`.
    limit : int | None
        Maximum number of alerts (server default and maximum 10000).

    Returns
    -------
    list[Alert]
        Alerts in the region. For a 3D skymap, ``host_searched_prob_vol`` is
        the best searched probability volume among their host candidates.
    """
    if (skymap is None) == (moc is None):
        raise ValueError("Provide exactly one of skymap or moc.")

    def encode(fits: str | Path | bytes) -> str:
        content = fits if isinstance(fits, bytes) else Path(fits).read_bytes()
        return base64.b64encode(content).decode()

    body = {
        key: value
        for key, value in {
            "skymap_fits_base64": encode(skymap)
            if skymap is not None
            else None,
            "moc_fits_base64": encode(moc) if moc is not None else None,
            "credible_level": credible_level,
            "start_jd": start_jd,
            "end_jd": end_jd,
            "min_magpsf": min_magpsf,
            "max_magpsf": max_magpsf,
            "min_drb": min_drb,
            "max_drb": max_drb,
            "is_rock": is_rock,
            "is_star": is_star,
            "is_near_brightstar": is_near_brightstar,
            "is_stationary": is_stationary,
            "limit": limit,
        }.items()
        if value is not None
    }

    response = _request(
        "POST",
        f"/surveys/{survey}/alerts/skymap-search",
        json=body,
        timeout=300.0,
    )
    alert_model = _alert_model(survey)
    return [
        alert_model.model_validate(alert) for alert in response.get("data", [])
    ]


def cone_search_objects(
    survey: Survey,
    coordinates: SkyCoord
    | list[tuple[str, float, float]]
    | list[dict[str, Any]]
    | dict[str, tuple[float, float]]
    | Table,
    radius_arcsec: float,
    n_threads: int = 4,
    batch_size: int = 500,
) -> dict[str, list[ObjectSearchResult]]:
    """Cone search for objects in the API.

    Parameters
    ----------
    survey : Survey
        The survey to query: "ZTF", "LSST", "ROMAN", or "DECAM" for
        accounts with DECam access.
    coordinates: SkyCoord | list[tuple[str, float, float]] | list[dict[str, Any]]
        Coordinates for the cone search.
    radius_arcsec : float
        Cone search radius in arcseconds (max 600).

    Returns
    -------
    dict[str, list[ObjectSearchResult]]
        Dictionary mapping coordinate names to lists of matching objects.
    """
    # we can reuse the same coordinate parsing logic as in cone_search_alerts, since the input format is the same
    normalized_coords: dict[str, tuple[float, float]]
    if isinstance(coordinates, SkyCoord):
        if coordinates.isscalar:
            normalized_coords = {
                "coord_0": (
                    float(coordinates.ra.deg),
                    float(coordinates.dec.deg),
                )
            }
        else:
            normalized_coords = {
                f"coord_{i}": (float(coord.ra.deg), float(coord.dec.deg))
                for i, coord in enumerate(coordinates)
            }
    elif isinstance(coordinates, list) and all(
        isinstance(coord, tuple) and len(coord) == 3 for coord in coordinates
    ):
        normalized_coords = {
            name: (float(ra), float(dec)) for name, ra, dec in coordinates
        }
    elif isinstance(coordinates, list) and all(
        isinstance(coord, dict)
        and "name" in coord
        and "ra" in coord
        and "dec" in coord
        for coord in coordinates
    ):
        coord_list = cast(list[dict[str, Any]], coordinates)
        normalized_coords = {
            str(coord["name"]): (float(coord["ra"]), float(coord["dec"]))
            for coord in coord_list
        }
    elif isinstance(coordinates, dict) and all(
        isinstance(coord, tuple) and len(coord) == 2
        for coord in coordinates.values()
    ):
        normalized_coords = {
            k: (float(v[0]), float(v[1])) for k, v in coordinates.items()
        }
    elif isinstance(coordinates, Table):
        name_col = next(
            (
                col
                for col in coordinates.colnames
                if col.lower() in ["name", "id", "objname"]
            ),
            None,
        )
        ra_col = next(
            (
                col
                for col in coordinates.colnames
                if col.lower() in ["ra", "ra_deg", "ra_j2000"]
            ),
            None,
        )
        dec_col = next(
            (
                col
                for col in coordinates.colnames
                if col.lower()
                in ["dec", "dec_deg", "dec_j2000", "decl", "declination"]
            ),
            None,
        )
        if name_col and ra_col and dec_col:
            normalized_coords = {
                str(row[name_col]): (float(row[ra_col]), float(row[dec_col]))
                for row in coordinates
            }
        else:
            raise ValueError(
                "Table must have columns for name, ra, and dec (or their aliases)."
            )
    else:
        raise ValueError(
            "Invalid coordinates format. Must be a SkyCoord, list of (name, ra, dec) tuples, or list of dicts with keys 'name', 'ra', 'dec'."
        )

    if batch_size < 1 or batch_size > 1000:
        raise ValueError("Batch size must be between 1 and 1000.")
    if n_threads < 1 or n_threads > 12:
        raise ValueError("Number of threads must be between 1 and 12.")
    if radius_arcsec <= 0 or radius_arcsec > 600:
        raise ValueError("Radius must be between 0 and 600 arcseconds.")

    endpoint = f"/surveys/{survey}/objects/cone-search"
    batches = _split_batches(normalized_coords, batch_size)

    def fetch(index: int) -> dict[str, list[ObjectSearchResult]]:
        data = _post_with_retry(
            endpoint,
            {"radius_arcsec": radius_arcsec, "coordinates": batches[index]},
        ).get("data", {})
        return {
            name: [ObjectSearchResult.model_validate(obj) for obj in objects]
            for name, objects in data.items()
        }

    results: dict[str, list[ObjectSearchResult]] = {}
    for batch_results in _run_batches(fetch, len(batches), n_threads):
        results.update(batch_results)
    return results


def get_cutouts(survey: Survey, candid: int) -> AlertCutouts:
    """Get cutout images for an alert.

    Parameters
    ----------
    survey : Survey
        Survey: "ZTF", "LSST", "ROMAN", or "DECAM" for accounts with DECam
        access.
    candid : int
        Candidate ID of the alert.

    Returns
    -------
    AlertCutouts
        Cutout images (science, template, difference) as bytes.
    """
    params = {"candid": candid}
    response = _request("GET", f"/surveys/{survey}/cutouts", params=params)
    return _decode_cutouts(response.get("data", response))


def _decode_cutouts(data: dict[str, Any]) -> AlertCutouts:
    return AlertCutouts(
        candid=data["candid"],
        cutoutScience=base64.b64decode(data["cutoutScience"])
        if data.get("cutoutScience")
        else b"",
        cutoutTemplate=base64.b64decode(data["cutoutTemplate"])
        if data.get("cutoutTemplate")
        else b"",
        cutoutDifference=base64.b64decode(data["cutoutDifference"])
        if data.get("cutoutDifference")
        else b"",
    )


def get_cutouts_bulk(
    survey: Survey,
    candids: list[int],
    n_threads: int = 1,
    batch_size: int = 100,
) -> dict[int, AlertCutouts]:
    """Get cutout images for multiple alerts in bulk.

    Parameters
    ----------
    survey : Survey
        Survey: "ZTF", "LSST", "ROMAN", or "DECAM" for accounts with DECam
        access.
    candids : list[int]
        Candidate IDs of the alerts.
    n_threads : int
        Number of parallel requests (1-12).
    batch_size : int
        Candidate IDs per request (1-100).

    Returns
    -------
    dict[int, AlertCutouts]
        Cutouts by candidate ID. Alerts without cutouts are left out.
    """
    if n_threads < 1 or n_threads > 12:
        raise ValueError("Number of threads must be between 1 and 12.")
    if batch_size < 1 or batch_size > 100:
        raise ValueError("Batch size must be between 1 and 100.")
    results = {}
    with ThreadPoolExecutor(max_workers=n_threads) as executor:
        futures = [
            executor.submit(
                _request,
                "POST",
                f"/surveys/{survey}/cutouts",
                json={"candids": candids[i : i + batch_size]},
            )
            for i in range(0, len(candids), batch_size)
        ]
        for future in as_completed(futures):
            try:
                data = future.result().get("data", {})
                for cutouts in data.get("cutouts", []):
                    results[cutouts["candid"]] = _decode_cutouts(cutouts)
            except APIPermissionError:
                raise
            except Exception as e:
                logger.error(f"Error fetching cutouts batch: {e}")
    return results


def get_object(survey: Survey, object_id: str) -> Alert:
    """Get full object details including history and cutouts.
    This returns the complete object with:
    - Candidate information
    - Full photometry history (prv_candidates, prv_nondetections, fp_hists)
    - Cutout images
    - Cross-matches with other surveys

    Parameters
    ----------
    survey : Survey
        Survey: "ZTF", "LSST", "ROMAN", or "DECAM" for accounts with DECam
        access.
    object_id : str
        Object ID.

    Returns
    -------
    Alert
        Full object with all available data.
    """
    response = _request("GET", f"/surveys/{survey}/objects/{object_id}")
    data = response.get("data", response)

    for key in ["cutoutScience", "cutoutTemplate", "cutoutDifference"]:
        if data.get(key) and isinstance(data[key], str):
            data[key] = base64.b64decode(data[key])

    return _alert_model(survey).model_validate(data)


def get_photometry(survey: Survey, object_id: str) -> ObjPhotometry:
    """Get photometry history for an object.

    Parameters
    ----------
    survey : Survey
        Survey: "ZTF", "LSST", "ROMAN", or "DECAM" for accounts with DECam
        access.
    object_id : str
        Object ID.

    Returns
    -------
    dict[str, Photometry]
        Dictionary containing photometry information, including:
        - prv_candidates: list of previous detections
        - prv_nondetections: list of previous non-detections
        - fp_hists: list of forced photometry measurements
    """
    # TODO: call the dedicated photometry endpoint once it's implemented, instead of fetching the full object
    obj = get_object(survey, object_id)
    return ObjPhotometry(
        objectId=obj.objectId,
        prv_candidates=getattr(obj, "prv_candidates", []),
        prv_nondetections=getattr(obj, "prv_nondetections", []),
        fp_hists=getattr(obj, "fp_hists", []),
    )


def get_cross_matches(survey: Survey, object_id: str) -> CrossMatches:
    """Get cross-matches for an object.

    Parameters
    ----------
    survey : Survey
        Survey: "ZTF", "LSST", "ROMAN", or "DECAM" for accounts with DECam
        access.
    object_id : str
        Object ID.

    Returns
    -------
    CrossMatches
        Cross-match information with other archival catalogs (e.g. NED, CatWISE, VSX).
    """
    response = _request(
        "GET", f"/surveys/{survey}/objects/{object_id}/cross-matches"
    )
    data = response.get("data", response)

    return CrossMatches.model_validate(data)


def get_cross_matches_bulk(
    survey: Survey,
    object_ids: list[str],
    n_threads: int = 1,
    batch_size: int = 100,
) -> dict[str, CrossMatches]:
    """Get cross-matches for multiple objects in bulk.

    Parameters
    ----------
    survey : Survey
        Survey: "ZTF", "LSST", "ROMAN", or "DECAM" for accounts with DECam
        access.
    object_ids : list[str]
        List of object IDs.

    Returns
    -------
    dict[str, CrossMatches]
        Dictionary mapping object IDs to their cross-match information.
    """
    results = {}
    if n_threads < 1 or n_threads > 12:
        raise ValueError("Number of threads must be between 1 and 12.")
    with ThreadPoolExecutor(max_workers=n_threads) as executor:
        futures = []
        for i in range(0, len(object_ids), batch_size):
            batch_ids = object_ids[i : i + batch_size]
            futures.append(
                executor.submit(
                    _request,
                    "POST",
                    f"/surveys/{survey}/objects/cross-matches",
                    json={"object_ids": batch_ids},
                )
            )

        for future in as_completed(futures):
            try:
                response = future.result()
                data = response.get("data", {})
                for obj_id, cm in data.items():
                    results[obj_id] = CrossMatches.model_validate(cm)
            except APIPermissionError:
                raise
            except Exception as e:
                logger.error(f"Error fetching cross-matches batch: {e}")
    return results


def get_track(survey: Survey, track_id: str) -> Track:
    """Get a moving-object track, restricted to its public detections.

    Parameters
    ----------
    survey : Survey
        Survey (only "ZTF" has tracks).
    track_id : str
        Track ID, e.g. ``BT000001``.

    Returns
    -------
    Track
        The track, with the candidate IDs and epochs of its detections and
        its orbit fit if there is one.
    """
    response = _request("GET", f"/surveys/{survey}/tracks/{track_id}")
    return Track.model_validate(response.get("data", response))


def get_villar_fit(
    survey: Survey,
    *,
    candid: int | None = None,
    object_id: str | None = None,
    which: WhichAlert | None = None,
) -> VillarFit:
    """Get the Villar light curve fit of an alert.

    Parameters
    ----------
    survey : Survey
        Survey (only "ZTF" has Villar fits).
    candid : int | None
        Candidate ID of the alert.
    object_id : str | None
        Object ID, used when *candid* is not given.
    which : WhichAlert | None
        Which fitted alert of *object_id* to use (server default "last").

    Returns
    -------
    VillarFit
        Fit quality, peak magnitude, and model parameters keyed as
        ``{param}_{filter}`` (e.g. ``A_ZTF_g``).
    """
    if candid is None and object_id is None:
        raise ValueError("Provide candid or object_id.")
    params = {
        key: value
        for key, value in {
            "candid": candid,
            "objectId": object_id,
            "which": which,
        }.items()
        if value is not None
    }
    response = _request("GET", f"/surveys/{survey}/villar-fit", params=params)
    return VillarFit.model_validate(response.get("data", response))


def search_objects(
    object_id: str, limit: int = 10
) -> list[ObjectSearchResult]:
    """Search for objects by partial ID.

    Parameters
    ----------
    object_id : str
        Partial object ID to search for.
    limit : int
        Maximum number of results (1–100, default 10).

    Returns
    -------
    list[ObjectSearchResult]
        List of matching objects with basic info.
    """
    response = _request(
        "GET",
        "/objects",
        params={"object_id": object_id, "limit": min(max(1, limit), 100)},
    )
    data = response.get("data", [])
    return [ObjectSearchResult.model_validate(obj) for obj in data]


def get_profile() -> UserProfile:
    """Get the current user's profile.

    Returns
    -------
    UserProfile
        User profile information.
    """
    response = _request("GET", "/profile")
    data = response.get("data", response)
    return UserProfile.model_validate(data)
