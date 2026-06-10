/**
 * @license
 * SPDX-License-Identifier: Apache-2.0
 */

import { useState, useEffect } from "react";
import { Search, Filter, BookOpen, Database, Trash2, RefreshCw, ChevronDown, ChevronUp, Download, Eye, Tag, Globe, FileSpreadsheet } from "lucide-react";
import { AcademicRecord } from "../types";

export default function LiteratureLibrary() {
  const [records, setRecords] = useState<AcademicRecord[]>([]);
  const [loading, setLoading] = useState(false);

  // Search and Filter variables
  const [keyword, setKeyword] = useState("");
  const [selectedCategory, setSelectedCategory] = useState("");
  const [selectedYear, setSelectedYear] = useState("");

  // Sidebar or selected detailed record
  const [selectedRecord, setSelectedRecord] = useState<AcademicRecord | null>(null);
  const [activeTabSub, setActiveTabSub] = useState<"abstract" | "findings">("abstract");

  // Reclassification states
  const [reclassInput, setReclassInput] = useState("");
  const [isSyncing, setIsSyncing] = useState<string | null>(null);

  // Static list categories
  const categories = ["LLM评估", "AI生态与伦理", "强化学习与对齐", "计算机视觉", "AI伦理与生态", "学术伦理与偏好设置"];

  useEffect(() => {
    fetchRecords();
  }, [selectedCategory, selectedYear]);

  const fetchRecords = async () => {
    setLoading(true);
    try {
      const query = new URLSearchParams();
      if (keyword) query.append("search", keyword);
      if (selectedCategory) query.append("category", selectedCategory);
      if (selectedYear) query.append("year", selectedYear);

      const res = await fetch(`/api/records?${query.toString()}`);
      const data = await res.json();
      const recs = data.data?.records ?? data.records;
        if (recs) {
          setRecords(recs);
        // By default, select the first record as reading context
        const recs = data.data?.records ?? data.records;
        if (recs && recs.length > 0 && !selectedRecord) {
          setSelectedRecord(recs[0]);
        }
      }
    } catch (e) {
      console.error(e);
    } finally {
      setLoading(false);
    }
  };

  const handleSearchKeyPress = (e: React.KeyboardEvent) => {
    if (e.key === "Enter") {
      fetchRecords();
    }
  };

  const syncToObsidian = async (id: string) => {
    setIsSyncing(id);
    try {
      const res = await fetch(`/api/records/${id}/sync`, { method: "POST" });
      if (res.ok) {
        alert("✓ 成功将该文献的核心元数据同步到本地 Obsidian 双链库中！");
      }
    } catch (e) {
      console.error(e);
    } finally {
      setIsSyncing(null);
    }
  };

  const classifyRecord = async (id: string) => {
    if (!reclassInput.trim()) return;
    try {
      const res = await fetch(`/api/records/${id}/classify`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ category: reclassInput.trim() })
      });
      if (res.ok) {
        setReclassInput("");
        fetchRecords();
        // Refresh detail card
        const updatedRes = await fetch(`/api/status/${id}`);
        const updated = await updatedRes.json();
        setSelectedRecord(updated);
      }
    } catch (e) {
      console.error(e);
    }
  };

  const triggerExport = (format: "bib" | "ris" | "csv" | "json") => {
    window.open(`/api/export/${format}`, "_blank");
  };

  return (
    <div className="flex flex-col gap-6 w-full max-w-5xl mx-auto py-2">
      {/* Page Title */}
      <div className="flex flex-col md:flex-row md:items-end justify-between gap-4">
        <div>
          <h1 className="font-serif text-3xl font-bold text-[#163328] mb-1">我的学术书库</h1>
          <p className="font-sans text-sm text-[#424844]">
            检索和管理所有已解析的学术成果，查漏补缺。支持文献全方位检索、卡片内容审查，一键生成 LaTeX 引用格式。
          </p>
        </div>
        
        {/* Export formatting group */}
        <div className="flex items-center gap-2">
          <span className="font-sans text-xs text-[#727974] font-semibold uppercase">下载导出：</span>
          <button 
            onClick={() => triggerExport("bib")}
            className="bg-[#ebefeb] hover:bg-[#dfe3e0] text-[#163328] border border-[#c1c8c3] rounded-xl px-2.5 py-1.5 font-sans text-xs font-semibold cursor-pointer transition-colors flex items-center gap-1"
          >
            <Download className="w-3.5 h-3.5" /> BIB
          </button>
          <button 
            onClick={() => triggerExport("ris")}
            className="bg-[#ebefeb] hover:bg-[#dfe3e0] text-[#163328] border border-[#c1c8c3] rounded-xl px-2.5 py-1.5 font-sans text-xs font-semibold cursor-pointer transition-colors flex items-center gap-1"
          >
            <Download className="w-3.5 h-3.5" /> RIS
          </button>
          <button 
            onClick={() => triggerExport("csv")}
            className="bg-[#ebefeb] hover:bg-[#dfe3e0] text-[#163328] border border-[#c1c8c3] rounded-xl px-2.5 py-1.5 font-sans text-xs font-semibold cursor-pointer transition-colors flex items-center gap-1"
          >
            <FileSpreadsheet className="w-3.5 h-3.5" /> CSV
          </button>
        </div>
      </div>

      {/* Advanced Filter Header */}
      <div className="bg-white border border-[#c1c8c3]/40 rounded-2xl p-4 shadow-academic grid grid-cols-1 md:grid-cols-12 gap-3 items-center">
        {/* Search */}
        <div className="md:col-span-5 relative">
          <input
            type="text"
            value={keyword}
            onChange={(e) => setKeyword(e.target.value)}
            onKeyDown={handleSearchKeyPress}
            placeholder="搜索文章名称、作者或摘要结论..."
            className="w-full bg-[#f1f5f1] border border-[#c1c8c3] rounded-xl pl-10 pr-4 py-2 text-xs focus:ring-1 focus:ring-[#163328] focus:outline-none placeholder-[#727974]"
          />
          <Search className="w-4 h-4 text-[#727974] absolute left-3.5 top-1/2 -translate-y-1/2" />
        </div>

        {/* Categories select */}
        <div className="md:col-span-3">
          <select
            value={selectedCategory}
            onChange={(e) => setSelectedCategory(e.target.value)}
            className="w-full bg-[#f1f5f1] border border-[#c1c8c3] rounded-xl py-2 px-3 text-xs focus:ring-1 focus:ring-[#163328] focus:outline-none cursor-pointer text-[#424844]"
          >
            <option value="">所有学术分支</option>
            {categories.map((cat, i) => (
              <option key={i} value={cat}>{cat}</option>
            ))}
          </select>
        </div>

        {/* Year select */}
        <div className="md:col-span-2">
          <select
            value={selectedYear}
            onChange={(e) => setSelectedYear(e.target.value)}
            className="w-full bg-[#f1f5f1] border border-[#c1c8c3] rounded-xl py-2 px-3 text-xs focus:ring-1 focus:ring-[#163328] focus:outline-none cursor-pointer text-[#424844]"
          >
            <option value="">所有发表年份</option>
            <option value="2024">2024 年</option>
            <option value="2023">2023 年</option>
            <option value="2022">2022 年</option>
            <option value="2021">2021 年</option>
            <option value="2017">2017 年</option>
          </select>
        </div>

        {/* Action Button */}
        <div className="md:col-span-2 flex gap-2">
          <button
            onClick={fetchRecords}
            className="flex-1 bg-[#163328] hover:bg-[#2d4a3e] text-white rounded-xl py-2 text-xs font-semibold cursor-pointer shadow-sm transition-colors flex items-center justify-center gap-1"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${loading ? "animate-spin" : ""}`} /> 检索
          </button>
        </div>
      </div>

      {/* Main Dual Pane Grid (Browsing & Detail Collapsed Panels) */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
        
        {/* Left Side: Table List (7 columns) */}
        <div className="lg:col-span-7 bg-white border border-[#c1c8c3]/40 rounded-2xl shadow-academic overflow-hidden">
          <div className="p-4 border-b border-[#dfe3e0] bg-[#f1f5f1] flex justify-between items-center">
            <h3 className="font-serif text-md font-bold text-[#163328] flex items-center gap-1.5">
              <Database className="w-4 h-4 text-[#3d6656]" />
              库内学术文献记录 ({records.length})
            </h3>
          </div>

          <div className="overflow-x-auto min-h-[350px]">
            {records.length === 0 ? (
              <div className="flex flex-col items-center justify-center py-20 text-center text-[#727974] gap-2">
                <BookOpen className="w-10 h-10 stroke-1" />
                <p className="text-sm">没有匹配到符合过滤条件的学术文章</p>
                <p className="text-xs text-[#727974]">尝试输入更简短的关键词，或重置顶部的高级刷选条件。</p>
              </div>
            ) : (
              <table className="w-full text-left font-sans border-collapse">
                <thead>
                  <tr className="bg-[#f1f5f1]/50 border-b border-[#dfe3e0] text-[#727974] text-[11px] uppercase tracking-wider font-semibold">
                    <th className="py-3 px-4">文献名称与作者</th>
                    <th className="py-3 px-3">学术分支</th>
                    <th className="py-3 px-3">年份</th>
                    <th className="py-3 px-4 text-right">大小 / 状态</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#ebefeb] text-xs text-[#181d1a]">
                  {records.map((rec) => {
                    const isSelected = selectedRecord?.file_id === rec.file_id;
                    return (
                      <tr
                        key={rec.file_id}
                        onClick={() => setSelectedRecord(rec)}
                        className={`group cursor-pointer transition-colors hover:bg-[#c9ead9]/15 ${
                          isSelected ? "bg-[#c9ead9]/30 font-semibold" : ""
                        }`}
                      >
                        <td className="py-3 px-4">
                          <div className="flex flex-col gap-0.5">
                            <span className="text-[#163328] group-hover:text-[#3d6656] line-clamp-1">
                              {rec.title}
                            </span>
                            <span className="text-[#727974] font-medium text-[11px]">
                              {Array.isArray(rec.authors) ? rec.authors.join(", ") : rec.authors}
                            </span>
                          </div>
                        </td>
                        <td className="py-3 px-3 whitespace-nowrap">
                          <span className="bg-[#ebefeb] border border-[#c1c8c3]/40 text-[#163328] px-2.5 py-0.5 rounded text-[10px] font-medium">
                            {rec.category}
                          </span>
                        </td>
                        <td className="py-3 px-3">
                          {rec.year}
                        </td>
                        <td className="py-3 px-4 text-right whitespace-nowrap">
                          <div className="flex items-center justify-end gap-2">
                            <span className="text-[#727974] text-[10px]">{rec.size || "1.2 MB"}</span>
                            <span className={`w-2 h-2 rounded-full ${
                              rec.status === "completed" 
                                ? "bg-[#3d6656]" 
                                : rec.status === "processing" 
                                ? "bg-[#c8f17a] animate-pulse" 
                                : "bg-[#ba1a1a]"
                            }`} title={rec.status === "completed" ? "完成" : "提取中"} />
                          </div>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            )}
          </div>
        </div>

        {/* Right Side: Detailed Card Panel (5 columns) */}
        <div className="lg:col-span-5 bg-white border border-[#c1c8c3]/40 rounded-2xl p-5 shadow-academic flex flex-col gap-4 relative">
          {selectedRecord ? (
            <>
              {/* Card Meta Header */}
              <div className="border-b border-[#dfe3e0] pb-3">
                <div className="flex items-center justify-between mb-2">
                  <span className="bg-[#bdead5] text-[#254e3f] font-sans text-[10px] font-bold uppercase tracking-wider px-2 py-0.5 rounded">
                    {selectedRecord.category}
                  </span>
                  <div className="flex items-center gap-1 text-[#3d6656] font-semibold text-xs">
                    <Globe className="w-3.5 h-3.5" />
                    <span>{selectedRecord.relevance}% 语义相关度</span>
                  </div>
                </div>

                <h3 className="font-serif text-lg font-bold text-[#163328] leading-tight mb-1.5">
                  {selectedRecord.title}
                </h3>
                <p className="font-sans text-xs text-[#727974] italic">
                  发表自: {Array.isArray(selectedRecord.authors) ? selectedRecord.authors.join(", ") : selectedRecord.authors} ({selectedRecord.year})
                </p>
              </div>

              {/* Sub-tab selection (Abstract / Key findings) */}
              <div className="flex border-b border-[#ebefeb] bg-[#f1f5f1] rounded-xl p-[3px]">
                <button
                  onClick={() => setActiveTabSub("abstract")}
                  className={`flex-1 py-1.5 rounded-lg text-center font-sans text-xs font-semibold cursor-pointer transition-all ${
                    activeTabSub === "abstract"
                      ? "bg-white text-[#163328] shadow-sm"
                      : "text-[#727974] hover:text-[#163328]"
                  }`}
                >
                  文献摘要 (Abstract)
                </button>
                <button
                  onClick={() => setActiveTabSub("findings")}
                  className={`flex-1 py-1.5 rounded-lg text-center font-sans text-xs font-semibold cursor-pointer transition-all ${
                    activeTabSub === "findings"
                      ? "bg-white text-[#163328] shadow-sm"
                      : "text-[#727974] hover:text-[#163328]"
                  }`}
                >
                  提炼核心结论 ({selectedRecord.keyFindings?.length || 0})
                </button>
              </div>

              {/* Collapsed Panel Content Box */}
              <div className="flex-1 overflow-y-auto max-h-56 pr-1">
                {activeTabSub === "abstract" ? (
                  <p className="font-sans text-xs text-[#181d1a] leading-relaxed text-justify whitespace-pre-line">
                    {selectedRecord.abstract}
                  </p>
                ) : (
                  <ul className="space-y-2">
                    {selectedRecord.keyFindings && selectedRecord.keyFindings.length > 0 ? (
                      selectedRecord.keyFindings.map((finding, idx) => (
                        <li key={idx} className="flex gap-2 text-xs text-[#181d1a] leading-relaxed">
                          <span className="text-[#3d6656] font-bold font-mono">[{idx + 1}]</span>
                          <span>{finding}</span>
                        </li>
                      ))
                    ) : (
                      <p className="text-xs text-[#727974] italic text-center py-4">无当前文献提炼结论，等待流水线提取。</p>
                    )}
                  </ul>
                )}
              </div>

              {/* Action operations */}
              <div className="border-t border-[#ebefeb] pt-4 space-y-3">
                
                {/* Categorization operations */}
                <div className="flex gap-2 items-center">
                  <div className="relative flex-1">
                    <input
                      type="text"
                      value={reclassInput}
                      onChange={(e) => setReclassInput(e.target.value)}
                      placeholder="修改或标记新分类..."
                      className="w-full bg-[#f1f5f1] border border-[#c1c8c3] rounded-xl px-3 py-1.5 text-xs text-[#181d1a] focus:outline-none"
                    />
                    <Tag className="w-3.5 h-3.5 text-[#727974] absolute right-3 top-1/2 -translate-y-1/2" />
                  </div>
                  <button
                    onClick={() => classifyRecord(selectedRecord.file_id)}
                    className="bg-[#ebefeb] hover:bg-[#dfe3e0] text-[#163328] font-sans text-xs font-semibold px-4 py-1.5 border border-[#c1c8c3] rounded-xl cursor-pointer"
                  >
                    重分类
                  </button>
                </div>

                {/* Local Syncing to Obsidian triggers */}
                <button
                  onClick={() => syncToObsidian(selectedRecord.file_id)}
                  className="w-full bg-[#163328] hover:bg-[#2d4a3e] text-white rounded-xl py-2 font-sans text-xs font-semibold cursor-pointer shadow-sm flex items-center justify-center gap-1.5 transition-colors"
                >
                  {isSyncing === selectedRecord.file_id ? (
                    <>
                      <RefreshCw className="w-4 h-4 animate-spin" />
                      正在极速同步卡片...
                    </>
                  ) : (
                    <>
                      <RefreshCw className="w-4 h-4" />
                      同步该手稿至 Obsidian 知识图谱
                    </>
                  )}
                </button>
              </div>
            </>
          ) : (
            <div className="flex flex-col items-center justify-center h-80 text-center text-[#727974] gap-2">
              <Eye className="w-10 h-10 stroke-1" />
              <p className="text-sm font-semibold">未选择文献</p>
              <p className="text-xs">在左侧书库列表中选择一份记录，查看详情元数据及核心摘引结论。</p>
            </div>
          )}
        </div>

      </div>
    </div>
  );
}
