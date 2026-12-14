import type { House, HouseCatalog } from "./catalog";

// A tab-local reference only. No conversation, prompt, image bytes or design input.
export function houseDraftKey(owner: string, project: string) {
  return "scaffold.house.v1." + JSON.stringify([owner, project]);
}

export function storeHouse(key: string, house: House | null) {
  if (!house) {
    sessionStorage.removeItem(key);
    return null;
  }
  const value = JSON.stringify({
    archetype_id: house.archetype_id,
    catalog_version: house.version,
    visual_reference_status: house.visual_reference_status,
  });
  sessionStorage.setItem(key, value);
  return value;
}

export function resolveHouse(raw: string, catalog: HouseCatalog) {
  try {
    const draft = JSON.parse(raw);
    if (
      draft?.catalog_version === catalog.catalog_version &&
      draft.visual_reference_status === "CONCEPT_REFERENCE_ONLY"
    ) {
      return catalog.archetypes.find(
        (item) => item.archetype_id === draft.archetype_id,
      );
    }
  } catch {
    /* Treat corrupted drafts as unavailable, never infer a replacement. */
  }
  return undefined;
}
