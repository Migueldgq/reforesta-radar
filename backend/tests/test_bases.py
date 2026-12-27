"""Decisive requirements of the regulatory bases, read by rules during the BDNS ingest (ADR 0045).

Fixture: the bases of MITECO BDNS 923290, Orden TED/898/2023 (BOE-A-2023-17623, public BOE document, downloaded once).
"""

import json
import time
import zlib
from datetime import datetime
from pathlib import Path

import httpx
import pytest

from app.config import settings
from app.http import Http
from app.models import BasesCheck
from app.pdf.analyzer import bases_check_from_pdf, extract_bases_requirements, read_pdf
from app.scoring.rank import adjusted_fit
from app.sources import bdns
from app.sources.base import SourceContext, score_raw
from app.sources.memo import Memo

FIXTURES = Path(__file__).parent / "fixtures"
BASES_PDF = FIXTURES / "bases" / "BOE-A-2023-17623.pdf"
BASES_URL = "https://www.boe.es/boe/dias/2023/07/31/pdfs/BOE-A-2023-17623.pdf"
DETAIL_923290 = json.loads((FIXTURES / "bdns" / "detail-923290.json").read_text())


def _minimal_pdf(text: str) -> bytes:
    """A one-page PDF with `text` in Helvetica (enough for pypdf to extract it)."""
    stream = zlib.compress(f"BT /F1 12 Tf 72 720 Td ({text}) Tj ET".encode("latin-1"))
    objs = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R "
        b"/Resources << /Font << /F1 5 0 R >> >> >>",
        b"<< /Length %d /Filter /FlateDecode >>\nstream\n" % len(stream) + stream + b"\nendstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    out, offsets = bytearray(b"%PDF-1.4\n"), []
    for i, body in enumerate(objs, 1):
        offsets.append(len(out))
        out += b"%d 0 obj\n" % i + body + b"\nendobj\n"
    xref = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objs) + 1)
    out += b"".join(b"%010d 00000 n \n" % o for o in offsets)
    out += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objs) + 1, xref)
    return bytes(out)


# ---------- extractor ----------


def test_extractor_finds_the_decisive_requirements_of_ted_898_2023() -> None:
    _, text = read_pdf(BASES_PDF.read_bytes())
    found = {r.key: r for r in extract_bases_requirements(text)}
    assert {"ambito_estatal", "utilidad_publica", "auditoria", "antiguedad", "sin_animo_lucro"} <= set(found)
    # each one quotes the sentence of the bases that states it
    assert "entidades de ámbito estatal" in found["ambito_estatal"].quote
    assert "declaradas de utilidad pública" in found["utilidad_publica"].quote
    assert "auditoría externa" in found["auditoria"].quote
    assert "actividad acreditada en los tres años" in found["antiguedad"].quote
    assert "Carecer de fines de lucro" in found["sin_animo_lucro"].quote
    assert found["ambito_estatal"].label == "Ámbito estatal"
    for r in found.values():
        assert r.label and 20 <= len(r.quote) <= 500
        # BOE page furniture never leaks into a quote
        assert "BOLETÍN OFICIAL" not in r.quote and "cve:" not in r.quote and "Verificable" not in r.quote
    # sentences that only look like requirements are not quoted: "jerarquía, antigüedad y edad" (the committee),
    # "20 años en caso de bienes" (the asset period), "Agencia Estatal", "registro electrónico", "informe de auditor"
    # (how the expense is justified)
    quotes = " ".join(r.quote for r in found.values())
    for false_positive in ("jerarquía", "20 años", "Agencia Estatal", "registro electrónico", "cuenta justificativa"):
        assert false_positive not in quotes


def test_extractor_on_a_pdf_without_requirements_finds_nothing() -> None:
    check = bases_check_from_pdf(_minimal_pdf("Orden de precios publicos de la piscina municipal para 2026."), "u")
    assert check == BasesCheck(url="u", status="leidas", requirements=[])


def test_bases_that_exclude_non_profits_do_not_confirm_them() -> None:
    text = (
        "Artículo 3. Beneficiarios. Podrán ser beneficiarias las pequeñas y medianas empresas. "
        "Quedan excluidas de estas ayudas las entidades sin ánimo de lucro y las administraciones públicas."
    )
    assert "sin_animo_lucro" not in {r.key for r in extract_bases_requirements(text)}


def test_control_characters_never_reach_a_quote() -> None:
    [r] = extract_bases_requirements("Requisitos: Carecer de fines\x00 de lucro y cumplir los fines\x07 de la entidad.")
    assert r.key == "sin_animo_lucro" and "\x00" not in r.quote and "\x07" not in r.quote


@pytest.mark.parametrize("data", [b"<html>no es un pdf</html>", b"%PDF-1.4 roto"])
def test_unreadable_bases_are_unchecked(data: bytes) -> None:
    assert bases_check_from_pdf(data, "u") == BasesCheck(url="u", status="sin_comprobar", requirements=[])


# ---------- BDNS connector ----------

NOW = datetime(2026, 11, 15, 12, 0, tzinfo=settings.tz)


def _transport() -> httpx.MockTransport:
    def handler(request: httpx.Request) -> httpx.Response:
        p = request.url.params
        if request.url.path.endswith("/convocatorias/busqueda") and p.get("descripcion") == "medio ambiente":
            row = {k: DETAIL_923290.get(k) for k in ("descripcion", "fechaRecepcion")}
            ministry = "MINISTERIO PARA LA TRANSICIÓN ECOLÓGICA Y EL RETO DEMOGRÁFICO"
            item = {**row, "numeroConvocatoria": "923290", "nivel1": "ESTADO", "nivel2": ministry,
                    "nivel3": "DIRECCIÓN GENERAL DE SERVICIOS"}  # fmt: skip
            return httpx.Response(200, json={"content": [item] if p["page"] == "0" else [], "totalElements": 1})
        if request.url.path.endswith("/convocatorias") and p.get("numConv") == "923290":
            return httpx.Response(200, json=DETAIL_923290)
        return httpx.Response(404)

    return httpx.MockTransport(handler)


async def _fetch_923290(monkeypatch: pytest.MonkeyPatch, download: object) -> tuple[object, Memo, list[str]]:
    monkeypatch.setattr(bdns, "local_now", lambda: NOW)
    memo, asked = Memo(), []

    async def fake(url: str) -> bytes | None:
        asked.append(url)
        return await download(url)  # type: ignore[operator]

    async with Http(transport=_transport()) as http:
        result = await bdns.BdnsSource().fetch(SourceContext(http=http, memo=memo, download_pdf=fake))
    [item] = [r for r in result.items if r.id == "bdns:923290"]
    return score_raw(item, NOW.date()), memo, asked


async def test_ingest_reads_the_bases_and_resolves_the_contradiction(monkeypatch: pytest.MonkeyPatch) -> None:
    async def download(url: str) -> bytes | None:
        return BASES_PDF.read_bytes()

    o, memo, asked = await _fetch_923290(monkeypatch, download)
    assert asked == [BASES_URL]  # urlBasesReguladoras only, never the sede electrónica
    assert o.bases_check is not None and o.bases_check.status == "leidas" and o.bases_check.url == BASES_URL
    assert {"ambito_estatal", "utilidad_publica", "auditoria", "antiguedad"} <= {
        r.key for r in o.bases_check.requirements
    }
    assert o.fit.is_ong_eligible is True and o.fit.beneficiaries_conflict == "bases"
    # the derived result (not the PDF) is memoised and persisted, so the next ingest does not download it again
    [entry] = [m for m in memo.persisted_since(0) if m.key.startswith("bdns:bases:")]
    assert entry.value["status"] == "leidas"
    assert "basesCheck" in o.to_json()
    assert (adjusted_fit(o).score, adjusted_fit(o).tier) == (77, "alto")  # as before this change


async def test_ingest_without_bases_marks_requirements_unchecked(monkeypatch: pytest.MonkeyPatch) -> None:
    async def download(url: str) -> bytes | None:
        return None  # network or HTTP failure

    o, memo, _ = await _fetch_923290(monkeypatch, download)
    assert o.bases_check == BasesCheck(url=BASES_URL, status="sin_comprobar", requirements=[])
    # a failed download is tried again tomorrow; a page that is not a PDF would keep the long TTL
    [entry] = [m for m in memo.persisted_since(0) if m.key.startswith("bdns:bases:")]
    assert round((entry.expires_at - time.time()) / 3600) == 24
    assert o.fit.is_ong_eligible is None and o.fit.beneficiaries_conflict == "sin_resolver"
    # still "alto" as listed (with the territory fit, ADR 0007): in the landing demo and in «Próximas ediciones»
    assert (adjusted_fit(o).score, adjusted_fit(o).tier) == (63, "alto")


async def test_bases_on_a_host_outside_the_allow_list_are_not_downloaded(monkeypatch: pytest.MonkeyPatch) -> None:
    detail = {**DETAIL_923290, "urlBasesReguladoras": "https://intranet.example.org/bases.pdf"}
    monkeypatch.setitem(DETAIL_923290, "urlBasesReguladoras", detail["urlBasesReguladoras"])

    async def download(url: str) -> bytes | None:
        raise AssertionError("must not download")

    o, _, asked = await _fetch_923290(monkeypatch, download)
    assert asked == []
    assert o.bases_check is not None and o.bases_check.status == "sin_comprobar"
