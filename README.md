# Handwriting Habits · 个人书写习惯

一个面向 Codex 的实验性 skill：从完整手稿提取个人书写习惯，保存可复用档案，并结合参考图将指定正文生成新的手写页面。

使用者需要提供自己的手稿，首次使用先提取并保存档案，以后可以调取同一档案。公开仓库和发行包只包含通用说明、脚本及合成示例，不包含开发者或其他使用者的真实手稿、个人字形库和生成结果。

核心是提取习惯并运用：关注字形，也关注换行、起笔位置、符号、涂改、补写，以及同一人书写时的变化和不一致。“蒸馏”指整理有样本依据的档案，不涉及模型训练或微调。

个人习惯不等于统一字体。档案保留重复字的不同写法、局部大小与间距差异、空间受限时的处理方式；生成时应用这些差异，避免过度整齐化。没有样本证据时也不会靠随机旋转制造“自然感”。

**版本 0.4.2（实验）**。数字、英文字母、标点与数学符号沿用同一套实例档案，保存词内连接、分式层次和上下标的独立检查。数学作业试写进一步保留同式中的符号变体与跨层并笔，并分别核对答案和笔迹。不同作者的原稿、字形、字群习惯和效果对照按作者及版本保存。

按“部件关系 → 整字变体 → 书写习惯 → 逐字组装”记录字形、排版、墨迹与修改事件。实例有编号和样本依据，可以查看每个位置用了哪个变体、哪些地方尚未建库。墨色深浅、线宽和笔缘等可见外观与纸张、拍摄条件分开记录。当前仍由生图工具绘制，尚无精确笔画渲染器。

## 能做什么

- 从照片或扫描件建立有证据位置的个人书写档案。
- 根据新样本更新档案，保留未知项、场景差异和用户纠正。
- 按作者保存、列出、核对和调取档案；每次更新保留前一版本。
- 保存符号化字形与习惯，显式选择不同变体、检查上下文及正文后组装；不自动平均或随机选择。
- 使用档案与原图生成新正文，模仿布局、符号和修改痕迹。
- 提取墨色、浓淡、线宽、起收笔与局部交叠，区分可见墨迹、已知物料及拍摄影响，详见[墨迹规范](references/ink-appearance.md)。
- 识读数字、大小写字母和符号的实际实例，记录词内连写、混排与公式层次，详见[混排规范](references/mixed-script.md)。
- 允许模拟划除、插入和补写，最终有效正文保持输入内容。

静态照片无法证实真实速度、笔压或笔顺。生成过程也不保证精确复现全部习惯；其他语言、长篇和复杂公式需要另行验证。

## 运行要求

- 支持本地 skills、图像查看和文件读写的 Codex 环境。
- 生成页面需要可用的内置图像生成工具；分析档案本身不依赖生图。
- 可读取的手稿图片与需要生成的准确正文。

普通观察、记录和生图不要求额外运行时。运行组装脚本需要 Python 3.10+，仅使用标准库；不要求 GPU、模型下载或 API 密钥。不会自动安装模型或切换到外部付费 API。内置工具是否可用以及额度由宿主环境决定；把文件夹复制到其他 Agent 并不等于已完成兼容。

选用 `scripts/probe_ink.py` 分析标注好的笔段需要 Pillow，标注格式见[墨迹核对方法](references/ink-appearance.md#分开核对笔芯浓淡和线宽)。

## 安装

将整个 `handwriting-habits` 文件夹放入用户目录的 `.agents/skills/`，供各项目调取。仅当前项目使用时可放在项目的 `.agents/skills/`。本地技能目录与显式调用方式见[官方说明](https://learn.chatgpt.com/docs/build-skills)。

Windows PowerShell 示例：在本仓库目录中执行。已存在同名 skill 时先比较内容，示例不会覆盖。

```powershell
$sourceSkill = (Get-Location).Path
$skillsRoot = Join-Path $env:USERPROFILE '.agents\skills'
$targetSkill = Join-Path $skillsRoot 'handwriting-habits'
if (Test-Path -LiteralPath $targetSkill) {
    throw "已存在同名 skill：$targetSkill"
}
New-Item -ItemType Directory -Path $skillsRoot -Force | Out-Null
Copy-Item -LiteralPath $sourceSkill -Destination $targetSkill -Recurse
```

安装后，在 Codex 输入 `$handwriting-habits` 并附上任务或原图。尚未显示时可在新一轮或新会话中查看技能选择器；也可以直接让 Codex 读取本文件夹的 SKILL.md 执行。

需要跨项目使用同一个档案库时，在本机安装目录另存 library.json，将 root 设为私人档案库的绝对路径。此配置保留在本机：

```json
{"root":"私人档案库的绝对路径"}
```

## 三种用法

**建立档案**

```text
使用 $handwriting-habits 分析这些完整手稿。
作者代号是 writer-a。保留字形、布局、符号、涂改及书写波动方面的观察，
为每条规律给出样本依据；暂时只建立档案，不生成图片。
```

**生成新页面**

```text
使用 $handwriting-habits 和 writer-a 的档案及原始参考图，生成一页手写内容。
允许按有依据的习惯模拟涂改和补写，最终正文必须与下面一致。
以下分段固定，段内可以按页面宽度换行：

阅读记录
今天读了两页，也记下两个问题。
明天继续读，下午 3:30 整理笔记。
```

**更新档案**

```text
使用 $handwriting-habits 把这些新手稿加入 writer-a 档案。
新样本是草稿，旧样本是誊写稿；保留场景差异。
之前“总是涂黑改错”的判断不准确，请重新检查并更新对应证据。
```

含数字、英文或符号时可以这样调用：

```text
$handwriting-habits 分析这张手稿里的数字、英文和数学符号，
逐项提取实际字形与连写，核对分式和上下标，保存为 writer-b 档案。
看不清的字符先标为待确认。
```

## 档案与隐私

默认档案库位于任务工作区的 `work/handwriting-profiles/`，也可指定固定目录供不同任务共用。每位作者的每次保存位于 `<代号>/revisions/<版本>/`，与 skill 源码分开。档案内参考图使用相对路径，迁移时复制整个作者文件夹。

```text
python scripts/profiles.py --root 私人档案库 list
python scripts/profiles.py --root 私人档案库 save 提取结果目录 --id writer-001 --name 作者甲
python scripts/profiles.py --root 私人档案库 show writer-001
python scripts/profiles.py --root 私人档案库 checkout writer-001 --out 更新工作副本
```

保存、调取、追加新样本和旧版复评的完整流程见[多作者档案库](references/profile-library.md)。旧的未版本化目录可先整理为同格式的工作文件夹再保存。

每次生成的图片、页面方案、实际提示词和检查记录位于 `outputs/handwriting-results/<运行代号>/`。用户指定路径优先。

符号化的个人字形和证据保存在档案目录的 `symbols.json`；组装输出放在本次结果目录内。符号格式、调用方法和边界见[符号化与组装](references/symbolic-assembly.md)，可运行示例见[合成符号库](examples/symbolic/README.md)。

正文、提示词、档案和输出图片都可能包含私人信息，不能因为图片是生成的就默认可以公开。仓库提供 `.gitignore` 作为常用本地目录的防误提交措施；任意位置的私人文件不会因此自动受到保护。GitHub 演示仅使用明确可公开的素材。

## 查看演示与验证

- [合成演示与实测记录](examples/synthetic/README.md)：查看参考页、生成页、习惯档案及实际检查结果。
- [验收场景](tests/scenarios.md)：覆盖内容准确性、少样本、作者隔离和档案更新。
- [验证记录](VALIDATION.md)：列明实际运行的检查及未验证范围。
- [技能入口](SKILL.md)、[档案规范](references/profile-format.md)、[生成规范](references/generation.md)。

如果本地已安装 `skill-creator`，可以用其 `scripts/quick_validate.py` 检查本文件夹。该检查仅验证 skill 元数据与结构，不能证明生成质量。

## 发布说明与许可

自编技能说明和相关文本按 [MIT](LICENSE) 发布。生成示例的来源和使用说明单独记录在演示目录中；MIT 文件不替代第三方或用户素材的许可。

发布前确认没有私人样本、个人档案、密钥或带个人内容的运行记录，保留演示来源与实测局限。本包不包含专用模型权重或第三方字体。
