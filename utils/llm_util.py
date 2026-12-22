# LLM工具

import os,re,json,sys,logging
from pathlib import Path
from dotenv import load_dotenv
from langchain_openai import ChatOpenAI

PROJECT_PATH = Path(__file__).resolve().parent.parent
sys.path.insert(0,str(PROJECT_PATH))

from utils.logging_util import setup_logging

load_dotenv()
setup_logging()
logger = logging.getLogger(__file__)

# 储存已经创建好的模型对象
# -字典：key就是标识
cache_llm_client = {}


# 获取LLM请求客户端
# -有缓存命中,如果之前已经创建过了
# -允许执行不同模型的
def get_llm_client(model_name:str=None, response_format:bool=False):

    # 模型名称
    model_name = model_name or os.getenv("DASHSCOPE_MODEL_NAME")
    api_key = os.getenv("DASHSCOPE_API_KEY")
    base_url = os.getenv("DASHSCOPE_BASE_URL")

    # 定义缓存命中用的key：用元组创建 复合key
    cache_key = (model_name,response_format)

    # 缓存命中
    if cache_key in cache_llm_client:
        return cache_llm_client[cache_key]

    # 返回内容的格式
    model_kwargs = {}
    if response_format:
        model_kwargs['response_format'] = {"type":"json_object"}


    # 开始创建
    try:
        # 创建
        client = ChatOpenAI(
            model_name = model_name,
            api_key=api_key,
            base_url=base_url,
            model_kwargs=model_kwargs
        )
        # 同步缓存
        cache_llm_client[cache_key] = client
        # 返回
        return client

    except Exception as ex:
        logger.error(f"LLM客户端创建失败,原因:{str(ex)}")
        return None


# 从包含Markdown代码标记的字符串中，提取纯json内容
def extract_json_from_markdown(content:str) -> str:
    # 正则匹配一个{}之间的所有内容
    # search搜索
    match = re.search(r'\{.*\}',content,re.DOTALL)
    if match:
        return match.group(0)

    # 上面没有，那么就看md格式的
    # sub:逐行匹配
    clean_content = re.sub(r'^```(?:json)?\s*|\s*```$','',content.strip(),flags=re.MULTILINE)
    return clean_content


# 测试
if __name__=="__main__":
    client = get_llm_client()
    result = client.invoke("讲一个榴莲的笑话，返回json格式：{\"key\":\"value\"}")
    print(result)

    jsonstr = extract_json_from_markdown(result.content)
    obj = json.loads(jsonstr)
    print(obj)



