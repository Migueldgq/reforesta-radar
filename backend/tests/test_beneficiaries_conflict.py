"""BDNS beneficiaries that contradict the text: settled by the bases or flagged, never shown as both (ADR 0046)."""

import json
from datetime import date
from pathlib import Path

from app.scoring.score import ScoreInput, score_convocatoria

TODAY = date(2026, 11, 15)
DETAIL_923290 = json.loads((Path(__file__).parent / "fixtures" / "bdns" / "detail-923290.json").read_text())


def _inp(**kw: object) -> ScoreInput:
    """MITECO 923290 as the BDNS connector scores it (ficha: beneficiaries = natural persons only)."""
    d = DETAIL_923290
    return ScoreInput(
        titulo=d["descripcion"],
        organismo="DIRECCIÓN GENERAL DE SERVICIOS · MINISTERIO PARA LA TRANSICIÓN ECOLÓGICA Y EL RETO DEMOGRÁFICO",
        tipo_convocatoria=d["tipoConvocatoria"],
        beneficiarios=[b["descripcion"] for b in d["tiposBeneficiarios"]],
        regiones=[r["descripcion"] for r in d["regiones"]],
        region="Estatal",
        presupuesto_total=d["presupuestoTotal"],
        fecha_fin_solicitud="2026-08-28",
        abierto=False,
        extra_text=d["descripcionBasesReguladoras"],
        kind="subvencion",
        deadline_estimated=True,
        **kw,
    )


def test_923290_with_bases_confirming_non_profits_is_eligible_and_flags_the_bdns_field() -> None:
    fit = score_convocatoria(_inp(bases_non_profit=True), TODAY)
    assert fit.is_ong_eligible is True
    assert fit.beneficiaries_conflict == "bases"
    assert "Las bases reguladoras admiten entidades sin ánimo de lucro." in fit.reasons
    assert "Dato discordante: BDNS indica «personas físicas que no desarrollan actividad económica», pero las bases " \
        "admiten entidades sin ánimo de lucro." in fit.warnings  # fmt: skip
    # never claims the text "names non-profits expressly": only the title says "interés social"
    assert not any(r.startswith("Menciona expresamente") for r in fit.reasons)
    assert fit.deadline_state == "cerrada" and fit.tier == "alto"


def test_923290_without_bases_is_unknown_with_a_warning_and_no_bonus() -> None:
    with_bases = score_convocatoria(_inp(bases_non_profit=True), TODAY)
    fit = score_convocatoria(_inp(), TODAY)
    assert fit.is_ong_eligible is None
    assert fit.beneficiaries_conflict == "sin_resolver"
    assert with_bases.score - fit.score == 14  # no NGO bonus
    assert "Beneficiarios contradictorios: BDNS indica «personas físicas que no desarrollan actividad económica», " \
        "pero el título habla de interés general o social. Comprobar en las bases." in fit.warnings  # fmt: skip
    assert not any("sin ánimo de lucro" in r or "ONG" in r for r in fit.reasons)
    # still the next edition of a recurring grant (ADR 0008): closed, kept, its fit kept
    assert fit.deadline_state == "cerrada"
    assert any(r.startswith("Convocatoria periódica") for r in fit.reasons)


def test_text_that_names_non_profits_against_business_only_bdns_is_unknown() -> None:
    fit = score_convocatoria(
        ScoreInput(
            titulo="Subvenciones a asociaciones sin ánimo de lucro para reforestación",
            organismo="x",
            tipo_convocatoria="Concurrencia competitiva",
            beneficiarios=["PYME Y PERSONAS FÍSICAS QUE DESARROLLAN ACTIVIDAD ECONÓMICA"],
            kind="subvencion",
        ),
        TODAY,
    )
    assert fit.is_ong_eligible is None
    assert "pero el texto menciona entidades sin ánimo de lucro. Comprobar en las bases." in fit.warnings[-1]


def test_title_only_interes_social_does_not_claim_an_express_mention() -> None:
    fit = score_convocatoria(
        ScoreInput(
            titulo="Ayudas para actividades de interés social en reforestación",
            organismo="x",
            tipo_convocatoria="Concurrencia competitiva",
            kind="subvencion",
        ),
        TODAY,
    )
    assert fit.is_ong_eligible is True
    assert fit.beneficiaries_conflict is None
    assert "El título habla de interés general o social, una línea habitual de ayudas al tercer sector." in fit.reasons
    assert not any(r.startswith("Menciona expresamente") for r in fit.reasons)


def test_non_economic_legal_persons_are_no_conflict() -> None:
    fit = score_convocatoria(
        ScoreInput(
            titulo="Ayudas de interés social para reforestación",
            organismo="x",
            kind="subvencion",
            beneficiarios=[
                "PERSONAS JURÍDICAS QUE NO DESARROLLAN ACTIVIDAD ECONÓMICA",
                "PERSONAS FÍSICAS QUE NO DESARROLLAN ACTIVIDAD ECONÓMICA",
            ],
        ),
        TODAY,
    )
    assert fit.is_ong_eligible is True and fit.beneficiaries_conflict is None
