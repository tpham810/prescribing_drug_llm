import type { AskResponse, AskStatus, Citation } from '../api';
import { CitationChip } from './CitationChip';

interface AnswerCardProps {
  response: AskResponse;
  onSelectCitation: (citation: Citation) => void;
}

const STATUS_LABELS: Record<AskStatus, string> = {
  answered: 'Answered from FDA Label',
  not_in_label: 'Not in Label',
  drug_not_found: 'Drug Not in Collection',
  low_confidence: 'Low Confidence',
};

export function AnswerCard({ response, onSelectCitation }: AnswerCardProps) {
  return (
    <section className="answer-card" aria-live="polite">
      <div className="status-row">
        <span className={`status-badge status-badge--${response.status}`}>
          {STATUS_LABELS[response.status]}
        </span>
      </div>

      {response.status === 'answered' ? (
        <>
          {response.summary && <p className="answer-summary">{response.summary}</p>}
          {response.claims.length > 0 && (
            <ul className="claims-list">
              {response.claims.map((claim) => (
                <li key={claim.text} className="claim-item">
                  <p className="claim-text">{claim.text}</p>
                  <div className="claim-citations">
                    {claim.citations.map((cit) => (
                      <CitationChip
                        key={`${cit.chunk_id}-${cit.page}-${cit.quote}`}
                        citation={cit}
                        onSelect={onSelectCitation}
                      />
                    ))}
                  </div>
                </li>
              ))}
            </ul>
          )}
        </>
      ) : (
        <p className="abstention-message">
          {response.status === 'drug_not_found'
            ? 'No drug from the 28-drug collection was recognized in your question.'
            : 'The retrieved FDA Prescribing Information sections do not answer this question.'}
        </p>
      )}
    </section>
  );
}
