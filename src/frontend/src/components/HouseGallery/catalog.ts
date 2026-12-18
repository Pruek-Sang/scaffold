import { useQuery } from "@tanstack/react-query";

export interface HouseView {
  view_id: string;
  order_number: number;
  label_th: string;
  role: "exterior" | "roof" | "floor_1" | "floor_2";
  image_public_url: string;
  repo_image_path: string;
  image_sha256: string;
  image_size_bytes: number;
  image_dimensions_px: { width: number; height: number };
}

export interface HouseCapabilities {
  pilot_layout_supported: boolean;
  bounded_relayout_supported: boolean;
  interior_review_supported: boolean;
  assumed_open_terrace_matches_carport: boolean;
  multi_view_pack: boolean;
  roof_geometry_mode: string;
}

export interface House {
  archetype_id: string;
  version: string;
  name_th: string;
  style_family: string;
  storeys: number;
  image_public_url: string;
  image_sha256?: string;
  visual_reference_status: "CONCEPT_REFERENCE_ONLY";
  assumptions_status?: string;
  default_view_id?: string;
  view_grid_order?: number[][];
  views?: HouseView[];
  capabilities?: HouseCapabilities;
  observed_visual_traits: { primary_roof_form: string };
  inferred_engineering_defaults: {
    min_lot_m: { width: number; depth: number; area_sqw: number };
    target_usable_area_m2: number;
    bedrooms: number;
    bathrooms: number;
    parking_count: number;
  };
  area_review: { status: string };
}

export interface HouseCatalog {
  catalog_version: string;
  legacy_v1_catalog_version?: string;
  expected_archetype_count?: number;
  optional_unrendered_slots?: Array<{ archetype_id: string }>;
  archetypes: House[];
}

const SUPPORTED_CATALOG_VERSIONS = new Set(["1.0.1", "2.0.0"]);
const VIEW_ROLES = new Set(["exterior", "roof", "floor_1", "floor_2"]);
const SHA256_PATTERN = /^[0-9a-f]{64}$/;
const VIEW_ID_PATTERN = /^\d{2}$/;

function validateViews(house: House, id: string) {
  const isMultiView = house.capabilities?.multi_view_pack === true;
  if (!isMultiView) {
    if (house.views !== undefined) {
      throw new Error("แบบบ้านมุมเดี่ยวไม่รองรับรายการมุมภาพย่อย");
    }
    return;
  }
  if (!Array.isArray(house.views) || house.views.length === 0) {
    throw new Error("ชุดภาพหลายมุมต้องมีรายการมุมภาพอย่างน้อย 1 มุม");
  }
  const seenIds = new Set<string>();
  const seenOrders = new Set<number>();
  const byId = new Map<string, HouseView>();
  for (const view of house.views) {
    if (
      typeof view?.view_id !== "string" ||
      !VIEW_ID_PATTERN.test(view.view_id) ||
      !Number.isInteger(view.order_number) ||
      view.order_number < 1 ||
      view.view_id !== String(view.order_number).padStart(2, "0") ||
      seenIds.has(view.view_id) ||
      seenOrders.has(view.order_number) ||
      typeof view.label_th !== "string" ||
      !view.label_th.trim() ||
      !VIEW_ROLES.has(view.role) ||
      typeof view.image_public_url !== "string" ||
      !view.image_public_url.startsWith(`/archetypes/v2/${id}/`) ||
      view.image_public_url.includes("..") ||
      typeof view.image_sha256 !== "string" ||
      !SHA256_PATTERN.test(view.image_sha256) ||
      !Number.isInteger(view.image_size_bytes) ||
      view.image_size_bytes <= 0 ||
      !Number.isInteger(view.image_dimensions_px?.width) ||
      view.image_dimensions_px.width <= 0 ||
      !Number.isInteger(view.image_dimensions_px?.height) ||
      view.image_dimensions_px.height <= 0
    ) {
      throw new Error("ข้อมูลมุมภาพและแฮชไม่ครบหรือไม่ถูกต้อง");
    }
    seenIds.add(view.view_id);
    seenOrders.add(view.order_number);
    byId.set(view.view_id, view);
  }
  const defaultView =
    typeof house.default_view_id === "string"
      ? byId.get(house.default_view_id)
      : undefined;
  if (
    !defaultView ||
    house.image_public_url !== defaultView.image_public_url ||
    (house.image_sha256 !== undefined &&
      house.image_sha256 !== defaultView.image_sha256)
  ) {
    throw new Error("ภาพปกไม่ตรงกับมุมภาพเริ่มต้นของแบบบ้าน");
  }
  if (house.view_grid_order !== undefined) {
    if (
      !Array.isArray(house.view_grid_order) ||
      !house.view_grid_order.every(
        (row) => Array.isArray(row) && row.every((n) => Number.isInteger(n)),
      )
    ) {
      throw new Error("ลำดับตารางมุมภาพไม่ถูกต้อง");
    }
    const flat = house.view_grid_order.flat();
    if (
      flat.length !== seenOrders.size ||
      new Set(flat).size !== seenOrders.size ||
      !flat.every((n) => seenOrders.has(n))
    ) {
      throw new Error("ลำดับตารางมุมภาพไม่ครบตามจำนวนมุม");
    }
  }
}

export function houseView(
  house: House,
  viewId?: string | null,
): HouseView | undefined {
  if (!house.views?.length) return undefined;
  const target = viewId ?? house.default_view_id;
  if (!target) return undefined;
  return house.views.find((view) => view.view_id === target);
}

export function orderedViews(house: House): HouseView[] {
  if (!house.views?.length) return [];
  const byOrder = new Map(house.views.map((v) => [v.order_number, v]));
  if (house.view_grid_order?.length) {
    return house.view_grid_order
      .flat()
      .map((num) => byOrder.get(num))
      .filter((v): v is HouseView => Boolean(v));
  }
  return [...house.views].sort((a, b) => a.order_number - b.order_number);
}

export function parseCatalog(value: unknown): HouseCatalog {
  const data = value as HouseCatalog;
  const ids = new Set<string>();
  const catalogVersion = data?.catalog_version;
  const expectedCount =
    typeof data?.expected_archetype_count === "number"
      ? data.expected_archetype_count
      : catalogVersion === "1.0.1"
        ? 12
        : 0;
  if (
    typeof catalogVersion !== "string" ||
    !SUPPORTED_CATALOG_VERSIONS.has(catalogVersion) ||
    !Array.isArray(data.archetypes) ||
    !Number.isInteger(expectedCount) ||
    expectedCount <= 0 ||
    data.archetypes.length !== expectedCount
  ) {
    throw new Error("ไม่พบคลังแบบบ้านรุ่นที่รองรับหรือจำนวนไม่ครบตามทะเบียน");
  }
  const allowedHouseVersions = new Set<string>([catalogVersion]);
  if (
    typeof data.legacy_v1_catalog_version === "string" &&
    SUPPORTED_CATALOG_VERSIONS.has(data.legacy_v1_catalog_version)
  ) {
    allowedHouseVersions.add(data.legacy_v1_catalog_version);
  }
  const pendingIds = new Set<string>(["SC-2F-COMPACT"]);
  if (Array.isArray(data.optional_unrendered_slots)) {
    for (const slot of data.optional_unrendered_slots) {
      if (typeof slot?.archetype_id === "string") {
        pendingIds.add(slot.archetype_id);
      }
    }
  }
  for (const house of data.archetypes) {
    const id = house?.archetype_id;
    const specs = house?.inferred_engineering_defaults;
    const lot = specs?.min_lot_m;
    const expectedV1Url = `/archetypes/v1/${id}.jpg`;
    const validImageUrl =
      house?.version === "1.0.1"
        ? house.image_public_url === expectedV1Url
        : typeof house?.image_public_url === "string" &&
          house.image_public_url.startsWith(`/archetypes/v2/${id}/`) &&
          !house.image_public_url.includes("..");
    if (
      !/^SC-[12]F-[A-Z]+$/.test(id) ||
      pendingIds.has(id) ||
      ids.has(id) ||
      !allowedHouseVersions.has(house.version) ||
      house.visual_reference_status !== "CONCEPT_REFERENCE_ONLY" ||
      !validImageUrl ||
      ![
        house.name_th,
        house.style_family,
        house.observed_visual_traits?.primary_roof_form,
        house.area_review?.status,
      ].every((s) => typeof s === "string" && s.trim()) ||
      ![1, 2].includes(house.storeys) ||
      ![
        lot?.width,
        lot?.depth,
        lot?.area_sqw,
        specs?.target_usable_area_m2,
      ].every((n) => Number.isFinite(n) && n > 0) ||
      ![specs?.bedrooms, specs?.bathrooms, specs?.parking_count].every(
        (n) => Number.isInteger(n) && n >= 0,
      )
    )
      throw new Error("ข้อมูลแบบบ้านไม่ครบหรือรุ่นไม่ตรงกับคลัง");
    validateViews(house, id);
    ids.add(id);
  }
  return data;
}

export function useHouseCatalog() {
  return useQuery({
    queryKey: ["houses", "manifest", "v2"],
    queryFn: async ({ signal }) => {
      const response = await fetch("/archetypes/v2/manifest.json", {
        signal,
        cache: "no-cache",
      });
      if (!response.ok) throw new Error("โหลดคลังแบบบ้านไม่ได้");
      return parseCatalog(await response.json());
    },
    retry: false,
    staleTime: 60_000,
  });
}

const styles: Record<string, string> = {
  minimal_muji: "มินิมอลมูจิ",
  nordic_gable: "นอร์ดิกจั่วคู่",
  contemporary_hip: "ร่วมสมัยปั้นหยา",
  modern_box: "โมเดิร์นทรงกล่อง",
  modern_tropical: "โมเดิร์นทรอปิคอล",
  modern_courtyard: "คอร์ตยาร์ด",
  nordic_loft: "นอร์ดิกลอฟท์",
  resort_split_hip: "รีสอร์ทเล่นระดับ",
  modern_contemporary: "โมเดิร์นร่วมสมัย",
  modern_shed: "โมเดิร์นเพิงหมาแหงน",
  modern_gable_box: "โมเดิร์นจั่ว",
  kaze_fold_modern: "โมเดิร์นหลังคาพับ",
};

export function roof(house: House) {
  const form = house.observed_visual_traits.primary_roof_form;
  if (form.includes("folded")) return "พับเฉียงและดาดฟ้า";
  if (form.includes("gable")) return "จั่ว";
  if (form.includes("hip")) return "ปั้นหยา";
  if (form.includes("mono_pitch")) return "เพิงหมาแหงน";
  if (form.includes("flat_parapet")) return "ดาดฟ้า";
  return form;
}

export const filters = [
  { label: "จำนวนชั้น", read: (h: House) => h.storeys },
  {
    label: "สไตล์",
    read: (h: House) => styles[h.style_family] ?? h.style_family,
  },
  { label: "หลังคา", read: roof },
  {
    label: "ห้องนอน",
    read: (h: House) => h.inferred_engineering_defaults.bedrooms,
  },
  {
    label: "ที่จอดรถ",
    read: (h: House) => h.inferred_engineering_defaults.parking_count,
  },
  {
    label: "ที่ดินไม่เกิน (ตร.ว.)",
    read: (h: House) => h.inferred_engineering_defaults.min_lot_m.area_sqw,
    max: true,
  },
  {
    label: "เป้าหมายไม่เกิน (ตร.ม.)",
    read: (h: House) => h.inferred_engineering_defaults.target_usable_area_m2,
    max: true,
  },
];

export function matches(house: House, choices: Record<string, string>) {
  return filters.every(({ label, read, max }) => {
    const selected = choices[label];
    return (
      !selected ||
      (max
        ? Number(read(house)) <= Number(selected)
        : String(read(house)) === selected)
    );
  });
}
