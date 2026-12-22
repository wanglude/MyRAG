# 脚本中使用mineru转换读取的内容
# 用subprocee启动终端命令线程来执行转换
# 将转换的内容写出物理文件保存

# [主要针对pdf文件]
# Mineru文件转换时，需要模型，先读本地缓存
# 借助环境变量配置默认 命令下载 mineru-models-download -s modelscope -m pipeline

# 转换保存文件命令: 
# > mineru -p <文件源> -o <目标源> -b pipeline

import os
import subprocess

# 必须拷贝一下，否则子线程丢失path路径
env = os.environ.copy()
# 首次运行自动下载
env.setdefault("MINERU_WODEL_SOURCE","modelscope")


# 创建子线程
proc = subprocess.Popen(
    [
        "mineru",
        "-p",
        "G:\\Work\\python_save_project\\wld\\myrag\\knowledge_base\\sample.pdf",
        "-o",
        "G:\\Work\\python_save_project\\wld\\myrag\\output",
        "-b",
        "pipeline"
    ],
    env=env,                    #定义的环境配置
    stdout=subprocess.PIPE,     #获取子进程标准输出
    stderr=subprocess.STDOUT,   #将子进程错误合并到标准输出里面
    text= True,                 #字符串文本格式
    encoding="utf-8",           #编码
    errors="replace",           #错误替换
    bufsize=1                   #缓冲区 1字节
    
)


# 在进程中执行,输出内容在控制台显示
for line in proc.stdout:
    print(line,end="",flush=True)


# 获取状态码,0没问题
code = proc.wait()              #等进程结束
print(f"mineru命令执行的状态码:{code}")