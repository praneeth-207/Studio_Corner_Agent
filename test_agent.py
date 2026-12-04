"""Terminal chat loop to test the LangGraph agent with separate customer memories."""

import sys

import agent
import config


def main() -> None:
    missing = config.check_secrets(require_groq=True)
    if "GROQ_API_KEY" in missing:
        print("Please set GROQ_API_KEY in your .env file and run again.")
        sys.exit(1)

    print("=== Studio Agent Terminal Test (Phase 2) ===")
    print("Commands:")
    print("  /1                 -> switch to customer_1")
    print("  /2                 -> switch to customer_2")
    print("  customer_1: <msg>  -> send a single message as customer_1")
    print("  customer_2: <msg>  -> send a single message as customer_2")
    print("  quit               -> exit\n")

    current_chat = "customer_1"

    while True:
        try:
            raw = input(f"[{current_chat}] You: ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nBye!")
            break

        if not raw:
            continue

        if raw.lower() in {"quit", "exit"}:
            print("Bye!")
            break

        if raw == "/1":
            current_chat = "customer_1"
            print("Switched to customer_1.\n")
            continue

        if raw == "/2":
            current_chat = "customer_2"
            print("Switched to customer_2.\n")
            continue

        target_chat = current_chat
        message = raw

        for cid in ("customer_1", "customer_2"):
            prefix = f"{cid}:"
            if raw.lower().startswith(prefix):
                target_chat = cid
                message = raw[len(prefix) :].strip()
                break

        if not message:
            continue

        try:
            reply = agent.chat(target_chat, message)
            intent = agent.get_last_intent(target_chat)
            print(f"[{target_chat} | intent={intent}] Bot: {reply}\n")
        except Exception as exc:
            print(f"[Error] {type(exc).__name__}: {exc}\n")


if __name__ == "__main__":
    main()
