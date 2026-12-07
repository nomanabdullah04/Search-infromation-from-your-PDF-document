import os
import streamlit as st
import validators
from dotenv import load_dotenv
from langchain_classic.prompts import PromptTemplate
from langchain_classic.chains.summarize import load_summarize_chain
from langchain_community.document_loaders import UnstructuredURLLoader, YoutubeLoader
from langchain_huggingface import ChatHuggingFace, HuggingFaceEndpoint
from style import apply_custom_theme
from footer import render_footer

load_dotenv()

apply_custom_theme()
st.set_page_config(page_title="LangChain: Summarize Text From YT or Website", page_icon="🦜")
st.title("LangChain: Summarize Text From YT or Website")
st.subheader("Summarize URL")

with st.sidebar:
    hf_api_key = st.text_input(
        "Huggingface API Token",
        value=os.getenv("H_F", ""),
        type="password",
    )
    chat_model_id = st.text_input(
        "Chat Model Repo ID",
        value="meta-llama/Llama-3.1-8B-Instruct",
    )

generic_url = st.text_input(
    "URL",
    label_visibility="collapsed",
    placeholder="Enter a YouTube or website URL...",
)

prompt_template = """
Provide a summary of the following content in 300 words:
Content: {text}
"""
prompt = PromptTemplate(template=prompt_template, input_variables=["text"])

if st.button("Summarize the Content from YT or Website"):
    if not hf_api_key.strip() or not generic_url.strip():
        st.error("Please provide the information to get started")
    elif not validators.url(generic_url.strip()):
        st.error("Please enter a valid URL. It can be a YT video URL or website URL")
    else:
        try:
            with st.spinner("Waiting..."):
                url = generic_url.strip()
                if "youtube.com" in url or "youtu.be" in url:
                    loader = YoutubeLoader.from_youtube_url(url, add_video_info=True)
                else:
                    loader = UnstructuredURLLoader(
                        urls=[url],
                        ssl_verify=False,
                        headers={
                            "User-Agent": (
                                "Mozilla/5.0 (Macintosh; Intel Mac OS X 13_5_1) "
                                "AppleWebKit/537.36 (KHTML, like Gecko) "
                                "Chrome/116.0.0.0 Safari/537.36"
                            )
                        },
                    )
                docs = loader.load()

                base_llm = HuggingFaceEndpoint(
                    repo_id=chat_model_id.strip(),
                    task="text-generation",
                    max_new_tokens=300,
                    temperature=0.7,
                    provider="auto",
                    huggingfacehub_api_token=hf_api_key.strip(),
                )
                chat_llm = ChatHuggingFace(llm=base_llm)

                chain = load_summarize_chain(chat_llm, chain_type="stuff", prompt=prompt)
                result = chain.invoke({"input_documents": docs})
                output_summary = result["output_text"] if isinstance(result, dict) else str(result)

                st.success(output_summary)
        except Exception as e:
            st.exception(f"Exception: {e}")

render_footer()