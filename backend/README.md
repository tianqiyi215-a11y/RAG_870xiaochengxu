# 870 生物化学刷题平台后端

后端基于杨荣武《生物化学原理》第 3 版答疑。使用 Python 3.10 在 Windows PowerShell 下运行。正式索引位于 `backend/chroma_db`。

## 安装与启动

在项目根目录打开 PowerShell，首次运行时执行：

```powershell
cd backend
py -3.10 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

如果首次升级 pip 时遇到 `SSLEOFError`，可从 [PyPI 的 pip 下载页](https://pypi.org/project/pip/#files) 获取兼容 Python 3.10 的 wheel，核对页面提供的 SHA-256 后，用虚拟环境的 Python 执行 `-m pip install --no-index <wheel 路径>`，再安装项目依赖。

已有 `.venv` 时可跳过创建环境。从 `backend` 目录启动：

```powershell
.\.venv\Scripts\python.exe -m uvicorn main:app --host 127.0.0.1 --port 8000 --reload
```

按 `Ctrl+C` 停止服务。如果 8000 端口已被占用，可修改 `--port`，并使用对应端口访问以下地址。

## 验证

- 打开 [健康检查](http://127.0.0.1:8000/health)，预期返回 HTTP 200 和 `{"status":"ok"}`。
- 打开 [Swagger UI](http://127.0.0.1:8000/docs)，展开 `GET /health`，点击 **Try it out** 和 **Execute**。页面通过 jsDelivr 加载 Swagger UI 的 JavaScript 和 CSS。
- 在另一个 PowerShell 窗口也可运行 `Invoke-RestMethod http://127.0.0.1:8000/health`。

## 配置

服务可直接使用默认配置。需要覆盖配置时，在 `backend` 中执行 `Copy-Item .env.example .env`，然后编辑 `.env`。同名进程环境变量优先。默认向量库持久化路径为 `backend/chroma_db`。

| 路径 | 用途 |
| --- | --- |
| `main.py` | 创建 FastAPI 应用并注册路由 |
| `app/api/` | HTTP 接口 |
| `app/core/` | 环境配置 |
| `app/services/` | 答疑编排、模型调用和出处校验 |
| `app/rag/` | 学习资料分块、向量索引和检索命令 |

## 本地资料检索

准备 UTF-8 编码的 `.txt` 或 `.md` 文件。以下命令在 `backend` 目录运行，将示例文件路径替换为实际资料的位置：

```powershell
.\.venv\Scripts\python.exe -m app.rag --persist-dir tmp/chroma-demo ingest ".\教材笔记.txt"
.\.venv\Scripts\python.exe -m app.rag --persist-dir tmp/chroma-demo search "pH 如何影响氨基酸的净电荷？" --limit 3
```

搜索返回文件名、片段编号、原文和余弦距离。距离越小，向量越接近。片段编号从 1 开始，对应分块顺序。同一路径的文件内容更新后，可再次运行 `ingest` 刷新索引。移动、改名或删除源文件后，如需清理旧索引，可用现有资料在新的持久化目录重建。

首次处理文本时，FastEmbed 会下载中文模型 `BAAI/bge-small-zh-v1.5` 的 ONNX 权重并缓存到 `backend/.model-cache`。文档向量化、存储和查询在本机执行。可在子命令前加 `--persist-dir tmp/chroma-demo` 来使用独立测试库，入库和查询命令使用同一个目录。DOCX 资料可先转为 UTF-8 文本。

首次下载需要能访问 Hugging Face，或者通过进程环境变量 `HF_ENDPOINT` 指定可访问的模型源。模型已缓存时，可将 `HF_HUB_OFFLINE` 设为 `1` 来验证离线检索。

### PDF 按页导入

安装可选依赖后，从 `backend` 运行以下命令。请按实际情况替换文件路径、PDF 页码范围和目录里的章节名。

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-ocr.txt
.\.venv\Scripts\python.exe -m app.rag --persist-dir tmp/chroma-demo ingest-pdf ".\教材.pdf" --pages 33 35 --chapter "第一章 氨基酸"
.\.venv\Scripts\python.exe -m app.rag --persist-dir tmp/chroma-demo search "什么是氨基酸的等电点？"
```

`--pages` 使用从 1 开始的 PDF 文件页序，包含起止两页。导入时优先提取文本层，扫描页使用本地 OCR。每个片段最多对应一页，查询会额外返回 `chapter`、`pdf_page`、可用的 PDF 页标签 `page_label` 以及提取方式 `extraction`。PDF 页标签可能与印刷页码不同，引用前以原页为准。重导同一文件的指定页只更新这些页的片段。导入结果中 `chunks: 0` 表示该页未提取到内容。公式、图表和上下标仍需回看原页。

如果扫描页的侧栏、图注或公式打乱了正文，可对照原页，把核对过的正文摘录保存为 UTF-8 文本，再按单页补入：

```powershell
.\.venv\Scripts\python.exe -m app.rag --persist-dir tmp/chroma-demo ingest-pdf ".\教材.pdf" --pages 33 33 --chapter "第一章 氨基酸" --reviewed-excerpt ".\校对摘录.txt"
```

校对摘录带有 `extraction: "reviewed_excerpt"`，并沿用原 PDF 的文件名、章节和页标签。同一 PDF 同一页再次补入摘录时，会更新该页的校对摘录。原来的 OCR 片段继续可检索。

### 建立或恢复整本教材索引

日常答疑可直接使用已建好的索引。重新构建时先停止使用该索引的 FastAPI 服务，在 `backend` 中运行：

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-ocr.txt
$book = 'E:/A_学习（硕士）/C_26届870考研辅导/课本/生物化学原理  第3版_杨荣武.pdf'
.\.venv\Scripts\python.exe -m app.rag extract-textbook $book --workers 6
.\.venv\Scripts\python.exe -m app.rag --persist-dir chroma_db build-textbook $book --seed-index tmp/textbook-sample/index
.\.venv\Scripts\python.exe -m app.rag --persist-dir chroma_db ingest-pdf $book --pages 45 45 --chapter "第二章 蛋白质的结构" --reviewed-excerpt tmp/textbook-sample/reviewed/pdf-045.txt
.\.venv\Scripts\python.exe -m app.rag --persist-dir chroma_db ingest-pdf $book --pages 111 111 --chapter "第四章 蛋白质的性质、分类及研究方法" --reviewed-excerpt textbook-excerpts/page-087.txt
.\.venv\Scripts\python.exe -m app.rag --persist-dir chroma_db ingest-pdf $book --pages 137 137 --chapter "第六章 核酸的结构与功能" --reviewed-excerpt tmp/textbook-sample/reviewed/pdf-137.txt
.\.venv\Scripts\python.exe -m app.rag --persist-dir chroma_db ingest-pdf $book --pages 494 494 --chapter "第三十三章 DNA 复制" --reviewed-excerpt tmp/textbook-sample/reviewed/pdf-494.txt
```

`extract-textbook` 用 PDF 的 SHA-256 建立逐页缓存，运行中断后重跑会跳过已写完的页。建议在索引前核对命令报告的缺页。正式索引覆盖 PDF 第 25–744 页，即印刷第 1–720 页。封面、目录和文件附页只保留提取缓存。章名来自核对后的 `textbook.json`。带数字课件标志的章节以当前 PDF 实际包含的文字为限。

`--seed-index` 把原有 OCR 片段及校对摘录复制到正式索引。样本索引不存在时，可以省略该参数构建 OCR 索引，再用手头保留的校对摘录补入。换书时，在新的索引目录使用匹配该 PDF 的 `--manifest`。目录文件记录教材哈希、总页数、正文页序偏移、最后一个印刷页码和各章起始页。

## 答疑接口验收

教材样本索引位于 `backend/tmp/textbook-sample/index`，包含 6 页 OCR 片段和 2 条校对摘录。以下用它验证原有模拟题：

```powershell
$env:CHROMA_PERSIST_DIR = 'tmp/textbook-sample/index'
.\.venv\Scripts\python.exe -m uvicorn main:app --host 127.0.0.1 --port 8000
```

打开 [Swagger UI](http://127.0.0.1:8000/docs)，展开 `POST /ask`，点击 **Try it out**。在请求体的 `question` 字段填入表中问题后点击 **Execute**。

| 问题 | 预期结果 |
| --- | --- |
| 什么是氨基酸的等电点，等电点时净电荷是多少？ | `answered`，PDF 33 / 印刷 9 |
| 蛋白质二级结构由什么作用稳定？ | `answered`，PDF 45 / 印刷 21 |
| α螺旋的主链氢键连接相隔几个残基？ | `answered`，PDF 46 / 印刷 22 |
| 氨基酸的净电荷为零时，该 pH 叫什么？ | 生成模式下 `answered`，PDF 33 / 印刷 9 |
| 三羧酸循环的限速酶有哪些？ | `insufficient_evidence`，出处为空 |
| 等电点如何影响氨基酸的体内运输速率？ | `insufficient_evidence`，出处为空 |
| 空字符串或仅有空白字符 | HTTP 422 |

响应中的 `mode: "mock"` 表示使用本地固定验收题和预设回答。只有检索到含有对应证据的片段才会返回回答，出处来自该片段。模拟模式目前支持表里的三道验收题，其他问题返回 `insufficient_evidence`。索引不可用时返回 HTTP 503。API 和资料导入命令都支持 `CHROMA_PERSIST_DIR`，相对路径以 `backend` 为基准。

### 运行本机生成模型

以下使用 llama.cpp 和 Qwen2.5 3B。运行文件和权重放在被 Git 忽略的 `backend/tmp/local-llm/`。[llama.cpp b12774 Windows CPU 版](https://github.com/ggml-org/llama.cpp/releases/tag/b12774) [Qwen2.5 3B Q4_K_M 权重](https://huggingface.co/Qwen/Qwen2.5-3B-Instruct-GGUF)

在第一个 PowerShell 窗口进入 `backend`，启动模型服务：

```powershell
.\tmp\local-llm\runtime\llama-server.exe --model .\tmp\local-llm\qwen2.5-3b-instruct-q4_k_m.gguf --alias qwen-local --ctx-size 4096 --threads 6 --parallel 1 --host 127.0.0.1 --port 18082 --no-ui
```

在第二个窗口也进入 `backend`，启动 FastAPI：

```powershell
$env:LLM_MODE = 'llm'
$env:LLM_BASE_URL = 'http://127.0.0.1:18082/v1'
$env:LLM_MODEL = 'qwen-local'
$env:CHROMA_PERSIST_DIR = 'chroma_db'
.\.venv\Scripts\python.exe -m uvicorn main:app --host 127.0.0.1 --port 8000
```

通过 Swagger UI 调用 `POST /ask`，请求体形如 `{"question":"酶的竞争性抑制对 Km 和 Vmax 有什么影响？"}`。响应中的 `mode: "llm"` 表示已启用真实模型。后端用真实索引片段复核结论，返回来源、章节、PDF 页码、页标签和 `citations[].evidence`。原文摘录无法逐字匹配时，依据是通过复核的索引片段。没有找到足以支持的片段时，返回 `insufficient_evidence`。模型连接失败或格式错误返回 HTTP 502，超时返回 HTTP 504。[本地 Swagger UI](http://127.0.0.1:8000/docs)

`LLM_BASE_URL` 填 API 基础地址，服务会拼接 `/chat/completions`。更换服务时需支持 Chat Completions 的 `json_schema` 响应格式，按服务要求填写 `LLM_API_KEY`。使用本机地址时，问题和教材片段在本机处理。配置远端地址后，请求会向该地址发送问题和检索片段。默认 `LLM_MODE=mock`。

### 运行回归与真题验收

保持本机模型服务运行。FastAPI 使用整本索引时，在另一个 PowerShell 窗口运行：

```powershell
.\.venv\Scripts\python.exe tests/evaluate_textbook.py --suite full --output tmp/qa-evaluation/full.json
```

原有六道题用 6 页样本复测。将 FastAPI 的 `CHROMA_PERSIST_DIR` 切换为 `tmp/textbook-sample/index` 并重启，再运行：

```powershell
.\.venv\Scripts\python.exe tests/evaluate_textbook.py --suite sample --output tmp/qa-evaluation/sample.json
```

脚本检查答疑状态、答案要点、出处范围及摘录。三羧酸循环在 6 页样本中应拒答，整本索引则用题库中的实际选择题验证该章节。详见 [验收记录](TEST_RESULTS.md)。

接口边界可以单独运行 `python -m unittest discover -s tests -p "test_*.py"`。该组测试使用模拟模型，覆盖页码、无效编号、依据复核、空问题和模型超时。

选择题的各选项可写在各自的一行，例如 `A. …`。后端将选项字母展开为实际选项内容再复核。判断题可用「判断下列说法是否正确」开头，并把待判断的说法放在下一行。每次生成最多使用四个候选片段，必要时用同一 PDF 页的相邻片段补足依据。相似度接近的人工校对摘录优先送审。

## 小程序答题页 AI 解析

使用上述本机生成模型和整本教材索引启动服务。开发者工具通过 `ragDevelopmentBaseUrl` 访问本机后端，默认是 `http://127.0.0.1:8000`，本地项目配置允许模拟器访问这个地址。体验版和正式版需要在小程序的 `miniprogram/config/appConfig.js` 中填写 `ragBaseUrl`，并为对应 HTTPS 域名配置小程序 request 合法域名。

`POST /explain` 接收 `question`、`type`、以选项键为索引的 `options`，以及题库标准答案键数组 `correct`。服务先在同一印刷页的摘录中匹配解释所用的原句和 2–3 个知识点，再让模型复核相关性和支持关系。对于按题给相对分子质量比较先后洗脱的凝胶过滤单选题，服务在检索到第 87 页校对摘录后，直接由题给数值和教材规则计算结论。复核通过后返回 `answered`、`answer`、`evidence.printed_page`、`evidence.text` 和 `knowledge_points`。找不到可核对印刷页的充分证据时返回 `insufficient_evidence`。本接口的模拟模式返回 `insufficient_evidence`。

### 导入补充资料

从 `backend` 目录运行以下命令。首先安装 `requirements-ocr.txt` 中的依赖。资料根目录下的相对文件名、PDF 哈希和校对过的印刷页映射见 `references.json`。

```powershell
.\.venv\Scripts\python.exe -m app.rag build-references 'E:/A_学习（硕士）/C_26届870考研辅导' --workers 4
```

两册扫描教材会先做逐页 OCR，讲义和知识汇总会直接提取文本层。逐页缓存位于 `tmp/textbook-ocr`，遇到中断可重复运行。补充资料默认写入独立的 `chroma_references`，目录可通过 `REFERENCE_PERSIST_DIR` 覆盖。使用不同目录时，导入与启动 API 须使用同一设置。可重复传入 `--document` 指定要导入的 PDF 文件名。导入完成后重启 API，使服务载入新目录或新资料。

答题页在原教材无法支持解释时查询补充资料。补充资料的知识点来自同一页的实际文本片段，模型复核这些片段是否支持题库答案和解释。来自补充资料的证据还会包含 `evidence.title`，用于显示书名或讲义名称。没有可靠页码映射的资料可以省略 `first_printed_page`。扫描公式、图表和没有文字层的插图仍需对照 PDF 原页。
