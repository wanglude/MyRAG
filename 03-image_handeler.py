# [图片处理]
# 使用 VLM带有图像处理的多模态模型解释解读图片内容
# 安装: pip install langchain-text-splitters

import os,base64
from dotenv import load_dotenv
from openai import OpenAI
load_dotenv()

# 图片路径
image_path = r"G:\Work\python_save_project\wld\myrag\output\万用表RS-12的使用\auto\images\f179d9399297a15b5d4e764602734c25302eec0b528b231f0e455ca9c76dce0b.jpg"

# 读取图片
with open(image_path,"rb") as f:
    image_base64 = base64.b64encode(f.read()).decode("utf-8")


# 模型客户端
client = OpenAI(
    api_key=os.getenv("DASHSCOPE_API_KEY"),
    base_url=os.getenv("DASHSCOPE_BASE_URL")
)

# 构建图片对应的上下文内容
doc_title = "万用表RS-12的使用"
section_heading = ""
pre_text = """使用说明书
RS-12
编号: 123-1939
数字万用表"""
post_text=""

# 所有内容的列表
context_parts = []

# 处理
if section_heading:
    context_parts.append(f"所属章节的标题：{section_heading}")
if pre_text:
    context_parts.append(f"图片上文的内容：{pre_text}")
if post_text:
    context_parts.append(f"图片下文的内容：{post_text}")

# 上下文信息
context_info = "\n".join(context_parts) if context_parts else "无上下文可用"

# 访问多模态模型：支持图片
response = client.chat.completions.create(
    model="qwen3.8-flash",
    messages=[
        {
            "role":"user",
            "content":[
                {
                    "type":"text",
                    "text":f"""
                    为当前markdown文档中的图片生成一个简短的中文介绍，
                    背景信息：
                    1、所属的标题：{doc_title}
                    2、图片上下文内容：{context_info}
                    结合图片内容和上下文信息，用中文简要总结该图片内容
                    """
                },
                {
                    "type":"image_url",
                    "image_url":f"data:image/jpeg;base64,{image_base64}"
                }
            ]
        }
    ],
    max_tokens=100
)
image_desc = response.choices[0].message.content
print(image_desc)

# 图片入库 使用minio
# 使用podman，开通功能，映射端口