# [向量内容入库]

import os,json

from dotenv import load_dotenv
from pymilvus import DataType
from utils.milvus_util import get_milvus_client

# 初始化加载
load_dotenv()


# 字段约束
def _build_schema(client,  vector_dim:int):
    # 定义
    schema = client.create_schema(enable_dynamic_fields=True)
    # 添加主键
    schema.add_field(field_name="chunk_id",datatype=DataType.INT64,is_primary=True,auto_id=True)
    # 添加标量字段
    schema.add_field(field_name="file_title",datatype=DataType.VARCHAR,max_length=65535)
    schema.add_field(field_name="title",datatype=DataType.VARCHAR,max_length=65535)
    schema.add_field(field_name="parent_title",datatype=DataType.VARCHAR,max_length=65535)
    schema.add_field(field_name="content",datatype=DataType.VARCHAR,max_length=65535)
    # 添加向量字段
    schema.add_field(field_name="sparse_vector",datatype=DataType.SPARSE_FLOAT_VECTOR)
    schema.add_field(field_name="dense_vector",datatype=DataType.FLOAT_VECTOR,dim=vector_dim)

    return schema


# 索引约束
def _build_index_params(client):
    # 获取索引
    index_params = client.prepare_index_params()
    # 稠密索引
    index_params.add_index(
        field_name="dense_vector",
        index_name="dense_vector_index",
        index_type="AUTOINDEX",
        metric_type="IP"

    )
    # 稀疏索引
    index_params.add_index(
        field_name="sparse_vector",
        index_name="sparse_inverted_index",
        index_type="SPARSE_INVERTED_INDEX",
        metric_type="IP",
        params={"inverted_index_algo":"DAAT_MAXSCORE"}
    )
    # 返回
    return index_params



# 创建集合
def _create_collection(client,collection_name):
    # 字段约束
    schema =_build_schema(client,  vector_dim=1024)
    
    # 索引
    index_params=_build_index_params(client)

    # 创建
    client.create_collection(
        collection_name = collection_name,
        schema = schema,
        index_params = index_params
    )






# 主运行
def process(chunks):
    # 客户端
    client = get_milvus_client()

    # 创建集合
    collection_name = os.getenv("MILVUS_COLLECTION_NAME")
    if not client.has_collection(collection_name):
        # 没有则创建
        _create_collection(client,collection_name)


    # 规范化稀疏向量：JSON 反序列化后键为 str，Milvus 要求 Dict[int, float]
    for chunk in chunks:
        sparse = chunk.get("sparse_vector")
        if isinstance(sparse, dict):
            chunk["sparse_vector"] = {int(k): float(v) for k, v in sparse.items()}

    # 插入数据，获取数据id
    result = client.insert(collection_name, data=chunks)

    # 获取数据ids
    chunk_ids = result.get("ids",[])

    # 回填到片段列表中
    for chunk, chunk_id in zip(chunks,chunk_ids):
        chunk["chunk_id"] = chunk_id


    # 返回
    return chunks


if __name__=="__main__":
    file_path = r"G:\Work\python_save_project\wld\myrag\output\sample\auto\chunks_vector.json"
    with open(file_path,"r",encoding="utf-8") as f:
        chunks = json.load(f)

    # 入库
    output_chunks = process(chunks)

    # 记录ids文件
    output_path = r"G:\Work\python_save_project\wld\myrag\output\sample\auto\chunks_vector_ids.json"
    with open(output_path,"w",encoding="utf-8") as f:
        json.dump(output_chunks,f,ensure_ascii=False,indent=4)

    print(f"向量数据入库成功,路径: {output_path}")
    