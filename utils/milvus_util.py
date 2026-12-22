# milvus向量库工具

import os,logging
from dotenv import load_dotenv
from pymilvus import MilvusClient,WeightedRanker,AnnSearchRequest
from typing import Optional
from utils.logging_util import setup_logging

# 初始化加载
setup_logging()
load_dotenv()

# 日志
logger = logging.getLogger(__file__)

# 全局变量
_milvus_client = None

# 获取 访问客户端
def get_milvus_client() -> Optional[MilvusClient]:
    global _milvus_client
    # 判断
    if _milvus_client is not None:
        return _milvus_client
    # 否则
    try:
        milvus_uri = os.getenv("MILVUS_URI")
        _milvus_client = MilvusClient(milvus_uri)
        return _milvus_client
    except Exception as ex:
        logger.error(f"Milvus客户端创建失败: {str(ex)}")



# 创建多路请求(稠密,稀疏)
def create_hybrid_search_request(dense_vector, sparse_vector, expr=None, limit=5):
    # 定义两路请求
    dense_req = AnnSearchRequest(
        data=[dense_vector],
        anns_field= "dense_vector",
        param= {"metric_type": "IP"},
        limit= limit,
        expr= expr,
    )

    sparse_req = AnnSearchRequest(
        data=[sparse_vector],
        anns_field= "sparse_vector",
        param= {"metric_type": "IP"},
        limit= limit,
        expr= expr,
    )

    # 返回
    return[dense_req, sparse_req]


# 执行混合检索
def execute_hybrid_search_request(client, collection_name, requests, ranker_weight:tuple=(0.5,0.5), output_fields=None, limit=10):
    try:
        # 定义权重排序
        ranker = WeightedRanker(ranker_weight[0], ranker_weight[1]) # (稠密，稀疏)

        # 返回字段
        if output_fields is None:
            output_fields = ["content"]

        # 执行
        results = client.hybrid_search(
            collection_name = collection_name,
            reqs = requests,
            ranker = ranker,
            output_fields = output_fields,
            limit = limit
        )

        # 返回
        return results


    except Exception as ex:
        logger.error(f"Milvus混合检索失败: {str(ex)}")
        return None