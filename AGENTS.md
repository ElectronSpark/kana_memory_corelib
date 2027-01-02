# KanaMemory corelib

应用的教学内容库：课程、题目、词库、注音、媒体和署名。内容全部是数据文件，本仓不含应用代码。
三个仓库必须同级放置：`app`、`corelib`（本仓）、`builder`。本仓不能单独构建，构建要用到 `app` 的工具。

## 开始前

1. 以用户当前的指令和 `main` 为准。仓内文档里的旧状态描述不代表现状。
2. 先读 `builder/WORKFLOW.md` 的“当前阶段”，按它开工。任务在工作区里做，一次只改一类内容。
3. 本仓有五万多个文件，约 800 MB。搜索必须限定目录，不要在仓库根目录全文搜索。

## 命令

在 `builder` 目录运行完整检查：

```powershell
$py = 'E:\KanaMemory-Build\.venv\Scripts\python.exe'
& $py -B -X utf8 verify.py            # 日常检查
& $py -B -X utf8 verify.py --full     # 改了内容数据时必跑，会真正组装并深度校验内容包
```

只检查分片是否完整，在 `corelib` 目录运行：

```powershell
& $py -B -X utf8 tools/content_source_split.py verify-all content_sources/full/teaching
```

Linux（云端 agent）的环境准备和命令见 `builder/AGENTS.md`，参数相同。

## 工作流

任务、认领和复核的规则只写在同级的 `builder/WORKFLOW.md`。不要自己找活干，没有明确的任务就先问用户。

**新建任何文件前，先看其中的“文件放哪里”。** 任务用 `workspace.py new` 建工作区，结束用 `workspace.py finish` 清理，不在别处留文件。

## 内容地图

| 内容 | 位置 |
|---|---|
| 教学文档（课程、题目、路线等 46 份） | `content_sources/full/teaching/<文档名>/` |
| 单词课讲解 | `structured_lessons_words/` |
| 语法课、发音课讲解 | `structured_lessons_grammar_a`、`_b`、`structured_lessons_pronunciation` |
| 练习题（约 370 MB，含旧版本记录） | `varied_practice/` |
| 判答覆盖层 | `answer_overlay/` |
| 词库 | `lexicon_sources/content/*.jsonl` |
| 注音、译文与句子审校 | `annotation_sources/` |
| 署名与许可 | `NOTICE.txt`、`LICENSE`、`lexicon_sources/content/source.*.jsonl` |

**由课程 ID 找文件**：取 ID 的 UTF-8 SHA-256，前 2 位是目录名，随后 14 位是文件名。

```powershell
& $py -c "import hashlib,sys; h=hashlib.sha256(sys.argv[1].encode()).hexdigest(); print(h[:2]+'/'+h[2:16]+'.json')" "课程 ID"
```

完整路径是 `content_sources/full/teaching/<文档名>/<表名>/` 加上这个结果，表名因文档而异，例如单词课讲解是 `structured_lessons_words/LESSONS/`。同一课在不同文档里的文件名相同，可以这样找出全部：

```powershell
git ls-files "content_sources/full/teaching/*/69/ad47e098d1ebae.json"
```

## 怎样修改教学文档

在任务工作区里做，不要在主文件夹做。不要直接改分片文件，它们的哈希记录在 `manifest.json` 和 `index.json` 里。按下面三步做：

```powershell
# 1. 合并到仓外的空目录
$tmp = '..\..\tmp\edit'   # 任务工作区的 tmp，必须是新目录
& $py -B -X utf8 tools/content_source_split.py join-all content_sources/full/teaching $tmp
# 2. 在 $tmp 中修改对应的 .json
# 3. 拆回，只会重写有变化的分片和索引
& $py -B -X utf8 tools/content_source_split.py split-all $tmp content_sources/full/teaching
```

- **必须保留原换行符。** 46 份文档里有 26 份用 CRLF。用脚本改时按字节读写，不要用会转换换行的文本模式，也不要重新序列化整份 JSON。
- **不要全局替换。** 合并后的文件包含所有课程，同一句话可能出现多次。先用课程 ID 定位，确认只改到目标那一处。
- 用 `split-all`，不要用 `split`。后者不更新 `index.json`，校验会失败。
- 改完看 `git status`。改一课的讲解，正常只有 3 个文件变动。若出现上千个，多半是换行符变了，撤销后重做。
- 讲解、题目和判答覆盖层可能都提到同一处内容，改一处后要逐个核对其余位置。

## 红区

**要用户决定**，因为会影响学习记录或对外公开的内容：

- 课程 ID、`item_fingerprint` 和 `tools/bridge_id_history.json`，它们关系到学习者已有的进度。
- 增删来源，或改变媒体与许可的公开范围。

**按 `builder/WORKFLOW.md` 的红区条件加强复核**，不用问用户：

- 删除或迁出 `template_retirements`、`history` 等旧版内容。尚未确认应用是否还依赖它们，要先证明不依赖。
- 词库表结构、`schema_manifest.json`。
- 来源登记和许可文字的更正。
- `tools/content_source_split.py`，它必须与 `app/tools/` 中的同名文件保持逐字节相同。

## 内容质量

- 自动检查只能证明格式和引用完整，**不能证明读音、答案或讲解正确**。
- 修改或新增内容时，写明依据。由没有参与编写的人或新会话，先不看原结论独立作答，再核对答案和来源。不一致又查不清的标为“待定”，不放进应用。
- AI 编写或审核的内容要如实标注，不得写成已经人工审校。
- `reference-only/` 只登记仓外成果的摘要，不得把那些成果直接放进内容。
- 教学方面的现行决定在 `docs/参考资料/91-决策记录.md`。

## 文档怎么用

- 编写规范看 `docs/05`、`06`、`09`，数据结构看 `docs/10`。
- 文档提到的工具不一定还在，使用前先确认文件存在。

## 完成标准

`verify.py --full` 显示 PASS；列出改动的课程 ID、依据，以及谁做了独立核对。
可以推送自己的任务分支并开 PR。合并按 `builder/WORKFLOW.md` 的条件进行，不需要用户审代码。发布和替换正式教材由用户决定。
