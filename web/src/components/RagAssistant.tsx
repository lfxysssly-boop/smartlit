/**
 * @license
 * SPDX-License-Identifier: Apache-2.0
 */

import { useState, useEffect } from "react";
import { Search, BrainCircuit, ShieldAlert, Sparkles, History, CheckCircle, ChevronRight, CornerDownRight, ArrowUpRight, Copy, Check } from "lucide-react";
import { QuestionHistoryItem } from "../types";
import { useToast } from "./Toast";

export default function RagAssistant() {
  const { addToast } = useToast();
  const [question, setQuestion] = useState("新型大语言模型(LLM)对齐技术如何影响学术期刊的同行评审过程？");
  const [scope, setScope] = useState("all");
  const [topK, setTopK] = useState(4);
  const [loading, setLoading] = useState(false);

  // Active answer states
  const [answer, setAnswer] = useState<string>("");
  const [confidence, setConfidence] = useState<number>(94);
  const [sources, setSources] = useState<any[]>([]);
  const [modelUsed, setModelUsed] = useState<string>("Simulation Engine");
  const [tokensUsed, setTokensUsed] = useState<number>(560);

  // Search categories for selection
  const [categories, setCategories] = useState<string[]>([]);
  const [history, setHistory] = useState<QuestionHistoryItem[]>([]);
  const [copied, setCopied] = useState(false);

  useEffect(() => {
    fetchMetadata();
    // Pre-populate RAG with a default demo search
    triggerQuery(null, "新型大语言模型(LLM)对齐技术如何影响学术期刊的同行评审过程？");
  }, []);

  const fetchMetadata = async () => {
    try {
      const res = await fetch("/api/stats");
      const data = await res.json();
      if (data.categories) {
        setCategories(Object.keys(data.categories));
      }
    } catch (e) {
      addToast("error", "操作失败，请检查网络连接");
    }
  };

  const triggerQuery = async (e: React.FormEvent | null, qOverride?: string) => {
    if (e) e.preventDefault();
    const queryStr = qOverride || question;
    if (!queryStr.trim()) return;

    setLoading(true);
    setAnswer("");
    try {
      const res = await fetch("/api/rag/query", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          question: queryStr.trim(),
          scope,
          top_k: topK,
          include_sources: true
        })
      });

      const resData = await res.json();
      if (resData.success) {
        const { answer, confidence, sources, model, tokens_used } = resData.data;
        setAnswer(answer);
        setConfidence(confidence);
        setSources(sources);
        setModelUsed(model);
        setTokensUsed(tokens_used);

        // Add to local history state (session based)
        const newItem: QuestionHistoryItem = {
          id: `history_${Date.now()}`,
          question: queryStr,
          answer,
          confidence,
          timestamp: new Date().toLocaleTimeString(),
          sources: sources.map((s: any) => ({
            title: s.title,
            excerpt: s.excerpt,
            relevance: s.distance
          }))
        };
        setHistory(prev => [newItem, ...prev.slice(0, 4)]);
      }
    } catch (err) {
      addToast("error", "操作失败，请检查网络连接");
      setAnswer("❌ 服务器无法响应或连接断开。请检查网络和 API 配置秘密。");
    } finally {
      setLoading(false);
    }
  };

  const copyAnswer = () => {
    navigator.clipboard.writeText(answer);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };

  return (
    <div className="flex flex-col gap-6 w-full max-w-5xl mx-auto py-2">
      {/* Search Input Section */}
      <div className="bg-white border border-[#c1c8c3]/40 rounded-2xl p-6 shadow-academic">
        <form onSubmit={(e) => triggerQuery(e)} className="space-y-4">
          <div className="flex items-center gap-2 text-[#727974] font-sans text-xs font-semibold uppercase tracking-wider">
            <BrainCircuit className="w-4 h-4 text-[#3d6656]" />
            <span>SmartLit RAG 学术检索大厅</span>
          </div>

          <div className="flex flex-col md:flex-row gap-3">
            {/* Input fields */}
            <div className="flex-1 relative">
              <input
                type="text"
                value={question}
                onChange={(e) => setQuestion(e.target.value)}
                placeholder="键入您的学术提问，进行全文献深度语义交叉对齐..."
                className="w-full bg-[#f1f5f1] border border-[#c1c8c3] rounded-xl pl-4 pr-12 py-3 text-sm focus:ring-1 focus:ring-[#163328] focus:outline-none text-[#181d1a]"
              />
              <button
                type="submit"
                disabled={loading}
                className="absolute right-2.5 top-1/2 -translate-y-1/2 bg-[#163328] hover:bg-[#2d4a3e] text-white p-2 rounded-lg cursor-pointer transition-colors shadow-sm"
              >
                <ArrowUpRight className="w-4 h-4" />
              </button>
            </div>
          </div>

          {/* Configuration sub params */}
          <div className="grid grid-cols-1 md:grid-cols-3 gap-4 pt-1 font-sans text-xs">
            <div>
              <label className="block text-[#424844] font-semibold mb-1">限定过滤范畴 (Category Scope)</label>
              <select
                value={scope}
                onChange={(e) => setScope(e.target.value)}
                className="w-full bg-[#f1f5f1] border border-[#c1c8c3] rounded-xl px-3 py-2 cursor-pointer text-[#424844] focus:outline-none"
              >
                <option value="all">🔍 全库大搜索 (Unrestricted)</option>
                {categories.map((cat, i) => (
                  <option key={i} value={cat}>{cat}</option>
                ))}
              </select>
            </div>

            <div>
              <label className="block text-[#424844] font-semibold mb-1">引用配额限制 (Top-K Retrievings)</label>
              <div className="flex items-center gap-3">
                <input
                  type="range"
                  min="1"
                  max="8"
                  value={topK}
                  onChange={(e) => setTopK(Number(e.target.value))}
                  className="flex-1 accent-[#163328] cursor-pointer"
                />
                <span className="font-mono text-[#163328] font-bold text-center w-8">{topK} 篇</span>
              </div>
            </div>

            <div className="flex items-end">
              <button
                type="submit"
                disabled={loading}
                className="w-full bg-[#163328] hover:bg-[#2d4a3e] text-white rounded-xl py-2.5 font-sans text-xs font-semibold cursor-pointer shadow-sm disabled:opacity-50 transition-colors"
              >
                {loading ? "正在深度检索、整合上下文并生成回答..." : "开始学术问答"}
              </button>
            </div>
          </div>
        </form>
      </div>

      {/* Main Dual Pane Layout */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
        
        {/* Left Card: AI Deep Answer (7 columns) */}
        <section className="lg:col-span-7 bg-white border border-[#c1c8c3]/40 rounded-2xl shadow-academic overflow-hidden min-h-[480px] flex flex-col">
          {/* Answer header */}
          <div className="px-5 py-4 border-b border-[#dfe3e0] bg-[#f1f5f1] flex justify-between items-center relative">
            <h3 className="font-serif text-md font-bold text-[#163328] flex items-center gap-2">
              <Sparkles className="w-4 h-4 text-[#3d6656] animate-pulse" />
              AI 深度解答
              <span className="text-xl ml-1">🐑📚</span>
            </h3>
            
            <div className="flex items-center gap-2">
              <span className="bg-[#bdead5] text-[#254e3f] font-sans text-[10px] font-bold px-2.5 py-1 rounded-full flex items-center gap-1">
                <CheckCircle className="w-3.5 h-3.5" />
                置信度: {confidence}%
              </span>
              <button
                onClick={copyAnswer}
                disabled={!answer}
                className="p-1.5 hover:bg-[#dfe3e0] text-[#163328] rounded-lg transition-colors cursor-pointer"
                title="复制到剪贴板"
              >
                {copied ? <Check className="w-4 h-4 text-[#3d6656]" /> : <Copy className="w-4 h-4" />}
              </button>
            </div>
          </div>

          {/* Markdown area */}
          <div className="p-6 md:p-8 flex-1 overflow-y-auto leading-relaxed">
            {loading ? (
              <div className="flex flex-col items-center justify-center h-60 text-[#727974] gap-3">
                <div className="w-10 h-10 border-4 border-[#a4d0bc] border-t-[#163328] rounded-full animate-spin"></div>
                <p className="font-sans text-xs font-semibold animate-pulse">正在从库内进行多重语义检索（RAG），全速编译学术答案...</p>
              </div>
            ) : answer ? (
              <div className="font-sans text-[14px] text-[#181d1a] space-y-4">
                {answer.split("\n\n").map((para, i) => {
                  if (para.startsWith("##") || para.startsWith("**###")) {
                    return <h4 key={i} className="font-serif text-sm font-bold text-[#163328] pt-2">{para.replace(/#|\*/g, "")}</h4>;
                  }
                  return (
                    <p key={i} className="text-justify leading-relaxed whitespace-pre-line">
                      {para}
                    </p>
                  );
                })}

                {/* Sub-note with models metadata */}
                <div className="pt-6 border-t border-[#ebefeb] mt-6 flex justify-between items-center text-[10px] text-[#727974] font-mono select-none">
                  <span>模型核心: {modelUsed}</span>
                  <span>推理耗额: {tokensUsed} Tokens</span>
                </div>
              </div>
            ) : (
              <div className="flex flex-col items-center justify-center h-60 text-[#727974]">
                <ShieldAlert className="w-10 h-10 stroke-1 mb-2" />
                <p className="text-sm">尚未开始检索提问</p>
                <p className="text-xs">在上方文本框键入任意学术论题，系统将定位相似文献给出高质回答。</p>
              </div>
            )}
          </div>
        </section>

        {/* Right Side: Reference card lists (5 columns) */}
        <aside className="lg:col-span-5 bg-white border border-[#c1c8c3]/40 rounded-2xl p-5 shadow-academic flex flex-col gap-4 max-h-[540px] overflow-y-auto">
          <div className="flex justify-between items-center border-b border-[#dfe3e0] pb-2">
            <h3 className="font-serif text-[#163328] font-bold text-md flex items-center gap-1.5">
              为您找到了以下证据：
            </h3>
            <span className="font-sans text-[10px] font-bold bg-[#ebefeb] border border-[#c1c8c3]/50 text-[#163328] px-2 py-0.5 rounded-full">
              引用 {sources.length} 篇文献
            </span>
          </div>

          <div className="space-y-4 pr-1">
            {sources.map((src, idx) => (
              <div key={idx} className="bg-[#f1f5f1]/40 border border-[#c1c8c3]/30 rounded-xl p-4 flex flex-col relative overflow-hidden transition-all duration-200 hover:shadow-sm">
                <div className="absolute top-0 left-0 w-1 h-full bg-[#163328]"></div>
                
                <div className="flex justify-between items-start mb-2 pl-1.5">
                  <span className="bg-[#163328] text-white font-mono text-[10px] font-bold px-2 py-0.5 rounded-full">
                    [{idx + 1}]
                  </span>
                  <div className="flex items-center gap-1 text-[#3d6656] text-[10px] font-bold">
                    <CheckCircle className="w-3.5 h-3.5" />
                    <span>{src.distance}% 相关度</span>
                  </div>
                </div>

                <h4 className="font-sans text-xs font-bold text-[#163328] line-clamp-1 mb-1 pl-1.5">
                  {src.title}
                </h4>

                <div className="bg-white border border-[#c1c8c3]/20 p-2.5 rounded-lg text-[11px] text-[#424844] leading-relaxed ml-1.5">
                  "{src.excerpt}"
                </div>
              </div>
            ))}

            {sources.length === 0 && (
              <p className="text-xs text-[#727974] italic text-center py-10">等待语义引擎搜索得出文献证据...</p>
            )}
          </div>
        </aside>

      </div>

      {/* Historical Questions timeline bottom (Full scope from screenshots) */}
      {history.length > 0 && (
        <div className="bg-[#f1f5f1] border border-[#c1c8c3]/40 rounded-2xl p-5 shadow-academic flex flex-col gap-3">
          <h3 className="font-serif text-[#163328] font-bold text-sm flex items-center gap-1.5">
            <History className="w-4 h-4 text-[#3d6656]" />
            历史检索记忆流 (History Logs)
          </h3>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
            {history.map((h) => (
              <div 
                key={h.id}
                onClick={() => {
                  setQuestion(h.question);
                  setAnswer(h.answer);
                  setConfidence(h.confidence);
                  setSources(h.sources.map((s, i) => ({
                    title: s.title,
                    excerpt: s.excerpt,
                    distance: s.relevance
                  })));
                }}
                className="bg-white hover:bg-[#c9ead9]/10 border border-[#c1c8c3]/30 rounded-xl p-3 cursor-pointer text-xs transition-all duration-200"
              >
                <div className="flex items-center gap-1.5 text-[#163328] font-bold line-clamp-1 mb-1">
                  <CornerDownRight className="w-3.5 h-3.5 text-[#3d6656]" />
                  <span>{h.question}</span>
                </div>
                <div className="flex justify-between items-center text-[10px] text-[#727974]">
                  <span>检索耗时: {h.timestamp}</span>
                  <span className="font-mono font-bold text-[#3d6656]">{h.confidence}% 置信度</span>
                </div>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
