"""Chat with your markdown files through OpenAI's Responses API.

Shows the main way to use headingway with OpenAI's current models: you keep your own model
calls and loop, and headingway provides the tools and runs them. These models accept tools
only through the Responses API, so the definitions come from
``session.openai_responses_tools()``.

    export OPENAI_API_KEY=...
    pip install -e . --group examples
    python examples/openai_responses/openai_responses.py path/to/docs
"""

from __future__ import annotations

import argparse
import json
import time

from openai import OpenAI

from headingway import DEFAULT_INSTRUCTIONS, Index, OpenAICompatibleEmbedder


def ask(
    client: OpenAI, args: argparse.Namespace, index: Index, history: list, question: str
) -> str:
    session = index.session(max_searches=args.max_searches)
    tools = session.openai_responses_tools()
    context = session.context(question, limit=args.preload, history=history)  # 0: off, empty
    if context.refs:
        print(f"  -> preloaded {', '.join(context.refs)}")

    prompt = f"{context.text}\n\nQuestion: {question}" if context.text else question
    items: list = [*history, {"role": "user", "content": prompt}]
    for step in range(args.max_steps):
        last_step = step == args.max_steps - 1
        response = client.responses.create(
            model=args.model,
            instructions=DEFAULT_INSTRUCTIONS,
            input=items,
            # On the last step, offer no tools so the model has to answer.
            **({} if last_step else {"tools": tools}),
        )
        calls = [item for item in response.output if item.type == "function_call"]
        if not calls:
            answer = response.output_text.strip()
            for ref in session.unknown(answer):  # made up, or never shown to the model
                print(f"  !! cites {ref}, which the tools did not return for this question")
            return answer

        # Send the model's own output back as it is: its reasoning and its tool calls.
        items += response.output
        for call in calls:
            result = session.execute(call.name, call.arguments)
            error = "  [error]" if result.is_error else ""
            print(f"  -> {call.name}({_short(call.arguments)}){error}")
            if args.verbose:
                print("     " + result.content.replace("\n", "\n     "))
            items.append(
                {"type": "function_call_output", "call_id": call.call_id, "output": result.content}
            )

    return "(no answer within the step limit)"


def main() -> None:
    parser = argparse.ArgumentParser(description="Chat with markdown files via OpenAI.")
    parser.add_argument("docs", nargs="?", default=".", help="markdown folder (default: .)")
    parser.add_argument("--model", default="gpt-5.6-luna")
    parser.add_argument("--max-steps", type=int, default=6, help="model calls per question")
    parser.add_argument("--max-searches", type=int, default=5)
    parser.add_argument(
        "--preload", type=int, default=0, metavar="N", help="give the model the top N results first"
    )
    parser.add_argument("-v", "--verbose", action="store_true", help="print tool results")
    parser.add_argument(
        "--embedder", metavar="MODEL", help="OpenAI embedding model, e.g. text-embedding-3-small"
    )
    parser.add_argument(
        "--index", metavar="FILE", help="keep the index in this file, so restarts embed nothing"
    )
    args = parser.parse_args()

    client = OpenAI()  # reads OPENAI_API_KEY
    embedder = OpenAICompatibleEmbedder(args.embedder) if args.embedder else None
    index = Index(args.docs, embedder=embedder, index_path=args.index)
    report = index.refresh()
    print(
        f"Indexed {len(report.added) + len(report.changed)} documents "
        f"({report.unchanged} unchanged), {len(index.chunks())} chunks, {index.search_mode} search."
    )
    for skipped in report.skipped:
        print(f"  skipped {skipped.name}: {skipped.reason}")

    history: list = []
    print(f"Model: {args.model}. Empty line to quit.")

    while True:
        try:
            question = input("\n> ").strip()
        except (EOFError, KeyboardInterrupt):
            break

        if not question:
            break

        started = time.perf_counter()
        answer = ask(client, args, index, history, question)
        print(f"\n{answer}\n\n({time.perf_counter() - started:.1f}s)")

        # Keep only questions and answers; tool results are fetched again when needed.
        history += [{"role": "user", "content": question}, {"role": "assistant", "content": answer}]


def _short(arguments: str, limit: int = 80) -> str:
    try:
        text = ", ".join(f"{k}={v!r}" for k, v in json.loads(arguments).items())
    except (json.JSONDecodeError, AttributeError):
        text = arguments
    return text if len(text) <= limit else text[: limit - 3] + "..."


if __name__ == "__main__":
    main()
