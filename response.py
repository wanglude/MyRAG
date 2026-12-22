# 响应：完成模型的回复

import logging
from utils.llm_util import get_llm_client
from utils.logging_util import setup_logging
from utils.sse_util import push_to_session,SSEEvent

# 日志
setup_logging()
logger = logging.getLogger(__file__)


# 提示词
ANSWER_PROMPT = """你是一名智能助手，能根据参考内容回答用户问题
要求：
1、尽量基于`参考内容`作答，不要编造不存在的事实
2、若用户的问题需要通过图片来辅助说明（例如：外观、结构、接线、示意图等），图片只能来自于本地切片文本中的图片，再答案最后，追加一个独立的图片区块
【图片】
<图片url>
<图片url>
每行一个url，如果没有合适图片则不要输出图片切块

参考内容：
{context}

历史对话：
{history}

用户问题：
{question}

请回答：
"""

# 格式化切片数据
def _format_docs(docs, budget:int):
    used = 0
    lines = []
    for doc in docs:
        # 提取评分和内容
        score = doc.get('distance', 0)
        content = doc.get('entity', {}).get('content', "")
        # 合成字符串
        doc_str = f"[score={score:.3f}]\n{content}"
        # 判断长度
        if used + len(doc_str) > budget:
            break
        # 否则
        used += len(doc_str)
        lines.append(doc_str)

    # 返回
    return "\n\n".join(lines), budget-used



# 格式化历史记录
def _format_history(history, budget:int):
    used = 0
    lines = []
    for message in history:
        # 提取内容
        content = message.get('content', "")
        if not content:
            continue
        # 整理内容
        label = "用户" if message.get("role","")=="user" else "助手"
        line = f"{label}:{content}"
        # 判断长度
        used += len(line)
        if used > budget:
            break
        # 否则
        
        lines.append(line)

    # 返回
    return "\n".join(lines), budget-used



# 构建提示词
def _build_prompt(rewritten_query,history,docs):
    # 格式化列表数据
    context_str,_ = _format_docs(docs, 3000)
    history_str,_ = _format_history(history, 2000)

    # 生成
    prompt = ANSWER_PROMPT.format(
        context = context_str or "无参考内容",
        history = history_str or "无参考内容",
        question = rewritten_query
    )

    print(prompt)
    return prompt


# 流式输出
def _stream_generate(session_id, prompt):
    try:
        # 获取模型
        llm = get_llm_client()
        # 结果
        result = ""
        # 流式输出
        for chunk in llm.stream(prompt):
            # 数据
            data = getattr(chunk, "content", "") or ""
            # 判断
            if data:
                # 累加记录内容
                result += data

                #流式输出
                push_to_session(session_id, SSEEvent.DELTA, {"delta":data})
    except Exception as ex:
        logger.error(f"流式输出出现错误:{str(ex)}")
    return result


# 非流式输出
def _invoke_generate(prompt):
    try:
        # 获取模型
        llm = get_llm_client()
        result = llm.invoke(prompt)
        return result.content
    
    except Exception as ex:
        logger.error(f"非流式输出出现错误:{str(ex)}")
        return f"系统回复出现问题：{str(ex)}"




# 主运行方法(会话id，重写问题，历史记录，相关块，是否流式输出)：
def process(session_id, rewritten_query,history,docs,is_stream):

    # 生成提示词
    prompt = _build_prompt(rewritten_query,history,docs)

    # 答复
    if is_stream:
        # 流式
        answer = _stream_generate(session_id, prompt)
    else:
        # 非流式
        answer = _invoke_generate(prompt)

    # 返回
    return answer