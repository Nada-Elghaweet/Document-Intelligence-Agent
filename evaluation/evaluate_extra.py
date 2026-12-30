"""Two extra tests with real Qwen: questions without the PDF, and follow-up chats.

python -m evaluation.evaluate_extra no-pdf    --questions samples/questions_test.json --out runs/no_pdf.json
python -m evaluation.evaluate_extra followups --questions samples/followup_chats.json --out runs/followups.json
"""

import argparse
import json
from pathlib import Path

from evaluation.evaluate_answers import CORRECT_RECALL, answer_token_recall
from qwen.agent import ChatAgent, Turn
from qwen.llm import OllamaLLM

NO_PDF_PROMPT = ("Answer in at most 5 sentences. If you do not know, reply with exactly: NOT_FOUND"
                 "\n\nQuestion: {question}\n\nAnswer:")


def no_pdf(cases, llm):
    rows = []
    for case in cases:
        answer = llm.generate(NO_PDF_PROMPT.format(question=case["question"])).text
        not_found = answer.upper().startswith("NOT_FOUND")
        if case["evidence"] is None:
            correct = not_found
        else:
            correct = (not not_found
                       and answer_token_recall(answer, case["reference_answer"]) >= CORRECT_RECALL)
        rows.append({"id": case["id"], "question": case["question"], "answer": answer,
                     "reference_answer": case["reference_answer"],
                     "answerable": case["evidence"] is not None, "correct": correct})
    return rows


def followups(chats, make_agent):
    rows = []
    for chat in chats:
        agent, history = make_agent(chat["pdf"]), []
        for number, turn in enumerate(chat["turns"], start=1):
            result = agent.ask(turn["question"], history)
            recall = 0.0 if result.not_found else answer_token_recall(
                result.answer, turn["reference_answer"])
            rows.append({"id": f"{chat['id']}_{number}", "question": turn["question"],
                         "rewritten": result.standalone_question, "answer": result.answer,
                         "reference_answer": turn["reference_answer"],
                         "correct": recall >= CORRECT_RECALL,
                         "right_page": turn["page"] in result.citations,
                         "rewrite_ok": "" if number > 1 else "first question"})
            if not result.errors and not result.not_found:  # same rule as app.py
                history.append(Turn(turn["question"], result.answer))
    return rows


def real_agents():
    from pdf.prepare_chunks import prepare_chunks
    from search.retrieval import Retriever

    llm, retriever, ready = OllamaLLM(), Retriever(Path("runs/chroma_extra")), {}

    def make_agent(pdf):
        if pdf not in ready:
            captions = Path(pdf).with_suffix(".captions.json")
            prepared = prepare_chunks(Path(pdf), captions_path=captions if captions.is_file() else None)
            ready[pdf] = (prepared["doc_id"], retriever.index_document(prepared))
        doc_id, index_id = ready[pdf]
        return ChatAgent(llm, retriever, doc_id=doc_id, index_id=index_id)

    return make_agent


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("test", choices=["no-pdf", "followups"])
    parser.add_argument("--questions", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    cases = json.loads(args.questions.read_text(encoding="utf-8"))
    args.out.parent.mkdir(parents=True, exist_ok=True)
    rows = no_pdf(cases, OllamaLLM()) if args.test == "no-pdf" else followups(cases, real_agents())
    args.out.write_text(json.dumps(rows, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"{sum(r['correct'] for r in rows)} of {len(rows)} correct. Details: {args.out}")


if __name__ == "__main__":
    main()
