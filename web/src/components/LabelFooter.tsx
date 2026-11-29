import type { LabelInfo } from '../api';

interface LabelFooterProps {
  labels: LabelInfo[];
}

function isSafeHttpsUrl(url: string): boolean {
  try {
    const parsed = new URL(url);
    return parsed.protocol === 'https:';
  } catch {
    return false;
  }
}

export function LabelFooter({ labels }: LabelFooterProps) {
  if (labels.length === 0) return null;

  return (
    <section className="label-footer" aria-label="Source Label Metadata">
      <h2 className="label-footer-heading">Source FDA Labels</h2>
      <ul className="label-footer-list">
        {labels.map((lbl) => (
          <li key={lbl.drug_id} className="label-footer-item">
            <strong>{lbl.drug_id.replace(/_/g, ' ')}</strong> — {lbl.manufacturer} (Revised{' '}
            {lbl.label_revision_date}) ·{' '}
            {isSafeHttpsUrl(lbl.pdf_url) ? (
              <a href={lbl.pdf_url} target="_blank" rel="noopener noreferrer">
                Source PDF (DailyMed)
              </a>
            ) : (
              <span>Source PDF unavailable</span>
            )}
          </li>
        ))}
      </ul>
    </section>
  );
}
