# 字体文件目录

将以下 woff2 字体文件放入此目录：

## 需要下载的字体

| 文件名 | 字体 | 字重 |
|--------|------|------|
| `noto-sans-sc-400.woff2` | Noto Sans SC | 400 Regular |
| `noto-sans-sc-500.woff2` | Noto Sans SC | 500 Medium |
| `noto-sans-sc-600.woff2` | Noto Sans SC | 600 SemiBold |
| `noto-sans-sc-700.woff2` | Noto Sans SC | 700 Bold |
| `noto-serif-sc-600.woff2` | Noto Serif SC | 600 SemiBold |
| `noto-serif-sc-700.woff2` | Noto Serif SC | 700 Bold |
| `noto-serif-sc-900.woff2` | Noto Serif SC | 900 Black |

## 下载方式（任选其一）

### 方式 A — Google Fonts 官网
1. 打开 https://fonts.google.com/specimen/Noto+Sans+SC
2. 点击 "Download family" 按钮，得到 ZIP
3. 解压后找到对应字重的 woff2 文件（在 `static/` 子目录中）
4. 重命名为上表文件名，放入本目录
5. 对 https://fonts.google.com/specimen/Noto+Serif+SC 重复步骤 2-4

### 方式 B — google-webfonts-helper（推荐）
1. 打开 https://gwfh.mranftl.com/fonts
2. 搜索 "Noto Sans SC" → 选择 charset: `chinese-simplified` → 选 woff2 → 下载
3. 搜索 "Noto Serif SC" → 同上操作
4. 重命名放入本目录

### 方式 C — npm fontsource
```bash
npm install @fontsource/noto-sans-sc @fontsource/noto-serif-sc
cp node_modules/@fontsource/noto-sans-sc/files/noto-sans-sc-latin-*.woff2 public/fonts/
# 注：fontsource 包的简中字集文件名不同，需手动对应字重
```
