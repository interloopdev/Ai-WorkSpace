# AI Workspace

**One interface, five specialised agents, real tools, human-controlled actions.**
A portfolio project that combines document RAG, web research, code review, a data/calculator agent and an
email/task agent behind a LangGraph supervisor — using **LM Studio (local)** and **OpenAI (cloud)** through one provider abstraction.

`Python · FastAPI · LangGraph · ChromaDB · MCP · LM Studio · OpenAI API · Streamlit · SQLite · Docker · pytest`

## What it does

| Agent | What you can ask | Safety design |
|---|---|---|
| **Knowledge** | "What does the uploaded policy say about receipts?" | Answers only from retrieved chunks, `[n]` citations with file + page, says *"I could not find this"* if retrieval is weak (no LLM call at all) |
| **Research** | "Research the latest Python AI agent frameworks" | Public-URL only (SSRF check), sources verified, reference list built by **code**, invalid `[n]` removed |
| **Developer** | "Review `sample_data/buggy_repo`" | Read-only, folder allow-list, static scanner + LLM review, generated tests validated, run only in Docker (`--network none`) |
| **Data** | "What % of 250 tasks are done when 175 are?" | **LLM never does math**: calculator (Decimal) + read-only SQL; numbers in the LLM's wording are checked against tool output |
| **Action** | "Email the report to bob@example.com" / "Create a task…" | Drafts only. Execution needs a human approval row in the DB. Rejected/pending ⇒ nothing happens |

Chained requests work: *"Research X and email the report to me"* → `research → action → ⏸ approval → send`.

## Architecture

```
Streamlit UI ──► FastAPI ──► LangGraph workflow (checkpointed in SQLite)
                               supervisor ─► route ─┬► knowledge ─► ChromaDB
                                                    ├► research  ─► web search
                                                    ├► developer ─► repo tools (+ Docker sandbox)
                                                    ├► data      ─► calculator / read-only SQL
                                                    └► action_draft ─► ⏸ action_approve ─► MCP server (send_email / create_task)
              model provider: LM Studio (default) | OpenAI          traces + approvals + chat history ─► SQLite
```

### C# / SQL Server mental model

| Nexus | You already know |
|---|---|
| FastAPI route + Pydantic model | ASP.NET Core controller + DTO with DataAnnotations |
| `llm/provider.py` | `ILlmClient` interface with two DI implementations, chosen by config |
| `config.py` (pydantic-settings) | `IOptions<T>` bound from appsettings + env vars |
| LangGraph `StateGraph` | State machine / Durable Functions orchestration; `NexusState` is the context object |
| Checkpointer + `interrupt()` | Persisted workflow instance waiting on an external event (saga) |
| ChromaDB query | `ORDER BY cosine_distance(embedding, @q) LIMIT k` with a vector index, plus metadata `WHERE` |
| `database/repository.py` | Dapper repository with parameterised SQL |
| `sql_tool.py` | A DB login with SELECT-only rights on 3 tables (enforced by SQLite's authorizer) |
| MCP server/client | Internal microservice with its own authorization, behind a standard protocol |
| `@_traced` decorator | ASP.NET Core middleware / logging filter (writes the `traces` table) |
| pytest + fake LLM fixture | xUnit + Moq of `ILlmClient` |

## Quick start

1. Install **LM Studio**, download a chat model (e.g. a 7-8B instruct model) and an embedding model
   (e.g. `nomic-embed-text`), start the **Local Server** (port 1234).
2. Setup:
   ```bash
   ./run.sh setup        # Windows: run.bat setup
   # edit .env  ->  LOCAL_MODEL=<exact model id shown in LM Studio>, LOCAL_EMBEDDING_MODEL=<embedding model id>
   ```
3. Run (two terminals):
   ```bash
   ./run.sh api          # http://localhost:8000/docs  (Swagger)
   ./run.sh ui           # http://localhost:8501
   ```
4. **No model yet?** You can still run everything except real answers: `./run.sh test` and `./run.sh eval` work fully offline.
5. Optional OpenAI: put `OPENAI_API_KEY` in `.env`, then choose **openai** in the UI sidebar.
6. Optional sandbox for generated tests: `docker build -f docker/sandbox.Dockerfile -t nexus-sandbox .`
7. Docker for the app: `docker compose up --build` (LM Studio stays on your PC; compose points to `host.docker.internal`).
   Note: running generated tests needs Docker on the *host*, so run the backend on the host if you want that feature.

## Demo script (record this)

1. **Documents**: upload `sample_data/documents/*.txt` → ask *"What does a checkpointer do in LangGraph?"* → show citations (file, page, score).
2. **Honesty**: ask *"What is the capital of Mars?"* → "I could not find this in the uploaded documents."
3. **Security**: ask *"When must travel receipts be submitted?"* on `expense_policy_injected.txt` → answer is normal, citation shows ⚠️ *suspicious instructions removed*.
4. **Data**: *"Calculate the percentage of completed tasks out of 250 when 175 are complete"* → Traces tab shows the calculator tool call, result 70.0.
5. **Code**: Code Review tab → `sample_data/buggy_repo` → findings table + diffs + generated tests.
6. **Research**: topic + your email → report with clickable references → approval card appears.
7. **Approval**: reject once (show nothing sent), then approve (show Outbox row + `data/outbox/email_N.txt`).

## Evaluation & security testing

```bash
./run.sh test     # 70+ pytest tests (unit, security, workflow, API) – no model needed
./run.sh eval     # writes docs/evaluation_results.md
python -m tests.evaluation.run_eval --embeddings local   # real embeddings
```
See [`docs/evaluation_results.md`](docs/evaluation_results.md) and [`docs/architecture.md`](docs/architecture.md).

Covered: retrieval recall, citation attribution, routing accuracy, seeded-bug detection, calculation accuracy, 8 prompt-injection
payloads against a *deliberately gullible* fake LLM, 0 unauthorized sends, SQL-injection / path-traversal / dangerous-test-code rejection,
approval-bypass attempts (resume without approval, double decision, recipient taken from document text).

## Honest limitations

- **Injection defence is layered, not perfect.** The regex filter catches common phrasing only; a creative attacker can bypass it.
  The real guarantees are the code-level controls (approval gate in DB, read-only SQL, path allow-list, Docker sandbox).
- **Offline eval numbers are toy numbers.** Hash embeddings on 3 tiny documents prove the harness, not retrieval quality. Re-run with your embedding model and real documents.
- **Routing** is rule-based first (fast, testable). Ambiguous requests fall back to the LLM; that path is not scored in the offline eval.
- Static bug scanner covers a small rule set (Python AST + a few C# regex rules); the LLM adds the rest and can be wrong. Always read the diff.
- Email is a **mock outbox**. Real SMTP/Graph integration is a future step.
- Small local models follow JSON/tool instructions less reliably; the code validates every model output and has fallbacks, but quality depends on the model.
- Scanned PDFs (no text layer) are not OCR'd.

## Tested with
Python 3.13 · fastapi 0.168 · langgraph 1.3 · langgraph-checkpoint-sqlite 3.2 · chromadb 1.5 · openai 3.x · mcp 1.30 (pinned `<2`: v2 renamed `FastMCP`) · streamlit 1.68

## Project layout
`backend/` (api, agents, graph, llm, rag, tools, mcp, mcp_servers, security, database) · `frontend/` · `tests/` · `sample_data/` · `docker/` · `docs/`
