/**
 * @license
 * SPDX-License-Identifier: Apache-2.0
 */

import { AcademicRecord } from "./types";

export const PRELOADED_LITERATURE: AcademicRecord[] = [
  {
    id: "lit_1",
    title: "科学同行评审中大语言模型的对齐与评估",
    authors: "Chen et al.",
    year: 2023,
    journal: "自然机器智能 (Nature Machine Intelligence)",
    category: "LLM评估",
    status: "completed",
    size: "2.4 MB",
    relevance: 94,
    abstract: "大语言模型（LLM）在自动化科学论文同行评审中展现出显著潜力。本研究评估了在经过宪法级AI（Constitutional AI）对齐处理后的LLM在评审方法学缺陷、逻辑一致性及创新性方面的效能。实验结果表明，与基线未对齐模型相比，逻辑一致性检测能力提升了 40%。",
    keyFindings: [
      "宪法级对齐显著改善了模型评价学术文章时的建设性语调。",
      "模型发现方法论不一致性的召回率相较普通提示工程提高了 40%。",
      "人在回路（Human-in-the-Loop）可以有效纠正模型对极端少样本领域的偏见。"
    ]
  },
  {
    id: "lit_2",
    title: "AI 导致的学术思想同质化现象",
    authors: "Smith & Doe",
    year: 2024,
    journal: "信息计量学杂志 (Journal of Informetrics)",
    category: "AI伦理与生态",
    status: "completed",
    size: "1.8 MB",
    relevance: 88,
    abstract: "随着大语言模型（LLM）广泛应用在多阶段审稿和摘要改写中，我们发现一种被称为‘批评同质化’（Criticism Homogenization）的新兴现象。基于标准偏好对齐（RLHF/DPO）的模型，倾向于推荐和强化符合既定学术流派的范式，从而不自觉地边缘化了异端或跨学科的突破性学说。",
    keyFindings: [
      "经RLHF对齐的模型审稿时对革命性理论（Paradigm-shifting）的包容度降低 15%。",
      "自动评审生成的反馈用词与段落框架重合率高达 64%，形成同质化循环。",
      "推荐引入差异性偏好噪音（Diversity Noise）以平衡RLHF的保守倾向。"
    ]
  },
  {
    id: "lit_3",
    title: "复杂推理任务中的 DPO 与 RLHF 对比研究",
    authors: "Williams",
    year: 2023,
    journal: "arXiv 预印本",
    category: "强化学习与对齐",
    status: "completed",
    size: "3.1 MB",
    relevance: 82,
    abstract: "直接偏好优化（Direct Preference Optimization, DPO）作为一种无需训练奖励模型的对齐替代方案，其性能在代码生成与定理证明等硬性推理任务中获得了广泛验证。然而，在复杂的主观学术逻辑评估中，DPO 表现出对句式结构连贯性与权威词汇的过度偏好，往往掩盖了论文核心发现的事实新颖性。",
    keyFindings: [
      "DPO训练耗时比RLHF节省近 50%，但泛化熵值略有损失。",
      "模型审稿时易受高复杂度学术词汇（Buzzwords）的心理暗示，给予不匹配的高分评价。",
      "对齐模型必须配合细粒度的检索增强策略以防止事实幻觉。"
    ]
  },
  {
    id: "lit_4",
    title: "生成式人工智能编辑指南",
    authors: "国际医学期刊编辑委员会 (ICMJE)",
    year: 2024,
    journal: "ICMJE Official Documents",
    category: "学术伦理与偏好设置",
    status: "completed",
    size: "950 KB",
    relevance: 79,
    abstract: "ICMJE发布的关于人工智能辅助编写和评审的最新框架方案。该指南详细论述了同行评审中数据机密性的保护原则，严禁直接上传未发表的手稿至公共大语言模型API。任何大语言模型生成的审查报告，必须明示透明度标记，并由编辑团队进行实质性事实核验。",
    keyFindings: [
      "禁止向非企业私有化部署的大模型终端传输受版权保护或正在评议中的稿件。",
      "自动摘要需附带100%可追溯的实体定位映射表。",
      "违规隐藏AI辅助审查标签可被认定为学术失信行为。"
    ]
  },
  {
    id: "lit_5",
    title: "医学图像分析中的 Transformer：综述",
    authors: "Shamshad 等人",
    year: 2023,
    journal: "计算机医学影像与图形学 (Computerized Medical Imaging)",
    category: "计算机视觉",
    status: "completed",
    size: "4.2 MB",
    relevance: 98,
    abstract: "由于医学图像具有高度局部相关性且边界模糊，经典的卷积神经网络（CNN）常遭受感受野受限之苦。近年来视觉 Transformer（ViT）通过将图像分为不重叠补丁，并引入全局注意力流，实现了肿瘤、器官边界的超高精度分割，其表示具有极高的跨模态迁移灵活性。",
    keyFindings: [
      "自注意力机制相比深层CNN在3D器官边界分割上交并比（IoU）提升 8.5%。",
      "通过引入局部窗注意力（Swin）能极大缓解高像素图引起的二次方计算膨胀。",
      "模型可移植程度高，能与传统磁共振成像与CT扫描的物理先验完美结合。"
    ]
  },
  {
    id: "lit_6",
    title: "计算机视觉的自监督学习",
    authors: "Jing & Tian",
    year: 2021,
    journal: "IEEE 模式分析与机器智能汇刊 (IEEE TPAMI)",
    category: "计算机视觉",
    status: "completed",
    size: "5.0 MB",
    relevance: 95,
    abstract: "无监督与自监督对比学习大幅降低了学术物理世界对于高昂人工标注标签的依赖。通过最大化同一图像两个受剪裁副本（Views）之间的互信息表征，自注意力编码器能够学到极为强健、抗遮挡、抗噪的语义先验特征。",
    keyFindings: [
      "自监督预训练相比完全监督微调在长尾罕见分类分布中准确率优势明显。",
      "注意力掩码可视化显示自监督机制重点关注前景实体的拓扑对称而非纹理特征。",
      "在大规模非标数据集（ImageNet-1K/21K）中表现优异。"
    ]
  },
  {
    id: "lit_7",
    title: "注意力机制就是你需要的一切",
    authors: "Vaswani et al.",
    year: 2017,
    journal: "神经信息处理系统大会 (NeurIPS)",
    category: "强化学习与对齐",
    status: "completed",
    size: "1.2 MB",
    relevance: 92,
    abstract: "开创性的注意力模型架构设计。Vaswani 等人指出，循环与卷积网络都不是序列转录的必要元素，缩放点积自注意力（Scaled Dot-Product Self-Attention）能够在对齐效率与远程衰减建模上建立压倒性优势，极大简化了网络拓扑结构，是当今所有大语言模型的底层基石。",
    keyFindings: [
      "自注意力解决了长时间跨度梯度的消失与爆炸难题。",
      "模型支持极高性能的异构数据块并行并发并行训练。",
      "引出的Q（查询）、K（键）、V（值）矩阵对换可被用于泛化多模态交互。"
    ]
  },
  {
    id: "lit_8",
    title: "大语言模型的检索增强生成 (RAG) 技术前沿",
    authors: "Zhao et al.",
    year: 2024,
    journal: "ACM 计算调查 (ACM Computing Surveys)",
    category: "LLM评估",
    status: "completed",
    size: "2.8 MB",
    relevance: 90,
    abstract: "检索增强生成（RAG）填补了大模型知识库的时间差与幻觉漏洞。本文综述了近年来在查询改写、多重路径相关度匹配、向量嵌套、多阶段粗筛-精筛重排，以及将参考来源整合到生成上下文的各种可解释策略，为学术搜索提供了一份高保真的实施框架。",
    keyFindings: [
      "主动重排检索（Reranking）可控制大模型因无关分块信息干扰引起的幻觉问题。",
      "集成结构化知识图谱的 Graph-RAG 能理解长程概念依存关系达 80% 的广度。",
      "设计多路径多视角的问题演进重写能使匹配检索覆盖率攀升 25%。"
    ]
  }
];

export const MOCK_LOGS = [
  "Initializing OCR Engine using layout structural analysis... [OK]",
  "Establishing secure worker backend process for document scanning...",
  "Loading localized embedding dictionaries (dimension: 1536)... [OK]",
  "Ready to receive uploaded documents. Supported formats: .pdf, .epub, .xml",
  "Vector index status: ACTIVE | Database items: 8 primary academic models",
  "Scheduler synchronized. Webhook listening on active synced services."
];
