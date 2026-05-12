import base64
import io
import time
import uuid
from typing import Optional, Dict, Any
import requests
import streamlit as st
from streamlit_mermaid import st_mermaid
from xhtml2pdf import pisa
import json
import os

API_BASE_URL = os.getenv("API_URL", "http://localhost:8000")


def create_pdf_from_markdown(markdown_content: str) -> bytes:
    html_content = f"""
    <!DOCTYPE html>
    <html>
    <head>
        <meta charset="UTF-8">
        <title>Research Report</title>
        <style>
            body {{ font-family: Arial, sans-serif; margin: 40px; }}
            h1, h2, h3 {{ color: #2c3e50; }}
            a {{ color: #3498db; text-decoration: none; }}
        </style>
    </head>
    <body>
        {markdown_content}
    </body>
    </html>
    """
    pdf_buffer = io.BytesIO()
    pisa.CreatePDF(html_content, dest=pdf_buffer)
    return pdf_buffer.getvalue()


def poll_task_updates(task_id: str):
    task_response = requests.get(f"{API_BASE_URL}/tasks/{task_id}")
    if task_response.status_code == 200:
        task_status = task_response.json()
        st.session_state.status = task_status["status"]
        st.session_state.current_agent = task_status["current_agent"]
        st.session_state.steps_taken = task_status.get("steps_taken", 0)
        if task_status.get("final_report"):
            st.session_state.final_report = task_status["final_report"]
        if task_status.get("citations"):
            st.session_state.citations = task_status["citations"]

    logs_response = requests.get(
        f"{API_BASE_URL}/tasks/{task_id}/logs",
        params={"start": st.session_state.last_log_idx}
    )
    if logs_response.status_code == 200:
        new_logs = logs_response.json()
        st.session_state.step_logs.extend(new_logs)
        st.session_state.last_log_idx += len(new_logs)


def main():
    st.set_page_config(page_title="AgentKit Research Assistant", layout="wide")
    
    st.title("AgentKit Research Assistant")
    st.subheader("Powered by Multi-Agent LangGraph")
    
    st.sidebar.header("Agent Architecture")
    try:
        graph_response = requests.get(f"{API_BASE_URL}/graph-diagram")
        if graph_response.status_code == 200:
            mermaid_code = graph_response.json().get("mermaid", "")
            if mermaid_code:
                st_mermaid(mermaid_code, height=500)
    except Exception as e:
        st.sidebar.error(f"Failed to load graph: {str(e)}")
    
    if "task_id" not in st.session_state:
        st.session_state.task_id: Optional[str] = None
    if "last_log_idx" not in st.session_state:
        st.session_state.last_log_idx = 0
    if "step_logs" not in st.session_state:
        st.session_state.step_logs = []
    if "current_agent" not in st.session_state:
        st.session_state.current_agent: Optional[str] = None
    if "final_report" not in st.session_state:
        st.session_state.final_report: Optional[str] = None
    if "citations" not in st.session_state:
        st.session_state.citations = []
    if "status" not in st.session_state:
        st.session_state.status: Optional[str] = None
    
    if st.session_state.status is None or st.session_state.status == "completed" or st.session_state.status == "failed":
        st.header("Research Task")
        
        task = st.text_area(
            "What would you like to research?",
            placeholder="Enter your research topic here...",
            height=100
        )
        
        suggestions = [
            "NZ dairy industry outlook 2026",
            "Halter technology impact on NZ farming",
            "Renewable energy adoption in New Zealand",
            "Auckland housing market trends"
        ]
        
        st.write("Or choose a suggestion:")
        cols = st.columns(2)
        for i, suggestion in enumerate(suggestions):
            with cols[i % 2]:
                if st.button(suggestion, key=f"suggestion_{i}"):
                    task = suggestion
        
        if st.button("Start Research", type="primary"):
            if task:
                response = requests.post(
                    f"{API_BASE_URL}/tasks",
                    json={"task": task}
                )
                if response.status_code == 200:
                    task_data = response.json()
                    st.session_state.task_id = task_data["task_id"]
                    st.session_state.status = "running"
                    st.session_state.last_log_idx = 0
                    st.session_state.step_logs = []
                    st.session_state.final_report = None
                    st.session_state.citations = []
                    st.rerun()
                else:
                    st.error(f"Failed to create task: {response.text}")
    
    if st.session_state.status == "running":
        st.header("Agent Activity")
        
        agents = [
            ("🎯", "Supervisor"),
            ("🔍", "Researcher"),
            ("📊", "Analyst"),
            ("✍️", "Writer")
        ]
        
        cols = st.columns(4)
        for i, (emoji, name) in enumerate(agents):
            with cols[i]:
                is_highlighted = st.session_state.current_agent == name.lower()
                if is_highlighted:
                    st.markdown(f"<h1 style='text-align: center; animation: pulse 1.5s infinite;'>{emoji}</h1>", unsafe_allow_html=True)
                else:
                    st.markdown(f"<h1 style='text-align: center;'>{emoji}</h1>", unsafe_allow_html=True)
                st.write(f"**{name}**")
        
        st.subheader("Step Logs")
        log_containers = {
            "supervisor": st.status("🎯 Supervisor: Waiting...", expanded=False),
            "researcher": st.status("🔍 Researcher: Waiting...", expanded=False),
            "analyst": st.status("📊 Analyst: Waiting...", expanded=False),
            "writer": st.status("✍️ Writer: Waiting...", expanded=False)
        }
        
        placeholder = st.empty()
        
        try:
            poll_task_updates(st.session_state.task_id)

            for log in st.session_state.step_logs:
                agent = log["agent"]
                if agent in log_containers:
                    agent_names = ["supervisor", "researcher", "analyst", "writer"]
                    idx = agent_names.index(agent) if agent in agent_names else -1
                    if idx >= 0:
                        log_containers[agent].update(
                            label=f"{agents[idx][0]} {agents[idx][1]}: {log['summary']}",
                            expanded=True
                        )

            if st.session_state.status == "running":
                time.sleep(1)

            st.rerun()
        except Exception as e:
            st.error(f"Error: {str(e)}")
    
    if st.session_state.status == "completed" and st.session_state.final_report:
        st.header("Final Report")
        st.markdown(st.session_state.final_report)
        
        if st.session_state.citations:
            st.subheader("Citations")
            for i, citation in enumerate(st.session_state.citations, 1):
                st.write(f"{i}. [{citation.get('title', 'Source')}]({citation.get('url', '')})")
        
        pdf_data = create_pdf_from_markdown(st.session_state.final_report)
        st.download_button(
            label="Download Report (PDF)",
            data=pdf_data,
            file_name="research_report.pdf",
            mime="application/pdf"
        )
        
        if st.button("Research Another Topic"):
            st.session_state.status = None
            st.session_state.task_id = None
            st.session_state.final_report = None
            st.session_state.citations = []
            st.session_state.step_logs = []
            st.rerun()
    
    if st.session_state.status == "failed":
        st.error("Research task failed. Please try again.")
        if st.button("Retry"):
            st.session_state.status = None
            st.rerun()


if __name__ == "__main__":
    main()
