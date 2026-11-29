export type AskStatus =
  | 'answered'
  | 'not_in_label'
  | 'drug_not_found'
  | 'low_confidence';

export type ModelChoice = 'qwen' | 'gemini';

export const DEFAULT_MODEL: ModelChoice = 'qwen';

export const MODEL_OPTIONS: readonly { value: ModelChoice; label: string }[] = [
  { value: 'qwen', label: 'Qwen 3.8' },
  { value: 'gemini', label: 'Gemini' },
];

export interface Citation {
  chunk_id: string;
  drug_id: string;
  section_number: string;
  section_title: string;
  page: number;
  quote: string;
  flagged: boolean;
}

export interface Claim {
  text: string;
  citations: Citation[];
}

export interface BoxedWarningItem {
  drug_id: string;
  text: string;
  page: number;
}

export interface LabelInfo {
  drug_id: string;
  manufacturer: string;
  label_revision_date: string;
  pdf_url: string;
}

export interface AskResponse {
  status: AskStatus;
  summary: string;
  claims: Claim[];
  boxed_warnings: BoxedWarningItem[];
  labels: LabelInfo[];
}

export function drugName(drugId: string): string {
  return drugId.replace(/_/g, ' ');
}

export async function askQuestion(
  question: string,
  model: ModelChoice = DEFAULT_MODEL,
): Promise<AskResponse> {
  const res = await fetch('/api/ask', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ question, model }),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    const detail = typeof err.detail === 'string' ? err.detail : `Request failed (${res.status})`;
    throw new Error(detail);
  }
  return res.json() as Promise<AskResponse>;
}
