import { useState } from 'react';
import type { Citation } from '../api';

interface CitationChipProps {
  citation: Citation;
}

export function CitationChip({ citation }: CitationChipProps) {
  const [expanded, setExpanded] = useState(false);

  return (
    <span className="citation-wrapper">
      <button
        type="button"
        className={`citation-chip ${citation.flagged ? 'citation-chip--flagged' : ''}`}
        aria-expanded={expanded}
        onClick={() => setExpanded((prev) => !prev)}
      >
        {citation.drug_id} §{citation.section_number} p.{citation.page}
        {citation.flagged ? ' (Unverified)' : ''}
      </button>
      {expanded && (
        <blockquote className="citation-quote">
          <div className="citation-quote-meta">
            {citation.section_number} {citation.section_title} — Page {citation.page}
          </div>
          <p>{citation.quote}</p>
        </blockquote>
      )}
    </span>
  );
}
