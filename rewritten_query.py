#【指代消解】

import logging, json
from utils.llm_util import get_llm_client, extract_json_from_markdown
from utils.logging_util import setup_logging

# 日志目标
setup_logging()
logger = logging.getLogger(__file__)


# 提示词：
REPHRASE_PROMPT = """你是一个专业的对话重写助手。你的任务是根据历史对话，将用户当前的问题重写为一个独立、完整、指代明确的问题。
历史会话：{history_text}
用户问题：{query}
只输出一个严格的JSON对象，格式如下：{{"rewritten_query":"重写后的完整问题"}}
注意：
1、如果当前问题已经完整，就直接返回原问题
2、如果用户使用了指代词，如"这个"、"它"、"那"，就需要结合历史会话进行指代消解
3、不要输出任何额外的解释文本或Markdown标记，只输出合法的JSON
"""


# 主运行操作
def process(query:str, history) -> str:
    try:
        # 获取模型对象，要格式化输出，json格式
        client = get_llm_client(response_format=True)
        logger.info(f"1-获取模型客户端")

        # 裁剪历史记录==>短期记忆：最多保留5条
        history = history[-5:] if len(history)>5 else history
        # -组合成语句
        history_text = "\n".join([ f"{item['role']}:{item['content']}" for item in history ])
        logger.info(f"2-历史对话：\n{history_text}")


        # 提示词格式化生成
        prompt = REPHRASE_PROMPT.format(
            history_text = history_text if history_text else "暂无历史记录",
            query = query
        )
        logger.info(f"3-重写提示：\n{prompt}")


        # 调用进行重写-指代替换了
        llm_response = client.invoke(prompt)
        content = llm_response.content.strip()
        logger.info(f"4-重写的问题：\n{content}")

        # 解析json格式
        clean_content = extract_json_from_markdown(content)
        obj = json.loads(clean_content)
        # 获取最终重写的问题
        rewritten_query = obj.get("rewritten_query", query)
        logger.info(f"5-最终重写问题：\n{rewritten_query}")

    except Exception as ex:
        logger.error(f"问题重写失败：{str(ex)}")
        # 就是原来问题，报错没有成功
        rewritten_query = query

    # 返回
    return rewritten_query
