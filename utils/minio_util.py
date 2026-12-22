# minio客户端工具
import os,logging
from dotenv import load_dotenv
from minio import Minio

# 日志对象
from utils.logging_util import setup_logging
logger = logging .getLogger(__file__)
setup_logging()


load_dotenv()


try:
    client = Minio(
        os.getenv("MINIO_ENDPOINT"),
        access_key=os.getenv("MINIO_ACCESS_KEY"),
        secret_key=os.getenv("MINIO_SECRET_KEY"),
        secure=False
    )
    found = client.bucket_exists(os.getenv("MINIP_BUCKET_NAME"))
    if not found:
            # 创建一个
            client.make_bucket(os.getenv("MINIP_BUCKET_NAME"))
except Exception as ex:
    logger.error(f"Minio客户端生成失败！{ex}")
    client = None

# 获取方法
def get_minio_client():
    return client