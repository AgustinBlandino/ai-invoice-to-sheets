"""Generate the synthetic sample invoices in samples/invoices/.

All companies, people and numbers are fictional. Run:
    python samples/generate_samples.py
Requires reportlab and pillow (pip install -e ".[dev]"); the scanned sample also needs
poppler's `pdftoppm` on PATH.
"""

from __future__ import annotations

import random
import shutil
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path

from PIL import Image, ImageFilter
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, LETTER
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas

OUT = Path(__file__).parent / "invoices"


@dataclass
class Spec:
    file: str
    vendor: str
    vendor_lines: list[str]
    title: str
    number: str
    date: str
    due: str | None
    bill_to: list[str]
    items: list[tuple[str, float, float]]  # description, qty, unit price
    tax_rate: float
    labels: dict
    money: callable
    printed_subtotal: float | None = None  # override to simulate a wrong invoice
    footer: str = ""
    accent: tuple = (0.15, 0.35, 0.6)
    page: tuple = LETTER


def usd(x: float) -> str:
    return f"${x:,.2f}"


def ars(x: float) -> str:
    s = f"{x:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return f"$ {s}"


EN = dict(bill_to="BILL TO", date="Invoice date", due="Due date", number="Invoice #",
          desc="Description", qty="Qty", unit="Unit price", amount="Amount",
          subtotal="Subtotal", tax="Sales tax", total="TOTAL DUE")
ES = dict(bill_to="CLIENTE", date="Fecha de emisión", due="Vencimiento", number="Nº",
          desc="Descripción", qty="Cant.", unit="P. unitario", amount="Importe",
          subtotal="Subtotal neto", tax="IVA 21%", total="TOTAL")


def draw(spec: Spec, path: Path) -> None:
    c = canvas.Canvas(str(path), pagesize=spec.page)
    c.setTitle(f"{spec.title} {spec.number}")
    c.setAuthor(spec.vendor)
    w, h = spec.page
    L = spec.labels
    m = 18 * mm

    c.setFillColorRGB(*spec.accent)
    c.rect(0, h - 8 * mm, w, 8 * mm, fill=1, stroke=0)
    c.setFillColor(colors.black)
    c.setFont("Helvetica-Bold", 18)
    c.drawString(m, h - 25 * mm, spec.vendor)
    c.setFont("Helvetica", 9)
    for i, line in enumerate(spec.vendor_lines):
        c.drawString(m, h - 31 * mm - i * 4.2 * mm, line)

    c.setFont("Helvetica-Bold", 22)
    c.setFillColorRGB(*spec.accent)
    c.drawRightString(w - m, h - 25 * mm, spec.title)
    c.setFillColor(colors.black)
    c.setFont("Helvetica", 10)
    meta = [(L["number"], spec.number), (L["date"], spec.date)]
    if spec.due:
        meta.append((L["due"], spec.due))
    for i, (k, v) in enumerate(meta):
        y = h - 33 * mm - i * 5 * mm
        c.drawRightString(w - m - 35 * mm, y, k + ":")
        c.drawRightString(w - m, y, v)

    y = h - 62 * mm
    c.setFont("Helvetica-Bold", 9)
    c.drawString(m, y, L["bill_to"])
    c.setFont("Helvetica", 10)
    for i, line in enumerate(spec.bill_to):
        c.drawString(m, y - 5 * mm - i * 4.5 * mm, line)

    y = h - 95 * mm
    cols = [m, w - m - 75 * mm, w - m - 40 * mm, w - m]
    c.setFillColorRGB(0.93, 0.94, 0.96)
    c.rect(m - 2, y - 2 * mm, w - 2 * m + 4, 7 * mm, fill=1, stroke=0)
    c.setFillColor(colors.black)
    c.setFont("Helvetica-Bold", 9)
    c.drawString(cols[0], y, L["desc"])
    c.drawRightString(cols[1], y, L["qty"])
    c.drawRightString(cols[2], y, L["unit"])
    c.drawRightString(cols[3], y, L["amount"])
    c.setFont("Helvetica", 10)
    items_total = 0.0
    for desc, qty, unit in spec.items:
        y -= 8 * mm
        amount = round(qty * unit, 2)
        items_total += amount
        c.drawString(cols[0], y, desc)
        c.drawRightString(cols[1], y, f"{qty:g}")
        c.drawRightString(cols[2], y, spec.money(unit))
        c.drawRightString(cols[3], y, spec.money(amount))
    c.setStrokeColorRGB(0.8, 0.8, 0.8)
    c.line(m, y - 4 * mm, w - m, y - 4 * mm)

    subtotal = spec.printed_subtotal if spec.printed_subtotal is not None else round(items_total, 2)
    tax = round(subtotal * spec.tax_rate, 2)
    total = round(subtotal + tax, 2)
    y -= 14 * mm
    for label, value, bold in ((L["subtotal"], subtotal, False), (L["tax"], tax, False),
                               (L["total"], total, True)):
        c.setFont("Helvetica-Bold" if bold else "Helvetica", 12 if bold else 10)
        c.drawRightString(cols[2], y, label)
        c.drawRightString(cols[3], y, spec.money(value))
        y -= 7 * mm

    if spec.footer:
        c.setFont("Helvetica-Oblique", 8)
        c.setFillColorRGB(0.4, 0.4, 0.4)
        c.drawString(m, 20 * mm, spec.footer)
    c.save()


def scan(pdf: Path, out: Path) -> None:
    """Turn a clean PDF into an image-only 'scan': slight tilt, grey paper, blur, no text layer."""
    if not shutil.which("pdftoppm"):
        print("pdftoppm not found; skipping scanned sample")
        return
    with tempfile.TemporaryDirectory() as tmp:
        subprocess.run(["pdftoppm", "-r", "110", "-png", "-singlefile", str(pdf), f"{tmp}/p"], check=True)
        img = Image.open(f"{tmp}/p.png").convert("L")
        img = img.rotate(1.3, expand=True, fillcolor=235, resample=Image.BICUBIC)
        img = img.filter(ImageFilter.GaussianBlur(0.6))
        rnd = random.Random(7)
        px = img.load()
        for _ in range(img.width * img.height // 60):
            x, y = rnd.randrange(img.width), rnd.randrange(img.height)
            px[x, y] = max(0, px[x, y] - rnd.randrange(40, 90))
        img.save(out, "PDF", resolution=110)


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    acme = Spec(
        file="acme-office-supplies-INV-10482.pdf", vendor="Acme Office Supplies Inc.",
        vendor_lines=["1450 Market Street, Suite 300", "Denver, CO 80202", "EIN 84-1234567 · billing@acme-office.example"],
        title="INVOICE", number="INV-10482", date="Nov 28, 2026", due="Dec 28, 2026",
        bill_to=["Riverside Dental Group LLC", "Attn: Accounts Payable", "88 Pine Ave, Boulder, CO 80302"],
        items=[("Copy paper A4, 80gsm (box of 5 reams)", 6, 42.50),
               ("Black toner cartridge HP 58A", 3, 89.99),
               ("Ergonomic office chair, mesh back", 2, 249.00),
               ("Desk organizer set", 4, 18.75)],
        tax_rate=0.0825, labels=EN, money=usd, footer="Payment terms: Net 30. Thank you for your business!",
    )
    specs = [
        acme,
        Spec(
            file="_brightline-clean.pdf", vendor="Brightline Cloud Services",
            vendor_lines=["220 King St W, Toronto, ON M5H 1K4", "GST/HST 81234 5678 RT0001"],
            title="INVOICE", number="BL-2026-1187", date="Dec 01, 2026", due="Dec 15, 2026",
            bill_to=["Riverside Dental Group LLC", "88 Pine Ave, Boulder, CO 80302"],
            items=[("Managed hosting - Business plan (Dec 2026)", 1, 399.00),
                   ("Additional storage 500 GB", 2, 25.00),
                   ("Priority support add-on", 1, 79.00)],
            tax_rate=0.0, labels=EN, money=usd, accent=(0.1, 0.5, 0.45),
            footer="Services billed in USD. No sales tax applies to this invoice.",
        ),
        Spec(
            file="northwind-logistics-NW-55310.pdf", vendor="Northwind Logistics",
            vendor_lines=["9 Harbor Road, Newark, NJ 07114", "EIN 22-7654321"],
            title="INVOICE", number="NW-55310", date="Dec 05, 2026", due="Jan 04, 2027",
            bill_to=["Riverside Dental Group LLC", "88 Pine Ave, Boulder, CO 80302"],
            items=[("Pallet freight Denver -> Boulder", 2, 310.00),
                   ("Liftgate delivery", 1, 85.00),
                   ("Fuel surcharge", 1, 47.20)],
            tax_rate=0.0, labels=EN, money=usd, accent=(0.55, 0.25, 0.1),
            printed_subtotal=1024.20,  # items add up to 752.20: the demo's "doesn't add up" case
            footer="Questions? ar@northwind-logistics.example",
        ),
        Spec(
            file="distribuidora-del-sur-A-0003-00012877.pdf", vendor="Distribuidora del Sur S.R.L.",
            vendor_lines=["Av. Belgrano 1234, CABA (C1092AAN)", "CUIT 30-00000000-0 · IVA Responsable Inscripto"],
            title="FACTURA A", number="0003-00012877", date="10/12/2026", due="10/01/2027",
            bill_to=["Consultorio Ribera S.A.", "CUIT 30-11111111-1", "Calle Falsa 742, Rosario"],
            items=[("Guantes de nitrilo talle M (caja x100)", 20, 8450.00),
                   ("Barbijos tricapa (caja x50)", 10, 5200.00),
                   ("Alcohol en gel 1 L", 12, 3890.50)],
            tax_rate=0.21, labels=ES, money=ars, accent=(0.2, 0.3, 0.55), page=A4,
            footer="Datos ficticios generados para una demo. CAE 00000000000000.",
        ),
    ]
    for s in specs:
        draw(s, OUT / s.file)
    # Same invoice sent twice (e.g. forwarded by a colleague): different file, same vendor + number.
    acme_again = Spec(**{**acme.__dict__, "file": "resent-acme-office-supplies-INV-10482.pdf",
                         "footer": "COPY - Payment terms: Net 30."})
    draw(acme_again, OUT / acme_again.file)
    scan(OUT / "_brightline-clean.pdf", OUT / "brightline-cloud-BL-2026-1187-scanned.pdf")
    (OUT / "_brightline-clean.pdf").unlink()
    for p in sorted(OUT.glob("*.pdf")):
        print(p.name)


if __name__ == "__main__":
    main()
