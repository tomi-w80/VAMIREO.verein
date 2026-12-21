import { lazy, Suspense } from "react";
import type { RichTextEditorProps } from "./RichTextEditor";

const Editor = lazy(() => import("./RichTextEditor"));

/** Editorfeld; der Editor wird erst bei Bedarf geladen (eigenes Bundle). */
export function RichTextField(props: RichTextEditorProps) {
  return (
    <Suspense
      fallback={
        <div className="field">
          <span className="label">{props.label}</span>
          <p className="muted" role="status">
            Editor wird geladen …
          </p>
        </div>
      }
    >
      <Editor {...props} />
    </Suspense>
  );
}
