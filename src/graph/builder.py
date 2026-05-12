import os  # 导入操作系统模块
from pathlib import Path  # 导入路径处理模块
from langgraph.graph import StateGraph, END  # 导入LangGraph组件
from langgraph.graph.state import CompiledStateGraph as CompiledGraph  # 兼容新版API
from pydantic_settings import BaseSettings  # 导入Pydantic设置

from .state import AgentState, AgentConfig  # 导入状态和配置类
from ..agents.supervisor import SupervisorAgent  # 导入主管智能体
from ..agents.researcher import ResearcherAgent  # 导入研究员智能体
from ..agents.analyst import AnalystAgent  # 导入分析师智能体
from ..agents.writer import WriterAgent  # 导入撰写员智能体
from ..tools.web_search import TavilySearchTool  # 导入搜索工具
from ..tools.code_executor import SafeCodeExecutor  # 导入代码执行工具
from ..tools.data_viz import DataVizTool  # 导入数据可视化工具
from ..memory.short_term import ShortTermMemory  # 导入短期记忆
from ..memory.long_term import LongTermMemory  # 导入长期记忆


class Settings(BaseSettings):
    tavily_api_key: str = ""
    redis_url: str = "redis://localhost:6379"
    chroma_path: str = "./data/chroma"

    class Config:
        env_file = ".env"
        extra = "ignore"


settings = Settings()  # 创建设置实例


def build_research_graph(config: AgentConfig, short_term_memory: ShortTermMemory | None = None, long_term_memory: LongTermMemory | None = None) -> CompiledGraph:
    """构建并编译LangGraph研究智能体图"""
    
    # 初始化智能体和工具
    search_tool = TavilySearchTool(api_key=settings.tavily_api_key)  # 搜索工具
    code_executor = SafeCodeExecutor()  # 代码执行器
    viz_tool = DataVizTool()  # 可视化工具
    
    # 如果未提供记忆，则初始化记忆
    if not long_term_memory:
        long_term_memory = LongTermMemory(chroma_path=settings.chroma_path)  # 长期记忆
    
    supervisor = SupervisorAgent(config)  # 主管智能体
    researcher = ResearcherAgent(search_tool, config, long_term_memory)  # 研究员智能体
    analyst = AnalystAgent(code_executor, viz_tool, config)  # 分析师智能体
    writer = WriterAgent(config, long_term_memory)  # 撰写员智能体
    
    # 构建图
    workflow = StateGraph(AgentState)  # 状态图
    
    # 添加节点
    workflow.add_node("supervisor", supervisor.decompose_task)  # 主管节点
    workflow.add_node("researcher", researcher.research)  # 研究员节点
    workflow.add_node("analyst", analyst.analyze)  # 分析师节点
    workflow.add_node("writer", writer.draft)  # 撰写员草稿节点
    workflow.add_node("finalize", writer.finalize)  # 完成节点
    
    # 入口点
    workflow.set_entry_point("supervisor")  # 设置入口点
    
    # 来自主管的条件路由
    workflow.add_conditional_edges(
        "supervisor",
        supervisor.review_and_route,
        {"researcher": "researcher", "analyst": "analyst", "writer": "writer"}
    )
    
    # 研究员后：返回主管处理下一个子任务
    workflow.add_edge("researcher", "supervisor")  # 研究员到主管
    workflow.add_edge("analyst", "supervisor")  # 分析师到主管
    
    # 撰写员草稿后：条件继续或完成
    workflow.add_conditional_edges(
        "writer",
        supervisor.should_continue,
        {"researcher": "researcher", "finalize": "finalize"}
    )
    
    workflow.add_edge("finalize", END)  # 完成到结束
    
    return workflow.compile()  # 编译图


def generate_graph_diagram(config: AgentConfig, short_term_memory: ShortTermMemory | None = None, long_term_memory: LongTermMemory | None = None) -> str:
    """生成研究图的Mermaid示意图并保存到文档"""
    graph = build_research_graph(config, short_term_memory, long_term_memory)  # 构建图
    mermaid = graph.get_graph().draw_mermaid()  # 绘制Mermaid图
    
    docs_dir = Path("docs")  # 文档目录
    docs_dir.mkdir(exist_ok=True)  # 创建目录
    
    with open(docs_dir / "graph.md", "w") as f:  # 写入文件
        f.write("# AgentKit Research Graph\n\n```mermaid\n")
        f.write(mermaid)
        f.write("\n```")
    
    return mermaid  # 返回Mermaid代码
