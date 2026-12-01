# 870 生物化学刷题小程序功能清单与 RAG 讨论基线

复核日期 2026-11-28（蓝白 UI 与黑猫插画改版后）

当前小程序注册了 13 个页面，另外有 1 个未注册的 WebDAV 设置页。核心链路是本地 JSON 题库导入、按科目和章节刷题、错题与收藏、学习记录管理。答题由题库答案在本地判分，作答后展示题库原有解析。现有网络请求用于 WebDAV，项目源码内尚无 RAG 检索、模型调用或 AI 答疑入口。规划状态依据工作区内的项目开发说明和 README，当前工作区未找到独立正式 PRD。[页面注册](miniprogram/app.json) · [项目开发说明](project-development.json) · [README](README.md)

## 1. 页面完成度

“可达”表示已注册并可从当前页面入口进入。“模拟通过”表示在 Node 中模拟微信 API 执行了对应页面处理函数，覆盖情况见下表和验证范围。

| 页面 | 完成度 | 当前功能和证据 |
| --- | --- | --- |
| 首页 `home` | 可达，部分文档功能缺失 | 考试倒计时、今日与累计做题量、累计正确率，进入顺序、错题、收藏及我的。入口、日期设置联动和统计数据已模拟。签到与学习天数无界面。 [脚本](miniprogram/pages/home/home.js) · [模板](miniprogram/pages/home/home.wxml) |
| 科目与章节 `subjectList` | 可达，业务已实现 | 同一页承接三种练习模式，展示科目与章节题量、完成量和进度，可按科目或章节进入答题。已模拟加载顺序练习列表。 [源码](miniprogram/pages/subjectList/subjectList.js) |
| 答题 `practice` | 可达，核心业务模拟通过 | 按范围生成题池并定位首道未完成题。单选与判断点选即判，多选支持取消选择并手动提交。已有上一题、下一题、答题卡筛选与跳题、题库原解析、收藏、备注、移出错题、移入回收站。回收站专用查看路径存在缺陷。 [源码](miniprogram/pages/practice/practice.js) |
| 我的 `mine` | 可达，导航页 | 通往学习设置、题库管理、学习记录管理、回收站。 [源码](miniprogram/pages/mine/mine.js) |
| 题库管理 `bankManage` | 可达，导航页 | 通往题库导入、科目排序和本地题库包列表。 [源码](miniprogram/pages/bankManage/bankManage.js) |
| 题库导入 `bankImport` | 可达，核心业务模拟通过 | 文件、剪贴板导入，校验、预览、可选合并学习记录、同 `bankId` 覆盖／另存／取消。可复制 JSON 模板、字段说明、AI 制题提示词。 [源码](miniprogram/pages/bankImport/bankImport.js) |
| 科目排序 `subjectOrder` | 可达，业务已实现 | 上移、下移、启用、停用、恢复默认，至少保留一个启用科目。 [源码](miniprogram/pages/subjectOrder/subjectOrder.js) |
| 本地题库包列表 `localBankList` | 可达，核心业务模拟通过 | 查看列表和详情，复制含当前学习记录的单库 JSON，删除前展示影响范围并清理关联记录。「WebDAV 备份与恢复」跳转至已接入的备份页。 [脚本](miniprogram/pages/localBankList/localBankList.js) · [模板](miniprogram/pages/localBankList/localBankList.wxml) |
| 本地题库详情 `localBankDetail` | 可达，核心业务模拟通过 | 查看题库、科目、章节、学习记录摘要，支持重命名、复制 JSON、确认删除。已模拟重命名，复制和删除使用列表入口验证。 [源码](miniprogram/pages/localBankDetail/localBankDetail.js) |
| `localBankExport` | 可达，实际为 WebDAV | 配置保存、连接测试、全部本地题库的手动合并备份、按文件名恢复，可选择是否恢复学习记录及合并或覆盖。模拟网络的连接、上传、恢复已通过，真实服务待联调。 [脚本](miniprogram/pages/localBankExport/localBankExport.js) · [模板](miniprogram/pages/localBankExport/localBankExport.wxml) |
| 学习设置 `studySettings` | 可达，模拟通过 | 保存考试日期，首页使用同一份设置。 [源码](miniprogram/pages/studySettings/studySettings.js) |
| 题库回收站 `recycleBin` | 可达，恢复与删除模拟通过 | 按科目筛选、勾选、批量操作。单题和批量恢复／彻底删除已验证。「查看题目」打开空页。 [回收站](miniprogram/pages/recycleBin/recycleBin.js) · [答题页](miniprogram/pages/practice/practice.js#L197) |
| 学习记录管理 `recordManage` | 可达，业务已实现 | 按全部、科目或章节清理三种练习进度、错题记录、收藏记录。已模拟按科目清空顺序进度。 [源码](miniprogram/pages/recordManage/recordManage.js) |
| `webdavSettings` | 未注册 | 目录内有页面、备份文件选择和自动备份设置代码。当前路由未接入该页。 [页面](miniprogram/pages/webdavSettings/webdavSettings.js) · [页面注册](miniprogram/app.json) |

## 2. 当前可作为改版基线的功能

| 主流程 | 需要保留的行为 |
| --- | --- |
| 导入 → 练习 | 文件或剪贴板 → 校验与预览 → 确认保存 → 按科目、章节进入练习。三个模式分别保存进度，优先定位首道未完成题，全做完时从第一题打开。 [导入](miniprogram/pages/bankImport/bankImport.js#L205) · [题池](miniprogram/pages/practice/practice.js#L135) |
| 答题 → 复盘 | 答错自动记入错题，做对后仍保留，直到手动移出。收藏由星标独立维护，收藏练习中取消收藏会退出当前题池。备注按题保存。答题卡筛选为全部、已做、未做、错题、收藏。 [做题记录](miniprogram/utils/recordStore.js#L222) · [答题交互](miniprogram/pages/practice/practice.js#L281) |
| 删除 → 恢复 | 移入回收站后从顺序、错题题池消失，已收藏题仍可从收藏进入。恢复后重新参与练习。彻底删除会清理关联答题、错题、收藏、备注和三类进度，用 `hard_deleted` 标记继续屏蔽题目。 [题池规则](miniprogram/utils/quizProgress.js#L21) · [删除记录](miniprogram/utils/recordStore.js#L506) |
| 题库及学习数据管理 | 单库复制 JSON 会附上当前题目的学习记录。本地题库删除与学习记录清理均有确认流程。按范围清空练习进度时保留题库本体。 [题库列表](miniprogram/pages/localBankList/localBankList.js#L120) · [记录清理](miniprogram/pages/recordManage/recordManage.js) |

## 3. 未接通的功能与已复现缺陷

| 功能 | 代码现状 |
| --- | --- |
| 多选题库打包导出 | 旧文档中的「题库打包导出」入口现已标为「WebDAV 备份与恢复」。按所选 `bankId` 合并 JSON 的函数已实现，当前可达流程是 WebDAV 备份全部题库。单库可以复制 JSON，多选本地导出还没有操作界面。 [入口](miniprogram/pages/localBankList/localBankList.wxml#L9) · [合包](miniprogram/utils/bankPackageExportStore.js#L214) |
| 每日签到、学习天数 | `study.js` 已有签到写入和天数计算，当前首页未绑定签到操作，也不渲染学习天数。现行首页统计为今日做题、累计做题、累计正确率。 [统计与签到](miniprogram/utils/study.js#L69) · [首页模板](miniprogram/pages/home/home.wxml) |
| 回收站查看 | 「查看题目」会传入 `mode=recycleView` 和 `questionId`。答题页的公共载入方法再次按普通练习规则过滤回收站题，已复现打开「暂无题目」。单题／批量恢复与彻底删除仍可执行。 [入口](miniprogram/pages/recycleBin/recycleBin.js#L247) · [查看逻辑](miniprogram/pages/practice/practice.js#L99) · [载入逻辑](miniprogram/pages/practice/practice.js#L197) |
| 相同题目 ID 的跨库记录 | 两份北化 870 样本分别有 674、354 道，均通过现有校验，使用相同 `bankId`，重叠 354 个题目 ID。「另存」只改题库 ID；题目合并及学习记录仍按题目 ID。已复现同时保留两份后，删除其中一份会清掉另一份重叠题的学习记录。 [另存逻辑](miniprogram/pages/bankImport/bankImport.js#L93) · [题池合并](miniprogram/utils/questionStore.js#L210) · [删库逻辑](miniprogram/pages/localBankList/localBankList.js#L147) |
| 首页统计口径 | 提交时按答题次数累加，删题／删库后按仍有记录的题目 ID 和该题最后一次作答重算。已复现重复作答后统计下降，以及合并导入答题记录后首页统计未同步更新。 [提交统计](miniprogram/utils/recordStore.js#L222) · [重算](miniprogram/utils/recordStore.js#L445) · [合并导入](miniprogram/utils/recordStore.js#L612) |

## 4. 原规划的未交付项

| 规划项 | 当前交付状态 |
| --- | --- |
| WebDAV 手动备份与恢复 | 已有可达页和请求、校验、保存逻辑。在模拟网络中跑通，真实服务待联调。 |
| WebDAV 备份文件选择 | 文件列表与选择器代码在未注册的 `webdavSettings`。可达页面要求手填文件名。 |
| WebDAV 自动备份 | 有到期判断和执行函数。`app.js` 没有接入启动执行，当前不会自动备份。 |
| WebDAV 恢复前预览及冲突处理 | 当前先确认、再下载校验、直接保存。未接入导入页的内容预览和同 `bankId` 覆盖／另存／取消流程。覆盖学习记录会替换全局记录映射，涉及其他题库数据。 |
| AI 解释 | 现有答题页展示题库自带解析，导入页提供制题提示词。规划中的实时 AI 按钮、云函数模型调用和对话式解释未实现。 |
| 微信登录 | 未发现登录入口、身份流程或用户数据隔离。 |
| 云数据库保存与恢复 | 未发现云数据库配置和题库、进度、错题、收藏、备注的云端读写实现。 |
| 多设备同步 | 未发现自动同步链路。WebDAV 手动备份与恢复是当前可达的数据迁移方式。 |

旧规划写有「AI 解释」，RAG 的资料范围、检索方式、引用格式和具体接入方案仍待确定。规划及接入证据见 [延期功能](project-development.json#L516) · [启动逻辑](miniprogram/app.js#L3) · [WebDAV 自动备份](miniprogram/utils/webdavBackupService.js#L79) · [可达页恢复逻辑](miniprogram/pages/localBankExport/localBankExport.js#L375)。

## 5. UI 改版需保留的代码与数据兼容性

| 改版保护对象 | 保留要求 |
| --- | --- |
| 页面路由、参数和事件 | 保持首页启动和已接通的跳转。沿用 `mode=sequence/wrong/favorite/recycleView`、`subjectId`、`chapterId`、`questionId`、`bankId` 的含义；调整 WXML 时同步保持事件处理函数及 `data-*` 参数。列表与首页返回后通过 `onShow` 刷新。 [路由](miniprogram/app.json) · [练习入口](miniprogram/pages/subjectList/subjectList.js#L127) · [答题初始化](miniprogram/pages/practice/practice.js#L71) |
| 题库格式与本地存储 | 复用 JSON 归一化、校验、冲突处理和文件优先、缓存回退。兼容 `quiz_bank_package` 1.0.0、`bankInfo.bankId`、题目 ID、`subjects/chapters/questions/records`、`question_banks/`、`quiz_local_bank_index`、`quiz_local_bank_package_*` 及旧版仅含 `filePath` 的索引。 [校验](miniprogram/utils/importValidator.js) · [存储](miniprogram/utils/localBankStore.js) · [配置](miniprogram/config/appConfig.js) |
| 题池和学习记录 | 复用 `questionStore.js`、`quizProgress.js`、`recordStore.js`，保持排序、判分、练习模式隔离、删除状态、统计及 `quiz_*` 存储键兼容。题目身份改动需要单独处理已有记录迁移。 [题库读取](miniprogram/utils/questionStore.js) · [练习进度](miniprogram/utils/quizProgress.js) · [记录键](miniprogram/utils/recordStore.js#L1) |
| 用户设置与空库行为 | 保留 `quiz_subject_config`、`quiz_user_settings`、`quiz_study_stats` 及现存签到记录键的兼容性。继续通过同一工具处理当日统计和考试日期迁移。空库当前配置可回退到示例题。 [科目设置](miniprogram/utils/subjectStore.js) · [学习设置](miniprogram/utils/study.js) · [空库配置](miniprogram/config/appConfig.js) |
| 导出与 WebDAV | 保留单库导出的当前记录快照、合包逻辑、已接入的手动备份与恢复，以及原有 `quiz_webdav_config` 配置兼容。恢复界面的选择必须准确对应合并、全局覆盖及仅恢复题库的实际行为。 [合包](miniprogram/utils/bankPackageExportStore.js) · [WebDAV 客户端](miniprogram/utils/webdavClient.js) · [配置](miniprogram/utils/webdavStore.js) |

## 6. 与 GPT 讨论 RAG 所需的代码与数据

| 讨论对象 | 当前代码和数据 |
| --- | --- |
| 答题页的接入位置 | `practice.js` 已把当前题设为页面的 `question`，包含题干、题型、选项、标准答案、原解析和科目章节信息。`practice.wxml` 在提交后显示判分结果及「解析」，解析为空时提示「题库未提供解析」。当前 AI 模块可讨论的入口就在这段现有交互旁。 [当前题](miniprogram/pages/practice/practice.js#L197) · [提交](miniprogram/pages/practice/practice.js#L390) · [解析区](miniprogram/pages/practice/practice.wxml#L116) |
| 题库格式 | `quiz_bank_package` 1.0.0，顶层包含 `bankInfo`、`subjects`、`chapters`、`questions` 和 `records`。两份北化样本的题目字段一致，包含 `id`、`subjectId`、`chapterId`、`questionNo`、`type`、`question`、`options`、`answer`、`analysis`。样本没有来源页码、可引用片段或知识点标签字段。 [题库模板](miniprogram/data/bankPackageTemplate.js) · [题目归一化](miniprogram/utils/questionStore.js#L180) |
| 题库重复 | 两份样本的 `bankId` 相同，354 条重叠题的题干在忽略空白后相同，答案键也相同。当前应用按题目 ID 合并题池，学习记录同样按题目 ID 保存。RAG 侧如何标识资料版本和题目、如何去重，需结合这一行为单独讨论。 [合并逻辑](miniprogram/utils/questionStore.js#L210) · [冲突另存](miniprogram/pages/bankImport/bankImport.js#L93) |
| 判分和用户数据 | `recordStore.js` 在本地把用户选择与标准答案比对，独立保存错题、收藏、备注、回收站和进度。讨论 RAG 时需明确生成解释与原解析的展示关系，哪些题目字段需发给服务端，以及作答历史和备注是否始终只留在本机。 [判分与写入](miniprogram/utils/recordStore.js#L222) |
| 服务端与凭据 | 当前工作区仅有小程序代码和导入样本。唯一的 `wx.request` 位于 WebDAV 客户端。现有 AI 规划要求模型 API Key 留在服务端。部署形态、调用鉴权、频率和成本限制均待定。 [网络请求](miniprogram/utils/webdavClient.js#L66) · [启动与 AI 规划](miniprogram/app.js#L3) |

### 两份本地样本的覆盖情况

| 文件 | 总题量 | 单选 | 判断 | 多选 | 解析字段为空 |
| --- | ---: | ---: | ---: | ---: | ---: |
| 北化870生物化学真题_2008-2024.json | 674 | 500 | 171 | 3 | 156 |
| 北化870生物化学真题_客观题_按年.json | 354 | 180 | 171 | 3 | 156 |

两个样本均通过项目现有导入校验。题量与解析空值来自逐条读取 JSON，答案准确性、解析质量和可用于知识库的资料授权仍需另行确认。可引用的教材、讲义或原题材料需要明确来源与版本，现有题库字段不足以生成对应页码引用。

### 可直接发给 GPT 的问题

> 我有一个微信小程序，现有 13 个可达页面。它支持离线 JSON 导入、按科目章节刷题、单选／多选／判断本地判分、错题、收藏和备注。作答后展示题库自带解析。当前没有 AI 按钮、模型服务、检索索引、登录或云数据库。两份题库分别有 674、354 道，较小的一份 354 道全部和较大的一份重叠，两份各有 156 道缺少解析。题目字段没有页码和知识点标签。
>
> 请基于这份清单，帮我比较两种首版范围：只为当前题提供有出处的补充解释，或同时支持追问和相关真题检索。请具体说明题库与补充资料如何去重和索引，题目与引用如何映射，小程序和服务端分别承担什么，调用失败或没有可靠来源时怎么显示，以及怎样验收正确性、引用可核对性、延迟和成本。已有本地判分、错题规则和题库格式继续兼容，模型密钥放服务端。请把需要我决定的事项单独列出。

## 验证范围

本次复跑了 13 个注册页面的 WXML、WXSS 编译，检查了 34 个 JavaScript 文件语法、路由与 14 个页面目录的 WXML 事件绑定。Node 模拟验证覆盖题库导入及冲突处理、三种题型、错题收藏、回收站恢复和删除、题库管理与 WebDAV 请求。两份题库样本均通过代码校验。改版时已在微信开发者工具中预览部分主要页面，真实 WebDAV 服务和真机交互仍待验证。本次更新仅修改此清单。
