import {
	type AskResponse,
	type Citation,
	type Claim,
	drugName,
	type HistoryTurn,
	type ModelChoice,
} from "./api.ts";

export const MAX_QUESTION = 500;

export interface Turn {
	id: number;
	question: string;
	model?: ModelChoice;
	response?: AskResponse;
	error?: string;
}

export function lastDrugs(turns: Turn[]): string[] {
	const labels = turns.findLast((t) => t.response?.labels.length)?.response
		?.labels;
	return labels?.map((l) => l.drug_id) ?? [];
}

/** Build conversation history from completed label-grounded turns. */
export function buildHistory(turns: Turn[]): HistoryTurn[] {
	const history: HistoryTurn[] = [];
	for (const turn of turns) {
		const res = turn.response;
		if (!res || res.status === "drug_not_found") continue;
		const answer = res.claims.map((c) => c.text).join(" ") || res.summary;
		history.push({
			question: turn.question,
			answer,
			drugs: res.labels.map((l) => l.drug_id),
		});
	}
	return history;
}

export function placeholderText(activeDrugs: string[]): string {
	return activeDrugs.length > 0
		? `Ask a follow-up about ${activeDrugs.map(drugName).join(" and ")}…`
		: "Ask about a drug…";
}

/**
 * The question reworded to name the last drugs, to offer when the API recognizes none. It is only
 * offered: "no drug named" and "a drug outside the collection" look the same from here.
 */
export function followUp(question: string, earlier: Turn[]) {
	const about = lastDrugs(earlier).map(drugName).join(" and ");
	const reworded = `${question} (about ${about})`;
	return about && reworded.length <= MAX_QUESTION
		? { about, question: reworded }
		: null;
}

/** For each drug, the first turn that carries its boxed warning. */
export function firstWarningTurns(turns: Turn[]): Map<string, number> {
	const first = new Map<string, number>();
	for (const turn of turns) {
		for (const w of turn.response?.boxed_warnings ?? []) {
			if (!first.has(w.drug_id)) first.set(w.drug_id, turn.id);
		}
	}
	return first;
}

export interface Source {
	n: number;
	citation: Citation;
}

/** Numbers the citations of one answer; a repeated citation keeps its number. */
export function numberSources(
	claims: Claim[],
): { text: string; sources: Source[] }[] {
	const numbers = new Map<string, number>();
	return claims.map((claim) => {
		const sources = new Map<number, Source>();
		for (const citation of claim.citations) {
			const key = JSON.stringify([
				citation.chunk_id,
				citation.page,
				citation.quote,
			]);
			const n = numbers.get(key) ?? numbers.size + 1;
			numbers.set(key, n);
			sources.set(n, { n, citation });
		}
		return { text: claim.text, sources: [...sources.values()] };
	});
}
