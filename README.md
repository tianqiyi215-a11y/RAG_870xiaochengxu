# RAG_870xiaochengxu

面向北京化工大学 870 生物化学考研的微信刷题小程序。题库、判分和学习记录保存在本地。连接 RAG（检索增强生成）后端后，可在提交答案后查看带教材或补充资料出处的 AI 解析。

## 功能

| 功能 | 说明 |
| --- | --- |
| 分科目与章节练习 | 支持单选、多选、判断，提供顺序练习、错题重练、收藏练习和答题卡 |
| 本地题库管理 | 从文件或剪贴板导入 JSON，支持校验预览、题库管理、单库导出和回收站 |
| 学习记录 | 保存答题进度、错题、收藏和题目备注，首页展示考试倒计时和学习统计 |
| AI 解析 | 答题后可查询后端。证据充分时展示解释、原文摘录、可用页码及相关知识点 |
| WebDAV | 支持手动备份与恢复本地题库，可选择是否恢复学习记录 |

## 快速开始

### 1. 导入微信小程序

1. 在微信开发者工具中选择「导入项目」，项目目录选 `wx_shuati_xiaochengxu/`。
2. 选择自己的小程序 AppID。若工具提示缺少 `project.config.json`，可在该目录创建以下配置，并将 `appid` 替换为自己的 AppID。

   ```json
   {
     "appid": "YOUR_APP_ID",
     "compileType": "miniprogram",
     "miniprogramRoot": "miniprogram/"
   }
   ```

3. 编译后，打开「我的 → 题库管理 → 导入题库」，选择 JSON 文件或粘贴 JSON，预览后确认导入。题库、练习和本地判分可独立使用。

### 2. 启动 RAG 后端

在项目根目录打开 Windows PowerShell。以下命令使用 Python 3.10。

```powershell
Set-Location backend
py -3.10 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m uvicorn main:app --host 127.0.0.1 --port 8000
```

启动后可检查服务状态，也可在 Swagger UI 中试用接口。 [健康检查](http://127.0.0.1:8000/health) · [Swagger UI](http://127.0.0.1:8000/docs)

### 3. 配置答题页 AI 解析

1. 在 `backend/` 中将 `.env.example` 复制为 `.env`，设置 `LLM_MODE=llm`、`LLM_BASE_URL` 和 `LLM_MODEL`。模型服务要求鉴权时，填写 `LLM_API_KEY`。
2. 准备教材或补充资料，按后端说明提取文本、构建 Chroma 索引，然后重启服务。向量索引由本地资料构建。 [后端运行与索引说明](backend/README.md)
3. 开发版默认请求 `http://127.0.0.1:8000`。本机联调时，可在微信开发者工具中关闭合法域名校验。体验版和正式版需在 `appConfig.js` 中设置 `ragBaseUrl`，并将后端 HTTPS 域名配置为小程序的 request 合法域名。 [小程序配置](wx_shuati_xiaochengxu/miniprogram/config/appConfig.js)

后端默认使用 `mock` 模式，适合检查服务与请求流程。`/explain` 在模拟模式下返回 `insufficient_evidence`。生成有出处的解析需要模型服务和可检索的资料索引。

## RAG 流程

1. **入库**。通过命令行导入 UTF-8 文本或 PDF。PDF 优先提取文本层，扫描页可使用本地 OCR。文档分块后由 FastEmbed 向量化并写入 Chroma。
2. **检索**。收到题目后，从教材索引检索相关片段。教材依据不足时，题目解析可以继续检索补充资料。
3. **生成与复核**。结合检索片段生成解释并复核依据。证据充分时返回原文、知识点及可用页码。证据不足时返回 `insufficient_evidence`。

| 接口 | 用途 |
| --- | --- |
| `GET /health` | 检查服务状态 |
| `POST /ask` | 提交自然语言问题，获取教材答疑和出处 |
| `POST /explain` | 提交题干、题型、选项和标准答案，获取答题页 AI 解析 |

## 题库文件

| 文件 | 内容 |
| --- | --- |
| `北化870生物化学真题_2008-2024.json` | 2008–2024 年题库，共 674 题 |
| `北化870生物化学真题_客观题_按年.json` | 按年份整理的客观题，共 354 题 |

两份题库有重叠题目，导入时可任选其一。部分解析仍需与原资料核对。 [题库目录](题库导入/) · [解析待核对清单](题库导入/北化870解析待核对清单.md)

## 项目结构

```text
RAG_870xiaochengxu/
├── wx_shuati_xiaochengxu/   微信小程序源码与使用说明
│   └── miniprogram/        页面、题库处理、本地存储和后端配置
├── backend/                Python / FastAPI 后端
│   ├── app/api/            健康检查、教材答疑和题目解析
│   ├── app/rag/            文档处理、索引与检索
│   ├── app/services/       答疑编排、模型调用与出处复核
│   └── tests/              后端测试与验收脚本
└── 题库导入/                JSON 题库、历史备份和校对清单
```

更多细节见 [小程序使用说明](wx_shuati_xiaochengxu/README.md) · [后端验收记录](backend/TEST_RESULTS.md)。
