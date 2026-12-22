"""
"""

import os, time, logging

from fastapi import FastAPI, Request,BackgroundTasks
from pydantic import BaseModel, Field
from starlette.responses import FileResponse, StreamingResponse
from starlette.staticfiles import StaticFiles

import rewritten_query, search_embedding, response
from utils.logging_util import setup_logging
from utils.sse_util import SSEEvent,sse_generator,create_sse_queue,push_to_session
from utils import history_util

# 日志
setup_logging()
logger = logging.getLogger(__file__)

# 常量:获取当前项目根目录的绝对路径
ROOT = os.path.abspath(os.path.dirname(__file__))
# 常量:页面文件的具体路径
FRONT_PAGE_DIR = os.path.join(ROOT, 'front')


# 格式约束
class QueryRequest(BaseModel):
    is_stream:bool = Field(True, description="是否流式返回")
    query:str = Field(..., description="用户问题")
    session_id:str = Field(..., description="会话ID")



# 核心：RAG检索
def run_rag(session_id:str, question:str, is_stream:bool):
    try:
        # 1、消息过滤-指代替换
        # -湘江消息添加到队列中
        push_to_session(
            session_id,
            SSEEvent.PROGRESS,
            {"done_list":[], "running_list":["问题重写"], "status":"processing"}
        )

        # -获取聊天历史
        before_history = history_util.get_history(session_id)

        # -重写问题-指代替换
        rq = rewritten_query.process(query=question, history=before_history)

        # -历史列表中新增用户信息
        history_util.add_user_message(session_id, question, rq)

        # 2、混合检索
        # -湘江消息添加到队列中
        push_to_session(
            session_id,
            SSEEvent.PROGRESS,
            {"done_list":["问题重写"], "running_list":["混合检索"], "status":"processing"}
        )
        # -向量检索，提供重写问题
        result = search_embedding.process(rq)
        # -提取结果
        docs = result.get("embedding_chunks", [])


        # 3、生成答案
        push_to_session(
            session_id,
            SSEEvent.PROGRESS,
            {"done_list":["问题重写","混合检索"], "running_list":["模型回复"], "status":"processing"}
        )
        # -获取答复结果
        answer = response.process(session_id, rq, before_history, docs,is_stream)
        # -历史列表中新增AI信息
        history_util.add_assistant_message(session_id, answer)

        # 4、RAG完成
        push_to_session(
            session_id,
            SSEEvent.PROGRESS,
            {"done_list":["问题重写","混合检索","模型回复"], "running_list":[], "status":"completed"}
        )
        # -结束流推送
        if is_stream:
            push_to_session(session_id, SSEEvent.FINAL, {"answer":answer, "status":"completed"})
            push_to_session(session_id,SSEEvent.CLOSE, {})

        # 5、最终
        return{"answer":answer, "rewritten_query":rq}





    except Exception as ex:
        push_to_session(session_id,SSEEvent.ERROR, {"error":str(ex)})
        push_to_session(session_id, SSEEvent.CLOSE,{})
        return{"answer":"抱歉，RAG检索过程故障！","error":str(ex)}




# 注册所有路由接口
def _register_routes(app:FastAPI):

    # 主页
    @app.get("/")
    async def index():
        # 返回页面
        return FileResponse( os.path.join(FRONT_PAGE_DIR, "chat.html"))


    

    @app.post("/query")
    async def query(request:QueryRequest,background_tasks:BackgroundTasks):
        # 启动RAG检索
        if request.is_stream:
            # 流式输出
            # 创建队列
            create_sse_queue(request.session_id)
            # 启动后台任务：启动一个独立的线程（多线程）没来执行RAG执行
            background_tasks.add_task(run_rag,request.session_id, request.query, request.is_stream)
            # 返回:客户端浏览器可以获取到，然后它会通过这里的参数再去调用另一个接口，要结果
            return{
                "task_id":request.session_id,
                "session_id":request.session_id
            }

        else:
            # 非流式
            result = run_rag(request.session_id, request.query, request.is_stream)
            # 返回：直接返回结果给客户端浏览器，js脚本自动处理显示
            return{
                "session_id": request.session_id,
                "answer": result.get("answer",""),
                "error": None
            }


    # 接口：流式回发
    @app.get("/stream/{session_id}")
    async def stream(session_id:str, request:Request):
        # 流式返回
        return StreamingResponse(
            sse_generator(session_id,request),
            media_type="text/event-stream"  
        )


# 创建FaseAPI应用
def create_app() -> FastAPI:
    # 实例
    app = FastAPI()
    # 挂载：静态资源目录-网页
    app.mount("/front", StaticFiles(directory=FRONT_PAGE_DIR), name="front")

    # 调用方法：注册接口
    _register_routes(app)

    # 返回
    return app



if __name__=="__main__":
    # 按需导入
    import uvicorn
    # 运行
    app = create_app()
    # 服务器
    uvicorn.run("app:create_app", host="127.0.0.1", port=8000, reload=True,factory=True)


