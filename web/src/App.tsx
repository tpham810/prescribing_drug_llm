import { useState, type FormEvent } from 'react';
import { askQuestion, type AskResponse } from './api';
import { AnswerCard } from './components/AnswerCard';
import './App.css';

export function App() {
  const [question, setQuestion] = useState('');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [response, setResponse] = useState<AskResponse | null>(null);

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    const trimmed = question.trim();
    if (!trimmed) return;
    setLoading(true);
    setError(null);
    try {
      const data = await askQuestion(trimmed);
      setResponse(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unexpected error');
    } finally {
      setLoading(false);
    }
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

        {error && (
          <div className="error-banner" role="alert">
            {error}
          </div>
        )}

        {response && <AnswerCard response={response} />}
      </main>

      <footer className="disclaimer-bar">
        Educational use only. Not medical advice. Answers come only from the FDA label shown. Do
        not enter patient information.
      </footer>
    </div>
  );
}

export default App;
