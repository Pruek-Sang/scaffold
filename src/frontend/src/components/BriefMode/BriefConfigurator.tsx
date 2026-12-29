import { useEffect, useRef, useState } from "react";
import { SlidersHorizontal, X } from "lucide-react";
import type {
  CardEdits,
  CardPreview,
  CardRow,
  CardValue,
} from "../../services/scaffoldApi";
import type { UseBriefConversationReturn } from "./useBriefConversation";
import { SitePad } from "./BriefSiteAccessPlan";
import { BriefFrameStudy } from "./BriefFrameStudy";
import { SanitaryProductDetails } from "./SanitaryProductDetails";
import "./briefConfigurator.css";

type Props = Pick<
  UseBriefConversationReturn,
  "inputValue" | "previewCards" | "submitCards" | "isPending"
>;
type Fields = CardEdits["fields"];

function display(row: CardRow, value: CardValue) {
  if (value === null) return "ไม่ระบุ";
  return (
    row.options.find(
      ([item]) => JSON.stringify(item) === JSON.stringify(value),
    )?.[1] ?? [String(value), row.unit].filter(Boolean).join(" ")
  );
}

export function BriefConfigurator(props: Props) {
  const [open, setOpen] = useState(false);
  return (
    <>
      <button
        type="button"
        className="brief-seed-button"
        disabled={props.isPending}
        onClick={() => setOpen(true)}
      >
        <SlidersHorizontal size={15} aria-hidden /> ปรับแบบด้วยการ์ด
      </button>
      {open && <Editor {...props} close={() => setOpen(false)} />}
    </>
  );
}

function Editor({
  inputValue,
  previewCards,
  submitCards,
  isPending,
  close,
}: Props & { close: () => void }) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [text, setText] = useState(inputValue);
  const [cards, setCards] = useState<CardEdits>({ fields: {}, resolved: [] });
  const [result, setResult] = useState<{
    data: CardPreview;
    cards: CardEdits;
    text: string;
  }>();
  const [error, setError] = useState("");
  const [group, setGroup] = useState("");
  const [review, setReview] = useState(false);
  const [pilotChoice, setPilotChoice] = useState<"off" | "original" | "mirror">(
    "off",
  );
  const data = result?.data;
  const current = result?.cards === cards && result.text === text;
  const groups = [...new Set(data?.rows.map((row) => row.group))];
  const selected = group || groups[0];
  useEffect(() => {
    const node = dialog.current!;
    node.showModal();
    return () => node.close();
  }, []);
  useEffect(() => {
    const controller = new AbortController();
    const timer = window.setTimeout(async () => {
      try {
        const next = await previewCards(text, cards, controller.signal);
        if (!controller.signal.aborted) {
          setResult({ data: next, text, cards });
          setError("");
        }
      } catch {
        if (!controller.signal.aborted)
          setError(
            "ทวนค่าไม่ได้ ตรวจข้อมูล หน่วย และรุ่นภาพ หรือยกเลิกเพื่อใช้ Brief เดิม",
          );
      }
    }, 260);
    return () => {
      clearTimeout(timer);
      controller.abort();
    };
  }, [previewCards, text, cards]);

  function edit(path: string, value: CardValue, resolve = false) {
    setCards((previous) => {
      const fields: Fields = { ...previous.fields, [path]: value };
      if (path === "solar.intent" && value === "none") {
        for (const key of Object.keys(fields))
          if (key.startsWith("solar.") && key !== path) delete fields[key];
      }
      if (path === "program.parking_count" && value === 0) {
        for (const key of Object.keys(fields))
          if (key.startsWith("program.parking_") && key !== path)
            delete fields[key];
      }
      const resolved = previous.resolved.filter(
        (key) => key !== path && Object.hasOwn(fields, key),
      );
      if (resolve) resolved.push(path);
      return { fields, resolved };
    });
  }
  const canSend =
    current &&
    !error &&
    !isPending &&
    !data?.conflicts.length &&
    (!!text.trim() || Object.keys(cards.fields).length > 0);

  return (
    <dialog
      ref={dialog}
      className="brief-config"
      aria-labelledby="brief-config-title"
      onCancel={(e) => {
        e.preventDefault();
        if (!isPending) close();
      }}
    >
      <header>
        <div>
          <small>PRELIMINARY · ร่างเพื่อทบทวน</small>
          <h2 id="brief-config-title">ตั้งค่าบ้าน</h2>
        </div>
        <button
          type="button"
          onClick={close}
          disabled={isPending}
          aria-label="ปิดการตั้งค่า"
        >
          <X size={20} />
        </button>
      </header>
      <div className="config-body">
        <label>
          ข้อความอิสระ
          <textarea
            value={text}
            disabled={isPending || review}
            placeholder="พิมพ์รายละเอียด หรือเลือกเฉพาะการ์ดด้านล่าง"
            onChange={(e) => {
              setText(e.target.value);
              setCards((prev) => ({ ...prev, resolved: [] }));
            }}
          />
        </label>
        <small>
          ทวนค่ากับเซิร์ฟเวอร์โดยไม่บันทึก
          การ์ดที่แก้จะแนบไปกับข้อความเดิมแยกทีละช่อง
        </small>
        {current && data?.review.frame_study && !data.review.pilot && (
          <BriefFrameStudy
            key={data.review.frame_study.archetype_id}
            study={data.review.frame_study}
          />
        )}
        {current && data && <Readiness data={data} />}
        {data?.conflicts.includes("solar_disabled") && (
          <p role="alert">
            เลือกไม่ติดโซลาร์แล้ว กรุณาล้างค่ากำลังหรือการใช้ไฟโซลาร์ที่แก้ไว้
          </p>
        )}
        {data?.conflicts.includes("region_province_mismatch") && (
          <p role="alert">
            ภูมิภาคไม่ตรงกับจังหวัด ราคาและค่าดินจะผิดภาค
            กรุณาเลือกภูมิภาคให้ตรงกับจังหวัด
          </p>
        )}
        {data?.conflicts.includes("panel_phase_mismatch") && (
          <p role="alert">เลือกเฟสให้ตรงกับตู้ LP-1 หรือใช้ตู้แบบอัตโนมัติ</p>
        )}
        {error && <p role="alert">{error}</p>}
        {review && data ? (
          <>
            <Review data={data} />
            {current && data.review.pilot && (
              <fieldset className="config-pilot" disabled={isPending}>
                <legend>ผังทดลอง {data.review.pilot.archetype_id}</legend>
                <p>
                  {data.review.pilot.archetype_id === "SC-2F-HIP"
                    ? "ผังสองชั้น 4 ห้องนอน มีห้องนอนชั้นล่าง 1 ห้อง 3 ห้องน้ำ ระเบียงเหนือที่จอด 2 คัน กรอบ 10.5 × 11 ม. เป้าภายใน 192 ตร.ม. สูงกว่าเพดาน 170.50 ตร.ม. ก่อนหักผนังและบันได"
                    : "ผังชั้นเดียว 2 ห้องนอน 2 ห้องน้ำ 1 ที่จอดรถ ใช้กรอบ 10.5 × 10.5 ม."}{" "}
                  โปรดระบุขนาดแปลงจริงและตรวจแนวร่น
                </p>
                <p>
                  เมื่อเลือกผัง ระบบจะแสดงพื้นที่ภายในสุทธิจากรูปห้อง แยกที่จอด
                  ผนัง ระเบียง บันได และช่องเปิดตามผัง
                  การยืนยันนี้ใช้กับร่างครั้งนี้เท่านั้น
                </p>
                <p>
                  PRELIMINARY / NOT FOR CONSTRUCTION —
                  ต้องให้วิศวกรตรวจสอบและลงนามก่อนก่อสร้าง
                </p>
                {(
                  [
                    ["off", "ใช้ภาพอ้างอิงเท่านั้น"],
                    ["original", "ใช้ผังทดลอง จอดซ้าย"],
                    ["mirror", "กลับผังซ้ายขวา จอดขวา"],
                  ] as const
                ).map(([value, label]) => (
                  <label key={value}>
                    <input
                      type="radio"
                      name="pilot-layout"
                      checked={pilotChoice === value}
                      onChange={() => setPilotChoice(value)}
                    />
                    <span>{label}</span>
                  </label>
                ))}
              </fieldset>
            )}
          </>
        ) : (
          <>
            <nav aria-label="หมวดข้อมูล">
              {groups.map((name) => (
                <button
                  type="button"
                  key={name}
                  aria-pressed={name === selected}
                  onClick={() => setGroup(name)}
                >
                  {name}
                  {data?.rows.some((row) => row.group === name && row.conflict)
                    ? " !"
                    : ""}
                </button>
              ))}
            </nav>
            {selected === "ที่ดินและทิศ" && data && (
              <fieldset className="pad-fields" disabled={isPending}>
                <SitePad rows={data.rows} area={data.area} onEdit={edit} />
              </fieldset>
            )}
            <fieldset className="config-fields" disabled={isPending}>
              {data?.rows
                .filter((row) => {
                  if (row.group !== selected) return false;
                  if (
                    row.path.startsWith("solar.") &&
                    row.path !== "solar.intent"
                  )
                    return (
                      cards.fields[row.path] != null ||
                      data.rows.find((item) => item.path === "solar.intent")
                        ?.value !== "none"
                    );
                  if (
                    row.path.startsWith("program.parking_") &&
                    row.path !== "program.parking_count"
                  )
                    return (
                      data.rows.find(
                        (item) => item.path === "program.parking_count",
                      )?.value !== 0
                    );
                  return true;
                })
                .map((row) => {
                  const key = row.path;
                  const dirty = Object.hasOwn(cards.fields, key);
                  const value = dirty ? (cards.fields[key] ?? null) : row.value;
                  const label = [row.label, row.unit]
                    .filter(Boolean)
                    .join(" · ");
                  return (
                    <div key={key}>
                      <label>
                        {label}
                        {row.required && " *"}
                        {row.options.length ? (
                          <select
                            aria-label={label}
                            value={JSON.stringify(value)}
                            onChange={(e) =>
                              edit(key, JSON.parse(e.target.value))
                            }
                          >
                            <option value="null">
                              {key === "program.panel_profile"
                                ? "อัตโนมัติ"
                                : "ยังไม่ระบุ"}
                            </option>
                            {row.options.map(([option, title]) => (
                              <option
                                key={title}
                                value={JSON.stringify(option)}
                              >
                                {title}
                              </option>
                            ))}
                          </select>
                        ) : (
                          <input
                            type="number"
                            step="any"
                            min="0"
                            aria-label={label}
                            value={typeof value === "number" ? value : ""}
                            onChange={(e) =>
                              edit(
                                key,
                                e.target.value === ""
                                  ? null
                                  : e.target.valueAsNumber,
                              )
                            }
                          />
                        )}
                      </label>
                      <small>
                        {dirty
                          ? "แก้ด้วยการ์ด"
                          : row.text !== null
                            ? "จากข้อความ"
                            : row.saved !== null
                              ? "จาก Brief ก่อนหน้า"
                              : "ยังไม่ระบุ"}
                      </small>
                      {row.conflict && (
                        <div className="config-conflict">
                          <strong>เลือกค่าที่ต้องการ</strong>
                          {row.saved !== null && (
                            <button onClick={() => edit(key, row.saved, true)}>
                              เดิม {display(row, row.saved)}
                            </button>
                          )}
                          {row.text !== null && (
                            <button onClick={() => edit(key, row.text, true)}>
                              ข้อความ {display(row, row.text)}
                            </button>
                          )}
                          {dirty && (
                            <button onClick={() => edit(key, value, true)}>
                              การ์ด {display(row, value)}
                            </button>
                          )}
                        </div>
                      )}
                      {row.group === "สุขภัณฑ์" &&
                        typeof value === "string" &&
                        value.startsWith("SAN-PRODUCT-") && (
                          <SanitaryProductDetails key={value} code={value} />
                        )}
                    </div>
                  );
                })}
            </fieldset>
          </>
        )}
        <p className="config-summary" aria-live="polite">
          {current
            ? data?.rows
                .filter((row) => row.value !== null)
                .map((row) => row.label + " " + display(row, row.value))
                .join(" · ")
            : "กำลังทวนค่า…"}
        </p>
      </div>
      <footer>
        <span role="status">
          {data?.conflicts.length
            ? `ขัดแย้ง ${data.conflicts.length} รายการ`
            : "ยังไม่อนุมัติการก่อสร้าง"}
        </span>
        <button type="button" disabled={isPending} onClick={close}>
          ยกเลิก
        </button>
        {review && (
          <button
            type="button"
            disabled={isPending}
            onClick={() => {
              setReview(false);
              setPilotChoice("off");
              setError("");
            }}
          >
            กลับไปแก้
          </button>
        )}
        {!review ? (
          <button
            type="button"
            className="config-ok"
            disabled={!canSend}
            onClick={() => setReview(true)}
          >
            ทวนผลกระทบ
          </button>
        ) : (
          <button
            className="config-ok"
            type="button"
            disabled={!canSend}
            onClick={() =>
              submitCards(
                text,
                cards,
                close,
                (reason) => {
                  setPilotChoice("off");
                  setError(reason ?? "ส่งไม่สำเร็จ โปรดทวนค่าอีกครั้ง");
                },
                current && data?.review.pilot && pilotChoice !== "off"
                  ? {
                      ...data.review.pilot,
                      area_policy: "measured_preliminary",
                      mirror_x: pilotChoice === "mirror",
                    }
                  : undefined,
              )
            }
          >
            ยืนยันส่งร่าง
          </button>
        )}
      </footer>
    </dialog>
  );
}

function Readiness({ data }: { data: CardPreview }) {
  const { required, confirmed, draft, missing, questions, interior } =
    data.review;
  const conflicted = data.rows.filter((row) => row.required && row.conflict);
  const otherConflicts = data.conflicts.length - conflicted.length;
  return (
    <section className="config-meter" aria-label="ความพร้อมของข้อมูล">
      <strong>ข้อมูลสำหรับทวน {required} ช่อง *</strong>
      <p>
        ยืนยันจาก Brief เดิม {confirmed.length} · ร่าง {draft.length} · ขาด{" "}
        {missing.length} · ขัดแย้ง {conflicted.length}
      </p>
      {otherConflicts > 0 && <p>ข้อขัดแย้งอื่นอีก {otherConflicts} รายการ</p>}
      {missing.length > 0 && <small>ยังขาด {missing.join(" · ")}</small>}
      {interior && (
        <div aria-label="ตรวจพื้นที่แบบอ้างอิง" role="group">
          <strong>{interior.archetype_id} · พื้นที่ตามภาพอ้างอิง</strong>
          <p>
            ถ้าเป้า {interior.catalog_target_m2} ตร.ม. นับเฉพาะภายใน
            เมื่อหักโรงรถ {interior.carport_m2} ตร.ม.
            {interior.assumed_open_terrace_m2 > 0 &&
              ` และสมมติว่าระเบียงเปิดเต็มพื้นที่เหนือโรงรถ ${interior.assumed_open_terrace_m2} ตร.ม.`}{" "}
            จะเหลือไม่เกิน {interior.interior_ceiling_m2} ตร.ม. ก่อนหักผนัง
            {interior.minimum_shortfall_m2 > 0 &&
              ` ขาดอย่างน้อย ${interior.minimum_shortfall_m2} ตร.ม.`}
          </p>
          <small>
            เลือกลดเป้าหรือทบทวนขนาดบ้านก่อนยืนยันผัง ระบบไม่ขยายบ้านเอง
            ต้องวัดจากแปลนก่อนใช้คิดราคา
          </small>
        </div>
      )}
      {questions.map((question) => (
        <p key={question}>{question}</p>
      ))}
      <small>
        จำนวนนี้ใช้ทวนร่างเบื้องต้นเท่านั้น ยังไม่อนุมัติการก่อสร้าง
      </small>
    </section>
  );
}

const impacts: Record<string, string> = {
  บ้านและห้อง: "จำนวนห้อง พื้นที่ และกรอบงบ",
  ที่ดินและทิศ: "แนววางบ้าน ระยะร่น และทางเข้า",
  รูปแบบและการใช้งาน: "หลังคา การจัดห้อง และที่จอดรถ",
  สุขภัณฑ์:
    "ผังห้องน้ำ จุดท่อ ภาพ 3 มิติ และรายการสุขภัณฑ์ ไม่เปลี่ยนราคาใน BOQ",
  ภูมิภาคและระบบ: "ราคาอ้างอิง ดินเบื้องต้น ภาระไฟ และโซลาร์",
  ระบายน้ำทิ้ง: "ปลายท่อน้ำทิ้ง ขนาดและตำแหน่งบ่อซึม และรายการที่รอ",
  วิศวกรรมขั้นสูง: "ระดับ ผนัง และข้อมูลออกแบบระบบที่ต้องตรวจ",
};
function Review({ data }: { data: CardPreview }) {
  return (
    <section className="config-review">
      <h3>
        {data.review.preliminary
          ? "อาจสร้างร่างได้เมื่อส่ง"
          : "ส่งข้อมูลเพื่อทวนต่อ"}
      </h3>
      <p>
        การส่งจะบันทึก Brief และอาจสร้าง Spec รุ่นใหม่
        การคำนวณและตรวจโดยวิศวกรเป็นขั้นตอนแยก
      </p>
      <ul>
        {data.review.effects.map((group) => (
          <li key={group}>{impacts[group] ?? group}</li>
        ))}
      </ul>
      {data.rows
        .filter(
          (row) => JSON.stringify(row.saved) !== JSON.stringify(row.value),
        )
        .map((row) => (
          <p key={row.path}>
            {row.label} · {display(row, row.saved)} → {display(row, row.value)}
          </p>
        ))}
    </section>
  );
}
