import type { ReactNode } from "react";
import ReactMarkdown, { type Components } from "react-markdown";
import remarkGfm from "remark-gfm";
import { handbookImage } from "./images";

/** Anker für Überschriften: „4.2 Bewerbungsliste“ → „4-2-bewerbungsliste“. */
export function slug(text: string): string {
  return text
    .toLowerCase()
    .replace(/ä/g, "ae")
    .replace(/ö/g, "oe")
    .replace(/ü/g, "ue")
    .replace(/ß/g, "ss")
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-+|-+$/g, "");
}

function textOf(node: ReactNode): string {
  if (typeof node === "string" || typeof node === "number") return String(node);
  if (Array.isArray(node)) return node.map(textOf).join("");
  if (node && typeof node === "object" && "props" in node)
    return textOf((node as { props: { children?: ReactNode } }).props.children);
  return "";
}

/** Überschriften werden um eine Ebene versetzt, damit die Seitenüberschrift (h1) eindeutig bleibt. */
const components: Components = {
  h1: ({ children }) => <h2 id={slug(textOf(children))}>{children}</h2>,
  h2: ({ children }) => <h2 id={slug(textOf(children))}>{children}</h2>,
  h3: ({ children }) => <h3 id={slug(textOf(children))}>{children}</h3>,
  h4: ({ children }) => <h4 id={slug(textOf(children))}>{children}</h4>,
  table: ({ children }) => (
    // Breite Tabellen scrollen waagerecht; der Bereich muss dann per Tastatur
    // erreichbar sein (WCAG 2.1.1, axe scrollable-region-focusable).
    <div className="table-wrap" role="region" aria-label="Tabelle" tabIndex={0}>
      <table>{children}</table>
    </div>
  ),
  // Externe Links in neuem Tab; Verweise auf andere Projektdateien sind hier nicht abrufbar und
  // werden als Text dargestellt.
  a: ({ href, children }) => {
    if (href?.startsWith("#")) return <a href={href}>{children}</a>;
    if (href && /^https?:\/\//.test(href))
      return (
        <a href={href} target="_blank" rel="noopener noreferrer">
          {children}
        </a>
      );
    return <span>{children}</span>;
  },
  // Bildschirmfotos aus docs/bilder (0.9.4, TA-H08): beim Build übernommen, nur erfundene Daten. Andere Bilder
  // (extern oder unbekannt) werden nicht geladen.
  img: ({ src, alt }) => {
    const url = typeof src === "string" ? handbookImage(src) : undefined;
    return url ? <img className="handbook-img" src={url} alt={alt ?? ""} loading="lazy" /> : null;
  },
};

/**
 * Stellt Markdown aus dem Repository dar. react-markdown erzeugt React-Elemente; eingebettetes
 * HTML wird nicht ausgeführt, sondern als Text behandelt.
 */
export function Markdown({ source }: { source: string }) {
  return (
    <div className="markdown">
      <ReactMarkdown remarkPlugins={[remarkGfm]} components={components} skipHtml>
        {source}
      </ReactMarkdown>
    </div>
  );
}

/** Inhaltsverzeichnis aus den Überschriften der Ebenen 2 und 3. */
export function headings(source: string): { level: number; text: string; id: string }[] {
  const out: { level: number; text: string; id: string }[] = [];
  let inCode = false;
  for (const line of source.split("\n")) {
    if (line.startsWith("```")) inCode = !inCode;
    if (inCode) continue;
    const m = /^(##|###) (.+)$/.exec(line);
    if (m?.[1] && m[2]) {
      const text = m[2].replace(/[`*_]/g, "").trim();
      out.push({ level: m[1].length, text, id: slug(text) });
    }
  }
  return out;
}
