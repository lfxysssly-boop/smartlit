/**
 * @license
 * SPDX-License-Identifier: Apache-2.0
 */

import { useState, useEffect } from "react";
import { Sliders, HelpCircle, Save, ArrowRightLeft, ShieldCheck, ToggleLeft, ToggleRight, Loader } from "lucide-react";
import { SystemConfig } from "../types";

export default function SettingsPanel() {
  const [level, setLevel] = useState<"basic" | "advanced" | "expert">("basic");
  
  // Settings values mapping
  const [scanPath, setScanPath] = useState("~/Documents/文献库");
  const [autoClassify, setAutoClassify] = useState(true);
  const [granularity, setGranularity] = useState<"deep" | "standard" | "light">("standard");
  const [aiModelName, setAiModelName] = useState("gpt-4o-mini");
  const [obsidianVault, setObsidianVault] = useState("~/Documents/ObsidianVault");
  
  // Advanced parameters
  const [minerUPath, setMinerUPath] = useState("/usr/bin/mineru");
  const [pdfOcrEngine, setPdfOcrEngine] = useState("rapid_ocr");
  const [chunkOverlap, setChunkOverlap] = useState(200);
  const [maxConcurrency, setMaxConcurrency] = useState(4);
  const [apiTimeout, setApiTimeout] = useState(45);

  const [saving, setSaving] = useState(false);
  const [validateStatus, setValidateStatus] = useState<any | null>(null);

  useEffect(() => {
    fetchConfigs();
  }, []);

  const fetchConfigs = async () => {
    try {
      const res = await fetch("/api/config");
      const raw = await res.json();
      const cfg = raw.data ?? raw;
      setScanPath(cfg.scan?.scan_dir ?? "~/Documents/文献库");
      setAutoClassify(cfg.scan?.watch_mode ?? true);
      setGranularity(cfg.ai?.default_granularity ?? "standard");
      setAiModelName(cfg.ai?.model ?? "gpt-4o-mini");
      setObsidianVault(cfg.obsidian?.vault_path ?? "");
    } catch (e) {
      // silent fail
    }
  };

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    setValidateStatus(null);

    try {
      const res = await fetch("/api/config/validate", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          scan: { scan_dir: scanPath, watch_mode: autoClassify },
          ai: { model: aiModelName, default_granularity: granularity },
          obsidian: { vault_path: obsidianVault },
          minerUPath,
          pdfOcrEngine,
          chunkOverlap,
          maxConcurrency,
          apiTimeout
        })
      });

      const resData = await res.json();
      setValidateStatus(resData);
      if (resData.valid) {
        alert("✓ 系统设置已成功匹配、保存并在后台重载生效。");
      }
    } catch (err) {
      console.error(err);
    } finally {
      setSaving(false);
    }
  };

  const loadDefaults = () => {
    if (confirm("提示：确定要重置当前设置，加载系统预设的默认参数吗？")) {
      setScanPath("~/Documents/文献库");
      setAutoClassify(true);
      setGranularity("standard");
      setAiModelName("gpt-4o-mini");
      setObsidianVault("~/Documents/ObsidianVault");
      setMinerUPath("/usr/bin/mineru");
      setPdfOcrEngine("rapid_ocr");
      setChunkOverlap(200);
      setMaxConcurrency(4);
      setApiTimeout(45);
      setValidateStatus(null);
    }
  };

  return (
    <div className="flex flex-col gap-6 w-full max-w-5xl mx-auto py-2">
      {/* Page Title */}
      <div className="flex flex-col md:flex-row md:items-end justify-between gap-4">
        <div>
          <h1 className="font-serif text-3xl font-bold text-[#163328] mb-1">系统设置偏好中心</h1>
          <p className="font-sans text-sm text-[#424844]">
            在此可以针对系统基础参数、本地 OCR 解析参数及 AI 模型提取深度开展多层精细化管控。
          </p>
        </div>

        {/* Level toggle sub header */}
        <div className="flex border border-[#c1c8c3] rounded-xl p-[3px] bg-white text-xs font-sans">
          <button
            onClick={() => setLevel("basic")}
            className={`px-3 py-1.5 rounded-lg cursor-pointer font-semibold transition-all ${
              level === "basic" ? "bg-[#163328] text-white" : "text-[#727974] hover:text-[#163328]"
            }`}
          >
            基础指标
          </button>
          <button
            onClick={() => setLevel("advanced")}
            className={`px-3 py-1.5 rounded-lg cursor-pointer font-semibold transition-all ${
              level === "advanced" ? "bg-[#163328] text-white" : "text-[#727974] hover:text-[#163328]"
            }`}
          >
            高级调优
          </button>
          <button
            onClick={() => setLevel("expert")}
            className={`px-3 py-1.5 rounded-lg cursor-pointer font-semibold transition-all ${
              level === "expert" ? "bg-[#163328] text-white" : "text-[#727974] hover:text-[#163328]"
            }`}
          >
            专家定制
          </button>
        </div>
      </div>

      {/* Main Configurations Form */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
        
        {/* Input Forms (8 columns) */}
        <form onSubmit={handleSave} className="lg:col-span-8 bg-white border border-[#c1c8c3]/40 rounded-2xl p-6 shadow-academic space-y-6">
          <div className="flex items-center gap-2 border-b border-[#dfe3e0] pb-3">
            <Sliders className="w-5 h-5 text-[#163328]" />
            <h3 className="font-serif text-lg font-bold text-[#163328]">
              {level === "basic" ? "系统核心参数配置" : level === "advanced" ? "高级语义引擎参数调优" : "专家级内核底层定制"}
            </h3>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-4 text-xs font-sans">
            
            {/* Level 1: Basic controls */}
            {level === "basic" && (
              <>
                <div className="md:col-span-2">
                  <label className="block text-[#424844] font-semibold mb-1">本机扫描监护绝对目录 (Scan Directory)</label>
                  <input
                    type="text"
                    required
                    value={scanPath}
                    onChange={(e) => setScanPath(e.target.value)}
                    placeholder="/user/documents/academic_papers"
                    className="w-full bg-[#f1f5f1] border border-[#c1c8c3] rounded-xl px-4 py-2 focus:ring-1 focus:ring-[#163328]"
                  />
                  <span className="block text-[10px] text-[#727974] mt-1">
                    系统在此绝对物理目录监听新上传或新增加入的学生论著、科技报告进行全自动化 OCR 流洗。
                  </span>
                </div>

                <div className="md:col-span-2">
                  <label className="block text-[#424844] font-semibold mb-1">本地 Obsidian 库地址 (Obsidian Vault Path)</label>
                  <input
                    type="text"
                    required
                    value={obsidianVault}
                    onChange={(e) => setObsidianVault(e.target.value)}
                    placeholder="/user/obsidian/vault"
                    className="w-full bg-[#f1f5f1] border border-[#c1c8c3] rounded-xl px-4 py-2 focus:ring-1 focus:ring-[#163328]"
                  />
                  <span className="block text-[10px] text-[#727974] mt-1">
                    指定本地卡片库绝对地址，自动在此目录下创建 Markdown 卡片、双链架构及学者知识脑图。
                  </span>
                </div>

                <div>
                  <label className="block text-[#424844] font-semibold mb-1">处理粒度深浅设置 (Pipeline Depth)</label>
                  <select
                    value={granularity}
                    onChange={(e: any) => setGranularity(e.target.value)}
                    className="w-full bg-[#f1f5f1] border border-[#c1c8c3] rounded-xl px-3 py-2 cursor-pointer focus:ring-1 focus:ring-[#163328]"
                  >
                    <option value="deep">深度语义 (抽取所有段落、提炼实体与引文闭环)</option>
                    <option value="standard">标准语义 (摘要归因、关键要素、自动贴标)</option>
                    <option value="light">快速轻便 (元数据提取、仅基础OCR)</option>
                  </select>
                </div>

                <div>
                  <label className="block text-[#424844] font-semibold mb-1">默认 AI 研讨模型选择 (Default Generator LLM)</label>
                  <select
                    value={aiModelName}
                    onChange={(e) => setAiModelName(e.target.value)}
                    className="w-full bg-[#f1f5f1] border border-[#c1c8c3] rounded-xl px-3 py-2 cursor-pointer focus:ring-1 focus:ring-[#163328]"
                  >
                    <option value="gpt-4o-mini">gpt-4o-mini (响应敏捷且性价比高)</option>
                    <option value="gpt-4o">gpt-4o (强大的多模态推理能力)</option>
                    <option value="gpt-4.1-mini">gpt-4.1-mini (新一代轻量高效)</option>
                  </select>
                </div>

                <div className="md:col-span-2">
                  <label className="flex items-center justify-between cursor-pointer group bg-[#f1f5f1] px-4 py-3 rounded-xl">
                    <span className="text-[#424844] font-semibold">
                      全自动化贴标智能大分类 (Auto Classification)
                    </span>
                    <input
                      type="checkbox"
                      checked={autoClassify}
                      onChange={(e) => setAutoClassify(e.target.checked)}
                      className="rounded text-[#163328] focus:ring-[#163328]"
                    />
                  </label>
                </div>
              </>
            )}

            {/* Level 2: Advanced configurations */}
            {level === "advanced" && (
              <>
                <div>
                  <label className="block text-[#424844] font-semibold mb-1">MinerU 编译路径(MinerU Tool Executable)</label>
                  <input
                    type="text"
                    value={minerUPath}
                    onChange={(e) => setMinerUPath(e.target.value)}
                    className="w-full bg-[#f1f5f1] border border-[#c1c8c3] rounded-xl px-4 py-2"
                  />
                </div>

                <div>
                  <label className="block text-[#424844] font-semibold mb-1">OCR 渲染扫描底牌 (Ocr Engine Engine)</label>
                  <select
                    value={pdfOcrEngine}
                    onChange={(e) => setPdfOcrEngine(e.target.value)}
                    className="w-full bg-[#f1f5f1] border border-[#c1c8c3] rounded-xl px-3 py-2 cursor-pointer"
                  >
                    <option value="rapid_ocr">Rapid OCR (自研多维高速开源版)</option>
                    <option value="pandoc">Pandoc Structured layout</option>
                    <option value="pdfminer">PdfMiner Parser (快速原始层)</option>
                  </select>
                </div>

                <div>
                  <label className="block text-[#424844] font-semibold mb-1">向量文档分块合并重叠数 (Overlap Chunks Size)</label>
                  <div className="flex items-center gap-3">
                    <input
                      type="range"
                      min="50"
                      max="500"
                      step="50"
                      value={chunkOverlap}
                      onChange={(e) => setChunkOverlap(Number(e.target.value))}
                      className="flex-grow accent-[#163328] cursor-pointer"
                    />
                    <span className="font-mono text-[#163328] font-bold w-12 text-center">{chunkOverlap} 词</span>
                  </div>
                </div>

                <div>
                  <label className="block text-[#424844] font-semibold mb-1">同时异步解析并行路数 (Max Workers Concurrency)</label>
                  <select
                    value={maxConcurrency}
                    onChange={(e) => setMaxConcurrency(Number(e.target.value))}
                    className="w-full bg-[#f1f5f1] border border-[#c1c8c3] rounded-xl px-3 py-2"
                  >
                    <option value={1}>1 线程路速 (对机能极度节省)</option>
                    <option value={2}>2 线程并发</option>
                    <option value={4}>4 全速超线程并发加速</option>
                  </select>
                </div>
              </>
            )}

            {/* Level 3: Expert configurations */}
            {level === "expert" && (
              <>
                <div>
                  <label className="block text-[#424844] font-semibold mb-1">API 限制掐断阈值 (Request Absolute Timeout)</label>
                  <div className="flex items-center gap-3">
                    <input
                      type="range"
                      min="15"
                      max="120"
                      step="5"
                      value={apiTimeout}
                      onChange={(e) => setApiTimeout(Number(e.target.value))}
                      className="flex-grow accent-[#163328] cursor-pointer"
                    />
                    <span className="font-mono text-[#163328] font-bold w-12 text-center">{apiTimeout} 秒</span>
                  </div>
                </div>

                <div>
                  <label className="block text-[#424844] font-semibold mb-1">AI 深度学习向量编码维度 (Embedding Dim)</label>
                  <input
                    type="text"
                    disabled
                    value="1536 阶 (Google Dynamic Embedding 标准版)"
                    className="w-full bg-[#dfe3e0]/60 border border-[#c1c8c3]/60 text-[#727974] rounded-xl px-4 py-2 capitalize select-none cursor-not-allowed"
                  />
                </div>

                <div className="md:col-span-2 p-4 bg-[#ffdad6]/20 border border-[#ba1a1a]/40 text-[#ba1a1a] rounded-xl italic">
                  警告：专家定制参数由于直插系统内核层，不当参数设定可能直接引发语义分块缺失、超时。不熟悉底层框架的学者建议维持默认参数。
                </div>
              </>
            )}

          </div>

          {/* Action Save Group */}
          <div className="flex justify-end gap-3 border-t border-[#ebefeb] pt-4">
            <button
              type="button"
              onClick={loadDefaults}
              className="bg-[#ebefeb] hover:bg-[#dfe3e0] text-[#163328] rounded-xl px-5 py-2.5 font-sans text-xs font-semibold cursor-pointer border border-[#c1c8c3]/40 transition-colors"
            >
              加载默认参数
            </button>
            <button
              type="submit"
              disabled={saving}
              className="bg-[#163328] hover:bg-[#2d4a3e] text-white rounded-xl px-6 py-2.5 font-sans text-xs font-semibold cursor-pointer shadow-md transition-colors flex items-center justify-center gap-1.5"
            >
              {saving ? (
                <>
                  <Loader className="w-4 h-4 animate-spin" />
                  验证保存设置中...
                </>
              ) : (
                <>
                  <Save className="w-4 h-4" />
                  保存并重载配置
                </>
              )}
            </button>
          </div>
        </form>

        {/* Right side check status alerts (4 columns) */}
        <aside className="lg:col-span-4 bg-white border border-[#c1c8c3]/40 rounded-2xl p-5 shadow-academic flex flex-col gap-4">
          <h3 className="font-serif text-[#163328] font-bold text-md border-b border-[#dfe3e0] pb-2">校核器评估结果 (Audit Output)</h3>

          {validateStatus ? (
            <div className="space-y-4 font-sans text-xs">
              {validateStatus.valid ? (
                <div className="bg-[#f0f9f4] border border-[#bdead5] p-4 rounded-xl text-[#254e3f] flex items-start gap-2.5">
                  <ShieldCheck className="w-5 h-5 text-[#3d6656] shrink-0 mt-0.5" />
                  <div>
                    <span className="font-bold block mb-0.5">✓ 逻辑评估完全合规</span>
                    <p className="text-[11px] leading-relaxed">您的相对物理路径经审核合法有效。已成功通知后台 OCR 扫描器与 Obsidian 双链节点绑定重载。</p>
                  </div>
                </div>
              ) : (
                <div className="bg-[#ffdad6]/40 border border-[#ba1a1a]/20 p-4 rounded-xl text-[#ba1a1a] flex items-start gap-2.5">
                  <ShieldCheck className="w-5 h-5 text-[#ba1a1a] shrink-0 mt-0.5" />
                  <div>
                    <span className="font-bold block mb-0.5">❌ 参数合规校核失败</span>
                    <ul className="list-disc pl-4 space-y-1 text-[11px] leading-relaxed">
                      {validateStatus.errors.map((err: string, i: number) => (
                        <li key={i}>{err}</li>
                      ))}
                    </ul>
                  </div>
                </div>
              )}

              <div className="bg-[#f1f5f1] border border-[#c1c8c3]/30 p-3.5 rounded-xl space-y-2">
                <span className="font-mono text-[10px] text-[#727974] uppercase tracking-wider block">系统调试信号灯</span>
                <div className="flex justify-between items-center text-[11px]">
                  <span>1. API 连通状态:</span>
                  <strong className="text-[#3d6656]">已连接</strong>
                </div>
                <div className="flex justify-between items-center text-[11px]">
                  <span>2. 配置加载来源:</span>
                  <strong className="text-[#3d6656]">GET /api/config</strong>
                </div>
                <div className="flex justify-between items-center text-[11px]">
                  <span>3. 校核接口:</span>
                  <strong className="text-[#3d6656]">POST /api/config/validate</strong>
                </div>
              </div>
            </div>
          ) : (
            <div className="flex flex-col items-center justify-center py-20 text-[#727974] gap-2 text-center h-full">
              <ShieldCheck className="w-10 h-10 stroke-1" />
              <p className="text-[12px] font-semibold">等待配置校核评估</p>
              <p className="text-[11px] leading-relaxed">变更左侧表单并且点击【保存并重载配置】后，系统将自动发起实时校核并在此吐出详细诊断。</p>
            </div>
          )}
        </aside>

      </div>
    </div>
  );
}
