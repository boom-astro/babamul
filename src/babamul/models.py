"""Pydantic models for Babamul alerts."""

from datetime import timezone
from typing import TYPE_CHECKING, Any, Literal, cast

import matplotlib.pyplot as plt
from astropy.time import Time
from pydantic import (
    AliasChoices,
    BaseModel,
    ConfigDict,
    Field,
    PrivateAttr,
    ValidatorFunctionWrapHandler,
    computed_field,
    model_validator,
)

if TYPE_CHECKING:
    from matplotlib.axes import Axes

from .cutouts import plot_cutouts
from .lightcurves import plot_lightcurve
from .raw_models import (
    DecamCandidate,
    EnrichedDecamAlert,
    EnrichedLsstAlert,
    EnrichedRomanAlert,
    EnrichedZtfAlert,
    LsstCandidate,
    Photometry,
    RomanCandidate,
    ZtfCandidate,
)

__all__ = [
    "Alert",
    "AlertCutouts",
    "CrossMatches",
    "DecamAlert",
    "DecamCandidate",
    "EnrichedDecamAlert",
    "EnrichedLsstAlert",
    "EnrichedRomanAlert",
    "EnrichedZtfAlert",
    "LsstAlert",
    "LsstCandidate",
    "NedMatch",
    "ObjectSearchResult",
    "ObjPhotometry",
    "Photometry",
    "RomanAlert",
    "RomanCandidate",
    "Survey",
    "Track",
    "UserProfile",
    "VillarFit",
    "ZtfAlert",
    "ZtfCandidate",
    "add_cross_matches",
]

Survey = Literal["ZTF", "LSST", "ROMAN", "DECAM"]

# --- API response models ---


class AlertCutouts(BaseModel):
    """Cutout images for an alert."""

    candid: int
    cutoutScience: bytes
    cutoutTemplate: bytes
    cutoutDifference: bytes

    model_config = {"arbitrary_types_allowed": True}


class ObjPhotometry(BaseModel):
    """Photometry data for an object."""

    objectId: str = Field(
        ..., validation_alias=AliasChoices("objectId", "object_id")
    )
    prv_candidates: list[Photometry] = Field(default_factory=list)
    prv_nondetections: list[Photometry] = Field(default_factory=list)
    fp_hists: list[Photometry] = Field(default_factory=list)


class ObjectSearchResult(BaseModel):
    """Result from object search."""

    objectId: str
    ra: float
    dec: float
    survey: str


class UserProfile(BaseModel):
    """User profile information."""

    id: str = Field(..., validation_alias=AliasChoices("id", "_id"))
    username: str
    email: str
    created_at: int


class TrackOrbit(BaseModel):
    """Heliocentric state vector of a track's orbit fit."""

    epoch_jd: float
    pos: list[float]
    vel: list[float]
    e: float | None = None
    q: float | None = None


class Track(BaseModel):
    """Moving-object track linked from public detections."""

    id: str = Field(..., validation_alias=AliasChoices("id", "_id"))
    members: list[int]
    epochs: list[float] = Field(default_factory=list)
    bound_fit: str | None = None
    bound_fit_residual_arcsec: float | None = None
    bound_fit_detections: int | None = None
    n_detections: int
    n_nights: int
    arc_days: float
    first_jd: float
    last_jd: float
    designation: str | None = None
    kind: str | None = None
    near_planet: str | None = None
    updated_at: float = 0.0
    orbit: TrackOrbit | None = None


class VillarFit(BaseModel):
    """Villar light curve fit of an alert."""

    candid: int
    reduced_chi2: float | None = None
    peak_mag: float | None = None
    params: dict[str, float] = Field(default_factory=dict)


class CatalogMatch(BaseModel):
    model_config = ConfigDict(extra="allow")


class NedMatch(CatalogMatch):
    objname: str | None = Field(
        None, validation_alias=AliasChoices("objname", "obj_name", "_id")
    )
    objtype: str | None = None
    ra: float
    dec: float
    z: float | None = None
    z_unc: float | None = None
    z_tech: str | None = None
    z_qual: str | bool | None = None
    DistMpc: float | None = None
    DistMpc_unc: float | None = None
    ebv: float | None = None
    distance_arcsec: float | None = None
    distance_kpc: float | None = None


class CatwiseMatch(CatalogMatch):
    source_name: str
    ra: float
    dec: float
    sigra: float | None = None
    sigdec: float | None = None
    w1mpro: float | None = None
    w2mpro: float | None = None
    w1sigmpro: float | None = None
    w2sigmpro: float | None = None
    w1rchi2: float | None = None
    w2rchi2: float | None = None
    pmra: float | None = None
    pmdec: float | None = None
    sigpmra: float | None = None
    sigpmdec: float | None = None
    unwise_objid: int | str | None = None
    distance_arcsec: float | None = None


class VsxMatch(CatalogMatch):
    name: str
    var_flag: str | int | None = None
    ra: float
    dec: float
    types: list[str] | None = None
    max: float | None = None
    max_band: str | None = None
    min_is_amplitude: bool | None = None
    min: float | None = None
    min_band: str | None = None
    epoch: float | None = None
    period: float | None = None
    spectral_type: str | None = None
    distance_arcsec: float | None = None


class MilliquasarMatch(CatalogMatch):
    id: int | str = Field(..., validation_alias=AliasChoices("id", "_id"))
    ra: float
    dec: float
    objtype: str | None = None
    distance_arcsec: float | None = None


class GaiaMatch(CatalogMatch):
    id: int | str = Field(..., validation_alias=AliasChoices("id", "_id"))
    ra: float
    dec: float
    parallax: float | None = None
    parallax_error: float | None = None
    pm: float | None = None
    pmra: float | None = None
    pmra_error: float | None = None
    pmdec: float | None = None
    pmdec_error: float | None = None
    phot_g_mean_mag: float | None = None
    phot_bp_mean_mag: float | None = None
    phot_rp_mean_mag: float | None = None
    phot_g_n_obs: int | None = None
    phot_bp_n_obs: int | None = None
    phot_rp_n_obs: int | None = None
    ruwe: float | None = None
    phot_bp_rp_excess_factor: float | None = None
    distance_arcsec: float | None = None


class LSPSCMatch(CatalogMatch):
    id: int | str = Field(..., validation_alias=AliasChoices("id", "_id"))
    ra: float
    dec: float
    score: float | None = None
    mag_white: float | None = None
    distance_arcsec: float | None = None


class TwoMassMatch(CatalogMatch):
    id: str = Field(..., validation_alias=AliasChoices("id", "_id"))
    ra: float
    dec: float
    j_m: float | None = None
    j_msigcom: float | None = None
    j_snr: float | None = None
    h_m: float | None = None
    h_msigcom: float | None = None
    h_snr: float | None = None
    k_m: float | None = None
    k_msigcom: float | None = None
    k_snr: float | None = None
    ndet: int | str | None = None
    distance_arcsec: float | None = None


class GalexMatch(CatalogMatch):
    id: int | str = Field(..., validation_alias=AliasChoices("id", "_id"))
    ra: float
    dec: float
    fuv_mag: float | None = None
    fuv_magerr: float | None = None
    nuv_mag: float | None = None
    nuv_magerr: float | None = None
    fuv_exp: float | None = None
    nuv_exp: float | None = None
    obstype: int | None = None
    band: int | None = None
    distance_arcsec: float | None = None


class TnsMatch(CatalogMatch):
    id: int | str = Field(..., validation_alias=AliasChoices("id", "_id"))
    name_prefix: str | None = None
    name: str | None = None
    ra: float
    dec: float
    type: str | None = None
    redshift: float | None = None
    discovery_mag: float | None = None
    discovery_jd: float | None = None
    internal_names: list[str] | str | None = None
    distance_arcsec: float | None = None


class DesiMatch(CatalogMatch):
    id: int | str = Field(..., validation_alias=AliasChoices("id", "_id"))
    ra: float
    dec: float
    z: float | None = None
    zerr: float | None = None
    zwarn: int | None = None
    chi2: float | None = None
    deltachi2: float | None = None
    spectype: str | None = None
    zcat_nspec: int | None = None
    distance_arcsec: float | None = None
    distance_kpc: float | None = None


class Ps1Match(CatalogMatch):
    id: int | str = Field(..., validation_alias=AliasChoices("id", "_id"))
    ra: float
    dec: float
    gMeanPSFMag: float | None = None
    gMeanPSFMagErr: float | None = None
    rMeanPSFMag: float | None = None
    rMeanPSFMagErr: float | None = None
    iMeanPSFMag: float | None = None
    iMeanPSFMagErr: float | None = None
    zMeanPSFMag: float | None = None
    zMeanPSFMagErr: float | None = None
    yMeanPSFMag: float | None = None
    yMeanPSFMagErr: float | None = None
    strm_class: str | None = None
    strm_prob_galaxy: float | None = None
    strm_prob_qso: float | None = None
    strm_prob_star: float | None = None
    strm_uid: int | None = None
    strm_z_phot: float | None = None
    strm_z_phot_err: float | None = None
    distance_arcsec: float | None = None


class LsDr10Match(CatalogMatch):
    id: int | str = Field(..., validation_alias=AliasChoices("id", "_id"))
    ra: float
    dec: float
    objtype: str | None = None
    ebv: float | None = None
    z_spec: float | None = None
    survey: str | None = None
    z_phot_mean: float | None = None
    z_phot_median: float | None = None
    z_phot_std: float | None = None
    z_phot_l95: float | None = None
    z_phot_u95: float | None = None
    flux_g: float | None = None
    flux_r: float | None = None
    flux_i: float | None = None
    flux_z: float | None = None
    flux_w1: float | None = None
    flux_w2: float | None = None
    flux_w3: float | None = None
    flux_w4: float | None = None
    shape_r: float | None = None
    shape_e1: float | None = None
    shape_e2: float | None = None
    sersic: float | None = None
    flux_ivar_r: float | None = None
    fracflux_r: float | None = None
    distance_arcsec: float | None = None
    distance_kpc: float | None = None


class AllWiseMatch(CatalogMatch):
    id: str = Field(..., validation_alias=AliasChoices("id", "_id"))
    ra: float
    dec: float
    w1mpro: float | None = None
    w2mpro: float | None = None
    w3mpro: float | None = None
    w4mpro: float | None = None
    distance_arcsec: float | None = None


class CrossMatches(BaseModel):
    """Cross-matches with other surveys.

    Any catalog can be read by its server name, e.g.
    ``cross_matches["2MASS_PSC"]``; catalogs without a field below come back
    as raw dicts.
    """

    model_config = ConfigDict(extra="allow")

    _catalogs: list[str] = PrivateAttr(default_factory=list)

    # survey name -> list of matches
    ned: list[NedMatch] | None = Field(
        [], validation_alias=AliasChoices("ned", "NED")
    )
    catwise: list[CatwiseMatch] | None = Field(
        [], validation_alias=AliasChoices("catwise", "CatWISE", "CatWISE2020")
    )
    vsx: list[VsxMatch] | None = Field(
        [], validation_alias=AliasChoices("vsx", "VSX")
    )
    milliquasar: list[MilliquasarMatch] | None = Field(
        [],
        validation_alias=AliasChoices(
            "milliquasar", "Milliquasar", "milliquas_v8"
        ),
    )
    gaia: list[GaiaMatch] | None = Field(
        [],
        validation_alias=AliasChoices("gaia", "Gaia", "Gaia_DR3", "Gaia_EDR3"),
    )
    lspsc: list[LSPSCMatch] | None = Field(
        [],
        validation_alias=AliasChoices(
            "lspsc", "LSPSC", "LegacySurveyPSCCatalog"
        ),
    )
    twomass: list[TwoMassMatch] | None = Field(
        [], validation_alias=AliasChoices("twomass", "2MASS_PSC")
    )
    galex: list[GalexMatch] | None = Field(
        [], validation_alias=AliasChoices("galex", "GALEX")
    )
    tns: list[TnsMatch] | None = Field(
        [], validation_alias=AliasChoices("tns", "TNS")
    )
    desi: list[DesiMatch] | None = Field(
        [], validation_alias=AliasChoices("desi", "DESI_DR1")
    )
    ps1: list[Ps1Match] | None = Field(
        [], validation_alias=AliasChoices("ps1", "PS1_DR2")
    )
    lsdr10: list[LsDr10Match] | None = Field(
        [], validation_alias=AliasChoices("lsdr10", "LSDR10")
    )
    allwise: list[AllWiseMatch] | None = Field(
        [], validation_alias=AliasChoices("allwise", "AllWISE")
    )

    @model_validator(mode="wrap")
    @classmethod
    def _keep_catalog_names(
        cls, data: Any, handler: ValidatorFunctionWrapHandler
    ) -> "CrossMatches":
        cross_matches = cast(CrossMatches, handler(data))
        if isinstance(data, dict):
            cross_matches._catalogs = list(data)
        return cross_matches

    def catalogs(self) -> list[str]:
        """Names of the catalogs returned by the server."""
        return sorted(self._catalogs)

    def __getitem__(self, catalog: str) -> list[Any]:
        for name, field in type(self).model_fields.items():
            aliases = getattr(field.validation_alias, "choices", [])
            if catalog == name or catalog in aliases:
                return cast(list[Any], getattr(self, name) or [])
        extra = self.model_extra or {}
        if catalog in extra:
            return cast(list[Any], extra[catalog])
        raise KeyError(catalog)


# here we just want to re-export the raw model we autogenerated from
# avro using pydantic-avro, as the main model
# to which we add extra functions, like a `get_photometry` accessor
# that takes care of combining the different photometry sources
# (prv_candidates, prv_nondetections, fp_hists)
class ZtfAlert(EnrichedZtfAlert):
    """Pydantic model for a Babamul ZTF alert."""

    topic: str | None = None
    cross_matches: CrossMatches | None = None
    host_searched_prob_vol: float | None = None

    def get_photometry(self, deduplicated: bool = True) -> list[Photometry]:
        """Combine and return all photometry data from the alert."""
        if (
            self.prv_candidates is None
            and self.fp_hists is None
            and self.prv_nondetections is None
        ):
            from .api import get_photometry as get_photometry_from_api

            photometry_data = get_photometry_from_api("ZTF", self.objectId)
            self.prv_candidates = photometry_data.prv_candidates
            self.fp_hists = photometry_data.fp_hists
            self.prv_nondetections = photometry_data.prv_nondetections
        photometry: list[Photometry] = []
        # Add prv_candidates photometry
        if self.prv_candidates:
            photometry.extend(self.prv_candidates)
        # Add fp_hists photometry if available
        if self.fp_hists:
            photometry.extend(self.fp_hists)
        # Add prv_nondetections photometry
        if self.prv_nondetections:
            photometry.extend(self.prv_nondetections)

        # Sort photometry by Julian Date (jd)
        photometry.sort(key=lambda x: x.jd)

        # if deduplicated, remove duplicates based on (jd, band)
        if deduplicated:
            seen = set()
            deduped_photometry = []
            for p in photometry:
                key = (p.jd, p.band)
                if key not in seen:
                    seen.add(key)
                    deduped_photometry.append(p)
            photometry = deduped_photometry

        return photometry

    # `computed_field` makes it a property and includes it in schema/dumps
    @computed_field
    def survey(self) -> str:
        return "ZTF"

    @property
    def drb(self) -> float | None:
        """Return the reliability (DRB) score of the candidate, if available."""
        return self.candidate.drb

    def plot_cutouts(
        self,
        orientation: str = "horizontal",
        axes: "list[Axes] | None" = None,
        show: bool = True,
        figsize: tuple[float, float] | None = None,
        title: str | None = None,
    ) -> "list[Axes]":
        """Display the science, template, and difference cutouts for this alert.

        Parameters
        ----------
        orientation : str, default='horizontal'
            Layout orientation: 'horizontal' or 'vertical'. (overwritten if axes is not None)
        axes : list of matplotlib.axes.Axes, optional
            List of 3 axes to plot on. If None, creates new figure.
        show : bool, default=True
            Whether to call plt.show() after plotting.
        figsize : tuple, optional
            Figure size. If None, uses defaults based on orientation.
        title : str, optional
            Overall figure title. If None, uses objectId.

        Returns
        -------
        list of matplotlib.axes.Axes
            List of the three axes objects (science, template, difference).
        """
        if (
            self.cutoutScience is None
            or self.cutoutTemplate is None
            or self.cutoutDifference is None
        ):
            self.get_cutouts()
        return plot_cutouts(
            self,
            cast(str, self.survey),
            False,
            axes,
            show,
            orientation,
            figsize,
            title or self.objectId,
        )

    def show_cutouts(
        self,
        orientation: str = "horizontal",
    ) -> None:
        """Display the cutouts in a new matplotlib figure.

        Parameters
        ----------
        orientation : str, default='horizontal'
            Layout orientation: 'horizontal' or 'vertical'.
        """
        self.plot_cutouts(orientation=orientation, show=True)

    def get_cutouts(self) -> AlertCutouts:
        """Fetch cutouts for this alert from the API.

        Returns
        -------
        AlertCutouts
            Cutout images (science, template, difference) as bytes.
        """
        if (
            self.cutoutScience is not None
            and self.cutoutTemplate is not None
            and self.cutoutDifference is not None
        ):
            return AlertCutouts(
                candid=self.candid,
                cutoutScience=self.cutoutScience,
                cutoutTemplate=self.cutoutTemplate,
                cutoutDifference=self.cutoutDifference,
            )
        from .api import get_cutouts as get_cutouts_from_api

        cutouts = get_cutouts_from_api("ZTF", self.candid)
        self.cutoutScience = cutouts.cutoutScience
        self.cutoutTemplate = cutouts.cutoutTemplate
        self.cutoutDifference = cutouts.cutoutDifference
        return cutouts

    def get_cross_matches(self) -> CrossMatches | None:
        """Fetch cross-matches for this alert from the API.

        Returns
        -------
        CrossMatches | None
            Cross-matches with other surveys, if available.
        """
        if self.cross_matches is not None:
            return self.cross_matches
        from .api import get_cross_matches as get_cross_matches_from_api

        self.cross_matches = get_cross_matches_from_api("ZTF", self.objectId)
        return self.cross_matches

    def plot_lightcurve(
        self,
        include_survey_matches: bool = True,
        include_nondetections: bool = True,
        ax: "Axes | None" = None,
        show: bool = True,
    ) -> None:
        """Plot the lightcurve for this alert.

        Parameters
        ----------
        include_survey_matches : bool, default=True
            Whether to include photometry from survey matches.
        include_nondetections : bool, default=True
            Whether to include non-detection upper limits.
        ax : matplotlib.axes.Axes, optional
            Axis to plot on. If None, creates new figure.
        show : bool, default=True
            Whether to call plt.show() after plotting.
        """
        if (
            self.prv_candidates is None
            and self.fp_hists is None
            and self.prv_nondetections is None
        ):
            from .api import get_photometry as get_photometry_from_api

            photometry_data = get_photometry_from_api("ZTF", self.objectId)
            self.prv_candidates = photometry_data.prv_candidates
            self.fp_hists = photometry_data.fp_hists
            self.prv_nondetections = photometry_data.prv_nondetections
        plot_lightcurve(
            self,
            include_survey_matches=include_survey_matches,
            include_nondetections=include_nondetections,
            ax=ax,
            show=show,
        )

    def plot_cross_matches(
        self, ax: "Axes | None" = None, show: bool = True
    ) -> None:
        # here we just want to show a table of the cross-matches, so we can use `ax.table` for that
        cross_matches = self.get_cross_matches()
        if cross_matches is None:
            print("No cross-match information available.")
            return
        # we convert the cross-matches to a list of dicts, and then to a pandas DataFrame, so we can display it as a table
        import pandas as pd

        rows = []
        for match in cross_matches.ned or []:
            rows.append(
                {
                    "catalog": "NED",
                    "objtype": match.objtype,
                    "ra": match.ra,
                    "dec": match.dec,
                    "z": match.z,
                    "distance_arcsec": match.distance_arcsec,
                }
            )
        # skip the others for now
        if not rows:
            print("No cross-match information available.")
            return
        df = pd.DataFrame(rows)
        if ax is None:
            fig, ax = plt.subplots(figsize=(8, len(df) * 0.5 + 1))
        ax.axis("off")
        table = ax.table(
            cellText=df.values.tolist(),
            colLabels=df.columns.tolist(),
            loc="center",
        )
        table.auto_set_font_size(False)
        table.set_fontsize(10)
        table.auto_set_column_width(col=list(range(len(df.columns))))
        if show:
            plt.show()

    def show_lightcurve(self) -> None:
        """Display the lightcurve in a new matplotlib figure."""
        self.plot_lightcurve(show=True)

    def show(
        self,
        include_survey_matches: bool = True,
        include_nondetections: bool = True,
        orientation: str = "horizontal",
    ) -> None:
        """Display both cutouts and lightcurve for this alert."""
        if orientation == "horizontal":
            fig = plt.figure(figsize=(12, 6))
            gs = fig.add_gridspec(
                3, 2, width_ratios=[1, 2], height_ratios=[1, 1, 1]
            )
            ax1 = fig.add_subplot(gs[0, 0])
            ax2 = fig.add_subplot(gs[1, 0])
            ax3 = fig.add_subplot(gs[2, 0])
            ax4 = fig.add_subplot(gs[:, 1])
        else:
            fig = plt.figure(figsize=(10, 10))
            gs = fig.add_gridspec(
                2, 3, width_ratios=[1, 1, 1], height_ratios=[1, 2]
            )
            ax1 = fig.add_subplot(gs[0, 0])
            ax2 = fig.add_subplot(gs[0, 1])
            ax3 = fig.add_subplot(gs[0, 2])
            ax4 = fig.add_subplot(gs[1, :])
        self.plot_cutouts(
            orientation=orientation, axes=[ax1, ax2, ax3], show=False
        )
        self.plot_lightcurve(
            include_survey_matches=include_survey_matches,
            include_nondetections=include_nondetections,
            ax=ax4,
            show=False,
        )
        title = f"{self.objectId}"
        if (
            include_survey_matches
            and self.survey_matches
            and self.survey_matches.lsst
        ):
            title += f" (LSST {self.survey_matches.lsst.objectId})"
        plt.suptitle(title, fontsize=16, fontweight="bold")
        plt.tight_layout()
        plt.show()


# Add datetime property to ZtfCandidate for convenience
# Note: Mypy doesn't support dynamic property assignment, so we ignore this
ZtfCandidate.datetime = property(  # type: ignore[attr-defined]
    lambda self: Time(self.jd, format="jd").to_datetime(timezone=timezone.utc)
)


class _AlertMethods:
    """Methods shared by the LSST, Roman and DECam alerts."""

    if TYPE_CHECKING:
        candid: int
        objectId: str
        prv_candidates: list[Photometry] | None
        fp_hists: list[Photometry] | None
        cutoutScience: bytes | None
        cutoutTemplate: bytes | None
        cutoutDifference: bytes | None
        cross_matches: CrossMatches | None
        survey_matches: Any

        @property
        def survey(self) -> Survey: ...

    def _fetch_photometry(self) -> None:
        if self.prv_candidates is None and self.fp_hists is None:
            from .api import get_photometry as get_photometry_from_api

            photometry_data = get_photometry_from_api(
                self.survey, self.objectId
            )
            self.prv_candidates = photometry_data.prv_candidates
            self.fp_hists = photometry_data.fp_hists

    def get_photometry(self, deduplicated: bool = True) -> list[Photometry]:
        """Combine and return all photometry data from the alert."""
        self._fetch_photometry()
        photometry: list[Photometry] = []
        # Add prv_candidates photometry
        if self.prv_candidates:
            photometry.extend(self.prv_candidates)
        # Add fp_hists photometry if available
        if self.fp_hists:
            photometry.extend(self.fp_hists)

        # Sort photometry by Julian Date (jd)
        photometry.sort(key=lambda x: x.jd)

        # if deduplicated, remove duplicates based on (jd, band)
        if deduplicated:
            seen = set()
            deduped_photometry = []
            for p in photometry:
                key = (p.jd, p.band)
                if key not in seen:
                    seen.add(key)
                    deduped_photometry.append(p)
            photometry = deduped_photometry

        return photometry

    def plot_cutouts(
        self,
        orientation: str = "horizontal",
        use_rotation: bool = True,
        axes: "list[Axes] | None" = None,
        show: bool = True,
        figsize: tuple[float, float] | None = None,
        title: str | None = None,
    ) -> "list[Axes]":
        """Display the science, template, and difference cutouts for this alert.

        Parameters
        ----------
        orientation : str, default='horizontal'
            Layout orientation: 'horizontal' or 'vertical'. (overwritten if axes is not None)
        use_rotation : bool, default=True
            Whether to apply rotation based on FITS header (if available).
        axes : list of matplotlib.axes.Axes, optional
            List of 3 axes to plot on. If None, creates new figure.
        show : bool, default=True
            Whether to call plt.show() after plotting.
        figsize : tuple, optional
            Figure size. If None, uses defaults based on orientation.
        title : str, optional
            Overall figure title. If None, uses objectId.

        Returns
        -------
        list of matplotlib.axes.Axes
            List of the three axes objects (science, template, difference).
        """
        if (
            self.cutoutScience is None
            or self.cutoutTemplate is None
            or self.cutoutDifference is None
        ):
            self.get_cutouts()
        return plot_cutouts(
            self,
            self.survey,
            use_rotation,
            axes,
            show,
            orientation,
            figsize,
            title or self.objectId,
        )

    def show_cutouts(
        self,
        orientation: str = "horizontal",
        use_rotation: bool = True,
    ) -> None:
        """Display the cutouts in a new matplotlib figure.

        Parameters
        ----------
        orientation : str, default='horizontal'
            Layout orientation: 'horizontal' or 'vertical'.
        use_rotation : bool, default=True
            Whether to apply rotation based on FITS header (if available).
        """
        self.plot_cutouts(
            use_rotation=use_rotation, orientation=orientation, show=True
        )

    def get_cutouts(self) -> AlertCutouts:
        """Fetch cutouts for this alert from the API.

        Returns
        -------
        AlertCutouts
            Cutout images (science, template, difference) as bytes.
        """
        if (
            self.cutoutScience is not None
            and self.cutoutTemplate is not None
            and self.cutoutDifference is not None
        ):
            return AlertCutouts(
                candid=self.candid,
                cutoutScience=self.cutoutScience,
                cutoutTemplate=self.cutoutTemplate,
                cutoutDifference=self.cutoutDifference,
            )
        from .api import get_cutouts as get_cutouts_from_api

        cutouts = get_cutouts_from_api(self.survey, self.candid)
        self.cutoutScience = cutouts.cutoutScience
        self.cutoutTemplate = cutouts.cutoutTemplate
        self.cutoutDifference = cutouts.cutoutDifference
        return cutouts

    def get_cross_matches(self) -> CrossMatches | None:
        """Fetch cross-matches for this alert from the API.

        Returns
        -------
        CrossMatches | None
            Cross-matches with other surveys, if available.
        """
        if self.cross_matches is not None:
            return self.cross_matches

        from .api import get_cross_matches as get_cross_matches_from_api

        self.cross_matches = get_cross_matches_from_api(
            self.survey, self.objectId
        )
        return self.cross_matches

    def plot_lightcurve(
        self,
        include_survey_matches: bool = True,
        include_nondetections: bool = True,
        ax: "Axes | None" = None,
        show: bool = True,
    ) -> None:
        """Plot the lightcurve for this alert.

        Parameters
        ----------
        include_survey_matches : bool, default=True
            Whether to include photometry from survey matches.
        include_nondetections : bool, default=True
            Whether to include non-detection upper limits.
        ax : matplotlib.axes.Axes, optional
            Axis to plot on. If None, creates new figure.
        show : bool, default=True
            Whether to call plt.show() after plotting.
        """
        self._fetch_photometry()
        plot_lightcurve(
            self,
            include_survey_matches=include_survey_matches,
            include_nondetections=include_nondetections,
            ax=ax,
            show=show,
        )

    def show_lightcurve(self) -> None:
        """Display the lightcurve in a new matplotlib figure."""
        self.plot_lightcurve(show=True)

    def show(
        self,
        include_survey_matches: bool = True,
        include_nondetections: bool = True,
        orientation: str = "horizontal",
    ) -> None:
        """Display both cutouts and lightcurve for this alert."""
        if orientation == "horizontal":
            fig = plt.figure(figsize=(12, 6))
            gs = fig.add_gridspec(
                3, 2, width_ratios=[1, 2], height_ratios=[1, 1, 1]
            )
            ax1 = fig.add_subplot(gs[0, 0])
            ax2 = fig.add_subplot(gs[1, 0])
            ax3 = fig.add_subplot(gs[2, 0])
            ax4 = fig.add_subplot(gs[:, 1])
        else:
            fig = plt.figure(figsize=(10, 10))
            gs = fig.add_gridspec(
                2, 3, width_ratios=[1, 1, 1], height_ratios=[1, 2]
            )
            ax1 = fig.add_subplot(gs[0, 0])
            ax2 = fig.add_subplot(gs[0, 1])
            ax3 = fig.add_subplot(gs[0, 2])
            ax4 = fig.add_subplot(gs[1, :])
        self.plot_cutouts(
            orientation=orientation, axes=[ax1, ax2, ax3], show=False
        )
        self.plot_lightcurve(
            include_survey_matches=include_survey_matches,
            include_nondetections=include_nondetections,
            ax=ax4,
            show=False,
        )

        title = (
            self.objectId
            if self.objectId.startswith(self.survey)
            else f"{self.survey} {self.objectId}"
        )
        if include_survey_matches and self.survey_matches:
            ztf = getattr(self.survey_matches, "ztf", None)
            lsst = getattr(self.survey_matches, "lsst", None)
            matches = ([ztf.objectId] if ztf else []) + (
                [f"LSST {lsst.objectId}"] if lsst else []
            )
            if matches:
                title += f" ({', '.join(matches)})"
        plt.suptitle(title, fontsize=16, fontweight="bold")
        plt.tight_layout()
        plt.show()


class LsstAlert(_AlertMethods, EnrichedLsstAlert):
    """Pydantic model for a Babamul LSST alert."""

    topic: str | None = None
    cross_matches: CrossMatches | None = None
    host_searched_prob_vol: float | None = None

    # `computed_field` makes it a property and includes it in schema/dumps
    @computed_field  # type: ignore[prop-decorator]
    @property
    def survey(self) -> Survey:
        return "LSST"

    @property
    def drb(self) -> float | None:
        """Return the reliability (DRB) score of the candidate, if available."""
        return self.candidate.reliability


class RomanAlert(_AlertMethods, EnrichedRomanAlert):
    """Pydantic model for a Babamul Roman alert."""

    topic: str | None = None
    cross_matches: CrossMatches | None = None
    host_searched_prob_vol: float | None = None

    @computed_field  # type: ignore[prop-decorator]
    @property
    def survey(self) -> Survey:
        return "ROMAN"

    @property
    def drb(self) -> float | None:
        """Return the reliability score of the candidate, if available."""
        return self.candidate.reliability


class DecamAlert(_AlertMethods, EnrichedDecamAlert):
    """Pydantic model for a Babamul DECam alert, for accounts with DECam access."""

    topic: str | None = None
    cross_matches: CrossMatches | None = None
    host_searched_prob_vol: float | None = None

    @computed_field  # type: ignore[prop-decorator]
    @property
    def survey(self) -> Survey:
        return "DECAM"

    @property
    def drb(self) -> float | None:
        """Return the reliability score of the candidate, if available."""
        return self.candidate.reliability


Alert = ZtfAlert | LsstAlert | RomanAlert | DecamAlert


# Add datetime property to the candidates for convenience
# Note: Mypy doesn't support dynamic property assignment, so we ignore this
for _candidate in (LsstCandidate, RomanCandidate, DecamCandidate):
    _candidate.datetime = property(  # type: ignore[union-attr]
        lambda self: Time(self.jd, format="jd").to_datetime(
            timezone=timezone.utc
        )
    )


def add_cross_matches(alerts: list[Alert], n_threads: int = 1) -> None:
    """Helper function to add cross-matches to a list of alerts."""
    from .api import get_cross_matches_bulk

    # group and fetch cross-matches in bulk for efficiency, per survey
    object_ids: dict[Survey, list[str]] = {}
    for alert in alerts:
        if alert.cross_matches is None:
            survey = cast(Survey, alert.survey)
            object_ids.setdefault(survey, []).append(alert.objectId)
    cross_matches = {
        survey: get_cross_matches_bulk(survey, ids, n_threads=n_threads)
        for survey, ids in object_ids.items()
    }

    # assign cross-matches back to alerts
    for alert in alerts:
        if alert.cross_matches is None:
            alert.cross_matches = cross_matches[
                cast(Survey, alert.survey)
            ].get(alert.objectId, CrossMatches())
