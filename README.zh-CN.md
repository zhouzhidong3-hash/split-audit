# Split Audit · 图像数据集交叉检查

[用中文或英文反馈问题](https://github.com/zhouzhidong3-hash/split-audit/issues/new?template=report.yml)。反馈内容会公开，请使用合成示例，去掉私人文件、路径和账号信息。

在训练前找出训练集和验证集之间的重复图像、相同图像的标注冲突、跨组视频来源，以及缩放或重压缩产生的疑似副本。全程离线，原图和标签只读。

[查看查重和修复前后的结果](examples/leakage.ipynb) · [在 Google Colab 运行](https://colab.research.google.com/github/zhouzhidong3-hash/split-audit/blob/main/examples/leakage.ipynb)

用六张合成图复查验证集，改一个数字就能重新引入泄漏。运行时请选择全新的 Python 3.12+ 环境。私人数据请留在本地。

![合成图示例：压缩副本的标签冲突](docs/synthetic-example.png)

## 安装为命令行工具

在新的 Python 3.12 或更高版本虚拟环境中运行。安装后可在任意目录调用命令。已解压源码时也可在项目根目录运行 python -m pip install .。下文的脚本示例在源码目录中执行。

    python -m pip install "https://github.com/zhouzhidong3-hash/split-audit/archive/refs/tags/v0.5.0.zip"
    split-audit --help
    split-audit-demo --help
    split-audit-demo demo.html

## 无需准备数据的离线演示

    python -m pip install -r requirements.txt
    python demo.py demo.html

打开本地 demo.html 即可查看六张合成图片的检测结果。Label issues 筛选标签问题，Exact 表示像素完全相同，Possible 表示需要判断的相似候选。展开卡片可查看所有相对路径和完整标签摘要。每张卡展示两份代表文件，冲突提示针对整个组。

## 同一段视频的帧是否进入了不同分组？

画面不同的两帧也可能来自同一段录像。请按原始录像编号准备 UTF-8 编码的 sources.csv。以下数据集有四张图，前五行是完整 CSV，最后一行在命令行单独运行。

    path,source
    train/a.png,video-01
    train/b.png,video-02
    val/c.png,video-01
    val/d.png,video-03

运行检查

    split-audit data --source-map sources.csv --near --report audit.json --review review.html

这里 video-01 同时出现在训练集和验证集，即使没有相似图也会返回 1。重建数据集时把同一段录像的帧放到同一组，更新路径后换新报告名复查。也可按采集批次或受试者编号隔离。程序不会猜测来源或移动文件。

* 表头固定为 path,source。每张扫描到的图片恰好一行，使用相对数据集根目录的路径和正斜杠，区分大小写。images-first 示例为 images/train/a.png，split-first 示例为 train/images/a.png。
* 编号去掉首尾空白后区分大小写，同一来源请统一编号。缺行、重复路径、未知路径或空编号会停止生成报告并返回 2。
* JSON 的 `sources.total` 是不同来源的数量，`sources.shared` 列出每个跨组来源对应的路径。JSON 和 HTML 省略原始来源编号，但路径仍可能包含个人信息，报告和 CSV 请保留在本地。
* 本地合成实验中，两段视频各取四帧，交替分组后精确重复和近似候选均为零，仍检出两个跨组来源。按整段视频分组后跨组来源归零。结果取决于来源记录是否准确。

## 图片和标签分开存放时

把命令指向数据集根目录，按实际结构指定参数。程序保留分组内的嵌套子目录。

| --layout | 图片 | 标签 |
| --- | --- | --- |
| images-first | images/train/day/a.jpg | labels/train/day/a.txt |
| split-first | val/images/day/a.jpg | val/labels/day/a.txt |
| adjacent（默认） | train/day/a.jpg | train/day/a.txt |

    python split_audit.py coco8 --layout images-first --yolo-boxes --near --report boxes.json
    python split_audit.py data --layout split-first --yolo-boxes --report audit.json --review private.html

先核对 counts 和 label_stats。若全部标签都显示 absent，请检查目录结构。分离模式不会回退读取图片旁的同名文件。不同扩展名的图片指向同一个标签时会报告歧义。

可选 --yolo-boxes 按 [YOLO 检测格式](https://docs.ultralytics.com/datasets/detect/) 读取非负整数类别和归一化中心坐标、宽、高。宽高必须大于零。比较时忽略行序、空白及等值小数的格式差异，保留重复框。缺文件和空文件分别统计，两者都可能是负样本。重复图的标注可用性不同需要人工核对。

格式错误会记录相对路径与行号，退出码为 2，仍保留图像查重结果。关闭此参数时按文本顺序比较。不解析 data.yaml，不校验类别表、框边界、分割、姿态、孤立标签或类别名称映射。

## 审阅自己的数据

    python split_audit.py data --near --report report.json --review private.html

两个输出都要使用数据集以外的新文件名。可选 HTML 报告内嵌缩略图与相对路径，请勿公开。报告无需联网，不含脚本和标签原文。缩略图在浅色背景上显示透明部分，像素校验失败的图片不展示。改动数据后请重新扫描。

默认优先显示标签冲突和缺少标签的组，最多 50 组。筛选仅针对已展示部分。可用 --review-limit 100 调整，不影响 JSON 全量结果。退出码 1 表示存在需检查的结果，退出码 2 表示扫描或输出出现问题。

将不同分组放在 data/train、data/val 等子目录下。支持嵌套文件夹和同名 UTF-8 文本标签。请勿把类别文件夹直接当作分组。需要 Python 3.12 或更新版本。

    python -m pip install Pillow
    python split_audit.py data --near --report review.json
    python -m unittest -v
    python benchmark.py 100

报告放在数据集外，每次换新文件名。先看 errors 和 counts，确认每组都已读取。duplicates 保存像素完全一致的分组。near_candidates 的 left 和 right 是需要人工核对的两组文件。label_conflict 表示标签文本不同，partial_labels 表示部分缺标签。报告包含相对路径和摘要，公开前请检查。

默认仅精确检查。--near 增加候选，不因疑似相似而改变退出码。--fail-on-near 会将相似候选也作为失败。0 表示未触发所选规则，1 表示触发，2 表示输入异常、读图失败或有效分组不足两个。

近重复检测比较横纵两个方向各 240 位的梯度特征和 16×16 的 RGBA 缩略图。索引把全部 480 位分成 15 组，每组 32 位。相差不超过 14 位时至少一组完全一致，因此满足位差要求的组合都会进入后续核对。长宽比相差不能超过 3%，每个通道的平均绝对误差不能超过 8（按 0 到 255 计算）。所有通道标准差都小于 4 时跳过近重复检测，数量见 low_detail_unique_skipped，仍保留精确检查。裁剪、镜像或显著改色可能漏报，构图相近可能误报。大量相似图片可能产生很大的报告。不要直接根据候选列表删除文件。合成基准仅测试规则图形的缩小和 JPEG 压缩，不能代表真实准确率。
