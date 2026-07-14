# 土壤微生物生态学词典

这是一个面向土壤微生物生态、环境梯度、eDNA/iDNA、扩增子和宏基因组分析的本地网页词典。v2 内容层包含 884 个去重后的专业词条，重点围绕气候与土层梯度、DNA 库分离、细菌和古菌群落、功能基因目录、MAG、土壤矿物以及配对统计设计。扩展词参考了 `/Users/xwang/Book教材课程/Microorganism` 下的微生物学、土壤微生物学和海洋微生物组教材；释义均为自写短解释，不摘录教材原文。

本地来源标签按“命中该词的独立文档或文献记录数”计算，不再累计同一词在一篇稿件中的重复出现次数。脚本会对完全相同的本地文档去重，并使用词边界匹配，避免 `Na`、`ET` 等短别名制造虚假的高频结果。

## 使用方式

### 公网分享版

第一版公网入口使用公开 GitHub 仓库 + GitHub Pages。发布后分享地址形如：

```text
https://<你的用户名>.github.io/soil-microbiome-dictionary/
```

GitHub Pages 的源文件是：

```text
docs/index.html
```

### 离线兜底版

面向中国大陆用户时，不要把 GitHub Pages 当成唯一入口。如果朋友打不开公网地址，可以直接发送这个文件：

```text
dist/index.html
```

这个文件把 CSS、JavaScript 和全部词条数据都嵌在一个 HTML 里，手机浏览器、文件 App、电脑浏览器或 WKWebView App 都可以打开。

### 本地开发版

开发版需要启动本地服务：

```bash
python3 scripts/build_terms.py
python3 scripts/validate_terms.py
python3 -m http.server 8000
```

然后打开：

```text
http://127.0.0.1:8000
```

同一 Wi-Fi 下，手机可以访问电脑局域网地址，例如：

```text
http://192.168.0.120:8000
```

生成公开和离线单文件版：

```bash
python3 scripts/build_terms.py
python3 scripts/build_standalone.py
```

输出：

```text
dist/index.html
docs/index.html
docs/.nojekyll
```

## 功能

- 按英文、中文、解释和缩写拆解搜索词条。
- 按分类、重点词、本地高频词筛选。
- 点击词条时自动连续朗读英文术语和中文译名；缩写词会先读缩写，再读英文全称和中文译名。
- 常见工具名使用定制读法，其余主缩写逐字母朗读，避免把 `OTU` 误读成 `O2`。
- 展开词条时保持短卡片风格：全称/缩写拆解、一句话先懂、英中朗读/Wikipedia/百度/Bilibili。
- 桌面端使用响应式卡片网格，点开后词条横跨整行；手机端保持单列，并自动适配系统明暗主题。
- 同义词只保留一个主词条，旧名、全称和常见拼写仍可搜索。
- 外部链接不影响词典本体离线使用。
- 支持浏览器缓存。第一次用本地服务打开后，核心页面和词条数据会被缓存，适合电脑和手机离线/弱网使用。

## GitHub Pages 发布

仓库建议名：

```text
soil-microbiome-dictionary
```

发布步骤：

```bash
python3 scripts/build_terms.py
python3 scripts/validate_terms.py
python3 scripts/build_standalone.py
git add .
git commit -m "Prepare dictionary for GitHub Pages"
git push -u origin main
```

然后在 GitHub 仓库 `Settings -> Pages` 里选择：

```text
Branch: main
Folder: /docs
```

如果命令行已经配置好 GitHub CLI，也可以用 API 自动打开 Pages。

## 国内和离线使用建议

GitHub Pages 在中国大陆可能慢或不稳定，因此这个项目保留两个入口：

- 公网入口：GitHub Pages，方便发链接。
- 离线入口：`dist/index.html`，公网打不开时直接把这个文件发给朋友。

词典本体不依赖 Wikipedia、YouTube、Google Fonts 或外部 CDN。Wikipedia、百度、Bilibili 只是外部参考入口；无 VPN 环境下优先使用百度或 Bilibili 链接。

## 重新生成数据

默认读取：

- `/Users/xwang/Academia`
- `/Users/xwang/Zotero/storage`

可指定其他路径：

```bash
python3 scripts/build_terms.py \
  --academia-root /path/to/Academia \
  --zotero-root /path/to/Zotero/storage
```

如需把表格文件也纳入扫描：

```bash
python3 scripts/build_terms.py --include-tables
```

输出文件：

- `data/terms.json`
- `data/source_summary.json`
- `dist/index.html`：单文件离线版
- `docs/index.html`：GitHub Pages 发布版
- `docs/.nojekyll`：禁用 Jekyll 处理

扩展词表：

- `data/extra_terms.psv`
- `data/definitions_v2.psv`：为旧候选词补充或覆盖独立短释义。
- `data/research_terms_v2.psv`：你的论文主线和分析流程专用词条。

教材候选词继续维护在 `data/extra_terms.psv`；与你当前研究直接相关的新词优先写入 `data/research_terms_v2.psv`。旧行若没有 `definition`，必须在 `data/definitions_v2.psv` 中提供释义；生成器不再创建“属于某类术语”式的模板解释。

## 维护原则

- 不改原始数据，也不写入 Academia 或 Zotero。
- 少数核心词条放进 `scripts/build_terms.py` 的 `CATALOG`，教材扩展词放进 `data/extra_terms.psv`，论文主线词放进 `data/research_terms_v2.psv`，再重新运行脚本生成 JSON。
- 每个公开词条都必须有独立可读的短解释；`scripts/validate_terms.py` 会检查模板句、重复词、必备核心词和短卡片字段。
- 宏基因组词条默认使用 “functional potential / encoded capacity” 口径，避免把 DNA 证据写成活性、速率或通量。

## App 打包

参考目录：

- `AppBundle/`

它复用了 AI 词典项目的结构：`SwiftUI + WKWebView + index.html`。打包时把 `dist/index.html` 拖进 Xcode 工程即可。
