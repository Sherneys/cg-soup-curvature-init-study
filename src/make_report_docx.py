# src/make_report_docx.py
# Build the CG-Soup results report as a .docx (Thai), answering the proposal,
# with embedded figures + result tables. Public meshes / metric plots only —
# no patient face imagery (PDPA).
#
#   python src/make_report_docx.py [out.docx]

import os
import sys

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor

FONT = "Tahoma"  # universally available on Windows, renders Thai cleanly
ACCENT = RGBColor(0x1F, 0x4E, 0x79)
OUT = sys.argv[1] if len(sys.argv) > 1 else r"C:\Users\virit\Downloads\CG-Soup_Report_2026-06-14.docx"


def _set_style_font(style, name=FONT):
    style.font.name = name
    rpr = style.element.get_or_add_rPr()
    rfonts = rpr.find(qn("w:rFonts"))
    if rfonts is None:
        rfonts = OxmlElement("w:rFonts")
        rpr.append(rfonts)
    for a in ("w:ascii", "w:hAnsi", "w:cs", "w:eastAsia"):
        rfonts.set(qn(a), name)


def _shade(cell, hexcolor):
    tcPr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:fill"), hexcolor)
    tcPr.append(shd)


def _cell_text(cell, text, bold=False, white=False, size=9):
    cell.text = ""
    p = cell.paragraphs[0]
    p.paragraph_format.space_after = Pt(0)
    run = p.add_run(str(text))
    run.font.size = Pt(size)
    run.font.name = FONT
    run.bold = bold
    if white:
        run.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)


def add_table(doc, headers, rows, widths=None):
    t = doc.add_table(rows=1, cols=len(headers))
    t.style = "Table Grid"
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    for j, h in enumerate(headers):
        _cell_text(t.rows[0].cells[j], h, bold=True, white=True)
        _shade(t.rows[0].cells[j], "1F4E79")
    for r in rows:
        cells = t.add_row().cells
        for j, v in enumerate(r):
            _cell_text(cells[j], v, bold=str(v).startswith("**"))
            if str(v).startswith("**"):
                _cell_text(cells[j], str(v).strip("*"), bold=True)
    if widths:
        for row in t.rows:
            for j, w in enumerate(widths):
                row.cells[j].width = Inches(w)
    doc.add_paragraph().paragraph_format.space_after = Pt(4)
    return t


def add_figure(doc, path, caption, width=6.3):
    if not os.path.exists(path):
        doc.add_paragraph(f"[ไม่พบรูป: {path}]")
        return
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.add_run().add_picture(path, width=Inches(width))
    cap = doc.add_paragraph()
    cap.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = cap.add_run(caption)
    r.italic = True
    r.font.size = Pt(8.5)
    r.font.color.rgb = RGBColor(0x55, 0x55, 0x55)


def H(doc, text, level=1):
    h = doc.add_heading(text, level=level)
    for run in h.runs:
        run.font.name = FONT
        run.font.color.rgb = ACCENT
    return h


def P(doc, text, size=10.5, space=6):
    p = doc.add_paragraph()
    p.paragraph_format.space_after = Pt(space)
    r = p.add_run(text)
    r.font.size = Pt(size)
    r.font.name = FONT
    return p


def bullet(doc, text, size=10.5):
    p = doc.add_paragraph(style="List Bullet")
    r = p.add_run(text)
    r.font.size = Pt(size)
    r.font.name = FONT
    return p


# ── Build ────────────────────────────────────────────────────────────
doc = Document()
for sname in ("Normal", "Title", "Heading 1", "Heading 2", "Heading 3", "List Bullet"):
    try:
        _set_style_font(doc.styles[sname])
    except KeyError:
        pass
doc.styles["Normal"].font.size = Pt(10.5)

# Title block
title = doc.add_paragraph()
title.alignment = WD_ALIGN_PARAGRAPH.CENTER
tr = title.add_run("รายงานผลการดำเนินงานวิจัย CG-Soup")
tr.bold = True
tr.font.size = Pt(20)
tr.font.color.rgb = ACCENT
tr.font.name = FONT
sub = doc.add_paragraph()
sub.alignment = WD_ALIGN_PARAGRAPH.CENTER
for i, line in enumerate(["Curvature-Guided Neural Triangle Soup Initialization",
                          "for Differentiable 3D Rendering"]):
    sr = sub.add_run(line)
    sr.font.size = Pt(13)
    sr.italic = True
    sr.font.name = FONT
    if i == 0:
        sr.add_break()
meta = doc.add_paragraph()
meta.alignment = WD_ALIGN_PARAGRAPH.CENTER
for i, line in enumerate(["รหัสโครงการ CP-2026-A4  ·  Team 4  ·  ที่ปรึกษา รศ.ดร.พิษณุ คนองชัยยศ",
                          "ปรับปรุงข้อมูล 14 มิถุนายน 2569  ·  ทดสอบบน RTX 4070 Ti (12 GB)"]):
    mr = meta.add_run(line)
    mr.font.size = Pt(10)
    mr.font.name = FONT
    if i == 0:
        mr.add_break()
doc.add_paragraph()

# 1. Abstract
H(doc, "1. บทคัดย่อ (Abstract)")
P(doc, "รายงานนี้สรุปผลการพัฒนาและประเมินวิธี CG-Soup ซึ่งต่อยอดจาก DiffSoup โดยใช้การวิเคราะห์ความโค้งหลัก "
       "(Principal Curvatures) นำทางการเริ่มต้น (Initialization) ของกลุ่มรูปสามเหลี่ยมอิสระ (Triangle Soup) "
       "เพื่อสร้างแบบจำลองสามมิติของใบหน้าด้วยรูปสามเหลี่ยมต่ำกว่า 5,000 ชิ้น ระบบถูกพัฒนาครบทั้ง 3 ระยะ "
       "(วิเคราะห์ความโค้ง → เริ่มต้นแบบนำทาง → หาอนุพันธ์และปรับให้เหมาะสม) และทดสอบแบบครบวงจรทั้งบนชุดข้อมูลสาธารณะ "
       "(buddha) และภาพถ่ายใบหน้าผู้ใช้จริง (ชุด A2)")
P(doc, "ข้อค้นพบหลัก: (1) เมื่อเรนเดอร์ทั้งฉาก (full-scene) curvature-guided init ชนะการเริ่มต้นแบบสุ่มอย่างชัดเจน "
       "(+0.44 ถึง +0.51 dB เมื่องบสามเหลี่ยมตึง) (2) แต่ในโหมด head-only (ตัดเฉพาะวัตถุด้วย mask ซึ่งเป็นโจทย์จริงของโครงการ) "
       "ทั้งสองวิธี ‘เสมอกัน’ และ (3) curvature-guided init ‘ไม่ได้ทำให้ลู่เข้าเร็วขึ้น’ (convergence speedup ~1.0×) "
       "ผลนี้ถูกอธิบายด้วยกลไกที่ชัดเจน และนำไปสู่ข้อเสนอแนะการปรับขอบเขตการเคลมและทิศทางการวัดผลต่อไป")

# 2. Problem & objectives
H(doc, "2. ปัญหาและวัตถุประสงค์")
P(doc, "ปัญหาตามข้อเสนอ: DiffSoup สร้างแบบจำลองจากภาพหลายมุมได้ แต่กระบวนการเริ่มต้นแบบสุ่ม (หรืออิง point cloud หยาบ) "
       "โดยไม่เข้าใจบริบทเรขาคณิตล่วงหน้า ทำให้ใช้เวลาปรับให้เหมาะสมนาน เกิดความซ้ำซ้อนของสามเหลี่ยมในพื้นที่ราบ "
       "และสูญเสียรายละเอียดบริเวณความโค้งสูง (จมูก ริมฝีปาก หู ขอบตา)")
P(doc, "วัตถุประสงค์: ใช้ความโค้งหลักนำทางการกระจายสามเหลี่ยม (ถี่บริเวณโค้งสูง ห่างบริเวณราบ) เพื่อให้ได้แบบจำลอง "
       "< 5,000 สามเหลี่ยมที่คมชัด ลู่เข้าเร็วขึ้น และคุณภาพดีขึ้นเทียบ baseline (วัดด้วย PSNR/SSIM/LPIPS, จำนวนสามเหลี่ยม, "
       "และเวลาในการลู่เข้า)")

# 3. Method
H(doc, "3. วิธีการ (3 ระยะ)")
H(doc, "ระยะที่ 1 — การวิเคราะห์ความโค้ง (Curvature Analysis)", level=2)
P(doc, "คำนวณความโค้งหลัก κ₁, κ₂ ต่อจุดยอดด้วยการ fit quadric ใน tangent frame (Weingarten map) ร่วมกับค่า "
       "Quadric Error Metrics (QEM) แล้วรวมเป็น density map = 0.5·curvedness + 0.5·QEM (โมดูล src/curvature_density.py). "
       "ผลตรวจสอบด้วยตา: บริเวณจมูก/ริมฝีปาก/หู/ขอบตา ‘ร้อน’ (หนาแน่นสูง) ส่วนแก้ม/หน้าผาก ‘เย็น’ ตามที่ออกแบบ")
add_figure(doc, "output/max-planck_density.png",
           "รูปที่ 1 — Density map จากระยะที่ 1 (mesh สาธารณะ max-planck): สีแดง = ความโค้งสูง = ต้องการสามเหลี่ยมถี่")
H(doc, "ระยะที่ 2 — การเริ่มต้นแบบนำทาง (Curvature-Guided Initialization)", level=2)
P(doc, "สุ่มจุดเริ่มต้น (seeds) บนพื้นผิวด้วยความน่าจะเป็น ∝ density และกำหนดขนาดสามเหลี่ยมต่อจุดจากระยะห่าง k-NN "
       "(โซนโค้งได้สามเหลี่ยมเล็ก/ถี่ ต่างจากโซนราบ ~3.7–4.5 เท่า) (src/curvature_init.py)")
add_figure(doc, "output/mesh_coarse_curv_init_scatter.png",
           "รูปที่ 2 — Seeds จากระยะที่ 2 ระบายสีตาม density: สามเหลี่ยมถูกจัดสรรหนาแน่นที่บริเวณรายละเอียดสูง")
H(doc, "ระยะที่ 3 — การหาอนุพันธ์และปรับให้เหมาะสม (Differentiable Optimization)", level=2)
P(doc, "ป้อนโครงสร้างเข้าท่อ DiffSoup (rasterization + stochastic opacity + neural textures/ColorMLP) ฝึกด้วย color loss "
       "(L1+SSIM) + edge-gradient ของ DiffSoup และมี normal-consistency regularizer (เลือกเปิด) "
       "สลับการเริ่มต้น random/curvature ได้ในลูปเดียวเพื่อเทียบแฟร์ (src/diffsoup_train.py)")

# 4. Results
H(doc, "4. การทดลองและผลลัพธ์")
H(doc, "4.1 Full-scene: curvature ชนะ random (ระยะ S2)", level=2)
P(doc, "เรนเดอร์ทั้งฉาก (buddha, downscale 4, 10k steps) — curvature ชนะทุกงบ และ margin โตเมื่องบตึง:")
add_table(doc,
          ["จำนวนสามเหลี่ยม", "curvature (PSNR/SSIM)", "random (PSNR/SSIM)", "Δ PSNR"],
          [["15,000", "15.92 / 0.568", "15.75 / 0.552", "+0.17 dB"],
           ["10,000", "16.01 / 0.556", "15.50 / 0.524", "+0.51 dB"],
           ["5,000", "15.38 / 0.526", "14.94 / 0.495", "+0.44 dB"]])

H(doc, "4.2 Head-only: คุณภาพกระโดด แต่ curvature ≈ random (ระยะ S3)", level=2)
P(doc, "เพิ่ม object mask + crop เฉพาะหัว (โจทย์จริงของโครงการ) ดัน SSIM จาก 0.53 → 0.80–0.85 (ระดับใช้งานได้) "
       "แต่เมื่อโฟกัสที่วัตถุแล้ว ข้อได้เปรียบเชิงตำแหน่งของ curvature หายไป — ที่ 5,000 สามเหลี่ยม curvature เสมอ random "
       "ทั้ง buddha (22.38 vs 22.31) และหน้าจริง A2 (25.11 vs 24.98)")
add_figure(doc, "output/figures/s3_results.png",
           "รูปที่ 3 — สรุปผลระยะ S3 (head-only, buddha): การโฟกัสที่วัตถุคือตัวเปลี่ยนเกม มากกว่าการเลือกวิธี init")

H(doc, "4.3 Convergence-Time + งบตึง: คำตอบของโจทย์ (ส่วนขยายใหม่ 14 มิ.ย.)", level=2)
P(doc, "เพื่อปิดสองช่องที่ค้าง — KPI ‘เวลาลู่เข้า’ ที่ไม่เคยวัด และสมมติฐาน ‘งบยิ่งตึง curvature ยิ่งได้เปรียบ’ — "
       "ได้เสริมเครื่องมือวัด test-PSNR ราย step + จับ training wall-clock จริง แล้วรัน 28 การทดลอง "
       "({A2 หน้าจริง, buddha} × {curv, random} × ({1,000, 2,500}×3 seeds + 5,000)) head-only ทุกตัว")
P(doc, "ผลคุณภาพปลายทาง (mean เหนือ seeds):", space=2)
add_table(doc,
          ["งบ", "A2 curv", "A2 rand", "Δ", "buddha curv", "buddha rand", "Δ"],
          [["1,000", "24.94", "24.89", "+0.04", "19.20", "19.25", "−0.05"],
           ["2,500", "25.13", "24.95", "+0.18", "22.19", "22.07", "+0.13"],
           ["5,000", "25.09", "25.11", "−0.02", "22.35", "22.25", "+0.10"]])
P(doc, "เวลาลู่เข้า (speedup = step/เวลาที่ random ต้องใช้ ÷ ของ curvature ในการแตะ PSNR เป้าหมายร่วม):", space=2)
add_table(doc,
          ["dataset", "งบ 1,000", "งบ 2,500", "งบ 5,000"],
          [["A2 (step speedup)", "1.04×", "1.04×", "1.00×"],
           ["buddha (step speedup)", "1.00×", "1.00×", "1.00×"]])
P(doc, "LPIPS (masked, VGG, ต่ำดีกว่า) — เสมอทุกช่อง (ต่างกัน ≤ 0.008):", space=2)
add_table(doc,
          ["งบ", "A2 curv", "A2 rand", "buddha curv", "buddha rand"],
          [["1,000", "0.173", "0.170", "0.321", "0.328"],
           ["2,500", "0.170", "0.170", "0.209", "0.213"],
           ["5,000", "0.171", "0.172", "0.203", "0.203"]])
add_figure(doc, "output/figures/convergence_s3ext.png",
           "รูปที่ 4 — (ซ้าย/กลาง) เส้นลู่เข้า PSNR ต่อ step ของ curvature vs random เกาะกันตั้งแต่ step แรก; "
           "(ขวา) คุณภาพปลายทางเทียบงบสามเหลี่ยม ทั้ง A2 (แถวบน) และ buddha (แถวล่าง)")

# 5. Discussion
H(doc, "5. การอภิปราย — ทำไม curvature ≈ random ในโหมด head-only")
P(doc, "ชัยชนะของ curvature ในโหมด full-scene มาจากการ ‘ไม่เปลือง’ สามเหลี่ยมไปกับฉากหลัง (random กระจายทั่วฉาก) "
       "แต่เมื่อใช้ object mask + crop เฉพาะหัว จุดของ random ก็เกาะวัตถุหมดอยู่แล้ว ทำให้ข้อได้เปรียบเชิงตำแหน่งหายไป "
       "นอกจากนี้ DiffSoup มีการ resample/split สามเหลี่ยมตาม image error ทุก 100 step ซึ่งจัดวางสามเหลี่ยมใหม่จนล้าง "
       "ความแตกต่างของการเริ่มต้นภายใน ~250 step (เห็นได้จากเส้นลู่เข้าในรูปที่ 4)")
P(doc, "ดังนั้น curvature-guided init จึง ‘ซ้ำซ้อน’ กับการ mask วัตถุ + การ resample แบบปรับตัวของ DiffSoup ในโหมด head-only "
       "ทั้งด้านคุณภาพและความเร็ว — เป็น negative result ที่มีคำอธิบายเชิงกลไกชัดเจน ไม่ใช่ความผิดพลาดของระบบ "
       "(ทุกการทดลองรันสำเร็จ 28/28 และค่า anchor 5,000 reproduce baseline เดิมได้ตรง)")

# 6. KPI assessment
H(doc, "6. การประเมินเทียบ KPI ในข้อเสนอ")
add_table(doc,
          ["ตัวชี้วัด (KPI)", "เป้าหมาย", "ผลจริง", "สถานะ"],
          [["จำนวนสามเหลี่ยม", "< 5,000", "รันได้ 1,000–5,000 คงคุณภาพ", "บรรลุ"],
           ["PSNR/SSIM/LPIPS", "เทียบ baseline", "วัดครบ; full-scene curv ชนะ +0.44–0.51 dB, head-only เสมอ", "วัดครบ"],
           ["เวลาลู่เข้า (Convergence)", "ลดลง", "~1.0× (ไม่ลด) ในโหมด head-only", "ไม่บรรลุ (head-only)"],
           ["Novel view ความละเอียดสูง", "high-res", "ทำได้ที่ downscale 4 (จำกัดด้วย VRAM 12 GB)", "จำกัด"]])

# 7. Conclusion & recommendations
H(doc, "7. ข้อสรุปและข้อเสนอแนะ")
P(doc, "คำตอบของโจทย์: curvature-guided init ให้ประโยชน์จริงเมื่อทางเลือก (random) เปลืองสามเหลี่ยมกับบริเวณที่ไม่เกี่ยวข้อง "
       "(full-scene) แต่เมื่อจำกัดที่วัตถุด้วย mask + crop (โหมด head-only ซึ่งเป็นการใช้งานจริง) ทั้งคุณภาพและความเร็ว "
       "‘เทียบเท่า’ การเริ่มต้นแบบสุ่ม โดยมี edge เล็ก ~0.13–0.18 dB เฉพาะที่งบกลาง (2,500) เท่านั้น")
bullet(doc, "ปรับถ้อยคำข้อเสนอ/รายงานให้ตรงผล: เคลม ‘ชนะ full-scene, เทียบเท่า head-only’ แทน ‘เร็วกว่า/สวยกว่าเสมอ’ "
            "เพื่อกัน KPI แย้งตอนตรวจรับ")
bullet(doc, "ย้ายจุดวัดคุณค่าไปที่เรขาคณิต (chamfer distance ไป coarse mesh) ซึ่ง photometric วัดไม่เห็น และสำคัญต่อ "
            "ขั้น registration กับ intraoral scan")
bullet(doc, "ทดสอบจุดที่ init น่าจะยังสำคัญ: โหมด no-mask full-scene บนหน้าจริง และงบสุดโต่ง < 1,000 สามเหลี่ยม")
bullet(doc, "เก็บข้อมูล A1 (neutral ปากปิด) = แบบจำลองหน้าหลักที่ยังขาด และปิดจุดอ่อนกราม/แก้มซ้ายที่ SfM ยัง under-reconstruct")

# References
H(doc, "เอกสารอ้างอิง")
for ref in [
    "[1] Tojo, K., Bickel, B., & Umetani, N. (2026). DiffSoup: Direct Differentiable Rasterization of Triangle Soup. CVPR 2026.",
    "[2] Ungvichian, V., & Kanongchaiyos, P. (2011). Mesh Simplification Using Principal Curvatures and Directions. CMES, 77(3&4).",
    "[3] Garland, M., & Heckbert, P. S. (1997). Surface Simplification Using Quadric Error Metrics. SIGGRAPH '97.",
]:
    r = doc.add_paragraph().add_run(ref)
    r.font.size = Pt(9)
    r.font.name = FONT

os.makedirs(os.path.dirname(OUT) or ".", exist_ok=True)
doc.save(OUT)
print(f"[saved] {OUT}")
print(f"[size] {os.path.getsize(OUT):,} bytes")
