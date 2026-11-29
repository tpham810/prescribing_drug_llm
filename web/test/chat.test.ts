import assert from "node:assert/strict";
import { test } from "node:test";
import type { AskResponse, Citation } from "../src/api.ts";
import {
	buildHistory,
	firstWarningTurns,
	followUp,
	lastDrugs,
	numberSources,
	placeholderText,
} from "../src/chat.ts";

const reply = (
	status: AskResponse["status"],
	drugs: string[] = [],
): AskResponse => ({
	status,
	summary: "",
	claims: [],
	boxed_warnings: drugs.map((drug_id) => ({ drug_id, text: "w", page: 1 })),
	labels: drugs.map((drug_id) => ({
		drug_id,
		manufacturer: "m",
		label_revision_date: "d",
		pdf_url: "https://x",
	})),
});

const earlier = (...drugs: string[]) => [
	{ id: 1, question: "a", response: reply("answered", drugs) },
];

test("a follow-up is offered about the last drugs", () => {
	assert.deepEqual(
		followUp(
			"and in renal impairment?",
			earlier("insulin_glargine", "apixaban"),
		),
		{
			about: "insulin glargine and apixaban",
			question:
				"and in renal impairment? (about insulin glargine and apixaban)",
		},
	);
});

test("nothing is offered without an earlier drug or without room for it", () => {
	assert.equal(followUp("dose?", []), null);
	assert.equal(followUp("x".repeat(495), earlier("apixaban")), null);
});

test("context comes from the latest answer that has labels", () => {
	const turns = [
		{ id: 1, question: "a", response: reply("answered", ["apixaban"]) },
		{ id: 2, question: "b", response: reply("drug_not_found") },
		{ id: 3, question: "c", error: "down" },
	];
	assert.deepEqual(lastDrugs(turns), ["apixaban"]);
	assert.deepEqual(lastDrugs([]), []);
});

test("a boxed warning is full only on the first turn that shows it", () => {
	const first = firstWarningTurns([
		{ id: 1, question: "a", response: reply("answered", ["apixaban"]) },
		{
			id: 2,
			question: "b",
			response: reply("answered", ["apixaban", "warfarin"]),
		},
	]);
	assert.equal(first.get("apixaban"), 1);
	assert.equal(first.get("warfarin"), 2);
});

test("repeated citations share one number", () => {
	const cite = (chunk_id: string) =>
		({ chunk_id, page: 1, quote: "q" }) as Citation;
	const claims = numberSources([
		{ text: "one", citations: [cite("a"), cite("a")] },
		{ text: "two", citations: [cite("b"), cite("a")] },
	]);
	assert.deepEqual(
		claims.map((c) => c.sources.map((s) => s.n)),
		[[1], [2, 1]],
	);
});

test("buildHistory keeps answered and label-grounded turns and skips errors/drug_not_found", () => {
	const answered: AskResponse = {
		status: "answered",
		summary: "",
		claims: [
			{ text: "Claim one.", citations: [] },
			{ text: "Claim two.", citations: [] },
		],
		boxed_warnings: [],
		labels: [
			{
				drug_id: "apixaban",
				manufacturer: "BMS",
				label_revision_date: "2026-11",
				pdf_url: "https://x",
			},
		],
	};
	const turns = [
		{ id: 1, question: "apixaban dose?", response: answered },
		{ id: 2, question: "ibuprofen dose?", response: reply("drug_not_found") },
		{
			id: 3,
			question: "renal dose?",
			response: reply("not_in_label", ["apixaban"]),
		},
		{ id: 4, question: "failed?", error: "down" },
		{ id: 5, question: "pending?" },
	];

	assert.deepEqual(buildHistory(turns), [
		{
			question: "apixaban dose?",
			answer: "Claim one. Claim two.",
			drugs: ["apixaban"],
		},
		{ question: "renal dose?", answer: "", drugs: ["apixaban"] },
	]);
});

test("placeholderText reflects active follow-up drugs", () => {
	assert.equal(placeholderText([]), "Ask about a drug…");
	assert.equal(
		placeholderText(["apixaban", "insulin_glargine"]),
		"Ask a follow-up about apixaban and insulin glargine…",
	);
});
