/** Übungsinstallation (0.9.4, AB-2): Kennzeichnung auf jeder Seite, auch im Druck. */
export const TRAINING_LABEL = "ÜBUNG – erfundene Daten";

export function trainingTitle(title: string, training: boolean | undefined): string {
  return training && !title.startsWith("ÜBUNG") ? `ÜBUNG – ${title}` : title;
}

export function TrainingBanner({ training }: { training: boolean | undefined }) {
  if (!training) return null;
  return (
    <div className="training-banner" role="note">
      <strong>{TRAINING_LABEL}</strong>
      <span>Übungsinstallation: E-Mails werden nicht versendet, der Bankabruf ist nur simuliert.</span>
    </div>
  );
}
