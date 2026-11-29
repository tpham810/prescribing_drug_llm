import type { LabelInfo } from '../api';

interface LabelFooterProps {
  labels: LabelInfo[];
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
            <a href={lbl.pdf_url} target="_blank" rel="noreferrer">
              Source PDF (DailyMed)
            </a>
          </li>
        ))}
      </ul>
    </section>
  );
}
