from datetime import datetime  # 导入日期时间模块
from typing import List  # 导入类型注解
from tavily import TavilyClient  # 导入Tavily客户端
from langchain_core.tools import Tool  # 导入LangChain工具类
from ..graph.state import SearchResult  # 导入搜索结果类


class TavilySearchTool:
    """Tavily网络搜索工具类"""
    def __init__(self, api_key: str, max_results: int = 5):
        self.client = TavilyClient(api_key=api_key)  # Tavily客户端
        self.max_results = max_results  # 最大结果数
        self.blocked_domains = [  # 阻止的域名列表
            "twitter.com", 
            "facebook.com", 
            "reddit.com", 
            "x.com",
            "instagram.com",
            "tiktok.com"
        ]

    def _filter_url(self, url: str) -> bool:
        """过滤URL，排除阻止的域名"""
        return not any(domain in url.lower() for domain in self.blocked_domains)

    def search(self, query: str, search_depth: str = "advanced") -> List[SearchResult]:
        """执行网络搜索"""
        response = self.client.search(  # 调用Tavily搜索
            query=query,
            search_depth=search_depth,
            max_results=self.max_results * 2  # 获取额外结果以便过滤
        )
        
        results = []
        for result in response.get("results", []):  # 遍历搜索结果
            if self._filter_url(result["url"]):  # 过滤URL
                results.append(SearchResult(  # 创建搜索结果对象
                    url=result["url"],
                    title=result["title"],
                    content=result["content"],
                    relevance_score=result.get("score", 0.0),
                    retrieved_at=datetime.now()
                ))
                if len(results) >= self.max_results:  # 达到最大结果数则停止
                    break
        
        return results

    def search_news(self, query: str, days_back: int = 30) -> List[SearchResult]:
        """搜索新闻"""
        response = self.client.search(  # 调用Tavily新闻搜索
            query=query,
            search_depth="advanced",
            topic="news",
            days=days_back,
            max_results=self.max_results * 2
        )
        
        results = []
        for result in response.get("results", []):
            if self._filter_url(result["url"]):
                results.append(SearchResult(
                    url=result["url"],
                    title=result["title"],
                    content=result["content"],
                    relevance_score=result.get("score", 0.0),
                    retrieved_at=datetime.now()
                ))
                if len(results) >= self.max_results:
                    break
        
        return results

    def as_langchain_tool(self) -> Tool:
        """转换为LangChain工具"""
        return Tool(
            name="web_search",
            func=self.search,
            description="""Search the web for information. Args: query (str): The search query. 
            search_depth (str): 'basic' for fast search or 'advanced' for thorough search (default: advanced). 
            Returns list of SearchResult objects with URL, title, content, and relevance score."""
        )
