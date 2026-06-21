# 把土壤微生物生态学词典打包成 iPhone / Mac App

这个目录参考了 `/Users/xwang/副业/领域词典/领域词典App` 的结构：SwiftUI 外壳 + WKWebView + 一个内嵌的 `index.html`。

## 先生成单文件网页

在项目根目录运行：

```bash
python3 scripts/build_terms.py
python3 scripts/build_standalone.py
```

生成的文件在：

```text
dist/index.html
```

这个文件已经包含样式、交互和全部词条数据，不需要 `data/`、`app.js`、`styles.css`，也不需要本地服务器。

## 放进 Xcode

1. 新建 Multiplatform App，SwiftUI + Swift。
2. 把本目录里的 `SoilDictApp.swift`、`ContentView.swift`、`WebView.swift` 拖进工程。
3. 把 `dist/index.html` 拖进工程，并确认 Target Membership 已勾选。
4. Display Name 可设为 `土壤词典`。

外部链接会用 Safari 打开，词典本体在 App 内离线运行。
