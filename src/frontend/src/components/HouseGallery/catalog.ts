import { useQuery } from "@tanstack/react-query";

export interface House {
  archetype_id: string;
  version: string;
  name_th: string;
  style_family: string;
  storeys: number;
  image_public_url: string;
  visual_reference_status: "CONCEPT_REFERENCE_ONLY";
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
  archetypes: House[];
}

export function parseCatalog(value: unknown): HouseCatalog {
  const data = value as HouseCatalog;
  const ids = new Set<string>();
  if (
    data?.catalog_version !== "1.0.1" ||
    !Array.isArray(data.archetypes) ||
    data.archetypes.length !== 12
  ) {
    throw new Error("ไม่พบคลังแบบบ้านรุ่นที่รองรับครบ 12 แบบ");
  }
  for (const house of data.archetypes) {
    const id = house?.archetype_id;
    const specs = house?.inferred_engineering_defaults;
    const lot = specs?.min_lot_m;
    if (
      !/^SC-[12]F-[A-Z]+$/.test(id) ||
      id === "SC-2F-COMPACT" ||
      ids.has(id) ||
      house.version !== data.catalog_version ||
      house.visual_reference_status !== "CONCEPT_REFERENCE_ONLY" ||
      house.image_public_url !== `/archetypes/v1/${id}.jpg` ||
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
    ids.add(id);
  }
  return data;
}

export function useHouseCatalog() {
  return useQuery({
    queryKey: ["houses", "manifest", "v1"],
    queryFn: async ({ signal }) => {
      const response = await fetch("/archetypes/v1/manifest.json", {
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
};

export function roof(house: House) {
  const form = house.observed_visual_traits.primary_roof_form;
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
