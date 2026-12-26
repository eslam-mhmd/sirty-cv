#!/usr/bin/env python3
"""Generate final-look demo images for the 3 Sirty templates (ar + en).

Renders each template as HTML with the sample CV, converts with
LibreOffice to PDF, rasterizes with pdftoppm, and saves compressed
WebP images under demo/. Real text rendering, no AI imagery.
"""
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).parent
OUT = ROOT / "demo"

DATA = {
    "ar": {
        "dir": "rtl", "name": "أحمد محمود حسن", "title": "محاسب مالي",
        "contact": "القاهرة، مصر<br><span dir='ltr'>0100 123 4567 · ahmed.hassan@mail.com</span>",
        "summary_h": "الملخص المهني",
        "summary": "محاسب بخبرة 5 سنوات في التجارة والتوزيع، متخصص في حسابات العملاء والموردين والتقارير الشهرية، وأجيد Excel وأنظمة ERP.",
        "exp_h": "الخبرة العملية",
        "jobs": [
            ("محاسب مالي", "شركة النيل للتجارة والتوزيع · 01/2022 – حتى الآن",
             ["إعداد القيود اليومية ومراجعة حسابات العملاء والموردين",
              "إعداد تقارير مالية شهرية ومتابعة التدفقات النقدية",
              ]),
            ("مساعد محاسب", "مكتب الأمل للمحاسبة · 03/2020 – 12/2021",
             ["تسجيل الفواتير ومتابعة التحصيل من العملاء",
              "إعداد إقرارات ضريبة القيمة المضافة في مواعيدها"]),
        ],
        "edu_h": "التعليم", "degree": "بكالوريوس تجارة — قسم محاسبة",
        "school": "جامعة عين شمس · 2019 · تقدير جيد جدًا",
        "skills_h": "المهارات", "skills": "Excel متقدم، أنظمة ERP، إعداد التقارير المالية، ضريبة القيمة المضافة",
        "langs_h": "اللغات", "langs": "العربية: لغة أم، الإنجليزية: جيد",
        "extra_h": "كورسات ومشاريع", "extra": "دورة المحاسبة المالية المتقدمة — 2023",
    },
    "en": {
        "dir": "ltr", "name": "Ahmed Mahmoud Hassan", "title": "Financial Accountant",
        "contact": "Cairo, Egypt &nbsp;·&nbsp; +20 100 123 4567 &nbsp;·&nbsp; ahmed.hassan@mail.com",
        "summary_h": "Professional Summary",
        "summary": "Accountant with 5 years of experience in trading and distribution, specialized in customer and supplier accounts and monthly reporting. Proficient in Excel and ERP systems.",
        "exp_h": "Work Experience",
        "jobs": [
            ("Financial Accountant", "Nile Trading &amp; Distribution · 01/2022 – Present",
             ["Prepared journal entries and reviewed customer and supplier accounts",
              "Produced monthly financial reports and tracked cash flow",
              ]),
            ("Assistant Accountant", "Al Amal Accounting Office · 03/2020 – 12/2021",
             ["Recorded invoices and followed up on customer collections",
              "Filed VAT returns accurately and on schedule"]),
        ],
        "edu_h": "Education", "degree": "B.Comm in Accounting",
        "school": "Ain Shams University · 2019 · Very Good",
        "skills_h": "Skills", "skills": "Advanced Excel, ERP systems, Financial reporting, VAT filing",
        "langs_h": "Languages", "langs": "Arabic: Native, English: Good",
        "extra_h": "Courses &amp; Projects", "extra": "Advanced Financial Accounting course — 2023",
    },
}

# Template styles mirror #cvSheet rules in index.html.
STYLES = {
    "clear": """
      body{font-family:'Noto Sans Arabic','DejaVu Sans',sans-serif}
      .name{color:#14301f} .title{color:#175c3a}
      .sec-h{color:#14301f;border-bottom:2.5px solid #175c3a}
    """,
    "classic": """
      body{font-family:'Noto Naskh Arabic','Liberation Serif',serif}
      .name{color:#14301f} .title{color:#175c3a}
      .sec-h{color:#14301f;border-bottom:1.2px solid #999;letter-spacing:.4px}
    """,
    "color": """
      body{font-family:'Noto Sans Arabic','DejaVu Sans',sans-serif}
      .rule{height:4px;background:#175c3a;margin-top:12px}
      .name{color:#175c3a} .title{color:#b4552d}
      .sec-h{color:#14301f;background:#eef3ee;padding:6px 10px}
    """,
}

BASE = """
@page{size:A4;margin:0}
body{margin:0;padding:18px 34px;color:#222;font-size:12.5px;line-height:1.25;background:#fff}
div,p,li{margin:0;padding:0}
body.ar{font-size:11.5px;line-height:1.2}
.name{font-size:28px;font-weight:bold;line-height:1.25}
.title{font-size:16px;font-weight:bold;margin-top:2px}
.contact{font-size:13.5px;color:#555;margin-top:8px}
.sec-h{font-size:15px;font-weight:bold;margin:10px 0 5px;padding:0 0 3px}
.job{margin-bottom:9px}
.jt{font-weight:bold;font-size:14px}
.jm{color:#555;font-size:13.5px}
ul{margin:5px 0 0;padding-inline-start:20px}
li{margin-bottom:2px}
p{margin:0}
"""


def html_for(tpl, lang):
    d = DATA[lang]
    rule = "<div class='rule'></div>" if tpl == "color" else ""
    body_style = "font-size:11px;line-height:1.15" if lang == "ar" else ""
    jobs = "".join(
        f"<div class='job'><div class='jt'>{t}</div><div class='jm'>{m}</div>"
        f"<ul>{''.join(f'<li>{x}</li>' for x in duties)}</ul></div>"
        for t, m, duties in d["jobs"]
    )
    return f"""<!DOCTYPE html><html lang="{lang}" dir="{d['dir']}"><head><meta charset="UTF-8">
<style>{BASE}{STYLES[tpl]}</style></head><body class="{lang}" style="{body_style}">
<div class="head"><div class="name">{d['name']}</div>
<div class="title">{d['title']}</div>
<div class="contact">{d['contact']}</div>{rule}</div>
<div class='sec-h'>{d['summary_h']}</div><p>{d['summary']}</p>
<div class='sec-h'>{d['exp_h']}</div>{jobs}
<div class='sec-h'>{d['edu_h']}</div><div class="job"><div class="jt">{d['degree']}</div><div class="jm">{d['school']}</div></div>
<div class='sec-h'>{d['skills_h']}</div><p>{d['skills']}</p>
<div class='sec-h'>{d['langs_h']}</div><p>{d['langs']}</p>
</body></html>"""


def main():
    from PIL import Image
    OUT.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        for tpl in STYLES:
            for lang in DATA:
                src = td / f"{tpl}-{lang}.html"
                src.write_text(html_for(tpl, lang), encoding="utf-8")
                subprocess.run(
                    ["soffice", "--headless", "--convert-to", "pdf",
                     "--outdir", str(td), str(src)],
                    check=True, capture_output=True, timeout=180)
                pdf = td / f"{tpl}-{lang}.pdf"
                subprocess.run(
                    ["pdftoppm", "-png", "-r", "150", "-f", "1", "-l", "1",
                     str(pdf), str(td / f"{tpl}-{lang}")],
                    check=True, capture_output=True, timeout=120)
                png = next(td.glob(f"{tpl}-{lang}-*.png"))
                img = Image.open(png).convert("RGB")
                img.thumbnail((880, 1245))
                dest = OUT / f"{tpl}-{lang}.webp"
                img.save(dest, "WEBP", quality=82, method=6)
                print(dest.name, img.size, dest.stat().st_size)


if __name__ == "__main__":
    main()
