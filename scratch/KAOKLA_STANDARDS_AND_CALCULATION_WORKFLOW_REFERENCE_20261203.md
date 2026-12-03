# Kaokla Home — Public Standards, Formulas & Calculation Workflow Reference

- **Source**: `https://www.kaoklahome.com` (public pages only: `/connect`, `/guides`, `/guides/*`, `/demo/truss/`, `/demo/peb/`, `/demo/cellular/`, `/demo/simple/`, `/demo/foundation/`, `/demo/scaffolding/`)
- **Captured Date**: 2026-12-03
- **Purpose**: Single clean reference document summarizing the public engineering standards, calculation workflows, equations, safety/resistance factors, and MCP tool catalog exposed on Kaokla Home's public pages (for engineering comparison & study — no auth bypass, no proprietary code copying).

---

## 0. ขอบเขตข้อมูลที่เข้าถึงได้แบบสาธารณะ (Public Scope)

- **`/guides` (9 หน้าย่อย)**: `/guides/aisc-360`, `/guides/eurocode-3`, `/guides/aci-318`, `/guides/as-4100`, `/guides/csa-s16`, `/guides/is-800`, `/guides/nbr-8800`, `/guides/tcvn-5575`, `/guides/sp-16` — อธิบายภาพรวมวิธีออกแบบและรายการตรวจหลัก (ไม่ได้ลงสมการละเอียดในหน้า `/guides`)
- **`/connect` (26 Calculation MCP Tools)**: ระบุชื่อ Tool ID, ประเภท (`read-only`), และมาตรฐานอ้างอิง พร้อมกฎสำคัญว่า `pass: null` หมายถึง **ยังไม่สรุปผล (not concluded)** ไม่ใช่ผ่าน (ไม่ได้เปิด JSON schema เต็มในหน้าสาธารณะ)
- **Public No-Signup Demos (6 หน้า)**:
  - คำนวณสดในเบราว์เซอร์และแสดงสูตร/ค่ากลางครบ: `/demo/truss/`, `/demo/peb/`, `/demo/cellular/`, `/demo/simple/`, `/demo/scaffolding/`
  - แสดงเฉพาะพารามิเตอร์ขาเข้า, สูตร $d$ อัตโนมัติ, รายชื่อมาตรฐาน และ FAQ (กดปุ่มคำนวณยิง `POST /api/foundation` ติด HTTP `403` ต้องล็อกอิน): `/demo/foundation/`

---

## 1. งานโครงสร้างเหล็กพับขึ้นรูปเย็น (Cold-Formed C/Z Purlins)

### A. ใน PEB & Cellular Beam Demo (`/demo/peb/` แท็บ `06 แปหลังคา` และ `/demo/cellular/`)
- **มาตรฐานที่ใช้**:
  - **AISI S100-16 (S3-22) Direct Strength Method (DSM)**
  - **AISI S100 I6.2.1** ($R$-factor สำหรับแรงลมดูด / Uplift)
  - เช็กคู่กับ **AISC 360 F2** (biaxial LTB แบบเดิม) แล้วใช้หลัก **fail-closed (worst-of)**: ค่าควบคุมคือค่าที่วิกฤตสุดจาก DSM / Biaxial / AISI $R$-factor
- **ลำดับการคำนวณ (Input → Output)**:
  1. **Inputs**: หน้าตัด (เช่น `C100x50x20x2.3` ใน PEB, `Z200x75x20x2.3` ใน Cellular), ช่วงพาด $L$ (= frame bay เช่น $6\text{ m}$), ระยะแป $s$ (เช่น $1.5\text{ m}$), ความชัน $\theta$, ระยะเหล็กยึดแป sag-rod ($L_b$), กำลังคราก $F_y = 450\text{ MPa}$, โมเดลคานต่อเนื่องสูงสุด 5 ช่วงเท่ากันพร้อม pattern live load สลับช่วง (ใน Cellular ใช้ $wL^2/10$), และแรงลมดูดจาก **มยผ.1311-50 C&C** (ตัวอย่าง $107.81\text{ kgf/m}^2 = 1.057\text{ kPa}$)
  2. **พารามิเตอร์หน้าตัดและโหมดการโก่งเดาะ (DSM)**:
     - โมเมนต์ครากหน้าตัดเต็ม: $M_y = S_f F_y$ (ตัวอย่าง $S_f = 16.79\text{ cm}^3 \Rightarrow M_y = 771\text{ kgf}\cdot\text{m}$)
     - **Local Buckling (App. 2 §2.3.2.2 → F3.2)**: ค่า $k$ แผ่นย่อย `web k = 24`, `flange k = 4`, `lip k = 0.43` $\rightarrow$ หา $F_{cr\ell}$ $\rightarrow$ คำนวณกำลังดัด $M_{n\ell o}$ ตาม **F3.2**
     - **Distortional Buckling (App. 2 §2.3.3.2 rational → F4)**: ใช้ $k_\phi = 0, \beta = 1$ $\rightarrow$ หา $F_{crd}, L_{crd}$ $\rightarrow$ คำนวณกำลังดัด $M_{nd}$ ตาม **F4**
     - **Global / LTB (F2.1)**:
       - กรณีแรงโน้มถ่วง (Gravity): ถือว่าปีกบนยึดกับแผ่นหลังคา (through-fastened) จึงเช็ก `F3.2 + F4`
       - กรณีโมเมนต์ลบที่จุดรองรับหรือแรงลมดูด (Uplift): ปีกล่างเป็นปีกอัด ใช้ $L_b$ = ระยะจุดรองรับถึงจุดเปลี่ยนโค้ง (inflection point เช่น $0.28L$, ค่า $C_b = 1.76\text{–}2.35$) หรือระยะ sag-rod ($C_b = 1.0$)
     - **แรงเฉือน (Shear — G2.1 S3-22)**: $k_v = 5.34$, $\lambda_v$ $\rightarrow V_n$
     - **Interaction ดัด + เฉือนที่จุดรองรับ (H2-1)**:
       $$\sqrt{\left(\frac{M}{M_{alo}}\right)^2 + \left(\frac{V}{V_a}\right)^2} \le 1.0$$
     - **AISI I6.2.1 $R$-factor (แรงลมดูด)**: ใช้ $R = 0.60$ เมื่อเข้าเงื่อนไข (c)–(o) พร้อมระบบแจ้งเตือนเมื่อเกินขอบเขต เช่น $d/t, d/b, b, w/t$ และเตือนเมื่อ $F_y > 400\text{ MPa}$ ที่ $F_u/F_y < 1.08$ ตาม AISI A3.1.3/A3.2
  3. **Load Combinations & การแอ่นตัว (SLS)**:
     - Gravity: `1.4D + 1.7L`, `1.05D + 1.275L + 1.6W↓`
     - Uplift: `1.05D + 1.275L + 1.6W`, `0.9D + 1.6W`
     - Deflection (SLS `D + L`): ทิศตั้งฉากผืนหลังคา เทียบ $\le L/180$

### B. ใน Roof Truss Demo (`/demo/truss/` แท็บ `⌶ แป`)
- **Inputs**: หน้าตัดตัว C/Lip (`C60..C250`, `WMI C7510..C10012`), ระยะแป $s$, ช่วง $L_x$, ความชัน $\theta$, จำนวน sag-rod (`0, 1, 2` $\rightarrow L_y = L_x / (\text{sag} + 1)$), ความต่อเนื่องคาน (`Simple 0.125 wL²`, 2, 3, 4+ ช่วง), เกณฑ์แอ่นตัว (`L/180`, `L/240`, `L/360`), ตัวเลือกยึดปีกบนด้วยแผ่นหลังคา ($L_b \approx 0$ หรือเช็ก AISC F2 LTB ด้วย $L_b = L_y, C_b = 1.0$)
- **รายการตรวจ**:
  - Gravity + C&C Uplift แยกโซน (Interior / Edge / Corner — รายงานโซนวิกฤตสุด)
  - LTB (AISC F2): $L_p = 1.76 r_y \sqrt{E/F_y}$
  - ดัดสองแกน (Biaxial bending):
    $$f_{bx} = \frac{M_x}{S_x}, \quad f_{by} = \frac{M_y}{S_y}, \quad \frac{f_{bx}}{F_{bx}} + \frac{f_{by}}{F_{by}} \le 1.0$$
    (ASD braced: $F_{bx} = F_{by} = 0.60 F_y = 1470\text{ ksc}$ สำหรับ SS400)
  - การแอ่นตัวสองแกน (ตัวอย่าง 3 ช่วงต่อเนื่อง):
    $$\delta_x = \frac{0.01302\,W_x L_x^4}{E I_x}, \quad \delta_y = \frac{5\,W_y L_y^4}{384\,E I_y}, \quad \delta = \sqrt{\delta_x^2 + \delta_y^2} \le \frac{L_x}{180}$$

### C. ใน Simple Structure Demo (`/demo/simple/` แท็บ `แป`)
- หมายเหตุชัดบนหน้าเว็บว่าใน Simple Demo ยังไม่ได้เช็ก Local/Distortional/LTB ตาม AISI S100 (เป็นค่าเบื้องต้น)
- **สมการ**:
  1. $w_{\text{total}} = (DL + LL)\cdot s + w_{\text{self}}$, แตกแรง $w_\perp = w\cos\theta$, $w_\parallel = w\sin\theta$, โมเมนต์ $M_x = w_\perp L^2/8$, $M_y = w_\parallel L^2/8$
  2. **ASD**: $F_b = 0.60 F_y$, $f_{bx}/F_b + f_{by}/F_b \le 1.0$
  3. **LRFD (กฎกระทรวง 2566 / วสท.)**: ตัวคูณ $1.4\,\text{DL} + 1.7\,\text{LL}$, $\phi M_{nx} = 0.90 F_y S_x$, $\phi M_{ny} = 0.90 F_y S_y$, $M_{ux}/\phi M_{nx} + M_{uy}/\phi M_{ny} \le 1.0$
  4. **EC3 (EN 1990 6.10 & EN 1993-1-1 §6.2.5)**: ตัวคูณ $1.35\,G + 1.5\,Q$, $M_{c,Rd} = S F_y / \gamma_{M0}$ ($\gamma_{M0} = 1.0$), $M_{y,Ed}/M_{cy,Rd} + M_{z,Ed}/M_{cz,Rd} \le 1.0$
  5. **Deflection**: $\delta_x = \frac{5 w_\perp L^4}{384 E I_x}$, $\delta_y = \frac{5 w_\parallel L^4}{384 E I_y}$, $\delta = \sqrt{\delta_x^2 + \delta_y^2} \le L/180$ หรือ $L/240$

### D. MCP Tools เฉพาะทางแปเหล็กพับขึ้นรูปเย็นใน `/connect`
- `cz_purlin_dsm` — AISI S100-16 Direct Strength Method (DSM)
- `purlin_ec3` — EN 1993-1-3 Cold-formed purlin
- `purlin_free_flange_101` — EN 1993-1-3 §10.1 Free Flange (เช็กปีกอิสระเวลารับแรงลมดูด)
- `ewm_lipped_channel` — EN 1993-1-3 §5.5 Effective Width Method (EWM หน้าตัดประสิทธิผลของตัว C มีริม)

---

## 2. งานโกดัง PEB, คานเจาะรูกลม (Cellular Beam) และจุดต่อเหล็ก

### A. PEB Portal Frame (`/demo/peb/`)
- **มาตรฐาน**: **AISC 360-22 (LRFD/ASD)** หรือ **EN 1993-1-1 (Eurocode 3)**; ลม **มยผ.1311-50 (แบบย่อ)**; แผ่นดินไหว **มยผ.1301/1302-61**
- **Workflow 6 แท็บ**: `01 ข้อมูล` (ช่วง $S$, ความสูงซ้าย/ขวา, ความชัน %, bay, จำนวนเฟรม, เสาต้นกลาง pinned/rigid, หน้าตัด Built-up I เรียว tapered, $F_y = 345\text{ MPa}$, ระยะค้ำ $L_b$) $\rightarrow$ `02 รูปทรง` $\rightarrow$ `03 น้ำหนัก` (แปลงเป็น UDL รายชิ้นส่วน `D, L, W, Wu, Wu(R)`) $\rightarrow$ `04 วิเคราะห์` (2D Frame Analysis หา $|u_x|, |u_y|, |N|, |V|, |M|$ และปฏิกิริยาฐานทุก combo เช่น `1.4D+1.7Lr`, `0.9D+1.6Wu`, `0.9D+1.6Wu(R)`) $\rightarrow$ `05 ออกแบบเฟรม` $\rightarrow$ `06 แปหลังคา`
- **สูตรตรวจชิ้นส่วนเฟรม (AISC 360-22 LRFD)**:
  - **จำแนกหน้าตัด**: เช็ก $h/t_w$ เทียบ $\lambda_p = 90.5$, $\lambda_r = 137.2$ (compact / non-compact / slender)
  - **แรงดึง (§D2)**: $P_n = F_y A_g$, $\phi_t = 0.90$
  - **แรงอัด (§E3)**: Flexural buckling
  - **แรงดัด + LTB (§F2 / §F4)**:
    - $M_p = F_y Z_x$, $L_p = 1.76 r_y \sqrt{E/F_y}$, $L_r$ ตาม AISC Eq. F2-6
    - $L_b \le L_p \Rightarrow M_n = M_p$
    - $L_p < L_b \le L_r$ (Inelastic LTB): $M_n = C_b \left[ M_p - (M_p - 0.7 F_y S_x)\frac{L_b - L_p}{L_r - L_p} \right] \le M_p$
    - $L_b > L_r$ (Elastic LTB): $M_n \approx F_{cr} S_x \le M_p$, $\phi_b = 0.90$
  - **แรงเฉือน (§G2)**: $A_w = h t_w$, $k_v = 5.34$, หา $C_v$ จาก $h/t_w$, $V_n = 0.6 F_y A_w C_v$, $\phi_v = 0.90$
  - **แรงร่วมอัด/ดึง + ดัด (§H1)**:
    - ถ้า $P_r / \phi P_n < 0.2$ ใช้ **H1-1b**: $\frac{P_r}{2\phi P_n} + \frac{M_r}{\phi M_n} \le 1.0$
    - มิฉะนั้นใช้ **H1-1a**: $\frac{P_r}{\phi P_n} + \frac{8}{9}\frac{M_r}{\phi M_n} \le 1.0$
  - **การค้ำยันปีก (Flange Bracing — AISC 360-22 App. 6.3 Nodal/Point)**:
    - $h_o = d - t_f$, $C_d = 2$, $\phi = 0.75$
    - ต้องมีกำลังค้ำยัน + จุดต่อ $\ge P_{br}$ ($\approx 2\%$ ของแรงในปีกอัด $M_r / h_o$) และสติฟเนส $\ge \beta_{br}$

### B. คานเจาะรูกลม (Cellular Beam — `/demo/cellular/`)
- **มาตรฐาน**: **AISC 360-22 + AISC Design Guide 31 (DG31)** (`LRFD` $\phi = 0.90$ / `ASD`) หรือ **EN 1993-1-1 / EN 1993-1-13 (SCI P355)**
- **คุณสมบัติหน้าตัดที่คำนวณก่อนตรวจ**: ความลึก Tee ($d_t$), ความลึกเอว Tee ($d_s$), ระยะแขนโมเมนต์ระหว่าง Tee ($d_{\text{eff}}$), ความกว้างคอเอวระหว่างรู web-post throat ($S - d_o$), พื้นที่ Tee ($A_{\text{tee}}$), $Z_{\text{plastic,tee}}$, และ $I_{\text{gross}}, I_{\text{net}}, I_{\text{eff}}$
- **รายการตรวจหลัก 7 ขั้น (Design Results Table)**:
  1. **Global Bending**: ตรวจ LTB / FLB บนหน้าตัดสุทธิ (`inelastic_LTB`)
  2. **Net Vertical Shear (AISC G2)**: คิดพื้นที่เฉือนที่รู = 2 เอวของ Tee ($C_v = 1.00$)
  3. **Vierendeel Bending (แรงแกน + ดัดเฉพาะที่รอบรูกลม)**:
     $$M_v = \left(\frac{V}{2}\right)\cdot\frac{d_o}{4} \quad (\text{DG31 Eq. 3-2})$$
     นำ $P_{\text{tee}}$ และ $M_v$ เช็ก interaction ตาม **AISC H1-1b** ที่ตำแหน่งรูวิกฤต (เช่น $x = 0.30\text{ m}$)
  4. **Web-Post Horizontal Shear**:
     $$V_h = \frac{V_{\max}\cdot S}{d_{\text{eff}}}$$
     เทียบกับกำลังเฉือนที่ยอมให้ของ web-post (MPa)
  5. **Web-Post Buckling**: ใช้ **ค่าต่ำกว่า** ระหว่าง **DG31 Eq. 3-31…3-36** กับแบบจำลองเสาสั้น (strut) ตาม **AISC E3** ที่ความยาวประสิทธิผล $l_e = 0.7 d_o$ (คำนวณ $\lambda, \chi, F_{cr}$)
  6. **การแอ่นตัวบริการ (SLS $\le L/240$)**:
     $$\delta = 1.2 \times \delta_{\text{bend}}(I_{\text{eff}})$$
     (คูณ $1.2$ เผื่อการแอ่นตัวจากแรงเฉือนและ Vierendeel)
  7. **เสา H-Beam (Axial + Beam-Column)**: เช็กแรงอัด $P = R + W_{\text{col}}$ และเช็กเต็มตาม AISC F2/F4/F5 + H1-1b จากแรงเฟรมวิกฤต (เช่น `0.9D + 1.6Wu`)
- **แรงลมตามยาวอาคารแกน Z (Longitudinal Wind & X-Bracing)**:
  $$F_{\text{long}} = q \cdot (C_{pe,\text{windward}} - C_{pe,\text{leeward}}) \cdot A_{\text{gable}}$$
  ($GC_{pi}$ ตัดกันทั้งสองปลาย) แบ่งให้ผนังข้าง 2 ด้านด้านละ $F/2$, แรงดึงในค้ำยันทแยง $T = H / \cos\theta$
- **Base Plate Handoff**: ส่งค่าพารามิเตอร์ฐานวิกฤตผ่าน URL ตรงไปเครื่องมือจุดต่อ (`/connection-design/?src=Cellular&Pu=...&Mu=...&Vu=...&d=...&bf=...&N=...&B=...`)

### C. MCP Tools งานเหล็ก จุดต่อ รางเครน หูยก และอะลูมิเนียมใน `/connect`
- `peb_frame_analyze` — AISC 360-22 / EN 1993 / CSA / AS / TCVN / NBR
- `cellular_frame_analyze` — AISC 360-22 + DG31 / EN 1993
- `steel_column_e3` — AISC 360-22 §E3
- `steel_member_as4100` — AS 4100
- `bolt_group_elastic` — กลุ่มสลักเกลียวรับแรงเฉือนเยื้องศูนย์ (Elastic method)
- `weld_group_elastic` — กลุ่มแนวเชื่อม (Elastic line method, unit throat)
- `plate_buckling` — การโก่งเดาะยืดหยุ่นของแผ่นเหล็ก (Elastic plate buckling)
- `lifting_lug` — หูยกเหล็ก / Padeye ตาม **ASME BTH-1**
- `crane_runway_dg7` — คานรางเครนตาม **AISC Design Guide 7**
- `aluminum_member_6061` — อะลูมิเนียม 6061-T6 ตาม **ADM 2020 (ASD)**
- `floor_joist` — คานพื้นช่วงเดี่ยว (deflection, flexure, shear)

---

## 3. งานดิน ฐานราก และพื้นวางบนดิน (Foundations / Soil / Slab on Ground)

### A. พารามิเตอร์และมาตรฐานบนหน้าสาธารณะ (`/demo/foundation/`)
- **มาตรฐานที่ระบุ**:
  - **ACI 318-19** (Ch. 13 ฐานราก, §22.5 เฉือนทางเดียว, §22.6 เฉือนทะลุสองทาง, แรงดัดและเหล็กเสริมขั้นต่ำ, แรงแบกทานและระยะฝังยึด ตาม `/guides/aci-318`)
  - **กฎกระทรวงฯ พ.ศ. 2566** (Load Combinations ASD/LRFD)
  - **มยผ.1301/1302-61** (แผ่นดินไหว) & **มยผ.1311-50** (ลม) & เกณฑ์กำลังแบกทานดิน **มยผ.**
  - **มอก. 24-2559 (SD)**, **มอก. 20-2559 (SR)**
- **โครงสร้างอินพุตหน้า ① ผัง Grid + ฐานราก**:
  - **ผัง 2D Grid**: จำนวนเส้นกริด X (`A, B, C...`) + ระยะช่วงไม่เท่ากันได้ (`mm`), จำนวนเส้นกริด Y (`1, 2, 3...`) + ระยะช่วง (`mm`)
  - **ข้อมูลร่วมของแต่ละฐาน**: แรงใช้งาน `P (kN)`, `Mx (kN·m)`, `My (kN·m)`, ตัวคูณน้ำหนักบรรทุก $\gamma$ (ค่าตั้งต้น `1.4×`), ขนาดเสา `c1, c2 (mm)`, ขนาดฐาน `B, L, h (mm)`, ระยะหุ้ม `cover = 75 mm`, ขนาดเหล็กล่าง `Ø = 16 mm`, อัตราส่วนเหล็กเสริม `ρw = 0.004`, `f'c = 28 MPa`, `fy = 420 MPa`
  - **สูตรคำนวณความลึกประสิทธิผลอัตโนมัติ**:
    $$d = h - \text{cover} - \frac{\varnothing}{2}$$
    (ค่าตั้งต้น: $600 - 75 - 16/2 = 517\text{ mm}$)
  - **ฐานแผ่ (Spread Footing)**: `qa` (กำลังแบกทานดินที่ยอมให้ `kPa`), ตำแหน่งเสา (`ภายใน` interior / `ขอบ` edge / `มุม` corner)
  - **ฐานเข็ม (Pile Cap)**: `จำนวนเข็มแนว X`, `จำนวนเข็มแนว Y`, `ระยะเข็ม X (mm)`, `ระยะเข็ม Y (mm)`, `กำลังเข็ม/ต้น (kN)`, `Ø เข็ม (mm)` — กระจายแรง $P + M_x + M_y$ ลงเสาเข็มแต่ละต้นและเช็กกำลังรับน้ำหนักอัตโนมัติ
  - *(หมายเหตุ: ปุ่ม `คำนวณทุกฐาน →` ยิง `POST /api/foundation` ซึ่งคืน HTTP `403` เมื่อไม่ได้ล็อกอิน จึงไม่เห็นสมการผลลัพธ์สดในหน้าสาธารณะ)*

### B. MCP Tools งานดินและฐานรากใน `/connect` (8 ตัว)
- `slab_on_ground` — พื้นวางบนดินตาม **Westergaard (ACI 360R)**
- `strip_footing` — ฐานรากกำแพงตาม **ACI 318-19 / 318-14**
- `footing_design_aci` — ฐานแผ่เดี่ยวตาม **ACI 318-19** (เมตริก)
- `combined_footing` — ฐานแผ่ร่วมวิธีฐานแข็งเกร็ง (Rigid method, **ACI 318-19**)
- `punching_shear` — เฉือนทะลุสองทางตาม **ACI 318-19 §22.6**
- `bearing_capacity_vesic` — กำลังรับน้ำหนักบรรทุกดินจาก $c, \phi, \gamma$ ตาม **Terzaghi / Vesic**
- `screw_pile` — เสาเข็มเหล็กเกลียวรับแรงอัดตาม **Chance TDM**
- `cpt_interpret` — แปลผลเจาะสำรวจดิน CPT ตาม **Robertson SBTn**

---

## 4. โครงถักหลังคา (Roof Truss), โครงสร้างเบื้องต้น และนั่งร้าน

### A. โครงถักหลังคา (`/demo/truss/` — แท็บ `∑ สูตร`, `🌬 แรงลม`, `🔩 Sections`, `🔢 Forces`)
- **มาตรฐานที่สลับได้**: **39 พรีเซตประเทศ** และ **7 วิธีออกแบบ** (`ASD วสท. 1009-34 / AISC`, `LRFD วสท. 1010-50 / AISC 360-22`, `EN 1993-1-1 EC3`, `TCVN 5575:2024`, `CSA S16:24`, `AS 4100:2020`, `ABNT NBR 8800:2008`)
- **10 ขั้นตอนการคำนวณที่เปิดเผยบนแท็บ `∑ สูตร`**:
  1. **Load Combination (กฎกระทรวง 2566)**: `ASD: D + L` หรือ `LRFD: 1.4D + 1.7L`; รองรับ `DL + LL + Solar` (โซลาร์ตั้งต้น $28\text{ kg/m}^2$) และแรงลมดูด `0.6DL - W`
  2. **Joint Loads บนจันทันบน**: กระจายน้ำหนักผ่านแปเข้าจุดต่อ (panel joints) ข้างเคียง ($P = W/n$ เมื่อแปตรงจุดต่อ)
  3. **แรงปฏิกิริยาฐาน**: $\sum M_b = 0, \sum F_y = 0 \Rightarrow R_A = R_B = W/2$ (กรณีสมมาตร)
  4. **แรงเฉือนและโมเมนต์รวม (ช่วงเดี่ยว)**: $V(x) = R_A - wx$, $M(x) = R_A x - wx^2/2$
  5. **แรงในคอร์ดโดยประมาณ**: $F_{\text{chord}} \approx M/h$
  6. **วิเคราะห์โครงถัก 2 มิติ (Method of Joints / 2D Direct Stiffness Method)**: $\sum F_x = 0, \sum F_y = 0$ แก้ระบบสมการเมทริกซ์สติฟเนส (ตัวอย่าง 33 ชิ้นส่วน, 18 จุดต่อ, 36 DOF)
  7. **ตรวจแรงดึง (Tension)**:
     - **ASD (วสท. 1009-34)**: $\sigma_t \le 0.60 F_y$ ($\text{SF} \approx 1.67$)
     - **LRFD (วสท. 1010-50)**: $\phi_t P_n = 0.90 F_y A_g$
  8. **ตรวจแรงอัดและการโก่งเดาะ (Compression, $K = 1.0$)**:
     - **ASD (AISC / วสท. 1009-34)**:
       $$C_c = \sqrt{\frac{2\pi^2 E}{F_y}}, \quad \lambda = \frac{KL}{r}$$
       - เมื่อ $\lambda \le C_c$:
         $$F_a = \frac{\left[1 - \frac{\lambda^2}{2C_c^2}\right] F_y}{\text{FS}}, \quad \text{FS} = \frac{5}{3} + \frac{3\lambda}{8C_c} - \frac{\lambda^3}{8C_c^3}$$
       - เมื่อ $\lambda > C_c$:
         $$F_a = \frac{12\pi^2 E}{23\lambda^2}$$
       *(มีตัวลดทอน local buckling factor $Q$ ในสรุปชิ้นส่วนวิกฤต)*
     - **LRFD (วสท. 1010-50 / AISC 360)**:
       $$F_e = \frac{\pi^2 E}{(KL/r)^2}$$
       - เมื่อ $F_y/F_e \le 2.25$: $F_{cr} = \left[0.658^{(F_y/F_e)}\right] F_y$
       - เมื่อ $F_y/F_e > 2.25$: $F_{cr} = 0.877 F_e$
       - กำลังรับแรงอัด: $\phi_c P_n = 0.90 F_{cr} A_g$
  9. **ขีดจำกัดความชะลูด (Slenderness Limits — AISC)**: แรงดึง $KL/r \le 300$, แรงอัด $KL/r \le 200$
  10. **น้ำหนักแผงโซลาร์**: รวมน้ำหนักแผงผลึกซิลิคอน + รางอะลูมิเนียมเข้ากับ Dead Load หลังคา
- **แรงลม (มยผ. 1311-50)** และ **แผ่นดินไหว (มยผ. 1301/1302-61)**:
  - **แรงลม**: $q = \frac{1}{2}\rho V^2$ ($\rho = 1.25\text{ kg/m}^3$, ตัวอย่างเขต 1 $V_{50} = 25\text{ m/s} \Rightarrow 391\text{ Pa}$), แรงลมออกแบบ $p = I_w q C_e C_g C_p$ (ตัวอย่าง $C_e = 0.9, C_g = 2.0, |C_p| = 0.9 \Rightarrow 64.7\text{ kg/m}^2$); เช็กแรงยกสุทธิ `0.6DL - W` (ไม่นำ LL/Solar มาช่วยต้านแรงยก) และตรวจการกลับเครื่องหมายแรง (stress reversal เช่น คอร์ดล่างรับแรงอัด) ครบทุกชิ้นส่วน
  - **แผ่นดินไหว (วิธีแรงสถิตเทียบเท่า)**: หา $S_{DS}, S_{D1}$ จาก $S_s, S_1$ และชั้นดิน A–E ($F_a, F_v$), คาบธรรมชาติ $T = 0.03 H$, หา $T_s, S_a$, สัมประสิทธิ์ $C_s = S_a I / R$ ($R = 3\text{–}8$), แรงเฉือนที่ฐาน $V = C_s W$ กระทำแนวนอน ($\pm E$) ที่จุดต่อคอร์ดบน
- **MCP Tool**: `roof_truss_check` (AISC 360-22 LRFD / ว.ส.ท. ASD)

### B. โครงสร้างเบื้องต้น (`/demo/simple/`)
- **การทำงาน**: กรอกเรขาคณิตอาคาร (`W, L, Bay, H, θ, ระยะแป, DL/LL/WL`) แล้วไหลน้ำหนัก tributary อัตโนมัติไป 4 ตัวคำนวณย่อย:
  1. **เสาเหล็ก (`เสาเหล็ก`)**: รองรับ 6 วิธี (`ASD`, `LRFD AISC 360-22`, `EC3 EN 1993-1-1`, `TCVN 5575 / SP16`, `CSA S16:24`, `AS 4100:2020`) — ในโหมด ASD: $P = P_0 + w_{\text{self}} L$, เช็ก $KL/r_{\min}$ เทียบ $C_c$, หา $F_a$ (inelastic หรือ Euler $12\pi^2 E / 23\lambda^2$), $P_a = F_a A$, ตรวจ $P/P_a \le 1.0$
  2. **อะเส (`อะเส`)** และ **จันทัน (`จันทัน`)**: รองรับ `ASD`, `LRFD`, `EC3` — $w = w_0 + w_{\text{self}}$, $M = wL^2/8, V = wL/2$ (รองรับ Simply Supported / Fixed-Fixed / Cantilever); ดัด ASD $F_b = 0.66 F_y$ (compact/braced) หรือ AISC F2 LTB ($M_n/1.67$ พร้อมแสดง $L_b, L_p, L_r$); เฉือน ASD $A_w = d t_w$, $F_v = 0.40 F_y$; แอ่นตัว $\delta = \frac{5 w L^4}{384 E I_x} \le L/180, L/240, L/360$
  3. **แป (`แป`)**: ตามหัวข้อ 1C

### C. นั่งร้านญี่ปุ่น & หน้างาน (`/demo/scaffolding/` แท็บ `การคำนวณ`)
- **มาตรฐาน**: พรีเซตหน้าเว็บ `Custom JS/JIS Planning Preset` (ท่อ+ข้อต่อ $48.6 \times 2.4\text{ mm}$ หรือเฟรมสำเร็จรูป) + MCP Tools ใน `/connect`: `scaffold_tube_en12811` (**EN 12811-1**) และ `scaffold_tube_aisc` (**AISC 360-22 §E3**)
- **ลำดับการคำนวณ 6 ขั้น**:
  1. **ตารางช่วงและชั้น (Grid & Lifts)**: $n_{\text{bayL}} = \lceil L/L_{\text{bay}} \rceil$, $n_{\text{bayD}} = \max(\lceil W/W_{\text{bay}} \rceil, \text{rows}-1)$, $n_{\text{lift}} = \lceil H/H_{\text{lift}} \rceil$, $n_{\text{work}} = \min(\text{working decks}, n_{\text{lift}})$
  2. **จำนวนเสาและพื้นที่**: $N_{\text{post}} = \sum(\text{bays}+1) \times \text{rows}$, พื้นที่ทำงาน $A_{\text{work}}$, พื้นที่รูปด้าน $A_{\text{elev}}$
  3. **น้ำหนักท่อเหล็กกลวง**: $A_s = \pi(r_o^2 - r_i^2)$, $w = A_s L_{\text{std}} \times 7850\text{ kg/m}^3$
  4. **ถอดบัญชีวัสดุ (BOM)**: เสาตั้ง, คานนอน, คานขวาง, ค้ำยันทแยง, แผ่นทางเดิน, ราวกันตก, ข้อต่อ (เผื่อ $\times 1.08$), แจ็คฐาน/แผ่นรอง, บันได, ตาข่ายกันตก ($1.10 A_{\text{elev}}$) + คิดต้นทุนเช่ารายวัน/ซื้อเป็นเงินบาท
  5. **น้ำหนักบรรทุกใช้งาน (Service Loads)**: $W_{\text{self}} = m_{\text{total}} \times 9.80665 / 1000\text{ (kN)}$; $W_{\text{live}} = A_{\text{work}} \times q_{\text{duty}}$ (Light $1.5$, Medium $2.5$, Heavy $3.5\text{ kN/m}^2$); $W_{\text{service}} = W_{\text{self}} + W_{\text{live}}$
  6. **ตรวจแรงกดขานั่งร้าน**:
     $$q_{\text{leg}} = \frac{W_{\text{service}}}{N_{\text{post}}}, \quad W_{\text{design}} = W_{\text{service}} \times \text{FoS} \quad (\text{FoS} = 2.50)$$
     $$q_{\text{check}} = \frac{W_{\text{design}}}{N_{\text{post}}} \le q_{\text{limit}} \quad (\text{ค่าตั้งต้น } 20.00\text{ kN})$$

---

## 5. ตารางสรุปมาตรฐานไทยและมาตรฐาน 26 ประเทศ (Design Codes Matrix)

| มาตรฐาน / รหัส | วิธีออกแบบ & ตัวคูณความปลอดภัย / กำลังลดทอน ($\phi, \gamma, \text{FS}$) | ตำแหน่งที่พบในหน้าสาธารณะ |
|---|---|---|
| **กฎกระทรวงฯ พ.ศ. 2566** (ไทย) | LL หลังคาขั้นต่ำ $\ge 50\text{ kg/m}^2$; ASD (`D+L`, `0.6DL-W`), LRFD (`1.4D+1.7L`, `1.05D+1.275L+1.6W`, `0.9D+1.6W`) | Truss, Simple, PEB, Cellular, Foundation |
| **วสท. 1009-34** (เหล็ก ASD ไทย) | $F_t = 0.60 F_y$, $F_b = 0.60\text{–}0.66 F_y$, $F_v = 0.40 F_y$, $\text{FS} \approx 1.67\text{–}1.92$ (ช่วงโก่งเดาะ $C_c$) | Truss, Simple, `/connect` (`roof_truss_check`) |
| **วสท. 1010-50** (เหล็ก LRFD ไทย) | $\phi_t = 0.90, \phi_c = 0.90, \phi_b = 0.90$ | Truss |
| **มยผ. 1311-50** (แรงลมไทย) | $q = \frac{1}{2}\rho V^2 C_e C_g I_w K_{zt}$ ($\rho = 1.25$); $p = I_w q C_e C_g C_p$; $GC_{pi} = \pm 0.18$ | Truss, PEB, Cellular, Foundation |
| **มยผ. 1301/1302-61** (แผ่นดินไหวไทย) | Equivalent Static: $V = C_s W$, $C_s = S_a I / R$, ชั้นดิน A–E ($F_a, F_v$) | Truss, PEB, Foundation |
| **มอก. 24-2559 / 20-2559 / JIS** | เหล็กรูปพรรณ `SS400` ($2450\text{ ksc}$), `SM490` ($3250$), `SM520` ($3720$), `SS540` ($4080$), เหล็กเส้น SD/SR | Truss, Simple, Foundation |
| **AISC 360-22 & DG31 / DG7** | LRFD ($\phi_t=\phi_c=\phi_b=\phi_v=0.90$, App.6 brace $\phi=0.75$) & ASD ($\Omega=1.67$); D2, E3, F2/F4, G2, H1-1a/b, DG31 cellular, DG7 crane | `/guides/aisc-360`, PEB, Cellular, Simple, Truss, `/connect` |
| **AISI S100-16 (S3-22)** | DSM local (`F3.2`), distortional (`F4`), LTB (`F2.1`), shear (`G2.1`), `H2-1`, uplift `I6.2.1` ($R = 0.60$) | PEB & Cellular purlins, `/connect` (`cz_purlin_dsm`) |
| **Eurocode 3 (EN 1993-1-1 / -1-3 / -1-13)** | ULS/SLS (`EN 1990 1.35G+1.5Q`), Class 1–4, National Annex $\gamma_{M0}, \gamma_{M1}$, EN 1993-1-3 §5.5 EWM & §10.1 Free Flange | `/guides/eurocode-3`, Truss, PEB, Cellular, Simple, `/connect` |
| **ACI 318-19 & ACI 360R** | Strength Design ($\phi$), Ch. 13 ฐานราก, §22.5/22.6 เฉือนทางเดียว/ทะลุสองทาง; Westergaard พื้นวางบนดิน | `/guides/aci-318`, Foundation, `/connect` |
| **AS 4100:2020** (ออสเตรเลีย) | Limit-state $\phi$ (ทั่วไป $0.90$), form factor $k_f$ | `/guides/as-4100`, Truss, Simple, `/connect` |
| **CSA S16:24** (แคนาดา) | Limit States Design ($\phi = 0.90$), Class 1–4 | `/guides/csa-s16`, Truss, Simple, PEB |
| **IS 800:2007** (อินเดีย) | Limit State Design, $\gamma_{m0} = 1.10$, $\gamma_{m1} = 1.25$ | `/guides/is-800`, Truss, Simple |
| **ABNT NBR 8800:2008** (บราซิล) | Limit-state (แนวทางเดียวกับ LRFD) | `/guides/nbr-8800`, Truss, PEB |
| **TCVN 5575:2024 & SP 16.13330** (เวียดนาม/รัสเซีย) | สายรัสเซีย: $R_y = F_y / \gamma_m$, working condition factor $\gamma_c$, buckling $\phi / \phi_b$ | `/guides/tcvn-5575`, `/guides/sp-16`, Truss, Simple |
| **งานดิน & เฉพาะทางอื่น (`/connect`)** | Terzaghi/Vesic bearing capacity, Chance TDM helical pile, Robertson CPT (SBTn), ASME BTH-1 lifting lug, ADM 2020 (ASD) 6061-T6, EN 12811-1 scaffold | `/connect` |

---

## 6. รายชื่อ Calculation MCP Tools ทั้งหมด 26 ตัว (จาก `/connect`)

| หมวดหมู่ | MCP Tool ID | มาตรฐาน / วิธีคำนวณ |
|---|---|---|
| Cold-Formed Purlins | `cz_purlin_dsm` | AISI S100-16 DSM |
| Cold-Formed Purlins | `purlin_ec3` | EN 1993-1-3 |
| Cold-Formed Purlins | `purlin_free_flange_101` | EN 1993-1-3 §10.1 |
| Cold-Formed Purlins | `ewm_lipped_channel` | EN 1993-1-3 §5.5 EWM |
| Frames & Trusses | `peb_frame_analyze` | AISC 360-22 / EN 1993 / CSA / AS / TCVN / NBR |
| Frames & Trusses | `cellular_frame_analyze` | AISC 360-22 + DG31 / EN 1993 |
| Frames & Trusses | `roof_truss_check` | AISC 360-22 LRFD / ว.ส.ท. ASD |
| Steel Members & Plates | `steel_column_e3` | AISC 360-22 §E3 |
| Steel Members & Plates | `steel_member_as4100` | AS 4100 |
| Steel Members & Plates | `floor_joist` | Simply supported joist (deflection, flexure, shear) |
| Steel Members & Plates | `plate_buckling` | Elastic plate buckling |
| Steel Members & Plates | `crane_runway_dg7` | AISC Design Guide 7 |
| Steel Members & Plates | `aluminum_member_6061` | Aluminum Design Manual 2020 (ASD) |
| Connections & Rigging | `bolt_group_elastic` | Elastic method (eccentric shear) |
| Connections & Rigging | `weld_group_elastic` | Elastic line method (unit throat) |
| Connections & Rigging | `lifting_lug` | ASME BTH-1 (padeye) |
| Foundations & Concrete | `footing_design_aci` | ACI 318-19 isolated footing (metric) |
| Foundations & Concrete | `strip_footing` | ACI 318-19 / 318-14 wall footing |
| Foundations & Concrete | `combined_footing` | ACI 318-19 rigid method (metric) |
| Foundations & Concrete | `punching_shear` | ACI 318-19 §22.6 |
| Foundations & Concrete | `slab_on_ground` | Westergaard (ACI 360R) |
| Geotech & Piles | `bearing_capacity_vesic` | Terzaghi / Vesic |
| Geotech & Piles | `screw_pile` | Chance TDM (helical pile compression) |
| Geotech & Piles | `cpt_interpret` | Robertson CPT (SBTn) |
| Scaffolding | `scaffold_tube_en12811` | EN 12811-1 |
| Scaffolding | `scaffold_tube_aisc` | AISC 360-22 §E3 |

> **ข้อสังเกตเชิงสถาปัตยกรรม**: Kaokla Home แยก Calculation Engine ออกเป็นเครื่องมือ `read-only` ที่มีรูปแบบชัดเจน (deterministic) แล้วส่งให้ AI (ผ่าน MCP `/mcp` หรือ REST `/developers`) เรียกใช้โดยบังคับเงื่อนไข `pass: null = not concluded` และระบุทุกหน้าว่าเป็นเพียงเครื่องมือช่วยออกแบบเบื้องต้นที่ต้องให้วิศวกรผู้มีใบอนุญาตตรวจสอบและรับรองก่อนก่อสร้าง
