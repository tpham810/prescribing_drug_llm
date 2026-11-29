import type { Ref } from 'react';
import { MAX_QUESTION } from '../chat';
import { SendIcon } from './Icons';

interface ComposerProps {
  value: string;
  busy: boolean;
  inputRef: Ref<HTMLTextAreaElement>;
  onChange: (value: string) => void;
  onSend: () => void;
}

export function Composer({ value, busy, inputRef, onChange, onSend }: ComposerProps) {
  return (
    <form
      className="composer"
      onSubmit={(e) => {
        e.preventDefault();
        onSend();
      }}
    >
      <label htmlFor="question-input" className="sr-only">
        Ask a prescribing question
      </label>
      <textarea
        id="question-input"
        ref={inputRef}
        className="composer-input"
        rows={1}
        value={value}
        maxLength={MAX_QUESTION}
        placeholder="Ask about a drug…"
        onChange={(e) => onChange(e.target.value)}
        onKeyDown={(e) => {
          // Shift+Enter adds a line; Enter inside an IME composition only confirms the text.
          if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) {
            e.preventDefault();
            onSend();
          }
        }}
      />
      <button type="submit" className="send" disabled={busy || !value.trim()} aria-label="Send">
        <SendIcon />
      </button>
    </form>
  );
}
