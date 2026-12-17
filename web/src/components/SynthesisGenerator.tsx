/**
 * @license
 * SPDX-License-Identifier: Apache-2.0
 */

import { useEffect, useState } from "react";
import { Copy, Download, FileText, Layers } from "lucide-react";
import { errorText, postJson, requestJson } from "../api";
import type { AcademicRecord } from "../types";

type SynthesisMode = "generated" | "evidence_only" | "no_sources" | "unavailable";
type CheckStatus = "valid" | "missing" | "invalid" | "not_run";

interface Evidence {
  kind: "page" | "text" | "abstract";
  page?: number | null;
  excerpt: string;
}

interface Citation {
  index: number;
  title: string;
  file_id: string;
  authors: string;
  year: number | null;
  evidence: Evidence[];
}

interface SynthesisResult {
  title: string;
  content: string;
  mode: SynthesisMode;
  citations: Citation[];
  model_used?: string;
  citation_check: { status: CheckStatus };
  missing_file_ids?: string[];
  no_evidence_file_ids?: string[];
  not_included_file_ids?: string[];
}

const modes: Record<SynthesisMode, string> = {
  generated: "模型生成综述",
  evidence_only: "仅整理文献证据，未生成综述",
  no_sources: "所选文献没有可用证据",
  unavailable: "当前不能生成综述",
};

const citationChecks: Record<CheckStatus, string> = {
  valid: "引用编号有效；未验证论述是否准确",
  missing: "没有检测到引用编号",
  invalid: "有引用编号不在来源列表中",
  not_run: "未执行引用编号检查",
};

const panel = "bg-white border border-[#c1c8c3]/40 rounded-2xl p-5 shadow-academic";
const input = "bg-[#f1f5f1] border border-[#c1c8c3] rounded-xl px-3 py-2 text-xs";
const button = "border border-[#c1c8c3] px-3 py-2 rounded-xl text-xs font-semibold disabled:opacity-50";
const pageSize = 20;
// The synthesis backend considers at most eight requested records.
const limit = 8;

function location(evidence: Evidence): string {
  if (evidence.kind === "page" && evidence.page) return "第 " + evidence.page + " 页";
  return evidence.kind === "abstract" ? "摘要（无页码）" : "文本片段（无页码）";
}

function formatMarkdown(result: SynthesisResult) {
  const references = result.citations.map((cite) => {
    const meta = [cite.authors, cite.year].filter(Boolean).join(" · ");
    const excerpts = cite.evidence.map((item) => "- " + location(item) + "：" + item.excerpt);
    return ["### [" + cite.index + "] " + cite.title, meta, ...excerpts].filter(Boolean).join("\n");
  });
  return [
    "# " + result.title,
    modes[result.mode],
    citationChecks[result.citation_check?.status] ?? citationChecks.not_run,
    result.content,
    ...(references.length ? ["## 来源", ...references] : []),
  ].join("\n\n") + "\n";
}

export default function SynthesisGenerator() {
  const [records, setRecords] = useState<AcademicRecord[]>([]);
  const [selected, setSelected] = useState<string[]>([]);
  const [page, setPage] = useState(1);
  const [total, setTotal] = useState(0);
  const [loadingRecords, setLoadingRecords] = useState(true);
  const [recordError, setRecordError] = useState("");
  const [type, setType] = useState("research_status");
  const [language, setLanguage] = useState("zh");
  const [length, setLength] = useState("standard");
  const [verify, setVerify] = useState(true);
  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState<SynthesisResult | null>(null);
  const [failure, setFailure] = useState("");
  const [copied, setCopied] = useState(false);

  useEffect(() => {
    const controller = new AbortController();
    setLoadingRecords(true);
    setRecordError("");
    requestJson<{ records: AcademicRecord[]; total: number }>(
      "/api/records?status=completed&page_size=" + pageSize + "&page=" + page, { signal: controller.signal },
    ).then((payload) => {
      if (!controller.signal.aborted) {
        setRecords(payload.records);
        setTotal(payload.total);
      }
    }).catch((error) => {
      if (!controller.signal.aborted) {
        setRecords([]);
        setRecordError(errorText(error));
      }
    }).finally(() => { if (!controller.signal.aborted) setLoadingRecords(false); });
    return () => controller.abort();
  }, [page]);

  function toggle(fileId: string) {
    setSelected((ids) => ids.includes(fileId) ? ids.filter((id) => id !== fileId) : ids.length < limit ? [...ids, fileId] : ids);
  }

  async function synthesize() {
    if (loading || !selected.length) return;
    setLoading(true);
    setResult(null);
    setFailure("");
    setCopied(false);
    try {
      const { data } = await postJson<{ data: SynthesisResult }>("/api/synthesis/generate", {
        file_ids: selected, type, language, length, verify_citations: verify,
      });
      if (!data || !modes[data.mode] || !Array.isArray(data.citations)) {
        throw new Error("后端未返回可辨认的综述结果");
      }
      setResult(data);
    } catch (error) {
      setFailure(errorText(error));
    } finally {
      setLoading(false);
    }
  }

  async function copy() {
    if (!result) return;
    try {
      await navigator.clipboard.writeText(formatMarkdown(result));
      setCopied(true);
    } catch {
      setFailure("无法访问剪贴板，可改用 Markdown 下载。");
    }
  }

  function download() {
    if (!result) return;
    const url = URL.createObjectURL(new Blob([formatMarkdown(result)], { type: "text/markdown;charset=utf-8" }));
    const link = document.createElement("a");
    link.href = url;
    link.download = "smartlit-synthesis.md";
    document.body.append(link);
    link.click();
    link.remove();
    window.setTimeout(() => URL.revokeObjectURL(url), 1000);
  }

  const omitted = (result?.missing_file_ids?.length ?? 0) + (result?.no_evidence_file_ids?.length ?? 0)
    + (result?.not_included_file_ids?.length ?? 0);

  return (
    <div className="flex flex-col gap-6 w-full max-w-5xl mx-auto py-2">
      <header className="flex flex-col md:flex-row md:items-end justify-between gap-4">
        <div>
          <h1 className="font-serif text-3xl font-bold text-[#163328] mb-1">自动文献综述生成</h1>
          <p className="text-sm text-[#424844]">先勾选文献。生成会使用服务器配置的模型；若配置外部模型，所选摘录可能发送到该服务。</p>
        </div>
        <button type="button" onClick={() => void synthesize()} disabled={loading || !selected.length}
          className={button + " bg-[#163328] text-white flex items-center gap-1 shrink-0"}>
          <Layers className="size-4" /> {loading ? "正在整理…" : "开始整理综述"}
        </button>
      </header>
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-5 items-start">
        <div className="lg:col-span-4 space-y-4">
          <section className={panel} aria-label="综述文献">
            <h2 className="font-serif font-bold text-[#163328]">选择已处理文献</h2>
            <p className="text-xs mt-1 mb-3">已选 {selected.length} / {limit} 篇</p>
            {recordError && <p role="alert" className="text-sm text-[#ba1a1a]">{recordError}</p>}
            {loadingRecords ? <p className="text-sm">正在加载…</p> : records.length ? (
              <ul className="divide-y divide-[#ebefeb] max-h-56 overflow-y-auto">
                {records.map((record) => {
                  const checked = selected.includes(record.file_id);
                  return <li key={record.file_id}>
                    <label className="flex items-center gap-2 text-xs py-2">
                      <input type="checkbox" checked={checked} onChange={() => toggle(record.file_id)}
                        disabled={loading || (!checked && selected.length >= limit)} />
                      {record.title || "未命名文献"}
                    </label>
                  </li>;
                })}
              </ul>
            ) : !recordError && <p className="text-sm">没有已处理的文献。</p>}
            <div className="flex items-center justify-between gap-2 pt-3 text-xs">
              <button type="button" className={button} disabled={loadingRecords || page <= 1} onClick={() => setPage(page - 1)}>上一页</button>
              <span>共 {total} 篇</span>
              <button type="button" className={button} disabled={loadingRecords || page * pageSize >= total} onClick={() => setPage(page + 1)}>下一页</button>
            </div>
            <button type="button" className="text-xs underline mt-2" onClick={() => setSelected([])}
              disabled={loading || !selected.length}>清空选择</button>
          </section>
          <section className={panel + " space-y-3"} aria-label="综述设置">
            <label className="block text-xs">综述类型
              <select value={type} onChange={(e) => setType(e.target.value)} className={input + " block w-full mt-1"}>
                <option value="research_status">研究现状综述</option>
                <option value="method_comparison">方法论对比</option>
                <option value="literature_review">文献综述</option>
                <option value="gap_analysis">研究空白分析</option>
              </select>
            </label>
            <label className="block text-xs">语言
              <select value={language} onChange={(e) => setLanguage(e.target.value)} className={input + " block w-full mt-1"}>
                <option value="zh">简体中文</option>
                <option value="en">English</option>
              </select>
            </label>
            <label className="block text-xs">篇幅
              <select value={length} onChange={(e) => setLength(e.target.value)} className={input + " block w-full mt-1"}>
                <option value="short">短</option><option value="standard">标准</option><option value="long">长</option>
              </select>
            </label>
            <label className="flex items-center gap-2 text-xs">
              <input type="checkbox" checked={verify} onChange={(e) => setVerify(e.target.checked)} />
              检查综述中引用编号是否有效
            </label>
          </section>
        </div>
        <section className={panel + " lg:col-span-8 space-y-4"} aria-label="综述结果">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="font-serif text-lg font-bold text-[#163328] flex items-center gap-1">
              <FileText className="size-4" /> 综述结果
            </h2>
            <div className="flex gap-2">
              <button type="button" disabled={!result} onClick={() => void copy()} className={button + " flex items-center gap-1"}>
                <Copy className="size-4" /> {copied ? "已复制" : "复制 Markdown"}
              </button>
              <button type="button" disabled={!result} onClick={download} className={button + " flex items-center gap-1"}>
                <Download className="size-4" /> 下载 Markdown
              </button>
            </div>
          </div>
          {failure && <p role="alert" className="text-sm text-[#ba1a1a]">{failure}</p>}
          {loading ? <p role="status" className="text-sm">等待后端返回综述结果。</p> : result ? (
            <>
              <p className="font-semibold text-[#163328]">{modes[result.mode]}</p>
              <p className="text-xs text-[#727974]">{citationChecks[result.citation_check?.status] ?? citationChecks.not_run}</p>
              {result.mode === "generated" && result.model_used && result.model_used !== "none" &&
                <p className="text-xs text-[#727974]">模型：{result.model_used}</p>}
              {omitted > 0 && <p className="text-xs text-[#727974]">有 {omitted} 篇所选文献未纳入本次结果。</p>}
              <article className="whitespace-pre-wrap text-sm break-words">{result.content}</article>
              {result.citations.length > 0 && <section aria-label="综述来源" className="border-t border-[#ebefeb] pt-3">
                <h3 className="font-serif font-semibold">所用文献与摘录</h3>
                <ol className="space-y-3 mt-2">
                  {result.citations.map((cite) => (
                    <li key={cite.file_id + ":" + cite.index} className="text-sm">
                      <strong>[{cite.index}] {cite.title}</strong>
                      <span className="text-xs text-[#727974]"> {cite.authors}{cite.year ? " · " + cite.year : ""}</span>
                      <ul>
                        {cite.evidence.map((item, index) => <li key={index} className="text-xs mt-2">
                          <span className="text-[#3d6656]">{location(item)}</span>
                          <blockquote>{item.excerpt}</blockquote>
                        </li>)}
                      </ul>
                    </li>
                  ))}
                </ol>
              </section>}
            </>
          ) : !failure && <p className="text-sm">从左侧勾选希望纳入综述的文献。</p>}
        </section>
      </div>
    </div>
  );
}
