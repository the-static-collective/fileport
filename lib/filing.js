import { cleanName } from "./core.js";

export function cleanCollection(value) {
  if (typeof value !== "string" || value.length > 80 || /[\x00-\x1f\x7f]/.test(value)) return null;
  return value.trim();
}

export function cleanTags(value) {
  if (!Array.isArray(value) || value.length > 12 || !value.every(x =>
    typeof x === "string" && x.length <= 40 && !/[\x00-\x1f\x7f,]/.test(x))) return null;
  const tags = value.map(x => x.trim()).filter(Boolean);
  if (new Set(tags.map(x => x.toLocaleLowerCase())).size !== tags.length) return null;
  return tags;
}

export function cleanFiling(data) {
  if (!data || typeof data.name !== "string" ||
      !data.name.trim() || cleanName(data.name) !== data.name.trim() ||
      typeof data.note !== "string" || data.note.length > 500 ||
      /[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]/.test(data.note)) return null;
  const collection = cleanCollection(data.collection);
  const tags = cleanTags(data.tags);
  if (collection === null || tags === null) return null;
  return { name: data.name.trim(), collection, tags, note: data.note.trim() };
}
