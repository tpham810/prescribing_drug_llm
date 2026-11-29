import { useEffect, useRef, useState, useSyncExternalStore } from 'react';
import { type Citation, drugName } from '../api';
import { WarningIcon } from './Icons';

interface PageViewerProps {
  citation: Citation;
  onClose: () => void;
}

function PageImage({ src, alt }: { src: string; alt: string }) {
  const [state, setState] = useState<'loading' | 'ready' | 'failed'>('loading');

  if (state === 'failed') {
    return (
      <div className="error" role="alert">
        <WarningIcon />
        <p>Page image could not be loaded. Close this view and open the citation again.</p>
      </div>
    );
  }

  return (
    <div>
      {state === 'loading' ? (
        <p role="status">Loading page image…</p>
      ) : (
        <a className="page-zoom" href={src} target="_blank" rel="noopener noreferrer">
          Open full-size page
        </a>
      )}
      {/* Focusable so keyboard users can pan a page wider than the screen. */}
      <section className="page-scroll" tabIndex={0} aria-label="Label page image">
        <img
          src={src}
          alt={alt}
          className="page-image"
          onLoad={() => setState('ready')}
          onError={() => setState('failed')}
        />
      </section>
    </div>
  );
}

// Wide screens show the page beside the chat; narrow screens use a modal dialog.
const wideQuery = window.matchMedia('(min-width: 68rem)');

function subscribe(onChange: () => void) {
  wideQuery.addEventListener('change', onChange);
  return () => wideQuery.removeEventListener('change', onChange);
}

export function PageViewer({ citation, onClose }: PageViewerProps) {
  const wide = useSyncExternalStore(subscribe, () => wideQuery.matches);
  const dialogRef = useRef<HTMLDialogElement | null>(null);
  const closeRef = useRef<HTMLButtonElement | null>(null);

  useEffect(() => {
    if (!wide) {
      // The native modal dialog traps focus and handles Esc.
      dialogRef.current?.showModal();
      return;
    }
    closeRef.current?.focus({ preventScroll: true });
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose();
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [wide, citation, onClose]);

  // Closing the dialog first lifts its inertness, so focus can return to the source button.
  const close = () => (dialogRef.current ? dialogRef.current.close() : onClose());

  const hasSourcePage = Boolean(citation.drug_id) && citation.page >= 1;
  const imgUrl = hasSourcePage
    ? `/api/labels/${encodeURIComponent(citation.drug_id)}/pages/${citation.page}`
    : '';

  const body = (
    <div className="viewer-body">
      <div className="viewer-header">
        <h2 id="viewer-title">
          {hasSourcePage
            ? `${drugName(citation.drug_id)} §${citation.section_number} ${citation.section_title} (Page ${citation.page})`
            : 'Source not found'}
        </h2>
        <button ref={closeRef} type="button" className="button" onClick={close}>
          Close<span className="esc-hint"> (Esc)</span>
        </button>
      </div>

      {citation.flagged && (
        <p className="viewer-flag">
          <WarningIcon />
          {hasSourcePage ? 'Unverified quote. Check the page image below.' : 'Unverified quote.'}
        </p>
      )}
      <blockquote className="viewer-quote">{citation.quote}</blockquote>

      {hasSourcePage ? (
        <PageImage
          key={imgUrl}
          src={imgUrl}
          alt={`FDA label page ${citation.page} for ${drugName(citation.drug_id)}`}
        />
      ) : (
        <p>Source chunk was not found in retrieved label excerpts — no page image available.</p>
      )}
    </div>
  );

  if (wide) {
    return (
      <aside className="viewer viewer--panel" aria-labelledby="viewer-title">
        {body}
      </aside>
    );
  }

  return (
    <dialog
      ref={dialogRef}
      className="viewer viewer--dialog"
      aria-labelledby="viewer-title"
      onClose={onClose}
    >
      {body}
    </dialog>
  );
}
