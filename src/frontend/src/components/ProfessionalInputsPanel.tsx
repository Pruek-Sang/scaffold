import { useMutation, useQuery } from "@tanstack/react-query";
import { useState } from "react";
import {
  createDesignRun,
  fetchProfessionalInputs,
  fetchRunSpecId,
  saveProfessionalInputs,
  type InputGroup,
  type InputRecord,
  type ProfessionalInputs,
} from "../services/scaffoldApi";
import "./ProfessionalInputsPanel.css";

const statuses: Record<InputGroup["status"], string> = {
  MISSING: "ยังไม่มีข้อมูล",
  PARTIAL: "ได้บางส่วน",
  RECEIVED: "ได้รับแล้ว รอวิศวกรตรวจ",
  NOT_APPLICABLE: "ระบุว่าไม่ใช้",
};
const sourceLabels = {
  document: "ชื่อเอกสาร",
  page: "หน้า",
  revision: "ฉบับ",
  issued_by: "ผู้ให้ข้อมูล",
  issued_on: "วันที่ออก",
} as const;
type SourceKey = keyof typeof sourceLabels;

function placeOf(record: InputRecord, data: ProfessionalInputs): string {
  const { mark, room_code, floor_number } = record.target;
  if (mark) return mark;
  if (!room_code) return "ทั้งโครงการ";
  const room = data.rooms.find(
    (r) => r.room_code === room_code && r.floor_number === floor_number,
  );
  return `ชั้น ${floor_number} · ${room?.name ?? "ไม่พบห้องในรุ่นนี้"} (${room_code})`;
}

const cell = (text: string) => `"${text.replaceAll('"', '""')}"`;

/** One row for each missing answer, so the owner can send the list to the right person. */
export function missingCsv(data: ProfessionalInputs): string {
  const rows = [
    ["รหัส", "เรื่อง", "ผู้ให้ข้อมูล", "ตำแหน่ง", "ช่องที่ขาด", "หน่วย"],
  ];
  for (const group of data.groups) {
    const unit = new Map(group.fields.map((f) => [f.label, f.unit ?? ""]));
    const add = (place: string, labels: string[]) => {
      for (const label of labels)
        rows.push([
          group.code,
          group.title,
          group.provider,
          place,
          label,
          unit.get(label) ?? "",
        ]);
    };
    if (group.status === "MISSING")
      add(
        group.target_hint,
        group.fields.map((f) => f.label),
      );
    for (const record of group.records)
      add(placeOf(record, data), record.missing ?? []);
  }
  return "\ufeff" + rows.map((row) => row.map(cell).join(",")).join("\r\n");
}

function EntryForm({
  group,
  data,
  busy,
  onAdd,
}: {
  group: InputGroup;
  data: ProfessionalInputs;
  busy: boolean;
  onAdd: (record: InputRecord) => void;
}) {
  const [place, setPlace] = useState("");
  const [values, setValues] = useState<Record<string, string>>({});
  const [skipped, setSkipped] = useState("");
  const [source, setSource] = useState<Record<SourceKey, string>>({
    document: "",
    page: "",
    revision: "",
    issued_by: "",
    issued_on: "",
  });
  const [basis, setBasis] = useState("");

  const submit = () => {
    const [floor, ...code] = place.split("|");
    const filled = group.fields.flatMap((field) => {
      const text = values[field.key]?.trim();
      if (!text) return [];
      return [
        [
          field.key,
          field.unit
            ? { value: Number(text), unit: field.unit }
            : { value: text },
        ] as const,
      ];
    });
    onAdd({
      code: group.code,
      target:
        group.scope === "room"
          ? { floor_number: Number(floor), room_code: code.join("|") }
          : group.scope === "mark"
            ? { mark: place }
            : {},
      ...(skipped.trim()
        ? { not_applicable: skipped }
        : { values: Object.fromEntries(filled) }),
      source: { ...source, basis },
    });
  };

  return (
    <form
      aria-label={`เพิ่มข้อมูล ${group.code}`}
      onSubmit={(event) => {
        event.preventDefault();
        submit();
      }}
    >
      {group.scope === "room" && (
        <label>
          ห้อง
          <select
            required
            value={place}
            onChange={(e) => setPlace(e.target.value)}
          >
            <option value="">เลือกห้อง</option>
            {data.rooms.map((room) => (
              <option
                key={`${room.floor_number}|${room.room_code}`}
                value={`${room.floor_number}|${room.room_code}`}
              >
                ชั้น {room.floor_number} · {room.name} ({room.room_code})
              </option>
            ))}
          </select>
        </label>
      )}
      {group.scope === "mark" && (
        <label>
          {group.target_hint}
          <input
            required
            maxLength={300}
            value={place}
            onChange={(e) => setPlace(e.target.value)}
          />
        </label>
      )}
      {group.fields.map((field) => (
        <label key={field.key}>
          {field.label}
          {field.unit ? ` (${field.unit})` : ""}
          {field.choices ? (
            <select
              disabled={!!skipped.trim()}
              value={values[field.key] ?? ""}
              onChange={(e) =>
                setValues({ ...values, [field.key]: e.target.value })
              }
            >
              <option value="">ยังไม่ทราบ</option>
              {field.choices.map((choice) => (
                <option key={choice}>{choice}</option>
              ))}
            </select>
          ) : (
            <input
              type={field.unit ? "number" : "text"}
              step={field.unit ? "any" : undefined}
              min={field.low}
              max={field.high}
              maxLength={300}
              disabled={!!skipped.trim()}
              placeholder="ยังไม่ทราบ"
              value={values[field.key] ?? ""}
              onChange={(e) =>
                setValues({ ...values, [field.key]: e.target.value })
              }
            />
          )}
        </label>
      ))}
      <label>
        ไม่ใช้ข้อนี้ เพราะ
        <input
          maxLength={300}
          value={skipped}
          onChange={(e) => setSkipped(e.target.value)}
        />
      </label>
      <fieldset>
        <legend>แหล่งที่มา</legend>
        {(Object.keys(sourceLabels) as SourceKey[]).map((key) => (
          <label key={key}>
            {sourceLabels[key]}
            <input
              type={key === "issued_on" ? "date" : "text"}
              required={["document", "issued_by", "issued_on"].includes(key)}
              maxLength={300}
              value={source[key]}
              onChange={(e) => setSource({ ...source, [key]: e.target.value })}
            />
          </label>
        ))}
        <label>
          ที่มาของค่า
          <select
            required
            value={basis}
            onChange={(e) => setBasis(e.target.value)}
          >
            <option value="">เลือก</option>
            {Object.entries(data.bases).map(([key, label]) => (
              <option key={key} value={key}>
                {label}
              </option>
            ))}
          </select>
        </label>
      </fieldset>
      <button type="submit" disabled={busy}>
        บันทึกเป็นรุ่นข้อมูลใหม่
      </button>
    </form>
  );
}

/** Ask for, record and list the values that the software must not guess. */
export function ProfessionalInputsPanel({
  projectId,
  runId,
}: {
  projectId: string;
  runId: string;
}) {
  const [open, setOpen] = useState(false);
  const [saved, setSaved] = useState<{ id: string; version: number }>();
  const runSpec = useQuery({
    queryKey: ["run-spec", runId],
    enabled: open,
    queryFn: ({ signal }) => fetchRunSpecId(runId, signal),
    retry: false,
  });
  const specId = saved?.id ?? runSpec.data;
  const query = useQuery({
    queryKey: ["professional-inputs", projectId, specId],
    enabled: open && !!specId,
    queryFn: ({ signal }) =>
      fetchProfessionalInputs(projectId, specId!, signal),
    retry: false,
  });
  const save = useMutation({
    mutationFn: (records: InputRecord[]) =>
      saveProfessionalInputs(projectId, specId!, records),
    onSuccess: ({ id, version }) => setSaved({ id, version }),
  });
  const calculate = useMutation({
    mutationFn: () => createDesignRun(projectId, saved!.id),
  });
  const data = query.data;
  const failure = runSpec.error ?? query.error ?? save.error ?? calculate.error;
  const records = data?.groups.flatMap((g) => g.records) ?? [];
  const store = (next: InputRecord[]) =>
    save.mutate(next.map((record) => ({ ...record, missing: undefined })));
  const busy = save.isPending || calculate.isPending;
  const waiting = data?.groups.filter(
    (g) => g.status === "MISSING" || g.status === "PARTIAL",
  ).length;

  return (
    <details
      className="professional-inputs"
      onToggle={(event) => setOpen(event.currentTarget.open)}
    >
      <summary>ข้อมูลที่ต้องขอจากเจ้าของและผู้เชี่ยวชาญ</summary>
      <p>
        ระบบไม่เดาค่าเหล่านี้ ค่าที่กรอกเป็นข้อมูลที่ได้รับ ไม่ใช่การรับรองแบบ
        และไม่เปลี่ยนโหลด คาน หรือเสาเอง
      </p>
      {open && !data && !failure && <p role="status">กำลังโหลดรายการ…</p>}
      {failure && (
        <p role="alert">
          {failure instanceof Error ? failure.message : "ทำรายการไม่สำเร็จ"}
        </p>
      )}
      {data && (
        <>
          <p role="status">
            ยังขาด {waiting} จาก {data.groups.length} หัวข้อ · ข้อมูลรุ่น{" "}
            {data.version}
          </p>
          <a
            download="scaffold-missing-inputs.csv"
            href={`data:text/csv;charset=utf-8,${encodeURIComponent(missingCsv(data))}`}
          >
            ดาวน์โหลดรายการที่ขาด (CSV)
          </a>
          {!data.is_latest && (
            <p role="alert">
              นี่คือข้อมูลรุ่นเก่า เปิดดูได้อย่างเดียว ให้แก้ที่รุ่นล่าสุด
            </p>
          )}
          {saved && !calculate.isSuccess && (
            <p role="status">
              บันทึกข้อมูลรุ่น {saved.version} แล้ว เอกสารเดิมยังไม่เปลี่ยน{" "}
              <button
                type="button"
                disabled={busy}
                onClick={() => calculate.mutate()}
              >
                {calculate.isPending
                  ? "กำลังคำนวณทั้งหลัง…"
                  : "คำนวณรุ่นแบบใหม่"}
              </button>
            </p>
          )}
          {calculate.data && (
            <p role="status">
              ได้รุ่นแบบ {calculate.data.id.slice(0, 8).toUpperCase()} แล้ว{" "}
              <a
                href={`/projects/${projectId}/documents?run_id=${calculate.data.id}`}
              >
                เปิดเอกสารรุ่นใหม่
              </a>
            </p>
          )}
          {[...new Set(data.groups.map((g) => g.section))].map((section) => (
            <section key={section} aria-label={section}>
              <h3>{section}</h3>
              {data.groups
                .filter((g) => g.section === section)
                .map((group) => (
                  <details key={group.code}>
                    <summary>
                      {group.code} · {group.title}{" "}
                      <span data-status={group.status}>
                        {statuses[group.status]}
                      </span>
                    </summary>
                    <p>ผู้ให้ข้อมูล: {group.provider}</p>
                    <p>
                      {group.used_by
                        ? `ใช้ใน${group.used_by}`
                        : "เก็บไว้กับรุ่นแบบ ยังไม่นำไปคำนวณหรือวาดเอง"}
                    </p>
                    <ul>
                      {group.records.map((record) => {
                        const place = placeOf(record, data);
                        return (
                          <li key={place}>
                            <strong>{place}</strong>{" "}
                            {record.not_applicable
                              ? `ไม่ใช้ · ${record.not_applicable}`
                              : group.fields
                                  .filter((f) => record.values?.[f.key])
                                  .map(
                                    (f) =>
                                      `${f.label} ${record.values![f.key]!.value} ${f.unit ?? ""}`,
                                  )
                                  .join(" · ")}
                            <small>
                              {record.source.document} ·{" "}
                              {record.source.issued_by} ·{" "}
                              {record.source.issued_on} ·{" "}
                              {data.bases[record.source.basis]}
                              {record.missing?.length
                                ? ` · ยังขาด ${record.missing.join(", ")}`
                                : ""}
                            </small>
                            {data.is_latest && (
                              <button
                                type="button"
                                disabled={busy}
                                aria-label={`ลบ ${group.code} ${place}`}
                                onClick={() =>
                                  store(records.filter((r) => r !== record))
                                }
                              >
                                ลบในรุ่นถัดไป
                              </button>
                            )}
                          </li>
                        );
                      })}
                    </ul>
                    {data.is_latest && (
                      <EntryForm
                        key={`${specId}-${group.records.length}`}
                        group={group}
                        data={data}
                        busy={busy}
                        onAdd={(record) => store([...records, record])}
                      />
                    )}
                  </details>
                ))}
            </section>
          ))}
        </>
      )}
    </details>
  );
}
