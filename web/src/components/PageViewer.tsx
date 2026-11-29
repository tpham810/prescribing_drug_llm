import { useEffect, useRef } from 'react';
import type { Citation } from '../api';

interface PageViewerProps {
  citation: Citation | null;
  onClose: () => void;
}

export function PageViewer({ citation, onClose }: PageViewerProps) {
  const closeBtnRef = useRef<HTMLButtonElement | null>(null);

  useEffect(() => {
    if (!citation) return;
    closeBtnRef.current?.focus();

    function handleKeyDown(e: KeyboardEvent) {
      if (e.key === 'Escape') {
        onClose();
      }
    }
    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, [citation, onClose]);

  if (!citation) return null;

  const imgUrl = `/api/labels/${encodeURIComponent(citation.drug_id)}/pages/${citation.page}`;

  return (
    <div
      className="page-viewer-backdrop"
      role="dialog"
      aria-modal="true"
      aria-labelledby="page-viewer-title"
    >
      <button
        type="button"
        className="page-viewer-backdrop-btn"
        aria-label="Close page viewer"
        onClick={onClose}
      />
      <div className="page-viewer-dialog">
        <div className="page-viewer-header">
          <h2 id="page-viewer-title" className="page-viewer-title">
            {citation.drug_id} — §{citation.section_number} {citation.section_title} (Page{' '}
            {citation.page})
          </h2>
          <button
            ref={closeBtnRef}
            type="button"
            className="page-viewer-close"
            onClick={onClose}
          >
            Close (Esc)
          </button>
        </div>

        <blockquote className="citation-quote">
          {citation.flagged && (
            <div className="citation-flagged-note">
              <span aria-hidden="true">⚠ </span>Unverified quote — check the page image below.
            </div>
          )}
          <p>{citation.quote}</p>
        </blockquote>

        <div className="page-viewer-image-wrap">
          <img
            src={imgUrl}
            alt={`FDA label page ${citation.page} for ${citation.drug_id}`}
            className="page-viewer-image"
          />
        </div>
      </div>
    </div>
  );
}
