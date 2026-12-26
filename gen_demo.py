#!/usr/bin/env python3
"""Generate final-look demo images for the 3 Sirty templates (ar + en).

Drawn directly with PIL (raqm shapes Arabic correctly) so the demo
matches the site preview exactly: clear = dark green headings with a
rule, classic = black/gray serif centered with double rules,
color = green top band with light heading boxes. Single column,
same structure as the real CV. Saves WebP under demo/.
"""
import re
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).parent
OUT = ROOT / "demo"

W, H = 1240, 1754          # A4 @150dpi
M = 110                    # side margin
CW = W - 2 * M             # content width

FONTS = {
    ("sans", "ar", False): "/usr/share/fonts/truetype/noto/NotoSansArabic-Regular.ttf",
    ("sans", "ar", True): "/usr/share/fonts/truetype/noto/NotoSansArabic-Bold.ttf",
    ("serif", "ar", False): "/usr/share/fonts/truetype/noto/NotoNaskhArabic-Regular.ttf",
    ("serif", "ar", True): "/usr/share/fonts/truetype/noto/NotoNaskhArabic-Bold.ttf",
    ("sans", "en", False): "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
    ("sans", "en", True): "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    ("serif", "en", False): "/usr/share/fonts/truetype/liberation/LiberationSerif-Regular.ttf",
    ("serif", "en", True): "/usr/share/fonts/truetype/liberation/LiberationSerif-Bold.ttf",
}

DATA = {
    "ar": {
        "name": "أحمد محمود حسن", "title": "محاسب مالي",
        "contact": ["القاهرة، مصر", "0100 123 4567 · ahmed.hassan@mail.com"],
        "summary_h": "الملخص المهني",
        "summary": "محاسب بخبرة 5 سنوات في التجارة والتوزيع، متخصص في حسابات العملاء والموردين والتقارير الشهرية، وأجيد Excel وأنظمة ERP.",
        "exp_h": "الخبرة العملية",
        "jobs": [
            ("محاسب مالي", "شركة النيل للتجارة والتوزيع · 01/2022 – حتى الآن",
             ["إعداد القيود اليومية ومراجعة حسابات العملاء والموردين",
              "إعداد تقارير مالية شهرية ومتابعة التدفقات النقدية"]),
            ("مساعد محاسب", "مكتب الأمل للمحاسبة · 03/2020 – 12/2021",
             ["تسجيل الفواتير ومتابعة التحصيل من العملاء",
              "إعداد إقرارات ضريبة القيمة المضافة في مواعيدها"]),
        ],
        "edu_h": "التعليم", "degree": "بكالوريوس تجارة — قسم محاسبة",
        "school": "جامعة عين شمس · 2019 · تقدير جيد جدًا",
        "skills_h": "المهارات",
        "skills": "Excel متقدم، أنظمة ERP، إعداد التقارير المالية، ضريبة القيمة المضافة",
        "langs_h": "اللغات", "langs": "العربية: لغة أم، الإنجليزية: جيد",
    },
    "en": {
        "name": "Ahmed Mahmoud Hassan", "title": "Financial Accountant",
        "contact": ["Cairo, Egypt · +20 100 123 4567 · ahmed.hassan@mail.com"],
        "summary_h": "Professional Summary",
        "summary": "Accountant with 5 years of experience in trading and distribution, specialized in customer and supplier accounts and monthly reporting. Proficient in Excel and ERP systems.",
        "exp_h": "Work Experience",
        "jobs": [
            ("Financial Accountant", "Nile Trading & Distribution · 01/2022 – Present",
             ["Prepared journal entries and reviewed customer and supplier accounts",
              "Produced monthly financial reports and tracked cash flow"]),
            ("Assistant Accountant", "Al Amal Accounting Office · 03/2020 – 12/2021",
             ["Recorded invoices and followed up on customer collections",
              "Filed VAT returns accurately and on schedule"]),
        ],
        "edu_h": "Education", "degree": "B.Comm in Accounting",
        "school": "Ain Shams University · 2019 · Very Good",
        "skills_h": "Skills",
        "skills": "Advanced Excel, ERP systems, Financial reporting, VAT filing",
        "langs_h": "Languages", "langs": "Arabic: Native, English: Good",
    },
}

NAVY = (22, 50, 79)
NAVY_MID = (61, 99, 145)
BAND = (23, 63, 95)
BAND_TITLE = (168, 198, 224)
BAND_CONTACT = (215, 229, 242)
BOX = (227, 237, 247)
GOLD = (168, 132, 44)
INK = (34, 34, 34)
GRAY = (85, 85, 85)


class Canvas:
    def __init__(self, tpl, lang):
        self.tpl, self.lang = tpl, lang
        self.rtl = lang == "ar"
        self.img = Image.new("RGB", (W, H), "white")
        self.d = ImageDraw.Draw(self.img)
        self.y = 0
        self.family = "serif" if tpl == "classic" else "sans"

    def font(self, size, bold=False):
        return ImageFont.truetype(FONTS[(self.family, self.lang, bold)], size)

    def runs(self, s, size, bold=False):
        """Split into Arabic / Latin runs; Arabic fonts lack Latin glyphs,
        so Latin runs use the matching Latin font (serif for classic)."""
        if not self.rtl:
            return [(s, self.font(size, bold), False)]
        parts = re.findall(r"[\u0600-\u06FF\u0750-\u077F\uFB50-\uFDFF\uFE70-\uFEFF]+|[^\u0600-\u06FF\u0750-\u077F\uFB50-\uFDFF\uFE70-\uFEFF]+", s)
        out = []
        for part in parts:
            is_ar = bool(re.match(r"[\u0600-\u06FF]", part))
            if is_ar:
                out.append((part, self.font(size, bold), True))
            else:
                latin = ImageFont.truetype(FONTS[(self.family, "en", bold)], size)
                out.append((part, latin, False))
        return out

    def line_width(self, s, size, bold=False):
        runs = [(part.strip(), f, is_ar) for part, f, is_ar in self.runs(s, size, bold) if part.strip()]
        total = 0
        for part, f, is_ar in runs:
            kw = {"font": f}
            if is_ar:
                kw.update(direction="rtl", language="ar")
            total += self.d.textlength(part, **kw)
        if len(runs) > 1:
            total += (len(runs) - 1) * size * 0.30
        return total

    def text(self, s, size, color, bold=False, align="start", x=None, width=None):
        """Draw one line on a shared baseline; align start/end/center."""
        width = width or CW
        x = M if x is None else x
        tw = self.line_width(s, size, bold)
        if align == "center":
            left = x + (width - tw) / 2
        elif (align == "start") == self.rtl:
            left = x + width - tw
        else:
            left = x
        baseline = self.y + size
        if not self.rtl:
            self.d.text((left, baseline), s, font=self.font(size, bold),
                        fill=color, anchor="ls")
            return tw
        # RTL: first logical run sits rightmost, later runs go left of it.
        runs = [(part.strip(), f, is_ar) for part, f, is_ar in self.runs(s, size, bold) if part.strip()]
        cursor = left + tw
        for i, (part, f, is_ar) in enumerate(runs):
            kw = {"font": f}
            if is_ar:
                kw.update(direction="rtl", language="ar")
            w = self.d.textlength(part, **kw)
            cursor -= w
            self.d.text((cursor, baseline), part, fill=color, anchor="ls", **kw)
            if i < len(runs) - 1:
                cursor -= size * 0.30
        return tw

    def wrap(self, s, size, bold=False, width=None):
        f = self.font(size, bold)
        width = width or CW
        words, lines, cur = s.split(), [], ""
        for w in words:
            trial = f"{cur} {w}".strip()
            if self.line_width(trial, size, bold) <= width or not cur:
                cur = trial
            else:
                lines.append(cur)
                cur = w
        if cur:
            lines.append(cur)
        return lines

    def para(self, s, size=33, color=INK, bold=False, lh=1.45, indent=0):
        for line in self.wrap(s, size, bold, CW - indent):
            x = M + (0 if self.rtl else indent)
            self.text(line, size, color, bold, x=x, width=CW - indent)
            self.y += int(size * lh)

    def heading(self, title):
        self.y += 26
        if self.tpl == "color":
            self.d.rectangle([M, self.y, M + CW, self.y + 62], fill=BOX)
            self.y += 8
            self.text(title, 36, BAND, bold=True,
                      x=M + 18, width=CW - 36)
            self.y += 62
        elif self.tpl == "classic":
            t = title.upper() if self.lang == "en" else title
            if self.lang == "en":
                t = " ".join(t)  # letter-spaced look
            self.text(t, 33, (17, 17, 17), bold=True)
            self.y += 52
            for dy in (0, 7):
                self.d.line([M, self.y + dy, M + CW, self.y + dy], fill=GOLD, width=3)
            self.y += 22
        else:  # clear
            self.text(title, 37, NAVY, bold=True)
            self.y += 66
            self.d.line([M, self.y, M + CW, self.y], fill=NAVY, width=5)
            self.y += 20

    def head(self, d):
        if self.tpl == "color":
            self.d.rectangle([0, 0, W, 330], fill=BAND)
            self.y = 62
            self.text(d["name"], 66, (255, 255, 255), bold=True)
            self.y += 92
            self.text(d["title"], 40, BAND_TITLE, bold=True)
            self.y += 66
            for c in d["contact"]:
                self.text(c, 31, BAND_CONTACT)
                self.y += 46
            self.y = 330
        elif self.tpl == "classic":
            self.y = 84
            self.text(d["name"], 64, (17, 17, 17), bold=True, align="center")
            self.y += 94
            self.text(d["title"], 38, (68, 68, 68), bold=True, align="center")
            self.y += 64
            for c in d["contact"]:
                self.text(c, 31, GRAY, align="center")
                self.y += 46
            self.y += 14
            for dy in (0, 8):
                self.d.line([M, self.y + dy, M + CW, self.y + dy], fill=GOLD, width=3)
            self.y += 26
        else:  # clear
            self.y = 84
            self.text(d["name"], 66, NAVY, bold=True)
            self.y += 94
            self.text(d["title"], 40, NAVY_MID, bold=True)
            self.y += 66
            for c in d["contact"]:
                self.text(c, 31, GRAY)
                self.y += 46
            self.y += 10


def render(tpl, lang):
    d = DATA[lang]
    c = Canvas(tpl, lang)
    c.head(d)
    c.heading(d["summary_h"])
    c.para(d["summary"])
    c.heading(d["exp_h"])
    for title, meta, duties in d["jobs"]:
        c.text(title, 36, INK, bold=True)
        c.y += 52
        c.text(meta, 31, GRAY)
        c.y += 50
        for duty in duties:
            # bullet at the start edge, text indented
            bx = M + CW - 14 if c.rtl else M + 2
            c.d.ellipse([bx, c.y + 16, bx + 10, c.y + 26], fill=INK)
            c.para(duty, indent=36)
        c.y += 14
    c.heading(d["edu_h"])
    c.text(d["degree"], 36, INK, bold=True)
    c.y += 52
    c.text(d["school"], 31, GRAY)
    c.y += 50
    c.heading(d["skills_h"])
    c.para(d["skills"])
    c.heading(d["langs_h"])
    c.para(d["langs"])
    return c.img


def main():
    OUT.mkdir(exist_ok=True)
    for tpl in ("clear", "classic", "color"):
        for lang in ("ar", "en"):
            img = render(tpl, lang)
            img.thumbnail((880, 1245))
            dest = OUT / f"{tpl}-{lang}.webp"
            img.save(dest, "WEBP", quality=85, method=6)
            print(dest.name, img.size, dest.stat().st_size)


if __name__ == "__main__":
    main()
