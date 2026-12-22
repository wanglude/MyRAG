# [转换pdf文档工具:mineru
import sys,time,subprocess,logging
from pathlib import Path

# 路径
PROJECT_PATH = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_PATH))

# 日志对象
from utils.logging_util import setup_logging
logger = logging .getLogger(__file__)
setup_logging()



# 执行转换:0没问题
def execute_mineru(pdf_path_obj:Path,output_dir_obj:Path) -> int:

    # 判断过滤
    if not Path(pdf_path_obj).exists():
        print(f"警告:文件不存在:{pdf_path_obj}")
        print("请修改 pdf_path_obj 为有效的PDF 文件路径")
    else:
        pdf_path_obj = Path(pdf_path_obj)
        if not pdf_path_obj.exists():
            print(f"警告:文件不存在:{pdf_path_obj}")


    # 获取输出目录
    output_dir_obj = Path(output_dir_obj)

    # 命令
    cmd = [
            "mineru",
            "-p",str(pdf_path_obj),
            "-o",str(output_dir_obj),
            "-b","pipeline"
    ]

    # 时间
    start_ts = time.time()

    # 命令工具
    proc = subprocess.Popen(
        cmd,
        stdout=subprocess.PIPE,     #获取子进程标准输出
        stderr=subprocess.STDOUT,   #将子进程错误合并到标准输出里面
        text= True,                 #字符串文本格式
        encoding="utf-8",           #编码
        errors="replace",           #错误替换
        bufsize=1                   #缓冲区 1字节  
    )

    # 输出日志
    for line in proc.stdout:
        logger.debug(f"[mineru] {line.rstrip()}")

    # 等待
    return_code = proc.wait()

    # 信息日志
    elapsed = time.time() - start_ts
    if return_code == 0:
        logger.info(f"转换完成, 耗时{elapsed:.2f}秒, code:{return_code}")
    else:
        logger.error("转换失败")

    # 返回
    return return_code



# 测试读取预览
def _get_output_path(pdf_path_obj:Path,output_dir_obj:Path) -> int:
    file_stem = pdf_path_obj.stem
    md_path = output_dir_obj / file_stem / "auto" / f"{file_stem}.md"
    return str(md_path)


# 测试
if __name__=="__main__":
    pdf_path = Path(r"G:\Work\python_save_project\wld\myrag\knowledge_base\万用表RS-12的使用.pdf")
    output_path = Path(r"G:\Work\python_save_project\wld\myrag\output")
    # 执行
    code = execute_mineru(pdf_path,output_path)
    # 判断
    if code ==0:
        md_path = _get_output_path(pdf_path,output_path)
        logger.info(f"转换成功, Markdown文件路径: {md_path}")