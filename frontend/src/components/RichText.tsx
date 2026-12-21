/**
 * Zeigt formatierten Text an. Das HTML stammt ausschließlich vom Server und ist dort per
 * Positivliste bereinigt (backend/app/services/richtext.py); andere Quellen sind nicht zulässig.
 */
export function RichText({ html, className }: { html: string | null | undefined; className?: string }) {
  if (!html) return null;
  return (
    <div
      className={`richtext${className ? ` ${className}` : ""}`}
      dangerouslySetInnerHTML={{ __html: html }}
    />
  );
}
