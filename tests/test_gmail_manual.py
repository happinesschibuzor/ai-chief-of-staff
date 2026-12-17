
from ai_chief_of_staff.integrations.gmail import (
    get_gmail_profile,
    list_inbox_messages,
)


def main() -> None:
    print("Connected Gmail account:")
    print(get_gmail_profile())

    print("\nRecent inbox messages:")

    messages = list_inbox_messages(max_results=5)

    if not messages:
        print("No inbox messages found.")
        return

    for message in messages:
        print("-" * 60)
        print("From:", message.sender)
        print("To:", message.recipient)
        print("Subject:", message.subject)
        print("Date:", message.date)
        print("Snippet:", message.snippet)
        print("Body:", message.body[:500])


if __name__ == "__main__":
    main()
