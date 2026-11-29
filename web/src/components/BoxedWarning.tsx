import type { BoxedWarningItem } from '../api';

interface BoxedWarningProps {
  warnings: BoxedWarningItem[];
}

export function BoxedWarning({ warnings }: BoxedWarningProps) {
  if (warnings.length === 0) return null;

  return (
    <section className="boxed-warning-callout" aria-label="FDA Boxed Warnings">
      {warnings.map((w) => (
        <div key={w.drug_id} className="boxed-warning-item">
          <h2 className="boxed-warning-heading">
            <span aria-hidden="true">⚠ </span>
            FDA BOXED WARNING — {w.drug_id.replace(/_/g, ' ').toUpperCase()} (p.{w.page})
          </h2>
          <p className="boxed-warning-text">{w.text}</p>
        </div>
      ))}
    </section>
  );
}
