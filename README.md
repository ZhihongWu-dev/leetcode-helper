# LeetCode DeepSeek 学习 Agent

一个浏览器扩展与本地 Agent 组合的算法学习助手。扩展读取当前题目和编辑器代码，DeepSeek API 由本地 Python 服务调用；题目、代码快照、聊天记录和复习计划都保存在本地 SQLite 数据库中。

## 当前功能

- 新题辅导：从 L1 到 L4 逐级提示，默认不直接给完整代码
- 错题复盘：保留题目、初始思路、对话和提示等级
- 间隔复习：按回忆评分安排 1、2、4 或 7 天后的复习
- 今日复习：只展示已经到期的题目
- 本地存储：数据默认位于 `data/leetcode_agent.db`
- 浏览器保存：在 LeetCode 或牛客题目页一键保存当前代码快照
- 进度判断：让 DeepSeek 判断已经写到哪里，并只给下一步提示

## 配置 DeepSeek

1. 把 `.env.example` 复制为 `.env`。
2. 将 `DEEPSEEK_API_KEY` 改成你的 API Key。
3. 默认模型是 `deepseek-v4-flash`；如有需要可修改模型名称和 Base URL。

`.env` 已加入 `.gitignore`，不要把 API Key 提交到 Git。

## 安装 Chrome/Edge 扩展

1. Chrome 打开 `chrome://extensions`；Edge 打开 `edge://extensions`。
2. 打开右上角“开发者模式”。
3. 点击“加载已解压的扩展程序”。
4. 选择本项目下的 `browser-extension` 文件夹。

扩展支持：

- `leetcode.com`
- `leetcode.cn`
- `www.nowcoder.com`

## 启动浏览器本地服务

推荐方式：双击项目根目录的 `start-helper.vbs`。服务会隐藏在后台运行，不需要打开 VS Code 或保留终端窗口。

开发和排错时，也可以在终端运行：

```powershell
cd "C:\VS_workspace\Leetcode helper"
python agent.py --serve
```

然后打开一道题，点击浏览器工具栏中的 LeetCode Helper：

1. 点击“保存该题与当前代码”。
2. 保存成功后可点击“判断我写到哪里了”。
3. 每次保存都会新增代码快照，不会覆盖历史快照。

从 0.2.0 开始，支持的网站右下角会直接显示渐变色圆形 `L` 按钮。点击后可以在题目页面内：

- 保存当前进度
- 判断写到哪里
- 请求下一层分级提示

更新本地扩展代码后，请打开 `chrome://extensions/`，在 LeetCode Helper 卡片上点击刷新按钮，然后刷新题目页面。

## 启动命令行版本

在这个目录打开终端：

```powershell
python agent.py
```

检查环境但不进入交互界面：

```powershell
python agent.py --check
```

## 对话命令

- `/hint`：将提示提升一级，最高 L4
- `/schedule`：把当前题安排到明天复习
- `/done`：结束当前对话并返回菜单
- `/help`：显示帮助

## 运行测试

```powershell
python -m unittest discover -s tests -v
```

本项目只使用 Python 标准库，不需要安装额外依赖。
