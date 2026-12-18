import {
  houseView,
  type House,
  type HouseCatalog,
  type HouseView,
} from "./catalog";

export interface SelectedHouseReference {
  archetype_id: string;
  catalog_version: string;
  selected_view_id?: string;
}

export interface ResolvedHouseDraft {
  house: House;
  view?: HouseView;
}

const ALLOWED_DRAFT_KEYS = new Set([
  "archetype_id",
  "catalog_version",
  "visual_reference_status",
  "selected_view_id",
]);
const VIEW_ID_PATTERN = /^\d{2}$/;

// A tab-local reference only. No conversation, prompt, image bytes or design input.
export function houseDraftKey(owner: string, project: string) {
  return "scaffold.house.v1." + JSON.stringify([owner, project]);
}

export function storeHouse(
  key: string,
  house: House | null,
  viewId?: string | null,
) {
  if (!house) {
    sessionStorage.removeItem(key);
    return null;
  }
  const payload: Record<string, string> = {
    archetype_id: house.archetype_id,
    catalog_version: house.version,
    visual_reference_status: house.visual_reference_status,
  };
  if (house.views?.length) {
    const view = houseView(house, viewId ?? house.default_view_id);
    if (!view) {
      throw new Error("ไม่พบมุมภาพที่เลือกในแบบบ้านนี้");
    }
    payload.selected_view_id = view.view_id;
  } else if (viewId) {
    throw new Error("แบบบ้านนี้ไม่รองรับการเลือกมุมภาพย่อย");
  }
  const value = JSON.stringify(payload);
  sessionStorage.setItem(key, value);
  return value;
}

function parseDraftObject(raw: string): Record<string, unknown> | null {
  const parsed: unknown = JSON.parse(raw);
  if (typeof parsed !== "object" || parsed === null || Array.isArray(parsed)) {
    return null;
  }
  const obj = parsed as Record<string, unknown>;
  if (!Object.keys(obj).every((k) => ALLOWED_DRAFT_KEYS.has(k))) {
    return null;
  }
  return obj;
}

export function selectedReference(
  owner: string | undefined,
  project: string,
): SelectedHouseReference | null {
  if (!owner) return null;
  let raw;
  try {
    raw = sessionStorage.getItem(houseDraftKey(owner, project));
  } catch {
    return null;
  }
  if (raw === null) return null;
  const draft = parseDraftObject(raw);
  if (
    !draft ||
    draft.visual_reference_status !== "CONCEPT_REFERENCE_ONLY" ||
    typeof draft.archetype_id !== "string" ||
    !draft.archetype_id.trim() ||
    typeof draft.catalog_version !== "string" ||
    !draft.catalog_version.trim() ||
    (draft.selected_view_id !== undefined &&
      (typeof draft.selected_view_id !== "string" ||
        !VIEW_ID_PATTERN.test(draft.selected_view_id)))
  )
    throw new Error("กรุณาล้างภาพหรือเลือกภาพใหม่");
  const result: SelectedHouseReference = {
    archetype_id: draft.archetype_id,
    catalog_version: draft.catalog_version,
  };
  if (typeof draft.selected_view_id === "string") {
    result.selected_view_id = draft.selected_view_id;
  }
  return result;
}

export function resolveHouseDraft(
  raw: string,
  catalog: HouseCatalog,
): ResolvedHouseDraft | undefined {
  try {
    const draft = parseDraftObject(raw);
    if (
      !draft ||
      draft.visual_reference_status !== "CONCEPT_REFERENCE_ONLY" ||
      typeof draft.archetype_id !== "string" ||
      typeof draft.catalog_version !== "string"
    ) {
      return undefined;
    }
    const house = catalog.archetypes.find(
      (item) => item.archetype_id === draft.archetype_id,
    );
    if (!house || house.version !== draft.catalog_version) {
      return undefined;
    }
    if (draft.selected_view_id !== undefined) {
      if (
        typeof draft.selected_view_id !== "string" ||
        !VIEW_ID_PATTERN.test(draft.selected_view_id) ||
        !house.views?.length
      ) {
        return undefined;
      }
      const view = houseView(house, draft.selected_view_id);
      if (!view) return undefined;
      return { house, view };
    }
    if (house.views?.length) {
      const view = houseView(house, house.default_view_id);
      if (!view) return undefined;
      return { house, view };
    }
    return { house };
  } catch {
    /* Treat corrupted drafts as unavailable, never infer a replacement. */
  }
  return undefined;
}

export function resolveHouse(raw: string, catalog: HouseCatalog) {
  return resolveHouseDraft(raw, catalog)?.house;
}
