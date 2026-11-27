"""Genera facturas y presupuestos sintéticos con su respuesta correcta.

Cada documento se genera en dos versiones:
  - "escaneado": limpio, como un PDF bien escaneado.
  - "foto": torcido, con sombra, ruido y algo de desenfoque, como la foto de
    móvil que manda un cliente de verdad.
Incluye a propósito un documento con los totales mal sumados y otro con un CIF
inválido, para comprobar que las validaciones los detectan.

    python scripts/generate_attachments.py
"""

import json
import random
import textwrap
from datetime import date
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

from claims_copilot.documents.models import InvoiceData
from claims_copilot.documents.validation import cif_control

OUT = Path(__file__).resolve().parents[1] / "data" / "attachments"
FONTS = Path("C:/Windows/Fonts")
rng = random.Random(11)


def font(size, bold=False):
    name = "arialbd.ttf" if bold else "arial.ttf"
    try:
        return ImageFont.truetype(str(FONTS / name), size)
    except OSError:
        return ImageFont.load_default(size)


def cif(seven_digits: str, letter="B") -> str:
    return f"{letter}{seven_digits}{cif_control(letter + seven_digits)}"


def eur(x: float) -> str:
    return f"{x:,.2f} €".replace(",", "X").replace(".", ",").replace("X", ".")


# (id, email asociado, fichero, dirección del emisor, datos esperados)
DOCS = [
    ("d01", "e001", "factura_fontanero.pdf", "C/ Pintor Sorolla 14, 03001 Alicante", InvoiceData(
        doc_type="factura", supplier_name="Fontanería Levante S.L.", supplier_tax_id=cif("5348712"),
        number="F-2026/0412", issue_date=date(2026, 11, 19),
        concept="Reparación urgente de tubería bajo fregadero y sustitución de latiguillos",
        base_amount=314.05, vat_rate=21, vat_amount=65.95, total=380.00)),
    ("d02", "e033", "factura.pdf", "Av. del Puerto 201, 46023 Valencia", InvoiceData(
        doc_type="factura", supplier_name="Instalaciones Hidráulicas Turia S.L.", supplier_tax_id=cif("9611540"),
        number="IHT-26-1187", issue_date=date(2026, 11, 12),
        concept="Localización de fuga y reparación de bajante en baño",
        base_amount=165.29, vat_rate=21, vat_amount=34.71, total=200.00)),
    ("d03", "e007", "presupuesto_cocina.pdf", "Ctra. de Ocaña 77, 03007 Alicante", InvoiceData(
        doc_type="presupuesto", supplier_name="Cocinas y Reformas del Mediterráneo S.L.", supplier_tax_id=cif("0457329"),
        number="P-2026-118", issue_date=date(2026, 11, 20),
        concept="Sustitución completa de mobiliario de cocina, campana, horno y pintura de techo",
        base_amount=7024.79, vat_rate=21, vat_amount=1475.21, total=8500.00)),
    ("d04", None, "factura_cristaleria.pdf", "C/ Mayor 3, 30001 Murcia", InvoiceData(
        doc_type="factura", supplier_name="Cristalería Segura S.L.", supplier_tax_id=cif("2219034"),
        number="CS/2026/0098", issue_date=date(2026, 11, 3),
        concept="Sustitución de cristal de ventana de salón 120x90 con climalit",
        base_amount=247.93, vat_rate=21, vat_amount=52.07, total=300.00)),
    ("d05", None, "factura_reforma_iva10.pdf", "C/ San Vicente 55, 46002 Valencia", InvoiceData(
        doc_type="factura", supplier_name="Reformas Albufera S.L.", supplier_tax_id=cif("7730281"),
        number="RA-0451", issue_date=date(2026, 10, 30),
        concept="Reparación de techo de baño dañado por filtración (vivienda habitual)",
        base_amount=600.00, vat_rate=10, vat_amount=60.00, total=660.00)),
]

# Documentos con errores deliberados: (id, fichero, base, datos impresos, problemas esperados)
BROKEN = [
    ("d06", "factura_mal_sumada.pdf", "C/ Colón 8, 46004 Valencia", InvoiceData(
        doc_type="factura", supplier_name="Electricidad Benlloch S.L.", supplier_tax_id=cif("3302917"),
        number="EB-2026-77", issue_date=date(2026, 11, 10), concept="Sustitución de cuadro eléctrico",
        base_amount=500.00, vat_rate=21, vat_amount=105.00, total=650.00), ["suma"]),
    ("d07", "factura_cif_invalido.pdf", "C/ Real 21, 03201 Elche", InvoiceData(
        doc_type="factura", supplier_name="Servicios Técnicos Vinalopó S.L.", supplier_tax_id="B12345678",
        number="STV-310", issue_date=date(2026, 11, 8), concept="Reparación de caldera",
        base_amount=200.00, vat_rate=21, vat_amount=42.00, total=242.00), ["cif"]),
]


def render(d: InvoiceData, address: str) -> Image.Image:
    img = Image.new("RGB", (1240, 1754), "white")  # A4 a 150 ppp
    g = ImageDraw.Draw(img)
    title = "FACTURA" if d.doc_type == "factura" else "PRESUPUESTO"
    size = 40  # reduce el tamaño si el nombre invadiría el título de la derecha
    while size > 24 and g.textlength(d.supplier_name, font=font(size, True)) > 720:
        size -= 2
    g.text((90, 90), d.supplier_name, font=font(size, True), fill="black")
    g.text((90, 145), f"CIF: {d.supplier_tax_id}", font=font(26), fill="black")
    g.text((90, 180), address, font=font(26), fill="black")
    g.text((860, 90), title, font=font(46, True), fill=(30, 60, 120))
    g.text((860, 160), f"Nº {d.number}", font=font(26), fill="black")
    g.text((860, 195), f"Fecha: {d.issue_date:%d/%m/%Y}", font=font(26), fill="black")
    g.line((90, 260, 1150, 260), fill="black", width=2)
    g.text((90, 300), "Cliente: según parte de siniestro (Nórtica Seguros)", font=font(24), fill="black")
    g.rectangle((90, 380, 1150, 430), fill=(230, 230, 230))
    g.text((105, 392), "Concepto", font=font(24, True), fill="black")
    g.text((960, 392), "Importe", font=font(24, True), fill="black")
    for k, line in enumerate(textwrap.wrap(d.concept, 62)[:3]):
        g.text((105, 455 + 35 * k), line, font=font(24), fill="black")
    g.text((960, 455), eur(d.base_amount), font=font(24), fill="black")
    y = 1150
    for label, value, bold in [("Base imponible", eur(d.base_amount), False),
                               (f"IVA {d.vat_rate:g} %", eur(d.vat_amount), False),
                               ("TOTAL", eur(d.total), True)]:
        g.text((700, y), label, font=font(28, bold), fill="black")
        g.text((960, y), value, font=font(28, bold), fill="black")
        y += 50
    g.text((90, 1600), "Forma de pago: transferencia bancaria. Gracias por su confianza.", font=font(22), fill=(90, 90, 90))
    return img


def as_phone_photo(img: Image.Image) -> Image.Image:
    """Simula una foto de móvil: giro, fondo de mesa, sombra, desenfoque y ruido."""
    w, h = img.size
    canvas = Image.new("RGB", (w + 200, h + 200), (120, 95, 70))  # mesa de madera
    canvas.paste(img, (100, 100))
    canvas = canvas.rotate(rng.uniform(-6, 6), expand=False, fillcolor=(120, 95, 70))
    shadow = Image.linear_gradient("L").resize(canvas.size).point(lambda v: 255 - int(v * 0.35))
    canvas = Image.composite(canvas, Image.new("RGB", canvas.size, (40, 40, 40)), shadow)
    canvas = canvas.filter(ImageFilter.GaussianBlur(1.2)).resize((w * 2 // 3, h * 2 // 3))
    noise = Image.effect_noise(canvas.size, 18).convert("RGB")
    return Image.blend(canvas, noise, 0.06)


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    truth = []
    items = [(i, e, f, a, d, []) for i, e, f, a, d in DOCS] + [(i, None, f, a, d, p) for i, f, a, d, p in BROKEN]
    for doc_id, email_id, filename, address, data, problems in items:
        img = render(data, address)
        folder = OUT / (email_id or "extra")
        folder.mkdir(exist_ok=True)
        img.save(folder / filename, "PDF", resolution=150)
        clean = folder / f"{doc_id}_escaneado.png"
        photo = folder / f"{doc_id}_foto.jpg"
        img.save(clean)
        as_phone_photo(img).save(photo, quality=80)
        truth.append({"doc_id": doc_id, "email_id": email_id, "filename": filename,
                      "files": {"escaneado": str(clean.relative_to(OUT)), "foto": str(photo.relative_to(OUT))},
                      "expected": data.model_dump(mode="json"), "expected_problems": problems})
    (OUT / "ground_truth.json").write_text(json.dumps(truth, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"{len(truth)} documentos x 2 versiones -> {OUT}")


if __name__ == "__main__":
    main()
