#【针对MD图片内容处理的流水线】
# 前提：资源已经由：mineru处理好了：md文档，images图片都有了
"""
流程：
    1. 读取 Markdown 内容及同级 images/ 目录
    2. 筛选被文档引用的图片，并提取「章节标题 + 上文 + 下文」
    3. 调用 VLM(视觉大模型) 生成图片中文标题
    4. 上传图片到 MinIO，替换 Markdown 中的本地图片链接，换成minio地址
    5. 另存为 <文件名>_new.md
"""
# =====【一、导入模块】=======================================================================
import base64       # 图片转 base64，拼成 data URL 传给多模态模型
import logging      # 日志
import os           # 读环境变量、列目录
import re           # 正则：识别图片行、标题行、图片引用
import sys          # 读取命令行入参
from pathlib import Path            # 路径操作（stem/parent/suffix）
from typing import Dict, List, Tuple  # 类型标注
from dotenv import load_dotenv      # 加载 .env 配置
from utils.logging_util import setup_logging   # 日志初始化（控制台 + 文件）
from utils.minio_util import get_minio_client  # MinIO 客户端单例



# =====【二、初始化】=======================================================================
load_dotenv()                       # 先把 .env 读进环境变量，后面 os.getenv 才拿得到
setup_logging()                     # 初始化日志格式与输出位置
logger = logging.getLogger(__name__)



# =====【三、全局常量】=======================================================================
IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".gif", ".bmp", ".webp"}  # 允许处理的图片扩展名
MAX_CTX_CHARS = 100                                              # 送给模型的上下文最大字符数（每段）
IMAGE_LINE_RE = re.compile(r"^!\[.*?\]\(.*?\)$")                 # 整行只有一张图片（![alt](src)）
HEADING_RE = re.compile(r"^#{1,6}\s+")                           # Markdown 标题行（# ~ ######）
DEFAULT_MD_PATH = r"G:\Work\python_save_project\wld\myrag\output\万用表RS-12的使用\auto\万用表RS-12的使用.md"  # 不传参时的默认文档

# 图片信息的统一结构：(文件名, 绝对路径, (章节标题, 上文, 下文))
ImageInfo = Tuple[str, str, Tuple[str, str, str]]


# =====【四、上下文提取：纯文本操作，没有网络的：离线】=======================================================================
# -这里给出的代码是参考，不同需求会变 -代码是通用的

def _limit_paragraphs(lines: List[str], max_chars: int = MAX_CTX_CHARS, backward: bool = False) -> str:
    """把行切成段落（空行/图片行为边界），在字符预算内取整段，至少保留一段。

    Args:
        lines: 待处理的文本行
        max_chars: 字符预算，中文按字计
        backward: True 时从靠近图片的一端开始取（用于图片上文）
    """
    # ① 段落化：连续非空行合成一段，空行或图片行作为段落分隔
    paragraphs, current = [], []
    for line in lines:
        text = line.strip()
        if not text or IMAGE_LINE_RE.match(text):  # 空行 / 纯图片行 → 当前段结束
            if current:
                paragraphs.append("\n".join(current))
                current = []
            continue
        current.append(text)                       # 普通文本行，累积到当前段
    if current:                                    # 处理文件末尾没有空行的情况
        paragraphs.append("\n".join(current))

    # ② 方向调整：上文场景把"离图片最近的段落"排到最前面
    if backward:
        paragraphs.reverse() #到排序，就变成原文的顺序了

    # ③ 预算截断：整段整段地取，超出预算就停
    picked, total = [], 0
    for para in paragraphs:
        if picked and total + len(para) > max_chars:  # 已有一段时才会因超预算而中断
            break                                      # 保证首段再长也会被返回，不会出现空上下文
        picked.append(para)
        total += len(para)

    # ④ 还原顺序：上文最终仍按文档原序输出，读起来更自然
    if backward:
        picked.reverse() #到排序，变成原文顺序
    return "\n\n".join(picked)


def _image_context(lines: List[str], image_idx: int) -> Tuple[str, str, str]:
    """基于 Markdown 结构提取图片所属标题、上文、下文。

    Args:
        lines: 文档按行拆分后的列表
        image_idx: 图片所在行号
    """
    # ① 向上找最近的标题行，作为该图片的章节归属
    heading, start = "", 0
    for i in range(image_idx - 1, -1, -1):
        if HEADING_RE.match(lines[i]):
            heading, start = lines[i].strip(), i + 1  # 上文从标题的下一行开始（标题单独用）
            break

    # ② 向下找下一个标题行，作为下文边界；找不到就到文末
    end = next((i for i in range(image_idx + 1, len(lines)) if HEADING_RE.match(lines[i])), len(lines))

    # ③ 分别取上文（反向、贴近图片）和下文（正向、贴近图片）
    return (
        heading,
        _limit_paragraphs(lines[start:image_idx], backward=True),
        _limit_paragraphs(lines[image_idx + 1:end]),
    )


def collect_images(md_content: str, images_dir: Path) -> List[ImageInfo]:
    """筛选 images/ 目录中被文档引用的图片，附首个引用处的上下文。

    以磁盘目录为准遍历，而不是解析 Markdown 中的链接：
    目录里存在但文档未引用的图片会被跳过（不上传、不摘要）。
    """
    logger.info(f"step_2: 扫描图片目录: {images_dir}")
    lines = md_content.split("\n")   # 全文按行拆分一次，供后续定位复用
    images: List[ImageInfo] = []

    # ① 遍历目录（排序保证每次运行的输出顺序稳定）
    for name in sorted(os.listdir(images_dir)):
        # ② 扩展名过滤，非图片文件（如 notes.txt）直接跳过
        if Path(name).suffix.lower() not in IMAGE_EXTS:
            continue

        # ③ 在 Markdown 中匹配 `![...](...文件名...)`，路径前缀不限（./images/、images/、绝对路径都能命中）
        reference_re = re.compile(r"!\[.*?\]\(.*?" + re.escape(name) + r".*?\)")
        idx = next((i for i, line in enumerate(lines) if reference_re.search(line)), None)
        if idx is None:              # 未被引用的图片不处理
            logger.debug(f"图片 {name} 未在文档中被引用，跳过。")
            continue

        # ④ 只取第一个引用处的上下文来生成摘要，避免同一图片重复调用模型
        images.append((name, str(images_dir / name), _image_context(lines, idx)))

    logger.info(f"找到 {len(images)} 张需要处理的有效图片。")
    return images



# =====【五、调用多模态视觉模型，生成图片信息和摘要】=======================================================================
def _summarize(client, model: str, image_path: str, doc_title: str,
               context: Tuple[str, str, str]) -> str:
    """调用 VLM 生成图片的中文标题，失败时降级为占位文案。

    Args:
        client: OpenAI 兼容客户端
        model: 视觉模型名称
        image_path: 图片本地路径
        doc_title: 文档标题（文件名，不含扩展名）
        context: (章节标题, 上文, 下文)
    """
    # ① 组装上下文，空的部分不写入提示词；全空时给一句兜底文案
    # 元组：元素的组合，里面都是独立元素
    # 可以定义多个变量，分别提取   x,y,z = (111, 222, 333)
    heading, pre_text, post_text = context

    # 组合信息
    context_info = "\n".join(
        f"{label}：{text}"
        for label, text in (("所属章节标题", heading), ("图片上文", pre_text), ("图片下文", post_text))
        if text
    ) or "无可用上下文"

    try:
        # ② 图片读成二进制再 base64 编码，拼成 data URL（无需先上传即可给模型看）
        payload = base64.b64encode(Path(image_path).read_bytes()).decode("utf-8")

        # ③ 一次请求包含两段内容：文字提示 + 图片，走 OpenAI 兼容协议
        response = client.chat.completions.create(
            model=model,
            messages=[{
                "role": "user",
                "content": [
                    {
                        "type": "text",
                        "text": f"""任务：为Markdown文档中的图片生成一个简短的中文标题。
                                背景信息：
                                    1. 所属文档标题："{doc_title}"
                                    2. 图片上下文：
                                        {context_info}
                                请结合图片视觉内容和上述上下文信息，用中文简要总结这张图片的内容，
                                生成一个精准的中文标题（不要包含"图片"二字）。""",
                    },
                    # 固定按 jpeg 声明（与 Data URL 约定一致，模型通常按文件魔数识别真实格式）
                    {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{payload}"}},
                ],
            }],
            max_tokens=100,     # 只要短标题
            temperature=0.3,    # 低温，输出更稳定
        )

        # ④ 清洗结果：去首尾空白 + 去掉换行，防止破坏 Markdown 语法
        return response.choices[0].message.content.strip().replace("\n", " ")
    except Exception as e:
        # ⑤ 单张图片失败不影响整体流程，用占位文案继续
        logger.warning(f"图片摘要生成失败 {image_path}: {e}")
        return "图片描述"


def generate_summaries(doc_stem: str, images: List[ImageInfo]) -> Dict[str, str]:
    """批量生成 {文件名: 标题}，客户端初始化失败时返回空字典。"""
    logger.info("step_3：生成图片总结")

    # ① 延迟导入并创建客户端：缺包、缺 key 都只降级，不让整个脚本崩掉
    # 项目优化：为了提升项目运行效率和资源占用，对不常用的资源模块，采取的是延迟导入
    try:
        from openai import OpenAI
        client = OpenAI(
            api_key=os.getenv("DASHSCOPE_API_KEY"),
            base_url=os.getenv("DASHSCOPE_BASE_URL"),
        )
    except Exception as e:
        logger.error(f"初始化 VLM 客户端失败: {e}")
        return {}                      # 返回空字典 → 后续不做任何链接替换

    # ② 逐张图片串行生成标题，最终得到 {文件名: 标题}
    model = os.getenv("DASHSCOPE_MODEL_NAME")
    return {name: _summarize(client, model, path, doc_stem, ctx) for name, path, ctx in images}




# =====【六、上传Minio/替换md中的图片路径】=======================================================================
def upload_and_replace_images(minio_client, doc_stem: str, images: List[ImageInfo],
                              summaries: Dict[str, str], md_content: str) -> str:
    """上传图片到 MinIO，并把 Markdown 中的图片链接替换为远端地址 + 摘要。

    Returns:
        替换后的 Markdown 全文
    """
    logger.info("step_4：上传图片并替换链接")
    bucket = os.getenv("MINIP_BUCKET_NAME")
    base_url = f"http://{os.getenv('MINIO_ENDPOINT')}/{bucket}"  # 拼接对象访问地址前缀
    uploaded: Dict[str, str] = {}                                # 文件名 → 远端 URL

    # ① 逐张上传：对象名按文档名分目录，避免不同文档的图片重名互相覆盖
    # -迭代遍历，提取名称和完整路径，第三个上下文不要_
    for name, path, _ in images:
        object_name = f"{doc_stem}/{name}"  #"C:\....\imgages\936293492837982379283928374.jpg"

        # ② 客户端未初始化（MinIO 不可用）时走 mock 分支，保证流程能跑完
        if minio_client is None:
            logger.warning("MinIO 客户端未初始化，跳过实际上传。")
            uploaded[name] = f"http://mock-minio/{object_name}"
            continue

        try:
            ext = Path(path).suffix.lower()                      # .jpg / .JPG
            minio_client.fput_object(
                bucket, 
                object_name, 
                path,
                content_type=f"image/{ext[1:]}" if ext else "application/octet-stream",
            )
            uploaded[name] = f"{base_url}/{object_name}"
            logger.info(f"图片上传成功: {name} -> {uploaded[name]}")
        except Exception as e:
            logger.warning(f"图片上传失败 {name}: {e}")           # 上传失败则不登记，后续保留原本地链接

    # ③ 替换 Markdown 中所有引用：alt 换成摘要，src 换成远端 URL
    for name, summary in summaries.items():
        remote_url = uploaded.get(name)
        if not remote_url:              # 没上传成功或没有摘要 → 保持原样
            continue

        # 通过正则匹配，re.IGNORECASE不区分大小写
        pattern = re.compile(r"!\[.*?\]\(.*?" + re.escape(name) + r".*?\)", re.IGNORECASE)
        # 用函数式替换：摘要里若出现反斜杠，不会像字符串模板那样被当成正则转义/反向引用
        md_content = pattern.sub(lambda _, s=summary, u=remote_url: f"![{s}]({u})", md_content)

    logger.info(f"成功替换了 {len(uploaded)} 张图片的链接。")
    return md_content



# =====【七、生成备份文件】=======================================================================
def backup_markdown(md_path: Path, content: str) -> Path:
    """把处理结果写入 <文件名>_new.md（原文件不动）。"""
    logger.info("step_5：备份新文件")
    new_path = md_path.with_name(f"{md_path.stem}_new{md_path.suffix}")  # 同目录、同后缀，仅改文件名
    new_path.write_text(content, encoding="utf-8")
    logger.info(f"处理后的文件已备份至: {new_path}")
    return new_path




#=====【八、总流程】===============================================================
def process_md_image(md_path:str) -> str:
    """完整的流程：读取 -> OCR扫描 -> VLM摘要 -> 上传minio/替换md图片路径 -> 备份"""
    # ① 读取 Markdown 全文
    logger.info("step_1: 读取 MD 内容")
    path = Path(md_path)
    md_content = path.read_text(encoding="utf-8")
    images_dir = path.parent / "images"  # 约定：images 目录与 md 文件同级

    # ② 找出被引用的图片及其上下文
    # -负责遍历内容，对应图片目录，提取图片列表
    images = collect_images(md_content, images_dir)

    # ③ 调用 VLM 生成图片标题
    summaries = generate_summaries(path.stem, images)
    logger.info(summaries)

    # ④ 上传图片并把本地链接替换成远端地址
    new_content = upload_and_replace_images(
        get_minio_client(), path.stem, images, summaries, md_content
    )

    # ⑤ 另存为新文件，返回其路径
    new_path = backup_markdown(path, new_content)
    logger.info(f"图片处理完成，新的备份文件路径为：{new_path}")
    return new_path



#=============================================================================
# 执行
if __name__=="__main__":
    # 启动主运行，提供md文档路径就可以
    # 支持执行命令的时候，能获取，如果没有，用默认值
    #> python 05-md_image_handler.py "路径1" "路径2"
    #>   命令           0               1       2
    process_md_image( sys.argv[1] if len(sys.argv)>1 else DEFAULT_MD_PATH )


# 这个文件的每一个环节，执行的每一步，必须要能口述说明。
# 复杂PDF格式处理中，针对图片部分的介绍。-面试经常问。

"""
pdf是复杂的文件，是比较烦的，我们采取的方式就是 
首先，用mineru来解析所有的PDF文档，这样就生成每个文档的一套图片与md文件
然后，先解决图片问题，采用OCR扫描，识别图片，组合图片在文档中的上下文内容
这个内容不多，也就提取100个字符左右，知道图片在什么地方，有了上下文也可以
生成图片摘要
接着将这些信息交给 VLM（视觉/多模态大模型）生成图片总结摘要。
然后上传到预先配置好的minio里面，
同时也会更新md文档内容，创建一个备份文件，
至此，pdf文档解析完毕。
"""