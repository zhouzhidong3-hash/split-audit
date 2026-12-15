# Split Audit · 图像数据集交叉检查

[用中文或英文反馈问题](https://github.com/zhouzhidong3-hash/split-audit/issues/new?template=report.yml)。反馈内容会公开，请使用合成示例，去掉私人文件、路径和账号信息。

在训练前找出训练集和验证集之间的重复图像、相同图像的标注冲突，以及缩放或重压缩产生的疑似副本。全程离线，原图和标签只读。

![合成图示例：压缩副本的标签冲突](docs/synthetic-example.png)

## 无需准备数据的离线演示

    python -m pip install -r requirements.txt
    python demo.py demo.html

打开本地 demo.html 即可查看六张合成图片的检测结果。Label issues 筛选标签问题，Exact 表示像素完全相同，Possible 表示需要判断的相似候选。展开卡片可查看所有相对路径和完整标签摘要。每张卡展示两份代表文件，冲突提示针对整个组。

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

近重复检测跳过低细节图，数量见 low_detail_unique_skipped，仍保留精确检查。裁剪、镜像或显著改色可能漏报，构图相近可能误报。大量相似图片可能产生很大的报告。不要直接根据候选列表删除文件。合成基准仅测试规则图形的缩小和 JPEG 压缩，不能代表真实准确率。
