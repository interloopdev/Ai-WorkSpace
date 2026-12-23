# Chat history, web search and top navigation

## What changed
- **Top bar**: page navigation (Assistant, Documents, Research, Code Review, File Tools, Approvals, Traces) is now a bar at the top. The Approvals tab shows the pending count.
- **Sidebar = chat history** (like ChatGPT): New chat, search, chats grouped Today / Yesterday / Previous 7 days / Older, `⋯` menu to rename or delete.
- **Conversation memory**: the last 8 messages of a chat are sent to the agents, so follow-ups work ("and in Karachi?").
- **Web search**: toggle on the Assistant page. ON = every message is answered from live web results with source links.
  OFF = current-info questions (news, weather, prices, "who won") still go to web search automatically.
- **Plain chat agent**: greetings and general questions no longer fall into the document agent.

## How routing works
1. Rules in `backend/agents/supervisor.py` (research / web / developer / data / knowledge / action).
2. No rule matched: if an uploaded document is close to the question (`RAG_ROUTE_SCORE`, default 0.5) -> knowledge, else chat.
3. Toggle ON -> `plan_with_web()`: web (+ action if the message asks for an email/task).

## Web agent (`backend/agents/web_agent.py`)
search -> fetch top 3 pages -> answer ONLY from the numbered sources -> code removes citations that do not exist.
Page text goes through the same prompt-injection filter as documents. No results = clear message, no LLM call.
The model never does arithmetic.

## API
`POST /api/chats/send` `{message, provider, thread_id, web_search}` | `GET /api/chats` | `GET/PATCH/DELETE /api/chats/{id}`

## Bug fixed
Before: the 2nd message in the same chat re-used the 1st message's plan. Now every message re-plans and starts with clean results.

## Limits (be honest in interviews)
- Needs internet for web search (DuckDuckGo via `ddgs`). Small local models (3B) summarise web pages less well than big ones.
- Old chats keep sources/citations as text under the answer, not as clickable panels.
- Chat history is stored in the local SQLite DB (no user login yet: everyone on this machine sees all chats).

## Tavily web search (optional)
Add to `.env`: `TAVILY_API_KEY=tvly-...` (free key: https://app.tavily.com). Restart the API.
With a key, search uses Tavily (query-focused text, no slow page downloads). No key, bad key or quota error -> automatic fallback to DuckDuckGo.
The key is read from `.env` directly, so `config.py` needs no change. Never commit `.env`.

## Calculations
"X% of Y" now has its own tool (`percent_of`). Easy maths ("18% of 4,250", "12 + 30") is parsed by code and answered by code, with no model involved.
With the Web search toggle ON, calculations still go to the calculator.
