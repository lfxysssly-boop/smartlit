/**
 * @license
 * SPDX-License-Identifier: Apache-2.0
 */

import { useState, useEffect, useRef } from "react";
import { Upload, Cpu, Pause, Play, Square, Settings, RefreshCw, AlertCircle, FileText, Check } from "lucide-react";
import { AcademicRecord, PipelineProgress } from "../types";
import { useWebSocket } from "./useWebSocket";
import { useToast } from "./Toast";

interface PipelineStatus {
  state: "idle" | "running" | "paused" | "stopped";
  current_file?: string;
  progress: PipelineProgress;
}

export default function LiteratureProcessing() {
  // Manual submission form
  const [title, setTitle] = useState("");
  const [authors, setAuthors] = useState("");
  const [category, setCategory] = useState("LLM评估");
  const [abstract, setAbstract] = useState("");
  const [granularity, setGranularity] = useState<"deep" | "standard" | "light">("standard");

  // Pipeline execution tracking
  const [pipelineState, setPipelineState] = useState<"idle" | "running" | "paused" | "stopped">("idle");
  const [currFile, setCurrFile] = useState<string | undefined>(undefined);
  const [progress, setProgress] = useState<PipelineProgress>({
    total: 0,
    completed: 8,
    failed: 0,
    pending: 0,
    current_stage: "idle"
  });

  const [activeLogs, setActiveLogs] = useState<string[]>([]);
  const [customPaths, setCustomPaths] = useState("~/Documents/文献库");
  const [showManualForm, setShowManualForm] = useState(false);
  const [successMsg, setSuccessMsg] = useState("");

  const logsEndRef = useRef<HTMLDivElement>(null);
  const { connected: wsConnected, progress: wsProgress } = useWebSocket();
  const { addToast } = useToast();

  // Sync intervals
  useEffect(() => {
    fetchLogs();
    fetchStatus();

    const intervalId = setInterval(() => {
      fetchLogs();
      fetchStatus();
    }, 1500);

    return () => clearInterval(intervalId);
  }, []);

  useEffect(() => {
    if (logsEndRef.current) {
      logsEndRef.current.scrollIntoView({ behavior: "smooth" });
    }
  }, [activeLogs]);

  // Fetch API handlers
  const fetchLogs = async () => {
    try {
      const res = await fetch("/api/logs");
      const data = await res.json();
      const logs = data.data?.logs ?? data.logs;
        if (logs) {
          setActiveLogs(logs);
      }
    } catch (e) {
      // Silent fail for polling
    }
  };

  const fetchStatus = async () => {
    try {
      const res = await fetch("/api/pipeline/status");
      const raw = await res.json();
      const statusData = raw.data ?? raw;
      setPipelineState(statusData.state);
      setCurrFile(statusData.current_file);
      setProgress(statusData.progress);
    } catch (w) {
      console.error(w);
    }
  };

  const triggerSingleProcess = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!title.trim()) return;

    try {
      const res = await fetch("/api/process", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          title,
          authors,
          category,
          abstract,
          granularity
        })
      });

      if (res.ok) {
        setTitle("");
        setAuthors("");
        setAbstract("");
        setSuccessMsg("✓ 文献已成功推入智能分析队列，流水线正在启动...");
        setShowManualForm(false);
        fetchStatus();
        fetchLogs();

        setTimeout(() => setSuccessMsg(""), 4000);
      }
    } catch (e) {
      console.error(e);
    }
  };

  const triggerPause = async () => {
    try {
      await fetch("/api/pipeline/pause", { method: "POST" });
      fetchStatus();
    } catch (e) {
      console.error(e);
    }
  };

  const triggerResume = async () => {
    try {
      await fetch("/api/pipeline/resume", { method: "POST" });
      fetchStatus();
    } catch (e) {
      console.error(e);
    }
  };

  const triggerStop = async () => {
    try {
      await fetch("/api/pipeline/stop", { method: "POST" });
      fetchStatus();
    } catch (e) {
      console.error(e);
    }
  };

  const triggerBatchProcess = async () => {
    try {
      const res = await fetch("/api/import/scan", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          scan_dir: customPaths,
          granularity,
          resume: true
        })
      });

      const data = await res.json();
      if (res.ok && data.success) {
        const count = data.data?.count ?? data.data?.scanned ?? "未知数量";
        setSuccessMsg(`✓ 已从 ${customPaths} 扫描并排队 ${count} 份文献。`);
      } else {
        setSuccessMsg(`❌ 扫描失败：${data.detail || data.message || "未知错误"}`);
      }
      fetchStatus();
      fetchLogs();
      setTimeout(() => setSuccessMsg(""), 4000);
    } catch (e) {
      setSuccessMsg("❌ 网络错误，请检查后端服务是否运行。");
      setTimeout(() => setSuccessMsg(""), 4000);
    }
  };

  // Convert progress state name to friendly Chinese label
  const getStageLabel = (stage?: string) => {
    switch (stage) {
      case "ocr": return "OCR 扫描与布局识别中 (1/4)";
      case "layout_parsing": return "文章论断层次解析中 (2/4)";
      case "ai_extraction": return "AI 语义模型提取关键摘要 (3/4)";
      case "indexing": return "嵌入向量化并载入学术图谱中 (4/4)";
      default: return "空闲 (就绪已准备好)";
    }
  };

  // Calculate percentage
  const showProgressBar = progress.pending > 0 || currFile;
  const currentPercentage = showProgressBar 
    ? Math.floor(((progress.completed) / (progress.completed + progress.pending || 10)) * 100)
    : 100;

  return (
    <div className="flex flex-col gap-6 w-full max-w-5xl mx-auto py-2">
      {/* Page Title */}
      <div>
        <div className="inline-flex items-center gap-2 bg-[#c9ead9]/40 text-[#163328] px-4 py-1.5 rounded-full mb-3">
          <span className="text-sm">👋</span>
          <span className="font-sans text-xs font-semibold">您好，教授！今天要开始学术清洗与语义提取吗？</span>
        </div>
        <h1 className="font-serif text-3xl font-bold text-[#163328] mb-1">文献处理流水线</h1>
        <p className="font-sans text-sm text-[#424844]">
          上传学术PDF、格式化EPUB或结构化XML开始处理。系统启动高性能OCR与布局分析，利用 AI 模型提炼事实见解和关联引用。
        </p>
      </div>

      {successMsg && (
        <div className="flex items-center gap-2 bg-[#s-container] bg-[#ebefeb] border border-[#a4d0bc] text-[#163328] p-4 rounded-xl text-sm font-semibold shadow-academic">
          <Check className="w-5 h-5 text-[#3d6656]" />
          {successMsg}
        </div>
      )}

      {/* Asymmetric Bento Layout */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        
        {/* Left Side: Upload Interactivity (7 columns) */}
        <div className="lg:col-span-7 flex flex-col gap-6">
          
          {/* Main Drag-Drop Box */}
          <div className="bg-white border-2 border-dashed border-[#a4d0bc] hover:border-[#163328] rounded-2xl p-8 flex flex-col items-center justify-center text-center transition-all duration-300 shadow-academic relative overflow-hidden group">
            <div className="absolute inset-0 bg-gradient-to-b from-[#c9ead9]/10 to-transparent opacity-0 group-hover:opacity-100 transition-opacity duration-300 pointer-events-none"></div>
            
            <div className="relative z-10 flex flex-col items-center">
              <div className="w-16 h-16 bg-[#c9ead9]/60 rounded-full flex items-center justify-center mb-4 text-[#163328] group-hover:scale-105 transition-transform duration-300 shadow-sm">
                <Upload className="w-8 h-8" />
              </div>
              <h3 className="font-serif text-xl font-bold text-[#163328] mb-1.5">拖拽学术文章至此</h3>
              <p className="font-sans text-xs text-[#424844] mb-6 max-w-md leading-relaxed">
                支持 PDF、EPUB 或 XML 格式。提供多达 100MB 单文件限制，内置学术目录智能匹配，支持不限次数断点续传。
              </p>
              
              <div className="flex gap-3">
                <button 
                  onClick={() => setShowManualForm(!showManualForm)}
                  className="bg-[#163328] hover:bg-[#2d4a3e] text-white px-5 py-2.5 rounded-full font-sans text-xs font-semibold cursor-pointer shadow-sm transition-colors"
                >
                  {showManualForm ? "取消手动录入" : "手动录入手稿"}
                </button>
                <button
                  onClick={triggerBatchProcess}
                  className="bg-[#ebefeb] hover:bg-[#dfe3e0] text-[#163328] border border-[#c1c8c3] px-5 py-2.5 rounded-full font-sans text-xs font-semibold cursor-pointer shadow-sm transition-colors"
                >
                  扫描并处理
                </button>
              </div>
            </div>
          </div>

          {/* Directory Scan Path Config */}
          <div className="bg-white border border-[#c1c8c3]/40 rounded-2xl p-5 shadow-academic flex flex-col gap-3">
            <h4 className="font-sans text-xs font-semibold text-[#163328] uppercase tracking-wider">批量目录扫描偏好</h4>
            <div className="flex gap-2">
              <input
                type="text"
                value={customPaths}
                onChange={(e) => setCustomPaths(e.target.value)}
                placeholder="/user/documents/academic_papers"
                className="flex-1 bg-[#f1f5f1] border border-[#c1c8c3] rounded-xl px-4 py-2 font-mono text-xs text-[#181d1a] focus:outline-none focus:ring-1 focus:ring-[#163328]"
              />
              <button 
                onClick={triggerBatchProcess}
                className="bg-[#3d6656] hover:bg-[#254e3f] text-white rounded-xl px-4 py-2 font-sans text-xs font-semibold shadow-sm transition-colors"
              >
                启动扫描
              </button>
            </div>
            <p className="font-sans text-[11px] text-[#727974]">指定本机绝对目录路径即可开始持续扫描监听，自动匹配分类文件夹结构。</p>
          </div>

          {/* Manual Meta Submission Form Model */}
          {showManualForm && (
            <div className="bg-white border border-[#c1c8c3] rounded-2xl p-6 shadow-academic animate-in fade-in duration-200">
              <div className="flex items-center gap-2 mb-4 pb-2 border-b border-[#dfe3e0]">
                <FileText className="w-5 h-5 text-[#163328]" />
                <h3 className="font-serif text-lg font-bold text-[#163328]">手动录入学术文献属性</h3>
              </div>
              <form onSubmit={triggerSingleProcess} className="space-y-4">
                <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                  <div>
                    <label className="block font-sans text-xs text-[#424844] mb-1 font-semibold">文献标题 (Title) *</label>
                    <input
                      type="text"
                      required
                      value={title}
                      onChange={(e) => setTitle(e.target.value)}
                      placeholder="e.g. Attention is All You Need"
                      className="w-full bg-[#f1f5f1] border border-[#c1c8c3] rounded-xl px-3 py-2 text-xs focus:ring-1 focus:ring-[#163328] focus:outline-none"
                    />
                  </div>
                  <div>
                    <label className="block font-sans text-xs text-[#424844] mb-1 font-semibold">作者与年份 (Authors) *</label>
                    <input
                      type="text"
                      required
                      value={authors}
                      onChange={(e) => setAuthors(e.target.value)}
                      placeholder="e.g. Vaswani et al., 2017"
                      className="w-full bg-[#f1f5f1] border border-[#c1c8c3] rounded-xl px-3 py-2 text-xs focus:ring-1 focus:ring-[#163328] focus:outline-none"
                    />
                  </div>
                </div>

                <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                  <div>
                    <label className="block font-sans text-xs text-[#424844] mb-1 font-semibold">目标学术分类 (Category)</label>
                    <select
                      value={category}
                      onChange={(e) => setCategory(e.target.value)}
                      className="w-full bg-[#f1f5f1] border border-[#c1c8c3] rounded-xl px-3 py-2 text-xs focus:ring-1 focus:ring-[#163328] focus:outline-none cursor-pointer"
                    >
                      <option value="LLM评估">LLM评估</option>
                      <option value="AI生态与伦理">AI生态与伦理</option>
                      <option value="强化学习与对齐">强化学习与对齐</option>
                      <option value="计算机视觉">计算机视觉</option>
                      <option value="其它分类">其它分类</option>
                    </select>
                  </div>
                  <div>
                    <label className="block font-sans text-xs text-[#424844] mb-1 font-semibold">语义提取粒度 (Granularity)</label>
                    <select
                      value={granularity}
                      onChange={(e: any) => setGranularity(e.target.value)}
                      className="w-full bg-[#f1f5f1] border border-[#c1c8c3] rounded-xl px-3 py-2 text-xs focus:ring-1 focus:ring-[#163328] focus:outline-none cursor-pointer"
                    >
                      <option value="deep">深度语义 (完整文献图谱)</option>
                      <option value="standard">标准深度 (摘引、结论、实体整合)</option>
                      <option value="light">轻量快速 (纯文本与文献元数据)</option>
                    </select>
                  </div>
                </div>

                <div>
                  <label className="block font-sans text-xs text-[#424844] mb-1 font-semibold">摘要或论断概括 (Abstract / Core Thesis)</label>
                  <textarea
                    value={abstract}
                    onChange={(e) => setAbstract(e.target.value)}
                    rows={3}
                    placeholder="可在此直接粘贴核心摘要段落以替代文件OCR..."
                    className="w-full bg-[#f1f5f1] border border-[#c1c8c3] rounded-xl px-3 py-2 text-xs focus:ring-1 focus:ring-[#163328] focus:outline-none"
                  />
                </div>

                <div className="flex justify-end gap-2">
                  <button
                    type="button"
                    onClick={() => setShowManualForm(false)}
                    className="bg-[#ebefeb] hover:bg-[#dfe3e0] text-[#163328] font-sans text-xs px-4 py-2 rounded-xl transition-colors"
                  >
                    取消
                  </button>
                  <button
                    type="submit"
                    className="bg-[#163328] hover:bg-[#2d4a3e] text-white font-sans text-xs font-semibold px-5 py-2.5 rounded-xl shadow-sm transition-colors"
                  >
                    提交并排队分析
                  </button>
                </div>
              </form>
            </div>
          )}

        </div>

        {/* Right Side: Status indicators and Scrolled Logs (5 columns) */}
        <div className="lg:col-span-5 flex flex-col gap-6 ">
          
          {/* Active Extraction Monitor Card */}
          <div className="bg-white border border-[#c1c8c3]/40 rounded-2xl p-6 shadow-academic flex flex-col relative overflow-hidden">
            <div className="absolute top-0 left-0 w-full h-[5px] bg-gradient-to-r from-[#163328] to-[#c8f17a]"></div>
            
            <div className="flex justify-between items-start mb-4 mt-1">
              <div>
                <h3 className="font-serif text-lg font-bold text-[#163328]">语义提取状态</h3>
                <p className="font-sans text-[11px] text-[#727974] mt-0.5">多线程异步后台处理机</p>
              </div>
              <span className={`px-2.5 py-1 rounded-full text-[10px] font-bold tracking-widest uppercase flex items-center gap-1 ${
                pipelineState === "running" 
                  ? "bg-[#c9ead9] text-[#163328]" 
                  : pipelineState === "paused" 
                  ? "bg-[#ffdad6] text-[#ba1a1a]" 
                  : "bg-[#e5e9e5] text-[#424844]"
              }`}>
                {pipelineState === "running" && <span className="w-1.5 h-1.5 rounded-full bg-[#163328] animate-ping" />}
                {pipelineState === "running" ? "进行中" : pipelineState === "paused" ? "暂停中" : "就绪端"}
              </span>
            </div>

            {/* Progress segment */}
            <div className="space-y-3 mb-5">
              <div className="flex justify-between font-sans text-xs">
                <span className="text-[#424844] font-medium">总文献整合进度</span>
                <span className="text-[#163328] font-bold">{currentPercentage}%</span>
              </div>
              
              <div className="w-full bg-[#ebefeb] h-3 rounded-full overflow-hidden p-[2px]">
                <div 
                  className="h-full bg-[#163328] rounded-full transition-all duration-700 ease-out relative"
                  style={{ width: `${currentPercentage}%` }}
                >
                  <div className="absolute inset-0 bg-white/20 animate-pulse"></div>
                </div>
              </div>

              <div className="grid grid-cols-3 gap-2 text-center pt-2 border-t border-[#ebefeb]">
                <div>
                  <span className="block font-serif text-lg font-bold text-[#163328]">
                    {progress.completed}
                  </span>
                  <span className="block text-[10px] text-[#727974] uppercase">已完成</span>
                </div>
                <div>
                  <span className="block font-serif text-lg font-bold text-[#727974]">
                    {progress.pending}
                  </span>
                  <span className="block text-[10px] text-[#727974] uppercase">待处理</span>
                </div>
                <div>
                  <span className="block font-serif text-lg font-bold text-[#ba1a1a]">
                    {progress.failed}
                  </span>
                  <span className="block text-[10px] text-[#727974] uppercase">失败量</span>
                </div>
              </div>
            </div>

            {/* Active File Step Card */}
            <div className="bg-[#f1f5f1] border border-[#c1c8c3]/40 rounded-xl p-4 flex flex-col gap-2">
              <div className="flex items-center gap-2 text-[#163328] font-sans text-xs font-semibold">
                <Cpu className="w-4 h-4 animate-spin-slow text-[#3d6656]" />
                <span>当前阶段:</span>
              </div>
              
              <div className="font-sans text-[13px] text-[#181d1a] font-semibold line-clamp-1">
                {currFile || "未加载（等待任务或已就绪）"}
              </div>

              <div className="font-mono text-[11px] text-[#3d6656] bg-white border border-[#c1c8c3]/30 px-2 py-1 rounded-md text-center mt-1">
                {getStageLabel(progress.current_stage)}
              </div>
            </div>

            {/* Buttons control group */}
            <div className="flex gap-2 mt-4 pt-3 border-t border-[#ebefeb]">
              {pipelineState === "running" ? (
                <button
                  onClick={triggerPause}
                  className="flex-1 bg-[#ffdad6] hover:bg-[#ffdad6]/80 text-[#ba1a1a] rounded-xl py-2 flex items-center justify-center gap-1.5 font-sans text-xs font-semibold cursor-pointer transition-all"
                >
                  <Pause className="w-4 h-4" /> 暂停分析
                </button>
              ) : (
                <button
                  onClick={triggerResume}
                  disabled={progress.pending === 0}
                  className="flex-1 bg-[#adcebe] hover:bg-[#99b9a9] text-[#163328] rounded-xl py-2 flex items-center justify-center gap-1.5 font-sans text-xs font-semibold cursor-pointer disabled:opacity-50 disabled:cursor-not-allowed transition-all"
                >
                  <Play className="w-4 h-4" /> 开启 / 恢复
                </button>
              )}

              <button
                onClick={triggerStop}
                disabled={pipelineState === "idle" && progress.pending === 0}
                className="flex-1 bg-[#dfe3e0] hover:bg-[#c1c8c3] text-[#424844] rounded-xl py-2 flex items-center justify-center gap-1.5 font-sans text-xs font-semibold cursor-pointer disabled:opacity-50 disabled:cursor-not-allowed transition-all"
              >
                <Square className="w-4 h-4" /> 暴力掐断
              </button>
            </div>
          </div>

          {/* Dynamic Scrolling Logs Terminal */}
          <div className="bg-[#181d1a] border border-[#2d312f] rounded-2xl p-4 shadow-academic flex flex-col h-60">
            <div className="flex justify-between items-center mb-2 pb-1.5 border-b border-[#2d312f]">
              <div className="flex items-center gap-2">
                <div className="w-2.5 h-2.5 rounded-full bg-[#c8f17a] animate-pulse"></div>
                <span className="font-mono text-[10px] text-[#a4d0bc]">LIVE PIPELINE TERMINAL LOGS</span>
              </div>
              <RefreshCw className="w-3 h-3 text-[#727974] animate-spin-slow" />
            </div>
            
            <div className="flex-1 overflow-y-auto font-mono text-[11px] leading-relaxed text-[#c1c8c3]/90 space-y-2 pr-1 select-none">
              {activeLogs.map((log, index) => (
                <div key={index} className="hover:bg-white/5 px-1 rounded transition-colors break-all">
                  {log.startsWith("[") ? (
                    <span>
                      <span className="text-[#3d6656]">{log.split("]")[0] + "]"}</span>
                      {log.substring(log.indexOf("]") + 1)}
                    </span>
                  ) : (
                    <span>{log}</span>
                  )}
                </div>
              ))}
              <div ref={logsEndRef} />
            </div>
          </div>

        </div>

      </div>
    </div>
  );
}
