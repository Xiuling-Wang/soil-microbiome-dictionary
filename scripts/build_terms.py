#!/usr/bin/env python3
"""Build the soil microbial ecology dictionary data from local source context.

The catalog is curated, while source counts are scanned from the user's local
Academia project and Zotero storage filenames. This avoids inventing terms from
thin air and keeps the dictionary reproducible.
"""

from __future__ import annotations

import argparse
import hashlib
import html
import json
import os
import re
import unicodedata
import urllib.parse
import urllib.request
import zipfile
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Iterable


ACADEMIA_ROOT = Path("/Users/xwang/Academia")
ZOTERO_ROOT = Path("/Users/xwang/Zotero/storage")
EXTRA_TERMS_PATH = Path("data/extra_terms.psv")
DEFINITION_OVERRIDES_PATH = Path("data/definitions_v2.psv")
RESEARCH_TERMS_PATH = Path("data/research_terms_v2.psv")
DEFAULT_SKIP_DIRS = {
    ".git",
    ".venv",
    "__MACOSX",
    "00_Archive",
    "archive",
    "analysis",
    "data",
    "dist",
    "docs",
    "Figures",
    "figures",
    "final_outputs",
    "revision_out",
    "submission_figures",
    "Supplementary_Figures",
    "supplementary_support_tables",
    "supporting_analysis_tables",
    "word_render_v01",
    "word_render_v02",
}


# Keep one visible entry for true synonyms while retaining the removed wording
# as a search/source alias. Related but scientifically distinct concepts stay.
EXCLUDED_SYNONYMS = {
    "internal transcribed spacer",
    "mobile genetic elements",
    "extracellular polysaccharide",
    "flagella",
    "Bray-Curtis",
    "centered log-ratio",
    "UniFrac",
    "keystone taxa",
    "root exudate",
    "clay mineral",
    "Acidobacteria",
    "Gemmatimonadetes",
    "anaerobic ammonium oxidation",
    "Firmicutes",
    "Bacteroidetes",
    "complete ammonia oxidizer",
    "plant growth-promoting rhizobacteria",
    "Nullarbor",
    "water-holding capacity",
    "additive log-ratio transformation",
    "compositionality",
    "Shannon diversity",
    "Simpson diversity",
    "PCR amplification",
    "pedogenesis",
    "Eh",
    "salinity",
    "wilting point",
    "microbial carbon use efficiency",
    "nitrate ammonification",
    "dissimilatory sulfate reduction",
    "deep biosphere",
    "degree",
    "osmolyte",
    "osmoprotectant",
}


EXTRA_ALIASES = {
    "ITS": ("internal transcribed spacer",),
    "mobile genetic element": ("mobile genetic elements",),
    "exopolysaccharide": ("extracellular polysaccharide",),
    "flagellum": ("flagella",),
    "Bray-Curtis dissimilarity": ("Bray-Curtis", "Bray Curtis distance"),
    "centered log-ratio transformation": ("centered log-ratio", "CLR transformation", "CLR"),
    "UniFrac distance": ("UniFrac",),
    "keystone taxon": ("keystone taxa",),
    "root exudates": ("root exudate",),
    "water holding capacity": ("water-holding capacity", "water retention capacity"),
    "ALR transformation": ("additive log-ratio transformation",),
    "compositional data": ("compositionality",),
    "Shannon index": ("Shannon diversity",),
    "Simpson index": ("Simpson diversity",),
    "polymerase chain reaction": ("PCR amplification",),
    "pedogenic development": ("pedogenesis",),
    "redox potential": ("Eh",),
    "soil salinity": ("salinity",),
    "permanent wilting point": ("wilting point",),
    "CUE": ("microbial carbon use efficiency",),
    "DNRA": ("nitrate ammonification",),
    "sulfate reduction": ("dissimilatory sulfate reduction",),
    "subsurface biosphere": ("deep biosphere",),
    "degree centrality": ("degree",),
    "compatible solute": ("osmolyte", "osmoprotectant"),
    "clay minerals": ("clay mineral",),
    "Acidobacteriota": ("Acidobacteria",),
    "Gemmatimonadota": ("Gemmatimonadetes",),
    "anammox": ("anaerobic ammonium oxidation",),
    "Bacillota": ("Firmicutes",),
    "Bacteroidota": ("Bacteroidetes",),
    "comammox": ("complete ammonia oxidizer", "complete ammonia oxidation"),
    "PGPR": ("plant growth-promoting rhizobacteria",),
    "Chilean Coastal Cordillera": ("Chilean Coastal Range",),
    "QIIME 2": ("QIIME", "QIIME2"),
    "GTDB-Tk": ("Genome Taxonomy Database Toolkit", "GTDB toolkit"),
    "antibiotic resistance genes": ("ARG", "ARGs"),
    "TMM normalization": ("TMM",),
    "short-range-order minerals": ("SRO",),
    "dithionite-citrate-bicarbonate extraction": ("DCB",),
}


TERM_RENAMES = {
    "Chilean Coastal Range": ("Chilean Coastal Cordillera", "智利海岸山脉"),
}


TERM_METADATA_OVERRIDES = {
    "Bacillota": {"zh": "芽孢杆菌门（传统名：厚壁菌门）"},
    "Bacteroidota": {"zh": "拟杆菌门（传统名：Bacteroidetes）"},
    "Chilean Coastal Cordillera": {"importance": 5},
    "clay minerals": {"category": "Soil mineralogy"},
}


ALIAS_REMOVALS = {
    "eggNOG": {"eggNOG-mapper"},
    "methane monooxygenase": {"methane oxidation"},
    "LDA Effect Size": {"LEfSe"},
    "UniFrac distance": {"weighted UniFrac", "unweighted UniFrac"},
    "blank control": {"extraction blank"},
    "amplicon variant table": {"feature table"},
    "sequencing batch": {"batch effect"},
    "Glomeromycota": {"arbuscular mycorrhizal fungi"},
    "arbuscular mycorrhiza": {"arbuscular mycorrhizal fungi"},
    "ectomycorrhiza": {"ectomycorrhizal fungi"},
    "electron acceptor": {"terminal electron acceptor"},
}


# Web Speech engines frequently collapse uppercase strings into words or
# numbers. These overrides cover common names that researchers pronounce as
# words; every other primary abbreviation is spelled one character at a time.
PRONUNCIATION_OVERRIDES = {
    "COG": "cog",
    "DADA2": "dada two",
    "DNA-SIP": "D. N. A. S. I. P.",
    "DRAM": "dram",
    "GTDB-Tk": "G. T. D. B. toolkit",
    "KEGG orthology": "keg orthology",
    "MAGs": "mags",
    "MIMAG": "my mag",
    "PERMANOVA": "per manova",
    "PERMDISP": "perm disp",
    "PFAM": "P fam",
    "QIIME 2": "chime two",
}


@dataclass(frozen=True)
class Term:
    term: str
    zh: str
    category: str
    importance: int
    definition: str
    context: str
    note: str
    aliases: tuple[str, ...] = ()
    related: tuple[str, ...] = ()


CATEGORY_DESCRIPTIONS = {
    "DNA pools": "DNA 来源与保存状态相关术语，重点是区分胞内、胞外、遗留和总环境 DNA 信号。",
    "Omics": "组学层面的术语，说明数据类型、信息边界和能支持的生物学解释。",
    "Functional annotation": "功能注释框架或数据库术语，连接基因序列与可能的功能解释。",
    "Functional genes": "功能基因、酶和细胞结构相关术语；DNA 中的检出通常表示编码潜力，而不是过程速率。",
    "Statistics": "统计与多变量分析术语，用来说明数据结构、效应大小和不确定性。",
    "Ecology": "微生物生态学概念，帮助解释群落结构、互作和生态位。",
    "Soil environment": "土壤环境梯度或生态背景术语，常作为群落变化的解释轴。",
    "Soil chemistry": "土壤化学性质术语，常作为养分、矿物、盐分或氧化还原条件的代理变量。",
    "Soil physics": "土壤物理性质术语，影响水分、氧气扩散、根系和微生物栖息空间。",
    "Soil mineralogy": "土壤矿物和母质相关术语，连接成土过程、元素循环和 DNA/有机质保存。",
    "Taxa": "微生物分类单元术语，用来描述群落组成，但不能单独证明功能或活性。",
    "Functional guilds": "按代谢或生态功能划分的微生物类群术语。",
    "Microbial guilds": "按生态策略、营养方式或宿主关系划分的微生物类群术语。",
    "Biogeochemical functions": "生物地球化学过程术语，在 DNA 数据中应表述为功能潜力或编码能力。",
    "Sequencing workflow": "实验、测序与生物信息流程术语，影响数据质量、偏倚和结果可解释性。",
    "Databases": "数据库和分类/功能注释资源术语，结果会随版本和注释体系变化。",
    "Study system": "与你的研究地点、样带、环境梯度或生态系统背景相关的术语。",
}


STATISTIC_OVERRIDES = {
    "Mantel test": {
        "plainExplanation": "Mantel test 不是在比较两个平均值，而是在比较两个“距离矩阵”是否相似。一个距离矩阵可以表示样品之间的群落差异，另一个距离矩阵可以表示样品之间的环境差异、功能差异或分类差异。",
        "whatItTests": "它检验的是：如果样品 A 和 B 在一个矩阵里很相似或很不同，那么它们在另一个矩阵里是否也呈现相似的近远关系。常见例子是检验功能组成距离与分类组成距离是否协同变化。",
        "howToRead": "Mantel r 表示两个距离矩阵的相关方向和强度；p 值通常来自置换检验，表示随机打乱样品标签后出现同等或更强相关的概率。r 高说明两个矩阵的样品间差异格局相似，不说明一个变量导致另一个变量。",
        "example": "在你的 Chile metagenomic 稿件中，function-taxonomy Mantel 关系可说明功能基因组成距离与分类组成距离高度协同，但它仍是群落结构层面的关联证据。",
        "commonMisread": "常见误读是把 Mantel 相关写成机制证明，或者把 p = 0.001 写成某个环境因子驱动了功能变化。更稳妥的写法是“两个距离结构相关/协同变化”。",
    },
    "PERMANOVA": {
        "plainExplanation": "PERMANOVA 是在距离矩阵上做的分组差异检验。它问的是：组内样品之间的差异是否整体小于组间样品之间的差异。",
        "whatItTests": "它检验分组、深度、地点或处理是否能解释群落距离矩阵中的一部分变异。",
        "howToRead": "R2 表示该因子解释的距离变异比例，pseudo-F 表示组间与组内差异的相对大小，p 值来自置换。读结果时要同时检查组内离散度，因为离散度差异也会让 PERMANOVA 显著。",
        "example": "如果 depth 的 PERMANOVA 显著，可以说不同深度的群落组成整体不同；但还要看 betadisper 或类似检查，避免把离散度变化误读为组中心差异。",
        "commonMisread": "不要只看 p 值。小样本下尤其要报告 R2、分组样本量和离散度检查。",
    },
    "dbRDA": {
        "plainExplanation": "dbRDA 是一种受环境变量约束的排序方法。它先用 Bray-Curtis 等距离描述样品间差异，再看这些差异中有多少能被环境变量解释。",
        "whatItTests": "它检验环境变量组合是否与群落或基因目录的整体差异结构相关。",
        "howToRead": "看 adjusted R2、置换 p 值、样品点沿轴的分离、环境箭头方向和变量共线性。它告诉你“关联的环境轴”，不是单变量因果机制。",
        "example": "你的 whole-gene-catalog dbRDA 是宏基因组稿件的 Tier 1 核心证据，用来支撑功能潜力随 pedogenic mineral-nutrient-water axis 结构化。",
        "commonMisread": "不要把 Alo 或 Mno 单独写成驱动因素；在共线梯度下更适合写 coupled axis 或 associated with。",
    },
    "variance inflation factor": {
        "plainExplanation": "VIF 用来检查解释变量之间是否太像。变量彼此高度相关时，模型很难分清每个变量的独立贡献。",
        "whatItTests": "它衡量某个解释变量能被其他解释变量预测到什么程度；数值越高，共线性越强。",
        "howToRead": "VIF 不是显著性检验，而是模型诊断。降低 VIF 可以让模型更稳定，但不能把相关性研究变成因果实验。",
        "example": "在你的气候-土壤梯度中，气候、水分、矿物和养分会共同变化，VIF 筛选只是帮助构建更可解释的 dbRDA 模型。",
        "commonMisread": "不要写“VIF 证明某变量独立驱动群落”。它只能说明保留下来的变量之间共线性较低。",
    },
    "Hellinger transformation": {
        "plainExplanation": "Hellinger 转换是群落生态中常用的丰度转换：先把计数转成相对丰度，再开平方。",
        "whatItTests": "它本身不是检验，而是让群落矩阵更适合欧氏距离、RDA 或某些排序方法，减少极高丰度类群对结果的支配。",
        "howToRead": "看到 Hellinger transformation，重点是理解后续分析基于转换后的群落结构，而不是原始 read counts。",
        "example": "你的 gene-catalog 或 ASV 表如果先做 Hellinger，再做 Bray-Curtis/dbRDA，解释时应说明这是为了降低组成数据稀疏性和高丰度偏倚。",
        "commonMisread": "不要把转换后的数值当作原始丰度或绝对丰度。",
    },
    "FDR": {
        "plainExplanation": "FDR 是多重检验时控制假阳性的一种方法，关注“被判显著的结果里预计有多少比例可能是假的”。",
        "whatItTests": "它不是一个新的生物学检验，而是对大量 p 值进行校正后的错误控制框架。",
        "howToRead": "通常看 adjusted p-value 或 q-value。若原始 p 显著但 FDR 不显著，应写作方向性趋势或探索性结果，而不是稳健差异。",
        "example": "功能 marker 或 edgeR 结果很多时，FDR 是防止挑选偶然显著基因的基本保护。",
        "commonMisread": "不要把未通过 FDR 的结果写成已确认差异；可以作为 hypothesis-generating 线索。",
    },
}


ABBREVIATIONS = {
    "DNA": {
        "fullName": "Deoxyribonucleic Acid",
        "zhFullName": "脱氧核糖核酸",
        "parts": [
            ("D", "Deoxyribo-", "脱氧核糖相关"),
            ("N", "Nucleic", "核酸的"),
            ("A", "Acid", "酸"),
        ],
    },
    "eDNA": {
        "fullName": "extracellular DNA / environmental DNA",
        "zhFullName": "胞外 DNA / 环境 DNA，具体含义要看上下文",
        "parts": [
            ("e", "extracellular or environmental", "胞外的或环境的"),
            ("DNA", "Deoxyribonucleic Acid", "脱氧核糖核酸"),
        ],
    },
    "iDNA": {
        "fullName": "intracellular DNA",
        "zhFullName": "胞内 DNA",
        "parts": [
            ("i", "intracellular", "胞内的"),
            ("DNA", "Deoxyribonucleic Acid", "脱氧核糖核酸"),
        ],
    },
    "ASV": {
        "fullName": "Amplicon Sequence Variant",
        "zhFullName": "扩增子序列变体",
        "parts": [
            ("A", "Amplicon", "扩增子"),
            ("S", "Sequence", "序列"),
            ("V", "Variant", "变体"),
        ],
    },
    "OTU": {
        "fullName": "Operational Taxonomic Unit",
        "zhFullName": "操作分类单元",
        "parts": [
            ("O", "Operational", "操作性的，按分析规则定义"),
            ("T", "Taxonomic", "分类学的"),
            ("U", "Unit", "单元"),
        ],
    },
    "ITS": {
        "fullName": "Internal Transcribed Spacer",
        "zhFullName": "内转录间隔区",
        "parts": [
            ("I", "Internal", "内部的"),
            ("T", "Transcribed", "被转录的"),
            ("S", "Spacer", "间隔区"),
        ],
    },
    "PCR": {
        "fullName": "Polymerase Chain Reaction",
        "zhFullName": "聚合酶链式反应",
        "parts": [
            ("P", "Polymerase", "聚合酶"),
            ("C", "Chain", "链式"),
            ("R", "Reaction", "反应"),
        ],
    },
    "FISH": {
        "fullName": "Fluorescence In Situ Hybridization",
        "zhFullName": "荧光原位杂交",
        "parts": [
            ("F", "Fluorescence", "荧光"),
            ("IS", "In Situ", "原位"),
            ("H", "Hybridization", "杂交"),
        ],
    },
    "CUE": {
        "fullName": "Carbon Use Efficiency",
        "zhFullName": "碳利用效率",
        "parts": [
            ("C", "Carbon", "碳"),
            ("U", "Use", "利用"),
            ("E", "Efficiency", "效率"),
        ],
    },
    "ROS": {
        "fullName": "Reactive Oxygen Species",
        "zhFullName": "活性氧",
        "parts": [
            ("R", "Reactive", "活性的"),
            ("O", "Oxygen", "氧"),
            ("S", "Species", "物种/化学种"),
        ],
    },
    "VBNC": {
        "fullName": "Viable But Nonculturable",
        "zhFullName": "存活但不可培养状态",
        "parts": [
            ("V", "Viable", "仍然存活"),
            ("B", "But", "但是"),
            ("N", "Non-", "不能/非"),
            ("C", "Culturable", "可培养"),
        ],
    },
    "ATP": {
        "fullName": "Adenosine Triphosphate",
        "zhFullName": "三磷酸腺苷",
        "parts": [("A", "Adenosine", "腺苷"), ("T", "Tri-", "三个"), ("P", "Phosphate", "磷酸基")],
    },
    "ADP": {
        "fullName": "Adenosine Diphosphate",
        "zhFullName": "二磷酸腺苷",
        "parts": [("A", "Adenosine", "腺苷"), ("D", "Di-", "两个"), ("P", "Phosphate", "磷酸基")],
    },
    "NADH": {
        "fullName": "Nicotinamide Adenine Dinucleotide, reduced form",
        "zhFullName": "还原型烟酰胺腺嘌呤二核苷酸",
        "parts": [("N", "Nicotinamide", "烟酰胺"), ("AD", "Adenine Dinucleotide", "腺嘌呤二核苷酸"), ("H", "Hydrogen", "还原态携带氢/电子")],
    },
    "NADPH": {
        "fullName": "Nicotinamide Adenine Dinucleotide Phosphate, reduced form",
        "zhFullName": "还原型烟酰胺腺嘌呤二核苷酸磷酸",
        "parts": [("NADP", "Nicotinamide Adenine Dinucleotide Phosphate", "带磷酸的 NAD"), ("H", "Hydrogen", "还原态携带氢/电子")],
    },
    "rRNA": {
        "fullName": "ribosomal RNA",
        "zhFullName": "核糖体 RNA",
        "parts": [("r", "ribosomal", "核糖体的"), ("RNA", "Ribonucleic Acid", "核糖核酸")],
    },
    "mRNA": {
        "fullName": "messenger RNA",
        "zhFullName": "信使 RNA",
        "parts": [("m", "messenger", "信使"), ("RNA", "Ribonucleic Acid", "核糖核酸")],
    },
    "tRNA": {
        "fullName": "transfer RNA",
        "zhFullName": "转运 RNA",
        "parts": [("t", "transfer", "转运"), ("RNA", "Ribonucleic Acid", "核糖核酸")],
    },
    "PGPR": {
        "fullName": "Plant Growth-Promoting Rhizobacteria",
        "zhFullName": "促植物生长根际细菌",
        "parts": [("P", "Plant", "植物"), ("G", "Growth", "生长"), ("P", "Promoting", "促进"), ("R", "Rhizobacteria", "根际细菌")],
    },
    "BGC": {
        "fullName": "Biosynthetic Gene Cluster",
        "zhFullName": "生物合成基因簇",
        "parts": [("B", "Biosynthetic", "生物合成的"), ("G", "Gene", "基因"), ("C", "Cluster", "簇")],
    },
    "PKS": {
        "fullName": "Polyketide Synthase",
        "zhFullName": "聚酮合酶",
        "parts": [("P", "Polyketide", "聚酮"), ("S", "Synthase", "合酶")],
    },
    "NRPS": {
        "fullName": "Nonribosomal Peptide Synthetase",
        "zhFullName": "非核糖体肽合成酶",
        "parts": [("NR", "Nonribosomal", "非核糖体的"), ("P", "Peptide", "肽"), ("S", "Synthetase", "合成酶")],
    },
    "CAZyme": {
        "fullName": "Carbohydrate-Active Enzyme",
        "zhFullName": "碳水化合物活性酶",
        "parts": [("CAZ", "Carbohydrate-Active", "作用于碳水化合物"), ("yme", "enzyme", "酶")],
    },
    "PUL": {
        "fullName": "Polysaccharide Utilization Locus",
        "zhFullName": "多糖利用位点",
        "parts": [("P", "Polysaccharide", "多糖"), ("U", "Utilization", "利用"), ("L", "Locus", "基因位点")],
    },
    "SIP": {
        "fullName": "Stable Isotope Probing",
        "zhFullName": "稳定同位素探针技术",
        "parts": [("S", "Stable", "稳定的"), ("I", "Isotope", "同位素"), ("P", "Probing", "探针/追踪")],
    },
    "CFU": {
        "fullName": "Colony-Forming Unit",
        "zhFullName": "菌落形成单位",
        "parts": [("C", "Colony", "菌落"), ("F", "Forming", "形成"), ("U", "Unit", "单位")],
    },
    "MPN": {
        "fullName": "Most Probable Number",
        "zhFullName": "最大可能数",
        "parts": [("M", "Most", "最大/最可能"), ("P", "Probable", "可能的"), ("N", "Number", "数量")],
    },
    "EPS": {
        "fullName": "Extracellular Polymeric Substances",
        "zhFullName": "胞外聚合物质",
        "parts": [("E", "Extracellular", "胞外的"), ("P", "Polymeric", "聚合物的"), ("S", "Substances", "物质")],
    },
    "VOC": {
        "fullName": "Volatile Organic Compound",
        "zhFullName": "挥发性有机化合物",
        "parts": [("V", "Volatile", "挥发性"), ("O", "Organic", "有机"), ("C", "Compound", "化合物")],
    },
    "OMZ": {
        "fullName": "Oxygen Minimum Zone",
        "zhFullName": "最低氧带",
        "parts": [("O", "Oxygen", "氧"), ("M", "Minimum", "最低"), ("Z", "Zone", "区域")],
    },
    "TEP": {
        "fullName": "Transparent Exopolymer Particles",
        "zhFullName": "透明胞外聚合物颗粒",
        "parts": [("T", "Transparent", "透明"), ("E", "Exopolymer", "胞外聚合物"), ("P", "Particles", "颗粒")],
    },
    "AMG": {
        "fullName": "Auxiliary Metabolic Gene",
        "zhFullName": "辅助代谢基因",
        "parts": [("A", "Auxiliary", "辅助的"), ("M", "Metabolic", "代谢的"), ("G", "Gene", "基因")],
    },
    "dbRDA": {
        "fullName": "distance-based Redundancy Analysis",
        "zhFullName": "距离约束冗余分析",
        "parts": [
            ("db", "distance-based", "基于距离矩阵"),
            ("RDA", "Redundancy Analysis", "冗余分析"),
        ],
    },
    "PERMANOVA": {
        "fullName": "Permutational Multivariate Analysis of Variance",
        "zhFullName": "置换多元方差分析",
        "parts": [
            ("PER", "Permutational", "置换的"),
            ("MANOVA", "Multivariate Analysis of Variance", "多元方差分析"),
        ],
    },
    "MAG": {
        "fullName": "Metagenome-Assembled Genome",
        "zhFullName": "宏基因组组装基因组",
        "parts": [
            ("M", "Metagenome", "宏基因组"),
            ("A", "Assembled", "组装得到的"),
            ("G", "Genome", "基因组"),
        ],
    },
    "KO": {
        "fullName": "KEGG Orthology",
        "zhFullName": "KEGG 同源功能单元",
        "parts": [
            ("K", "KEGG", "KEGG 数据库"),
            ("O", "Orthology", "同源功能单元"),
        ],
    },
    "VIF": {
        "fullName": "Variance Inflation Factor",
        "zhFullName": "方差膨胀因子",
        "parts": [
            ("V", "Variance", "方差"),
            ("I", "Inflation", "膨胀"),
            ("F", "Factor", "因子"),
        ],
    },
    "FDR": {
        "fullName": "False Discovery Rate",
        "zhFullName": "错误发现率",
        "parts": [
            ("F", "False", "错误的"),
            ("D", "Discovery", "发现"),
            ("R", "Rate", "比例/率"),
        ],
    },
    "PCA": {
        "fullName": "Principal Component Analysis",
        "zhFullName": "主成分分析",
        "parts": [
            ("P", "Principal", "主要的"),
            ("C", "Component", "成分"),
            ("A", "Analysis", "分析"),
        ],
    },
    "PCoA": {
        "fullName": "Principal Coordinates Analysis",
        "zhFullName": "主坐标分析",
        "parts": [
            ("P", "Principal", "主要的"),
            ("Co", "Coordinates", "坐标"),
            ("A", "Analysis", "分析"),
        ],
    },
    "NMDS": {
        "fullName": "Non-metric Multidimensional Scaling",
        "zhFullName": "非度量多维尺度分析",
        "parts": [
            ("N", "Non-metric", "非度量的"),
            ("M", "Multidimensional", "多维的"),
            ("DS", "Scaling", "尺度化/降维"),
        ],
    },
    "qPCR": {
        "fullName": "quantitative Polymerase Chain Reaction",
        "zhFullName": "定量 PCR",
        "parts": [
            ("q", "quantitative", "定量的"),
            ("PCR", "Polymerase Chain Reaction", "聚合酶链式反应"),
        ],
    },
}


ABBREVIATIONS.update(
    {
        "PERMDISP": {
            "fullName": "Permutational Analysis of Multivariate Dispersions",
            "zhFullName": "置换多元离散度分析",
            "parts": [("PERM", "Permutational", "置换的"), ("DISP", "Dispersions", "离散度")],
        },
        "CLR": {
            "fullName": "Centered Log-Ratio",
            "zhFullName": "中心化对数比",
            "parts": [("C", "Centered", "中心化"), ("L", "Log", "对数"), ("R", "Ratio", "比值")],
        },
        "ALR": {
            "fullName": "Additive Log-Ratio",
            "zhFullName": "加法对数比",
            "parts": [("A", "Additive", "加法"), ("L", "Log", "对数"), ("R", "Ratio", "比值")],
        },
        "RDA": {
            "fullName": "Redundancy Analysis",
            "zhFullName": "冗余分析",
            "parts": [("R", "Redundancy", "冗余/可解释结构"), ("A", "Analysis", "分析")],
        },
        "CCA": {
            "fullName": "Canonical Correspondence Analysis",
            "zhFullName": "典范对应分析",
            "parts": [("C", "Canonical", "约束的"), ("CA", "Correspondence Analysis", "对应分析")],
        },
        "DCA": {
            "fullName": "Detrended Correspondence Analysis",
            "zhFullName": "去趋势对应分析",
            "parts": [("D", "Detrended", "去趋势"), ("CA", "Correspondence Analysis", "对应分析")],
        },
        "ANI": {
            "fullName": "Average Nucleotide Identity",
            "zhFullName": "平均核苷酸一致性",
            "parts": [("A", "Average", "平均"), ("N", "Nucleotide", "核苷酸"), ("I", "Identity", "一致性")],
        },
        "MIMAG": {
            "fullName": "Minimum Information about a Metagenome-Assembled Genome",
            "zhFullName": "宏基因组组装基因组最低信息标准",
            "parts": [("MI", "Minimum Information", "最低信息"), ("MAG", "Metagenome-Assembled Genome", "宏基因组组装基因组")],
        },
        "DRAM": {
            "fullName": "Distilled and Refined Annotation of Metabolism",
            "zhFullName": "代谢的精炼注释与整理",
            "parts": [("D", "Distilled", "提炼"), ("R", "Refined", "精炼"), ("A", "Annotation", "注释"), ("M", "Metabolism", "代谢")],
        },
        "RPK": {
            "fullName": "Reads Per Kilobase",
            "zhFullName": "每千碱基读段数",
            "parts": [("R", "Reads", "读段"), ("P", "Per", "每"), ("K", "Kilobase", "千碱基")],
        },
        "RPKM": {
            "fullName": "Reads Per Kilobase per Million mapped reads",
            "zhFullName": "每千碱基每百万比对读段数",
            "parts": [("RPK", "Reads Per Kilobase", "每千碱基读段数"), ("M", "Million mapped reads", "每百万比对读段")],
        },
        "TPM": {
            "fullName": "Transcripts Per Million",
            "zhFullName": "每百万转录本",
            "parts": [("T", "Transcripts", "转录本"), ("P", "Per", "每"), ("M", "Million", "百万")],
        },
        "AOA": {
            "fullName": "Ammonia-Oxidizing Archaea",
            "zhFullName": "氨氧化古菌",
            "parts": [("A", "Ammonia-Oxidizing", "氨氧化"), ("A", "Archaea", "古菌")],
        },
        "AOB": {
            "fullName": "Ammonia-Oxidizing Bacteria",
            "zhFullName": "氨氧化细菌",
            "parts": [("AO", "Ammonia-Oxidizing", "氨氧化"), ("B", "Bacteria", "细菌")],
        },
        "DNRA": {
            "fullName": "Dissimilatory Nitrate Reduction to Ammonium",
            "zhFullName": "异化硝酸盐还原为铵",
            "parts": [("D", "Dissimilatory", "异化的"), ("NR", "Nitrate Reduction", "硝酸盐还原"), ("A", "to Ammonium", "生成铵")],
        },
        "TMM": {
            "fullName": "Trimmed Mean of M-values",
            "zhFullName": "M 值修剪均值",
            "parts": [("T", "Trimmed", "修剪的"), ("M", "Mean", "均值"), ("M", "M-values", "M 值")],
        },
        "AIC": {
            "fullName": "Akaike Information Criterion",
            "zhFullName": "赤池信息准则",
            "parts": [("A", "Akaike", "赤池"), ("I", "Information", "信息"), ("C", "Criterion", "准则")],
        },
        "BIC": {
            "fullName": "Bayesian Information Criterion",
            "zhFullName": "贝叶斯信息准则",
            "parts": [("B", "Bayesian", "贝叶斯"), ("I", "Information", "信息"), ("C", "Criterion", "准则")],
        },
        "ROC": {
            "fullName": "Receiver Operating Characteristic",
            "zhFullName": "受试者工作特征",
            "parts": [("R", "Receiver", "受试/接收"), ("O", "Operating", "工作"), ("C", "Characteristic", "特征")],
        },
        "AUC": {
            "fullName": "Area Under the Curve",
            "zhFullName": "曲线下面积",
            "parts": [("A", "Area", "面积"), ("U", "Under", "下方"), ("C", "Curve", "曲线")],
        },
        "ORF": {
            "fullName": "Open Reading Frame",
            "zhFullName": "开放阅读框",
            "parts": [("O", "Open", "开放"), ("R", "Reading", "阅读"), ("F", "Frame", "框")],
        },
        "ddPCR": {
            "fullName": "Droplet Digital Polymerase Chain Reaction",
            "zhFullName": "微滴数字 PCR",
            "parts": [("dd", "Droplet Digital", "微滴数字"), ("PCR", "Polymerase Chain Reaction", "聚合酶链式反应")],
        },
        "QIIME 2": {
            "fullName": "Quantitative Insights Into Microbial Ecology",
            "zhFullName": "微生物生态定量洞见",
            "parts": [("Q", "Quantitative", "定量"), ("IIME", "Insights Into Microbial Ecology", "微生物生态洞见")],
        },
        "DADA2": {
            "fullName": "Divisive Amplicon Denoising Algorithm 2",
            "zhFullName": "分割式扩增子去噪算法 2",
            "parts": [("D", "Divisive", "分割式"), ("A", "Amplicon", "扩增子"), ("DA", "Denoising Algorithm", "去噪算法"), ("2", "Version 2", "第二版")],
        },
        "GTDB": {
            "fullName": "Genome Taxonomy Database",
            "zhFullName": "基因组分类数据库",
            "parts": [("G", "Genome", "基因组"), ("T", "Taxonomy", "分类"), ("DB", "Database", "数据库")],
        },
        "GTDB-Tk": {
            "fullName": "Genome Taxonomy Database Toolkit",
            "zhFullName": "基因组分类数据库工具包",
            "parts": [("GTDB", "Genome Taxonomy Database", "基因组分类数据库"), ("Tk", "Toolkit", "工具包")],
        },
        "KEGG": {
            "fullName": "Kyoto Encyclopedia of Genes and Genomes",
            "zhFullName": "京都基因与基因组百科全书",
            "parts": [("K", "Kyoto", "京都"), ("E", "Encyclopedia", "百科全书"), ("GG", "Genes and Genomes", "基因与基因组")],
        },
        "COG": {
            "fullName": "Clusters of Orthologous Groups",
            "zhFullName": "直系同源组簇",
            "parts": [("C", "Clusters", "簇"), ("O", "Orthologous", "直系同源"), ("G", "Groups", "组")],
        },
        "PFAM": {
            "fullName": "Protein Families Database",
            "zhFullName": "蛋白质家族数据库",
            "parts": [("P", "Protein", "蛋白质"), ("FAM", "Families", "家族")],
        },
        "AMF": {
            "fullName": "Arbuscular Mycorrhizal Fungi",
            "zhFullName": "丛枝菌根真菌",
            "parts": [("AM", "Arbuscular Mycorrhizal", "丛枝菌根"), ("F", "Fungi", "真菌")],
        },
        "SOM": {
            "fullName": "Soil Organic Matter",
            "zhFullName": "土壤有机质",
            "parts": [("S", "Soil", "土壤"), ("O", "Organic", "有机"), ("M", "Matter", "物质")],
        },
        "TOC": {
            "fullName": "Total Organic Carbon",
            "zhFullName": "总有机碳",
            "parts": [("T", "Total", "总"), ("O", "Organic", "有机"), ("C", "Carbon", "碳")],
        },
        "DOC": {
            "fullName": "Dissolved Organic Carbon",
            "zhFullName": "溶解性有机碳",
            "parts": [("D", "Dissolved", "溶解性"), ("O", "Organic", "有机"), ("C", "Carbon", "碳")],
        },
        "DON": {
            "fullName": "Dissolved Organic Nitrogen",
            "zhFullName": "溶解性有机氮",
            "parts": [("D", "Dissolved", "溶解性"), ("O", "Organic", "有机"), ("N", "Nitrogen", "氮")],
        },
        "MBC": {
            "fullName": "Microbial Biomass Carbon",
            "zhFullName": "微生物量碳",
            "parts": [("M", "Microbial", "微生物"), ("B", "Biomass", "生物量"), ("C", "Carbon", "碳")],
        },
        "CEC": {
            "fullName": "Cation Exchange Capacity",
            "zhFullName": "阳离子交换量",
            "parts": [("C", "Cation", "阳离子"), ("E", "Exchange", "交换"), ("C", "Capacity", "容量")],
        },
        "EC": {
            "fullName": "Electrical Conductivity",
            "zhFullName": "电导率",
            "parts": [("E", "Electrical", "电学"), ("C", "Conductivity", "电导率")],
        },
        "MAOM": {
            "fullName": "Mineral-Associated Organic Matter",
            "zhFullName": "矿物结合有机质",
            "parts": [("MA", "Mineral-Associated", "矿物结合"), ("OM", "Organic Matter", "有机质")],
        },
        "POM": {
            "fullName": "Particulate Organic Matter",
            "zhFullName": "颗粒有机质",
            "parts": [("P", "Particulate", "颗粒态"), ("OM", "Organic Matter", "有机质")],
        },
        "MAT": {
            "fullName": "Mean Annual Temperature",
            "zhFullName": "年均温",
            "parts": [("M", "Mean", "平均"), ("A", "Annual", "年度"), ("T", "Temperature", "温度")],
        },
        "MAP": {
            "fullName": "Mean Annual Precipitation",
            "zhFullName": "年均降水量",
            "parts": [("M", "Mean", "平均"), ("A", "Annual", "年度"), ("P", "Precipitation", "降水")],
        },
        "WHC": {
            "fullName": "Water-Holding Capacity",
            "zhFullName": "持水能力",
            "parts": [("W", "Water", "水"), ("H", "Holding", "保持"), ("C", "Capacity", "能力")],
        },
        "SRO": {
            "fullName": "Short-Range-Order",
            "zhFullName": "短程有序",
            "parts": [("S", "Short", "短"), ("R", "Range", "程"), ("O", "Order", "有序")],
        },
        "DCB": {
            "fullName": "Dithionite-Citrate-Bicarbonate",
            "zhFullName": "连二亚硫酸盐-柠檬酸盐-碳酸氢盐",
            "parts": [("D", "Dithionite", "连二亚硫酸盐"), ("C", "Citrate", "柠檬酸盐"), ("B", "Bicarbonate", "碳酸氢盐")],
        },
        "HGT": {
            "fullName": "Horizontal Gene Transfer",
            "zhFullName": "水平基因转移",
            "parts": [("H", "Horizontal", "水平"), ("G", "Gene", "基因"), ("T", "Transfer", "转移")],
        },
        "ARG": {
            "fullName": "Antibiotic Resistance Gene",
            "zhFullName": "抗生素抗性基因",
            "parts": [("A", "Antibiotic", "抗生素"), ("R", "Resistance", "抗性"), ("G", "Gene", "基因")],
        },
        "ARGs": {
            "fullName": "Antibiotic Resistance Genes",
            "zhFullName": "抗生素抗性基因",
            "parts": [("A", "Antibiotic", "抗生素"), ("R", "Resistance", "抗性"), ("Gs", "Genes", "基因复数")],
        },
        "MGE": {
            "fullName": "Mobile Genetic Element",
            "zhFullName": "可移动遗传元件",
            "parts": [("M", "Mobile", "可移动"), ("G", "Genetic", "遗传"), ("E", "Element", "元件")],
        },
    }
)


CATALOG: tuple[Term, ...] = (
    Term("extracellular DNA", "胞外 DNA", "DNA pools", 5, "存在于完整细胞外的 DNA，可来自细胞裂解释放、分泌、吸附或保存过程。", "你的 eDNA/iDNA 分离和土壤深度研究中，它是区分现存细胞信号与遗留遗传信号的核心概念。", "不要把 eDNA 直接写成活性群落；在土壤中它可能被矿物和有机质保护。", ("eDNA", "extracellular DNA"), ("intracellular DNA", "relic DNA", "clay minerals")),
    Term("intracellular DNA", "胞内 DNA", "DNA pools", 5, "主要位于完整细胞内的 DNA，通常更接近近期或潜在活细胞群落的遗传信号。", "与 eDNA 对比时，可帮助讨论土壤中活跃/近期细胞来源与保存性 DNA 的差异。", "iDNA 仍不是 RNA 或酶活；不能直接等同于即时活性。", ("iDNA", "intracellular DNA"), ("extracellular DNA", "amplicon sequencing")),
    Term("relic DNA", "遗留 DNA", "DNA pools", 5, "来自死亡细胞或过去群落、但仍在环境中保存并能被测序检测到的 DNA。", "它解释了为什么总 DNA 测序可能高估现存微生物多样性，尤其适合你的土壤深度和干旱梯度问题。", "relic DNA 是解释框架，不要在没有分离或降解实验证据时定量断言比例。", ("relic DNA",), ("extracellular DNA", "DNA preservation")),
    Term("environmental DNA", "环境 DNA", "DNA pools", 4, "从环境样品中直接提取的 DNA 总称，可能混合胞内、胞外、古老或近期来源。", "土壤、沉积物和湖泊古生态研究都常用该术语，但含义比 eDNA/iDNA 更宽。", "在方法或图注中最好说明具体指总 DNA、eDNA 还是 iDNA。", ("environmental DNA", "eDNA"), ("extracellular DNA", "intracellular DNA")),
    Term("DNA preservation", "DNA 保存", "DNA pools", 4, "DNA 在环境中免受降解而保留可检测信号的过程，受矿物、湿度、温度、pH 和有机质影响。", "你的 Zotero 文献中有 DNA preservation、clay minerals 和 ferruginous sediments 相关文献，适合做词条延展。", "保存不代表生物活性，只说明分子残留更可能被检测。", ("DNA Preservation", "DNA preservation"), ("clay minerals", "relic DNA")),
    Term("clay minerals", "黏土矿物", "Soil environment", 4, "粒径细、表面积大且带电荷的土壤矿物，可吸附 DNA、有机质和养分。", "在 eDNA 保存和土壤发育轴解释中，黏土矿物常作为分子保护和反应界面的机制背景。", "具体矿物类型不同，保护强度和化学行为也不同。", ("clay minerals", "Clay Minerals"), ("DNA preservation", "reactive aluminum")),
    Term("metagenomics", "宏基因组学", "Omics", 5, "对环境样品中全部遗传物质进行测序和分析，以解析群落组成和编码功能潜力。", "你的 Chile metagenomic 稿件核心就是土壤宏基因组功能潜力沿气候-深度梯度的变化。", "宏基因组主要表示 encoded functional potential，不等于转录、蛋白或过程速率。", ("metagenomics", "metagenomic"), ("functional potential", "KEGG orthology", "MAGs")),
    Term("amplicon sequencing", "扩增子测序", "Omics", 4, "针对特定标记基因区域进行 PCR 扩增后测序，用于群落组成分析。", "你的 Chile bacteria/archaea 和 Xinjiang ITS 项目都属于扩增子群落分析。", "扩增子适合分类组成，不适合直接推断全基因组功能。", ("amplicon sequencing", "amplicon"), ("16S rRNA gene", "ITS", "ASV")),
    Term("16S rRNA gene", "16S rRNA 基因", "Omics", 5, "细菌和古菌常用系统发育标记基因，含保守区和可变区。", "适合解释 bacteria/archaea 群落组成、alpha/beta 多样性和分类差异。", "不同引物区会带来分类分辨率和偏倚差异。", ("16S rRNA", "16S rRNA gene"), ("Bacteria", "Archaea", "ASV")),
    Term("ITS", "内转录间隔区", "Omics", 5, "真菌常用 DNA 条形码区域，常用于 fungal community 和 rhizosphere fungi 分析。", "你的 Ferula rhizosphere fungi / Xinjiang ITS 项目会频繁用到。", "ITS 拷贝数和数据库注释差异会影响丰度解释。", ("ITS", "internal transcribed spacer"), ("Fungi", "rhizosphere", "amplicon sequencing")),
    Term("ASV", "扩增子序列变体", "Omics", 5, "通过去噪得到的精确序列变体，通常比 OTU 更细粒度。", "你的脚本和图表中 ASV 出现频次极高，是扩增子分析的基础单位。", "ASV 是序列单位，不要自动等同于物种。", ("ASV", "amplicon sequence variant"), ("OTU", "rarefaction")),
    Term("OTU", "操作分类单元", "Omics", 4, "按相似度聚类得到的序列单元，历史上常用 97% 相似度近似物种级分类。", "旧项目或文献中仍常见，应与 ASV 区分。", "OTU 聚类阈值会影响多样性和组成结果。", ("OTU", "operational taxonomic unit"), ("ASV", "alpha diversity")),
    Term("MAGs", "宏基因组组装基因组", "Omics", 5, "从宏基因组组装和分箱得到的近似基因组，可用于连接分类身份与功能潜力。", "你的 Chile metagenomic 稿件中 MAGs 是 genome-resolved context，不是主推断锚点。", "MAG 完整度、污染度和覆盖度会限制生态解释强度。", ("MAGs", "MAG", "metagenome-assembled genome"), ("functional potential", "taxonomic composition")),
    Term("functional potential", "功能潜力", "Omics", 5, "基因组或宏基因组中编码某类功能的基因集合所代表的潜在能力。", "这是你宏基因组稿件最重要的措辞边界：讨论 encoded capacity，而不是过程活动。", "避免写 activity、rate、flux，除非有 RNA、蛋白、酶活或通量数据支持。", ("functional potential", "encoded capacity"), ("metagenomics", "KEGG orthology")),
    Term("KEGG orthology", "KEGG 同源功能单元", "Functional annotation", 5, "KEGG 中以 KO 表示的功能同源组，用于连接基因与代谢通路。", "你的 Fig. 3 功能 marker heatmap 和 KO-level 解释依赖这一框架。", "KO 注释覆盖率有限，未注释基因仍应保留在全基因目录分析中。", ("KEGG orthology", "KO", "K number"), ("eggNOG", "CAZy")),
    Term("eggNOG", "eggNOG 功能注释库", "Functional annotation", 4, "基于直系同源关系的功能注释资源，常用于宏基因组基因注释。", "你的宏基因组项目中 eggNOG 是重要注释引擎和覆盖率来源。", "注释结果是数据库映射，不是实验验证。", ("eggNOG", "eggNOG-mapper"), ("KEGG orthology", "COG")),
    Term("CAZy", "碳水化合物活性酶数据库", "Functional annotation", 4, "收录糖苷水解酶、糖基转移酶等碳水化合物活性酶家族。", "适合解释土壤有机碳降解、植物残体分解和 carbon acquisition 相关潜力。", "土壤宏基因组中 CAZy 命中比例低是常见现象，不宜过度放大。", ("CAZy", "carbohydrate-active enzymes"), ("carbon acquisition", "soil organic matter")),
    Term("COG", "直系同源基因簇", "Functional annotation", 3, "用于概括基因功能类别的同源基因分类体系。", "常作为注释覆盖和功能大类概览，而不是精细机制结论。", "COG 适合总览，不要替代 KO marker 的具体通路解释。", ("COG", "Clusters of Orthologous Groups"), ("eggNOG", "PFAM")),
    Term("PFAM", "蛋白结构域家族库", "Functional annotation", 3, "基于蛋白结构域模型的功能注释数据库。", "可辅助说明基因注释覆盖和结构域层面的功能线索。", "PFAM 命中不等于完整通路存在。", ("PFAM", "Pfam"), ("COG", "eggNOG")),
    Term("microbial community", "微生物群落", "Ecology", 5, "特定环境中共同存在并相互作用的微生物集合。", "你的所有土壤、根际、古菌、细菌和真菌项目都围绕群落结构和环境梯度展开。", "群落结构变化不必然代表功能过程变化。", ("microbial community", "microbiome"), ("alpha diversity", "beta diversity")),
    Term("alpha diversity", "α 多样性", "Ecology", 4, "单个样品内部的多样性，常包括 richness、Shannon、Faith PD 等。", "适合比较不同深度、地点或梯度内样品的局部多样性。", "测序深度、稀释方法和低样本量都会影响解释。", ("alpha diversity", "Shannon", "richness"), ("rarefaction", "ASV")),
    Term("beta diversity", "β 多样性", "Ecology", 4, "样品之间群落组成差异，常用 Bray-Curtis、UniFrac 等距离表示。", "用于解释沿气候、深度或土壤化学梯度的群落分化。", "距离矩阵结果依赖转换方法和距离指标。", ("beta diversity", "community dissimilarity"), ("Bray-Curtis", "PERMANOVA")),
    Term("Bray-Curtis", "Bray-Curtis 差异度", "Statistics", 4, "基于丰度数据的群落差异度指标，常用于生态群落排序和 PERMANOVA。", "你的 dbRDA、PERMANOVA 和群落差异分析中经常出现。", "它不使用共同缺失信息，对相对丰度和转换方式敏感。", ("Bray-Curtis", "Bray Curtis"), ("beta diversity", "dbRDA")),
    Term("rarefaction", "稀释/抽平", "Statistics", 3, "将样品测序深度标准化到相同或可比较水平的一类方法。", "扩增子多样性分析中常用于控制测序深度差异。", "稀释会丢弃数据；是否使用需与项目既有流程一致。", ("rarefaction", "rarefy"), ("alpha diversity", "ASV")),
    Term("PERMANOVA", "置换多元方差分析", "Statistics", 4, "基于距离矩阵和置换检验的群落差异统计方法。", "适合检验地点、深度、处理或环境分组是否对应群落结构差异。", "需关注组内离散度差异，不能把所有显著结果都解释为中心位置差异。", ("PERMANOVA", "adonis2"), ("Bray-Curtis", "beta diversity")),
    Term("dbRDA", "距离约束冗余分析", "Statistics", 5, "distance-based redundancy analysis，用环境变量约束解释距离矩阵中的群落差异。", "你的宏基因组稿件中 whole-gene-catalog dbRDA 是 Tier 1 核心推断图。", "在共线环境梯度下应写 associated with，而不是 driven by。", ("dbRDA", "distance-based redundancy analysis", "capscale"), ("hierarchical partitioning", "VIF")),
    Term("hierarchical partitioning", "层次分割", "Statistics", 5, "将多个解释变量对模型解释量的独立贡献进行分解的分析方法。", "你的宏基因组 Fig. 2 中用于展示 Alo、Mno、NO3、moisture、EC 的相对贡献。", "贡献比例是模型内解释量，不是因果强度。", ("hierarchical partitioning", "rdacca.hp"), ("dbRDA", "variance inflation factor")),
    Term("Mantel test", "Mantel 检验", "Statistics", 4, "用于检验两个距离矩阵之间相关性的置换检验。", "可用于功能距离与分类距离之间的协变关系，如 function-taxonomy covariation。", "Mantel 相关是矩阵关联，不等于机制证明。", ("Mantel test", "Mantel"), ("Bray-Curtis", "dbRDA")),
    Term("variance inflation factor", "方差膨胀因子", "Statistics", 4, "衡量解释变量共线性的指标，常用于筛选冗余环境变量。", "你的气候-土壤变量高度共线，VIF 是模型简化和可解释性控制工具。", "VIF 筛选不能消除观测研究中的因果不确定性。", ("variance inflation factor", "VIF"), ("dbRDA", "climate gradient")),
    Term("co-occurrence network", "共现网络", "Ecology", 4, "基于样品间共同变化关系构建的节点-边网络，常用于探索潜在互作或共享生态位。", "你的项目中属于 context/exploratory 层级，适合发现候选 keystone taxa。", "相关边不是直接互作证据，需谨慎措辞。", ("co-occurrence network", "cooccurrence network"), ("keystone taxa", "microbial community")),
    Term("keystone taxa", "关键类群", "Ecology", 4, "在网络或生态系统功能中被推测具有较高影响力的微生物类群。", "适合在根际、土壤深度或网络分析中作为候选解释对象。", "除非有实验验证，建议写 putative keystone taxa。", ("keystone taxa", "keystone species"), ("co-occurrence network", "taxonomic composition")),
    Term("climate gradient", "气候梯度", "Soil environment", 5, "沿空间或时间变化的温度、水分、干旱度等气候条件连续变化。", "你的 Chile transect 研究围绕 arid-to-humid / warm-to-cool 梯度展开。", "气候变量与土壤发育、矿物和水分常共线，解释时要作为 coupled axis。", ("climate gradient", "climatic gradient"), ("aridity index", "soil moisture")),
    Term("aridity index", "干旱指数", "Soil environment", 4, "通常用降水与潜在蒸散比表示环境干旱程度的指标。", "适合解释 Chile/Atacama 梯度和干旱-半干旱-湿润样点差异。", "不同数据库和版本会带来数值差异，分析中要记录来源。", ("aridity index", "AI"), ("potential evapotranspiration", "hyperarid")),
    Term("potential evapotranspiration", "潜在蒸散量", "Soil environment", 3, "在水分供应不受限情况下，大气可驱动的最大蒸散需求。", "常与降水一起用于计算 aridity index。", "PET 是气候需求，不等同于实际蒸散。", ("potential evapotranspiration", "PET"), ("aridity index", "climate gradient")),
    Term("soil depth", "土壤深度", "Soil environment", 5, "样品在土壤剖面中的垂直位置，影响水分、氧气、有机质、矿物和 DNA 保存。", "你的文稿和 Zotero 文献中 depth 是高频主题，适合连接表层/亚表层群落分异。", "深度效应常与资源可用性和保存效应共同出现。", ("soil depth", "depth"), ("surface soil", "subsurface soil")),
    Term("surface soil", "表层土壤", "Soil environment", 4, "靠近地表、受植物输入、气候波动和扰动影响更强的土壤层。", "常用于对比根际输入、微生物生物量和新鲜有机质影响。", "具体深度范围应按项目采样方案定义。", ("surface soil", "topsoil"), ("subsurface soil", "soil depth")),
    Term("subsurface soil", "亚表层土壤", "Soil environment", 4, "位于表层以下、通常有机质输入较少但矿物保护和水分条件不同的土壤层。", "适合你的深度梯度、DNA 保存和古菌群落分层讨论。", "不要假设亚表层一定低活性；需看水分、氧气和底物条件。", ("subsurface soil", "subsoil"), ("surface soil", "soil depth")),
    Term("soil moisture", "土壤水分", "Soil environment", 5, "土壤中水的含量或可利用性，是微生物扩散、代谢和 DNA 保存的重要环境因子。", "在你的 dbRDA/HP 模型中 moisture 是环境轴的一部分。", "它与降水、EC、质地和深度可能共变。", ("soil moisture", "moisture"), ("climate gradient", "desiccation tolerance")),
    Term("electrical conductivity", "电导率", "Soil environment", 4, "土壤溶液导电能力，常作为盐分或离子强度的代理指标。", "在你的宏基因组模型中 EC/conductivity 是 moisture-conductivity 轴的一部分。", "EC 是代理变量，不能单独证明盐胁迫机制。", ("electrical conductivity", "conductivity", "EC"), ("osmotic stress", "soil moisture")),
    Term("nitrate", "硝酸盐", "Soil chemistry", 5, "NO3-，土壤氮循环中的重要无机氮形态。", "你的主模型和 nitrogen transformation marker 解释中 NO3 是关键变量。", "图中化学式建议写 NO3- 或使用下标/上标格式。", ("nitrate", "NO3"), ("ammonium", "nitrogen cycling")),
    Term("ammonium", "铵态氮", "Soil chemistry", 4, "NH4+，土壤中另一类重要无机氮形态，可被微生物和植物利用。", "与硝化、反硝化和氮转化潜力解释相关。", "NH4+ 与 NO3- 生态含义不同，图表标签需区分。", ("ammonium", "NH4"), ("nitrate", "nitrogen cycling")),
    Term("reactive aluminum", "活性铝", "Soil chemistry", 5, "可反应或可提取形态的 Al，常与土壤发育、矿物表面和有机质稳定化相关。", "你的 Chile metagenomic 主轴中 Alo 是最高贡献变量之一。", "Alo 是 pedogenic/mineral proxy，不宜单独写成因果驱动因子。", ("reactive aluminum", "Alo", "Al oxides"), ("reactive manganese", "pedogenesis")),
    Term("reactive manganese", "活性锰", "Soil chemistry", 5, "可反应或氧化物结合形态的 Mn，与氧化还原过程和土壤发育相关。", "你的 HP 结果中 Mno 是重要变量，常连接 sulfur-redox 或矿物轴解释。", "Mno 仍是环境关联变量，不是直接过程速率测量。", ("reactive manganese", "Mno", "Mn oxides"), ("reactive aluminum", "sulfur cycling")),
    Term("pedogenesis", "成土作用", "Soil environment", 5, "母质在气候、生物、水文和时间作用下形成土壤剖面和性质的过程。", "你的宏基因组稿件中心是 coupled pedogenic mineral-nutrient-water axis。", "成土轴是综合解释，不应拆成单一变量因果故事。", ("pedogenesis", "pedogenic"), ("regolith", "silicate weathering")),
    Term("silicate weathering", "硅酸盐风化", "Soil environment", 4, "硅酸盐矿物在水、酸和生物作用下发生化学风化并释放离子的过程。", "适合连接地球化学背景、土壤发育和微生物矿物相互作用。", "宏基因组 marker 只能支持潜力或关联，不能证明风化速率。", ("silicate weathering",), ("pedogenesis", "chemolithotrophy")),
    Term("regolith", "风化层/土被层", "Soil environment", 4, "覆盖在基岩上的松散风化物，包括土壤、风化母质和未固结沉积物。", "Zotero 中有 regolith imaging 和风化相关文献，适合扩展土壤-地质背景词条。", "中文翻译需按语境选择风化层、土被层或松散覆盖层。", ("regolith",), ("pedogenesis", "soil depth")),
    Term("biocrust", "生物结皮", "Soil environment", 4, "由蓝细菌、藻类、地衣、苔藓和微生物等形成的土壤表面生物层。", "干旱区土壤、Atacama/Chile 梯度和微生物热点讨论中常见。", "biocrust 不是普通 crust；强调其生物组成和生态功能。", ("biocrust", "biological soil crust"), ("hyperarid", "microbial community")),
    Term("rhizosphere", "根际", "Soil environment", 5, "受植物根系分泌物和根-土相互作用强烈影响的根周土壤区域。", "你的 Ferula rhizosphere fungi 和植物-土壤微生物文献都围绕该概念。", "根际效应与植物种、土壤背景和采样定义密切相关。", ("rhizosphere",), ("ITS", "Fungi")),
    Term("Atacama Desert", "阿塔卡马沙漠", "Study system", 4, "南美西岸极端干旱区，是研究干旱、生命极限和微生物保存的经典系统。", "你的 Chile/Atacama 相关文献和干旱梯度背景中常出现。", "不要把所有 Chile 样点都简单等同于 Atacama。", ("Atacama Desert", "Atacama"), ("hyperarid", "climate gradient")),
    Term("hyperarid", "极端干旱", "Study system", 4, "降水极少、蒸散需求远高于水分输入的环境状态。", "适合描述 Atacama 或最干旱端样点的生态约束。", "具体阈值应按 aridity index 或文献定义说明。", ("hyperarid", "hyper-arid"), ("arid", "aridity index")),
    Term("arid", "干旱", "Study system", 4, "水分长期限制显著的气候或生态区域。", "你的 Chile transect 中 arid-to-humid 是主梯度表达之一。", "arid 与 semiarid/hyperarid 的边界要按指标或采样分组定义。", ("arid",), ("semiarid", "humid")),
    Term("semiarid", "半干旱", "Study system", 3, "介于干旱和较湿润环境之间的水分限制区域。", "可用于解释梯度中间样点的过渡性微生物群落。", "不要把半干旱样点简单合并到干旱端，除非分析设计如此。", ("semiarid", "semi-arid"), ("arid", "climate gradient")),
    Term("humid", "湿润", "Study system", 3, "水分供应相对充足的气候端元。", "用于与 arid/hyperarid 端比较群落和功能潜力差异。", "湿润端仍可能受土壤矿物、pH 或深度限制。", ("humid",), ("arid", "soil moisture")),
    Term("Bacteria", "细菌", "Taxa", 5, "原核微生物三域之一中的一大类，土壤中多样性和功能极其丰富。", "你的 16S、宏基因组和文献库中 bacteria 是最高频核心词。", "分类层级写法要统一：Bacteria 通常指域，bacterial community 指细菌群落。", ("Bacteria", "bacterial"), ("16S rRNA gene", "Proteobacteria")),
    Term("Archaea", "古菌", "Taxa", 5, "与细菌不同的原核生物域，包含氨氧化、产甲烷和极端环境类群等。", "你的 Chile Archaea 稿件和土壤深度分层问题中很重要。", "古菌不是细菌；图例和正文不要混写。", ("Archaea", "archaeal"), ("Thaumarchaeota", "Nitrososphaeria")),
    Term("Fungi", "真菌", "Taxa", 5, "真核微生物类群，包含腐生、共生和病原等生态功能类型。", "你的 Xinjiang/Ferula ITS 根际项目直接围绕 fungal community。", "ITS 丰度不能直接等同于菌丝生物量或酶活。", ("Fungi", "fungal"), ("ITS", "rhizosphere")),
    Term("Proteobacteria", "变形菌门", "Taxa", 4, "土壤中常见且生态策略多样的细菌门，包含许多快生、共生或化能营养类群。", "在你的扩增子和宏基因组分类组成中高频出现。", "高相对丰度不等于生态贡献最大，需结合功能或统计结果。", ("Proteobacteria",), ("Bacteria", "taxonomic composition")),
    Term("Actinobacteria", "放线菌门", "Taxa", 4, "常见土壤细菌门，许多成员耐干旱、能分解复杂有机质。", "在干旱土壤和深层土壤文献中常作为重要类群。", "门水平解释较粗，必要时看 class/genus 层级。", ("Actinobacteria",), ("Bacteria", "desiccation tolerance")),
    Term("Acidobacteria", "酸杆菌门", "Taxa", 4, "土壤常见细菌门，常与 pH、养分状态和寡营养策略相关。", "适合扩展群落组成随土壤化学变化的解释。", "不同亚群生态差异大，门水平不要过度概括。", ("Acidobacteria",), ("Bacteria", "soil chemistry")),
    Term("Chloroflexi", "绿弯菌门", "Taxa", 4, "代谢类型多样的细菌门，在土壤和沉积物中常见。", "在你的本地稿件中出现频率较高，可能与深层或低养分环境有关。", "需要结合具体纲/属和功能注释解释。", ("Chloroflexi",), ("Bacteria", "subsurface soil")),
    Term("Thaumarchaeota", "奇古菌门", "Taxa", 4, "许多成员参与氨氧化，是土壤氮循环相关古菌的重要类群。", "你的古菌和土壤深度研究中常会遇到。", "分类体系可能更新；写稿时与数据库版本保持一致。", ("Thaumarchaeota",), ("Archaea", "Nitrososphaeria")),
    Term("Crenarchaeota", "泉古菌门", "Taxa", 3, "古菌中的一大类，历史分类中常与多种环境古菌相关。", "在旧数据库或文献中可能高频出现，需要注意与 Thaumarchaeota 等新分类的关系。", "分类名随数据库更新可能变化，图注最好说明注释数据库。", ("Crenarchaeota",), ("Archaea", "Thaumarchaeota")),
    Term("Nitrososphaeria", "亚硝化球菌纲", "Taxa", 4, "常见氨氧化古菌类群，与土壤硝化和氮转化潜力相关。", "你的 archaeal community 和 nitrogen cycling 讨论中重要。", "出现 Nitrososphaeria 不等于硝化速率增强。", ("Nitrososphaeria", "Nitrososphaera"), ("Archaea", "ammonium")),
    Term("methanotroph", "甲烷氧化菌", "Functional guilds", 4, "能利用甲烷作为碳源和能量源的微生物。", "适合 trace-gas oxidation potential 和氧化还原功能 marker 的解释。", "基因存在代表潜力，甲烷氧化通量需独立测定。", ("methanotroph", "methanotrophy"), ("chemolithotrophy", "functional potential")),
    Term("nitrogen cycling", "氮循环", "Biogeochemical functions", 5, "氮在固定、矿化、硝化、反硝化等过程中的形态转化网络。", "你的 NO3、NH4、N transformation markers 和古菌氨氧化都属于这个主题。", "宏基因组数据应写 nitrogen-cycling potential。", ("nitrogen cycling", "N cycle"), ("nitrate", "ammonium", "Nitrososphaeria")),
    Term("sulfur cycling", "硫循环", "Biogeochemical functions", 4, "硫在还原、氧化和同化过程中的转化。", "你的 Fig. 3 sulfur-redox marker heatmap 与 Mno/mineral axis 解释相关。", "marker 丰度支持方向性解释，不证明硫转化速率。", ("sulfur cycling", "sulfur redox", "S cycle"), ("reactive manganese", "chemolithotrophy")),
    Term("carbon acquisition", "碳获取", "Biogeochemical functions", 4, "微生物获得有机或无机碳源的策略和相关基因潜力。", "CAZy、碳降解 marker 和土壤有机质解释都属于这个方向。", "碳获取潜力不等于实际碳分解速率。", ("carbon acquisition", "carbon degradation"), ("CAZy", "soil organic matter")),
    Term("chemolithotrophy", "化能无机营养", "Biogeochemical functions", 4, "利用无机化合物氧化获得能量的代谢方式。", "适合解释贫养、深层、矿物相关或 trace-gas 功能潜力。", "宏基因组中对应基因是潜力线索，不是代谢通量证明。", ("chemolithotrophy", "chemolithotrophic"), ("silicate weathering", "methanotroph")),
    Term("stress tolerance", "胁迫耐受", "Biogeochemical functions", 4, "微生物应对干旱、盐分、氧化、温度等环境压力的生理或遗传能力。", "你的 moisture-conductivity/stress buffering heatmap 可用这个词条解释。", "stress gene 增多只能说明潜在适应或选择信号，不能直接证明胁迫发生强度。", ("stress tolerance", "stress response"), ("osmotic stress", "desiccation tolerance")),
    Term("osmotic stress", "渗透胁迫", "Biogeochemical functions", 4, "由盐分或溶质浓度差异导致细胞水分平衡受压的环境压力。", "与 EC/conductivity、干旱和 stress buffering marker 相关。", "EC 是代理，需谨慎连接到具体渗透机制。", ("osmotic stress", "osmoprotection"), ("electrical conductivity", "stress tolerance")),
    Term("desiccation tolerance", "耐干旱/耐脱水", "Biogeochemical functions", 4, "微生物抵抗低水分或脱水损伤的能力。", "干旱、极端干旱土壤和 Actinobacteria 等类群解释中常见。", "基因或类群模式不能替代生理实验。", ("desiccation tolerance", "desiccation tolerant"), ("hyperarid", "soil moisture")),
    Term("soil organic matter", "土壤有机质", "Soil chemistry", 5, "土壤中动植物和微生物来源有机物及其分解/稳定化产物的总称。", "它连接碳循环、微生物 necromass、矿物保护和土壤发育。", "SOM 是混合库，不同组分周转时间差异很大。", ("soil organic matter", "SOM"), ("microbial necromass", "CAZy")),
    Term("microbial necromass", "微生物残体", "Soil chemistry", 4, "死亡微生物细胞壁、胞内物质和转化残留对土壤有机质的贡献。", "Zotero 中有 microbial necromass 文献，适合连接碳稳定和土壤有机质形成。", "残体贡献通常需要氨基糖、同位素或模型证据支持。", ("microbial necromass", "necromass"), ("soil organic matter", "DNA preservation")),
)


def text_from_docx(path: Path) -> str:
    try:
        with zipfile.ZipFile(path) as archive:
            xml = archive.read("word/document.xml").decode("utf-8", "ignore")
    except Exception:
        return ""
    return html.unescape(re.sub(r"<[^>]+>", " ", xml))


def iter_text_files(root: Path, include_tables: bool = False) -> Iterable[tuple[Path, str]]:
    suffixes = {".md", ".txt", ".r", ".rmd"}
    if include_tables:
        suffixes |= {".csv", ".tsv"}
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [name for name in dirnames if name not in DEFAULT_SKIP_DIRS]
        for filename in filenames:
            path = Path(dirpath) / filename
            suffix = path.suffix.lower()
            if suffix in suffixes:
                try:
                    yield path, path.read_text(errors="ignore")[:800_000]
                except Exception:
                    continue
            elif suffix == ".docx" and not path.name.startswith("~$"):
                text = text_from_docx(path)
                if text:
                    yield path, text[:800_000]


def normalize_document(text: str) -> str:
    text = unicodedata.normalize("NFKC", text).casefold()
    text = re.sub(r"[‐‑‒–—−]", "-", text)
    return re.sub(r"\s+", " ", text).strip()


def deduplicate_documents(documents: Iterable[str]) -> list[str]:
    unique: list[str] = []
    seen: set[str] = set()
    for document in documents:
        normalized = normalize_document(document)
        if not normalized:
            continue
        fingerprint = hashlib.sha256(normalized.encode("utf-8")).hexdigest()
        if fingerprint in seen:
            continue
        seen.add(fingerprint)
        unique.append(normalized)
    return unique


def academia_documents(root: Path, include_tables: bool = False) -> tuple[list[str], int]:
    documents: list[str] = []
    discovered = 0
    for path, body in iter_text_files(root, include_tables=include_tables):
        discovered += 1
        documents.append(f"{path.name}\n{body}")
    return deduplicate_documents(documents), discovered


def zotero_storage_documents(root: Path) -> tuple[list[str], int]:
    names: list[str] = []
    if root.exists():
        for path in root.rglob("*.pdf"):
            names.append(path.stem)
    return deduplicate_documents(names), len(names)


def zotero_api_documents(timeout: float = 2.0) -> list[str]:
    """Best-effort local Zotero title fetch; read-only and fails closed."""
    documents: list[str] = []
    start = 0
    limit = 100
    seen_pages: set[str] = set()
    while start < 10_000:
        url = f"http://127.0.0.1:23119/api/users/0/items?limit={limit}&start={start}&format=json"
        try:
            with urllib.request.urlopen(url, timeout=timeout) as response:
                items = json.loads(response.read().decode("utf-8"))
        except Exception:
            return deduplicate_documents(documents)
        if not isinstance(items, list) or not items:
            break
        page_fingerprint = hashlib.sha256(
            json.dumps(items, ensure_ascii=False, sort_keys=True).encode("utf-8")
        ).hexdigest()
        if page_fingerprint in seen_pages:
            break
        seen_pages.add(page_fingerprint)
        for item in items:
            data = item.get("data", {})
            fields = []
            for key in ("title", "publicationTitle", "filename"):
                value = data.get(key)
                if isinstance(value, str) and value.strip():
                    fields.append(value.strip())
            if fields:
                documents.append("\n".join(fields))
        if len(items) < limit:
            break
        start += limit
    return deduplicate_documents(documents)


AMBIGUOUS_SHORT_ALIASES = {
    "a",
    "c",
    "ca",
    "cl",
    "ec",
    "k",
    "lc",
    "mg",
    "na",
    "nb",
    "pa",
    "sg",
}


def alias_tokens(alias: str) -> tuple[str, ...]:
    tokens = tuple(re.findall(r"[a-z0-9]+", normalize_document(alias)))
    if not tokens or (len(tokens) == 1 and tokens[0] in AMBIGUOUS_SHORT_ALIASES):
        return ()
    return tokens


def source_aliases(entry: Term) -> list[str]:
    aliases = [entry.term]
    generic_single_words = {
        "community",
        "degree",
        "diversity",
        "model",
        "network",
        "richness",
        "scale",
        "standardization",
    }
    for alias in entry.aliases:
        tokens = alias_tokens(alias)
        if not tokens:
            continue
        if len(tokens) == 1 and (len(tokens[0]) <= 2 or tokens[0] in generic_single_words):
            continue
        aliases.append(alias)
    return list(dict.fromkeys(aliases))


def build_alias_trie(entries: Iterable[Term]) -> dict:
    trie: dict = {}
    for entry in entries:
        entry_id = term_id(entry.term)
        for alias in source_aliases(entry):
            tokens = alias_tokens(alias)
            if not tokens:
                continue
            node = trie
            for token in tokens:
                node = node.setdefault(token, {})
            node.setdefault("__terms__", set()).add(entry_id)
    return trie


def count_document_matches(documents: Iterable[str], trie: dict) -> dict[str, int]:
    counts: dict[str, int] = {}
    for document in documents:
        tokens = re.findall(r"[a-z0-9]+", document)
        found: set[str] = set()
        for start in range(len(tokens)):
            node = trie
            for index in range(start, len(tokens)):
                token = tokens[index]
                next_node = node.get(token)
                if next_node is None:
                    break
                node = next_node
                found.update(node.get("__terms__", ()))
        for entry_id in found:
            counts[entry_id] = counts.get(entry_id, 0) + 1
    return counts


def search_url(base: str, query: str) -> str:
    return base + urllib.parse.quote_plus(query)


def term_id(term: str) -> str:
    ascii_term = unicodedata.normalize("NFKD", term).encode("ascii", "ignore").decode("ascii")
    return re.sub(r"[^a-z0-9]+", "-", ascii_term.lower()).strip("-")


def split_list(value: str) -> tuple[str, ...]:
    return tuple(item.strip() for item in re.split(r"[;,]", value or "") if item.strip())


def read_definition_overrides(path: Path) -> dict[str, str]:
    if not path.exists():
        return {}
    rows: dict[str, str] = {}
    lines = path.read_text(encoding="utf-8").splitlines()
    for line_number, line in enumerate(lines[1:], start=2):
        if not line.strip() or line.startswith("#"):
            continue
        try:
            term, definition = line.split("|", 1)
        except ValueError as exc:
            raise ValueError(f"{path}:{line_number}: expected term|definition") from exc
        term = term.strip()
        definition = definition.strip()
        if not term or not definition:
            raise ValueError(f"{path}:{line_number}: term and definition are required")
        if term in rows:
            raise ValueError(f"{path}:{line_number}: duplicate definition for {term}")
        rows[term] = definition
    return rows


def read_extra_terms(path: Path, definition_overrides: dict[str, str]) -> list[Term]:
    if not path.exists():
        return []
    rows: list[Term] = []
    lines = path.read_text(encoding="utf-8").splitlines()
    if not lines:
        return rows
    headers = lines[0].split("|")
    for line in lines[1:]:
        if not line.strip() or line.startswith("#"):
            continue
        values = line.split("|")
        item = dict(zip(headers, values, strict=False))
        term = item.get("term", "").strip()
        if not term:
            continue
        zh = item.get("zh", "").strip() or term
        category = item.get("category", "").strip() or "Ecology"
        importance_text = item.get("importance", "3").strip()
        try:
            importance = int(importance_text)
        except ValueError:
            importance = 3
        related = split_list(item.get("related", ""))
        aliases = split_list(item.get("aliases", ""))
        definition = definition_overrides.get(term, "") or item.get("definition", "").strip()
        if not definition:
            raise ValueError(f"{path}: missing a curated definition for {term!r}")
        rows.append(Term(term, zh, category, importance, definition, "", "", aliases, related))
    return rows


def encyclopedia_for(entry: Term) -> dict[str, str]:
    override = STATISTIC_OVERRIDES.get(entry.term)
    if override:
        return {"plainExplanation": override["plainExplanation"]}
    return {"plainExplanation": entry.definition}


def apply_term_policy(entry: Term) -> Term | None:
    if entry.term in EXCLUDED_SYNONYMS:
        return None
    original_term = entry.term
    if original_term in TERM_RENAMES:
        renamed, renamed_zh = TERM_RENAMES[original_term]
        entry = replace(entry, term=renamed, zh=renamed_zh, aliases=(*entry.aliases, original_term))
    metadata = TERM_METADATA_OVERRIDES.get(entry.term, {})
    if metadata:
        entry = replace(entry, **metadata)
    removed_aliases = ALIAS_REMOVALS.get(entry.term, set())
    if removed_aliases:
        entry = replace(entry, aliases=tuple(alias for alias in entry.aliases if alias not in removed_aliases))
    aliases = tuple(dict.fromkeys((*entry.aliases, *EXTRA_ALIASES.get(entry.term, ()))))
    return replace(entry, aliases=aliases)


def abbreviation_for(entry: Term) -> dict | None:
    candidates = [entry.term, *entry.aliases]
    if "DNA" in entry.term:
        candidates.append("DNA")
    if entry.term == "extracellular DNA":
        candidates.insert(0, "eDNA")
    if entry.term == "environmental DNA":
        candidates.insert(0, "eDNA")
    if entry.term == "intracellular DNA":
        candidates.insert(0, "iDNA")
    if entry.term == "MAGs":
        candidates.insert(0, "MAG")
    for candidate in candidates:
        key = candidate.strip()
        if key in ABBREVIATIONS:
            item = ABBREVIATIONS[key]
            return {
                "short": key,
                "fullName": item["fullName"],
                "zhFullName": item["zhFullName"],
                "parts": [
                    {"letter": letter, "word": word, "meaning": meaning}
                    for letter, word, meaning in item["parts"]
                ],
            }
    return None


def pronunciation_for(entry: Term, abbreviation: dict | None) -> str:
    override = PRONUNCIATION_OVERRIDES.get(entry.term)
    if override:
        return override
    if not abbreviation:
        return entry.term

    term_token = re.sub(r"[^a-z0-9]", "", entry.term.lower())
    short_token = re.sub(r"[^a-z0-9]", "", abbreviation["short"].lower())
    is_primary_abbreviation = term_token in {short_token, f"{short_token}s"}
    if not is_primary_abbreviation:
        return entry.term

    characters = re.findall(r"[A-Za-z]|\d+", abbreviation["short"])
    spoken = []
    for character in characters:
        if character.isdigit():
            spoken.append(character)
        else:
            spoken.append(f"{character.upper()}.")
    return " ".join(spoken)


def record_for(entry: Term, academia_counts: dict[str, int], zotero_counts: dict[str, int]) -> dict:
    aliases = list(dict.fromkeys((entry.term, *entry.aliases)))
    if entry.term == "Mantel test":
        aliases.extend(["mental test", "Mental test"])
        aliases = list(dict.fromkeys(aliases))
    entry_id = term_id(entry.term)
    academia_count = academia_counts.get(entry_id, 0)
    zotero_count = zotero_counts.get(entry_id, 0)
    external_query = entry.term
    encyclopedia = encyclopedia_for(entry)
    abbreviation = abbreviation_for(entry)
    return {
        "id": entry_id,
        "term": entry.term,
        "pronunciation": pronunciation_for(entry, abbreviation),
        "zh": entry.zh,
        "category": entry.category,
        "importance": entry.importance,
        "definition": entry.definition,
        "plainExplanation": encyclopedia["plainExplanation"],
        "abbreviation": abbreviation,
        "searchTerms": aliases[1:],
        "sourceCounts": {
            "academia": academia_count,
            "zotero": zotero_count,
            "total": academia_count + zotero_count,
        },
        "links": {
            "wikipedia": search_url("https://en.wikipedia.org/w/index.php?search=", external_query),
            "video": search_url("https://www.youtube.com/results?search_query=", external_query + " soil microbiology"),
            "bilibili": search_url("https://search.bilibili.com/all?keyword=", external_query + " 微生物 土壤"),
            "baidu": search_url("https://www.baidu.com/s?wd=", external_query + " 土壤 微生物"),
        },
    }


def build(args: argparse.Namespace) -> None:
    academia_root = Path(args.academia_root).expanduser()
    zotero_root = Path(args.zotero_root).expanduser()
    out = Path(args.output)
    summary_out = Path(args.summary_output)

    academia_docs, academia_files_discovered = academia_documents(
        academia_root, include_tables=args.include_tables
    )
    zotero_storage_docs, zotero_pdf_count = zotero_storage_documents(zotero_root)
    zotero_api_docs = zotero_api_documents()
    zotero_docs = deduplicate_documents((*zotero_storage_docs, *zotero_api_docs))

    entries_by_id: dict[str, Term] = {}
    definition_overrides = read_definition_overrides(DEFINITION_OVERRIDES_PATH)
    source_entries = (
        *CATALOG,
        *read_extra_terms(EXTRA_TERMS_PATH, definition_overrides),
        *read_extra_terms(RESEARCH_TERMS_PATH, definition_overrides),
    )
    for source_entry in source_entries:
        if source_entry.term in definition_overrides:
            source_entry = replace(source_entry, definition=definition_overrides[source_entry.term])
        entry = apply_term_policy(source_entry)
        if entry is None:
            continue
        entry_id = term_id(entry.term)
        if not entry_id:
            raise ValueError(f"Cannot build a stable id for {entry.term!r}")
        if entry_id in entries_by_id:
            existing = entries_by_id[entry_id]
            raise ValueError(f"Duplicate visible term id {entry_id!r}: {existing.term!r} and {entry.term!r}")
        if entry.category not in CATEGORY_DESCRIPTIONS:
            raise ValueError(f"Unknown category {entry.category!r} for {entry.term!r}")
        if not 1 <= entry.importance <= 5:
            raise ValueError(f"Importance must be 1-5 for {entry.term!r}")
        entries_by_id[entry_id] = entry

    alias_trie = build_alias_trie(entries_by_id.values())
    academia_counts = count_document_matches(academia_docs, alias_trie)
    zotero_counts = count_document_matches(zotero_docs, alias_trie)
    terms = [
        record_for(entry, academia_counts, zotero_counts)
        for entry in entries_by_id.values()
    ]

    category_order = {
        "DNA pools": 1,
        "Omics": 2,
        "Functional annotation": 3,
        "Functional genes": 4,
        "Statistics": 5,
        "Ecology": 6,
        "Sequencing workflow": 7,
        "Databases": 8,
        "Soil environment": 9,
        "Soil chemistry": 10,
        "Soil physics": 11,
        "Soil mineralogy": 12,
        "Taxa": 13,
        "Functional guilds": 14,
        "Microbial guilds": 15,
        "Biogeochemical functions": 16,
        "Study system": 17,
    }
    terms.sort(key=lambda x: (category_order.get(x["category"], 99), -x["importance"], x["term"].lower()))

    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({"terms": terms}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    top_terms = sorted(terms, key=lambda x: x["sourceCounts"]["total"], reverse=True)[:25]
    summary = {
        "academiaRoot": str(academia_root),
        "zoteroRoot": str(zotero_root),
        "academiaFilesDiscovered": academia_files_discovered,
        "academiaFilesScanned": len(academia_docs),
        "zoteroPdfNamesScanned": zotero_pdf_count,
        "zoteroLocalApiUsed": bool(zotero_api_docs),
        "zoteroLocalApiItemsScanned": len(zotero_api_docs),
        "sourceCountUnit": "distinct documents or references",
        "termCount": len(terms),
        "topLocalTerms": [
            {
                "term": item["term"],
                "academia": item["sourceCounts"]["academia"],
                "zotero": item["sourceCounts"]["zotero"],
                "total": item["sourceCounts"]["total"],
            }
            for item in top_terms
        ],
    }
    summary_out.parent.mkdir(parents=True, exist_ok=True)
    summary_out.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--academia-root", default=str(ACADEMIA_ROOT))
    parser.add_argument("--zotero-root", default=str(ZOTERO_ROOT))
    parser.add_argument("--output", default="data/terms.json")
    parser.add_argument("--summary-output", default="data/source_summary.json")
    parser.add_argument("--include-tables", action="store_true", help="Also scan csv/tsv tables under non-skipped folders.")
    return parser.parse_args()


if __name__ == "__main__":
    build(parse_args())
