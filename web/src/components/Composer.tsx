import type { Ref } from "react";
import { drugName } from "../api";
import { MAX_QUESTION, placeholderText } from "../chat";
import { CloseIcon, SendIcon } from "./Icons";

interface ComposerProps {
	value: string;
	busy: boolean;
	activeDrugs: string[];
	inputRef: Ref<HTMLTextAreaElement>;
	onChange: (value: string) => void;
	onRemoveDrug: (drugId: string) => void;
	onSend: () => void;
}

export function Composer({
	value,
	busy,
	activeDrugs,
	inputRef,
	onChange,
	onRemoveDrug,
	onSend,
}: ComposerProps) {
	return (
		<div className="composer-wrap">
			{activeDrugs.length > 0 && (
				<div className="context-bar">
					<span className="context-label">Context</span>
					<ul className="context-pills" aria-label="Follow-up drug context">
						{activeDrugs.map((drugId) => (
							<li key={drugId} className="context-pill">
								<span>{drugName(drugId)}</span>
								<button
									type="button"
									className="context-pill-remove"
									disabled={busy}
									aria-label={`Remove ${drugName(drugId)} from follow-up context`}
									onClick={() => onRemoveDrug(drugId)}
								>
									<CloseIcon />
								</button>
							</li>
						))}
					</ul>
				</div>
			)}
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
					placeholder={placeholderText(activeDrugs)}
					onChange={(e) => onChange(e.target.value)}
					onKeyDown={(e) => {
						// Shift+Enter adds a line; Enter inside an IME composition only confirms the text.
						if (
							e.key === "Enter" &&
							!e.shiftKey &&
							!e.nativeEvent.isComposing
						) {
							e.preventDefault();
							onSend();
						}
					}}
				/>
				<button
					type="submit"
					className="send"
					disabled={busy || !value.trim()}
					aria-label="Send"
				>
					<SendIcon />
				</button>
			</form>
		</div>
	);
}
