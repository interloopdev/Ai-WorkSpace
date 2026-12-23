"""AI WorkSpace UI (violet + amber theme). Run: streamlit run frontend/streamlit_app.py"""
import html
import io
import os
from datetime import datetime

import pandas as pd
import requests
import streamlit as st

API = os.getenv("API_URL", "http://localhost:8000/api")
st.set_page_config(page_title="AI WorkSpace", page_icon="✨", layout="wide")

CSS = """
<style>
:root { --ink:#1E1B4B; --violet:#5B21B6; --violet2:#7C3AED; --amber:#F59E0B; --soft:#F5F3FF; --line:#E4DEFA; }
.stApp { background: #FAF9FF; }
header[data-testid="stHeader"] { background: transparent; }
[data-testid="stSidebar"] { background: linear-gradient(180deg,#1E1B4B 0%,#3B0764 55%,#581C87 100%); border-right: 0; }
[data-testid="stSidebar"] * { color: #EDE9FE; }
[data-testid="stSidebar"] hr { border-color: rgba(255,255,255,.12); }
.brand { display:flex; align-items:center; gap:12px; padding: 6px 2px 4px; }
.brand .logo { width:42px;height:42px;border-radius:13px;display:flex;align-items:center;justify-content:center;flex:none;
  font-size:21px;background:linear-gradient(135deg,#F59E0B,#EC4899);box-shadow:0 8px 20px rgba(245,158,11,.35); }
.brand h1 { font-size:16px; letter-spacing:.16em; margin:0; color:#fff !important; font-weight:800; line-height:1.1; }
.brand p { font-size:9px; letter-spacing:.2em; color:#C4B5FD !important; margin:3px 0 0; }
/* ---- top navigation bar ---- */
.st-key-topbar { position:sticky; top:2.9rem; z-index:60; background:rgba(250,249,255,.94); backdrop-filter:blur(8px);
  padding:6px 0 10px; margin-bottom:10px; border-bottom:1px solid var(--line); }
.st-key-topbar [role="radiogroup"] { gap:8px; flex-wrap:wrap; }
.st-key-topbar [role="radiogroup"] label { background:#fff; border:1px solid var(--line); border-radius:99px; padding:7px 16px; transition:all .15s; }
.st-key-topbar [role="radiogroup"] label:hover { border-color:var(--violet2); }
.st-key-topbar [role="radiogroup"] label * { color:#4B5563 !important; font-weight:600; }
.st-key-topbar [role="radiogroup"] label:has(input:checked) { background:linear-gradient(90deg,#7C3AED,#DB2777); border-color:transparent; box-shadow:0 6px 16px rgba(124,58,237,.3); }
.st-key-topbar [role="radiogroup"] label:has(input:checked) * { color:#fff !important; font-weight:700; }
.st-key-topbar [data-testid="stRadioOption"] > div > div:first-child { display:none; }
/* ---- sidebar: new chat, search, history ---- */
.st-key-newchat button { width:100%; background:linear-gradient(90deg,#F59E0B,#F97316) !important; border:0 !important; border-radius:12px; padding:9px 0; }
.st-key-newchat button * { color:#1E1B4B !important; font-weight:800; }
[data-testid="stSidebar"] input { background:rgba(255,255,255,.08) !important; color:#fff !important; border-radius:10px; }
[data-testid="stSidebar"] input::placeholder { color:#A78BFA !important; }
.grp { font-size:10px; letter-spacing:.18em; color:#A78BFA !important; font-weight:700; margin:10px 0 2px 4px; }
.st-key-chatlist [data-testid="stHorizontalBlock"] { gap:2px; align-items:center; }
[data-testid="stSidebar"] .st-key-chatlist .stButton>button { width:100%; justify-content:flex-start; text-align:left; background:transparent;
  border:0; border-radius:10px; color:#EDE9FE; font-weight:500; padding:6px 10px; min-height:0; }
[data-testid="stSidebar"] .st-key-chatlist .stButton>button p { overflow:hidden; text-overflow:ellipsis; white-space:nowrap; text-align:left; width:100%; }
[data-testid="stSidebar"] .st-key-chatlist .stButton>button:hover { background:rgba(255,255,255,.12); color:#fff; }
[data-testid="stSidebar"] .st-key-chatlist .stButton>button[kind="primary"] { background:rgba(255,255,255,.18); color:#fff; font-weight:700; box-shadow:inset 3px 0 0 #F59E0B; }
[data-testid="stSidebar"] [data-testid="stPopover"] button { background:transparent; border:0; color:#C4B5FD; padding:4px 6px; min-height:0; }
[data-testid="stSidebar"] [data-testid="stPopover"] button:hover { background:rgba(255,255,255,.12); color:#fff; }
[data-testid="stSidebar"] [data-testid="stPopover"] svg, [data-testid="stSidebar"] [data-testid="stPopover"] [data-testid="stIconMaterial"] { display:none; }
.st-key-chatlist [data-testid="stVerticalBlock"] { gap:.15rem; }
[data-testid="stSidebar"] [data-baseweb="input"], [data-testid="stSidebar"] [data-baseweb="base-input"] { background:rgba(255,255,255,.1) !important; border-radius:10px; }
.block-container { padding-top:3rem !important; }
.chattitle { font-weight:700; color:var(--ink); font-size:17px; padding:2px 0; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }
.navlabel { font-size:11px; letter-spacing:.2em; color:#A78BFA !important; font-weight:700; margin:18px 0 6px; }
[data-testid="stSidebar"] [role="radiogroup"] { gap:6px; }
[data-testid="stSidebar"] [role="radiogroup"] label { background: rgba(255,255,255,.06); border:1px solid rgba(255,255,255,.08);
  border-radius:12px; padding:9px 12px; width:100%; transition: all .15s; }
[data-testid="stSidebar"] [role="radiogroup"] label:hover { background: rgba(255,255,255,.14); }
[data-testid="stSidebar"] [role="radiogroup"] label:has(input:checked) { background: linear-gradient(90deg,#F59E0B,#F97316); border-color:transparent; }
[data-testid="stSidebar"] [role="radiogroup"] label:has(input:checked) * { color:#1E1B4B !important; font-weight:700; }
[data-testid="stSidebar"] [data-testid="stRadioOption"] > div > div:first-child { display:none; }
.status { background: rgba(255,255,255,.07); border:1px solid rgba(255,255,255,.1); border-radius:14px; padding:12px 14px; margin-top:14px; font-size:13px; }
.pill { display:inline-block; padding:3px 11px; border-radius:99px; font-size:12px; font-weight:700; }
.pill.on { background:#065F46; color:#A7F3D0 !important; } .pill.off { background:#7F1D1D; color:#FECACA !important; }
.mrow { display:flex; justify-content:space-between; padding:5px 0; border-bottom:1px solid rgba(255,255,255,.08); font-size:12px; }
.mrow:last-child { border:0; } .mrow b { font-family:monospace; color:#fff; }
.hero { border-radius:24px; padding:30px 36px; margin-bottom:18px; color:#fff; position:relative; overflow:hidden;
  background: linear-gradient(120deg,#4C1D95 0%,#7C3AED 55%,#DB2777 100%); box-shadow:0 18px 40px rgba(91,33,182,.28); }
.hero:after { content:""; position:absolute; right:-60px; top:-60px; width:260px; height:260px; border-radius:50%; background:rgba(245,158,11,.22); }
.hero .tag { display:inline-block; background:rgba(255,255,255,.16); border:1px solid rgba(255,255,255,.3); border-radius:99px;
  padding:3px 14px; font-size:11px; letter-spacing:.2em; font-weight:700; }
.hero h2 { color:#fff; font-size:38px; margin:10px 0 6px; font-weight:800; }
.hero p { color:#EDE9FE; font-size:15px; max-width:760px; margin:0; position:relative; z-index:1; }
.cards { display:grid; grid-template-columns:repeat(5,1fr); gap:14px; margin-bottom:18px; }
.card { background:#fff; border:1px solid var(--line); border-radius:18px; padding:18px; box-shadow:0 6px 18px rgba(91,33,182,.06); }
.card .ic { width:46px;height:46px;border-radius:14px;display:flex;align-items:center;justify-content:center;font-size:22px;
  background:linear-gradient(135deg,#EDE9FE,#FDE68A); margin-bottom:12px; }
.card h4 { margin:0 0 6px; color:var(--ink); font-size:16px; } .card p { margin:0; color:#6B7280; font-size:13px; line-height:1.4; }
.tooltip { border-left:5px solid var(--amber); background:#fff; border-radius:14px; padding:14px 18px; margin:6px 0 14px;
  border:1px solid var(--line); border-left:5px solid var(--amber); } .tooltip b { color:var(--ink); font-size:17px; } .tooltip span { color:#6B7280; font-size:13px; display:block; margin-top:3px; }
.stTabs [data-baseweb="tab-list"] { gap:6px; border-bottom:1px solid var(--line); }
.stTabs [data-baseweb="tab"] { color:#6B7280; } .stTabs [aria-selected="true"] { color:var(--violet) !important; font-weight:700; }
.stTabs [data-baseweb="tab-highlight"] { background:var(--amber) !important; }
.stButton>button, .stDownloadButton>button { border-radius:12px; border:1px solid var(--violet); color:var(--violet); font-weight:600; }
.stButton>button[kind="primary"], .stDownloadButton>button[kind="primary"] { background:linear-gradient(90deg,#7C3AED,#DB2777); color:#fff; border:0; }
.stButton>button:hover, .stDownloadButton>button:hover { border-color:var(--amber); color:var(--amber); }
.stButton>button[kind="primary"]:hover, .stDownloadButton>button[kind="primary"]:hover { color:#fff; filter:brightness(1.12); }
[data-testid="stFileUploaderDropzone"] { border:2px dashed #A78BFA; background:#F5F3FF; border-radius:16px; }
[data-testid="stSidebar"] [data-testid="stMetric"] { background:rgba(255,255,255,.08); border:1px solid rgba(255,255,255,.12); border-radius:14px; padding:8px 14px; margin-top:12px; }
[data-testid="stSidebar"] [data-testid="stMetricValue"], [data-testid="stSidebar"] [data-testid="stMetricLabel"] * { color:#fff !important; }
.main [data-testid="stMetric"], section.main [data-testid="stMetric"] { background:#fff; border:1px solid var(--line); border-radius:14px; padding:10px 14px; }
@media (max-width: 900px) { .cards { grid-template-columns:1fr 1fr; } .hero h2 { font-size:28px; } }
</style>
"""
st.markdown(CSS, unsafe_allow_html=True)


def api(method: str, path: str, raw: bool = False, **kw):
    try:
        r = requests.request(method, f"{API}{path}", timeout=900, **kw)
        if r.status_code >= 400:
            try:
                detail = r.json().get("detail", r.text)
            except ValueError:
                detail = r.text
            st.error(f"API error {r.status_code}: {detail}")
            return None
        return r if raw else r.json()
    except requests.ConnectionError:
        st.error("Cannot reach the backend. Start it with: .\\run.bat api")
        return None


def hero(tag, title, text):
    st.markdown(f'<div class="hero"><span class="tag">{tag}</span><h2>{title}</h2><p>{text}</p></div>', unsafe_allow_html=True)


def tip(title, text):
    st.markdown(f'<div class="tooltip"><b>{title}</b><span>{text}</span></div>', unsafe_allow_html=True)


# ------------------------------------------------ navigation + sidebar (chat history)
PAGE_KEYS = ["assistant", "documents", "research", "code", "tools", "approvals", "traces"]
PAGE_LABELS = {"assistant": "💬 Assistant", "documents": "📄 Documents", "research": "🔎 Research", "code": "🛠️ Code Review",
               "tools": "🧰 File Tools", "approvals": "✅ Approvals", "traces": "📈 Traces"}
_start = st.query_params.get("page", "assistant")  # deep link: ?page=tools
st.session_state.setdefault("page", _start if _start in PAGE_KEYS else "assistant")
st.session_state.setdefault("history", [])
st.session_state.setdefault("thread", None)
st.session_state.setdefault("last", None)


def _reset_chat():
    st.session_state.update(history=[], thread=None, last=None, page="assistant")


def _open_chat(tid: str):
    d = api("GET", f"/chats/{tid}")
    if d:
        st.session_state.update(history=[{"role": m["role"], "content": m["content"]} for m in d["messages"]],
                                thread=tid, last=None, page="assistant")


def _rename(tid: str):
    title = (st.session_state.get(f"rn_{tid}") or "").strip()
    if title:
        api("PATCH", f"/chats/{tid}", json={"title": title})


def _delete(tid: str):
    if api("DELETE", f"/chats/{tid}") is not None and st.session_state.thread == tid:
        _reset_chat()


def _group(ts: str) -> str:
    try:
        days = (datetime.now().astimezone().date() - datetime.fromisoformat(ts).astimezone().date()).days
    except ValueError:
        return "Older"
    return "Today" if days <= 0 else "Yesterday" if days == 1 else "Previous 7 days" if days <= 7 else "Older"


CHATS = api("GET", "/chats") or []
TITLES = {c["thread_id"]: c["title"] for c in CHATS}

with st.sidebar:
    st.markdown('<div class="brand"><div class="logo">✨</div><div><h1>AI WORKSPACE</h1><p>YOUR PRIVATE AI HUB</p></div></div>', unsafe_allow_html=True)
    st.button("＋  New chat", key="newchat", on_click=_reset_chat, use_container_width=True)
    q = st.text_input("Search chats", placeholder="🔍  Search chats", label_visibility="collapsed", key="chatq").strip().lower()
    shown = [c for c in CHATS if q in c["title"].lower()]
    with st.container(height=330, border=False, key="chatlist"):
        if not shown:
            st.caption("No chats yet. Ask something!" if not CHATS else "No chat matches your search.")
        last_group = None
        for c in shown:
            g = _group(c["updated_at"])
            if g != last_group:
                st.markdown(f'<div class="grp">{g.upper()}</div>', unsafe_allow_html=True)
                last_group = g
            tid = c["thread_id"]
            c1, c2 = st.columns([6, 1.4])
            c1.button(c["title"], key=f"open_{tid}", on_click=_open_chat, args=(tid,), use_container_width=True,
                      type="primary" if tid == st.session_state.thread else "secondary")
            with c2.popover("⋯", use_container_width=True):
                st.text_input("Rename chat", value=c["title"], key=f"rn_{tid}", max_chars=120)
                st.button("Save name", key=f"sv_{tid}", on_click=_rename, args=(tid,), use_container_width=True)
                st.button("🗑️ Delete chat", key=f"dl_{tid}", on_click=_delete, args=(tid,), use_container_width=True)
    st.markdown("<hr>", unsafe_allow_html=True)
    provider = st.radio("Model provider", ["local", "openai"], horizontal=True, help="local = Ollama / LM Studio, openai = cloud")
    stt = api("GET", "/tools/status") or {}
    online = stt.get("local_online")
    st.markdown(
        f'<div class="status"><span class="pill {"on" if online else "off"}">● Ollama {"online" if online else "offline"}</span>'
        f'<div class="mrow"><span>Chat</span><b>{stt.get("chat_model", "-")}</b></div>'
        f'<div class="mrow"><span>Vision</span><b>{stt.get("vision_model", "-")}</b></div></div>', unsafe_allow_html=True)

pending = api("GET", "/approvals", params={"status": "pending"}) or []
if pending:
    PAGE_LABELS["approvals"] = f"✅ Approvals ({len(pending)})"
with st.container(key="topbar"):
    page = st.radio("Navigation", PAGE_KEYS, format_func=PAGE_LABELS.get, horizontal=True, label_visibility="collapsed", key="page")


def show_extras(res: dict):
    if res.get("plan"):
        st.caption("Plan: " + " → ".join(res["plan"]))
    if res.get("citations"):
        with st.expander(f"Citations ({len(res['citations'])})"):
            for c in res["citations"]:
                warn = " ⚠️ contained suspicious instructions (removed)" if c.get("flagged") else ""
                st.markdown(f"**[{c['n']}] {c['filename']} · page {c['page']}** · score {c['score']}{warn}")
                st.caption(c["snippet"])
    if res.get("sources"):
        with st.expander(f"🌐 Sources ({len(res['sources'])})"):
            for src in res["sources"]:
                warn = " ⚠️ page had suspicious instructions (removed)" if src.get("flagged") else ""
                st.markdown(f"[{src['n']}] [{src.get('title') or src['url']}]({src['url']}){warn}")


def show_result(res: dict):
    st.markdown(res.get("answer", ""))
    show_extras(res)


# ------------------------------------------------ pages
EXAMPLES = ["What is the weather in Lahore right now?", "What does my uploaded document say about refunds?",
            "Calculate 18% of 4,250", "Explain what a LangGraph checkpointer is"]


def page_assistant():
    ss = st.session_state
    left, right = st.columns([3.2, 1.3], vertical_alignment="center")
    with right:
        web_on = st.toggle("🌐 Web search", key="web_on", help="ON: every message is answered from live web results with source links. "
                           "OFF: questions about current info (news, weather, prices) still go to web search automatically.")
    with left:
        if ss.history:
            st.markdown(f'<div class="chattitle">{html.escape(TITLES.get(ss.thread) or ss.history[0]["content"][:45])}</div>', unsafe_allow_html=True)
        else:
            st.caption("New chat")
    if not ss.history:
        hero("ASSISTANT", "How can I help?", "Chat, ask about your documents, search the web, request research, a code review, a calculation or a drafted email. "
             "Every action waits for your approval.")
        cols = st.columns(len(EXAMPLES))
        for col, ex in zip(cols, EXAMPLES):
            col.button(ex, key=f"ex_{ex}", use_container_width=True, on_click=lambda t=ex: ss.update(queued=t))
    for m in ss.history:
        with st.chat_message(m["role"]):
            st.markdown(m["content"])
    if ss.last and ss.last.get("thread_id") == ss.thread and ss.history and ss.history[-1]["role"] == "assistant":
        show_extras(ss.last)
        if ss.last.get("status") == "awaiting_approval":
            st.warning("Waiting for approval — open the ✅ Approvals page.")

    prompt = st.chat_input("Message AI WorkSpace…") or ss.pop("queued", None)
    if prompt:
        ss.history.append({"role": "user", "content": prompt})
        with st.chat_message("user"):
            st.markdown(prompt)
        with st.chat_message("assistant"), st.spinner("Searching the web…" if web_on else "Agents working…"):
            res = api("POST", "/chats/send", json={"message": prompt, "provider": provider,
                                                    "thread_id": ss.thread, "web_search": web_on})
        if res:
            ss.thread, ss.last = res["thread_id"], res
            ss.history.append({"role": "assistant", "content": res["answer"]})
            st.rerun()  # refresh so the new chat shows up in the sidebar
        ss.history.pop()  # request failed: the error stays on screen, history stays consistent with the server


def page_documents():
    hero("KNOWLEDGE", "Documents", "Upload PDF, DOCX, TXT, MD or CSV files. They are chunked, embedded and searched with citations.")
    up = st.file_uploader("Upload a document", type=["pdf", "docx", "txt", "md", "csv"])
    if up and st.button("Index document", type="primary"):
        with st.spinner("Chunking and embedding…"):
            r = api("POST", "/documents/upload", files={"file": (up.name, up.getvalue())})
        if r:
            st.success(f"Indexed {r['chunks']} chunks from {r['pages']} page(s). Flagged chunks: {r['flagged_chunks']}")
    docs = api("GET", "/documents") or []
    if docs:
        st.dataframe(pd.DataFrame(docs), use_container_width=True)
        victim = st.selectbox("Delete document", [""] + [d["id"] for d in docs])
        if victim and st.button("Delete"):
            api("DELETE", f"/documents/{victim}")
            st.rerun()


def page_research():
    hero("RESEARCH", "Research agent", "Searches the web, verifies sources and writes a report with a reference list. Optionally emails it after your approval.")
    topic = st.text_input("Research topic", "Compare popular Python AI agent frameworks")
    email_to = st.text_input("Email report to (optional, needs your approval)")
    if st.button("Run research", type="primary"):
        with st.spinner("Searching, verifying sources, writing report…"):
            res = api("POST", "/research", json={"topic": topic, "provider": provider, "email_to": email_to or None})
        if res:
            show_result(res)
            r0 = (res.get("results") or [{}])[0]
            if r0.get("rejected"):
                with st.expander("Rejected sources"):
                    st.json(r0["rejected"])
            st.download_button("Download report (.md)", res["results"][0]["answer"], "report.md")


def page_code():
    hero("DEVELOPER", "Code review", "Read-only analysis of a repository folder: static findings, an AI review with suggested diffs and generated tests.")
    repo = st.text_input("Repository path (inside allowed REPO_ROOTS)", "sample_data/buggy_repo")
    gen = st.checkbox("Generate tests", True)
    run = st.checkbox("Run generated tests in Docker sandbox", False)
    if st.button("Review code", type="primary"):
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


def page_approvals():
    hero("SAFETY", "Approvals", "Nothing is sent or created until you approve it here.")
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
                if c1.button("✅ Approve", key=f"ok{a['id']}", type="primary"):
                    if api("POST", f"/approvals/{a['id']}", json={"decision": "approve"}):
                        st.rerun()
                if c2.button("🛑 Reject", key=f"no{a['id']}"):
                    if api("POST", f"/approvals/{a['id']}", json={"decision": "reject"}):
                        st.rerun()
    st.subheader("Outbox")
    em = api("GET", "/emails") or []
    if em:
        st.dataframe(pd.DataFrame(em)[["id", "to_addr", "subject", "status", "sent_at"]], use_container_width=True)


def page_traces():
    hero("OBSERVABILITY", "Traces", "Every agent step: tool, provider, duration and tokens.")
    tr = api("GET", "/traces") or []
    if tr:
        st.dataframe(pd.DataFrame(tr)[["ts", "thread_id", "agent", "tool", "provider", "duration_ms", "tokens", "result"]], use_container_width=True)
    else:
        st.info("Traces appear after your first request.")


# ---- File Tools
def prov_form():
    return provider


def tool_word_excel():
    tip("Word → Excel", "Upload a .docx. Each table becomes a sheet, the remaining text goes to a Text sheet.")
    f = st.file_uploader("Word file (.docx)", type=["docx"], key="w2x")
    if f and st.button("Convert to Excel", type="primary", key="w2x_go"):
        with st.spinner("Converting…"):
            r = api("POST", "/tools/word-to-excel", raw=True, files={"file": (f.name, f.getvalue())})
        if r is not None:
            st.session_state["w2x_out"] = (r.content, f.name.rsplit(".", 1)[0] + ".xlsx")
    if "w2x_out" in st.session_state:
        data, name = st.session_state["w2x_out"]
        sheets = pd.read_excel(io.BytesIO(data), sheet_name=None, header=None)
        st.success(f"Created {len(sheets)} sheet(s): " + ", ".join(sheets))
        for n, df in sheets.items():
            with st.expander(f"Sheet: {n}  ({len(df)} rows)"):
                st.dataframe(df.head(50), use_container_width=True)
        st.download_button("⬇️ Download Excel", data, name, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", type="primary")


def tool_image_text():
    tip("Image → Text", "Read text from a picture or describe it with the local vision model.")
    f = st.file_uploader("Image", type=["png", "jpg", "jpeg", "webp"], key="i2t")
    mode = st.radio("What do you want?", ["Read the text (OCR)", "Describe the image"], horizontal=True)
    if f:
        st.image(f.getvalue(), width=360)
    if f and st.button("Run", type="primary", key="i2t_go"):
        with st.spinner("Vision model is reading the image… (the first run is slow while the model loads)"):
            r = api("POST", "/tools/image-to-text", files={"file": (f.name, f.getvalue())},
                    data={"mode": "ocr" if mode.startswith("Read") else "describe", "provider": provider})
        if r:
            st.session_state["i2t_out"] = r["text"]
    if "i2t_out" in st.session_state:
        txt = st.text_area("Result (you can edit it)", st.session_state["i2t_out"], height=260)
        st.download_button("⬇️ Download .txt", txt, "image_text.txt", type="primary")


def tool_image_table():
    tip("Image table → Excel", "Turn a photo of a table into an editable sheet. Check the cells, then download.")
    f = st.file_uploader("Image of a table", type=["png", "jpg", "jpeg", "webp"], key="it2x")
    if f:
        st.image(f.getvalue(), width=420)
    if f and st.button("Extract table", type="primary", key="it2x_go"):
        with st.spinner("Vision model is reading the table…"):
            r = api("POST", "/tools/image-table-to-excel", files={"file": (f.name, f.getvalue())}, data={"provider": provider})
        if r:
            st.session_state["it2x_out"] = r
            st.session_state["it2x_name"] = f.name.rsplit(".", 1)[0]
    out = st.session_state.get("it2x_out")
    if out:
        for w in out["warnings"]:
            st.warning(w)
        edited = []
        for i, t in enumerate(out["tables"]):
            st.markdown(f"**{t['title']}**")
            df = pd.DataFrame(t["rows"][1:], columns=[c or f"col{j + 1}" for j, c in enumerate(t["rows"][0])]) if len(t["rows"]) > 1 else pd.DataFrame(t["rows"])
            ed = st.data_editor(df, num_rows="dynamic", use_container_width=True, key=f"it2x_ed{i}")
            edited.append({"title": t["title"], "rows": [list(ed.columns)] + ed.fillna("").astype(str).values.tolist()})
        r = api("POST", "/tools/tables-to-excel", raw=True, json={"tables": edited, "filename": st.session_state.get("it2x_name", "table")})
        if r is not None:
            st.download_button("⬇️ Download Excel", r.content, st.session_state.get("it2x_name", "table") + ".xlsx",
                               "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", type="primary")


def tool_report_parser():
    tip("Report Parser", "Pull queries, tables, formulas and parameters out of report files and document them. Works best on XML exports and readable report files.")
    f = st.file_uploader("Report file", type=["rpt", "xml", "report", "rdf", "sql", "txt", "json", "jsp"], key="rp")
    ai = st.checkbox("Also write an AI summary (uses the chat model)", False)
    if f and st.button("Parse report", type="primary", key="rp_go"):
        with st.spinner("Reading the report…"):
            r = api("POST", "/tools/report-parser", files={"file": (f.name, f.getvalue())}, data={"document": str(ai).lower(), "provider": provider})
        if r:
            st.session_state["rp_out"] = r
    p = st.session_state.get("rp_out")
    if p:
        c = st.columns(5)
        for col, k in zip(c, ["queries", "tables", "parameters", "formulas", "fields"]):
            col.metric(k.title(), p["stats"][k])
        for w in p["warnings"]:
            st.warning(w)
        if p["queries"]:
            with st.expander(f"Queries ({len(p['queries'])})", expanded=True):
                for q in p["queries"]:
                    st.markdown(f"**{q['name']}**  ·  tables: `{', '.join(q['tables'])}`")
                    st.code(q["sql"], language="sql")
                    for n in q["notes"]:
                        st.caption("⚠️ " + n)
        for key, label in (("tables", "Tables"), ("parameters", "Parameters"), ("formulas", "Formulas"), ("fields", "Fields")):
            if p[key]:
                with st.expander(f"{label} ({len(p[key])})"):
                    st.dataframe(pd.DataFrame(p[key]), use_container_width=True)
        if p.get("ai_summary"):
            st.markdown("### AI summary")
            st.markdown(p["ai_summary"])
        with st.expander("Documentation (markdown)"):
            st.markdown(p["documentation"])
        c1, c2 = st.columns(2)
        x = api("POST", "/tools/tables-to-excel", raw=True, json={"tables": p["excel_tables"], "filename": "report_parse"})
        if x is not None:
            c1.download_button("⬇️ Download Excel", x.content, "report_parse.xlsx",
                               "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", type="primary")
        c2.download_button("⬇️ Download documentation (.md)", p["documentation"] + "\n\n" + (p.get("ai_summary") or ""), "report_doc.md")


def tool_ppt():
    tip("PPT Maker", "Turn a topic or a file into a designed, fully editable PowerPoint deck with themed backgrounds.")
    themes = api("GET", "/tools/ppt-themes") or []
    names = [t["name"] for t in themes] or ["Violet Night"]
    c1, c2 = st.columns([2, 1])
    topic = c1.text_input("Topic", "Introduction to AI agents", key="ppt_topic")
    n = c2.slider("Content slides", 3, 12, 6)
    f = st.file_uploader("Or upload a source file (optional)", type=["pdf", "docx", "txt", "md", "csv"], key="ppt_file")
    c3, c4 = st.columns(2)
    theme = c3.selectbox("Theme", names)
    audience = c4.text_input("Audience", "general audience")
    cur = next((t for t in themes if t["name"] == theme), None)
    if cur:
        st.markdown(f'<div style="height:14px;border-radius:8px;background:linear-gradient(90deg,#{cur["dark"]},#{cur["mid"]},#{cur["accent"]})"></div>', unsafe_allow_html=True)
    if st.button("Create presentation", type="primary", key="ppt_go"):
        files = {"file": (f.name, f.getvalue())} if f else None
        with st.spinner("Writing the outline and designing the slides…"):
            r = api("POST", "/tools/ppt", raw=True, files=files, data={"topic": topic, "slides": n, "theme": theme, "audience": audience, "provider": provider})
        if r is not None:
            st.session_state["ppt_out"] = (r.content, r.headers.get("X-Slide-Titles", ""), topic or (f.name if f else "deck"))
    if "ppt_out" in st.session_state:
        data, titles, name = st.session_state["ppt_out"]
        st.success("Your deck is ready. Slides: " + titles.replace(" | ", "  →  "))
        st.download_button("⬇️ Download .pptx", data, "presentation.pptx",
                           "application/vnd.openxmlformats-officedocument.presentationml.presentation", type="primary")


def page_filetools():
    hero("TOOLBOX", "File Tools", "Convert Word and images to Excel, read text from pictures, document your reports, and create designed PowerPoint decks.")
    st.markdown("""<div class="cards">
      <div class="card"><div class="ic">📄</div><h4>Word → Excel</h4><p>Every table becomes its own sheet, the rest of the text goes to a Text sheet.</p></div>
      <div class="card"><div class="ic">🖼️</div><h4>Image → Text</h4><p>Read text and describe any image with the local vision model.</p></div>
      <div class="card"><div class="ic">📊</div><h4>Image table → Excel</h4><p>Turn a photo of a table into an editable sheet, then download.</p></div>
      <div class="card"><div class="ic">🔍</div><h4>Report Parser</h4><p>Pull queries, tables, formulas and parameters out of report files.</p></div>
      <div class="card"><div class="ic">🎞️</div><h4>PPT Maker</h4><p>Turn a topic or a file into a designed, editable PowerPoint deck.</p></div></div>""", unsafe_allow_html=True)
    tabs = st.tabs(["📄 Word → Excel", "🖼️ Image → Text", "📊 Image table → Excel", "🔍 Report Parser", "🎞️ PPT Maker"])
    for tab, fn in zip(tabs, (tool_word_excel, tool_image_text, tool_image_table, tool_report_parser, tool_ppt)):
        with tab:
            fn()


{"assistant": page_assistant, "documents": page_documents, "research": page_research, "code": page_code,
 "tools": page_filetools, "approvals": page_approvals, "traces": page_traces}[page]()
