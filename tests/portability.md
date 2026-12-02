# 同一公开样本的宿主能力检查

日期：2026-12-02。环境：Windows 11、Python 3.12.14。代码基线为v0.4.2，核心说明更新阶段为提交8618abb。本轮没有改动Python脚本或档案格式。

## 固定输入与复现

使用同一张[公开合成便笺](../examples/synthetic/reference.png)，不是私人手稿。固定档案为examples/symbolic/symbols.json，正文和计划为examples/symbolic/assembly-plan.json；正文是“记下想法。记得留白。”，分为两行。

| 输入 | SHA-256 |
|---|---|
| examples/synthetic/reference.png | 92543f8f250c20a1a367a154544790fdeb4b9f5820409aa25ab29f8786ce6562 |
| examples/symbolic/symbols.json | 9742d9dff1be86b6b034d924e0dbe58e85c389d707ba76507bd9ac73b8b91f6b |
| examples/symbolic/assembly-plan.json | 3fa14ea8486c44cca023b7da37721cba76f09c94b3f67d7a3f88742ef73cc439 |

从仓库根目录运行，结果放在被Git忽略的work下。run-a、run-b须尚不存在；两者的目录层级相同：

```text
python -B -X utf8 -m unittest discover -s tests -v
python -B -X utf8 scripts/assemble.py --profile examples/symbolic/symbols.json --plan examples/symbolic/assembly-plan.json --out-dir work/run-a
python -B -X utf8 scripts/assemble.py --profile examples/symbolic/symbols.json --plan examples/symbolic/assembly-plan.json --out-dir work/run-b
```

49项测试通过，无跳过。两个独立进程的assembly.json和assembly-prompt.md逐字节一致：10个字符位置，4处显式选择，6处未建库，两条习惯。参考路径都解析到同一公开图片。输出中的相对路径随目录布局改变，因此不同深度的序列化哈希不能直接比较。确定性只覆盖脚本输出，不覆盖生图。

## 实际能力与尚未执行的项目

| 环境或步骤 | 结果 | 实测边界 |
|---|---|---|
| 本机Codex看图与分析 | 完成 | 查看同一合成页，核对字形实例、蓝色墨迹、划除及补字；不是对真实作者的精度验证 |
| 本机文件建档、保存、调取 | 通过 | 用既有格式保存0001，校验文件摘要，取回后重新组装；正文、选择、习惯与固定基线一致 |
| Python回归与固定组装 | 通过 | 上述49项及两个独立进程；仅本机Python环境 |
| Codex参考生图 | 已生成，文字通过，笔迹未通过 | 实际传入公开参考图，单次生成；见下节 |
| Claude Code分析与建档 | 未执行，未验证 | PATH、常见安装位置和可见进程未发现可运行入口，未能运行客户端或确认登录 |
| 使用DeepSeek的客户端分析与建档 | 未执行，未验证 | 未发现已配置的可运行客户端，未发起模型请求 |
| 其他宿主或操作系统的生图 | 未执行，未验证 | 无对应工具调用和图像验收 |

本机客户端盘点不是穷尽的软件清单：Windows Store枚举访问受限，WSL未确认可用发行版。目录或技能文件存在不能证明客户端可运行。没有为测试安装软件、配置付费API或上传私人手稿。Claude Code的目录和调用说明只核对了官方文档，不是兼容性通过结论。

能力缺失的说明也经独立复核：能看图但无Python/生图时只交付已完成档案和方案；只有文本生图、不支持参考图时，不把普通参考试写转换成盲写。这是说明规则的复核，不是缺能力宿主的实际运行。

## 生图独立验收

[本次合成生成图](../examples/synthetic/capability-generated.png)和[实际提示词](../examples/synthetic/capability-prompt.txt)单独保留。工具为本次Codex会话可用的参考图生成工具，未固定模型版本或调用外部付费API。提示中的参考相对路径保留原调用位置；复验时应通过实际工具传入本报告的公开参考图。

主评阅者及独立读图者均回读为两行“记下想法。”“记得留白。”，共10字符，两个小圈状句号，无错漏。文字和分行通过。

两个记的左部略有不同，右部仍趋于同样的开口弧形；原参考的实例差异被压平。两行起笔、字距和字脚偏齐，部分长笔中段偏淡。蓝色外观保留，未作笔段测量。整段笔迹仍记不通过，不提升为相似性基准。其余六处字符未建库，也不宣称精确模仿。

生成图SHA-256：eaf3de67a2df29e8c8914a717b2ce9c17ad4d9077414fb3a5ea6dc37d1c679cf。

本报告证明当前宿主完成了哪些步骤，并保留失败项；不宣称Claude、DeepSeek或其他平台兼容，也不证明个人笔迹相似性已经解决。
