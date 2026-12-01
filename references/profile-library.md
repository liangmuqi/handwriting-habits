# 多作者档案的保存与调取

需要把提取结果留到以后使用，或从已有作者档案生成时读取。沿用 profile.md、symbols.json 和原稿文件，使用 scripts/profiles.py 保存和检索。只需 Python 标准库。

## 选择作者

档案库根目录优先使用用户指定的固定目录，默认是当前工作区的 work/handwriting-profiles。调取跨工作区的旧档时提供原档案库路径。先运行 list 看已有作者。作者代号使用小写字母、数字、短横线或下划线，显示名称可用中文。名称和代号由用户给定，或为新作者分配尚未使用的 writer-001、writer-002。

安装目录旁有用户自己的 library.json 时，按其中 root 调取固定档案库，并传入命令的 --root。它让不同工作区能找到同一份私人资料。

用户明确说是另一个人的手稿时新建作者。身份归属不清时记录待确认，选择作者需要用户信息时再询问。切换作者后重新从该档案选择原稿、场景、变体及效果参考。局部符号名称或样本名可以在不同作者内重复，生成时始终使用所选作者返回的完整路径。

## 保存

提取结果先整理为一个工作文件夹：

```text
writer-working/
  profile.md
  symbols.json
  samples/
  comparisons/             可选，生成样张与用户评价
  extraction/              可选，笔段和原坐标等提取资料
```

symbols.json 继续使用 handwriting-symbols-v1，profile_id 与作者代号相同。每条符号保留样本 ID 和可定位证据。samples 里的路径相对 symbols.json，实际文件保存在这个工作文件夹内。同页裁片写清来源页，墨迹、排版和修改按实际场景存储。生成样张留在 comparisons，真实样本索引引用原稿。

```text
python scripts/profiles.py --root 私人档案库 save writer-working --id writer-001 --name 作者甲 --note 首次提取
python scripts/profiles.py --root 私人档案库 list
python scripts/profiles.py --root 私人档案库 check writer-001
```

保存前校验作者代号、符号库和样本引用。每次成功保存新增编号版本，文件和样本一同保存，并记录内容摘要。目录如下：

```text
私人档案库/
  writer-001/revisions/0001/
  writer-001/revisions/0002/
  writer-002/revisions/0001/
```

每版 archive.json 记录作者、显示名称、保存时间、说明及文件摘要。复制完整的作者文件夹到其他档案库即可迁移，也可将整个档案库一起保存。

## 调取与生成

```text
python scripts/profiles.py --root 私人档案库 show writer-001
python scripts/profiles.py --root 私人档案库 check writer-001 --revision 0002
```

省略版本时读取最新保存版本。返回值会固定实际版本号、目录、profile.md 和 symbols.json 的完整路径。生成前读取档案并核对该版本，按本次正文选择变体与字群，沿用已有 assemble.py。将作者代号和实际版本写入本次 page-plan.md，后续复评使用这个版本。

例如从 show 返回的 symbols 路径调用：

```text
python scripts/assemble.py --profile 返回的symbols.json完整路径 --plan 本次方案.json --out-dir 本次结果目录
```

用户已认可某个样张时，读取其 comparisons 下的评价与当次输入，选用对应变体与习惯。详细笔段、新的试验编码和认可样张的实际输入可以同时保存，生成时明确本轮选择。

## 加入新样本或纠正观察

```text
python scripts/profiles.py --root 私人档案库 checkout writer-001 --out 本次工作副本
python scripts/profiles.py --root 私人档案库 save 本次工作副本 --id writer-001 --note 加入新样本和变体
```

checkout 取回可编辑副本，目标位置放在归档版本目录之外。将新照片加入 samples，更新样本索引和对应观察。新写法新增实例 ID，保留旧实例及其适用条件；纠正观察时在 profile.md 记录依据和原因。save 保存完整更新后的档案，旧版仍可按版本号调取。保存后运行 check，确认文件和引用完整。

check 发现保存后的文件被改动时会明确报错。原始归档供读取，后续修改在工作副本进行。
