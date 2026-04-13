#!/usr/bin/env python3
"""
微信公众号文章爬取脚本
混合模式：优先使用 curl + iPhone UA（快速稳定），失败时回退到 Browser Use API

用法:
    # 单篇文章（推荐）
    python3 wechat_scraper.py --url "https://mp.weixin.qq.com/s/xxx" --output article.md --format obsidian
    
    # Browser Use API 模式（兜底）
    python3 wechat_scraper.py --task "抓取公众号'机器之心'最近10篇文章" --output articles.json
"""

import argparse
import json
import os
import re
import html
import subprocess
import sys
from datetime import datetime


IPHONE_UA = "Mozilla/5.0 (iPhone; CPU iPhone OS 16_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/16.0 Mobile/15E148 Safari/604.1"


def fetch_wechat_html(url):
    """使用 curl + iPhone UA 获取微信文章 HTML"""
    print(f"📡 尝试 curl + iPhone UA 获取: {url}")
    try:
        result = subprocess.run(
            ["curl", "-s", "-L", "-A", IPHONE_UA, url],
            capture_output=True, text=True, timeout=15
        )
        content = result.stdout
        if len(content) > 10000 and "环境异常" not in content:
            print(f"✅ curl 成功，获取 {len(content)} 字符")
            return content
        else:
            print("⚠️ curl 返回内容异常，尝试 Browser Use API 兜底...")
            return None
    except Exception as e:
        print(f"⚠️ curl 失败: {e}，尝试 Browser Use API 兜底...")
        return None


def fetch_wechat_browser_use(url):
    """使用 Browser Use API 兜底获取"""
    api_key = os.environ.get("BROWSER_USE_API_KEY")
    if not api_key:
        env_path = os.path.expanduser("~/.hermes/.env")
        if os.path.exists(env_path):
            with open(env_path, "r") as f:
                for line in f:
                    if line.startswith("BROWSER_USE_API_KEY="):
                        api_key = line.strip().split("=", 1)[1]
                        os.environ["BROWSER_USE_API_KEY"] = api_key
                        break
    
    if not api_key:
        print("❌ 无可用 API Key，无法使用 Browser Use")
        return None
    
    from browser_use_sdk import BrowserUse
    bu = BrowserUse()
    
    print("🌐 使用 Browser Use API 获取...")
    try:
        res = bu.run(
            task=f"Visit {url} and extract the full article text, title, and author. Return as JSON.",
            max_steps=20,
            vision=True,
            start_url=url
        )
        print("✅ Browser Use 完成")
        return res.output
    except Exception as e:
        print(f"❌ Browser Use 失败: {e}")
        return None


def extract_article(html_content):
    """从微信 HTML 中提取文章元数据和正文"""
    # 标题
    title = re.search(r'og:title" content="(.*?)"', html_content)
    title_text = html.unescape(title.group(1).strip()) if title else "未知标题"
    
    # 作者
    author = re.search(r'og:article:author" content="(.*?)"', html_content)
    author_text = html.unescape(author.group(1).strip()) if author else "未知作者"
    
    # 正文
    content = re.search(
        r'id="js_content"[^>]*>(.*?)</div>\s*(?:<script|<div class="rich_media_tool"|<div class="ct_mpda)',
        html_content, re.DOTALL
    )
    content_html = content.group(1) if content else ""
    
    md_content = clean_wechat_content(content_html)
    
    return {
        "title": title_text,
        "author": author_text,
        "url": "",
        "content": md_content
    }


def clean_wechat_content(html_content):
    """清洗微信HTML为Markdown格式"""
    c = html_content
    
    # 1. 代码块处理 - 必须最先处理
    def replace_code_block(m):
        code = m.group(1)
        code = re.sub(r'<br[^>]*>', '\n', code)
        code = re.sub(r'<span[^>]*>(.*?)</span>', r'\1', code)
        code = code.replace('&lt;', '◀LT▶').replace('&gt;', '◀GT▶').replace('&amp;', '◀AMP▶')
        code = re.sub(r'<[^>]+>', '', code)
        code = code.replace('◀LT▶', '<').replace('◀GT▶', '>').replace('◀AMP▶', '&')
        code = html.unescape(code)
        code = code.replace('\xa0', ' ')
        code = code.strip()
        if '\n' in code and len(code) > 20:
            return f'\n```\n{code}\n```\n'
        return f'`{code}`'
    
    c = re.sub(r'<code[^>]*>(.*?)</code>', replace_code_block, c, flags=re.DOTALL)
    
    # 2. 链接
    def replace_link(m):
        href = m.group(1)
        text = m.group(2)
        text = re.sub(r'<[^>]+>', '', text).strip()
        return f'[{text}]({href})'
    c = re.sub(r'<a[^>]*href="(.*?)"[^>]*>(.*?)</a>', replace_link, c)
    
    # 3. 图片
    def replace_img(m):
        src = m.group(1)
        return f'\n![图片]({src})\n'
    c = re.sub(r'<img[^>]*data-src="(.*?)"[^>]*>', replace_img, c)
    
    # 4. 标题
    c = re.sub(r'<h1[^>]*>(.*?)</h1>', r'\n# \1\n', c, flags=re.DOTALL)
    c = re.sub(r'<h2[^>]*>(.*?)</h2>', r'\n## \1\n', c, flags=re.DOTALL)
    c = re.sub(r'<h3[^>]*>(.*?)</h3>', r'\n### \1\n', c, flags=re.DOTALL)
    
    # 5. 粗体和斜体
    c = re.sub(r'<strong[^>]*>(.*?)</strong>', r'**\1**', c, flags=re.DOTALL)
    c = re.sub(r'<b[^>]*>(.*?)</b>', r'**\1**', c, flags=re.DOTALL)
    c = re.sub(r'<em[^>]*>(.*?)</em>', r'*\1*', c, flags=re.DOTALL)
    
    # 6. 引用块
    c = re.sub(r'<blockquote[^>]*>(.*?)</blockquote>',
               lambda m: '\n> ' + re.sub(r'<[^>]+>', '', m.group(1)).strip().replace('\n', '\n> ') + '\n',
               c, flags=re.DOTALL)
    
    # 7. 段落和换行
    c = re.sub(r'<(?:p|div|section)[^>]*>', '\n\n', c)
    c = re.sub(r'<br[^>]*>', '\n', c)
    
    # 8. 保护代码块，清理其他 HTML 标签
    code_blocks = []
    def save_code_block(m):
        code_blocks.append(m.group(0))
        return f'◀CODEBLOCK{len(code_blocks)-1}▶'
    c = re.sub(r'```[\s\S]*?```', save_code_block, c)
    c = re.sub(r'<[^>]+>', '', c)
    for i, block in enumerate(code_blocks):
        c = c.replace(f'◀CODEBLOCK{i}▶', block)
    
    # 9. HTML实体解码
    c = html.unescape(c)
    
    # 10. 清理多余空白
    c = re.sub(r'\n{3,}', '\n\n', c)
    c = c.strip()
    
    return c


def save_obsidian(article, output_path, url=""):
    """保存为 Obsidian 笔记格式"""
    md = f"""# {article['title']}

> 📅 **发布日期**: {article.get('publish_date', '未知')}
> 👤 **作者**: {article['author']}
> 🔗 **原文链接**: {url}
> 📥 **抓取时间**: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}

---

{article['content']}
"""
    os.makedirs(os.path.dirname(output_path) if os.path.dirname(output_path) else ".", exist_ok=True)
    with open(output_path, 'w', encoding='utf-8') as f:
        f.write(md)
    print(f"📄 已保存到: {output_path}")
    return output_path


def main():
    parser = argparse.ArgumentParser(description="微信公众号文章爬取工具")
    parser.add_argument("--url", type=str, help="文章 URL")
    parser.add_argument("--task", type=str, help="Browser Use 任务描述")
    parser.add_argument("--output", type=str, default="~/Downloads/wechat_output.md", help="输出文件路径")
    parser.add_argument("--format", type=str, choices=["json", "markdown", "obsidian"], default="obsidian", help="输出格式")
    parser.add_argument("--max-steps", type=int, default=20, help="Browser Use 最大步骤")
    
    args = parser.parse_args()
    args.output = os.path.expanduser(args.output)
    
    if args.url:
        # 模式1：直接抓取单篇文章
        html_content = fetch_wechat_html(args.url)
        if not html_content:
            html_content = fetch_wechat_browser_use(args.url)
        
        if not html_content:
            print("❌ 所有方法都失败")
            sys.exit(1)
        
        article = extract_article(html_content)
        article['url'] = args.url
        
        if args.format == "obsidian":
            save_obsidian(article, args.output, args.url)
        elif args.format == "json":
            with open(args.output, 'w', encoding='utf-8') as f:
                json.dump(article, f, ensure_ascii=False, indent=2)
            print(f"📄 已保存到: {args.output}")
        else:
            with open(args.output, 'w', encoding='utf-8') as f:
                f.write(f"# {article['title']}\n\n{article['content']}")
            print(f"📄 已保存到: {args.output}")
        
        print(f"\n🎉 抓取完成: {article['title']}")
        
    elif args.task:
        # 模式2：Browser Use 复杂任务
        print("⚠️ 此模式需要 BROWSER_USE_API_KEY")
        api_key = os.environ.get("BROWSER_USE_API_KEY")
        if not api_key:
            env_path = os.path.expanduser("~/.hermes/.env")
            if os.path.exists(env_path):
                with open(env_path, "r") as f:
                    for line in f:
                        if line.startswith("BROWSER_USE_API_KEY="):
                            api_key = line.strip().split("=", 1)[1]
                            os.environ["BROWSER_USE_API_KEY"] = api_key
                            break
        
        if not api_key:
            print("❌ 未设置 BROWSER_USE_API_KEY")
            sys.exit(1)
        
        from browser_use_sdk import BrowserUse
        bu = BrowserUse()
        result = bu.run(task=args.task, max_steps=args.max_steps, vision=True)
        
        with open(args.output, 'w', encoding='utf-8') as f:
            if isinstance(result, str):
                f.write(result)
            else:
                f.write(str(result))
        print(f"📄 已保存到: {args.output}")
        
    else:
        parser.print_help()
        sys.exit(1)


if __name__ == "__main__":
    main()
