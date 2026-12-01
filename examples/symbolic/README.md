# 符号库与组装示例

该示例引用已有的[合成参考页](../synthetic/reference.png)，没有真实个人资料。它演示将一字多样的实例分别保存，再对新正文显式选用；不证明笔迹相似度。

- [symbols.json](symbols.json)：两个正文“记”、一个行间补字“记”、句号及局部和页面习惯。
- [assembly-plan.json](assembly-plan.json)：为“记下想法。记得留白。”选择不同正文实例。该选择是本次安排，不代表作者固定交替。
- [逐字组装结果](assembled/assembly.json)与[绘制说明](assembled/assembly-prompt.md)：脚本的实际输出，不是生成图片。
- [带修改事件的计划](events-plan.json)：单独演示划除草稿与正文补字；[展开记录](with-events/assembly.json)和[绘制说明](with-events/assembly-prompt.md)保留最终有效正文，不重复补字。
- [带墨迹约束的计划](ink-plan.json)：用现有 page 习惯承载参考页蓝色笔迹与相对线宽变化；[组装记录](with-ink/assembly.json)和[绘制说明](with-ink/assembly-prompt.md)展示它确实进入了绘制指令，尚未据此新生成图片。

在 skill 根目录执行，选择一个尚不存在的输出目录：

```text
python scripts/assemble.py --profile examples/symbolic/symbols.json --plan examples/symbolic/assembly-plan.json --out-dir 本次组装结果
```

本次公开库仅收录上述字形，其余字符有意标为 `unobserved`。这不表示原图一定没有这些字，只表示尚未在此符号库完成提取，不能把它们标成已复用本人变体。脚本不会把较小的行间“记”自动拿去当正文，也不会为未指定字符偷偷选择某种默认写法。

进一步的绘制必须把说明和原图一起交给工具。当前输出没有轮廓或笔画路径，无法保证生图模型精确执行结构；本示例尚未进行新的生图质量评测。
