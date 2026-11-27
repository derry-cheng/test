# 近邻电力文献与引言引述核验

核验日期：2026-11-27。核验对象为当前 `paper/references.bib` 中指定的十篇近邻研究，以及 `paper/main.tex` 引言和系统模型中的对应描述。本报告只记录核验结果和必要修改建议，不修改主稿。

## 核验结论与必要更正

十篇文献均有真实的出版社记录。当前条目的题名、作者次序、期刊、正式卷期年份和页码或文章编号与所核主源一致；已有的九个 DOI 均指向相应论文。`zhang2023receding` 目前只提供 IEEE 页面 URL，应补上 `doi = {10.1109/TSUSC.2022.3224668}`。其正式卷期为 2023 年，保留现有 `year = {2023}`。同理，Chen 的负荷建模论文、Li 的算电耦合论文、Han 的可调度容量论文和 Ye 的机会约束论文，正式卷期年份分别为 2021、2024、2026、2026；这些年份与其 DOI 中出现的 2020、2023、2025、2025 并不冲突。

引言中的正面内容概述均获得主源支持。最需要精确处理的是研究缺口的归纳：Cao 2022 已考虑批任务到达模式和作业依赖，Zhang 2023 明确提出包含逻辑约束的混合整数滚动时域调度。由此不能把这组前作整体描述为仅有连续负荷包络、尚未考虑个体任务执行。当前研究可以强调原始基线核验风险约束与实际返回任务决策之间的一致性；整数调度、空间迁移或标准风险度量本身已经有明确先例。

## 逐篇书目信息和内容核验

下列作者、题名与卷期信息均按当前 BibTeX 条目逐项比对。主源以出版社页面、作者上传预印本和作者所在机构的存档为准；Crossref 官方 DOI 注册记录用于交叉核对出版元数据。部分 IEEE 页面由其出版社搜索索引提供摘要内容，直接访问页面有脚本或访问限制。该部分结论用于核验书目信息和现稿明确的正面概述，不据此断言原论文不存在某个完整方法环节。Ye 2026 沿用本轮前期已核验的出版社记录，避免重复检索。

| 引用键 | 核对后的完整书目信息 | 主源与结论 |
|---|---|---|
| `cao2022flexibility` | Yujie Cao, Ming Cheng, Sufang Zhang, Hongju Mao, Peng Wang, Chao Li, Yihui Feng, Zhaohao Ding. **Data-Driven Flexibility Assessment for Internet Data Center Towards Periodic Batch Workloads**. *Applied Energy*, 324, 119665, 2022. DOI: `10.1016/j.apenergy.2022.119665`. | [出版社](https://www.sciencedirect.com/science/article/pii/S0306261922009631)。八名作者及次序、题名、年份、卷号、文章编号、DOI 均一致。 |
| `chen2021incentive` | Min Chen, Ciwei Gao, Mohammad Shahidehpour, Zuyi Li. **Incentive-Compatible Demand Response for Spatially Coupled Internet Data Centers in Electricity Markets**. *IEEE Transactions on Smart Grid*, 12(4), 3056–3069, 2021. DOI: `10.1109/TSG.2021.3053433`. | [IEEE 出版社](https://ieeexplore.ieee.org/document/9330574/)。四名作者及其余字段均一致。 |
| `zhang2020virtuallinks` | Weiqi Zhang, Line A. Roald, Andrew A. Chien, John R. Birge, Victor M. Zavala. **Flexibility From Networks of Data Centers: A Market Clearing Formulation With Virtual Links**. *Electric Power Systems Research*, 189, 106723, 2020. DOI: `10.1016/j.epsr.2020.106723`. | [出版社](https://www.sciencedirect.com/science/article/pii/S0378779620305265)、[NSF 论文存档](https://par.nsf.gov/servlets/purl/10188753)。五名作者及次序、题名、2020 年 12 月卷期和 DOI 均一致。 |
| `zhang2022remunerating` | Weiqi Zhang, Victor M. Zavala. **Remunerating Space–Time, Load-Shifting Flexibility From Data Centers in Electricity Markets**. *Applied Energy*, 326, 119930, 2022. DOI: `10.1016/j.apenergy.2022.119930`. | [出版社](https://www.sciencedirect.com/science/article/pii/S0306261922011874)、[作者出版目录](https://vzavala.github.io/ZavalaCV/publications/journal.html)。两名作者及其余字段均一致；BibTeX 的 `Space--Time` 正确表达连字符样式。 |
| `zhang2023receding` | Weiqi Zhang, Line A. Roald, Victor M. Zavala. **Exploring the Impacts of Power Grid Signals on Data Center Operations Using a Receding-Horizon Scheduling Model**. *IEEE Transactions on Sustainable Computing*, 8(2), 245–256, 2023. DOI: `10.1109/TSUSC.2022.3224668`. | [IEEE 出版记录](https://doi.org/10.1109/TSUSC.2022.3224668)、[作者预印本](https://arxiv.org/abs/2204.06654)、[Crossref 注册记录](https://api.crossref.org/works/10.1109%2FTSUSC.2022.3224668)。现有作者全名及次序由作者预印本确认；正式卷期由注册记录确认。唯一书目补全为 DOI。 |
| `cao2024nonwire` | Yujie Cao, Fang Cao, Yajing Wang, Jianxiao Wang, Lei Wu, Zhaohao Ding. **Managing Data Center Cluster as Non-Wire Alternative: A Case in Balancing Market**. *Applied Energy*, 360, 122769, 2024. DOI: `10.1016/j.apenergy.2024.122769`. | [出版社](https://www.sciencedirect.com/science/article/abs/pii/S0306261924001521)、[Stevens 作者机构记录](https://researchwith.stevens.edu/en/publications/managing-data-center-cluster-as-non-wire-alternative-a-case-in-ba/)、[北京大学机构记录](https://ir.pku.edu.cn/handle/20.500.11897/706421)。六名作者及其余字段均一致。 |
| `chen2021idccoupling` | Min Chen, Ciwei Gao, Mohammad Shahidehpour, Zuyi Li, Songsong Chen, Dezhi Li. **Internet Data Center Load Modeling for Demand Response Considering the Coupling of Multiple Regulation Methods**. *IEEE Transactions on Smart Grid*, 12(3), 2060–2076, 2021. DOI: `10.1109/TSG.2020.3048032`. | [IEEE 出版社](https://doi.org/10.1109/TSG.2020.3048032)。六名作者及次序、题名和页码一致；2020 年在线发表、2021 年正式卷期，现有年份正确。 |
| `li2024computation` | Chuyi Li, Kedi Zheng, Hongye Guo, Chongqing Kang, Qixin Chen. **Computation-Power Coupled Modeling for IDCs and Collaborative Optimization in ADNs**. *IEEE Transactions on Smart Grid*, 15(3), 2762–2775, 2024. DOI: `10.1109/TSG.2023.3321376`. | [IEEE 出版社](https://doi.org/10.1109/TSG.2023.3321376)。五名作者及次序、题名和页码一致；2023 年在线发表、2024 年正式卷期，现有年份正确。 |
| `han2026dispatchable` | Jianpei Han, Ershun Du, Bojun Du, Yaowang Li, Jingrong Guo, Ning Zhang, Chongqing Kang. **Evaluating the Dispatchable Capacity of Cross-Regional Data Center Clusters Toward Power System Operation**. *IEEE Transactions on Smart Grid*, 17(2), 1180–1193, 2026. DOI: `10.1109/TSG.2025.3623107`. | [IEEE 出版社](https://doi.org/10.1109/TSG.2025.3623107)、[Crossref 注册记录](https://api.crossref.org/works/10.1109%2FTSG.2025.3623107)。七名作者及其余字段均一致；2025 年在线发表、2026 年正式卷期，现有年份正确。 |
| `ye2026harvesting` | Yujian Ye, Ding Ma, Yizhi Wu, Heng Hu, Xi Zhang, Chuan Liu, Dezhi Xu. **Harvesting Spatial-Temporal Load Migration Flexibility of Data Centers: A Chance-Constrained Bi-Level Optimization Model With Endogenously Formed Risk-Reflective Locational Prices**. *Applied Energy*, 402, 126971, 2026. DOI: `10.1016/j.apenergy.2025.126971`. | [出版社](https://www.sciencedirect.com/science/article/pii/S0306261925017015)。沿用 `theory_revision.md` 的既有主源核验；七名作者及其余字段一致。正式卷期为 2026 年 1 月、402 卷 Part B。 |

## 引述与创新边界

| 文献 | 主源支持的具体内容 | 对当前引述的判断 |
|---|---|---|
| Cao 2022 | 根据工作负荷和能耗数据评估周期性批任务的时间转移灵活性，处理任务到达规律和作业依赖以避免不可行的调度估计。 | 引言的 “quantify batch flexibility” 准确。研究缺口不应暗示此文完全忽视任务约束。 |
| Li 2024 | 建立批任务和在线任务的计算功率耦合模型，进行工作负荷调度与主动配电网协同优化。 | 引言的 “coupling between computation and power” 及系统模型的算电耦合基础引述准确。 |
| Chen 2021 incentive | 建立包含数据中心的最优潮流，分析数据中心相关节点电价，并通过利益再分配机制实现激励相容性与收益充足性。 | 引言对 OPF 和激励相容利益分配的概述准确。该文的激励相容性质来自其明确机制，不能转移为本稿任务清单认证机制的博弈论结论。 |
| Zhang 2020 | 以虚拟链路把地理和时间维度的计算负荷迁移纳入市场出清。 | 虚拟链路和时空负荷转移的概述准确。 |
| Zhang 2022 | 通过空间和时间节点电价差补偿负荷转移，分析相关市场设计性质。 | 与 Zhang 2020 共同支持现稿的 “space–time load movement and its nodal compensation”。 |
| Zhang 2023 | 混合整数滚动时域调度包含作业逻辑约束，并使用未来作业到达与可用计算容量预测；分析电价、碳和需量信号。 | “accounts for future workload state” 准确，但可更具体写成未来任务和容量预测。个体任务的混合整数调度已有先例，应将本文技术区别落在核验风险约束与所返回执行决策的连接。 |
| Cao 2024 | 采用两层随机滚动时域控制协调数据中心集群的在线投标和工作负荷调度，在平衡市场中研究其非线路替代价值。 | “network-related flexibility services” 是受到支持的宽泛概述；若需提高具体性，可写 “balancing-market services as a non-wire alternative”。 |
| Chen 2021 coupling | 统一计算任务和服务器的负荷建模，考虑多种调节方式的耦合及时间、空间调节能力。 | 系统模型中关于工作负荷功率耦合和时间灵活性的基础引用准确。 |
| Han 2026 | 评估跨区域数据中心集群可调度容量，纳入时空工作负荷调度、数据传输约束，并以条件风险价值处理工作负荷不确定性带来的运行风险。 | 当前 “cross-regional dispatchable-capacity risk” 概述有据。传输约束和 CVaR 均应列为已有技术基础，而不能单独构成本文原创性。 |
| Ye 2026 | 以机会约束双层模型协调电力和计算系统，形成反映风险的节点价格，利用数据中心时空负荷迁移灵活性。 | 当前机会约束协调和风险电价的描述准确。当前证据支持其方法概述；本次核验不把摘要中未提及的结算步骤推断为论文完全未研究。 |

引言第 2 段目前从 “These models support feasible load envelopes” 过渡到连续松弛的任务不可执行性，容易让审稿人误读为对上述全部文献的共同缺陷判定。建议用以下文字替换该处三句，保持本文要解决的风险与执行一致性问题，同时准确承认已有调度工作：

> Workload-aware flexibility and power-coupled scheduling provide the physical foundation. A settlement contract additionally requires its baseline-verification bounds to hold on the individual task schedule returned for execution. For nonpreemptive tasks, an aggregate relaxation can allocate work across intervals or destinations that the task cannot use.

后续关于 “connect its verification loss, delivered service, and security value” 的定位与这些主源相容。支撑该定位的主要证据应继续是本文实际实现和实验中的共同任务清单、同一返回执行轨迹以及原始核验损失约束；此处文献核验只确认引述准确性，不为未经逐文对照的首创性断言背书。

### 编辑交接

必要的书目修改仅有 `zhang2023receding` 的 DOI 补全。必要的逻辑修改为调整上述负荷包络到任务执行的过渡措辞。其他九篇无需更改作者、题名、年份或 DOI。当前十篇均可保留，无需用不相关新文献替换，也无需为本次核验增加参考文献数量。

## 终稿整合记录

上述 DOI 已补入当前 BibTeX；引言关于已知任务调度与核验损失的一致性过渡也已采用核验后的措辞。上文“应补全”和“建议替换”记录的是核验时的发现，当前主稿已完成这两项修改。
