import { type AskStatus, type Citation, drugName } from '../api';
import { type followUp as suggestFollowUp, numberSources, type Turn } from '../chat';
import { BoxedWarning } from './BoxedWarning';
import { WarningIcon } from './Icons';
import { LabelFooter } from './LabelFooter';

interface ChatTurnProps {
  turn: Turn;
  firstWarnings: Map<string, number>;
  selected: Citation | null;
  busy: boolean;
  onSelectCitation: (citation: Citation, opener: HTMLElement) => void;
  onRetry: () => void;
  followUp: ReturnType<typeof suggestFollowUp>;
  onFollowUp: (question: string) => void;
}

const STATUS_LABELS: Record<AskStatus, string> = {
  answered: 'Answered from FDA Label',
  not_in_label: 'Not in Label',
  drug_not_found: 'Drug Not in Collection',
  low_confidence: 'Low Confidence',
};

export function ChatTurn({
  turn,
  firstWarnings,
  selected,
  busy,
  onSelectCitation,
  onRetry,
  followUp,
  onFollowUp,
}: ChatTurnProps) {
  const { response, error } = turn;

  return (
    <article className="turn">
      <h2 className="question">
        <span className="sr-only">You asked: </span>
        {turn.question}
      </h2>

      {!response && !error && <p className="pending">Searching the FDA label…</p>}

      {error && (
        <div className="error" role="alert">
          <WarningIcon />
          <p>{error}</p>
          <button type="button" className="button" disabled={busy} onClick={onRetry}>
            Try again
          </button>
        </div>
      )}

      {response && (
        <div className="answer">
          {response.boxed_warnings.map((w) => (
            <BoxedWarning
              key={w.drug_id}
              warning={w}
              full={firstWarnings.get(w.drug_id) === turn.id}
            />
          ))}

          <p className={`status status--${response.status}`}>{STATUS_LABELS[response.status]}</p>

          {response.status === 'answered' ? (
            <>
              {response.summary && <p className="claim-text">{response.summary}</p>}
              <ol className="claims">
                {numberSources(response.claims).map((claim) => (
                  <li
                    key={claim.text}
                    className={
                      claim.sources.some((s) => s.citation === selected) ? 'claim is-lit' : 'claim'
                    }
                  >
                    <p className="claim-text">{claim.text}</p>
                    <ul className="sources">
                      {claim.sources.map(({ n, citation }) => (
                        <li key={n}>
                          <button
                            type="button"
                            className={citation.flagged ? 'source source--flagged' : 'source'}
                            aria-pressed={citation === selected}
                            onClick={(e) => onSelectCitation(citation, e.currentTarget)}
                          >
                            <span className="marker">
                              <span className="sr-only">Source </span>
                              {n}
                            </span>
                            <span className="source-name">
                              {citation.drug_id
                                ? `${drugName(citation.drug_id)} §${citation.section_number} ${citation.section_title}`
                                : 'Source not found'}
                              {citation.flagged && <span className="flag">Unverified</span>}
                            </span>
                            {citation.page >= 1 && (
                              <span className="source-page">p.{citation.page}</span>
                            )}
                          </button>
                        </li>
                      ))}
                    </ul>
                  </li>
                ))}
              </ol>
            </>
          ) : (
            <p className="claim-text">
              {response.status === 'drug_not_found'
                ? 'No drug from the 28-drug collection was recognized in your question.'
                : 'The retrieved FDA Prescribing Information sections do not answer this question.'}
            </p>
          )}

          {followUp && (
            <button
              type="button"
              className="button follow-up"
              disabled={busy}
              onClick={() => onFollowUp(followUp.question)}
            >
              Ask this about {followUp.about}
            </button>
          )}

          <LabelFooter labels={response.labels} />
        </div>
      )}
    </article>
  );
}
