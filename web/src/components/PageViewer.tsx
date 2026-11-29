import { useEffect, useRef } from 'react';
import type { Citation } from '../api';

interface PageViewerProps {
  citation: Citation | null;
  onClose: () => void;
}

export function PageViewer({ citation, onClose }: PageViewerProps) {
  const closeBtnRef = useRef<HTMLButtonElement | null>(null);
  const dialogRef = useRef<HTMLDivElement | null>(null);
  const previousFocusRef = useRef<HTMLElement | null>(null);

  useEffect(() => {
    if (!citation) return;
    previousFocusRef.current =
      document.activeElement instanceof HTMLElement ? document.activeElement : null;
    closeBtnRef.current?.focus();

    function handleKeyDown(e: KeyboardEvent) {
      if (e.key === 'Escape') {
        onClose();
        return;
      }
      if (e.key === 'Tab' && dialogRef.current) {
        const focusable = Array.from(
          dialogRef.current.querySelectorAll<HTMLElement>(
            'button:not([disabled]), [href], input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])',
          ),
        );
        if (focusable.length === 0) return;
        const first = focusable[0];
        const last = focusable[focusable.length - 1];
        if (e.shiftKey && document.activeElement === first) {
          e.preventDefault();
          last.focus();
        } else if (!e.shiftKey && document.activeElement === last) {
          e.preventDefault();
          first.focus();
        }
      }
    }
    window.addEventListener('keydown', handleKeyDown);
    return () => {
      window.removeEventListener('keydown', handleKeyDown);
      previousFocusRef.current?.focus();
    };
  }, [citation, onClose]);

  if (!citation) return null;

  const hasSourcePage = Boolean(citation.drug_id) && citation.page >= 1;
  const imgUrl = hasSourcePage
    ? `/api/labels/${encodeURIComponent(citation.drug_id)}/pages/${citation.page}`
    : '';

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
      <div ref={dialogRef} className="page-viewer-dialog">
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
          {hasSourcePage ? (
            <img
              src={imgUrl}
              alt={`FDA label page ${citation.page} for ${citation.drug_id}`}
              className="page-viewer-image"
            />
          ) : (
            <p className="citation-flagged-note">
              Source chunk was not found in retrieved label excerpts — no page image available.
            </p>
          )}
        </div>
      </div>
    </div>
  );
}
