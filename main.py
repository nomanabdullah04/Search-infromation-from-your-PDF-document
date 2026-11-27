import os
from dotenv import load_dotenv
import streamlit as st
from langchain_community.vectorstores import FAISS
from langchain_groq import ChatGroq
from langchain_core.chat_history import BaseChatMessageHistory
from langchain_core.prompts import ChatPromptTemplate, MessagesPlaceholder
from langchain_text_splitters import RecursiveCharacterTextSplitter
from langchain_huggingface import HuggingFaceEmbeddings
from langchain_community.document_loaders import PyPDFLoader
from langchain_classic.chains import create_retrieval_chain, create_history_aware_retriever
from langchain_classic.chains.combine_documents import create_stuff_documents_chain
from langchain_core.runnables.history import RunnableWithMessageHistory
from langchain_community.chat_message_histories import ChatMessageHistory
from style import apply_custom_theme, render_footer

st.set_page_config(page_title="Nexus Lab | PDF Chat", page_icon="⚡", layout="centered")
apply_custom_theme()
load_dotenv()

@st.cache_resource
def get_embeddings():
    return HuggingFaceEmbeddings(model_name="sentence-transformers/all-MiniLM-L6-v2")

embeddings = get_embeddings()
# --- BLOCK 2: Sidebar, Session State & PDF Indexing ---

with st.sidebar:
    st.markdown("### ⚙️ Nexus Lab Settings")
    api_key = st.text_input("Groq API Key", type="password", placeholder="gsk_...")
    engine = st.selectbox("Model", ["openai/gpt-oss-120b", "openai/gpt-oss-20b", "qwen/qwen3.8-27b"])
    session_id = st.text_input("Session ID", value="default_session")
    uploaded_files = st.file_uploader("Upload PDFs", type="pdf", accept_multiple_files=True)

    if st.button("🗑️ New Chat", use_container_width=True):
        st.session_state.store[session_id] = ChatMessageHistory()
        st.session_state.ui_messages[session_id] = []
        st.rerun()

st.markdown('<div class="hero-title">Nexus Lab PDF AI</div>', unsafe_allow_html=True)
st.markdown('<div class="hero-subtitle">ChatGPT-style Conversational RAG powered by Groq</div>', unsafe_allow_html=True)

if "store" not in st.session_state:
    st.session_state.store = {}
if "ui_messages" not in st.session_state:
    st.session_state.ui_messages = {}
if session_id not in st.session_state.ui_messages:
    st.session_state.ui_messages[session_id] = []
if "retriever" not in st.session_state:
    st.session_state.retriever = None
if "indexed_files" not in st.session_state:
    st.session_state.indexed_files = []

if uploaded_files:
    current_names = [f.name for f in uploaded_files]
    if current_names != st.session_state.indexed_files:
        with st.spinner("Indexing PDFs..."):
            docs = []
            for idx, pdf in enumerate(uploaded_files):
                temp_path = f"./temp_{idx}.pdf"
                with open(temp_path, "wb") as f:
                    f.write(pdf.getvalue())
                docs.extend(PyPDFLoader(temp_path).load())
                os.remove(temp_path)
            splits = RecursiveCharacterTextSplitter(chunk_size=1500, chunk_overlap=250).split_documents(docs)
            vectorstore = FAISS.from_documents(documents=splits, embedding=embeddings)
            vectorstore = FAISS.from_documents(documents=splits, embedding=embeddings)
            st.session_state.retriever = vectorstore.as_retriever(search_kwargs={"k": 4})
            st.session_state.indexed_files = current_names
    st.caption(f"📚 Active PDFs: {', '.join(current_names)}")
# --- BLOCK 3: Conversational RAG Chain & Chat Loop ---

for msg in st.session_state.ui_messages[session_id]:
    with st.chat_message(msg["role"]):
        st.markdown(msg["content"])
        if msg.get("sources"):
            with st.expander("📚 View PDF Sources"):
                for src in msg["sources"]:
                    st.caption(src)

if user_input := st.chat_input("Ask anything about your uploaded PDFs..."):
    if not api_key:
        st.warning("Please enter your Groq API Key in the sidebar.")
    elif not st.session_state.retriever:
        st.warning("Please upload at least one PDF in the sidebar first.")
    else:
        st.session_state.ui_messages[session_id].append({"role": "user", "content": user_input})
        with st.chat_message("user"):
            st.markdown(user_input)

        llm = ChatGroq(model=engine, groq_api_key=api_key, temperature=0.5)

        contextualize_q_prompt = ChatPromptTemplate.from_messages([
            ("system", "Rewrite the user's latest question into a standalone question using the chat history. Do NOT answer it."),
            MessagesPlaceholder("chat_history"),
            ("human", "{input}"),
        ])
        history_aware_retriever = create_history_aware_retriever(llm, st.session_state.retriever, contextualize_q_prompt)

        qa_prompt = ChatPromptTemplate.from_messages([
            ("system", "You are a helpful AI assistant by Nexus Lab. Answer concisely using ONLY the context below.\n\n{context}"),
            MessagesPlaceholder("chat_history"),
            ("human", "{input}"),
        ])
        rag_chain = create_retrieval_chain(history_aware_retriever, create_stuff_documents_chain(llm, qa_prompt))

        def get_session_history(session: str) -> BaseChatMessageHistory:
            if session not in st.session_state.store:
                st.session_state.store[session] = ChatMessageHistory()
            return st.session_state.store[session]

        conversational_rag = RunnableWithMessageHistory(
            rag_chain, get_session_history,
            input_messages_key="input", history_messages_key="chat_history", output_messages_key="answer"
        )

        with st.chat_message("assistant"):
            with st.spinner("Thinking..."):
                res = conversational_rag.invoke(
                    {"input": user_input},
                    config={"configurable": {"session_id": session_id}}
                )
                answer = res["answer"]
                sources = [f"Page {d.metadata.get('page', 0) + 1}: {d.page_content[:250]}..." for d in res["context"]]
                st.markdown(answer)
                with st.expander("📚 View PDF Sources"):
                    for src in sources:
                        st.caption(src)

        st.session_state.ui_messages[session_id].append({"role": "assistant", "content": answer, "sources": sources})

render_footer()
