# [日志]
from datetime import datetime
import logging 
from pathlib import Path

# 初始化日志
def setup_logging():
    """初始化日志"""

    # 目录
    LOG_DIR = Path(__file__).resolve().parent.parent / "logs"
    # 创建
    LOG_DIR.mkdir(parents=True,exist_ok=True)
    # 文件名(当前日期创建文件)
    log_file = LOG_DIR / f"{datetime.now().strftime("%Y-%m-%d")}.log"
    # log_file = LOG_DIR / "rag.log"

    # 控制台处理
    console_handler = logging.StreamHandler()   #控制台输出
    console_handler.setLevel(logging.DEBUG)     #控制台显示日志的级别

    # 文件处理
    file_handler = logging.FileHandler(
        filename=log_file,
        mode="a",           #追加模式
        encoding="utf-8"
    )
    file_handler.setLevel(logging.WARNING)         #推荐警告及以上记录文件中

    # 日志配置
    logging.basicConfig(
        level=logging.DEBUG,
        # (时间,文件名,级别,信息)
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s - ",
        handlers=[
            console_handler,
            file_handler
        ]
    )

