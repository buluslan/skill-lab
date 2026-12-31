# bulus lan的Skill Lab

从业务一线，到企业AI落地。待过大平台，也在自己做生意。

你好，我是 **bulus lan**（Blue）。曾任职于京东电商、腾讯广告，现在是一名亚马逊美区卖家，也为跨境企业提供 AI 落地咨询与实战内训。同时，我是公众号 **「新西楼.AI」** 的作者，也是 **「MBG 跨境AI实战圈」** 的发起人。

这里汇总我开发维护的 18 个跨境电商 AI Skill。其中 4 个开源项目可直接获取使用；其余 14 个进阶 Skill 面向「MBG 跨境AI实战圈」会员开放。

[个人官网](https://mbgai.vip/) · [了解 MBG 跨境AI实战圈](https://my.feishu.cn/wiki/WNi0wh3mIiOLhzkCLFPcwUr9nrg) · [飞书 Skill Lab](https://my.feishu.cn/wiki/FV87w7QTVi29Qyk3KiIch2kxnxb) · [会员统一申请](#本人统一申请) · [企业合作咨询](https://mbgai.vip/#contact)

![](assets/skill-lab-banner.png)

[![Version](https://img.shields.io/badge/version-0.1.2-black.svg)](CHANGELOG.md) [![Python 3.9+](https://img.shields.io/badge/python-3.9+-blue.svg)](https://www.python.org/downloads/) [![License: All rights reserved](https://img.shields.io/badge/license-All%20rights%20reserved-lightgrey.svg)](LICENSE)

## 项目简介

**bulus Skill Lab** 是由 **buluslan（公众号：新西楼.AI）** 研发的跨境电商 AI 工具导航与安装助手。

你可以直接描述任务，例如「我想找出买家对产品最不满意的地方」。助手会读取同一版本的工具介绍和安装目录，推荐匹配的 Skill，说明所需资料和访问条件。你确认安装后，它才会核对仓库与版本，下载完整工具包。公开工具可匿名获取，会员工具需要你本人的 GitHub 账号已有对应仓库的读取权限。

这是通用的 Agent 指令集，适用于 Codex、Claude Code、Cursor 等支持读取 Skill 指令的环境。自动查询和安装还需要本地命令及文件访问能力、Python 3.9 或更高版本；读取会员仓库需要在执行安装的环境中用本人账号登录 GitHub CLI。

### 从仓库链接安装入口

把 `https://github.com/buluslan/skill-lab` 发给 Agent，并说明“安装这个 Skill”。Agent 先读取本仓库 `SKILL.md`，确认宿主的 Skill 目录与同名副本，按宿主规则安装完整包；不要只复制 README。已有同名内容须保留并核对，不静默覆盖。本入口的安装不要求入会或 GitHub 登录，也不自动安装表中的 18 个业务工具。

安装后可以说“介绍工具库”“推荐适合我的免费工具”或“安装 Listing Doctor”。Agent 主动读取目录、解释功能并在明确安装指令内完成预览与安装；只有需要本人登录或遇到实际冲突时停下。仅介绍不会自动申请会员或安装工具。

### 本人统一申请

已是有效会员、尚未取得权限时，对 Agent 说“协助我申请会员工具权限”。Agent 使用本包正式客户端协助推进，不把你送到旧表，也不要求你手填命令参数。流程是 `membership login` → `owner` → `code` → 本人发送并确认绑定 → `confirm --confirm-own-binding` → `submit` → `status`；每个动作都通过 `python3 <本包>/scripts/skill_lab.py membership <动作>` 调用。详细操作与续办见 [本人申请指引](references/membership-flow.md)。

正式服务固定为 `https://members.mbgai.vip`，这是客户端服务地址，不是另一个填表入口。GitHub 与星球授权、个人信息输入、向 **MBG 会员服务助手** 发送绑定指令及确认绑定、接受 GitHub 邀请，均由本人操作。Agent 不读取私密状态文件、不代授权、不索取验证码或 Token。

申请沿用有效资格、72 小时及三方唯一性规则；只有核验通过的新申请自动进入正式 2 群，已入跳过，满员或不确定结果转人工，不批量补发。短期会话过期使用同一账号、同一状态目录 `login` 续办原申请。正式入口曾完成服务验收；本次客户端改动已随 0.1.2 正式发布，真人授权、核验、接受邀请和私库读取不因服务验收而视为完成。

## 开箱即用：4 个开源 Skill

以下项目源码公开，无需加入社群即可在支持的 AI Agent 环境中配置使用。

| 项目 | 核心用途与主要输出 | 仓库入口 |
|---|---|---|
| **电商 AI 做图** `gpt-image2-ecommerce` | 按场景生成白底图、场景图、A+ 与卖点图提示词；内置 39 个场景模板与风格预检，输出提示词包或成图。 | [查看仓库](https://github.com/buluslan/gpt-image2-ecommerce) |
| **Listing Doctor** `amazon-listing-doctor` | 检查文案质量、搜索意图与买家问答缺口，输出诊断清单与优化优先级，不直接重写整篇文案。 | [查看仓库](https://github.com/buluslan/amazon-listing-doctor) |
| **Seedance 视频脚本** `seedance-video-script` | 将产品卖点与现有素材整理成分镜脚本和提示词时序，输出分镜指令，不直接渲染视频成品。 | [查看仓库](https://github.com/buluslan/seedance-video-script) |
| **亚马逊运营全流程** `bulus-amazon-skill` | 提供 13 套业务提示词，串联选品体检、趋势验证、竞品拆解、词库、Listing、作图规划、广告体检与日常复盘。 | [查看仓库](https://github.com/buluslan/bulus-amazon-skill) |

## 会员专享：14 个进阶 Skill

以下项目面向实战圈会员开放。入会核验后，可获得对应 GitHub 私有仓库的读取与版本更新权限。表中加入链接供尚未入会者使用；已有权限者直接让 Agent 按工具代码预览并安装，无需再次入会或申请。

| 业务环节 | Skill 名称与代码 | 核心用途与主要输出 | 获取方式 |
|---|---|---|---|
| **市场与选品** | **选品罗盘** `bulus-amz-product-scout` | 串联市场容量、搜索趋势、细分需求与竞品拆解，输出带数据依据的选品方向。 | [加入实战圈](https://wx.zsxq.com/group/28882111881811) |
| **竞品研究** | **亚马逊竞品狙击手** `amazon-competitor-radar` | 从流量词重叠圈定候选池，按价格带、使用场景、核心卖点筛选真正值得对标的产品。 | [加入实战圈](https://wx.zsxq.com/group/28882111881811) |
| **竞品研究** | **电商竞品分析** `ecommerce-competitor-analyzer` | 从文案、视觉、买家评价与市场位置拆解竞品，梳理差异化切入点。 | [加入实战圈](https://wx.zsxq.com/group/28882111881811) |
| **竞品监控** | **竞品哨兵** `bulus-amz-competitor-monitor` | 站内跟踪重点竞品的价格、优惠券、BSR 排名与 Listing 调整，站外查找并核验公开促销帖和推广线索；对照历史记录梳理关键变化，交付监控报告与累计 CSV，并可按授权推送群摘要。 | [加入实战圈](https://wx.zsxq.com/group/28882111881811) |
| **用户洞察** | **评论 VOC 深度分析** `review-analyzer-skill` | 逐条打标买家真实评论，提炼使用场景、核心诉求与痛点，交付标签数据与看板。 | [加入实战圈](https://wx.zsxq.com/group/28882111881811) |
| **产品开发** | **电商产品设计专家** `bulus-product-designer` | 把已确定的产品改进方向整理为设计简报，经确认后制作结构、拆装或工作过程的交互演示，交付 HTML 与可重建源码。 | [加入实战圈](https://wx.zsxq.com/group/28882111881811) |
| **关键词与流量** | **亚马逊关键词策略** `amazon-keyword-strategy` | 从 ASIN 或词表构建词库，区分主攻、截流与否定词，给出匹配与广告结构建议，不改动广告账户。 | [加入实战圈](https://wx.zsxq.com/group/28882111881811) |
| **广告诊断** | **亚马逊广告诊断** `bulus-amazon-ads-doctor` | 核对报表时间、币种与归因，结合 ACOS、产品 TCOS 与经营条件排查异常花费。 | [加入实战圈](https://wx.zsxq.com/group/28882111881811) |
| **经营分析** | **亚马逊店铺CFO** `bulus-amz-business-analysis` | 联查销售、广告、费用与成本，结合库存和资金情景梳理经营变化；按资料条件开展退货及索赔预核查，交付经营诊断报告、行动建议与可回查证据。 | [加入实战圈](https://wx.zsxq.com/group/28882111881811) |
| **内容拓展** | **亚马逊爆品转 TK 探索** `tk-content-fit` | 交叉验证商品需求、视频演示、内容竞争与达人资源，输出内容方向与最小测试计划。 | [加入实战圈](https://wx.zsxq.com/group/28882111881811) |
| **流程自动化** | **n8n Goal Loop** `n8n-goal-loop` | 把自动化需求梳理为包含数据流、容错与验收标准的规范指令，仅输出开发目标。 | [加入实战圈](https://wx.zsxq.com/group/28882111881811) |
| **流程自动化** | **n8n 转 Skill** `n8n-to-skill` | 理解现有 n8n 工作流业务逻辑，重写为可由 Agent 独立实现的专用 Skill。 | [加入实战圈](https://wx.zsxq.com/group/28882111881811) |
| **资产沉淀** | **知识库智能管家** `bulus-wiki-manager` | 把零散的业务资料与 SOP 整理为可检索、有版本记录的知识库，支持增量查验。 | [加入实战圈](https://wx.zsxq.com/group/28882111881811) |
| **智能体治理** | **Skill 体检大师** `bulus-skill-auditor` | 检查提示词过长、规则冲突和冗余问题，给出具体的瘦身和修改建议。 | [加入实战圈](https://wx.zsxq.com/group/28882111881811) |

### 加入 MBG 跨境AI实战圈获取会员权限

加入社群与开通工具权限是两个步骤：先由本人加入实战圈，再由正式客户端提交本人申请，沿原审核规则核验。收到邀请后必须由本人接受；异常或满员转人工处理。

- **加入社群**：[查看飞书详细权益介绍](https://my.feishu.cn/wiki/WNi0wh3mIiOLhzkCLFPcwUr9nrg) · [电脑端访问知识星球](https://wx.zsxq.com/group/28882111881811) · [手机端访问知识星球](https://wx.zsxq.com/mweb/views/topic/topic.html?group_id=28882111881811)
- **已是会员申请权限**：让 Agent 按 [本人统一申请](#本人统一申请) 协助；已有申请先查状态或续办，已有私库权限直接安装。

<img src="https://mbgai.vip/media/media/qr/community.png" width="260" />

<details>
<summary><strong>会员权限申请与运行须知（点击展开）</strong></summary>

1. **本人申请与绑定**：Agent 按正式客户端推进；本人完成 GitHub 授权、星球编号和完整昵称输入、星球归属验证、飞书绑定。无 GitHub 账号时由本人在 [GitHub](https://github.com/signup) 注册。旧表、Beta 票据或管理员身份均不用于新申请。
2. **资格核验与续办**：本人确认绑定后提交；等待既定 72 小时及审核结果。用 `membership status` 查原申请，不重复提交、不换账号重开。失败不能推断为无会籍；保留原申请，按状态处理或交人工。
3. **接受邀请与安装**：本人在 GitHub 接受 [mbgai-members](https://github.com/mbgai-members) 的邀请。Agent 再以安装环境中本人已授权的 GitHub 身份只读验证目标库并安装完整包；收到邀请、已登录或状态成功都不能替代真实私库读取。参照目标包的 `MEMBER-INSTALL.md`（若有）准备环境。切勿提供密码、短信验证码或个人 Token。
4. **到期与环境边界**：会员到期后，仓库在线访问与后续更新权限中止，此前已下载到本地的文件不会被删除。各 Skill 按项目文档准备运行环境、模型和数据，第三方费用自理，缺少数据输入时不捏造事实。开源项目与第三方引用的已有许可证继续有效，私库交付权限不撤销历史开源许可。
</details>

这是评论分析 Skill 生成的公开样例看板：

![](assets/voc-preview.jpg)

## 实战圈里，除了 Skill 还有什么

**MBG 跨境AI实战圈** 聚焦跨境电商业务中的 AI 实操应用。除了持续更新自研 Skill，社群还提供日常答疑、实操资料与同行交流：

- **微信交流群与答疑**：专属微信群与知识星球提问，由我直接解答业务疑问。交流内容包括提示词调优、模型适配、自动化工作流搭建与 Agent 编排。

![](assets/community-chat-preview.jpg)

[查看完整聊天：工作台搭建](assets/workbench-discussion.png) · [查看完整聊天：工具协同](assets/workflow-tools-discussion.png)

- **知识星球与飞书知识库**：星球持续发布 AI 行业资讯与新工具动态。飞书知识库系统沉淀实操教程，包括海外模型订阅、Codex 与 Claude Code 部署、电商图片与带货视频生成、Agent 辅助开发 n8n 工作流等；同时归档了《跨境AI从0到1白皮书》、亚马逊卖家大学课程社群整理版以及线下茶话会纪要。完整知识库经会员核验后开通。

![](assets/knowledge-preview.jpg)

- **常用工具采购支持**：对接卖家精灵、达人精灵、SIF 关键词、Sorftime 等工具的采购福利与大模型接入渠道，具体以社群通知为准。
- **线下闭门交流**：组织面对面的业务卡点与实操复盘，深圳场已举办，后续场次看社群通知。

![](assets/community-scenes.jpg)

## 企业服务：面向跨境团队的 AI 落地合作

社群主要面向个人卖家与实操者自我提升。当企业需要针对自身业务流程、团队协作或特定需求进行深度改造时，我们提供单独约定的商业服务。各项服务可根据需求独立开展或组合推进。

| 服务方向 | 适用问题 | 工作重点 | 交付方向 |
|---|---|---|---|
| **AI 咨询与组织诊断** | 明确适合优先落地的业务环节 | 现状诊断、场景优先级评估 | AI 升级诊断报告与分步落地规划 |
| **企业级 AI 内训** | 团队缺乏岗位任务规范操作 | 选品、Listing、作图、广告实训共创 | 团队实战操作方法与现场实训成果 |
| **AI 化改造升级陪跑** | 流程推进受阻，需要持续磨合 | 流程试点推进、团队导入辅导 | 试点推进结果与下一阶段优化建议 |
| **定制开发与 FDE** | 现成工具无法满足特有业务逻辑 | 业务需求适配、开发集成与联调 | 专属 AI 工具或业务智能体 |

![](assets/training-scenes.jpg)

[在官网查看企业服务详情](https://mbgai.vip/#services) · [预约企业合作沟通](https://mbgai.vip/#contact)

## 持续阅读与合作联系

公众号 **「新西楼.AI」** 持续分享业务实操、AI 实践与商业思考。如需探讨企业内训、咨询或定制开发，欢迎通过官网或微信沟通。

![](assets/contact-entries.jpg)

- **个人官网**：[mbgai.vip](https://mbgai.vip/)
- **GitHub 个人主页**：[github.com/buluslan](https://github.com/buluslan)
- **商务咨询**：[mbgai.vip/#contact](https://mbgai.vip/#contact)

---

本页内容用于说明当前各工具与服务的基本功能与获取途径；具体版本状态、运行依赖与社群安排以对应交付说明与最新通知为准。
