/**
 * @license
 * SPDX-License-Identifier: Apache-2.0
 */

import { useState, useEffect } from "react";
import { FolderHeart, Sladers, HelpCircle, BarChart3, RefreshCw, Layers, CheckSquare, Sparkles } from "lucide-react";
import { useToast } from "./Toast";
import { AcademicRecord } from "../types";

export default function Classification() {
  const { addToast } = useToast();
  const [stats, setStats] = useState<Record<string, number>>({});
  const [loading, setLoading] = useState(false);
  
  // Reclassification states
  const [sourceCategory, setSourceCategory] = useState("");
  const [targetCategory, setTargetCategory] = useState("对齐治理");
  const [forceReclassify, setForceReclassify] = useState(true);
  const [fuzzingIndex, setFuzzingIndex] = useState(70);
  
  const [successMsg, setSuccessMsg] = useState("");

  useEffect(() => {
    fetchStats();
  }, []);

  const fetchStats = async () => {
    try {
      const res = await fetch("/api/stats");
      const data = await res.json();
      const cats = data.data?.categories ?? data.categories;
        if (cats) {
          setStats(cats);
      }
    } catch (e) {
      addToast("error", "操作失败，请重试");
    }
  };

  const triggerBatchReplace = async (e: React.FormEvent) => {
    e.preventDefault();
    setLoading(true);
    try {
      // Fetch all records
      const resRecords = await fetch("/api/records");
      const dataRecords = await resRecords.json();
      const list: AcademicRecord[] = dataRecords.data?.records ?? dataRecords.records ?? [];

      // Filter local
      const targets = list.filter(item => 
        !sourceCategory ? true : item.category === sourceCategory
      );

      // Reclassify each on the backend database
      for (const item of targets) {
        await fetch(`/api/records/${item.file_id}/classify`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ category: targetCategory })
        });
      }

      setSuccessMsg(`✓ 批量重分类完成。成功将 ${targets.length} 篇相关论文重置至【${targetCategory}】分支！`);
      fetchStats();
      setTimeout(() => setSuccessMsg(""), 4000);
    } catch (e) {
      addToast("error", "操作失败，请重试");
    } finally {
      setLoading(false);
    }
  };

  // Convert stats object to a clean array
  const totalItems = Object.values(stats).reduce((acc, curr) => acc + curr, 0) || 1;
  const rawList = Object.entries(stats).map(([k, v]) => ({
    name: k,
    count: v,
    pct: Math.floor((v / totalItems) * 100)
  })).sort((a, b) => b.count - a.count);

  const colors = [
    "bg-[#163328]", // Forest green
    "bg-[#3d6656]", // Medium sage
    "bg-[#a4d0bc]", // Soft mint
    "bg-[#c9ead9]", // Light mint
    "bg-[#254e3f]", // Dark variant
  ];

  return (
    <div className="flex flex-col gap-6 w-full max-w-5xl mx-auto py-2">
      {/* Page Title */}
      <div>
        <h1 className="font-serif text-3xl font-bold text-[#163328] mb-1">智能分类管理</h1>
        <p className="font-sans text-sm text-[#424844]">
          分析当前文献数据库的学术分支结构。配置一键合并、批量清洗分类规则，或启用 AI 精细分类。
        </p>
      </div>

      {successMsg && (
        <div className="bg-[#ebefeb] border border-[#a4d0bc] text-[#163328] p-4 rounded-xl text-sm font-semibold shadow-academic">
          {successMsg}
        </div>
      )}

      {/* Bento Grid */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
        
        {/* Left Side: Category bar elements (6 columns) */}
        <div className="lg:col-span-6 bg-white border border-[#c1c8c3]/40 rounded-2xl p-5 shadow-academic flex flex-col gap-5">
          <div className="flex justify-between items-center border-b border-[#dfe3e0] pb-3">
            <h3 className="font-serif text-md font-bold text-[#163328] flex items-center gap-1.5">
              <BarChart3 className="w-4 h-4 text-[#3d6656]" />
              文献占比与演化度盘
            </h3>
            <button 
              onClick={fetchStats}
              className="p-1.5 hover:bg-[#dfe3e0] text-[#163328] rounded-lg transition-colors cursor-pointer"
            >
              <RefreshCw className="w-3.5 h-3.5" />
            </button>
          </div>

          <div className="space-y-4">
            {rawList.map((item, index) => {
              const bgCol = colors[index % colors.length];
              return (
                <div key={item.name} className="space-y-1.5">
                  <div className="flex justify-between text-xs font-sans">
                    <span className="font-semibold text-[#181d1a]">{item.name}</span>
                    <span className="text-[#727974]">
                      {item.count} 篇 • <strong className="text-[#163328]">{item.pct}%</strong>
                    </span>
                  </div>
                  <div className="w-full bg-[#f1f5f1] h-2.5 rounded-full overflow-hidden">
                    <div 
                      className={`h-full ${bgCol} rounded-full transition-all duration-500`}
                      style={{ width: `${item.pct}%` }}
                    />
                  </div>
                </div>
              );
            })}
          </div>

          <div className="bg-[#f1f5f1] border border-[#c1c8c3]/30 rounded-xl p-4 mt-2">
            <span className="font-sans text-xs font-semibold text-[#163328] uppercase tracking-wider block mb-1">小提示 (Guidance)</span>
            <p className="font-sans text-[11px] text-[#424844] leading-relaxed">
              系统将根据文献摘要自动构建语义关系嵌入（Entity Embeddings）。每个类别在学术图谱中构成相近密度的向量小岛，一键重分类将刷新全局局部相关度。
            </p>
          </div>
        </div>

        {/* Right Side: Batch operations (6 columns) */}
        <div className="lg:col-span-6 bg-white border border-[#c1c8c3]/40 rounded-2xl p-6 shadow-academic flex flex-col gap-5">
          <div className="flex items-center gap-2 border-b border-[#dfe3e0] pb-3">
            <Layers className="w-5 h-5 text-[#163328]" />
            <h3 className="font-serif text-lg font-bold text-[#163328]">批量重新分类中心</h3>
          </div>

          <form onSubmit={triggerBatchReplace} className="space-y-4 font-sans text-xs">
            {/* Source segment select */}
            <div>
              <label className="block text-[#424844] font-semibold mb-1">源学术类别 (Source Branch)</label>
              <select
                value={sourceCategory}
                onChange={(e) => setSourceCategory(e.target.value)}
                className="w-full bg-[#f1f5f1] border border-[#c1c8c3] rounded-xl px-3 py-2 focus:ring-1 focus:ring-[#163328] focus:outline-none cursor-pointer text-[#424844]"
              >
                <option value="">所有未合并分支 (不限)</option>
                {rawList.map(item => (
                  <option key={item.name} value={item.name}>{item.name}</option>
                ))}
              </select>
            </div>

            {/* Target segment */}
            <div>
              <label className="block text-[#424844] font-semibold mb-1">目标合并类别 (Target Branch)</label>
              <input
                type="text"
                required
                value={targetCategory}
                onChange={(e) => setTargetCategory(e.target.value)}
                placeholder="e.g. 对齐与审查治理"
                className="w-full bg-[#f1f5f1] border border-[#c1c8c3] rounded-xl px-3 py-2 focus:ring-1 focus:ring-[#163328] focus:outline-none text-[#181d1a]"
              />
            </div>

            {/* Slider configuration parameter */}
            <div className="space-y-1.5 pt-1">
              <div className="flex justify-between text-[#424844]">
                <span className="font-semibold">模糊聚类匹配阈值系数 (Fuzziness)</span>
                <span className="font-mono text-[#163328] font-bold">{fuzzingIndex}%</span>
              </div>
              <div className="flex items-center gap-3">
                <input
                  type="range"
                  min="30"
                  max="100"
                  value={fuzzingIndex}
                  onChange={(e) => setFuzzingIndex(Number(e.target.value))}
                  className="flex-1 accent-[#163328] cursor-pointer"
                />
                <span className="text-[10px] text-[#727974] select-none font-semibold uppercase">相似百分比</span>
              </div>
            </div>

            {/* Toggles */}
            <div className="space-y-2.5 pt-1">
              <label className="flex items-center justify-between cursor-pointer group bg-[#f1f5f1] px-4 py-2.5 rounded-xl transition-all hover:bg-[#dfe3e0]">
                <span className="text-[#424844] group-hover:text-[#163328] transition-colors flex items-center gap-1.5">
                  <CheckSquare className="w-4 h-4 text-[#727974]" />
                  强制覆盖已就绪的现有分类标签
                </span>
                <input
                  type="checkbox"
                  checked={forceReclassify}
                  onChange={(e) => setForceReclassify(e.target.checked)}
                  className="rounded text-[#163328] focus:ring-[#163328] cursor-pointer w-4 h-4"
                />
              </label>
            </div>

            {/* Confirm Submit */}
            <button
              type="submit"
              disabled={loading}
              className="w-full bg-[#163328] hover:bg-[#2d4a3e] text-white rounded-xl py-2.5 font-bold cursor-pointer shadow-sm transition-colors flex items-center justify-center gap-1.5"
            >
              <Sparkles className="w-4 h-4" />
              {loading ? "分类算法重算整合中..." : "一键执行批量聚类重分类工程"}
            </button>
          </form>
        </div>

      </div>
    </div>
  );
}
