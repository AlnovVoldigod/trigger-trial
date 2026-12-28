"""Extract the three maps the readers see from the prospectus into private/ (never committed).

python tools/prep_inputs.py            original maps
python tools/prep_inputs.py --tamper   also the two altered copies described in sealed/jamaica_2024/tamper.json
"""
import hashlib
import json
import shutil
import sys
from pathlib import Path

import pymupdf

ROOT = Path(__file__).parents[1]
PDF = ROOT / "private" / "ft2024-XS2806459314.pdf"
SHA256 = "c6906e1d8a40f908d568e80941c403beb06f92ccc7a4d1942e804150cbca6ff5"
OUT = ROOT / "private" / "jamaica_2024"
MAPS = [(42, 0), (95, 0), (95, 1)]  # (PDF page, image on page): box numbers PT-14, Min CP1 and Min CP2 II-3


def extract():
    if hashlib.sha256(PDF.read_bytes()).hexdigest() != SHA256:
        sys.exit("prospectus file differs from the pinned version")
    doc = pymupdf.open(PDF)
    (OUT / "original").mkdir(parents=True, exist_ok=True)
    for i, (page, index) in enumerate(MAPS, 1):
        # Only embedded map images leave the PDF, never page text, so no payout table can reach a reader.
        assert "Modeled Payout Rate" not in doc[page - 1].get_text() and "Table 1" not in doc[page - 1].get_text()
        image = doc.extract_image(doc[page - 1].get_images()[index][0])
        assert image["ext"] == "jpeg"
        target = OUT / "original" / f"map{i}.jpeg"
        target.write_bytes(image["image"])
        print(target.relative_to(ROOT), image["width"], "x", image["height"])


def tamper():
    changes = json.loads((ROOT / "sealed" / "jamaica_2024" / "tamper.json").read_text())
    for name, c in changes.items():
        shutil.copytree(OUT / "original", OUT / name, dirs_exist_ok=True)
        target = OUT / name / "map2.jpeg"
        doc = pymupdf.open(target)
        pdf = pymupdf.open("pdf", doc.convert_to_pdf())
        page = pdf[0]
        scale = page.rect.width / pymupdf.Pixmap(str(target)).width
        box = pymupdf.Rect(*c["label_px"]) * scale
        page.draw_rect(box, color=None, fill=(1, 1, 1))
        page.insert_textbox(box + (0, box.height * 0.25, 0, box.height * 0.3), str(c["min_cp1"]),
                            fontsize=16 * scale, align=pymupdf.TEXT_ALIGN_CENTER, color=(0.2, 0.2, 0.2))
        page.get_pixmap(matrix=pymupdf.Matrix(1 / scale, 1 / scale)).save(target, jpg_quality=95)
        print("altered", target.relative_to(ROOT))


if __name__ == "__main__":
    extract()
    if "--tamper" in sys.argv:
        tamper()
