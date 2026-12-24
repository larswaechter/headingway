"""Chat with your markdown files through a local Ollama model.

Shows the main way to use headingway: you keep your own model calls and loop, and headingway
provides the tools and runs them. Ollama speaks the OpenAI Chat Completions format, so
this uses the ``openai`` package; any OpenAI-compatible server works the same way.

    ollama pull qwen3:8b
    pip install -e . --group examples
    python examples/ollama_chat/ollama_chat.py path/to/docs
"""

from __future__ import annotations

import argparse
import json
import re
import time

from openai import OpenAI

from headingway import DEFAULT_INSTRUCTIONS, Index, OpenAICompatibleEmbedder

THINKING = re.compile(r"<think>.*?</think>", re.DOTALL)


def ask(
    client: OpenAI, args: argparse.Namespace, index: Index, history: list, question: str
) -> str:
    session = index.session(max_searches=args.max_searches, outline_tool=not args.no_outline)
    tools = session.openai_tools()
    context = session.context(question, limit=args.preload, history=history)  # 0: off, empty
    if context.refs:
        print(f"  -> preloaded {', '.join(context.refs)}")

    prompt = f"{context.text}\n\nQuestion: {question}" if context.text else question
    messages = [
        {"role": "system", "content": DEFAULT_INSTRUCTIONS},
        *history,
        {"role": "user", "content": prompt},
    ]
    for step in range(args.max_steps):
        last_step = step == args.max_steps - 1
        response = client.chat.completions.create(
            model=args.model,
            messages=messages,
            # On the last step, offer no tools so the model has to answer.
            **({} if last_step else {"tools": tools}),
        )
        message = response.choices[0].message
        if not message.tool_calls:
            answer = THINKING.sub("", message.content or "").strip()
            for ref in session.unknown(answer):  # made up, or never shown to the model
                print(f"  !! cites {ref}, which the tools did not return for this question")
            return answer

        messages.append(
            {
                "role": "assistant",
                "content": message.content or "",
                "tool_calls": [
                    {
                        "id": call.id,
                        "type": "function",
                        "function": {
                            "name": call.function.name,
                            "arguments": call.function.arguments,
                        },
                    }
                    for call in message.tool_calls
                ],
            }
        )
        for call in message.tool_calls:
            result = session.execute(call.function.name, call.function.arguments)
            print(
                f"  -> {call.function.name}({_short(call.function.arguments)})"
                f"{'  [error]' if result.is_error else ''}"
            )
            if args.verbose:
                print("     " + result.content.replace("\n", "\n     "))
            messages.append({"role": "tool", "tool_call_id": call.id, "content": result.content})

    return "(no answer within the step limit)"


def main() -> None:
    parser = argparse.ArgumentParser(description="Chat with markdown files via Ollama.")
    parser.add_argument("docs", nargs="?", default=".", help="markdown folder (default: .)")
    parser.add_argument("--model", default="qwen3:8b")
    parser.add_argument("--base-url", default="http://localhost:11434/v1")
    parser.add_argument("--max-steps", type=int, default=6, help="model calls per question")
    parser.add_argument("--max-searches", type=int, default=5)
    parser.add_argument(
        "--preload", type=int, default=0, metavar="N", help="give the model the top N results first"
    )
    parser.add_argument("--no-outline", action="store_true", help="offer only search and read")
    parser.add_argument("-v", "--verbose", action="store_true", help="print tool results")
    parser.add_argument("--embedder", metavar="MODEL", help="Ollama embedding model, e.g. bge-m3")
    args = parser.parse_args()

    embedder = (
        OpenAICompatibleEmbedder(args.embedder, base_url=args.base_url) if args.embedder else None
    )
    index = Index(args.docs, embedder=embedder)
    report = index.refresh()
    print(
        f"Indexed {len(report.added)} documents, {len(index.chunks())} chunks, "
        f"{index.search_mode} search."
    )
    for skipped in report.skipped:
        print(f"  skipped {skipped.name}: {skipped.reason}")

    client = OpenAI(base_url=args.base_url, api_key="ollama")  # Ollama ignores the key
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
