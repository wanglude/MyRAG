# -*- coding: utf-8 -*-
"""
NLTK 离线数据包一键配置脚本
------------------------------------------------------------
用途：解决 unstructured / langchain UnstructuredMarkdownLoader 在初始化时
      去 https://utic-public-cf.s3.amazonaws.com/.../nltk_data_x.x.tar.gz
      下载整包而被返回 HTTP Error 403: Forbidden 的问题。

原理：unstructured 的逻辑是"本地找不到 NLTK 数据才会去联网下整包"。
      本脚本从国内镜像逐个下载 unstructured 解析英文真正用到的几个包
      (punkt / punkt_tab / averaged_perceptron_tagger / *_eng)，
      解压到统一的 NLTK_DATA 目录，之后程序即可离线加载，不再触发 403。

适用：Windows / macOS / Linux，conda 环境 ai-langchain (Python 3.12) 均可。
仅依赖标准库，无需 pip 安装任何东西。

用法：
    # 1) 默认下载到 用户主目录下的 nltk_data（推荐，路径短、全局可用）
    python nltk离线配置脚本.py

    # 2) 指定目录（比如放到项目里）
    python nltk离线配置脚本.py --dir "D:\nltk_data"

    # 3) 顺便写入用户环境变量 NLTK_DATA（Windows 用 setx，仅影响后续新终端）
    python nltk离线配置脚本.py --set-env

跑完后，在你的业务代码【最顶部、import langchain 之前】加上脚本末尾打印的那几行。
------------------------------------------------------------
"""

import argparse
import os
import ssl
import sys
import zipfile
import urllib.request
import urllib.error

# 需要下载的数据包：(子目录, 包名)
# unstructured 解析文本主要依赖 tokenizers 与 taggers 这两类。
# punkt_tab / *_eng 是 NLTK 3.8+ 的新版拆分包，一并装上以防 LookupError。
PACKAGES = [
    ('tokenizers', 'punkt'),
    ('tokenizers', 'punkt_tab'),
    ('taggers',    'averaged_perceptron_tagger'),
    ('taggers',    'averaged_perceptron_tagger_eng'),
    # 如需处理词形还原/词网，可手动放开下面两行：
    # ('corpora',  'wordnet'),
    # ('corpora',  'omw-1.4'),
]

# 镜像源（按顺序尝试，任一成功即停）
MIRRORS = [
    'https://mirrors.tuna.tsinghua.edu.cn/nltk/nltk_data/packages',
    'https://raw.githubusercontent.com/nltk/nltk_data/gh-pages/packages',
    'https://gh-proxy.com/https://raw.githubusercontent.com/nltk/nltk_data/gh-pages/packages',
]

UA = ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
      '(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36')

# 部分环境证书链不全，准备一个不校验的上下文做兜底
_CTX_NOVERIFY = ssl._create_unverified_context()


def download(url, dest, timeout=30):
    """带 UA、超时、证书兜底的下载。成功返回 True。"""
    req = urllib.request.Request(url, headers={'User-Agent': UA, 'Accept': '*/*'})
    for ctx in (None, _CTX_NOVERIFY):
        try:
            with urllib.request.urlopen(req, timeout=timeout, context=ctx) as resp:
                data = resp.read()
            if len(data) < 50:
                raise urllib.error.HTTPError(url, 599, 'empty/too-small', None, None)
            with open(dest, 'wb') as f:
                f.write(data)
            return True
        except Exception:
            continue
    return False


def ensure_package(subdir, name, data_root):
    """确保某个 NLTK 包已存在于 data_root，返回 (状态, 说明)。"""
    target_dir = os.path.join(data_root, subdir, name)
    if os.path.isdir(target_dir) and any(os.scandir(target_dir)):
        return 'skip', '已存在: {0}/{1}'.format(subdir, name)

    os.makedirs(os.path.join(data_root, subdir), exist_ok=True)
    tmp_zip = os.path.join(data_root, subdir, '{0}.zip'.format(name))

    for base in MIRRORS:
        url = '{0}/{1}/{2}.zip'.format(base, subdir, name)
        print('  [下载] 尝试 {0}'.format(url))
        if download(url, tmp_zip):
            try:
                with zipfile.ZipFile(tmp_zip) as zf:
                    zf.extractall(os.path.join(data_root, subdir))
                if not (os.path.isdir(target_dir) and any(os.scandir(target_dir))):
                    print('     [警告] 解压结构异常，请手动核对 {0}/{1}'.format(subdir, name))
                os.remove(tmp_zip)
                return 'ok', '下载成功: {0}/{1}'.format(subdir, name)
            except zipfile.BadZipFile:
                print('     [失败] 不是有效的 zip，换下一个镜像')
                continue
    return 'fail', '所有镜像均失败: {0}/{1}'.format(subdir, name)


def verify_with_nltk(data_root):
    """用 nltk 自己的查找机制验证是否真的能被找到。"""
    try:
        import nltk
    except ImportError:
        print('  [提示] 当前环境未安装 nltk，跳过校验（unstructured 会自带它）。')
        return
    if data_root not in nltk.data.path:
        nltk.data.path.insert(0, data_root)
    checks = [
        'tokenizers/punkt', 'tokenizers/punkt_tab',
        'taggers/averaged_perceptron_tagger',
        'taggers/averaged_perceptron_tagger_eng',
    ]
    for c in checks:
        try:
            nltk.data.find(c)
            print('  [OK] 可加载: {0}'.format(c))
        except LookupError:
            print('  [缺失] 仍找不到: {0}'.format(c))


def set_user_env_win(path):
    """Windows 下用 setx 写入用户级环境变量 NLTK_DATA。"""
    import subprocess
    subprocess.run(['setx', 'NLTK_DATA', path], check=False)
    print('  [提示] 已写入用户环境变量 NLTK_DATA={0}（需重开终端生效）'.format(path))


def main():
    ap = argparse.ArgumentParser(description='NLTK 离线数据包配置')
    default_dir = os.path.join(os.path.expanduser('~'), 'nltk_data')
    ap.add_argument('--dir', default=default_dir,
                    help='NLTK 数据存放目录，默认 {0}'.format(default_dir))
    ap.add_argument('--set-env', action='store_true',
                    help='写入用户环境变量 NLTK_DATA（仅 Windows 支持 setx）')
    args = ap.parse_args()

    data_root = os.path.abspath(os.path.expanduser(args.dir))
    os.makedirs(data_root, exist_ok=True)
    print('=' * 60)
    print('NLTK_DATA 目标目录: {0}'.format(data_root))
    print('=' * 60)

    ok = fail = skip = 0
    for subdir, name in PACKAGES:
        print('')
        print('[{0}/{1}]'.format(subdir, name))
        status, msg = ensure_package(subdir, name, data_root)
        print('  -> {0}'.format(msg))
        if status == 'ok':
            ok += 1
        elif status == 'skip':
            skip += 1
        else:
            fail += 1

    print('')
    print('=' * 60)
    print('完成：新下载 {0} 个，已存在 {1} 个，失败 {2} 个'.format(ok, skip, fail))

    if fail == 0:
        print('')
        print('开始用 nltk 校验本地数据是否可被加载：')
        verify_with_nltk(data_root)

    if args.set_env and sys.platform.startswith('win'):
        set_user_env_win(data_root)

    print('')
    print('=' * 60)
    print('把下面几行加到业务代码【最顶部、import langchain 之前】：')
    print('-' * 60)
    print('import os')
    print('os.environ["NLTK_DATA"] = r"{0}"'.format(data_root))
    print('import nltk')
    print('nltk.data.path.insert(0, os.environ["NLTK_DATA"])')
    print('os.environ["UNSTRUCTURED_DISABLE_VERSION_CHECK"] = "true"')
    print('os.environ["UNSTRUCTURED_TELEMETRY"] = "false"')
    print('-' * 60)
    if fail > 0:
        print('[警告] 有包下载失败：请确认可访问任一镜像，或把上面失败项手动下载 zip')
        print('       解压到对应子目录（如 <NLTK_DATA>\tokenizers\punkt\）后重跑本脚本。')

    return 0 if fail == 0 else 1


if __name__ == '__main__':
    raise SystemExit(main())
