# 【SSE消息推送工具】
# -与FastAPI接口对接，用户异步流式推送响应结果的

import json, asyncio, queue
from queue import Queue
from typing import Dict, AsyncGenerator
from fastapi import Request

# sse状态类型
class SSEEvent:
    """SSE事件类型常量"""
    READY = "ready"         #建立链接
    PROGRESS = "progress"   #任务进度
    DELTA = "delta"         #流式输出增量
    FINAL = "final"         #最终完成的答案
    ERROR = "error"         #错误信息
    CLOSE = "__close__"     #关闭连接



# 会话列队
_session_stream:Dict[str,Queue] = {}


# 创建列队
def create_sse_queue(session_id:str) -> Queue:
    q = Queue()
    _session_stream[session_id] = q
    return q


# 移除列队
def remove_sse_queue(session_id:str):
    _session_stream.pop(session_id,None)


# 获取列队
def get_sse_queue(session_id:str) -> Queue:
    return _session_stream.get(session_id)


# 打包sse消息，发送客户端
def _sse_pack(event:str, data) -> str:
    payload = json.dumps(data, ensure_ascii=False)
    return f"event: {event}\ndata: {payload}\n\n"


# 推送消息到列队中
def push_to_session(session_id:str, event:str, data):
    # 引用类型，底层操作 _session_stream
    q = get_sse_queue(session_id)
    if q:
        q.put({"event":event,"data":data})


# 异步：提取列队，推送客户端
# -这是一个SSE生成器，用户FastAPI的：StreamingResponse
async def sse_generator(session_id:str, request:Request)-> AsyncGenerator[str, None]:

    # 获取列队
    stream_queue = get_sse_queue(session_id)

    # 是否终止
    if stream_queue is None:
        return

    # 否则:创建循环器
    loop = asyncio.get_running_loop()

    # 执行
    try:
        # 发送链接建立信息
        yield _sse_pack(SSEEvent.READY, {})

        # 循环
        while True:
            # 检测客户端是否断开
            if await request.is_disconnected():
                break

            # 使用方法循环运行监听，只要列队有内容，就往后执行
            # 如果没有，就跳过，避免async异步事件阻塞
            try:
                message =  await loop.run_in_executor(
                    None, stream_queue.get, True, 1.0
                )
            except queue.Empty:
                continue

            # 提取信息
            event = message.get("event")
            data = message.get("data")

            # 特殊情况
            if event==SSEEvent.CLOSE:
                break

            # 否则
            yield _sse_pack(event, data)

    except (asyncio.CancelledError, ConnectionResetError, BrokenPipeError):
        # 生成器直接退出==断开链接：静默退出
        return
    finally:
        # 始终执行:清理资源
        remove_sse_queue(session_id)
