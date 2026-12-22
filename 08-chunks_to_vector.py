#【智能切块+向量化==> 向量化.json文档 】

# 导入模块
import re, json
from langchain_core.documents import Document
from langchain_text_splitters import MarkdownHeaderTextSplitter, RecursiveCharacterTextSplitter
import numpy as np
from typing import Dict
from utils.bge_m3_util import generate_hybrid_embeddings


##########################################################################

# 定义常量
MAX_LEN = 2000  #区块最大长度
MIN_LEN = 500   #区块最小长度
OVERLAP = 200   #重叠区大小-参考最大
# 批次大小
embedding_bath_size = 5

# 表格适配
TABLE_RE = re.compile(r"<table.*?</table>", re.IGNORECASE | re.DOTALL)

#===========================================================================
# 智能切块总体划分 四个 部分

# 按照标题来切分======================================================
def split_by_header(md_path) -> list:
    # 创建切分对象
    splitter = MarkdownHeaderTextSplitter([
        ("#", "Header 1"),
        ("##", "Header 2"),
        ("###", "Header 3"),
        ("####", "Header 4"),
        ("#####", "Header 5"),
        ("######", "Header 6")
    ])
    # 读取、切分、返回
    with open(md_path, "r", encoding="utf-8") as file:
        return splitter.split_text( file.read() )


# 原文内容中表格处理===================================================
def atomize(content, text_splitter) -> list:
    # 定义变量
    elements = []
    last = 0       #默认，<table 的第一个字符索引：0
    
    # 迭代：正则适配表格内容，然后返回出来，适配不到就不会提取返回
    for m in TABLE_RE.finditer(content): 
        # 表格前面有文本嘛?
        if m.start() > last:
            # 截取前面的内容
            text = content[last : m.start()]
            # 如果去除空格有内容
            if text.strip():
                elements.extend( text_splitter.split_text(text) )
        # 表格
        table = m.group(0)
        elements.append(table)
        last = m.end()

    # 最后一个表格后面的内容
    if last < len(content) and content[last:].strip():
        elements.extend( text_splitter.split_text(content[last:]) )

    # 返回
    return elements



# 贪心打包：同一个标题下的块进行合并=====================================
def pack(elements, metadata) -> list:
    """
    贪心：将原来的子元素进行装箱：
    - 正常情况：累计内容 <= MAX_LEN
    - 巨型表格：自身会超限，单独成块
    - 短文本+表格：强制合并
    """
    # 变量-联合声明
    chunks, buf = [], ""

    # 迭代遍历
    for elem in elements:

        #是否表格
        is_table = elem.strip().lower().startswith("<table")

        # 判断：是表格且是巨型表格
        if is_table and len(elem) > MAX_LEN:
            # 判断内容
            if buf and len(buf) < MIN_LEN:
                chunks.append( Document(page_content=buf + "\n\n" + elem, metadata=metadata) )
            else:
                if buf:
                    # 内容超最低限度500了，单独一个
                    chunks.append( Document(page_content=buf, metadata=metadata) )
                chunks.append( Document(page_content=elem, metadata=metadata) )
            # 复原
            buf = ""
            # 跳过后续
            continue

        # 常规装箱
        sep = "\n\n" if buf else ""
        candidate = buf + sep + elem

        # 判断大小
        if len(candidate) <= MAX_LEN:
            buf = candidate #没超限，继续
        elif buf and len(buf) < MIN_LEN and is_table:
            buf = candidate #内容不多，是表格前缀，强制合并
        else:
            # 超限
            if buf:
                chunks.append( Document(page_content=buf, metadata=metadata) )
            buf = elem

    # 最终
    if buf: 
        chunks.append( Document(page_content=buf, metadata=metadata) )

    # 返回
    return chunks


# 优化，过小块进行合并:[碎片化处理]======================================

# 是否可以合并
def same_section(a, b) -> bool:
    # 变量，获取元信息
    ma, mb = a.metadata or {}, b.metadata or {}
    # 是否相同
    if ma==mb:
        return True

    # 变量，源信息中获取指定的内容
    h1a, h1b = ma.get("Header 1", ""), mb.get("Header 1", "")
    # 判断
    if h1a and h1a==h1b:
        return True
    
    # 默认
    return not ma or not mb


# 合并后的文本ok嘛
def merge_ok(txt) -> bool:
    # 小于最大上限 或者 表格豁免
    return len(txt)<=MAX_LEN or "<table" in txt.lower()


# 合并metadata
def pick_meta( a, b ):
    if not a: 
        return b
    if not b:
        return a
    return a if len(a) > len(b) else b


# 合并
def merge_small(chunks) -> list:
    """
    循环迭代，而且要有多次，将：< MIN_LEN 的小块与相邻同章节块 合并
    """
    for _ in range(10):
        # 变量
        result, changed = [], False
        # 循环
        i = 0
        while i < len(chunks):
            # 提取
            c = chunks[i]

            # 够大了，保留
            if len(c.page_content) >= MIN_LEN:
                result.append(c)
                i += 1
                continue

            # 尝试向后面合并↓
            if i+1 < len(chunks) and same_section(c, chunks[i+1]):
                # 合并
                txt = c.page_content + "\n\n" + chunks[i+1].page_content
                # 合并后ok嘛？
                if merge_ok(txt):
                    meta = pick_meta( c.metadata, chunks[i+1].metadata )
                    result.append(Document(page_content=txt, metadata=meta))
                    i += 2
                    changed = True
                    continue

            # 尝试向前面合并↑
            if result and same_section(result[-1], c):
                # 合并
                txt = result[-1].page_content + "\n\n" + c.page_content
                # 合并后ok嘛？
                if merge_ok(txt):
                    meta = pick_meta( result[-1].metadata, c.metadata )
                    result.append(Document(page_content=txt, metadata=meta))
                    i += 1
                    changed = True
                    continue

            # 合不了，留下
            result.append(c)
            i += 1

        # 替换，准备下一轮
        chunks = result
        if not changed:  #如果当前这轮没有变动，可以结束
            break 

    # 返回
    return chunks



# 表格内容线性化
from typing import List
from utils.table_linearizer import MarkdownTableLinearizer

def linearize_chunks(chunks) -> list:
    result = []
    # 遍历
    for chunk in chunks:
        content = chunk.page_content
        #表格内容线性化
        new_content = MarkdownTableLinearizer.process(content)

        # 创建新的块
        new_doc = Document(page_content=new_content, metadata=chunk.metadata.copy())
        # 加入
        result.append(new_doc)

    # 返回
    return result



# 主运行方法===========================================================
def smart_split(md_path) -> list:

    # 1、宏观切分：按照标题进行切
    docs = split_by_header(md_path)

    # 2、按照递归字符切分对象：提供微观切分
    # - 等会传入方法去使用，这样，这里创建一个就可以，引用类型的
    text_splitter = RecursiveCharacterTextSplitter(chunk_size=MAX_LEN, chunk_overlap=OVERLAP)

    # 结果列表
    chunks = []

    # 迭代遍历宏观结果
    for doc in docs:
        # 3、原有内容中的表格-单独处理-返回处理后的元素
        elements = atomize(doc.page_content, text_splitter)
        # 3、贪心打包：同一个标题下的块进行合并:调用方法，提供原始内容与表格处理
        chunks.extend( pack(elements, doc.metadata) ) #-----------------【传入metadata】

    # 4、优化处理：将太小的小块进行前后合并
    chunks = merge_small(chunks)


    # 5、表格内容需要线性化
    chunks = linearize_chunks(chunks)

    # 返回
    return chunks

##########################################################################

# 统一格式转换方法
def _parse_chunk(chunk, default_filename):
    # 兼容列表情况的递归处理
    if isinstance(chunk, list):
        return [ _parse_chunk(c, default_filename) for c in chunk]

    # 属性判断处理
    if hasattr(chunk, "metadata") and hasattr(chunk, "page_content"):
        metadata, content = chunk.metadata, chunk.page_content
    elif isinstance(chunk, dict):
        metadata, content = chunk.get("metadata",{}), chunk.get("page_content","")
    else:
        raise ValueError(f"不支持的chunk类型：{type(chunk)}")

    # 提取每一个标题
    headers = []
    for key in sorted(metadata.keys()):
        if key.startswith("Header "):
            headers.append(str(metadata[key]).strip())

    # 规则分配
    if headers:
        title = headers[-1]
        parent_title = " ".join(headers[:-1])
    else:
        title = ""
        parent_title = ""

    # 返回
    return {
        "file_title":default_filename, 
        "title":title, 
        "parent_title":parent_title, 
        "content":content
    }


# 稀疏向量归一化:[计算公式固定的]
def normalize_sparse_vector(sparse_vec:Dict[int,float]) -> Dict[int,float]:
    if not sparse_vec:
        return sparse_vec
    values = np.array(list(sparse_vec.values()), dtype=np.float64)
    l2_norm = np.linalg.norm(values)#计算所有权限的L2范数

    if l2_norm < 1e-9:
        return { int(k):float(v) for k,v in sparse_vec.items() }

    # 默认
    return { int(k):float(v) for k,v in zip(sparse_vec.keys(), values/l2_norm) }

    


# 批次的向量化
def _proces_batch(batch:List):

    # 处理当前批次需要向量化的文本内容
    texts = []
    for doc in batch:
        title = doc.get("title", "")
        content = doc.get("content", "")
        if title and content:
            texts.append(f"{title}\n\n{content}")
        elif content:
            texts.append(content)
        elif title:
            texts.append(title)

    # 生成
    results = generate_hybrid_embeddings(texts)

    # 处理整合结果
    output = []
    for i,doc in enumerate(batch):
        # 注意：需要归一化，否则不能录入milvus
        output.append({
            "file_title":doc.get('file_title', ""), 
            "title":doc.get('title', ""), 
            "parent_title":doc.get('parent_title', ""), 
            "content":doc.get('content', ""),
            "dense_vector": results.get("dense")[i], #稠密的默认已经归一化
            "sparse_vector": normalize_sparse_vector(results.get("sparse")[i])#稀疏的需要自己执行归一化
        })

    # 返回
    return output



# 主方法：对切分后的chunks进行向量化
def process(chunks:List, default_filename:str):
    # 空的报错
    if not chunks or len(chunks)==0:
        raise Exception("chunks为空！")

    # 统一标准：定义数据格式
    # Document(metadata={},page_content="")
    # 转换成下面格式:
    # { "file_title":"", "title":"", "parent_title":"", "content":"" }
    parsed_chunks = [ _parse_chunk(c, default_filename) for c in chunks]
    
    # 批量对每个片段进行向量化
    output_data = []
    for i in range(0, len(parsed_chunks), embedding_bath_size):
        # 提取
        batch = parsed_chunks[i:i+embedding_bath_size]
        # 向量化
        batch_output = _proces_batch(batch)
        # 整合
        output_data.extend(batch_output)

    # 返回
    return output_data

###########################################################################

# 运行
if __name__=="__main__":
    from pathlib import Path
    # 项目根目录（本脚本位于项目根下）
    base_dir = Path(__file__).resolve().parent

    # 1、先切块
    md_path = str(base_dir / "output" / "sample" / "auto" / "sample.md")
    final_chunks = smart_split(md_path)
    print(f"切分完毕，最终有 {len(final_chunks)} 个块")
    # 迭代提取
    for i, chunk in enumerate(final_chunks):
        length = len(chunk.page_content)
        is_table = "<table" in chunk.page_content.lower()
        print(f"chunk {i+1}，{length} 个字符 | 表格：{'是' if is_table else '否'} | {chunk.metadata}")

    # 2、生成向量
    result = process(final_chunks, default_filename="sample.md")

    # 3、储存本地文件
    output_dir = str(base_dir / "output" / "sample" / "auto" / "chunks_vector.json")
    with open(output_dir, "w", encoding="utf-8") as file:
        json.dump(result, file, ensure_ascii=False, indent=4)

    print(f"向量生成，共{len(result)}个向量，已保存到：{output_dir}")