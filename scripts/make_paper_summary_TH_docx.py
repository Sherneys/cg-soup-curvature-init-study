# -*- coding: utf-8 -*-
import os
from docx import Document
from docx.shared import Pt, Inches, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml.ns import qn
from docx.oxml import OxmlElement

# Paths are relative to the repository root (run: python scripts/make_paper_summary_TH_docx.py)
_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FIG_DIR = os.path.join(_ROOT, "output", "figures")
OUT = os.path.join(_ROOT, "docs", "paper_summary_TH.docx")
THAI_FONT = "Leelawadee UI"

doc = Document()

# ---- base style ----
def set_font(run, size=None, bold=None, color=None, font=THAI_FONT):
    run.font.name = font
    if size is not None:
        run.font.size = Pt(size)
    if bold is not None:
        run.font.bold = bold
    if color is not None:
        run.font.color.rgb = color
    rpr = run._element.get_or_add_rPr()
    rfonts = rpr.find(qn('w:rFonts'))
    if rfonts is None:
        rfonts = OxmlElement('w:rFonts')
        rpr.append(rfonts)
    rfonts.set(qn('w:ascii'), font)
    rfonts.set(qn('w:hAnsi'), font)
    rfonts.set(qn('w:cs'), font)

# set Normal style font
normal = doc.styles['Normal']
normal.font.name = THAI_FONT
normal.font.size = Pt(13)
rpr = normal.element.get_or_add_rPr()
rfonts = OxmlElement('w:rFonts')
rfonts.set(qn('w:ascii'), THAI_FONT)
rfonts.set(qn('w:hAnsi'), THAI_FONT)
rfonts.set(qn('w:cs'), THAI_FONT)
rpr.append(rfonts)

ACCENT = RGBColor(0x1F, 0x4E, 0x79)

def h(text, level=1):
    p = doc.add_paragraph()
    p.space_after = Pt(4)
    r = p.add_run(text)
    sizes = {0: 20, 1: 16, 2: 14, 3: 13}
    set_font(r, size=sizes.get(level, 13), bold=True, color=ACCENT if level <= 2 else None)
    if level == 0:
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    return p

def para(text, size=13, bold=False, italic=False, space_after=6):
    p = doc.add_paragraph()
    p.paragraph_format.space_after = Pt(space_after)
    r = p.add_run(text)
    set_font(r, size=size, bold=bold)
    r.font.italic = italic
    return p

def bullet(text, size=12.5):
    p = doc.add_paragraph(style='List Bullet')
    r = p.add_run(text)
    set_font(r, size=size)
    return p

def rich_para(parts, space_after=6):
    """parts: list of (text, bold)"""
    p = doc.add_paragraph()
    p.paragraph_format.space_after = Pt(space_after)
    for text, bold in parts:
        r = p.add_run(text)
        set_font(r, size=13, bold=bold)
    return p

def add_figure(path, caption, width=6.0):
    if not os.path.exists(path):
        para(f"[ไม่พบรูป: {path}]", italic=True)
        return
    doc.add_picture(path, width=Inches(width))
    last = doc.paragraphs[-1]
    last.alignment = WD_ALIGN_PARAGRAPH.CENTER
    cp = doc.add_paragraph()
    cp.alignment = WD_ALIGN_PARAGRAPH.CENTER
    cp.paragraph_format.space_after = Pt(10)
    r = cp.add_run(caption)
    set_font(r, size=11)
    r.font.italic = True

def add_table(headers, rows):
    t = doc.add_table(rows=1, cols=len(headers))
    t.style = 'Light Grid Accent 1'
    for i, htext in enumerate(headers):
        c = t.rows[0].cells[i]
        c.paragraphs[0].text = ''
        r = c.paragraphs[0].add_run(htext)
        set_font(r, size=11.5, bold=True)
    for row in rows:
        cells = t.add_row().cells
        for i, val in enumerate(row):
            cells[i].paragraphs[0].text = ''
            r = cells[i].paragraphs[0].add_run(str(val))
            set_font(r, size=11.5)
    doc.add_paragraph().paragraph_format.space_after = Pt(6)
    return t

# ====================== CONTENT ======================
h("สรุปงานวิจัย (ฉบับอธิบายอาจารย์)", 0)
h("Curvature-Guided Initialization มีผลจริงหรือไม่ ใน Differentiable Triangle-Soup Reconstruction?", 2)
para("เอกสารสรุปจากการทดลอง A1–A4 + B1 | รันแบบควบคุม seed ทำซ้ำได้ บน RTX 4070 Ti เดียว | รูปและตารางทั้งหมดอยู่ใน output/figures/", size=11, italic=True, space_after=12)

# Research question box
h("คำถามวิจัยหลักและคำตอบ", 1)
rich_para([("คำถาม: ", True), ("“Curvature-Guided Initialization มีผลจริงไหม ใน Differentiable Triangle-Soup Reconstruction?”", False)])
rich_para([("คำตอบ: ", True), ("ไม่มีผลจริง (negative result) — และจุดขายของงานคือ เป็นผลลบที่มีหลักฐานแน่น และอธิบายได้ว่าทำไมถึงไม่มีผล", False)])

# ===== Method =====
h("ส่วนที่ 3: Method (วิธีการ)", 1)

h("3.1 พื้นฐาน DiffSoup และการ init สองแบบที่เปรียบเทียบ", 2)
para("เราต่อยอดจาก DiffSoup [Tojo et al. 2026] ซึ่งคือการ optimize กลุ่มสามเหลี่ยมอิสระ (เรียกว่า “soup”) ด้วย differentiable rasterization เทียบกับภาพหลายมุมมอง")
bullet("เทรน 10,000 steps, batch size 4")
bullet("มี multi-resolution feature lift ที่ step 5,000")
bullet("มี resampling ทุกๆ 100 steps (แตกสามเหลี่ยมในจุด error สูง / ลบสามเหลี่ยมที่ไม่มีประโยชน์ ให้คงจำนวนตาม budget)")
rich_para([("สิ่งสำคัญ: ", True), ("เราตรึง pipeline / loss / hyperparameter ทุกอย่างให้เหมือนกันหมด เปลี่ยนแค่วิธี init เท่านั้น เพื่อให้การเปรียบเทียบแฟร์", False)])
para("สองแบบที่เทียบ:", bold=True, space_after=2)
bullet("Random init (baseline) — Farthest-point + random subsample จาก point cloud (SfM/surface) ใช้ scale สามเหลี่ยมเดียวทั้งก้อน = แบบดั้งเดิมของ DiffSoup")
bullet("Curvature-guided init (CG-Soup ของเรา) — สุ่ม seed บนผิวอ้างอิง ด้วยความน่าจะเป็น ρ(v) = α·Ĉ(v) + (1−α)·Q̂(v); โดย Ĉ = curvedness ที่ normalize = √((κ₁²+κ₂²)/2), Q̂ = ความสำคัญแบบ Quadric-Error-Metric, α = 0.5 เป็นค่าตั้งต้น; แต่ละ seed ได้ local scale แปรตามระยะ k-NN → จุดที่ seed หนาแน่น (curvature สูง) เริ่มด้วยสามเหลี่ยมเล็กลงตามสัดส่วน")
rich_para([("เจตนา: ", True), ("ให้ขอบ/สัน/รอยพับ (creases, rims, ridges) ได้ tessellation ละเอียดกว่าพื้นที่เรียบ", False)])

h("3.2 Dataset และ budget", 2)
para("ทดสอบบน 5 ฉาก แบ่ง 2 กลุ่ม:")
bullet("ฉากจริง (reference = screened-Poisson reconstruction): หน้าคน (A2) และพระพุทธรูป (Buddha)")
bullet("ฉากสังเคราะห์ (reference = ground-truth mesh เชิงวิเคราะห์จริง): sphere (curvature คงที่ = control), torus (curvature เรียบแต่เปลี่ยนตามตำแหน่ง), fandisk (ชิ้นส่วน CAD มีทั้งผิวเรียบและสันคม)")
para("Budget สามเหลี่ยม: {100, 250, 500, 1000} (+ {5000} ในฉากจริง) ทำซ้ำ 3 seeds (fandisk เจาะลึก 6 seeds) ฉากสังเคราะห์ render จาก 48 มุม ที่ 200×200 พื้นหลังดำ เก็บใน COLMAP format → ใช้โค้ดเทรน/eval ตัวเดียวกันเป๊ะ")

h("3.3 Synthetic ground-truth protocol — หักล้าง “Poisson-noise confound” (ไม้เด็ด)", 2)
rich_para([("ปัญหา: ", True), ("ถ้าวัดความได้เปรียบเทียบกับ reference ที่ “สร้างขึ้น” (reconstructed) มันมี confound — optimizer อาจแค่ไป fit noise ของ reconstruction ที่บังเอิญสัมพันธ์กับ init ไม่ใช่ได้เปรียบจริง", False)])
rich_para([("วิธีแก้: ", True), ("เรา render mesh เชิงวิเคราะห์เป็นภาพ ผ่าน camera path เดียวกัน (MVP = P·V(T_cw)) ที่ใช้เทรน → soup อยู่ใน world frame เดียวกับ ground-truth → คำนวณ Chamfer/Hausdorff ได้ตรงๆ โดยไม่ต้องทำ ICP alignment", False)])
rich_para([("ตรวจสอบ protocol: ", True), ("บน sphere soup ที่เทรนได้ PSNR 32.3 dB และ Chamfer 0.59% เทียบผิวจริง → protocol ใช้ได้", False)])

h("3.4 Metrics", 2)
bullet("Geometric fidelity (ทุกระยะเป็น % ของเส้นทแยงมุม bounding-box ของ GT, ยิ่งต่ำยิ่งดี): Chamfer, Hausdorff-95, surface-normal error (องศา), curvature-preservation error")
bullet("Coverage (§4.5): สัดส่วน sample บนผิว GT ที่อยู่ภายใน τ% ของจุด soup แยกตาม curvature zone")
bullet("Distribution (§4.4): การกระจายสามเหลี่ยมเทียบ curvature ของ GT สรุปด้วย KL(curv‖rand), 1-D Earth-Mover's Distance, สัดส่วน mass/count ใน zone curvature สูงสุด 33%")

h("3.5 Density ablation", 2)
para("แทน ρ ด้วย 8 ทางเลือก: random, uniform (สุ่มตาม area ไม่ใช้ curvature), QEM-only (α=0), curvature-only (α=1), α∈{0.3,0.5,0.7}, mean-curvature |H|, Gaussian-curvature |K| → เทรนใหม่บน fandisk ที่ budget {250,500} × 3 seeds เทียบ GT")

h("3.6 ระเบียบวิธีสถิติ (จุดที่อาจารย์น่าจะถาม)", 2)
bullet("curvature กับ random ใช้ seed เดียวกัน → ทุกการเปรียบเทียบเป็น paired; รายงาน mean ± SD, paired t-test, Cohen's d ต่อ cell")
bullet("ปัญหา: Wilcoxon บน n=3 pairs มี p ต่ำสุดได้แค่ 0.25 → ไปไม่ถึงนัยสำคัญ → จึง pool ความต่างแบบ paired ข้าม budget/seed (และข้าม shape ในงานสังเคราะห์) ให้ test มี power พอ")
bullet("ข้อจำกัด n=3 ต่อ cell นี้เองคือ finding หนึ่ง: มันคือเหตุผลว่าทำไมต้องใช้ multi-seed protocol ก่อนจะเคลมอะไรได้")

# ===== Results =====
h("ส่วนที่ 4: Results (ผลลัพธ์)", 1)

h("4.1 เทียบ reference ที่ reconstruct มา → curvature “ดูเหมือนจะ” ช่วยที่ budget กลาง", 2)
para("บนฉากจริงเทียบ Poisson reference (Table B1) pool ความต่างที่ budget ≥ 250:")
add_table(["metric", "scope", "n", "% curv-better", "Wilcoxon p"], [
    ["Chamfer", "budget ≥ 250", "18", "72 %", "0.018 (มีนัยสำคัญ)"],
    ["Hausdorff-95", "budget ≥ 250", "18", "78 %", "0.016 (มีนัยสำคัญ)"],
    ["Normal err", "budget ≥ 250", "18", "67 %", "0.304 (ไม่มีผล)"],
    ["Curv-pres err", "budget ≥ 250", "18", "50 %", "0.671 (ไม่มีผล)"],
])
para("2 metric ที่งานจริงสนใจ (normal error, curvature-preservation) ไม่มีผล; ที่ budget 100 curvature แย่กว่า → ถ้าดูเฉพาะตรงนี้จะตรงกับที่เคยรายงานว่า “ได้เปรียบ Chamfer เล็กน้อยที่ budget กลาง”")

h("4.2 เทียบ ground truth จริง → ความได้เปรียบหายหมด (ผลหลัก)", 2)
para("รัน pipeline ตัวเดียวกันเป๊ะ เทียบผิวจริง (Fig. A1, Table A1):")
add_table(["metric", "scope", "n", "% curv-better", "Wilcoxon p"], [
    ["Chamfer", "discrim, budget ≥ 250", "27", "52 %", "0.99"],
    ["Hausdorff-95", "discrim, budget ≥ 250", "27", "48 %", "0.73"],
    ["Normal err", "discrim", "36", "56 %", "0.27"],
])
bullet("Pool ทุก budget สังเคราะห์: 46% / p = 0.44")
bullet("sphere control เป็นไปตามทฤษฎีเป๊ะ — curvature คงที่ → curvature-guided แยกไม่ออกจาก uniform เสมอกันทุก budget (ต่าง ≤ 2.5%) ยกเว้น budget 100 ที่ scale heuristic ทำให้ curvature แย่กว่านิดหน่อย")
rich_para([("บทสรุป: ", True), ("ความได้เปรียบ Chamfer ที่ budget กลางใน §4.1 ไม่รอดเมื่อเทียบ reference ที่ไม่มี noise → มันคือ artifact ของการไป fit Poisson-reconstruction noise ไม่ใช่ประโยชน์เชิงเรขาคณิตจริง", False)])
para("fandisk เจาะลึก 6 seeds (shape ที่เอื้อ curvature ที่สุด) ยืนยัน null ทุก budget เช่น budget 500: Δ = +1.9%, Cohen d = 0.72, p = 0.22; pool 50% curv-better, p = 0.86. สำคัญ: slice 3-seed ของข้อมูลเดียวกันเคยโชว์ cell “มีนัยสำคัญ” ปลอม (budget 500, p = 0.037) แต่พอ n=6 มันหายไป → ตอกย้ำ §3.6")
add_figure(os.path.join(FIG_DIR, "synth_a1_chamfer.png"), "Fig. A1 — Chamfer เทียบ GT, curv vs rand, 3 shapes × budgets (ความได้เปรียบหายเมื่อเทียบผิวจริง)")

h("4.3 การออกแบบ density ไม่ใช่คำอธิบาย — ทุก variant เสมอกัน", 2)
para("Fig. A2 ablate density function บน fandisk เทียบ GT:")
bullet("ไม่มี variant ไหนดีกว่า variant อื่นอย่างมีนัยสำคัญ (paired t-test ทุกคู่ p > 0.05)")
bullet("คู่ที่ใกล้สุด α=0.5 vs QEM-only ที่ budget 500 คือ p=0.063; curvature ล้วน (α=1) นำ default นิดเดียวแต่ไม่มีนัยสำคัญ")
rich_para([("2 ผลที่ตามมา: ", True), ("(1) α=0.5 และ blend C+Q ไม่ใช่ค่า optimal เชิงประจักษ์ แค่ไม่ทำให้แย่; (2) เพราะ uniform seeding ก็เสมอทุกอย่าง → การถ่วงน้ำหนัก curvature ไม่ให้ค่าเชิงเรขาคณิตที่วัดได้เลย", False)])
add_figure(os.path.join(FIG_DIR, "a2_ablation.png"), "Fig. A2 — density-variant ablation (ทุกเส้นทับกัน)")

h("4.4 กลไก: scale-cancellation แล้วตามด้วย resampling", 2)
para("ทำไมถึงไม่มีผล? เราติดตามการกระจายสามเหลี่ยมตลอดการเทรน พบ 2 กลไกซ้อนกัน:", bold=True, space_after=2)
bullet("Scale-cancellation ตอน init: curvature seeding วางจำนวนสามเหลี่ยมใน zone curvature สูงได้มากจริง (45.6% vs 34% ของ random) แต่เพราะสามเหลี่ยมถูกทำให้เล็กลง → สัดส่วนโดย area/mass (สิ่งที่ coverage และ Chamfer ตอบสนอง) เหลือแค่ 36% vs 34% → กระจุกตัวถูกหักล้างเกือบหมดตั้งแต่ก่อน optimize (KL=0.002 ที่ step 0, EMD≈0)")
bullet("Resampling equalization: ส่วนที่เหลือถูกลบโดย resampling รอบแรกๆ → เส้น curvature ลู่เข้าหา random ที่ step ≈ 100 (ก่อนถึง step 250) KL/EMD เล็กตลอด (KL ≤ 0.06)")
para("→ สัญญาณจาก init อ่อนตั้งแต่ต้นและอายุสั้น — soup ถูกควบคุมโดย resampling ที่ขับด้วย image-error ไม่ใช่จุดที่มันเริ่ม")
add_figure(os.path.join(FIG_DIR, "a3_fandisk.png"), "Fig. A3 — KL/EMD และ %สามเหลี่ยมใน curv-zone ตลอด steps (curvature ลู่เข้า random ที่ ~step 100)")

h("4.5 พฤติกรรมที่ budget ต่ำคือ coverage-limited ไม่ใช่ “curvature collapse”", 2)
para("ที่ budget 100 (Fig. A4) ผิว GT ส่วนใหญ่ไม่ถูก cover เลยทั้งสอง init: sphere 58%(curv)/56%(rand), torus 26%/33%, fandisk 8.5%/9.0% ไม่ถูก cover")
bullet("เครื่องหมายของ curvature effect ที่ budget 100 ตามความต่าง coverage เป๊ะ (curvature แพ้บน sphere, ชนะบน torus, เสมอบน fandisk) → coverage ไม่ใช่ curvature fidelity คือตัวแปรที่ทำงานจริง")
bullet("สำคัญ: การขาด coverage ไม่เลือก zone — บน sphere zone curvature สูง cover ได้ 39.8% เท่ากับ zone เรียบ 40.0% → ภาพ “curvature กระจุกบนสันแล้วทิ้งพื้นเรียบ” ไม่จริง; เป็น starvation ทั่วไปที่กระทบทั้งสอง init เท่ากัน")
add_figure(os.path.join(FIG_DIR, "a4_uncovered.png"), "Fig. A4 — GT coverage ที่ budget 100 (under-coverage ไม่เลือก zone)")

# ===== Discussion =====
h("ส่วนที่ 5: Discussion", 1)

h("5.1 ภาพลวงตาของประโยชน์", 2)
para("Finding หลักเป็นผลลบที่ให้บทเรียน: curvature-guided init ที่ฟังดูมีเหตุผล และลด Chamfer ได้จริงเมื่อเทียบ reconstructed reference กลับไม่ให้ประโยชน์เชิงเรขาคณิตที่มีนัยสำคัญเมื่อเทียบ ground truth ประโยชน์ที่เห็นมาจาก 2 confound:")
bullet("ตัว reference เอง: เทียบ Poisson surface optimizer ได้ Chamfer จากการ fit noise; เทียบผิวจริง reward นั้นหาย (§4.2)")
bullet("กลไก: adaptive resampling เป็น attractor แรงที่ลบความต่าง init ใน ~100 steps และ per-seed scale adaptation หักล้างการกระจุกตัวตั้งแต่ก่อนเทรน (§4.4)")
para("Ablation (§4.3) ปิดทางหนีสุดท้าย — ไม่มี density variant ไหนเปลี่ยนข้อสรุป")

h("5.2 ห่วงโซ่เชิงสาเหตุของ null ปลายน้ำ", 2)
rich_para([("ห่วงโซ่: ", True), ("init → (เล็ก ชั่วคราว) Chamfer effect → ไม่มี normal-error effect → ไม่มี ICP-registration effect", False)])
para("Chamfer ตอบสนอง (อ่อน เฉพาะกับ reference ที่มี noise) ต่อ positional coverage ที่ seed ขยับได้นิดหน่อย; แต่ point-to-plane registration ขึ้นกับความแม่นของ surface-normal ซึ่ง init ไม่แตะเลย")
rich_para([("คำแนะนำ: ", True), ("ถ้าอยากปรับปรุง registration ควรไปทาง normal-aware initialization หรือ normal-consistency loss ไม่ใช่ curvature-guided seeding", False)])

h("5.3 บทเรียนเชิงระเบียบวิธี (กว้างกว่างานนี้)", 2)
bullet("การเลือก reference สร้างนัยสำคัญปลอมได้ — “การปรับปรุง” เชิงเรขาคณิตที่วัดเทียบ reconstruction อย่างเดียว ควรสงสัยไว้ก่อนจนกว่าจะ reproduce ได้กับ synthetic GT; protocol render-ผ่าน-กล้องเทรน (§3.3) ถูกและแม่น")
bullet("3 seeds รองรับการเคลม Wilcoxon ไม่ได้ (min p = 0.25); cell p=0.037 ปลอมที่ n=3 กลายเป็น p=0.86 ที่ n=6 → ควรใช้ SD ต่อตาราง, pooled non-parametric test, และ ≥ 5–6 seeds เป็นมาตรฐาน")

h("5.4 ข้อจำกัด", 2)
bullet("งานสังเคราะห์ใช้ 3 shape, Lambertian shading, mask สะอาด; การ capture จริง (intraoral/หน้าคน) มี texture, specularity, calibration error ที่ไม่ได้ model — curvature prior อาจช่วยได้มากกว่าในที่ที่ reconstruction ถูกบีบจริง")
bullet("เราตรึง resampling schedule ของ DiffSoup; pipeline ที่ไม่มี resampling แรงๆ อาจรักษาความต่าง init ได้นานกว่า")
bullet("วัดเรขาคณิตและ registration ไม่ใช่ทุก downstream task")
para("→ caveat เหล่านี้จำกัดขอบเขต แต่ไม่ล้มข้อสรุป")

h("5.5 คำแนะนำเชิงปฏิบัติ", 2)
bullet("ต้องการ Chamfer/Hausdorff ที่ budget ≥ 250: curvature init ไม่คุ้มค่า reference-mesh + pre-processing; เทียบ GT มันเสมอ random, gain ~10% เดิม replicate ไม่ได้")
bullet("ต้องการ ICP/registration: curvature init ไม่ช่วย (normal-error null) → ใช้ normal-aware แทน")
bullet("budget ต่ำมาก (<250): coverage ครอบงำ, init ไหนก็ไม่น่าเชื่อถือ, curvature อาจแย่กว่า (sphere) → ใช้ random/uniform")
bullet("การรายงาน: ใส่ SD + pooled significance test เสมอ และ validate ทุกเคลมเชิงเรขาคณิตกับ synthetic GT")

# ===== Q&A =====
h("ประเด็นที่อาจารย์น่าจะถาม (เตรียมตอบ)", 1)
bullet("“งานนี้เป็น negative result แล้วตีพิมพ์ได้ไหม?” → ได้ เพราะ (ก) หักล้าง intuition ที่ดูสมเหตุสมผล (ข) มี causal mechanism ชัด (scale-cancellation + resampling) (ค) มี methodological contribution (Poisson-noise confound + synthetic GT protocol + seed-count caveat)")
bullet("“แน่ใจได้ไงว่าไม่ใช่ bug?” → sphere control ทำตามทฤษฎีเป๊ะ + ablation 8 variants เสมอกันหมด + ตรวจ protocol ด้วย 32.3dB/0.59% Chamfer")
bullet("“ทำไม §4.1 มีนัยสำคัญแต่ §4.2 ไม่มี?” → §4.1 fit noise ของ Poisson reference; พอเทียบ GT จริง noise นั้นไม่มี reward ก็หาย")

doc.save(OUT)
print("SAVED:", OUT)
