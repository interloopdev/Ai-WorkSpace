"""Streamlit UI. Run: streamlit run frontend/streamlit_app.py"""
import os

import pandas as pd
import requests
import streamlit as st

API = os.getenv("API_URL", "http://localhost:8000/api")
st.set_page_config(page_title="AI Workspace", page_icon="💬", layout="wide")


def api(method: str, path: str, **kw):
    try:
        r = requests.request(method, f"{API}{path}", timeout=600, **kw)
        if r.status_code >= 400:
            st.error(f"API error {r.status_code}: {r.json().get('detail', r.text)}")
            return None
        return r.json()
    except requests.ConnectionError:
        st.error("Cannot reach the backend. Start it with: uvicorn backend.main:app --reload")
        return None


with st.sidebar:
    st.title("AI Workspace")
    provider = st.radio("Model provider", ["local", "openai"], help="local = LM Studio, openai = cloud")
    health = api("GET", "/health")
    if health:
        st.caption(f"Default: {health['default_provider']} · Embeddings: {health['embedding_provider']} · MCP: {health['mcp']}")
    pending = api("GET", "/approvals", params={"status": "pending"}) or []
    st.metric("Pending approvals", len(pending))

tabs = st.tabs(["💬 Chat", "📄 Documents", "🔎 Research", "🛠️ Code Review", "✅ Approvals", "📈 Traces"])


def show_result(res: dict):
    st.markdown(res.get("answer", ""))
    if res.get("plan"):
        st.caption("Plan: " + " → ".join(res["plan"]))
    if res.get("citations"):
        with st.expander(f"Citations ({len(res['citations'])})"):
            for c in res["citations"]:
                warn = " ⚠️ contained suspicious instructions (removed)" if c.get("flagged") else ""
                st.markdown(f"**[{c['n']}] {c['filename']} · page {c['page']}** · score {c['score']}{warn}")
                st.caption(c["snippet"])
    if res.get("sources"):
        with st.expander("Sources"):
            for s in res["sources"]:
                st.markdown(f"[{s['n']}] [{s.get('title') or s['url']}]({s['url']})")


with tabs[0]:
    st.session_state.setdefault("history", [])
    st.session_state.setdefault("thread", None)
    for m in st.session_state.history:
        with st.chat_message(m["role"]):
            st.markdown(m["content"])
    if prompt := st.chat_input("Ask about your documents, request research, a code review, a calculation or an email…"):
        st.session_state.history.append({"role": "user", "content": prompt})
        with st.chat_message("user"):
            st.markdown(prompt)
        with st.chat_message("assistant"), st.spinner("Agents working…"):
            res = api("POST", "/chat", json={"message": prompt, "provider": provider, "thread_id": st.session_state.thread})
            if res:
                st.session_state.thread = res["thread_id"]
                show_result(res)
                st.session_state.history.append({"role": "assistant", "content": res["answer"]})
                if res["status"] == "awaiting_approval":
                    st.warning("Waiting for approval — open the ✅ Approvals tab.")

with tabs[1]:
    up = st.file_uploader("Upload PDF, DOCX, TXT, MD or CSV", type=["pdf", "docx", "txt", "md", "csv"])
    if up and st.button("Index document"):
        with st.spinner("Chunking and embedding…"):
            r = api("POST", "/documents/upload", files={"file": (up.name, up.getvalue())})
        if r:
            st.success(f"Indexed {r['chunks']} chunks from {r['pages']} page(s). "
                       f"Flagged chunks: {r['flagged_chunks']}")
    docs = api("GET", "/documents") or []
    if docs:
        st.dataframe(pd.DataFrame(docs), use_container_width=True)
        victim = st.selectbox("Delete document", [""] + [d["id"] for d in docs])
        if victim and st.button("Delete"):
            api("DELETE", f"/documents/{victim}")
            st.rerun()

with tabs[2]:
    topic = st.text_input("Research topic", "Compare popular Python AI agent frameworks")
    email_to = st.text_input("Email report to (optional — needs your approval)")
    if st.button("Run research"):
        with st.spinner("Searching, verifying sources, writing report…"):
            res = api("POST", "/research", json={"topic": topic, "provider": provider, "email_to": email_to or None})
        if res:
            show_result(res)
            r0 = (res.get("results") or [{}])[0]
            if r0.get("rejected"):
                with st.expander("Rejected sources"):
                    st.json(r0["rejected"])
            st.download_button("Download report (.md)", res["results"][0]["answer"], "report.md")

with tabs[3]:
    repo = st.text_input("Repository path (inside allowed REPO_ROOTS)", "sample_data/buggy_repo")
    gen = st.checkbox("Generate tests", True)
    run = st.checkbox("Run generated tests in Docker sandbox", False)
    if st.button("Review code"):
        with st.spinner("Scanning and reviewing…"):
            res = api("POST", "/code-review", json={"repo_path": repo, "provider": provider, "generate_tests": gen, "run_tests": run})
        if res:
            r0 = res["results"][0]
            st.subheader("Static findings")
            st.dataframe(pd.DataFrame(r0.get("findings", [])), use_container_width=True)
            st.subheader("Review")
            st.markdown(r0["answer"])
            if r0.get("tests"):
                st.subheader("Generated tests")
                st.code(r0["tests"]["code"], language="python")
                st.json(r0["tests"]["run_result"])

with tabs[4]:
    rows = api("GET", "/approvals") or []
    if not rows:
        st.info("No approvals yet. Try: 'Draft an email to bob@example.com saying the report is ready'.")
    for a in rows:
        p = a["payload"]
        with st.expander(f"#{a['id']} · {a['kind']} · {a['status']}", expanded=a["status"] == "pending"):
            if a["kind"] == "email":
                st.markdown(f"**To:** {p['to']}  \n**Subject:** {p['subject']}")
                st.text(p["body"])
            else:
                st.json(p)
            if a["status"] == "pending":
                c1, c2 = st.columns(2)
                if c1.button("✅ Approve", key=f"ok{a['id']}"):
                    if api("POST", f"/approvals/{a['id']}", json={"decision": "approve"}):
                        st.rerun()
                if c2.button("🛑 Reject", key=f"no{a['id']}"):
                    if api("POST", f"/approvals/{a['id']}", json={"decision": "reject"}):
                        st.rerun()
    st.subheader("Outbox (mock email)")
    em = api("GET", "/emails") or []
    if em:
        st.dataframe(pd.DataFrame(em)[["id", "to_addr", "subject", "status", "sent_at"]], use_container_width=True)

with tabs[5]:
    tr = api("GET", "/traces") or []
    if tr:
        st.dataframe(pd.DataFrame(tr)[["ts", "thread_id", "agent", "tool", "provider", "duration_ms", "tokens", "result"]],
                     use_container_width=True)
    else:
        st.info("Traces appear after your first request.")
