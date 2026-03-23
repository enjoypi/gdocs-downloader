# Google Drive 文档下载器

批量下载 Google Drive 中的办公文档（Docs、Sheets、Slides）到本地，支持增量更新。

## 功能

- 批量下载 Google Drive 文件夹中的办公文档
- 智能跳过未修改的文件（基于时间戳对比）
- 递归遍历子文件夹
- 自动格式转换：Google Docs → .docx，Google Sheets → .xlsx，Google Slides → .pptx
- 大文件（>50MB）分块下载

## 前置要求

- Python 3
- Google 服务账号凭证文件（JSON 格式），需授予 Drive 只读权限
- 设置环境变量：

```bash
export GOOGLE_APPLICATION_CREDENTIALS="/path/to/credentials.json"
```

## 安装

```bash
uv pip install google-auth google-api-python-client
```

## 使用

```bash
# 下载默认文件类型（文档 + 表格 + 演示文稿）
uv run main.py

# 下载所有文件类型
uv run main.py --all

# 只下载表格文件
uv run main.py --sheets

# 强制重新下载（忽略时间戳检查）
uv run main.py --force
```

运行后会列出顶层文件夹供选择，下载文件保存在 `data/<文件夹名>/` 目录。
