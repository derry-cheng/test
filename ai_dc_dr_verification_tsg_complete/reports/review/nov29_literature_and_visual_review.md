# 文献、投稿格式与方法图核查

核查日期：2026-11-29。对象为 `derry-cheng/test` 当前主稿及其两张方法图。未改动主稿正文、方法公式和实验数据。

## 已完成修改

两张方法图保留原有画布尺寸、蓝色—绿色—金色对应关系与 Nimbus Roman 字体，继续由可编辑 PowerPoint 生成同源 PDF 和 PNG。图 1 将原来的模块内文字清单改成有方向的输入、处理和输出关系，增加九个可编辑组件图标。任务信息与门控状态进入基线校准及原始风险预算，执行模块返回同一任务集合的功率轨迹，电网模块沿完整事件与恢复周期计算增量价值并执行计量结算。文字经过重新排版，未缩小正文的字号来容纳内容。

图 2 增加释放时刻、原始截止时刻、传输区间和资源保留区间。运行时长决定功率轨迹，GPU 容量约束覆盖完整保留区间，两者在图中使用不同宽度表达。示意任务的无事件执行区间为 [2,5)，资源保留到 6；选定站点的执行区间为 [5,8)，资源保留到截止时刻 9；传输在 [3,5) 完成。该图用于解释变量关系，不作为实验数据。

`samsi2021supercloud` 补全 DOI `10.1109/HPEC49654.2021.9622850`，依据 MIT 数据集作者维护的官方仓库给出的 BibTeX。`wang2022baseline` 补全 DOI `10.1109/TSG.2021.3137098`，依据 Crossref 正式注册记录核对题名、卷期和页码。参考文献条目总数保持 35，未加入与研究问题联系薄弱的条目。

## 图件验证

图 1 包含 68 个原生形状和 48 条原生连接线，图 2 包含 64 个原生形状和 12 条原生连接线；两份 PPTX 均不含栅格图片形状。所有文字、方框、图标和连接线可以独立编辑。两份文件均通过包结构、单页尺寸、字体、标题适配与 Artifact Tool 导入检查，检查返回零条格式问题和零条警告。PDF 使用 LibreOffice 从同份 PPTX 转出，PDF 中实际嵌入的字体为 Nimbus Roman；PNG 由该 PDF 渲染。完成两次逐图视觉复核，修正第一轮自动换行造成的标题与副标题重叠。

图 1 画布为 1200 × 440 CSS 像素，图 2 为 640 × 340。保持原尺寸，避免新增绘图挤压论文版面。验证结果和文件摘要记录在 `reports/reproducibility/nov29_figure_validation.json`。本次没有声称已在原生 Microsoft PowerPoint 中打开验证。

建议图 2 caption 明确：`Scenario runtime determines power, whereas capacity remains reserved through the accepted release limit.` 对应正文的情景运行时长和容量保留上界。全文数值、符号与最终编译由主稿整合环节再次核对。

## 期刊要求与相关研究核验

IEEE PES 当前官方要求 TSG 首次投稿不超过 10 页，页数包含参考文献等内容；官方摘要要求为 150–200 词、单段。检查时主稿 PDF 为 10 页，摘要按词匹配统计为 191 词，满足官方范围。关键词应按字母顺序排列。官方采用单盲审稿，现有 `Anonymous Authors` 仍需以确认的作者、单位和联系信息替换，作者身份信息不根据其他项目推断。

TSG 将需求响应、智能计量、网络物理系统等技术问题列入范围，同时将一般经济、定价与市场机制问题列为范围外。因此本文的定位应紧扣需求响应执行、功率与资源约束、风险传递及可复核电网安全检查。空间价格和结算文献用于界定已有基础及对照，文中技术新意由任务级一致性及相关证据承担。

2024 年 Li 等的算电耦合建模、2024 年 Cao 等的数据中心集群平衡服务、2026 年 Han 等的跨区域可调容量与运行风险、2026 年 Ye 等的机会约束协调及风险价格已在稿内引用。相关作者、题名、正式卷期年份与 DOI 经当前出版社、作者或机构来源复核，没有必要再重复添加同类条目。Cao 2022 已考虑周期批任务及任务依赖，Zhang 2023 已提出混合整数滚动调度；任务整数化、迁移和标准风险量本身不能作为本文独有的方法依据。本文现有的核验损失与返回执行决策连接这一定位更具体，需由对应公式与同约束对照支撑。

IEA 当前报告的 2025 年 485 TWh 与 2030 年约 950 TWh 数据已核实，现引言数值可保留。数据来源是全球数据中心用电，不应改称单独的 AI 训练用电。

## 可复核主源

| 核验对象 | 主源 |
|---|---|
| TSG 首投页数、期刊范围、单盲规则 | https://ieee-pes.org/publications/transactions-on-smart-grid/ |
| 摘要、关键词与标准格式 | https://ieee-pes.org/publications/authors-kit/preparation-of-a-formatted-technical-work/ |
| IEA 2026 数据中心用电数据 | https://www.iea.org/reports/key-questions-on-energy-and-ai/executive-summary |
| MIT Supercloud DOI 和数据描述 | https://github.com/MIT-AI-Accelerator/MIT-Supercloud-Dataset/blob/main/README.md |
| MIT 数据访问和推荐引用 | https://dcc.mit.edu/data/ |
| Wang 2022 DOI 正式记录 | https://api.crossref.org/works/10.1109/TSG.2021.3137098 |
| Cao 2022 | https://www.sciencedirect.com/science/article/pii/S0306261922009631 |
| Li 2024 | https://doi.org/10.1109/TSG.2023.3321376 |
| Han 2026 | https://doi.org/10.1109/TSG.2025.3623107 |
| Ye 2026 | https://www.sciencedirect.com/science/article/pii/S0306261925017015 |
| PGLib 的作者记录与原始报告 | https://www.coffrin.com/publication/pglib-opf/ |

IEEE 与 Elsevier 的部分直接页面对工具访问有限制；可检索到的出版社索引和已有主源记录支撑元数据核验。没有将访问受限误报为文献不存在，也没有根据摘要未出现某项机制推断全文缺失该机制。
