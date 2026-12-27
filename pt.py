#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# @CreateTime : 2026/12/27 13:35
# @Author     : wephiles@20866
# @IDE        : PyCharm
# @ProjectName: demo
# @FileName   : demo/pt.py
# @Description: This is description of this script.
# @Interpreter: python 3.0+
# @Motto      : You must take your place in the circle of life!
# @AuthorSite : https://github.com/wephiles or https://gitee.com/wephiles

"""
pt.py —— 目录结构打印工具（单文件脚本，无第三方依赖）

功能概览：
    1. 以树形符号打印目录结构，默认只显示文件夹，加 --files 显示文件；
    2. 默认打印 3 层深度，--depth N 可改（--depth 0 表示不限深度，全部打印）；
    3. 默认排除两类东西：
           - 以 . 开头的隐藏项（如 .venv、.idea、.env、.git）；
           - 常见垃圾目录 __pycache__、node_modules；
       --exclude 追加按名字排除的项；--exclude-pattern 追加按通配符排除的项；
       --show-hidden 强制显示被排除的项：
           - 不带值：被排除的全部显示出来；
           - 带 1 个或多个名字：只把这些名字对应的项显示出来；
    4. 缩进可选 2 或 4（--indent），默认 4；
    5. 其他增强：
           - 文件夹排在文件前面，同类按名称排序（不区分大小写）；
           - 打印结束后输出统计（文件夹数 / 文件数 / 因深度省略的数量）；
           - --output 把结果保存为 UTF-8 文本文件；
           - --size 显示文件大小（需配合 --files）；
           - 空文件夹后面标注 (空)；
           - 软链接后面标注 (链接)，且不会跟进去递归（防止死循环）。

使用示例：
    python pt.py                            # 当前目录，3 层，只有文件夹
    python pt.py D:/code/demo --files       # 指定目录并包含文件
    python pt.py --depth 0 --files --size   # 不限深度 + 文件 + 大小
    python pt.py -e build -p "*.log"        # 额外排除 build 目录和所有 .log 文件
    python pt.py --show-hidden              # 被排除的全部显示出来
    python pt.py --show-hidden .git .venv   # 只强制显示 .git 和 .venv
    python pt.py -o tree.txt --indent 2     # 结果保存到文件，缩进用 2
"""

import argparse
import fnmatch
import os
import sys

# ---------------------------------------------------------------------------
# 默认排除规则
# ---------------------------------------------------------------------------
# 除了 . 开头的隐藏项之外，默认还额外排除这两个常见垃圾目录。
# 它们通常体积巨大、没有查看价值，放进这个集合可以按名字精确匹配排除。
DEFAULT_EXTRA_EXCLUDES = {"__pycache__", "node_modules"}


# ---------------------------------------------------------------------------
# 参数解析
# ---------------------------------------------------------------------------
def non_negative_int(value_str):
    """argparse 专用的类型转换函数：把字符串转成“非负整数”。

    用于 --depth 参数，因为深度只接受 0（不限）和正整数，
    传负数时给出清晰的报错信息，而不是让程序崩溃。
    """
    try:
        number = int(value_str)
    except ValueError:
        # 转不成整数（比如传了 "abc"），报错并提示正确写法
        raise argparse.ArgumentTypeError(f"深度必须是整数，你输入的是：{value_str!r}")
    if number < 0:
        # 深度不允许负数
        raise argparse.ArgumentTypeError("深度不能是负数，0 表示不限深度")
    return number


def parse_args():
    """定义并解析所有命令行参数，返回一个 argparse.Namespace 对象。

    各参数说明都写在 help 里，运行 python pt.py -h 可以看到完整帮助。
    """
    parser = argparse.ArgumentParser(
        prog="pt",
        description="以树形符号打印目录结构（默认只显示文件夹、3 层深度、排除隐藏项）",
        epilog=(
            "使用示例：\n"
            "  pt                            # 当前目录，3 层，只有文件夹\n"
            "  pt /path/to/project --files   # 指定目录并包含文件\n"
            "  pt --depth 0 --files --size   # 不限深度 + 文件 + 大小\n"
            "  pt -e build -p \"*.log\"      # 额外排除 build 和所有 .log\n"
            "  pt --show-hidden              # 被排除的全部显示出来\n"
            "  pt --show-hidden .git .venv   # 只强制显示这两个\n"
            "  pt -o tree.txt --indent 2     # 保存结果，缩进用 2\n"
        ),
        # 让 epilog 里的换行原样保留，不被 argparse 自动重新排版
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )

    # 位置参数：要打印的目录。不传就是当前目录（nargs='?' + 默认 '.'）
    parser.add_argument(
        "path", nargs="?", default=".",
        help="要打印的目录路径，默认为当前目录",
    )

    # -f / --files：是否显示文件。默认只显示文件夹
    parser.add_argument(
        "-f", "--files", action="store_true",
        help="同时显示文件（默认只显示文件夹）",
    )

    # -d / --depth：打印深度。0 表示不限深度
    parser.add_argument(
        "-d", "--depth", type=non_negative_int, default=3, metavar="N",
        help="打印深度，0 表示不限深度（默认 3）",
    )

    # -e / --exclude：按名字追加排除项，可以重复使用（-e a -e b）
    parser.add_argument(
        "-e", "--exclude", action="append", default=[], metavar="名称",
        help="额外排除的文件/文件夹名字，可重复使用",
    )

    # -p / --exclude-pattern：按通配符追加排除项，同样可重复使用
    parser.add_argument(
        "-p", "--exclude-pattern", action="append", default=[], metavar="通配符",
        help="额外排除的通配符模式（如 \"*.log\"），可重复使用",
    )

    # -i / --indent：每级缩进宽度，只允许 2 或 4
    parser.add_argument(
        "-i", "--indent", type=int, choices=(2, 4), default=4,
        help="每级缩进宽度（默认 4）",
    )

    # --show-hidden：强制显示被排除的项。
    #   nargs='*' 表示这个开关后面可以跟 0 个或多个名字：
    #   - 只写 --show-hidden        → 空列表，全部被排除项都显示
    #   - --show-hidden .git .venv  → 只显示指定名字的项
    #   - 完全不写这个参数          → default=None，维持默认排除行为
    parser.add_argument(
        "--show-hidden", nargs="*", default=None, metavar="名称",
        help="强制显示被排除的项：不带值=全部显示；带名字=只显示指定项",
    )

    # --size：在文件名后面标注大小，需要配合 --files 使用
    parser.add_argument(
        "--size", action="store_true",
        help="显示文件大小（需配合 --files）",
    )

    # -o / --output：把结果额外保存成文本文件
    parser.add_argument(
        "-o", "--output", metavar="文件",
        help="把结果额外保存为 UTF-8 编码的文本文件",
    )

    return parser.parse_args()


# ---------------------------------------------------------------------------
# 排除规则的构建
# ---------------------------------------------------------------------------
def build_exclusion(args):
    """根据命令行参数，组装出一个“判断名字是否要排除”的函数并返回。

    返回的函数 excluded(name) 满足：
        - name 在 --show-hidden 指定列表里，或开启“全部显示”  → 不排除（强制显示）；
        - name 以 . 开头（隐藏项）                            → 排除；
        - name 在默认垃圾目录 + --exclude 的名字集合里        → 排除；
        - name 匹配 --exclude-pattern 的任意一个通配符        → 排除；
        - 其余情况                                            → 不排除。

    强制显示的优先级最高：哪怕一个名字同时被 --exclude 排除，
    只要它出现在 --show-hidden 里，也会被显示出来。
    """
    show_hidden = args.show_hidden

    # 区分三种状态：
    #   None  → 参数没写，维持默认排除行为
    #   []    → 参数写了但没带值，全部被排除项都显示
    #   [名字…] → 只强制显示这些名字
    if show_hidden is None:
        force_names = set()
        show_all = False
    elif show_hidden == []:
        force_names = set()
        show_all = True
    else:
        force_names = set(show_hidden)
        show_all = False

    # 名字精确排除集合 = 默认垃圾目录 + 用户通过 -e 追加的名字
    name_excludes = DEFAULT_EXTRA_EXCLUDES | set(args.exclude)
    # 通配符排除列表 = 用户通过 -p 追加的模式
    patterns = args.exclude_pattern

    def excluded(name):
        """判断一个文件/文件夹名字是否应该被排除。"""
        # 优先级最高：强制显示（全部显示，或在指定名单里）
        if show_all or name in force_names:
            return False
        # 隐藏项：以点开头的文件和文件夹
        if name.startswith("."):
            return True
        # 名字精确匹配（__pycache__、node_modules、-e 追加的名字）
        if name in name_excludes:
            return True
        # 通配符匹配（用 fnmatchcase 保证在所有系统上大小写行为一致）
        for pattern in patterns:
            if fnmatch.fnmatchcase(name, pattern):
                return True
        return False

    return excluded


# ---------------------------------------------------------------------------
# 工具函数
# ---------------------------------------------------------------------------
def human_size(num_bytes):
    """把字节数转成人类易读的字符串，比如 2350 → "2.3 KB"。

    从 B 开始逐级除以 1024，直到数值小于 1024 或到达最大单位 TB。
    B 不带小数，其余单位保留 1 位小数，保证观感整齐。
    """
    size = float(num_bytes)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if size < 1024 or unit == "TB":
            if unit == "B":
                return f"{int(size)} B"
            return f"{size:.1f} {unit}"
        size /= 1024
    return f"{size:.1f} TB"  # 理论上走不到这里，兜底防报错


# ---------------------------------------------------------------------------
# 树形结构的生成
# ---------------------------------------------------------------------------
def build_tree_lines(root, args):
    """递归遍历目录，生成树形文本的所有行。

    参数：
        root : 要打印的根目录路径
        args : 命令行参数对象

    返回：
        lines : 字符串列表，第一行是根目录，后面依次是树形内容；
        stats : 统计字典（dirs / files / truncated / errors）。

    设计说明：
        - 深度语义：根目录里的内容算第 1 层，args.depth = 3 表示
          最多打印到第 3 层；args.depth = 0 表示不限；
        - 软链接只显示不递归：链接到目录的话，跟进去可能绕回
          上级目录造成死循环，所以一律标上 (链接) 后停止；
        - 排序规则：文件夹在前、文件在后，同类型按名称排序
          （不区分大小写，让 a.txt 和 B.txt 的顺序符合直觉）。
    """
    excluded = build_exclusion(args)
    lines = []
    # stats 记录统计信息：dirs=已显示的文件夹数，files=已显示的文件数，
    # truncated=因深度限制没有展开的文件夹数，errors=读取失败的文件夹数
    stats = {"dirs": 0, "files": 0, "truncated": 0, "errors": 0}

    # 根据 --indent 选择树形符号的宽度：
    #   缩进 4 → 标准宽度（如 "├── "），也就是 Linux tree 命令的样式；
    #   缩进 2 → 紧凑宽度（如 "├─ "），层级深、名字长时一行不容易超长。
    if args.indent == 4:
        TEE, LAST, PIPE, GAP = "├── ", "└── ", "│   ", "    "
    else:
        TEE, LAST, PIPE, GAP = "├─ ", "└─ ", "│  ", "   "

    def list_visible(dir_path):
        """读取一个目录下的所有“可见”条目并排好序。

        返回 [(名字, 完整路径, 是否文件夹, 是否软链接), ...]；
        目录读不了（权限不足等）时返回 None，由调用方处理。
        """
        try:
            names = os.listdir(dir_path)
        except OSError:
            # 权限不足、目录被删除等情况：返回 None 表示读取失败
            return None

        visible = []
        for name in names:
            # 先按排除规则过滤：被排除的直接跳过，根本不进列表
            if excluded(name):
                continue
            full = os.path.join(dir_path, name)
            is_link = os.path.islink(full)
            # isdir 对软链接会追踪目标，所以“链接到目录”时 is_dir=True，
            # 但后面通过 is_link 判断，绝不跟进去递归
            is_dir = os.path.isdir(full)
            visible.append((name, full, is_dir, is_link))

        # 排序：文件夹在前（not is_dir：False 排前面），名称不区分大小写
        visible.sort(key=lambda item: (not item[2], item[0].lower()))
        return visible

    def walk(dir_path, prefix, level):
        """递归打印一层目录。

        参数：
            dir_path : 当前要展开的目录
            prefix   : 本层所有条目前面要带的缩进前缀（父层传下来的）
            level    : 当前条目所处的深度（根目录的直接内容 = 1）

        “是否继续往下钻”的判断标准：depth == 0（不限深度），
        或者 level + 1 <= depth（下一层还在允许的深度范围内）。
        """
        entries = list_visible(dir_path)
        if entries is None:
            # 读取失败：作为本层的一个提示行输出，不中断整个程序
            lines.append(prefix + "（无法读取：权限不足或目录不存在）")
            stats["errors"] += 1
            return

        # 先算出“哪些条目会被真正打印”：文件夹一定打印；文件只在
        # 开启 --files 时打印。这样“是否最后一项”的判断只看被打印
        # 的条目，避免出现最后一个显示的目录用了 ├── 而不是 └── 的
        # 错位问题（比如目录里最后一个条目是被隐藏的文件时）。
        printed_flags = [(entry[2] or args.files) for entry in entries]
        # 找到真正会被打印的最后一个条目的下标
        last_printed_index = max(
            (i for i, will_print in enumerate(printed_flags) if will_print),
            default=-1,
        )

        for index, (name, full, is_dir, is_link) in enumerate(entries):
            # 是否为“会被打印的”条目中的最后一项：决定用 └── 还是 ├──
            is_last = (index == last_printed_index)
            connector = LAST if is_last else TEE
            # 子层前缀：最后一项后面接空格（竖线不需要再延伸），
            # 非最后一项后面要接竖线，保证纵向连线连续
            child_prefix = prefix + (GAP if is_last else PIPE)

            suffix = ""  # 名字后面可能追加的标注，比如 (空)、(链接)、(大小)

            if is_dir:
                stats["dirs"] += 1

                if is_link:
                    # 链接到目录：标注后不递归，防止死循环
                    suffix = " (链接)"
                else:
                    # 判断这一层的下一层能不能被打印
                    can_show_children = (args.depth == 0 or level + 1 <= args.depth)
                    if can_show_children:
                        # 提前看一眼子目录里有没有可见内容：
                        # 一个都没有 → 在文件夹名后面标 (空)
                        children = list_visible(full)
                        if children is not None and len(children) == 0:
                            suffix = " (空)"
                    else:
                        # 深度到顶，不再展开，记入“因深度省略”的数量
                        stats["truncated"] += 1

                lines.append(prefix + connector + name + suffix)

                # 需要继续下钻的条件：是真实目录（非链接）且深度允许
                if not is_link and (args.depth == 0 or level + 1 <= args.depth):
                    walk(full, child_prefix, level + 1)
            else:
                # 是文件：只有开启 --files 才打印和计数
                if args.files:
                    stats["files"] += 1
                    if is_link:
                        suffix = " (链接)"
                    elif args.size:
                        # 读取文件大小；偶尔读不到（竞态删除等）就跳过标注
                        try:
                            suffix = f" ({human_size(os.path.getsize(full))})"
                        except OSError:
                            suffix = ""
                    lines.append(prefix + connector + name + suffix)
                # 不显示文件时：直接跳过，什么都不打印、也不计数

    # 第一行：根目录本身。直接显示用户传入的路径字符串
    lines.append(root)
    # 从第 1 层开始递归
    walk(root, "", 1)
    return lines, stats


def build_summary(stats):
    """根据统计字典生成最后一行的汇总文字。"""
    parts = [f"共 {stats['dirs']} 个文件夹、{stats['files']} 个文件"]
    if stats["truncated"]:
        parts.append(f"因深度限制省略了 {stats['truncated']} 个文件夹的内容")
    if stats["errors"]:
        parts.append(f"有 {stats['errors']} 个文件夹无法读取")
    return "；".join(parts)


# ---------------------------------------------------------------------------
# 主入口
# ---------------------------------------------------------------------------
def main():
    args = parse_args()
    root = args.path

    # 基本校验：路径必须存在且是目录（打印单个文件不在本脚本的能力范围内）
    if not os.path.exists(root):
        print(f"错误：路径不存在：{root}", file=sys.stderr)
        sys.exit(1)
    if not os.path.isdir(root):
        print(f"错误：{root} 不是目录，本脚本只能打印目录结构", file=sys.stderr)
        sys.exit(1)

    # 生成树形文本
    lines, stats = build_tree_lines(root, args)
    lines.append("")  # 统计行之前留一个空行，视觉上隔开
    lines.append(build_summary(stats))
    text = "\n".join(lines)

    # 输出到控制台
    print(text)

    # 如果指定了 --output：把同样的内容写成 UTF-8 文本文件
    if args.output:
        try:
            with open(args.output, "w", encoding="utf-8") as f:
                f.write(text + "\n")
            # 保存成功提示走 stderr，避免它混进管道里的树形正文
            print(f"\n结果已保存到：{args.output}", file=sys.stderr)
        except OSError as error:
            print(f"\n保存文件失败：{error}", file=sys.stderr)
            sys.exit(1)


# 直接运行本脚本时才执行 main；被 import 时不执行
if __name__ == "__main__":
    main()
    # 注：部分内容可能由AI生成

# --END--
