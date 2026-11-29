import { useCallback, useEffect, useRef, useState } from "react";
import {
	askQuestion,
	type Citation,
	DEFAULT_MODEL,
	MODEL_OPTIONS,
	type ModelChoice,
} from "./api";
import "./App.css";
import { buildHistory, firstWarningTurns, followUp, type Turn } from "./chat";
import { ChatTurn } from "./components/ChatTurn";
import { Composer } from "./components/Composer";
import { PageViewer } from "./components/PageViewer";

const EXAMPLE_QUESTIONS = [
	"What is the usual apixaban dose for nonvalvular atrial fibrillation?",
	"Can clopidogrel be taken with omeprazole?",
	"What is the boxed warning for lisinopril?",
	"Can gabapentin be used for alcohol withdrawal?",
	"What is the ibuprofen dose for back pain?",
];

export function App() {
	// The conversation lives in memory only: nothing is stored, and a reload clears it.
	const [turns, setTurns] = useState<Turn[]>([]);
	const [activeDrugs, setActiveDrugs] = useState<string[]>([]);
	const [draft, setDraft] = useState("");
	const [model, setModel] = useState<ModelChoice>(DEFAULT_MODEL);
	const [selected, setSelected] = useState<Citation | null>(null);
	const nextId = useRef(1);
	const inputRef = useRef<HTMLTextAreaElement>(null);
	const openerRef = useRef<HTMLElement | null>(null);

	const busy = turns.some((t) => !t.response && !t.error);
	const last = turns.at(-1);
	const lastState =
		last && `${last.id}:${Boolean(last.response)}:${Boolean(last.error)}`;

	// Bring the newest question to the top, so its warnings and answer read downward from there.
	useEffect(() => {
		if (lastState)
			document.querySelector(".turn:last-of-type")?.scrollIntoView();
	}, [lastState]);

	// Keeps focus in the composer after a button disappears, without raising a touch keyboard.
	function focusInput() {
		if (matchMedia("(pointer: fine)").matches)
			inputRef.current?.focus({ preventScroll: true });
	}

	async function run(
		id: number,
		question: string,
		selectedModel: ModelChoice = model,
		priorTurns: Turn[] = turns.filter((t) => t.id < id),
		contextDrugs: string[] = activeDrugs,
	) {
		// A turn removed by "New chat" matches nothing, so its late reply is dropped.
		const update = (turn: Turn) =>
			setTurns((all) => all.map((t) => (t.id === id ? turn : t)));
		update({ id, question, model: selectedModel });
		focusInput();
		try {
			const response = await askQuestion(question, selectedModel, {
				history: buildHistory(priorTurns),
				contextDrugs,
			});
			update({
				id,
				question,
				model: selectedModel,
				response,
			});
			if (response.labels.length > 0) {
				setActiveDrugs(response.labels.map((l) => l.drug_id));
			}
		} catch (err) {
			update({
				id,
				question,
				model: selectedModel,
				error: err instanceof Error ? err.message : "Unexpected error",
			});
		}
	}

	function send(text: string) {
		const question = text.trim();
		if (!question || busy) return;
		const id = nextId.current++;
		const priorTurns = turns;
		setDraft("");
		setTurns((all) => [...all, { id, question, model }]);
		void run(id, question, model, priorTurns, activeDrugs);
	}

	function newChat() {
		setTurns([]);
		setActiveDrugs([]);
		setSelected(null);
		setDraft("");
		focusInput();
	}

	// Stable, so the viewer's effect does not re-run (and steal focus) while the user types.
	const closeViewer = useCallback(() => {
		setSelected(null);
		openerRef.current?.focus({ preventScroll: true });
	}, []);

	const firstWarnings = firstWarningTurns(turns);

	return (
		<div className={selected ? "app has-viewer" : "app"}>
			<header className="app-header">
				<div className="app-header-column">
					<h1>FDA Label Prescribing Q&amp;A</h1>
					<button
						type="button"
						className="new-chat"
						disabled={!turns.length}
						onClick={newChat}
					>
						New chat
					</button>
				</div>
			</header>

			<div className="chat">
				<main className="thread">
					{turns.length === 0 ? (
						<section className="welcome">
							<h2>Ask the drug label.</h2>
							<p>
								Label-grounded answers with section, page, and verbatim quote
								citations.
							</p>
							<p>
								Name a drug in your question, then ask follow-up questions
								naturally while the drug context stays active.
							</p>
							<ul className="examples" aria-label="Example questions">
								{EXAMPLE_QUESTIONS.map((example) => (
									<li key={example}>
										<button type="button" onClick={() => send(example)}>
											{example}
										</button>
									</li>
								))}
							</ul>
						</section>
					) : (
						turns.map((turn, index) => (
							<ChatTurn
								key={turn.id}
								turn={turn}
								firstWarnings={firstWarnings}
								selected={selected}
								busy={busy}
								onSelectCitation={(citation, opener) => {
									openerRef.current = opener;
									setSelected(citation);
								}}
								onRetry={() =>
									void run(turn.id, turn.question, turn.model ?? model)
								}
								followUp={
									turn === last && turn.response?.status === "drug_not_found"
										? followUp(turn.question, turns.slice(0, index))
										: null
								}
								onFollowUp={send}
							/>
						))
					)}
				</main>

				<p className="sr-only" role="status">
					{busy
						? "Searching the FDA label…"
						: last?.response
							? "Answer ready."
							: ""}
				</p>

				<div className="dock">
					<div className="model-bar">
						<span className="model-label" id="model-picker-label">
							Model
						</span>
						<div
							className="model-toggle"
							role="radiogroup"
							aria-labelledby="model-picker-label"
						>
							{MODEL_OPTIONS.map((option) => (
								<label
									key={option.value}
									className={
										model === option.value
											? "model-option is-active"
											: "model-option"
									}
								>
									<input
										type="radio"
										name="model"
										className="sr-only"
										value={option.value}
										checked={model === option.value}
										disabled={busy}
										onChange={() => setModel(option.value)}
									/>
									{option.label}
								</label>
							))}
						</div>
					</div>
					<Composer
						value={draft}
						busy={busy}
						activeDrugs={activeDrugs}
						inputRef={inputRef}
						onChange={setDraft}
						onRemoveDrug={(drugId) => {
							setActiveDrugs((all) => all.filter((d) => d !== drugId));
							focusInput();
						}}
						onSend={() => send(draft)}
					/>
					<footer className="disclaimer">
						Educational use only. Not medical advice. Answers come only from the
						FDA label shown. Do not enter patient information.
					</footer>
				</div>
			</div>

			{selected && <PageViewer citation={selected} onClose={closeViewer} />}
		</div>
	);
}

export default App;
