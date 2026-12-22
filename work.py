"""
markdown文件的切分
"""

# 导入模块
import re 
from langchain_core.documents import Document
from langchain_text_splitters import MarkdownHeaderTextSplitter,RecursiveCharacterTextSplitter

# 全局配置
MAX_LEN = 2000      #块最大长度
MIN_LEN = 500       #块最小长度
OVERLAP = 200       #文本切分重叠
TABLE_RE = re.compile(r'<table.*?</table>',re.IGNORECASE | re.DOTALL)


# 按标题结构切分
def split_by_headers(path):
    # 提取层级Metadata
    splitter = MarkdownHeaderTextSplitter(headers_to_split_on=[
        ("#", "Header 1"),
        ("##", "Header 2"),
        ("###", "Header 3")
    ])
    with open(path,"r", encoding="utf-8") as f:
        return splitter.split_text(f.read())


# 原子化
def atomize(content, text_splitter) ->list:
    # 将内容拆为原子序列:[文本块,表格,文本块,表格]
    # 文本：用REcursiveCharacterTextSplitter 切碎
    # 表格：保持完整性
    elements = []
    last = 0
    for m in TABLE_RE.finditer(content):
        # 表格前的文本,切碎
        if m.start() > last:
            text = content[last:m.start()]
            if text.strip():
                elements.extend(text_splitter.split_text(text))

        # 表格本身保持完整
        elements.append(m.group(0))
        last = m.end()

        # 最后一个表格后的文本切碎
        if last < len(content) and content[last:].strip():
            elements.extend(text_splitter.split_text(content[last:]))
        return elements


# 贪心打包
# 顺序装箱,装得下就装,装不下就封箱换新箱,表格太大就单独一箱
def pack(elements, metadata):
    # 将原子元素贪心装箱
    # 正常累计到<= MAX_LEN
    # 巨型表格单独成块
    # 短文本+表格强制合并
    chunks, buf =[], ""

    for elem in elements:
        is_table = elem.strip().lower().startswith("<table")

        # 巨型表格特例：自身超限
        if is_table and len(elem) > MAX_LEN:
            if buf and len(elem) < MIN_LEN:
                chunks.append(Document(page_content=buf + "\n\n" + elem, metadata=metadata))
            else:
                if buf:
                    chunks.append(Document(page_content=buf,metadata=metadata))
                chunks.append(Document(page_content=elem,metadata=metadata))
            buf = ""
            continue

        # 常规装箱
        sep = "\n\n" if buf else ""
        candidate = buf + sep + elem

        if len(candidate) <= MAX_LEN:
            buf = candidate         #没超限，继续累计
        elif buf and len(buf) < MIN_LEN and is_table:
            buf = candidate         #短文本是表格前缀，强制合并
        else:
            if buf:
                chunks.append(Document(page_content=buf,metadata=metadata))
            buf = elem

    if buf:
        chunks.append(Document(page_content=buf,metadata=metadata))
    return chunks



# 碎片合并
def same_section(a, b):
    # 判断两个块是否可合并（同一个Metadat或者同Header 1）
    ma, mb = a.metadata or {}, b.metadata or {}
    if ma == mb:
        return True
    h1a, h1b = ma.get("Header 1", ""), mb.get("Header 1", "")
    if h1a and h1a == h1b:
        return True
    return not ma or not mb


def merge_ok(text):
    # 合并后是否合法，不超长，或者含表格豁免
    return len(text) <= MAX_LEN or "<table" in text.lower()


def pick_meta(a,b):
    # 合并后取更具体的Metadata（key更多的）
    if not a: return b
    if not b: return a
    return a if len(a) >= len(b) else b


def merge_small(chunks):
    # 多轮迭代：将<MIN_LEN 的小块与相邻同章节块合并
    for _ in range(10):
        result, changed = [], False
        i = 0
        while i < len(chunks):
            c = chunks[i]

            # 已经够大，直接保留
            if len(c.page_content) >= MIN_LEN:
                result.append(c)
                i += 1
                continue

            # 尝试向后合并

            if i + 1 < len(chunks) and same_section(c,chunks[i + 1]):
                txt = c.page_content + "\n\n" +chunks[i + 1].page_content
                if merge_ok(txt):
                    meta = pick_meta(c.metadata, chunks[i + 1].metadata)
                    result.append(Document(page_content=txt,metadata=meta))
                    i += 2
                    changed = True
                    continue


            # 尝试向前合并
            if result and same_section(result[-1], c):
                txt = result[-1].page_content + "\n\n" + c.page_content
                if merge_ok(txt):
                    meta = pick_meta(result[-1].metadata,c.metadata)
                    result[-1] = Document(page_content=txt,metadata=meta)
                    i += 1
                    changed = True
                    continue

            # 无法合并，保留
            result.append(c)
            i += 1


        chunks = result
        if not changed:
            break



    return chunks


def smart_split(path):
    # 完整的四层切分管线
    # 第一层
    docs = split_by_headers(path)
    # 第二、三层
    text_splitter = RecursiveCharacterTextSplitter(chunk_size=MAX_LEN,chunk_overlap=OVERLAP)
    chunks = []
    for doc in docs:
        elements = atomize(doc.page_content,text_splitter)
        chunks.extend(pack(elements,doc.metadata))

    # 第四层
    return merge_small(chunks)





# 验证
if __name__=="__mian__":
    final_chunks = smart_split(r".\output\万用表RS-12的使用\auto\万用表RS-12的使用_new.md")

    print(f"✅切分完成！共{len(final_chunks)} 个 Chunk\n")

    for i, c in enumerate(final_chunks):
        n = len(c.page_content)
        has_tbl = "<table" in c.page_content.lower()
        status = "✅" if MIN_LEN <= n <= MAX_LEN else ("⚠" if has_tbl and n > MAX_LEN else "❌")
        print (f"Chunk {i+1:3d} | {status} | {n:5d}字符 | 表格:{'是' if has_tbl
                else '否'} | {c.metadata}")


    
                        