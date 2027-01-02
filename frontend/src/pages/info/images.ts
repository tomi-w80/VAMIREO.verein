/**
 * Bildschirmfotos des Handbuchs (0.9.4, TA-H08) aus docs/bilder. Vite übernimmt sie beim Build als eigene Dateien;
 * im Handbuch stehen sie als „bilder/name.png“, damit sie auch auf GitHub angezeigt werden.
 */
const files = import.meta.glob("../../../../docs/bilder/*.png", {
  eager: true,
  query: "?url",
  import: "default",
}) as Record<string, string>;

export const HANDBOOK_IMAGES: Record<string, string> = Object.fromEntries(
  Object.entries(files).map(([path, url]) => [`bilder/${path.split("/").pop() ?? ""}`, url]),
);

/** Adresse eines Bildes aus dem Handbuch, nur für vorhandene Dateien aus docs/bilder. */
export function handbookImage(src: string): string | undefined {
  return HANDBOOK_IMAGES[src.replace(/^\.\//, "")];
}

/** Alle Bildverweise „![…](bilder/….png)“ in einem Markdown-Text. */
export function imageRefs(source: string): string[] {
  return [...source.matchAll(/!\[[^\]]*\]\(([^)\s]+)\)/g)].map((m) => m[1] ?? "");
}
