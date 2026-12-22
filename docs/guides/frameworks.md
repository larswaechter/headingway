# Agent frameworks

An agent framework such as Pydantic AI or LangChain runs the loop for you. Wrap the session's tools for it: `tool_specs()` lists their names, descriptions and JSON Schemas, and `execute()` runs them. Create the agent inside the function, because every question needs its own session. The examples use the `index` from [Model loop](model-loop.md#sessions).

=== "Pydantic AI"

    ```sh
    pip install "pydantic-ai-slim[openai]"
    ```

    ```python
    from functools import partial

    from pydantic_ai import Agent, Tool

    from headingway import DEFAULT_INSTRUCTIONS


    def docs_tools(session) -> list[Tool]:
        def run(name, /, **arguments) -> str:
            return session.execute(name, arguments).content

        return [
            Tool.from_schema(partial(run, spec.name), spec.name, spec.description, spec.parameters)
            for spec in session.tool_specs()
        ]


    def ask(question: str) -> str:
        session = index.session()  # add filters=... to limit what this user may see

        agent = Agent(
            "openai-responses:gpt-5.6-luna",  # reads OPENAI_API_KEY
            instructions=DEFAULT_INSTRUCTIONS,
            tools=docs_tools(session),
        )

        return agent.run_sync(question).output
    ```

    In async code, use `await agent.run(question)`.

=== "LangChain"

    ```sh
    pip install langchain langchain-openai
    ```

    ```python
    from functools import partial

    from langchain.agents import create_agent
    from langchain_core.tools import StructuredTool
    from langchain_openai import ChatOpenAI

    from headingway import DEFAULT_INSTRUCTIONS

    model = ChatOpenAI(model="gpt-5.6-luna", use_responses_api=True)  # reads OPENAI_API_KEY


    def docs_tools(session) -> list[StructuredTool]:
        def run(name, /, **arguments) -> str:
            return session.execute(name, arguments).content

        return [
            StructuredTool.from_function(
                partial(run, spec.name),
                name=spec.name,
                description=spec.description,
                args_schema=spec.parameters,
            )
            for spec in session.tool_specs()
        ]


    def ask(question: str) -> str:
        session = index.session()  # add filters=... to limit what this user may see

        agent = create_agent(model, tools=docs_tools(session), system_prompt=DEFAULT_INSTRUCTIONS)

        state = agent.invoke({"messages": [{"role": "user", "content": question}]})
        return state["messages"][-1].text
    ```

    In async code, use `await agent.ainvoke(...)`.

## Other frameworks

Wrap `tool_specs()` and `execute()` in the same way. `json_schema_tools()` returns the definitions as plain dictionaries, for example for Hugging Face chat templates. `execute()` accepts the arguments as a JSON string or a dictionary.
