from dataclasses import asdict
from datetime import UTC, datetime, timedelta

from ai_chief_of_staff.integrations.calendar import (
    list_calendar_events,
)


def main():
    now = datetime.now(UTC)
    next_30_days = now + timedelta(days=30)

    events = list_calendar_events(
        max_results=50,
        time_min=now,
        time_max=next_30_days,
    )

    print(f"\nRetrieved {len(events)} calendar events.\n")

    for event in events:
        print(asdict(event))
        print("-" * 60)


if __name__ == "__main__":
    main()
