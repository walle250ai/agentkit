import os  # 导入操作系统模块
import base64  # 导入Base64编码模块
import json  # 导入JSON模块
from datetime import datetime  # 导入日期时间模块
from pathlib import Path  # 导入路径处理模块
import plotly.graph_objects as go  # 导入Plotly图形对象
import plotly.express as px  # 导入Plotly Express
from langchain_core.tools import Tool  # 导入LangChain工具类


class DataVizTool:
    """数据可视化工具类"""
    def __init__(self, charts_dir: str = "data/charts"):
        self.charts_dir = Path(charts_dir)  # 图表存储目录
        self.charts_dir.mkdir(parents=True, exist_ok=True)  # 创建目录

    def create_chart(self, data: dict, chart_type: str, title: str, task_id: str = "default") -> str:
        """创建图表"""
        fig = None  # 图表对象
        
        # 根据图表类型创建不同的图表
        if chart_type == "bar":  # 柱状图
            if "labels" in data and "values" in data:
                fig = go.Figure(data=[go.Bar(x=data["labels"], y=data["values"])])
            elif "x" in data and "y" in data:
                fig = go.Figure(data=[go.Bar(x=data["x"], y=data["y"])])
        elif chart_type == "line":  # 折线图
            if "x" in data and "y" in data:
                fig = go.Figure(data=[go.Scatter(x=data["x"], y=data["y"], mode="lines+markers")])
            elif "labels" in data and "values" in data:
                fig = go.Figure(data=[go.Scatter(x=data["labels"], y=data["values"], mode="lines+markers")])
        elif chart_type == "pie":  # 饼图
            if "labels" in data and "values" in data:
                fig = go.Figure(data=[go.Pie(labels=data["labels"], values=data["values"])])
        elif chart_type == "scatter":  # 散点图
            if "x" in data and "y" in data:
                fig = go.Figure(data=[go.Scatter(x=data["x"], y=data["y"], mode="markers")])
        
        if fig is None:  # 如果图表创建失败
            raise ValueError(f"Invalid chart type or data format for chart_type: {chart_type}")
        
        fig.update_layout(title=title)  # 更新图表标题
        
        # 保存图表为图片
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")  # 时间戳
        filename = f"{task_id}_{timestamp}.png"  # 文件名
        filepath = self.charts_dir / filename  # 文件路径
        fig.write_image(str(filepath))  # 写入图片
        
        # 读取图片并编码为Base64
        with open(filepath, "rb") as f:
            image_data = f.read()
        
        return base64.b64encode(image_data).decode("utf-8")  # 返回Base64编码的图片字符串

    def as_langchain_tool(self) -> Tool:
        """转换为LangChain工具"""
        def tool_func(json_input: str) -> str:
            """工具函数"""
            try:
                input_data = json.loads(json_input)  # 解析JSON输入
                return self.create_chart(  # 创建图表
                    data=input_data.get("data", {}),
                    chart_type=input_data.get("chart_type", "bar"),
                    title=input_data.get("title", "Chart"),
                    task_id=input_data.get("task_id", "default")
                )
            except Exception as e:
                return f"Error creating chart: {str(e)}"
        
        return Tool(
            name="data_visualization",
            func=tool_func,
            description="""Create data visualizations. Args: json_input (str): JSON string with keys: data (dict), chart_type (str: 'bar', 'line', 'pie', 'scatter'), title (str), task_id (str, optional). Returns base64-encoded PNG image string."""
        )
