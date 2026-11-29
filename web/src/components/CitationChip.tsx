import type { Citation } from '../api';

interface CitationChipProps {
  citation: Citation;
  onSelect: (citation: Citation) => void;
}

export function CitationChip({ citation, onSelect }: CitationChipProps) {
  return (
    <button
      type="button"
      className={`citation-chip ${citation.flagged ? 'citation-chip--flagged' : ''}`}
      onClick={() => onSelect(citation)}
      title="Open cited quote and PDF page image"
    >
      {citation.flagged && <span aria-hidden="true">⚠ </span>}
      {citation.drug_id} §{citation.section_number} p.{citation.page}
      {citation.flagged ? ' (Unverified)' : ''}
    </button>
  );
}
