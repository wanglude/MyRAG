# 图片上传minio

from minio import Minio
from minio.error import S3Error


# 封装方法
def main():
    # 创建客户端
    client = Minio(
        "172.30.7.155:9000",        #端口时9001，API是9000
        access_key="minioadmin",
        secret_key="minioadmin",
        secure=False
    )

    # 文件
    source_file = r"G:\Work\python_save_project\wld\myrag\output\万用表RS-12的使用\auto\images\d329d008ba12d6f5eed073b52a378a6829cb4c1baef85b0d77934fa902bbb7fd.jpg"

    # 目标
    bucket_name = "my-test"
    destination_file = "rs12.jpg"

    # 访问是否存在
    found = client.bucket_exists(bucket_name)
    if not found:
        # 创建一个
        client.make_bucket(bucket_name)

    # 上传
    client.fput_object(bucket_name, destination_file, source_file)
    print("图片上传成功！")



# 运行
if __name__=='__main__':
    try:
        main()
    except S3Error as ex:
        print(f"MinIO 服务端错误: {ex}")
    except Exception as ex:
        # WinError 10061 多为 9000 端口未发布或 MinIO 容器未启动
        print(f"{type(ex).__name__}: {ex}")