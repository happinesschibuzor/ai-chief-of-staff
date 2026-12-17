
import os
from datetime import datetime
from typing import Any

import streamlit as st
from dotenv import load_dotenv

from api_client import APIClient, APIClientError


# ---------------------------------------------------------
# Configuration
# ---------------------------------------------------------

load_dotenv(override=True)

st.set_page_config(
    page_title="AI Chief of Staff",
    page_icon="🧠",
    layout="wide",
    initial_sidebar_state="expanded",
)

API_BASE_URL = os.getenv(
    "API_BASE_URL",
    "http://127.0.0.1:8000",
)

GMAIL_API_KEY = os.getenv("GMAIL_API_KEY", "")


# ---------------------------------------------------------
# Session state
# ---------------------------------------------------------

def initialize_state() -> None:
    defaults = {
        "conversation_id": None,
        "gmail_messages": [],
        "selected_email_id": None,
        "calendar_events": [],
        "gmail_loaded": False,
        "calendar_loaded": False,
    }

    for key, value in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = value


initialize_state()


# ---------------------------------------------------------
# Helpers
# ---------------------------------------------------------

def get_api_client() -> APIClient:
    return APIClient(
        base_url=API_BASE_URL,
        api_key=GMAIL_API_KEY,
    )


def show_api_error(error: Exception) -> None:
    st.error(str(error))


def format_datetime(value: str | None) -> str:
    if not value:
        return "Date unavailable"

    try:
        parsed = datetime.fromisoformat(
            value.replace("Z", "+00:00")
        )
        return parsed.astimezone().strftime(
            "%a, %d %b %Y · %I:%M %p"
        )
    except (ValueError, TypeError):
        return value


def conversation_label(conversation: dict[str, Any]) -> str:
    title = conversation.get("title") or "New conversation"
    return title[:60]


# ---------------------------------------------------------
# Configuration validation
# ---------------------------------------------------------

if not GMAIL_API_KEY:
    st.error(
        "GMAIL_API_KEY is missing. Add it to your project "
        ".env file before starting the frontend."
    )
    st.stop()


# ---------------------------------------------------------
# Sidebar
# ---------------------------------------------------------

st.sidebar.title("🧠 AI Chief of Staff")
st.sidebar.caption("Your personal AI workspace")

if st.sidebar.button(
    "＋ New conversation",
    use_container_width=True,
):
    st.session_state.conversation_id = None
    st.rerun()


client = get_api_client()

try:
    conversation_data = client.get_conversations(
        limit=50,
        offset=0,
    )
    conversations = conversation_data.get("conversations", [])

except APIClientError as exc:
    client.close()
    show_api_error(exc)
    st.stop()


st.sidebar.divider()
st.sidebar.subheader("Conversation history")

conversation_lookup = {
    item["id"]: item
    for item in conversations
}

conversation_ids = list(conversation_lookup.keys())

selected_id = st.session_state.conversation_id

if selected_id and selected_id not in conversation_lookup:
    st.session_state.conversation_id = None
    selected_id = None

if conversation_ids:
    selected_index = (
        conversation_ids.index(selected_id)
        if selected_id in conversation_ids
        else 0
    )

    chosen_id = st.sidebar.selectbox(
        "Saved conversations",
        options=conversation_ids,
        index=selected_index,
        format_func=lambda item_id: conversation_label(
            conversation_lookup[item_id]
        ),
        label_visibility="collapsed",
    )

    if chosen_id != st.session_state.conversation_id:
        st.session_state.conversation_id = chosen_id
        st.rerun()

else:
    st.sidebar.info("No saved conversations yet.")


# ---------------------------------------------------------
# Conversation management
# ---------------------------------------------------------

selected_conversation_id = st.session_state.conversation_id

if selected_conversation_id:
    selected_conversation = conversation_lookup.get(
        selected_conversation_id
    )

    if selected_conversation:
        with st.sidebar.expander("Manage conversation"):
            current_title = (
                selected_conversation.get("title")
                or "New conversation"
            )

            new_title = st.text_input(
                "Conversation title",
                value=current_title,
                key=f"rename_{selected_conversation_id}",
            )

            if st.button(
                "Rename",
                use_container_width=True,
            ):
                try:
                    client.rename_conversation(
                        selected_conversation_id,
                        new_title,
                    )
                    st.success("Conversation renamed.")
                    st.rerun()
                except APIClientError as exc:
                    show_api_error(exc)

            if st.button(
                "Delete conversation",
                type="secondary",
                use_container_width=True,
            ):
                st.session_state.confirm_delete = True

            if st.session_state.get("confirm_delete", False):
                st.warning(
                    "This permanently deletes the conversation "
                    "and its saved messages."
                )

                confirm_col, cancel_col = st.columns(2)

                if confirm_col.button("Confirm"):
                    try:
                        client.delete_conversation(
                            selected_conversation_id
                        )
                        st.session_state.conversation_id = None
                        st.session_state.confirm_delete = False
                        st.rerun()
                    except APIClientError as exc:
                        show_api_error(exc)

                if cancel_col.button("Cancel"):
                    st.session_state.confirm_delete = False
                    st.rerun()


st.sidebar.divider()
st.sidebar.caption("Connected services")
st.sidebar.markdown("🟢 FastAPI backend")
st.sidebar.markdown("📧 Gmail integration")
st.sidebar.markdown("📅 Google Calendar")


# ---------------------------------------------------------
# Main workspace
# ---------------------------------------------------------

st.title("AI Chief of Staff")
st.caption(
    "Your conversations, email context and calendar "
    "in one workspace."
)

chat_tab, gmail_tab, calendar_tab = st.tabs(
    ["💬 Assistant", "📧 Gmail", "📅 Calendar"]
)


# ---------------------------------------------------------
# Assistant
# ---------------------------------------------------------

with chat_tab:
    st.subheader("Assistant")

    conversation_id = st.session_state.conversation_id
    messages: list[dict[str, Any]] = []

    if conversation_id:
        try:
            detail = client.get_conversation(conversation_id)
            messages = detail.get("messages", [])
        except APIClientError as exc:
            show_api_error(exc)

    for message in messages:
        role = message.get("role", "assistant")

        with st.chat_message(
            "user" if role == "user" else "assistant"
        ):
            st.markdown(message.get("content", ""))

    prompt = st.chat_input(
        "Ask your Chief of Staff anything..."
    )

    if prompt:
        with st.chat_message("user"):
            st.markdown(prompt)

        try:
            with st.spinner("Thinking..."):
                response = client.send_message(
                    message=prompt,
                    conversation_id=conversation_id,
                )

            st.session_state.conversation_id = response[
                "conversation_id"
            ]

            with st.chat_message("assistant"):
                st.markdown(response["response"])

            st.rerun()

        except APIClientError as exc:
            show_api_error(exc)


# ---------------------------------------------------------
# Gmail
# ---------------------------------------------------------

with gmail_tab:
    st.subheader("Gmail inbox")
    st.caption("Read-only access to your connected Gmail account.")

    gmail_col, refresh_col = st.columns([4, 1])

    with gmail_col:
        st.write("Your recent inbox messages")

    with refresh_col:
        refresh_gmail = st.button(
            "Refresh",
            key="refresh_gmail",
        )

    if refresh_gmail or not st.session_state.gmail_loaded:
        try:
            with st.spinner("Loading inbox..."):
                inbox_data = client.get_inbox(
                    max_results=20,
                    query="in:inbox",
                )

            st.session_state.gmail_messages = inbox_data.get(
                "messages",
                [],
            )
            st.session_state.gmail_loaded = True

        except APIClientError as exc:
            show_api_error(exc)

    gmail_messages = st.session_state.gmail_messages

    if not gmail_messages:
        st.info("No inbox messages available.")

    else:
        email_options = {
            message["id"]: message
            for message in gmail_messages
        }

        email_ids = list(email_options.keys())

        selected_email_id = st.selectbox(
            "Select an email",
            options=email_ids,
            format_func=lambda message_id: (
                f"{email_options[message_id].get('subject', '(No subject)')} "
                f"— {email_options[message_id].get('sender', 'Unknown sender')}"
            ),
        )

        if selected_email_id:
            email = email_options[selected_email_id]

            st.divider()
            st.markdown(f"### {email.get('subject', '(No subject)')}")
            st.write(f"**From:** {email.get('sender', '')}")
            st.write(f"**To:** {email.get('recipient', '')}")
            st.write(f"**Date:** {email.get('date', '')}")

            st.divider()

            body = email.get("body") or email.get("snippet") or (
                "No readable message body was returned."
            )

            st.text(body)


# ---------------------------------------------------------
# Calendar
# ---------------------------------------------------------

with calendar_tab:
    st.subheader("Google Calendar")
    st.caption("Upcoming events from your primary Google Calendar.")

    refresh_calendar = st.button(
        "Refresh calendar",
        key="refresh_calendar",
    )

    if refresh_calendar or not st.session_state.calendar_loaded:
        try:
            with st.spinner("Loading calendar events..."):
                calendar_data = client.get_calendar_events(
                    max_results=50,
                )

            st.session_state.calendar_events = calendar_data.get(
                "events",
                [],
            )
            st.session_state.calendar_loaded = True

        except APIClientError as exc:
            show_api_error(exc)

    events = st.session_state.calendar_events

    if not events:
        st.info("No upcoming calendar events available.")

    else:
        for event in events:
            with st.container(border=True):
                st.markdown(
                    f"### {event.get('summary') or 'Untitled event'}"
                )

                start = event.get("start")
                end = event.get("end")

                if event.get("all_day"):
                    st.write(f"**Date:** {start or 'Unavailable'}")
                else:
                    st.write(
                        f"**Starts:** {format_datetime(start)}"
                    )
                    st.write(
                        f"**Ends:** {format_datetime(end)}"
                    )

                if event.get("location"):
                    st.write(
                        f"**Location:** {event['location']}"
                    )

                if event.get("description"):
                    with st.expander("Event description"):
                        st.write(event["description"])

                if event.get("html_link"):
                    st.link_button(
                        "Open in Google Calendar",
                        event["html_link"],
                    )


# ---------------------------------------------------------
# Cleanup
# ---------------------------------------------------------

client.close()
