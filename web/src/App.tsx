import { type SubmitEvent, useState } from 'react';
import { type AskResponse, askQuestion, type Citation } from './api';
import { AnswerCard } from './components/AnswerCard';
import { BoxedWarning } from './components/BoxedWarning';
import { LabelFooter } from './components/LabelFooter';
import { PageViewer } from './components/PageViewer';
import './App.css';

const EXAMPLE_QUESTIONS = [
  'What is the usual apixaban dose for nonvalvular atrial fibrillation?',
  'Can clopidogrel be taken with omeprazole?',
  'What is the boxed warning for lisinopril?',
  'Can gabapentin be used for alcohol withdrawal?',
  'What is the ibuprofen dose for back pain?',
];

export function App() {
  const [question, setQuestion] = useState('');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [response, setResponse] = useState<AskResponse | null>(null);
  const [activeCitation, setActiveCitation] = useState<Citation | null>(null);

  async function submitQuestion(text: string) {
    const trimmed = text.trim();
    if (!trimmed) return;
    setLoading(true);
    setError(null);
    setActiveCitation(null);
    try {
      const data = await askQuestion(trimmed);
      setResponse(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unexpected error');
    } finally {
      setLoading(false);
    }
  }

  function handleSubmit(e: SubmitEvent<HTMLFormElement>) {
    e.preventDefault();
    void submitQuestion(question);
  }

  function handleExampleClick(example: string) {
    setQuestion(example);
    void submitQuestion(example);
  }

  return (
    <div className="app-shell">
      <header className="app-header">
        <h1>FDA Label Prescribing Q&amp;A</h1>
        <p className="app-subtitle">
          Label-grounded answers with section, page, and verbatim quote citations.
        </p>
      </header>

      <main className="app-main">
        <form className="ask-form" onSubmit={handleSubmit}>
          <label htmlFor="question-input" className="sr-only">
            Ask a prescribing question
          </label>
          <input
            id="question-input"
            type="text"
            className="ask-input"
            value={question}
            onChange={(e) => setQuestion(e.target.value)}
            placeholder="e.g., What is the apixaban dose for atrial fibrillation?"
            maxLength={500}
            disabled={loading}
          />
          <button type="submit" className="ask-button" disabled={loading || !question.trim()}>
            {loading ? 'Searching…' : 'Ask'}
          </button>
        </form>

        <fieldset className="example-chips">
          <legend className="sr-only">Example questions</legend>
          {EXAMPLE_QUESTIONS.map((ex) => (
            <button
              key={ex}
              type="button"
              className="example-chip"
              disabled={loading}
              onClick={() => handleExampleClick(ex)}
            >
              {ex}
            </button>
          ))}
        </fieldset>

        {error && (
          <div className="error-banner" role="alert">
            {error}
          </div>
        )}

        {response && (
          <>
            <BoxedWarning warnings={response.boxed_warnings} />
            <AnswerCard response={response} onSelectCitation={setActiveCitation} />
            <LabelFooter labels={response.labels} />
          </>
        )}
      </main>

      <PageViewer citation={activeCitation} onClose={() => setActiveCitation(null)} />

      <footer className="disclaimer-bar">
        Educational use only. Not medical advice. Answers come only from the FDA label shown. Do
        not enter patient information.
      </footer>
    </div>
  );
}

export default App;
