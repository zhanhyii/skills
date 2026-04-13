---
name: wechat-article-scraper
description: 使用 Browser Use API 爬取微信公众号文章，支持按公众号名称、文章链接或关键词搜索抓取。
version: 1.0.0
author: Hermes Agent
license: MIT
dependencies: [browser-use-sdk]
metadata:
  hermes:
    tags: [WeChat, WebScraping, BrowserUse, ContentExtraction]
    related_skills: [browser]
---

# 微信公众号文章爬取

使用 Browser Use API（云端浏览器自动化）爬取微信公众号文章，支持：
- 按公众号名称抓取历史文章列表
- 按文章链接抓取单篇文章全文
- 按关键词搜索相关文章
- 输出结构化数据（标题、作者、日期、正文、封面图等）

## 前置条件

```bash
pip install browser-use-sdk
```

环境变量（已配置在 ~/.hermes/.env）：
```bash
export BROWSER_USE_API_KEY=your_api_key_here
```

## 使用方法

### 方式一：直接使用脚本（推荐）

```bash
VAULT="${OBSIDIAN_VAULT_PATH:-$HOME/Documents/Obsidian Vault}"
python3 ~/.hermes/skills/research/wechat-article-scraper/scripts/wechat_scraper.py \
  --task "抓取公众号'机器之心'最近10篇文章的标题和链接" \
  --output ~/Downloads/wechat_articles.json
```

### 方式二：在对话中调用

在对话中描述需求，我会生成 Python 代码调用 Browser Use API 执行爬取。

### 方式三：保存为 Obsidian 笔记

爬取完成后，结果可以自动保存为 Obsidian 笔记。

## 支持的爬取模式

| 模式 | 说明 | 示例 task 描述 |
|------|------|----------------|
| 公众号历史文章 | 搜索公众号并抓取历史文章列表 | "抓取公众号'量子位'最近20篇文章标题、日期和链接" |
| 单篇文章全文 | 根据 URL 抓取文章正文 | "抓取这篇文章的全文：https://mp.weixin.qq.com/s/xxx" |
| 关键词搜索 | 在微信搜一搜中搜索关键词 | "搜索关键词'大模型应用'，抓取前10篇文章标题和摘要" |
| 批量抓取 | 从文章列表批量抓取全文 | "先获取公众号'机器之心'的10篇文章链接，再抓取每篇的正文" |

## 输出格式

JSON 格式，每篇文章包含：
```json
{
  "title": "文章标题",
  "author": "公众号名称",
  "publish_date": "2026-04-13",
  "url": "https://mp.weixin.qq.com/s/xxx",
  "cover_image": "封面图URL",
  "content": "文章正文（HTML或纯文本）",
  "summary": "摘要"
}
```

## 核心脚本

脚本路径：`~/.hermes/skills/research/wechat-article-scraper/scripts/wechat_scraper.py`

### ⚡ 重要发现：微信公众号反爬绕过策略

微信公众号有反爬机制，不同方式成功率差异巨大：

| 方法 | 成功率 | 耗时 | 说明 |
|------|--------|------|------|
| iPhone UA curl | ✅ 100% | <2s | **最佳方案**：模拟 iPhone Safari，直接返回完整 HTML |
| Browser Use API | ⚠️ 60% | 60-180s | 能绕过但慢，且可能触发验证码 |
| 桌面浏览器 curl | ❌ 0% | - | 返回"环境异常"验证码页面 |
| Python urllib | ❌ 0% | - | 同样触发验证码 |

**推荐的抓取流程（高效混合模式）**：
1. **先用 curl + iPhone UA** 尝试直接获取 HTML（90% 场景够用）
2. 如果失败（被拦截），**再用 Browser Use API** 兜底
3. 获取 HTML 后，**用正则解析**提取标题、作者、正文

**iPhone User-Agent 模板**：
```
Mozilla/5.0 (iPhone; CPU iPhone OS 16_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/16.0 Mobile/15E148 Safari/604.1
```

**实际抓取命令**：
```bash
curl -s -L -A "Mozilla/5.0 (iPhone; CPU iPhone OS 16_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/16.0 Mobile/15E148 Safari/604.1" "https://mp.weixin.qq.com/s/ARTICLE_ID" -o /tmp/wechat.html
```

### 📋 HTML 内容提取要点

微信移动端 HTML 中，正文内容在 `id="js_content"` 标签内：

```python
content = re.search(r'id="js_content"[^>]*>(.*?)</div>\s*(?:<script|<div class="rich_media_tool")', html, re.DOTALL)
```

元数据提取：
- **标题**：`<meta property="og:title" content="..." />`
- **作者**：`<meta property="og:article:author" content="..." />`
- **发布时间**：`var ct = "时间戳"`

### 🧹 HTML → Markdown 清洗流程（关键！）

微信文章的 HTML 结构特殊，代码块用 `<code>` 包裹，内部用 `<span>` 和 `<br>` 分行，尖括号存储为 HTML 实体 `&lt;` `&gt;`。

**清洗顺序必须严格遵守**（经验教训：顺序错了代码块会被破坏）：

```
1. 先处理 code 块（必须最早！）
   ├─ <br> → \n
   ├─ <span> → 移除标签保留内容
   ├─ 保护 &lt; &gt; → 占位符（如 ◀LT▶ ◀GT▶）
   ├─ 清理剩余 HTML 标签
   ├─ 恢复占位符 → < >
   └─ html.unescape()
   
2. 链接：<a href="...">text</a> → [text](url)
3. 图片：<img data-src="..."> → ![图片](url)
4. 标题：<h1-h3> → # ## ###
5. 粗体/斜体：<strong>/<em> → **text** / *text*
6. 引用块：<blockquote> → > text
7. 段落：<p/div/section> → \n\n
8. 提取并保护已生成的代码块 ```...```
9. 清理所有剩余 HTML 标签
10. 恢复代码块
11. html.unescape() + 清理多余空白
```

**关键陷阱**：
- 如果先清理 HTML 标签再处理 code 块，`&lt;skill-name&gt;` 会被错误删除
- 必须先在 code 块内部处理 `<br>` 和 `<span>`，此时尖括号还是 HTML 实体
- 代码块生成后，在最终清理 HTML 标签时必须先提取保护，否则 ```` ``` ```` 内的 `<` 会被误删

### 脚本参数

| 参数 | 说明 | 默认值 |
|------|------|--------|
| `--task` | 自然语言描述爬取任务（必填） | - |
| `--output` | 输出文件路径（.json 或 .md） | ~/Downloads/wechat_articles.json |
| `--format` | 输出格式：json, markdown, obsidian | json |
| `--max-steps` | 最大执行步骤数 | 50 |
| --timeout` | 超时时间（秒） | 300 |
| `--llm` | 使用的 LLM 模型 | browser_use_2_0 |

### 脚本示例

```python
# 直接调用 Browser Use API
import os
from browser_use_sdk import BrowserUse

os.environ['BROWSER_USE_API_KEY'] = 'your_key'
bu = BrowserUse()

# 执行爬取任务
result = bu.run(
    task="搜索公众号'机器之心'，获取最近10篇文章的标题、发布日期和URL，以JSON格式返回",
    max_steps=50,
    vision=True,
    structured_output='{"type":"object","properties":{"articles":{"type":"array","items":{"type":"object","properties":{"title":{"type":"string"},"date":{"type":"string"},"url":{"type":"string"}},"required":["title","date","url"]}}}}'
)
print(result)
```

## 常见公众号爬取模板

| 公众号 | 推荐 task 描述 |
|--------|----------------|
| 机器之心 | "在微信中搜索公众号'机器之心'，进入其主页，获取最近15篇文章的标题、发布日期和URL" |
| 量子位 | "在微信中搜索公众号'量子位'，进入其主页，获取最近20篇文章的标题和链接" |
| 新智元 | "搜索公众号'新智元'，获取最近10篇文章的标题、摘要和链接" |
| 36氪 | "在微信中搜索'36氪'公众号，获取最近20篇文章信息" |

## 注意事项

1. **反爬机制**：微信公众号有较强的反爬机制，Browser Use API 使用真实浏览器，比传统爬虫更稳定
2. **登录限制**：某些文章可能需要登录才能查看全文
3. **频率限制**：单次任务建议最多抓取 20-30 篇文章，避免触发限制
4. **API 费用**：Browser Use API 按任务计费，注意控制 max_steps
5. **合规性**：仅用于个人学习和研究，请勿用于商业用途

## 故障排查

### 任务超时
- 增加 `--timeout` 和 `--max-steps`
- 减少抓取文章数量

### 返回空结果
- 检查公众号名称是否正确
- 尝试使用微信搜一搜而非直接搜索

### API 错误
- 检查 BROWSER_USE_API_KEY 是否有效
- 确认 network 连接正常

## 相关文件

- 脚本：`scripts/wechat_scraper.py`
- 任务模板：`templates/wechat_task_template.json`
