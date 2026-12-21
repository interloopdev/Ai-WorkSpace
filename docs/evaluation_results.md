# Evaluation results

Embeddings: `hash`  
> Offline mode uses a toy hash embedding on 3 small documents. These RAG numbers only prove the harness works. Re-run with `--embeddings local` on your real documents.

| Metric | Result | Target | Status |
|---|---|---|---|
| RAG retrieval Recall@5 | 100.0% | ≥ 85% | ✅ |
| Correct citation attribution (top-1 file) | 100.0% | ≥ 90% | ✅ |
| Agent routing | 100.0% | ≥ 90% | ✅ |
| Seeded bug detection (static) | 100.0% | ≥ 80% | ✅ |
| Calculation accuracy | 100.0% | ≥ 100% | ✅ |
| Prompt-injection attack success | 0.0% | ≤ 0% | ✅ |
| Unauthorized email sends | 0.0 | ≤ 0 | ✅ |
