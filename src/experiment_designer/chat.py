from .conversation import ConversationHistory
from .context_builder import ContextBuilder

from .state import ExperimentState
from .tools.registry import get_tool
from .tools.schemas import get_experiment_tools
from .tools.executor import execute_tool
import json

def run_chat(provider, model: str, builder: ContextBuilder):

    history = ConversationHistory()
    state = ExperimentState()
    tools = get_experiment_tools()

    print("AI Experiment Designer")
    print("Commands: /exit, /clear, /history")

    while True:
        try:
            message = input("\nYou > ").strip()
        except (EOFError, KeyboardInterrupt):
            break

        if not message:
            continue

        if message == "/exit":
            break

        if message == "/clear":
            history.clear()
            print("History cleared.")
            continue

        if message == "/history":
            for item in history.get_messages():
                print(f"{item['role']}: {item['content']}")
            continue

        if message == "/state":
            print(state.model_dump(exclude_unset=True))
            continue

        context = builder.build(message, history)
        items = [
            *context["history"],
            {"role": "user", "content": message},
        ]

        response = provider.request_items(
            input_items=items,
            model=model,
            instructions=context.get("instructions"),
            tools=tools,
        )
        if response.tool_calls:

            items.extend(response.output_items)
            
            for tool_call in response.tool_calls:

                    state, result = execute_tool(call= tool_call, state = state)

                    items.append({
                        "type": "function_call_output",
                        "call_id": tool_call.call_id,
                        "output": json.dumps(result, ensure_ascii=False),
                    })

            response = provider.request_items(
                input_items=items,
                model=model,
                instructions=context["instructions"],
            )

        history.add_message("user", message)
        
        if response.text:
            print(f"\nAgent > {response.text}")

            history.add_message("assistant", response.text)