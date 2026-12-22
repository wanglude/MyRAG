# Embedding 向量

# 安装命令前置
# pip install -U numpy


from pymilvus.model.hybrid import BGEM3EmbeddingFunction

# 创建实例
bge_m3 = BGEM3EmbeddingFunction(
    model_name="./model/bge-m3"
)

# 数据
docs = [
    "我喜欢吃苹果",
    "我喜欢打游戏",
    "我喜欢喝可乐"
]

# 转换
embedding = bge_m3.encode_documents(docs)

# 稠密向量
print( embedding['dense'][0].tolist() )

# 稀疏向量
print( embedding['sparse'].indices)
print( embedding['sparse'].data)
print( embedding['sparse'].indptr)


# 测试
from utils.bge_m3_util import generate_hybrid_embeddings
embedding = generate_hybrid_embeddings(docs)
print('='*100)
print(embedding)