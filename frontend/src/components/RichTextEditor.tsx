import { useEffect, useId, useMemo, useRef, useState } from "react";
import { EditorContent, useEditor, useEditorState, type Editor } from "@tiptap/react";
import StarterKit from "@tiptap/starter-kit";

/**
 * WYSIWYG-Editor (TipTap, im Build gebündelt – keine externen Ressourcen).
 *
 * Erlaubt sind nur Formate, die der Server auch zulässt (backend/app/services/richtext.py):
 * Absätze, fett, kursiv, unterstrichen, Zwischenüberschriften, Listen, Zitate und Links.
 * Der Server bereinigt jede Eingabe zusätzlich; der Editor ist kein Sicherheitsmerkmal.
 */
export interface RichTextEditorProps {
  label: string;
  value: string;
  onChange: (html: string) => void;
  hint?: string;
  error?: string;
  required?: boolean;
  /** Mindesthöhe des Eingabebereichs in Zeilen (ungefähr). */
  rows?: number;
}

const EMPTY = /^(<p>(\s|<br\s*\/?>)*<\/p>)*$/;

function normalize(html: string): string {
  return EMPTY.test(html.trim()) ? "" : html;
}

export default function RichTextEditor({
  label,
  value,
  onChange,
  hint,
  error,
  required,
  rows = 8,
}: RichTextEditorProps) {
  const id = useId();
  const labelId = `${id}-label`;
  const hintId = hint ? `${id}-hint` : undefined;
  const errId = error ? `${id}-err` : undefined;
  const describedBy = [hintId, errId].filter(Boolean).join(" ") || undefined;
  // Immer die aktuelle onChange-Funktion verwenden (der Editor hält seine Optionen über Renderings hinweg).
  const onChangeRef = useRef(onChange);
  useEffect(() => {
    onChangeRef.current = onChange;
  }, [onChange]);

  const attributes = useMemo(
    () => ({
      class: `rte-content rows-${Math.min(Math.max(rows, 3), 20)}`,
      role: "textbox",
      "aria-multiline": "true",
      "aria-labelledby": labelId,
      ...(describedBy ? { "aria-describedby": describedBy } : {}),
      ...(required ? { "aria-required": "true" } : {}),
      ...(error ? { "aria-invalid": "true" } : {}),
    }),
    [rows, labelId, describedBy, required, error],
  );

  const editor = useEditor(
    {
      // Kein <style>-Element einfügen: die Content-Security-Policy erlaubt nur Stylesheets der Anwendung.
      injectCSS: false,
      immediatelyRender: true,
      shouldRerenderOnTransaction: false,
      extensions: [
        StarterKit.configure({
          heading: { levels: [3, 4] },
          code: false,
          codeBlock: false,
          horizontalRule: false,
          strike: false,
          link: {
            openOnClick: false,
            autolink: true,
            defaultProtocol: "https",
            protocols: ["https", "http", "mailto"],
            HTMLAttributes: { rel: "noopener noreferrer nofollow", target: null },
          },
        }),
      ],
      content: value,
      editorProps: { attributes },
      onUpdate: ({ editor: e }) => onChangeRef.current(normalize(e.getHTML())),
      // Leere Abhängigkeitsliste: genau eine Editorinstanz je Feld. Geänderte Attribute (Fehler,
      // Hinweis) werden unten per setOptions übernommen, statt den Editor neu zu erzeugen.
    },
    [],
  );

  useEffect(() => {
    if (editor && !editor.isDestroyed) editor.setOptions({ editorProps: { attributes } });
  }, [editor, attributes]);

  // Von außen geänderte Werte (z. B. nach dem Laden einer Stelle) übernehmen, ohne die Eingabe zu stören.
  useEffect(() => {
    if (!editor || editor.isDestroyed) return;
    if (normalize(editor.getHTML()) !== normalize(value)) {
      editor.commands.setContent(value || "", { emitUpdate: false });
    }
  }, [editor, value]);

  return (
    <div className="field rte">
      <span className="rte-label" id={labelId}>
        {label}
        {required && <span aria-hidden="true"> *</span>}
      </span>
      <div className="rte-box" data-invalid={error ? true : undefined}>
        {editor && <Toolbar editor={editor} label={label} />}
        <EditorContent editor={editor} />
      </div>
      {hint && (
        <span id={hintId} className="hint">
          {hint}
        </span>
      )}
      {error && (
        <span id={errId} className="error">
          {error}
        </span>
      )}
    </div>
  );
}

const INACTIVE = {
  bold: false,
  italic: false,
  underline: false,
  h3: false,
  h4: false,
  bullet: false,
  ordered: false,
  quote: false,
  link: false,
  canUndo: false,
  canRedo: false,
};

function Toolbar({ editor, label }: { editor: Editor; label: string }) {
  const state = useEditorState({
    editor,
    selector: ({ editor: e }) =>
      e.isDestroyed
        ? INACTIVE
        : {
            bold: e.isActive("bold"),
            italic: e.isActive("italic"),
            underline: e.isActive("underline"),
            h3: e.isActive("heading", { level: 3 }),
            h4: e.isActive("heading", { level: 4 }),
            bullet: e.isActive("bulletList"),
            ordered: e.isActive("orderedList"),
            quote: e.isActive("blockquote"),
            link: e.isActive("link"),
            canUndo: e.can().undo(),
            canRedo: e.can().redo(),
          },
  });
  const [linkOpen, setLinkOpen] = useState(false);
  const [href, setHref] = useState("");
  const linkId = useId();

  const chain = () => editor.chain().focus();
  const openLink = () => {
    setHref((editor.getAttributes("link").href as string | undefined) ?? "https://");
    setLinkOpen(true);
  };
  const applyLink = () => {
    const url = href.trim();
    if (!url || url === "https://") {
      chain().extendMarkRange("link").unsetLink().run();
    } else if (/^(https?:\/\/|mailto:)/i.test(url)) {
      chain().extendMarkRange("link").setLink({ href: url }).run();
    } else {
      return;
    }
    setLinkOpen(false);
  };

  const btn = (
    key: string,
    text: React.ReactNode,
    title: string,
    active: boolean | undefined,
    run: () => void,
    disabled = false,
  ) => (
    <button
      key={key}
      type="button"
      className="rte-btn"
      aria-label={title}
      title={title}
      aria-pressed={active === undefined ? undefined : active}
      disabled={disabled}
      onMouseDown={(e) => e.preventDefault()}
      onClick={run}
    >
      <span aria-hidden="true">{text}</span>
    </button>
  );

  return (
    <>
      <div className="rte-toolbar" role="toolbar" aria-label={`Formatierung: ${label}`}>
        {btn("b", "F", "Fett", state.bold, () => chain().toggleBold().run())}
        {btn("i", "K", "Kursiv", state.italic, () => chain().toggleItalic().run())}
        {btn("u", "U", "Unterstrichen", state.underline, () => chain().toggleUnderline().run())}
        <span className="rte-sep" aria-hidden="true" />
        {btn("h3", <Glyph d="M5 5v14M17 5v14M5 12h12" />, "Überschrift", state.h3, () =>
          chain().toggleHeading({ level: 3 }).run(),
        )}
        {btn("h4", <Glyph d="M7 8v10M15 8v10M7 13h8" />, "Zwischenüberschrift", state.h4, () =>
          chain().toggleHeading({ level: 4 }).run(),
        )}
        <span className="rte-sep" aria-hidden="true" />
        {btn(
          "ul",
          <Glyph d="M10 6h10M10 12h10M10 18h10M4.5 6h.01M4.5 12h.01M4.5 18h.01" />,
          "Aufzählung",
          state.bullet,
          () => chain().toggleBulletList().run(),
        )}
        {btn(
          "ol",
          <Glyph d="M10 6h10M10 12h10M10 18h10M4 4.5l1.5-1V8M3.5 13.5c0-1.5 3-1.5 3 0 0 1-3 2-3 3h3M3.5 19.5c.5.8 3 .8 3-.7 0-1-1.5-1.3-2-1.3.5 0 2-.3 2-1.3 0-1.3-2.5-1.3-3-.5" />,
          "Nummerierte Liste",
          state.ordered,
          () => chain().toggleOrderedList().run(),
        )}
        {btn("q", "„“", "Zitat", state.quote, () => chain().toggleBlockquote().run())}
        <span className="rte-sep" aria-hidden="true" />
        {btn("a", "Link", "Link einfügen oder ändern", state.link, openLink)}
        {state.link &&
          btn("ax", "Link ×", "Link entfernen", undefined, () =>
            chain().extendMarkRange("link").unsetLink().run(),
          )}
        <span className="rte-sep" aria-hidden="true" />
        {btn("undo", "↶", "Rückgängig", undefined, () => chain().undo().run(), !state.canUndo)}
        {btn("redo", "↷", "Wiederholen", undefined, () => chain().redo().run(), !state.canRedo)}
      </div>
      {linkOpen && (
        <div className="rte-link">
          <label htmlFor={linkId}>Linkadresse (https://… oder mailto:…)</label>
          <input
            id={linkId}
            type="text"
            inputMode="url"
            value={href}
            autoFocus
            onChange={(e) => setHref(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter") {
                e.preventDefault();
                applyLink();
              } else if (e.key === "Escape") {
                setLinkOpen(false);
              }
            }}
          />
          <button type="button" className="btn small primary" onClick={applyLink}>
            Übernehmen
          </button>
          <button type="button" className="btn small" onClick={() => setLinkOpen(false)}>
            Abbrechen
          </button>
        </div>
      )}
    </>
  );
}

/** Strichsymbol ohne sichtbaren Text (Name kommt aus aria-label der Schaltfläche). */
function Glyph({ d }: { d: string }) {
  return (
    <svg
      width="18"
      height="18"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth={2}
      strokeLinecap="round"
      strokeLinejoin="round"
      focusable="false"
    >
      <path d={d} />
    </svg>
  );
}
