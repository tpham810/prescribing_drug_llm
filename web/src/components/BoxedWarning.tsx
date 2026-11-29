import { type BoxedWarningItem, drugName } from '../api';
import { WarningIcon } from './Icons';

interface BoxedWarningProps {
  warning: BoxedWarningItem;
  /** False once the conversation has already shown this drug's warning in full. */
  full: boolean;
}

export function BoxedWarning({ warning, full }: BoxedWarningProps) {
  const title = (
    <>
      <WarningIcon />
      <span>
        FDA boxed warning: {drugName(warning.drug_id)} (p.{warning.page})
      </span>
    </>
  );
  const text = <p className="boxed-warning-text">{warning.text}</p>;

  if (!full) {
    return (
      <details className="boxed-warning">
        <summary className="boxed-warning-heading">
          {title}
          <span className="boxed-warning-toggle" />
        </summary>
        {text}
      </details>
    );
  }

  return (
    <section className="boxed-warning">
      <h3 className="boxed-warning-heading">{title}</h3>
      {text}
    </section>
  );
}
