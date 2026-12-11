# kana_memory_corelib — KanaMemory 核心开源学习内容库与六册文字教材

本仓库（[`ElectronSpark/kana_memory_corelib`](https://github.com/ElectronSpark/kana_memory_corelib)）存放 **KanaMemory**（面向中文母语者的开源日语学习应用）的完整公开核心教学内容源、协议兼容的多源词典/注音/方言对比数据、媒体音频与假名字源图，以及配套的 **6 册完整开源日语文字版教程**。

### 关联仓库
- **应用引擎代码仓（MIT）**：[`ElectronSpark/Kana_memory`](https://github.com/ElectronSpark/Kana_memory)
- **核心教学内容与教材仓（CC BY-SA 4.0 + 开源组件聚合）**：[`ElectronSpark/kana_memory_corelib`](https://github.com/ElectronSpark/kana_memory_corelib)（本仓库）
- **完整版应用集成构建仓（Wrapper）**：[`ElectronSpark/kana_memory_build`](https://github.com/ElectronSpark/kana_memory_build)（一键组合 `Kana_memory` + `kana_memory_corelib` 构建内置完整内容库的 Android APK、桌面端与 `.kmlib` 内容包）

---

## 目录结构

- `textbook/`：面向中文母语者的 6 册完整开源日语文字版教程（`vol1.md`–`vol6.md` 及总纲 `00_MASTER_ROUTE_AND_LICENSING.md`，`CC BY-SA 4.0`）
- `content_sources/full/teaching/`：38 个教学命名空间的分片 JSON 源（课程目录、路线编排、结构化讲解、语法/读音图示、多样化练习题库、假名动态注音跨度等）
- `content_sources/full/side_files/`：卡片引文读音表（`card_quote_readings`）与教材校订覆盖层（`learning_material_review`）分片源
- `lexicon_sources/content/`：仅保留开源/公共领域协议兼容条目的词库与语音对比数据库（`content.sqlite3`）确定性 JSONL 分片（单文件均 `< 20 MiB`，无需 Git LFS）
- `annotation_sources/`：例句分词与读音注音库（`sentence_annotations`）、词义例句审校库（`lexical_sentence_review`）、自然译文与语序直译对照库（`natural_translations` / `order_translations`）确定性 JSONL 分片
- `media/`：260 个带独立开源许可与原始署名的真人假名录音及汉语方言/普通话/粤语/吴语单字示范音频
- `glyph_origins/`：平假名与片假名字源演化对照图（`CC0-1.0` / `CC BY-SA 3.0`）
- `source_bundles/chinese-audio-cantonese-ekho-source.zip`：`media/` 中 111 个基于 Ekho 9.0 粤语声库（`GPL-2.0-only`）生成的单字音频所对应的完整声库源码与许可包
- `tools/`：分片还原工具 `content_source_split.py` 与一键还原运行时资源及 `.kmlib` 内容包的 `build_public_pack.py`
- `LICENSE` 与 `NOTICE.txt`：完整开源许可说明与全部上游项目原始署名、变更说明及许可证全文

---

## 开源协议与原始署名

1. **项目原创内容与词库派生层（CC BY-SA 4.0）**：本仓库项目原创教学讲解、练习题库、自编例句、六册文字教材，以及派生自 JMdict、Wiktionary、Tomoshi 中文释义、Kanjium 音调的词库层均按 **[CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/)** 发布。
2. **多源兼容组件与聚合媒体**：
   - Tatoeba 例句：`CC BY 2.0 FR`
   - Unicode / Unihan 17.0.0 读音数据：`Unicode License v3`
   - 中央研究院小学堂独立下载字音事实记录：`Public Domain Mark (PDM)`
   - Princeton WordNet 3.0 / CMU Pronouncing Dictionary：`WordNet-3.0` / `BSD-2-Clause`
   - UniDic / SudachiDict 形态素注音派生数据：`BSD-3-Clause` / `Apache-2.0`
   - Wikimedia Commons / Shtooka / Audio-cmn / ASLP WenetSpeech-Wu 录音与合成示范：`PD` / `CC0-1.0` / `CC BY-SA` / `Apache-2.0`
   - Ekho 9.0 粤语单字音频（111 个媒体文件）：`GPL-2.0-only`（完整对应源码包随附于 [`source_bundles/chinese-audio-cantonese-ekho-source.zip`](./source_bundles/chinese-audio-cantonese-ekho-source.zip)）
3. 全部上游作者原始署名、来源链接、改动说明与许可证全文完整列于 [`NOTICE.txt`](./NOTICE.txt)。

---

## 使用方法

### 1. 直接在 KanaMemory App 中导入 `.kmlib`
从本仓库 Releases（或 [`kana_memory_build`](https://github.com/ElectronSpark/kana_memory_build) Releases）下载 `KanaMemory-<version>-core.kmlib`，在应用「设置 → 内容库管理 → 导入内容库」中选择该文件即可离线安装完整课程与词库。

### 2. 从本仓库源码重建 `.kmlib` 与运行时 `resources/`
确保同级目录已克隆 [`Kana_memory`](https://github.com/ElectronSpark/Kana_memory)，运行：

```bash
python tools/build_public_pack.py --app-repo ../Kana_memory --output dist/
```

如需同时输出供 [`kana_memory_build`](https://github.com/ElectronSpark/kana_memory_build) 打包完整版 APK 使用的运行时资源目录（含 `bundled_library.json` 版本印章）：

```bash
python tools/build_public_pack.py --app-repo ../Kana_memory --output dist/ --resources-out build_resources/ --stamp-resources
```
