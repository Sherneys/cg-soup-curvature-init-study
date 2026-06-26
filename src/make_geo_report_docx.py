# src/make_geo_report_docx.py
# Build the geometry + registration study as a .docx (Thai), HONEST framing —
# answers the advisor's request (geometric metrics, low budgets, ICP) without
# overclaiming. Reuses the style of make_report_docx.py.
#
#   python src/make_geo_report_docx.py [out.docx]

import os
import sys

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor

FONT = "Tahoma"
ACCENT = RGBColor(0x1F, 0x4E, 0x79)
OUT = sys.argv[1] if len(sys.argv) > 1 else r"C:\Users\virit\Downloads\CG-Soup_Geometry_Registration_2026-06-16.docx"


def _set_style_font(style, name=FONT):
    style.font.name = name
    rpr = style.element.get_or_add_rPr()
    rfonts = rpr.find(qn("w:rFonts"))
    if rfonts is None:
        rfonts = OxmlElement("w:rFonts"); rpr.append(rfonts)
    for a in ("w:ascii", "w:hAnsi", "w:cs", "w:eastAsia"):
        rfonts.set(qn(a), name)


def _shade(cell, hexcolor):
    tcPr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd"); shd.set(qn("w:val"), "clear"); shd.set(qn("w:fill"), hexcolor)
    tcPr.append(shd)


def _cell_text(cell, text, bold=False, white=False, size=9, fill=None):
    cell.text = ""
    p = cell.paragraphs[0]; p.paragraph_format.space_after = Pt(0)
    run = p.add_run(str(text))
    run.font.size = Pt(size); run.font.name = FONT; run.bold = bold
    if white:
        run.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)
    if fill:
        _shade(cell, fill)


def add_table(doc, headers, rows, widths=None, win_col=None):
    """win_col: optional dict {row_index: col_index} to lightly shade the better cell."""
    t = doc.add_table(rows=1, cols=len(headers)); t.style = "Table Grid"
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    for j, h in enumerate(headers):
        _cell_text(t.rows[0].cells[j], h, bold=True, white=True); _shade(t.rows[0].cells[j], "1F4E79")
    for r in rows:
        cells = t.add_row().cells
        for j, v in enumerate(r):
            _cell_text(cells[j], v)
    if widths:
        for row in t.rows:
            for j, w in enumerate(widths):
                row.cells[j].width = Inches(w)
    doc.add_paragraph().paragraph_format.space_after = Pt(4)
    return t


def add_figure(doc, path, caption, width=6.3):
    if not os.path.exists(path):
        doc.add_paragraph(f"[ไม่พบรูป: {path}]"); return
    p = doc.add_paragraph(); p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.add_run().add_picture(path, width=Inches(width))
    cap = doc.add_paragraph(); cap.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = cap.add_run(caption); r.italic = True; r.font.size = Pt(8.5)
    r.font.color.rgb = RGBColor(0x55, 0x55, 0x55)


def H(doc, text, level=1):
    h = doc.add_heading(text, level=level)
    for run in h.runs:
        run.font.name = FONT; run.font.color.rgb = ACCENT
    return h


def P(doc, text, size=10.5, space=6):
    p = doc.add_paragraph(); p.paragraph_format.space_after = Pt(space)
    r = p.add_run(text); r.font.size = Pt(size); r.font.name = FONT
    return p


def bullet(doc, text, size=10.5):
    p = doc.add_paragraph(style="List Bullet")
    r = p.add_run(text); r.font.size = Pt(size); r.font.name = FONT
    return p


# ── Build ────────────────────────────────────────────────────────────
doc = Document()
for sname in ("Normal", "Title", "Heading 1", "Heading 2", "Heading 3", "List Bullet"):
    try:
        _set_style_font(doc.styles[sname])
    except KeyError:
        pass
doc.styles["Normal"].font.size = Pt(10.5)

title = doc.add_paragraph(); title.alignment = WD_ALIGN_PARAGRAPH.CENTER
tr = title.add_run("CG-Soup — การประเมินเชิงเรขาคณิตและการ Registration")
tr.bold = True; tr.font.size = Pt(19); tr.font.color.rgb = ACCENT; tr.font.name = FONT
sub = doc.add_paragraph(); sub.alignment = WD_ALIGN_PARAGRAPH.CENTER
sr = sub.add_run("Curvature-guided vs Random init — Geometry, Low Budgets, and ICP")
sr.font.size = Pt(12.5); sr.italic = True; sr.font.name = FONT
meta = doc.add_paragraph(); meta.alignment = WD_ALIGN_PARAGRAPH.CENTER
mr = meta.add_run("ตอบ comment ที่ปรึกษา (image metric ไม่แฟร์ → วัดรูปทรง + budget ต่ำ + registration)  ·  16 มิถุนายน 2569")
mr.font.size = Pt(10); mr.font.name = FONT
doc.add_paragraph()

# 1. Abstract / honest TL;DR
H(doc, "1. บทคัดย่อ (สรุปตามจริง ไม่เคลมเกิน)")
P(doc, "ตามข้อสังเกตของที่ปรึกษาว่าตัวชี้วัดภาพ (PSNR/SSIM/LPIPS) สะท้อน ‘ภาพที่เห็น’ ไม่ใช่ ‘รูปทรง’ "
       "รายงานนี้ประเมิน CG-Soup ด้วยตัวชี้วัดเชิงเรขาคณิตโดยตรง (Chamfer, Hausdorff, Surface Normal Error, "
       "Curvature Preservation Error) เพิ่มการทดสอบที่งบสามเหลี่ยมต่ำ (100/250/500/1,000/5,000) และวัดผลด้าน "
       "Registration/ICP เทียบ curvature-guided init กับ random init บนใบหน้าจริง (ชุด A2, head-only) และฉาก buddha")
P(doc, "ข้อค้นพบ (ตรงไปตรงมา): (1) curvature ให้ค่า Chamfer/Hausdorff ดีขึ้น ~10% ที่งบ 250–5,000 สามเหลี่ยม "
       "แต่ ‘แพ้’ ที่ 100 สามเหลี่ยม (มีจุดตัด); (2) Surface Normal Error และ Curvature Preservation Error ‘เสมอกัน’ "
       "ทุกงบ; (3) ด้าน Registration/ICP ‘ไม่มีผลต่าง’ — หลังควบคุม noise (paired perturbation, 60 ครั้ง/รัน, basin sweep) "
       "พบว่า curv ≈ rand ทุกงบ จึงเป็น null result ที่ยืนยันแล้ว ไม่ใช่ ‘ยังหาไม่เจอ’")

# 2. Method
H(doc, "2. วิธีประเมิน")
bullet(doc, "Reference geometry: Poisson reconstruction ของหัว (face_a2_head_continuous, 1.87M faces → ลดเหลือ 200k; "
            "buddha = 300k). ระยะทางทุกค่านอร์มัลด้วยเส้นทแยงมุม bounding box (หน่วยเป็น % ไม่ขึ้นกับสเกล)")
bullet(doc, "Soup → จุดบนผิว: สุ่มจุดบนสามเหลี่ยมถ่วงน้ำหนักด้วย (alpha เฉลี่ย × พื้นที่) เป็นตัวแทนเชิงเรขาคณิตของ soup")
bullet(doc, "Geometric metrics: Chamfer (soup→ผิว), Hausdorff-95, Surface Normal Error (มุมเทียบ normal ผิวอ้างอิงใกล้สุด), "
            "Curvature Preservation Error (ความโค้งเฉพาะที่ผ่าน local PCA)")
bullet(doc, "Registration: แปลง soup เป็น point cloud, สุ่มบิด (perturbation) แล้ว ICP (point-to-plane) กลับเข้าผิวอ้างอิง "
            "วัดอัตราสำเร็จ (rotation error < 5°), rotation/translation error, จำนวน iteration. "
            "ควบคุม noise ด้วย perturbation ‘ชุดเดียวกัน’ สำหรับ curv และ rand (paired) + 60 ครั้ง/รัน + basin sweep 5–30°")
P(doc, "ทุกเงื่อนไขทำ 3 seeds (ยกเว้น 5,000 ของ buddha = 1 seed) สคริปต์: src/eval_geometry.py, src/eval_registration.py", size=9.5)

# 3. Geometry results
H(doc, "3. ผลเชิงเรขาคณิต — ชนะบางส่วน (มีจุดตัด)")
P(doc, "ใบหน้า A2 (head-only). Chamfer/Hausdorff: curvature ดีกว่าที่งบ 250 ขึ้นไป แต่ random ดีกว่าที่งบ 100; "
       "ส่วน Normal/Curvature เสมอกันทุกงบ (ค่าต่ำกว่า = ดีกว่า)")
add_table(doc,
          ["งบ (สามเหลี่ยม)", "init", "Chamfer %", "Hausdorff95 %", "Normal err °", "Curv err"],
          [["100", "curvature", "2.42", "10.39", "46.2", "0.0695"],
           ["100", "random", "1.87", "7.20", "45.9", "0.0690"],
           ["250", "curvature", "2.42", "9.52", "46.0", "0.0688"],
           ["250", "random", "2.68", "10.70", "46.8", "0.0689"],
           ["500", "curvature", "2.49", "9.14", "46.8", "0.0728"],
           ["500", "random", "2.75", "10.31", "47.1", "0.0727"],
           ["1,000", "curvature", "2.79", "9.35", "48.4", "0.0805"],
           ["1,000", "random", "3.08", "10.76", "48.2", "0.0809"],
           ["5,000", "curvature", "2.91", "9.42", "49.5", "0.0970"],
           ["5,000", "random", "3.20", "10.40", "49.4", "0.0945"]])
add_figure(doc, "output/figures/geometry_face.png",
           "รูปที่ 1 — เรขาคณิตเทียบงบสามเหลี่ยม (ใบหน้า A2): Chamfer/Hausdorff curvature ดีกว่าที่ 250+ (มีจุดตัดที่ 100); "
           "Normal/Curvature เสมอกันทุกงบ")
add_figure(doc, "output/figures/allocation_face.png",
           "รูปที่ 2 — การจัดสรรสามเหลี่ยมที่งบต่ำ (wireframe ทับ GT): soup เป็นสามเหลี่ยมซ้อนทับ ความต่างจึงจับได้ด้วยตัวเลข "
           "มากกว่าด้วยตา", width=5.4)

# 4. Registration results
H(doc, "4. ผล Registration / ICP — ไม่มีผลต่าง (null)")
P(doc, "ความพยายามแรก (20 ครั้ง, ไม่ paired) เห็น curv 80% vs rand 60% ที่ 5,000 ซึ่งเป็น noise. หลังขัดให้ชัด "
       "(paired, 60 ครั้ง, 15°) อัตราสำเร็จ curv ≈ rand ทุกงบ (สูง=ดีกว่า; rotation/translation error ต่ำ=ดีกว่า):")
add_table(doc,
          ["งบ", "init", "สำเร็จ %", "rot err °", "trans err %", "iters"],
          [["100", "curvature", "39", "6.11", "6.11", "9.4"],
           ["100", "random", "56", "4.94", "5.32", "9.5"],
           ["250", "curvature", "72", "4.02", "4.15", "8.8"],
           ["250", "random", "73", "3.85", "3.66", "8.9"],
           ["500", "curvature", "67", "4.14", "4.36", "8.7"],
           ["500", "random", "77", "3.75", "4.12", "8.7"],
           ["1,000", "curvature", "69", "4.21", "5.16", "9.3"],
           ["1,000", "random", "60", "5.01", "6.39", "9.0"],
           ["5,000", "curvature", "65", "4.43", "6.30", "10.2"],
           ["5,000", "random", "69", "4.37", "6.47", "10.3"]])
add_figure(doc, "output/figures/registration_basin_face.png",
           "รูปที่ 3 — Convergence basin: อัตราสำเร็จ ICP เทียบมุมบิดเริ่มต้น (5–30°). ที่ 5,000 เส้น curv/rand ทับกันสนิท; "
           "ที่ 1,000 curv สูงกว่าเล็กน้อยแต่ error bar ทับกัน → ไม่ significant")

# 5. Conclusion
H(doc, "5. ข้อสรุปและทิศทางต่อ")
bullet(doc, "ทำครบตามที่ที่ปรึกษาขอ: geometric metrics + งบต่ำ (100/250/500) + ICP + basin")
bullet(doc, "ผลจริง: curvature ลด Chamfer/Hausdorff ได้ ~10% ที่งบกลาง (250–5,000) โดยคุณภาพภาพไม่เปลี่ยน — "
            "เป็น contribution เชิง ‘ความเที่ยงเรขาคณิตต่องบสามเหลี่ยม’")
bullet(doc, "Surface Normal / Curvature Preservation เสมอ และ Registration/ICP ไม่มีผลต่าง (ยืนยันด้วยการขัด noise) — "
            "CG-Soup ‘ไม่ใช่’ เครื่องมือเร่ง/เพิ่มความแม่นการ registration บนข้อมูลนี้")
bullet(doc, "ข้อควรระวัง: ‘รูปทรงอ้างอิง’ คือ Poisson จากภาพถ่ายมือถือซึ่ง noisy เอง — สแกนเนอร์จริงอาจเปลี่ยนค่าสัมบูรณ์ "
            "(แต่การเทียบ curv-vs-rand เป็นเงื่อนไขเดียวกัน จึงยุติธรรม)")
bullet(doc, "ถ้าจะดันเรื่อง intraoral registration ต่อ ควรเปลี่ยนไปทดสอบกับสแกน/เป้าหมายจริง ไม่ใช่ Poisson reconstruction ตัวเอง")

H(doc, "ภาคผนวก — ความสามารถในการทำซ้ำ")
P(doc, "เทรน 48 รัน (output/run_geo_batch.sh) + 5,000-face เดิม; ประเมินด้วย output/run_geo_eval.sh, run_reg_eval.sh; "
       "กราฟด้วย output/plot_geo_reg.py, plot_basin.py. ผลดิบเป็น geometry.json / registration.json / registration_basin.json ในแต่ละรัน", size=9.5)

os.makedirs(os.path.dirname(OUT) or ".", exist_ok=True)
doc.save(OUT)
print(f"[saved] {OUT}")
print(f"[size] {os.path.getsize(OUT):,} bytes")
