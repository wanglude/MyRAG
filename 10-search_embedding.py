import os,logging
from dotenv import load_dotenv
from pymilvus import MilvusClient,WeightedRanker,AnnSearchRequest
from typing import Optional
from utils.logging_util import setup_logging
from utils.bge_m3_util import generate_hybrid_embeddings
from utils.milvus_util import get_milvus_client,execute_hybrid_search_request,create_hybrid_search_request


# 初始化加载
setup_logging()
load_dotenv()

# 日志
logger = logging.getLogger(__file__)


# 主方法(问题,文件标题列表)
def process(query:str, file_titles:list[str]=None):
    # 构建向量查询
    query_vector=generate_hybrid_embeddings([query])
    logger.info(f"1-构建向量查询语句")

    # 构建标量查询表达式: 生成一个in语法
    filter_expr = None
    if file_titles is not None:
        file_title_str = ','.join(f'"{f}"' for f in file_titles)
        filter_expr = f"file_title in [{file_title_str}]"

    logger.info(f"2-构建标量查询表达式：{filter_expr}")

    # 混合检索 -请求对象
    requests = create_hybrid_search_request(
        dense_vector = query_vector['dense'][0],
        sparse_vector = query_vector['sparse'][0],
        expr = filter_expr,
        limit=int(os.getenv("SEARCH_LIMIT"))  #需要整数，必须转一下类型
    )
    logger.info(f"3-创建多路检索的请求对象")

    # 执行检索
    client = get_milvus_client()
    results = execute_hybrid_search_request(
        client=client,
        collection_name=os.getenv("MILVUS_COLLECTION_NAME"),
        requests=requests,
        ranker_weight=(0.5,0.5),
        output_fields=["chunk_id","title","file_title","content"],
        limit=int(os.getenv("HYBRID_SEARCH_LIMIT"))  #需要整数，必须转一下类型
    )
    logger.info(f"4-执行混合检索： {results}")

    # 返回
    chunks = results[0] if results else []
    return {"embedding_chunks": chunks}


# 运行
if __name__=="__main__":
    #默认当查询语句是正确的
    print( process("中国科学院国家天文台是什么单位？"))