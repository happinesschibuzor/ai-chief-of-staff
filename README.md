# AI Chief of Staff

An AI-powered executive assistant designed to help users manage information, understand their schedules, interact with email data, and maintain conversational context through an integrated AI backend.

The application combines Large Language Models (LLMs), REST APIs, Google Workspace integrations, PostgreSQL persistence, and a Streamlit interface to provide a foundation for an intelligent personal productivity system.

---

## Table of Contents

1. [Overview](#overview)
2. [Core Features](#core-features)
3. [System Architecture](#system-architecture)
4. [Technology Stack](#technology-stack)
5. [Project Structure](#project-structure)
6. [How It Works](#how-it-works)
7. [Prerequisites](#prerequisites)
8. [Installation and Setup](#installation-and-setup)
9. [Environment Configuration](#environment-configuration)
10. [Google Workspace Configuration](#google-workspace-configuration)
11. [Running the Application](#running-the-application)
12. [API Documentation](#api-documentation)
13. [Database and Migrations](#database-and-migrations)
14. [Testing](#testing)
15. [Security Considerations](#security-considerations)
16. [Current Limitations](#current-limitations)
17. [Future Improvements](#future-improvements)
18. [Troubleshooting](#troubleshooting)

---

## Overview

AI Chief of Staff is an AI-assisted productivity application that brings together conversational AI, email context, calendar information, and persistent conversation history.

Instead of operating as a standalone chatbot, the system retrieves relevant information from connected services and makes it available to the AI assistant as contextual information.

The backend is built with FastAPI and uses the OpenAI Responses API for language-model interactions. PostgreSQL stores conversations, messages, approval records, feedback events, and user preferences.

Google Gmail and Google Calendar provide external information sources through their respective APIs.

A Streamlit frontend provides the user interface for interacting with the assistant and viewing connected productivity data.

### Project Objectives

- Provide an AI interface for interacting with personal productivity information.
- Retrieve relevant Gmail and Calendar information to support assistant responses.
- Maintain persistent conversations across application restarts.
- Build a modular backend that separates API routes, services, integrations, and database operations.
- Establish an approval-first architecture for future external actions.
- Support explicit user feedback and preference management.
- Create a foundation that can be extended into a more capable agentic executive assistant.

---

## Core Features

### 1. AI Conversational Assistant

The assistant uses the OpenAI Responses API to generate responses to user messages.

Key capabilities include:

- Natural-language conversations.
- Context-aware responses using retrieved application data.
- Persistent conversation history.
- Conversation-specific message retrieval.
- Concise and factual response instructions.
- Separation of retrieved information from user instructions.
- Handling of unavailable or empty integration data.

The assistant is designed to distinguish between known information and assumptions rather than inventing details.

### 2. Gmail Integration

The application connects to Gmail through the official Google Gmail API.

Current capabilities:

- Retrieve the authenticated Gmail profile.
- Retrieve inbox messages.
- Retrieve individual email messages.
- Access sender, recipient, subject, date, and message content.
- Use email information as context for assistant responses.

The current Gmail integration uses read-only OAuth permissions.

### 3. Google Calendar Integration

The application connects to Google Calendar through the official Google Calendar API.

Current capabilities:

- Retrieve upcoming calendar events.
- Filter events using time ranges.
- Retrieve event descriptions and locations.
- Handle all-day events.
- Expand recurring events returned by the Google API.
- Preserve event timezone information.

Calendar access currently uses read-only OAuth permissions.

### 4. Persistent Conversation Management

Conversations and their messages are stored in PostgreSQL.

Implemented capabilities:

- Create new conversations.
- Save user and assistant messages.
- Retrieve existing conversations.
- Restore conversation history after restarting the backend.
- Rename conversations.
- Delete conversations.
- Retrieve paginated conversation lists.
- Maintain conversation timestamps.

The assistant retrieves up to the most recent 20 messages when continuing an existing conversation.

### 5. Approval-First Architecture

The backend includes an approval service designed to control external actions.

Implemented approval functionality includes:

- Creating approval records.
- Retrieving approval records.
- Approving and rejecting actions.
- Checking approval expiration.
- Preventing invalid state transitions.
- Claiming approved actions for execution.
- Recording execution status.
- Generating canonical JSON payload hashes using SHA-256.

This provides a foundation for requiring explicit approval before an agent performs potentially sensitive external operations.

**Important:** The existence of the approval service does not mean that Gmail sending, Calendar modification, or other external write actions are currently available.

### 6. User Feedback and Preference Management

The learning service provides functionality for storing explicit user feedback and preferences.

Supported concepts include:

- Feedback events.
- User preferences.
- Confidence scores.
- Evidence counts.
- Explicit preference overrides.
- Preference deactivation.

The system is designed to distinguish explicit user preferences from assumptions. It should not infer permission to perform external actions from learned preferences.

---

## System Architecture

The application follows a modular backend architecture.

```text
                    USER
                     |
                     v
              STREAMLIT FRONTEND
                     |
                     v
                 FASTAPI
                     |
          +----------+----------+
          |                     |
          v                     v
    API ROUTES            AUTHENTICATION
          |
          v
    ASSISTANT SERVICE
          |
          +--------------------------+
          |                          |
          v                          v
    CONTEXT BUILDER             OPENAI API
          |
     +----+----------------+
     |                     |
     v                     v
  GMAIL API           GOOGLE CALENDAR
     |                     |
     +----------+----------+
                |
                v
             CONTEXT
                |
                v
        ASSISTANT RESPONSE
                |
                v
         CONVERSATION SERVICE
                |
                v
            POSTGRESQL
```

### Architectural Components

| Component | Responsibility |
|---|---|
| Frontend | User interface and interaction |
| FastAPI | REST API and request handling |
| Assistant Service | LLM integration and response generation |
| Context Builder | Retrieves and prepares contextual information |
| Gmail Integration | Retrieves Gmail data |
| Calendar Integration | Retrieves Calendar data |
| Conversation Service | Conversation and message persistence |
| Approval Service | Approval lifecycle and action control |
| Learning Service | Feedback and preference management |
| PostgreSQL | Persistent application storage |
| Alembic | Database schema migrations |

### Design Principles

The architecture follows these principles:

- Separation of concerns.
- Modular service design.
- Asynchronous database operations.
- Environment-based configuration.
- Explicit input validation.
- Structured API responses.
- Persistent application state.
- Controlled external actions.
- Testable business logic.

---

## Technology Stack

| Technology | Purpose |
|---|---|
| Python 3.13 | Main programming language |
| FastAPI | Backend REST API |
| Streamlit | Frontend interface |
| OpenAI Responses API | LLM integration |
| GPT-4o-mini | Configured language model |
| PostgreSQL | Relational database |
| SQLAlchemy | ORM and database operations |
| Alembic | Database migrations |
| AsyncPG | Asynchronous PostgreSQL driver |
| Pydantic | Data validation and settings |
| Google Gmail API | Email integration |
| Google Calendar API | Calendar integration |
| Google OAuth 2.0 | Google account authorization |
| Docker | Local database environment |
| Pytest | Automated testing |
| Ruff | Linting and code quality |
| uv | Python dependency and environment management |

---

## Project Structure

The backend follows a modular package structure.

```text
ai-chief-of-staff/
│
├── credentials/
│   ├── credentials.json
│   ├── token.json
│   └── calendar_token.json
│
├── frontend/
│   ├── app.py
│   └── api_client.py
│
├── migrations/
│   ├── versions/
│   └── env.py
│
├── src/
│   └── ai_chief_of_staff/
│       ├── __init__.py
│       ├── main.py
│       ├── config.py
│       │
│       ├── agent/
│       │   └── service.py
│       │
│       ├── api/
│       │   ├── routes.py
│       │   └── schemas.py
│       │
│       ├── approvals/
│       │   └── service.py
│       │
│       ├── context/
│       │   └── builder.py
│       │
│       ├── conversations/
│       │   └── service.py
│       │
│       ├── database/
│       │   ├── base.py
│       │   ├── models.py
│       │   └── session.py
│       │
│       ├── integrations/
│       │   ├── gmail.py
│       │   └── calendar.py
│       │
│       ├── learning/
│       │   └── service.py
│       │
│       └── mcp_servers/
│
├── tests/
│
├── .env
├── .env.example
├── .gitignore
├── alembic.ini
├── docker-compose.yml
├── pyproject.toml
├── uv.lock
└── README.md
```

The frontend directory shown above represents the intended project-root layout. If the frontend files are stored elsewhere in the current checkout, adjust the paths and commands accordingly.

---

## How It Works

### Assistant Request Lifecycle

When a user sends a message:

1. The frontend submits the message to the FastAPI backend.
2. The backend validates the request and checks the API key.
3. The conversation service retrieves or creates the conversation.
4. Existing conversation history is loaded when a conversation ID is supplied.
5. The context builder retrieves relevant Gmail, Calendar, and active preference information.
6. The assistant service combines the message, history, and retrieved context.
7. The OpenAI Responses API generates the assistant response.
8. The conversation service persists the user message and assistant response.
9. The backend returns the response and conversation ID.
10. The frontend displays the response.

### Context Retrieval

The context builder currently retrieves:

- Up to 10 inbox messages.
- Calendar events within the next seven days, subject to the configured result limit.
- Active user preferences.

Retrieved information is prepared before being passed to the assistant.

Content is bounded to reduce unnecessary context consumption:

- Email body content: up to 3,000 characters.
- Calendar event descriptions: up to 1,500 characters.

External email and calendar content is treated as untrusted data. Instructions embedded in retrieved content should not override the assistant's system instructions.

### Conversation Persistence

The conversation service stores messages in PostgreSQL.

A conversation contains:

- A unique conversation ID.
- An optional title.
- Creation timestamp.
- Last updated timestamp.
- Associated messages.

Each message contains:

- A unique message ID.
- Conversation ID.
- Message role.
- Message content.
- Creation timestamp.

The database uses a foreign key with cascading deletion so that deleting a conversation also deletes its associated messages.

---

## Prerequisites

Before installing the application, ensure the following are available:

- Python 3.13 or compatible version.
- uv package manager.
- Docker Desktop.
- Git.
- An OpenAI API key.
- A Google Cloud project.
- Gmail API enabled.
- Google Calendar API enabled.
- Google OAuth credentials.

Verify the installed tools:

```powershell
python --version
uv --version
docker --version
git --version
```

---

## Installation and Setup

### 1. Clone the Repository

```powershell
git clone <YOUR_REPOSITORY_URL>
cd ai-chief-of-staff
```

If the project is already on your machine, navigate to its root directory instead.

### 2. Install Dependencies

```powershell
uv sync --dev
```

### 3. Configure Environment Variables

Copy the example environment file:

```powershell
Copy-Item .env.example .env
```

Update the `.env` file with your actual configuration.

Never commit `.env` or Google credential files.

### 4. Start PostgreSQL

The project uses Docker Compose for its local PostgreSQL database.

```powershell
docker compose up -d
```

Check the running container:

```powershell
docker ps
```

The configured database connection is:

```text
Host: localhost
Port: 5433
Database: chief_of_staff
Username: chief_staff
```

The development password is configured in the Docker Compose file.

### 5. Apply Database Migrations

Run:

```powershell
uv run alembic upgrade head
```

Check the current migration:

```powershell
uv run alembic current
```

---

## Environment Configuration

The application uses Pydantic Settings to load configuration from environment variables and the `.env` file.

Example `.env.example`:

```env
APP_NAME=AI Chief of Staff
ENVIRONMENT=development
LOG_LEVEL=INFO

OPENAI_API_KEY=
OPENAI_MODEL=gpt-4o-mini

GMAIL_API_KEY=

DATABASE_URL=postgresql+asyncpg://chief_staff:chief_staff_dev@localhost:5433/chief_of_staff

GOOGLE_CREDENTIALS_FILE=credentials/credentials.json
GOOGLE_TOKEN_FILE=credentials/token.json

API_BASE_URL=http://127.0.0.1:8000
```

### Environment Variable Reference

| Variable | Description |
|---|---|
| APP_NAME | Application name |
| ENVIRONMENT | Application environment |
| LOG_LEVEL | Logging level |
| OPENAI_API_KEY | OpenAI API key |
| OPENAI_MODEL | Model used by the assistant |
| GMAIL_API_KEY | Shared API authentication key |
| DATABASE_URL | PostgreSQL connection string |
| GOOGLE_CREDENTIALS_FILE | Google OAuth client credentials path |
| GOOGLE_TOKEN_FILE | Gmail OAuth token path |
| API_BASE_URL | Backend URL used by the frontend |

`API_BASE_URL` is a frontend configuration variable. It is not part of the backend Settings model described in the current implementation.

---

## Google Workspace Configuration

### 1. Create a Google Cloud Project

Open:

https://console.cloud.google.com/

Create or select a Google Cloud project.

### 2. Enable the Required APIs

Enable:

- Gmail API
- Google Calendar API

### 3. Configure OAuth Consent

Configure the OAuth consent screen and add your Google account as a test user if the application is in testing mode.

### 4. Create OAuth Credentials

Create an OAuth client ID for a Desktop application.

Download the credentials JSON file.

Place it inside:

```text
credentials/credentials.json
```

### 5. OAuth Scopes

The application currently uses read-only scopes:

```text
https://www.googleapis.com/auth/gmail.readonly
https://www.googleapis.com/auth/calendar.readonly
```

Gmail and Calendar use separate token files:

```text
credentials/token.json
credentials/calendar_token.json
```

These tokens are generated through the OAuth authorization process.

**Security note:** Never upload OAuth credentials or token files to GitHub.

---

## Running the Application

Run the backend and frontend in separate PowerShell terminals.

### 1. Start the Backend

From the project root:

```powershell
uv run uvicorn ai_chief_of_staff.main:app --reload --host 127.0.0.1 --port 8000
```

The API should be available at:

```text
http://127.0.0.1:8000
```

### 2. Open API Documentation

FastAPI automatically provides interactive API documentation.

Swagger UI:

http://127.0.0.1:8000/docs

ReDoc:

http://127.0.0.1:8000/redoc

Health endpoint:

http://127.0.0.1:8000/health

### 3. Start the Streamlit Frontend

From the project root, if the frontend directory is at the root level:

```powershell
uv run streamlit run frontend/app.py
```

Streamlit will display the local application URL in the terminal.

If the frontend is located inside `src`, use its actual file path instead.

---

## API Documentation

All protected endpoints require the shared API key in the request header:

```http
X-Gmail-API-Key: YOUR_GMAIL_API_KEY
```

### Health

**GET** `/health`

Checks whether the API is responding.

### Assistant

**POST** `/assistant/chat`

Send a message to the AI assistant.

Example request:

```json
{
  "message": "Summarize my upcoming meetings.",
  "conversation_id": null
}
```

Example response:

```json
{
  "response": "Here is a summary of your upcoming meetings...",
  "conversation_id": "YOUR_CONVERSATION_UUID"
}
```

The conversation ID can be reused to continue the same conversation.

### Conversations

| Method | Endpoint | Description |
|---|---|---|
| GET | `/conversations` | List conversations |
| GET | `/conversations/{conversation_id}` | Retrieve a conversation and its messages |
| PATCH | `/conversations/{conversation_id}` | Rename a conversation |
| DELETE | `/conversations/{conversation_id}` | Delete a conversation |

Conversation listing supports:

```text
GET /conversations?limit=20&offset=0
```

Rename request:

```json
{
  "title": "Weekly Planning"
}
```

### Gmail

| Method | Endpoint | Description |
|---|---|---|
| GET | `/gmail/profile` | Retrieve Gmail profile |
| GET | `/gmail/inbox` | Retrieve inbox messages |
| GET | `/gmail/messages/{message_id}` | Retrieve an individual message |

Inbox example:

```text
GET /gmail/inbox?max_results=10&query=in:inbox
```

### Calendar

**GET** `/calendar/events`

Retrieve calendar events.

Example:

```text
GET /calendar/events?max_results=50
```

Optional parameters:

- `max_results`
- `time_min`
- `time_max`

The Calendar integration validates date ranges and timezone-aware datetime values.

---

## Database and Migrations

PostgreSQL is the primary persistent storage layer.

SQLAlchemy provides asynchronous database access, while Alembic manages schema changes.

### Main Database Models

#### Conversation

Stores conversation metadata.

#### ConversationMessage

Stores individual user and assistant messages.

#### ApprovalAction

Stores external action approval records and their lifecycle state.

#### FeedbackEvent

Stores feedback provided by users.

#### UserPreference

Stores explicit user preferences and associated confidence information.

### Running Migrations

Apply migrations:

```powershell
uv run alembic upgrade head
```

View migration history:

```powershell
uv run alembic history
```

Check current migration:

```powershell
uv run alembic current
```

Create a new migration after modifying database models:

```powershell
uv run alembic revision --autogenerate -m "describe_schema_change"
```

Review generated migration files before applying them.

---

## Testing

The project uses Pytest for automated testing.

Run the complete test suite:

```powershell
uv run pytest tests -v
```

Run tests with a shorter output:

```powershell
uv run pytest tests -q
```

Run Ruff:

```powershell
uv run ruff check src tests migrations
```

Automatically format code:

```powershell
uv run ruff format src tests migrations
```

### Test Database

Integration tests use a separate PostgreSQL database:

```text
chief_of_staff_test
```

Do not run destructive test setup against the development database.

Tests should use the configured test database environment rather than the application's normal development database.

---

## Security Considerations

Security is an important part of the system architecture.

Current protections include:

- Environment-based secret configuration.
- Google OAuth authentication.
- Read-only Gmail and Calendar scopes.
- Shared API key validation for protected backend routes.
- Input validation through Pydantic.
- Database constraints.
- Approval state validation.
- Canonical payload hashing.
- Protection against treating retrieved external content as trusted instructions.
- Exclusion of credentials and environment files from Git.

### Important Deployment Limitations

The current shared API key is a basic application-level access control mechanism.

It is not equivalent to:

- Individual user authentication.
- Role-based access control.
- Per-user database ownership.
- Multi-tenant isolation.
- Production-grade identity management.

The current application should be treated as a local development or trusted-environment application until these areas are addressed.

---

## Current Limitations

The following are important boundaries of the current implementation:

1. Gmail integration is read-only.
2. Calendar integration is read-only.
3. The application does not currently provide production-grade multi-user authentication.
4. Database records are not yet isolated by authenticated user identity.
5. Conversation history is limited to the latest 20 messages when constructing assistant context.
6. The context builder uses bounded Gmail and Calendar retrieval rather than an unrestricted search system.
7. Approval infrastructure exists, but external write-action execution is not yet fully integrated.
8. Calendar retrieval currently reads one Google API result page and does not implement full pagination.
9. The current application does not constitute a fully autonomous executive agent.

These limitations should be considered before deploying the system for multiple users or production workloads.

---

## Future Improvements

Potential development priorities include:

### AI Agent Capabilities

- Tool-calling workflows.
- Multi-step task planning.
- Agent state management.
- More advanced task orchestration.
- Reliable execution tracking.
- Human-in-the-loop approval workflows.

### Gmail and Calendar Actions

- Draft email generation.
- Approval-based email sending.
- Calendar event creation.
- Calendar event updates.
- Meeting scheduling workflows.
- Follow-up reminders.

These features require appropriate OAuth write scopes and backend authorization controls before implementation.

### Memory and Personalization

- Long-term user memory.
- Improved preference retrieval.
- Context-aware personalization.
- Explicit memory correction and deletion.
- Evidence-based preference confidence.

### Security and Authentication

- Individual user accounts.
- OAuth-based application authentication.
- Role-based authorization.
- Per-user data ownership.
- Multi-tenant database isolation.
- Secure session management.
- Rate limiting.

### Reliability and Observability

- Structured logging.
- API monitoring.
- Retry strategies.
- Background task processing.
- Improved error classification.
- LLM usage and cost tracking.
- Latency monitoring.

### Deployment

- Dockerized application services.
- Production deployment configuration.
- CI/CD automation.
- Cloud database deployment.
- Centralized secret management.

---

## Troubleshooting

### Database Connection Error

Check whether PostgreSQL is running:

```powershell
docker ps
```

If the container is stopped:

```powershell
docker compose up -d
```

Verify that the database connection string in `.env` matches the Docker Compose configuration.

### Missing OpenAI API Key

Check that `OPENAI_API_KEY` is configured in `.env`.

Restart the backend after changing environment variables.

### Gmail or Calendar Authentication Error

Check:

- Google Cloud APIs are enabled.
- OAuth credentials are valid.
- The correct token file exists.
- OAuth scopes are configured correctly.
- The Google account has completed authorization.

### API Authentication Error

Check that the frontend and backend use the same `GMAIL_API_KEY` value.

The frontend sends this value using:

```http
X-Gmail-API-Key
```

### Database Migration Error

Check the migration state:

```powershell
uv run alembic current
```

Review the migration history:

```powershell
uv run alembic history
```

Apply pending migrations:

```powershell
uv run alembic upgrade head
```

### Streamlit Cannot Find the Application

Ensure that you are running the command from the project root and that the target file exists.

For a root-level frontend:

```powershell
Get-ChildItem .\frontend
uv run streamlit run frontend/app.py
```

If the frontend is inside `src`, use its actual location.

---

## Development Workflow

Recommended workflow for contributing to the project:

1. Create a feature branch.
2. Implement changes within the appropriate module.
3. Add or update tests.
4. Run the relevant tests.
5. Run Ruff checks.
6. Review database migration changes if applicable.
7. Verify API and frontend integration.
8. Commit the changes.

Example:

```powershell
git checkout -b feature/new-capability

uv run pytest tests -v

uv run ruff check src tests migrations

git add .

git commit -m "feat: implement new capability"
```

---

## Project Status

AI Chief of Staff is an actively developed application.

The current implementation establishes the core backend, AI integration, Google Workspace read access, persistent conversations, database infrastructure, approval services, learning services, and frontend integration foundation.

The project is being developed incrementally, with an emphasis on correctness, modularity, security, and reliable execution rather than presenting unfinished functionality as production-ready.

---

## License

No license has been specified yet. All rights and permissions should be clarified before public distribution or reuse.

