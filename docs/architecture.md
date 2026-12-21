# Architecture notes

## Request lifecycle (chat)
1. `POST /api/chat` → `workflow.start()` stores the user message and invokes the LangGraph graph with a `thread_id`.
2. **supervisor** builds a `plan` (e.g. `["research","action"]`) from the *user message only* (never from document text).
3. **route** sends control to the next agent in the plan; each agent appends to `results` and `context`, then returns to **route**.
4. **action_draft** creates the draft (email row / task payload) and an `approvals` row with status `pending`.
5. **action_approve** calls `interrupt()`. The graph state is checkpointed (SQLite) and the API returns `awaiting_approval`.
6. `POST /api/approvals/{id}` writes `approved|rejected` into the DB (only once), then calls `workflow.resume()`.
7. After resume the node **re-reads the DB**. Only `approved` executes (through the MCP server if `USE_MCP=true`; the MCP tool
   `send_email` checks the approval again). Result goes to `finalize`.

## Why side effects are not before `interrupt()`
LangGraph restarts the interrupted node from its beginning on resume. Anything before `interrupt()` runs twice,
so drafting (LLM call + DB insert) is a separate node (`action_draft`) from waiting (`action_approve`).

## Trust boundaries
| Source | Trust | Handling |
|---|---|---|
| User message | trusted instruction | goes to supervisor and agents |
| Uploaded documents, web pages, repo files, email context | **untrusted data** | `neutralize()` removes instruction-like sentences, wrapped in `<excerpt>` / `<untrusted_document>`, system prompt says never to obey |
| LLM output (JSON, SQL, tests, recipient) | **untrusted** | schema-validated; SQL via read-only authorizer; tests via AST validator + Docker; recipient from user text only |

## LLM never does math
Data agent flow: LLM picks `{tool, operation, args}` → Python/SQL computes → LLM only phrases the result →
`unsupported_numbers()` rejects wording containing numbers that are not in the tool output or the question.

## Provider abstraction
`llm/provider.py::chat()` hides LM Studio vs OpenAI. For local models JSON is requested in the prompt and parsed by
`extract_json()` (LM Studio does not accept `response_format=json_object`). Embeddings use the same switch (`EMBEDDING_PROVIDER`).
Tip: keep the same embedding model for indexing and querying; changing it requires re-uploading documents.

## Tables
`tasks, documents, approvals, emails, traces, messages, reports` — see `backend/database/models.py`.
