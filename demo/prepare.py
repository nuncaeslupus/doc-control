"""Prepare the promo video's real inputs and results.  Usage: prepare.py <build-dir>

Writes a set of invented contracts as real .docx files, has doc-control move the
company to a new address as tracked changes, converts the before and after pages with
LibreOffice (soffice) and pdftoppm, and renders the real operation results as cards.
"""
# ruff: noqa: E501, S101, S603, S607

import html
import json
import os
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

OLD = "14 Harbour Street, Leeds LS1 4AB"
NEW = "7 Granary Wharf, Leeds LS1 4BR"
CO = "Northwind Studio Ltd"
DC = os.environ.get("DOC_CONTROL", "doc-control")
DPI = 130

CT = (
    '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
    '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
    '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
    '<Default Extension="xml" ContentType="application/xml"/>'
    '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
    "</Types>"
)
RELS = (
    '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
    '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
    '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>'
    "</Relationships>"
)
NS = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'


def esc(s: str) -> str:
    return html.escape(s, quote=False)


def para(
    text, size=11, bold=False, align="left", after=120, color="1F2937", font="Arial", italic=False
):
    rpr = (
        f'<w:rFonts w:ascii="{font}" w:hAnsi="{font}"/>'
        + ("<w:b/>" if bold else "")
        + ("<w:i/>" if italic else "")
        + f'<w:color w:val="{color}"/><w:sz w:val="{size * 2}"/>'
    )
    ppr = f'<w:pPr><w:spacing w:after="{after}" w:line="264" w:lineRule="auto"/><w:jc w:val="{align}"/></w:pPr>'
    return f'<w:p>{ppr}<w:r><w:rPr>{rpr}</w:rPr><w:t xml:space="preserve">{esc(text)}</w:t></w:r></w:p>'


def table(rows: list[list[str]], widths: list[int]) -> str:
    out = '<w:tbl><w:tblPr><w:tblW w:w="0" w:type="auto"/><w:tblBorders>'
    for side in ("top", "left", "bottom", "right", "insideH", "insideV"):
        out += f'<w:{side} w:val="single" w:sz="4" w:space="0" w:color="9CA3AF"/>'
    out += (
        "</w:tblBorders></w:tblPr><w:tblGrid>"
        + "".join(f'<w:gridCol w:w="{w}"/>' for w in widths)
        + "</w:tblGrid>"
    )
    for i, row in enumerate(rows):
        out += "<w:tr>"
        for w, cell in zip(widths, row, strict=True):
            p = para(cell, size=10, bold=i == 0, after=40).replace("<w:p>", "<w:p>", 1)
            out += f'<w:tc><w:tcPr><w:tcW w:w="{w}" w:type="dxa"/></w:tcPr>{p}</w:tc>'
        out += "</w:tr>"
    return out + "</w:tbl>"


def write_docx(path: Path, body: str) -> None:
    sect = '<w:sectPr><w:pgSz w:w="11906" w:h="16838"/><w:pgMar w:top="1000" w:right="1300" w:bottom="1000" w:left="1300" w:header="600" w:footer="600" w:gutter="0"/></w:sectPr>'
    doc = f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<w:document {NS}><w:body>{body}{sect}</w:body></w:document>'
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", CT)
        zf.writestr("_rels/.rels", RELS)
        zf.writestr("word/document.xml", doc)


# (file name, title, counterparty, subject paragraphs). The company's address sits in the
# letterhead, the parties block and the notices clause of each.
DOCS = [
    (
        "service-agreement",
        "Service Agreement",
        "Alder & Finch LLP",
        "The Supplier will design and deliver the website described in Schedule 1 within twelve weeks of signature.",
    ),
    (
        "nda",
        "Mutual Non-Disclosure Agreement",
        "Brightwell Labs Ltd",
        "Each party will keep the other's confidential information secret and use it only to assess the proposed project.",
    ),
    (
        "office-lease",
        "Licence to Occupy",
        "Granary Wharf Estates",
        "The Licensor grants the Company the right to occupy the second-floor studio for a term of twenty-four months.",
    ),
    (
        "supplier-terms",
        "Supplier Terms",
        "Pennine Print Co.",
        "Goods are delivered within ten working days. Risk passes on delivery; title passes on payment in full.",
    ),
    (
        "freelance-contract",
        "Freelance Contract",
        "Marta Kowalska",
        "The Contractor will provide illustration services at the day rate set out in the fee table below.",
    ),
    (
        "licence-agreement",
        "Software Licence",
        "Tern Analytics Ltd",
        "The Licensor grants a non-exclusive, non-transferable licence to use the Software at the address of the Licensee.",
    ),
    (
        "data-processing",
        "Data Processing Addendum",
        "Calder Health CIC",
        "The Processor acts only on the Controller's documented instructions and keeps personal data inside the UK.",
    ),
    (
        "sponsorship",
        "Sponsorship Letter",
        "Yorkshire Makers Fund",
        "The Sponsor will contribute the amount below towards the autumn exhibition, payable within thirty days of invoice.",
    ),
]


def build_doc(path: Path, title: str, party: str, subject: str) -> None:
    b = para(CO, 16, True, "right", 0, "1D4ED8")
    b += para(OLD, 10, False, "right", 360, "6B7280")
    b += para(title, 22, True, "left", 200, "111827", "Georgia")
    b += para(
        f"This agreement is made between {CO} of {OLD} (the Company) and {party} (the Counterparty).",
        12,
        False,
        "left",
        160,
    )
    b += para("1. Subject", 12, True, "left", 60)
    b += para(subject, 12, False, "left", 160)
    b += para("2. Fees", 12, True, "left", 60)
    b += table(
        [["Item", "Amount"], ["Fixed fee", "GBP 4,800"], ["Expenses", "At cost"]], [4200, 3000]
    )
    b += para("", 6, after=80)
    b += para("3. Notices", 12, True, "left", 60)
    b += para(
        f"Notices to the Company must be sent to {OLD}, marked for the attention of the Managing Director.",
        12,
        False,
        "left",
        160,
    )
    b += para("Signed for the Company", 11, True, "left", 40)
    b += para(f"{CO}, {OLD}", 11, False, "left", 40)
    write_docx(path, b)


def dc(op: str, **req: object) -> dict:
    out = subprocess.run(
        [DC, op, "--json", json.dumps(req)], capture_output=True, text=True, check=False
    ).stdout
    result: dict = json.loads(out)
    return result


def lo_profile(work: Path) -> None:
    """Show insertions in green and deletions in red, as Word's simple markup does."""
    user = work / "lo" / "user"
    user.mkdir(parents=True)
    base = "/org.openoffice.Office.Writer/Revision/TextDisplay"
    items = "".join(
        f'<item oor:path="{base}/{kind}"><prop oor:name="Color" oor:op="fuse"><value>{color}</value></prop></item>'
        for kind, color in (("Insert", 0x15803D), ("Delete", 0xDC2626))
    )
    (user / "registrymodifications.xcu").write_text(
        '<?xml version="1.0" encoding="UTF-8"?>\n<oor:items xmlns:oor="http://openoffice.org/2001/registry" '
        f'xmlns:xs="http://www.w3.org/2001/XMLSchema" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">{items}</oor:items>'
    )


def pdf_png(docx: Path, out_png: Path, crop: tuple[int, int, int, int], work: Path) -> None:
    subprocess.run(
        [
            "soffice",
            f"-env:UserInstallation=file://{work}/lo",
            "--headless",
            "--convert-to",
            "pdf",
            "--outdir",
            str(work),
            str(docx),
        ],
        check=True,
        capture_output=True,
    )
    pdf = work / (docx.stem + ".pdf")
    x, y, w, h = crop
    stem = work / ("p-" + out_png.stem)
    subprocess.run(
        [
            "pdftoppm",
            "-r",
            str(DPI),
            "-f",
            "1",
            "-l",
            "1",
            "-x",
            str(x),
            "-y",
            str(y),
            "-W",
            str(w),
            "-H",
            str(h),
            "-png",
            "-singlefile",
            str(pdf),
            str(stem),
        ],
        check=True,
    )
    shutil.move(str(stem) + ".png", out_png)


CARD_CSS = """<style>
.c{font-family:Inter,'DejaVu Sans',sans-serif;color:#111827;padding:22px 26px;height:100%;box-sizing:border-box}
.op{font-family:'DejaVu Sans Mono',monospace;font-weight:700;color:#1d4ed8;font-size:21px}
.tag{display:inline-block;margin-left:10px;padding:2px 12px;border-radius:999px;background:#dcfce7;color:#166534;font-size:15px;font-weight:700}
.tag.r{background:#fee2e2;color:#991b1b}
.row{display:flex;align-items:baseline;justify-content:space-between;gap:18px;padding:9px 0;border-bottom:1px solid #e5e7eb;font-size:20px}
.row b{font-weight:700}.n{color:#166534;font-weight:700}
.old{background:#fee2e2;color:#991b1b;text-decoration:line-through;padding:0 4px;border-radius:4px}
.new{background:#dcfce7;color:#166534;padding:0 4px;border-radius:4px}
.ctx{font-size:21px;line-height:1.5;margin-top:12px}
.m{white-space:nowrap;font-family:'DejaVu Sans Mono',monospace;font-size:17px;color:#4b5563}
.big{font-size:44px;font-weight:800;letter-spacing:-1px}
</style>"""


def card(inner: str) -> dict:
    return {"html": f'{CARD_CSS}<div class="c">{inner}</div>'}


def main() -> None:
    build = Path(sys.argv[1]).resolve()
    shutil.rmtree(build, ignore_errors=True)
    for sub in ("before", "after", "png"):
        (build / sub).mkdir(parents=True)
    work = Path(tempfile.mkdtemp(prefix="dc-promo-"))
    lo_profile(work)
    try:
        for name, title, party, subject in DOCS:
            build_doc(build / "before" / f"{name}.docx", title, party, subject)
            shutil.copy(build / "before" / f"{name}.docx", build / "after" / f"{name}.docx")

        results: dict[str, dict] = {}
        finds = dc(
            "text.find",
            doc=str(build / "before/service-agreement.docx"),
            query="14 Harbour Street",
            limit=5,
            context=24,
        )
        for name, *_ in DOCS:
            results[name] = dc(
                "term.rename",
                doc=str(build / "after" / f"{name}.docx"),
                **{"from": OLD, "to": NEW},
                author="Your agent",
            )
            assert results[name]["ok"], results[name]
        hero = str(build / "after/service-agreement.docx")
        dc(
            "comment.add",
            doc=hero,
            at=results["service-agreement"]["result"]["preview"][2]["at"],
            text="New postcode confirmed with the landlord?",
            author="Your agent",
        )
        review = dc("review.list", doc=hero)
        # The paragraph addresses changed with the edit: an old one is refused, not guessed.
        old_at = results["service-agreement"]["result"]["preview"][1]["at"]
        stale = dc("text.replace", doc=hero, at=old_at, text="Leeds")
        assert not stale["ok"], stale
        (build / "stale.json").write_text(
            json.dumps({"doc": "service-agreement.docx", "at": old_at, "text": "Leeds"}, indent=1)
        )

        # Pages: a wide crop of the hero (before / after), and a crop per document.
        hero_crop = (95, 10, 900, 430)
        pdf_png(
            build / "before/service-agreement.docx", build / "png/hero-before.png", hero_crop, work
        )
        pdf_png(
            build / "after/service-agreement.docx", build / "png/hero-after.png", hero_crop, work
        )
        for name, *_ in DOCS:
            pdf_png(
                build / "after" / f"{name}.docx",
                build / "png" / f"{name}.png",
                (60, 60, 960, 830),
                work,
            )

        total = sum(r["result"]["counts"]["replaced"] for r in results.values())
        revs = sum(len(r["result"]["revision_ids"]) for r in results.values())
        rows = "".join(
            f'<div class="row"><span class="m">{n}.docx</span><span class="n">{results[n]["result"]["counts"]["replaced"]} changes</span></div>'
            for n, *_ in DOCS[:6]
        )
        (build / "summary.json").write_text(
            json.dumps({"files": len(DOCS), "changes": total, "revisions": revs})
        )
        (build / "summary.html").write_text(
            card(
                f'<div><span class="op">term.rename</span><span class="tag">tracked</span></div>{rows}'
                f'<div class="row"><span>+ 2 more files</span><span class="n">{total} changes in all</span></div>'
            )["html"]
        )

        m = finds["result"]["matches"]
        ctx = "".join(
            f'<div class="row"><span class="m">{x["at"]}</span><span>{esc(x["context"])}</span></div>'
            for x in m[:3]
        )
        (build / "find.html").write_text(
            card(
                f'<div><span class="op">text.find</span><span class="tag">read only</span></div><div class="big" style="margin:10px 0">{finds["result"]["total"]} matches</div>{ctx}'
            )["html"]
        )
        prev = results["service-agreement"]["result"]["preview"]
        pv = "".join(
            f'<div class="row" style="display:block"><span class="m">{p["at"]}</span><div class="ctx"><span class="old">{esc(p["before"])}</span> <span class="new">{esc(p["after"])}</span></div></div>'
            for p in prev[:3]
        )
        (build / "rename.html").write_text(
            card(
                f'<div><span class="op">term.rename</span><span class="tag">tracked</span></div>{pv}'
            )["html"]
        )

        rl = review["result"]
        t = rl["totals"]
        (build / "review.html").write_text(
            card(
                f'<div><span class="op">review.list</span><span class="tag">what Word will show</span></div>'
                f'<div class="row"><span>Insertions</span><b>{t["insert"]}</b></div>'
                f'<div class="row"><span>Deletions</span><b>{t["delete"]}</b></div>'
                f'<div class="row"><span>Replacements</span><b>{t["replace"]}</b></div>'
                f'<div class="row"><span>Comments</span><b>{t["comments"]}</b></div>'
                f'<div class="row"><span>By author</span><b>{esc(", ".join(t["by_author"]))}</b></div>'
            )["html"]
        )
        err = stale["error"]
        (build / "stale.html").write_text(
            card(
                f'<div><span class="op">text.replace</span><span class="tag r">refused</span></div>'
                f'<div class="big" style="margin:14px 0;color:#991b1b;font-size:38px">{esc(err["code"])}</div>'
                f'<div class="ctx"><b>{esc(err["message"])}.</b> {esc(err["hint"])}</div>'
            )["html"]
        )
        print(f"prepared {len(DOCS)} documents, {total} tracked changes, {revs} revisions")
    finally:
        shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    main()
