from pathlib import Path
import sqlite3
from urllib.parse import quote_plus
from langchain_community.agent_toolkits import SQLDatabaseToolkit, create_sql_agent
from langchain_community.callbacks.streamlit import StreamlitCallbackHandler
from langchain_community.utilities import SQLDatabase
from langchain_groq import ChatGroq
from sqlalchemy import create_engine
import streamlit as st
from style import apply_custom_theme, render_footer

apply_custom_theme()

st.set_page_config(page_title="LangChain: Chat with SQL DB", page_icon=":material/database:")
st.title("🦜 LangChain: Chat with SQL DB")

LOCALDB = "USE_LOCALDB"
MYSQL = "USE_MYSQL"

radio_opt = [
    "Use SQLite 3 Database - student.db",
    "Connect to your MySQL Database",
]

selected_opt = st.sidebar.radio("Choose the database to use:", radio_opt)

mysql_host = mysql_user = mysql_password = mysql_db = None

if radio_opt.index(selected_opt) == 1:
    db_uri = MYSQL
    mysql_host = st.sidebar.text_input("Provide MySQL Host")
    mysql_user = st.sidebar.text_input("MySQL User")
    mysql_password = st.sidebar.text_input("MySQL Password", type="password")
    mysql_db = st.sidebar.text_input("MySQL Database")
else:
    db_uri = LOCALDB

api_key = st.sidebar.text_input(label="Groq API Key", type="password")
model_name = st.sidebar.selectbox(
    "Groq Model",
    ["openai/gpt-oss-120b", "openai/gpt-oss-20b"],
    index=0,
)

if not api_key:
    st.info("Please add your Groq API key in the sidebar.")
    st.stop()


@st.cache_resource(ttl="2h")
def configure_db(
    db_uri: str,
    mysql_host: str | None = None,
    mysql_user: str | None = None,
    mysql_password: str | None = None,
    mysql_db: str | None = None,
) -> SQLDatabase:
    if db_uri == LOCALDB:
        dbfilepath = Path(__file__).resolve().parent / "student.db"
        if not dbfilepath.exists():
            st.error(f"SQLite database not found at: {dbfilepath}")
            st.stop()
        creator = lambda: sqlite3.connect(f"file:{dbfilepath.as_posix()}?mode=ro", uri=True)
        return SQLDatabase(create_engine("sqlite:///", creator=creator))

    if db_uri == MYSQL:
        if not (mysql_host and mysql_user and mysql_password and mysql_db):
            st.error("Please provide all MySQL connection details.")
            st.stop()
        encoded_pwd = quote_plus(mysql_password)
        url = f"mysql+mysqlconnector://{mysql_user}:{encoded_pwd}@{mysql_host}/{mysql_db}"
        return SQLDatabase(create_engine(url, pool_pre_ping=True))

    raise ValueError(f"Unsupported database option: {db_uri}")

clean_api_key = api_key.strip().encode("ascii", "ignore").decode("ascii")

llm = ChatGroq(
    groq_api_key=clean_api_key,
    model=model_name,
    temperature=0,
    streaming=True,
)

db = configure_db(
    db_uri=db_uri,
    mysql_host=mysql_host,
    mysql_user=mysql_user,
    mysql_password=mysql_password,
    mysql_db=mysql_db,
)

toolkit = SQLDatabaseToolkit(db=db, llm=llm)

agent = create_sql_agent(
    llm=llm,
    toolkit=toolkit,
    agent_type="openai-tools",
    verbose=True,
    handle_parsing_errors=True,
)

if "messages" not in st.session_state or st.sidebar.button("Clear message history"):
    st.session_state["messages"] = [
        {"role": "assistant", "content": "How can I help you?"}
    ]

for msg in st.session_state["messages"]:
    st.chat_message(msg["role"]).write(msg["content"])

user_query = st.chat_input(placeholder="Ask anything from the database")

if user_query:
    st.session_state["messages"].append({"role": "user", "content": user_query})
    st.chat_message("user").write(user_query)

    with st.chat_message("assistant"):
        streamlit_callback = StreamlitCallbackHandler(st.container())
        try:
            result = agent.invoke(
                {"input": user_query},
                config={"callbacks": [streamlit_callback]},
            )
            response = result["output"]
        except Exception as exc:
            response = f"Error running SQL agent: {exc}"

        st.session_state["messages"].append({"role": "assistant", "content": response})
        st.write(response)

render_footer()