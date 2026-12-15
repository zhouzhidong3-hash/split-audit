# Split Audit · 图像数据集交叉检查

在训练前找出训练集和验证集之间的重复图像、相同图像的标注冲突，以及缩放或重压缩产生的疑似副本。全程离线，原图和标签只读。

将不同分组放在 data/train、data/val 等子目录下。支持嵌套文件夹和同名 UTF-8 文本标签。请勿把类别文件夹直接当作分组。需要 Python 3.12 或更新版本。

    python -m pip install Pillow
    python split_audit.py data --near --report review.json
    python -m unittest -v
    python benchmark.py 100

报告放在数据集外，每次换新文件名。先看 errors 和 counts，确认每组都已读取。duplicates 保存像素完全一致的分组。near_candidates 的 left 和 right 是需要人工核对的两组文件。label_conflict 表示标签文本不同，partial_labels 表示部分缺标签。报告包含相对路径和摘要，公开前请检查。

默认仅精确检查。--near 增加候选，不因疑似相似而改变退出码。--fail-on-near 会将相似候选也作为失败。0 表示未触发所选规则，1 表示触发，2 表示输入异常、读图失败或有效分组不足两个。

近重复检测跳过低细节图，数量见 low_detail_unique_skipped，仍保留精确检查。裁剪、镜像或显著改色可能漏报，构图相近可能误报。大量相似图片可能产生很大的报告。不要直接根据候选列表删除文件。合成基准仅测试规则图形的缩小和 JPEG 压缩，不能代表真实准确率。
