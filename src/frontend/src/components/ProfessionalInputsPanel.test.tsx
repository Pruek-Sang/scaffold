import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import {
  act,
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, it, vi } from "vitest";
import * as api from "../services/scaffoldApi";
import { missingCsv, ProfessionalInputsPanel } from "./ProfessionalInputsPanel";

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

const data = (isLatest = true, specId = "spec-1"): api.ProfessionalInputs => ({
  spec_id: specId,
  version: 3,
  is_latest: isLatest,
  bases: { DESIGN: "ค่าออกแบบ", MEASURED: "ค่าวัดจริง" },
  rooms: [{ floor_number: 2, room_code: "BATH-03", name: "Bathroom 3" }],
  groups: [
    {
      code: "P04",
      section: "สุขาภิบาล",
      title: "พื้นเปียก",
      provider: "สถาปนิก",
      scope: "room",
      target_hint: "",
      used_by: "PIPE-LAYOUT",
      status: "MISSING",
      records: [],
      fields: [
        {
          key: "slab_drop_mm",
          label: "ลดพื้น",
          unit: "มม.",
          low: 0,
          high: 600,
        },
        { key: "layer1_material", label: "ชั้นที่ 1" },
      ],
    },
    {
      code: "S02",
      section: "โครงสร้าง",
      title: "เกณฑ์",
      provider: "วิศวกรโครงสร้าง",
      scope: "project",
      target_hint: "",
      used_by: null,
      status: "PARTIAL",
      fields: [{ key: "cover_mm", label: "ระยะหุ้ม", unit: "มม." }],
      records: [
        {
          code: "S02",
          target: {},
          values: {},
          missing: ["ระยะหุ้ม"],
          source: {
            document: "รายการคำนวณ",
            issued_by: "วิศวกร",
            issued_on: "2026-12-01",
            basis: "DESIGN",
          },
        },
      ],
    },
  ],
});

const panelOf = (client: QueryClient, projectId: string, runId: string) => (
  <QueryClientProvider client={client}>
    <ProfessionalInputsPanel projectId={projectId} runId={runId} />
  </QueryClientProvider>
);

async function unfold() {
  // jsdom does not send the toggle event by itself.
  const panel = document.querySelector<HTMLDetailsElement>("details")!;
  panel.open = true;
  panel.dispatchEvent(new Event("toggle"));
  await screen.findByText(/ยังขาด 2 จาก 2 หัวข้อ/);
}

async function openPanel(
  isLatest = true,
  client = new QueryClient(),
  region: api.RunSource["region"] = "none",
) {
  vi.spyOn(api, "fetchRunSource").mockResolvedValue({
    specId: "spec-1",
    region,
  });
  vi.spyOn(api, "fetchProfessionalInputs").mockImplementation(
    async (_project, specId) => data(isLatest, specId),
  );
  const user = userEvent.setup();
  const view = render(panelOf(client, "p", "run-1"));
  expect(api.fetchRunSource).not.toHaveBeenCalled();
  await unfold();
  return Object.assign(user, { view });
}

const conflict = (code: string) =>
  new api.ApiError("Open the current revision.", 409, code);
const finished = { id: "abcdef12-0" } as api.DesignRunResponse;
const calculateButton = () =>
  screen.findByRole<HTMLButtonElement>("button", {
    hidden: true,
    name: "คำนวณรุ่นแบบใหม่",
  });
const deleteButton = () =>
  screen.getByRole<HTMLButtonElement>("button", {
    hidden: true,
    name: /^ลบ S02/,
  });
const entryForm = () => screen.getByRole("form", { hidden: true, name: /P04/ });
const slabDrop = () =>
  within(entryForm()).getByLabelText<HTMLInputElement>("ลดพื้น (มม.)");
const currentCanvas = () => screen.queryByText(/เปิด Canvas รุ่นปัจจุบัน/);

/** Like the server: a replaced version stays old and refuses every new save. */
function serveVersions(regions: Record<string, api.DraftRegion> = {}) {
  const old = new Set<string>();
  let next = 2;
  vi.spyOn(api, "fetchRunSource").mockImplementation(async (runId) => ({
    specId: runId.replace("run", "spec"),
    region: regions[runId] ?? "none",
  }));
  const read = vi.spyOn(api, "fetchProfessionalInputs");
  read.mockImplementation(async (_project, specId) =>
    data(!old.has(specId), specId),
  );
  const save = vi.spyOn(api, "saveProfessionalInputs");
  save.mockImplementation(async (_project, specId) => {
    if (old.has(specId)) throw conflict("E409002");
    old.add(specId);
    const id = next++;
    return { id: `spec-${id}`, version: id + 2 } as api.ProjectSpecRead;
  });
  return { save, read, replace: (specId: string) => old.add(specId) };
}

async function saveOnce(user: ReturnType<typeof userEvent.setup>) {
  await waitFor(() => expect(deleteButton().disabled).toBe(false));
  await user.click(deleteButton());
}

/** The typed value can still be copied, but nothing goes to the old version. */
async function expectLocked(
  user: ReturnType<typeof userEvent.setup>,
  save: ReturnType<typeof serveVersions>["save"],
) {
  const sent = save.mock.calls.length;
  expect(slabDrop().value).toBe("75");
  expect(slabDrop().disabled).toBe(false);
  const submit = within(entryForm()).getByRole<HTMLButtonElement>("button", {
    hidden: true,
  });
  expect(submit.disabled).toBe(true);
  expect(deleteButton().disabled).toBe(true);
  await user.click(submit);
  await user.click(deleteButton());
  await user.type(slabDrop(), "{Enter}");
  // This event also passes the checks of the browser.
  fireEvent.submit(entryForm());
  expect(save).toHaveBeenCalledTimes(sent);
}

/** Reads the open version again and waits until the page shows the answer. */
async function readAgain(
  client: QueryClient,
  read: ReturnType<typeof serveVersions>["read"],
) {
  await act(async () => {
    await client.invalidateQueries({ queryKey: ["professional-inputs"] });
    await new Promise((resolve) => setTimeout(resolve, 0));
  });
  const answer = await read.mock.results.at(-1)!.value;
  expect(answer.is_latest).toBe(false);
}

it("sends a value with its unit, room and source, then offers a new run", async () => {
  const user = await openPanel();
  const save = vi.spyOn(api, "saveProfessionalInputs").mockResolvedValue({
    id: "spec-2",
    version: 4,
  } as api.ProjectSpecRead);
  const run = vi
    .spyOn(api, "createDesignRun")
    .mockResolvedValue({ id: "abcdef12-0" } as api.DesignRunResponse);
  const form = within(screen.getByRole("form", { hidden: true, name: /P04/ }));
  await user.selectOptions(form.getByLabelText("ห้อง"), "2|BATH-03");
  await user.type(form.getByLabelText("ลดพื้น (มม.)"), "50");
  await user.type(form.getByLabelText("ชื่อเอกสาร"), "แบบ A");
  await user.type(form.getByLabelText("ผู้ให้ข้อมูล"), "สถาปนิก");
  await user.type(form.getByLabelText("วันที่ออก"), "2026-12-24");
  await user.selectOptions(form.getByLabelText("ที่มาของค่า"), "DESIGN");
  await user.click(form.getByRole("button", { hidden: true }));
  const records = save.mock.calls[0]![2];
  expect(save.mock.calls[0]!.slice(0, 2)).toEqual(["p", "spec-1"]);
  // The other answers stay, without the field that only the server writes.
  expect(records[0]!.missing).toBeUndefined();
  expect(records[1]).toMatchObject({
    code: "P04",
    target: { floor_number: 2, room_code: "BATH-03" },
    values: { slab_drop_mm: { value: 50, unit: "มม." } },
    source: { document: "แบบ A", basis: "DESIGN" },
  });
  expect(records[1]!.values).not.toHaveProperty("layer1_material");
  await user.click(
    await screen.findByRole("button", {
      hidden: true,
      name: "คำนวณรุ่นแบบใหม่",
    }),
  );
  expect(run).toHaveBeenCalledWith("p", "spec-2");
  const link = await screen.findByText("เปิดเอกสารรุ่นใหม่");
  expect(link.getAttribute("href")).toBe(
    "/projects/p/documents?run_id=abcdef12-0",
  );
});

it("locks a replaced version but keeps what was typed", async () => {
  const client = new QueryClient();
  const user = await openPanel(true, client);
  const { save, read, replace } = serveVersions();
  const opened = vi.spyOn(window, "open").mockReturnValue(null);
  const run = vi
    .spyOn(api, "createDesignRun")
    .mockRejectedValue(conflict("SPEC_REVISION_SUPERSEDED"));
  await saveOnce(user);
  await calculateButton();
  await user.type(slabDrop(), "75");
  replace("spec-2");
  await user.click(await calculateButton());

  const alert = await screen.findByText(/มีรุ่นที่ใหม่กว่าแทนรุ่นนี้แล้ว/);
  expect(alert.textContent).toContain("ข้อมูลรุ่น 4 ที่บันทึกแล้วยังเก็บอยู่");
  expect(screen.getAllByRole("alert", { hidden: true })).toEqual([alert]);
  // The page only offers the current plan. Without run_id, Canvas picks it.
  const link = currentCanvas()!;
  expect(link.getAttribute("href")).toBe("/projects/p/canvas");
  expect(link.getAttribute("target")).toBe("_blank");
  expect(opened).not.toHaveBeenCalled();
  await expectLocked(user, save);
  expect((await calculateButton()).disabled).toBe(true);
  await user.click(await calculateButton());
  expect(run).toHaveBeenCalledTimes(1);

  await readAgain(client, read);
  await expectLocked(user, save);
  expect((await calculateButton()).disabled).toBe(true);
  expect(screen.queryByText(/นี่คือข้อมูลรุ่นเก่า/)).toBeNull();
});

it("locks a saved version that a new read finds replaced", async () => {
  const client = new QueryClient();
  const user = await openPanel(true, client);
  const { save, read, replace } = serveVersions();
  const run = vi.spyOn(api, "createDesignRun").mockResolvedValue(finished);
  await saveOnce(user);
  await calculateButton();
  await user.type(slabDrop(), "75");
  replace("spec-2");
  await readAgain(client, read);
  await screen.findByText(/มีรุ่นที่ใหม่กว่าแทนรุ่นนี้แล้ว/);
  await expectLocked(user, save);
  expect((await calculateButton()).disabled).toBe(true);
  await user.click(await calculateButton());
  expect(run).not.toHaveBeenCalled();
});

it("keeps typed values after a refused first save until a new run opens", async () => {
  const client = new QueryClient();
  const user = await openPanel(true, client);
  const { save, read, replace } = serveVersions();
  const run = vi.spyOn(api, "createDesignRun").mockResolvedValue(finished);
  await user.type(slabDrop(), "75");
  replace("spec-1");
  await saveOnce(user);
  await screen.findByText(/มีรุ่นที่ใหม่กว่าแทนรุ่นนี้แล้ว/);
  expect(screen.queryByText("Open the current revision.")).toBeNull();
  expect(currentCanvas()).not.toBeNull();
  await expectLocked(user, save);
  await readAgain(client, read);
  await expectLocked(user, save);
  expect(screen.queryByText(/นี่คือข้อมูลรุ่นเก่า/)).toBeNull();
  expect(save).toHaveBeenCalledTimes(1);

  // The run of the current version can be edited and calculated again.
  user.view.rerender(panelOf(client, "p", "run-9"));
  await unfold();
  await waitFor(() => expect(deleteButton().disabled).toBe(false));
  expect(currentCanvas()).toBeNull();
  expect(slabDrop().value).toBe("");
  await saveOnce(user);
  expect(save.mock.calls.at(-1)!.slice(0, 2)).toEqual(["p", "spec-9"]);
  await user.click(await calculateButton());
  expect(run).toHaveBeenCalledWith("p", "spec-2");
  await screen.findByText("เปิดเอกสารรุ่นใหม่");
});

it("lets the same version run again after the plan changed", async () => {
  const user = await openPanel();
  serveVersions();
  const run = vi
    .spyOn(api, "createDesignRun")
    .mockRejectedValueOnce(conflict("PLAN_CHANGED_DURING_RUN"))
    .mockResolvedValue(finished);
  await saveOnce(user);
  await calculateButton();
  await user.type(slabDrop(), "75");
  await user.click(await calculateButton());
  const alert = await screen.findByText(/ผังเปลี่ยนระหว่างคำนวณ/);
  expect(screen.getAllByRole("alert", { hidden: true })).toEqual([alert]);
  expect(currentCanvas()!.getAttribute("href")).toBe("/projects/p/canvas");
  expect(deleteButton().disabled).toBe(false);
  await user.click(await calculateButton());
  expect(run).toHaveBeenCalledTimes(2);
  expect(run).toHaveBeenLastCalledWith("p", "spec-2");
  await screen.findByText("เปิดเอกสารรุ่นใหม่");
  expect(currentCanvas()).toBeNull();
  expect(slabDrop().value).toBe("75");
});

it("keeps the region of the source run through a retry and a second save", async () => {
  const user = await openPanel(true, new QueryClient(), "north");
  serveVersions({ "run-1": "north" });
  const run = vi
    .spyOn(api, "createDesignRun")
    .mockRejectedValueOnce(conflict("PLAN_CHANGED_DURING_RUN"))
    .mockResolvedValue(finished);
  await saveOnce(user);
  await user.click(await calculateButton());
  await screen.findByText(/ผังเปลี่ยนระหว่างคำนวณ/);
  await user.click(await calculateButton());
  await screen.findByText("เปิดเอกสารรุ่นใหม่");
  await saveOnce(user);
  await user.click(await calculateButton());
  expect(run.mock.calls).toEqual([
    ["p", "spec-2", "north"],
    ["p", "spec-2", "north"],
    ["p", "spec-3", "north"],
  ]);
});

it("takes the region of the run that is open, not of the one before", async () => {
  const client = new QueryClient();
  const user = await openPanel(true, client, "north");
  serveVersions({ "run-1": "north", "run-9": "south" });
  const run = vi.spyOn(api, "createDesignRun").mockResolvedValue(finished);
  user.view.rerender(panelOf(client, "p", "run-9"));
  await unfold();
  await saveOnce(user);
  await user.click(await calculateButton());
  expect(run.mock.calls).toEqual([["p", "spec-2", "south"]]);
});

it("sends nothing when the region of the run cannot be confirmed", async () => {
  const user = await openPanel(true, new QueryClient(), "invalid");
  const save = vi.spyOn(api, "saveProfessionalInputs");
  const run = vi.spyOn(api, "createDesignRun");
  await screen.findByText(/ยืนยันภูมิภาคของรุ่นแบบนี้ไม่ได้/);
  await user.type(slabDrop(), "75");
  await expectLocked(user, save);
  expect(save).not.toHaveBeenCalled();
  expect(run).not.toHaveBeenCalled();
});

it("shows any other failure as before and lets the same version run again", async () => {
  const user = await openPanel();
  serveVersions();
  const run = vi
    .spyOn(api, "createDesignRun")
    .mockRejectedValueOnce(new api.ApiError("พื้นที่ไม่พอ", 409, "OTHER"))
    .mockResolvedValue(finished);
  await saveOnce(user);
  await user.click(await calculateButton());
  await screen.findByText("พื้นที่ไม่พอ");
  expect(currentCanvas()).toBeNull();
  await user.click(await calculateButton());
  expect(run).toHaveBeenCalledTimes(2);
  await screen.findByText("เปิดเอกสารรุ่นใหม่");
  expect(screen.queryByText("พื้นที่ไม่พอ")).toBeNull();
  // Another version saved after a finished run can be calculated too.
  await saveOnce(user);
  await user.click(await calculateButton());
  expect(run).toHaveBeenLastCalledWith("p", "spec-3");
});

it.each([
  ["run", "p", "run-9"],
  ["project", "p-2", "run-1"],
])("shows no answer of another %s", async (what, projectId, runId) => {
  const client = new QueryClient();
  const user = await openPanel(true, client);
  serveVersions();
  const answers: ((error: Error) => void)[] = [];
  vi.spyOn(api, "createDesignRun")
    .mockRejectedValueOnce(conflict("SPEC_REVISION_SUPERSEDED"))
    .mockImplementation(
      () => new Promise((_resolve, reject) => answers.push(reject)),
    );
  await saveOnce(user);
  await user.click(await calculateButton());
  await screen.findByText(/มีรุ่นที่ใหม่กว่าแทนรุ่นนี้แล้ว/);

  user.view.rerender(panelOf(client, projectId, runId));
  await unfold();
  expect(screen.queryByText(/มีรุ่นที่ใหม่กว่าแทนรุ่นนี้แล้ว/)).toBeNull();
  expect(screen.queryByText(/บันทึกข้อมูลรุ่น/)).toBeNull();
  expect(currentCanvas()).toBeNull();
  if (what === "project") return;

  // An answer that arrives after the page moved on stays away as well.
  await saveOnce(user);
  await user.click(await calculateButton());
  await waitFor(() => expect(answers).toHaveLength(1));
  user.view.rerender(panelOf(client, "p", "run-1"));
  await unfold();
  // The first version was replaced by a save, so it now opens read-only.
  await screen.findByText(/นี่คือข้อมูลรุ่นเก่า/);
  await act(async () => answers[0]!(conflict("PLAN_CHANGED_DURING_RUN")));
  expect(screen.queryByText(/ผังเปลี่ยนระหว่างคำนวณ/)).toBeNull();
  expect(screen.queryByRole("form", { hidden: true })).toBeNull();
  expect(currentCanvas()).toBeNull();
});

it("keeps an older version read-only and says what no drawing uses", async () => {
  await openPanel(false);
  expect(screen.queryByRole("form", { hidden: true })).toBeNull();
  expect(screen.getByText(/นี่คือข้อมูลรุ่นเก่า/)).toBeTruthy();
  expect(screen.getByText(/ยังไม่นำไปคำนวณหรือวาดเอง/)).toBeTruthy();
});

it("lists every missing answer with its unit and the person to ask", () => {
  const rows = missingCsv(data()).split("\r\n");
  expect(rows).toHaveLength(4);
  expect(rows[1]).toBe('"P04","พื้นเปียก","สถาปนิก","","ลดพื้น","มม."');
  expect(rows[3]).toContain('"ทั้งโครงการ","ระยะหุ้ม","มม."');
});
