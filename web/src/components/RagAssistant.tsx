/**
 * @license
 * SPDX-License-Identifier: Apache-2.0
 */

import { useEffect, useState, type FormEvent } from "react";
import { BrainCircuit, Copy, History } from "lucide-react";
import { errorText, postJson, requestJson } from "../api";

type ResultMode = "retrieval_only" | "generated" | "no_results";

interface Source {
  id: string;
  file_id: string;
  title: string;
  excerpt: string;
  page: number | null;
  pages: number;
  kind: "page" | "text" | "metadata";
}

interface RagResult {
  mode: ResultMode;
  retrieval_mode: "semantic" | "lexical";
  answer: string;
  sources: Source[];
  model?: string;
}

const modes: Record<ResultMode, string> = {
  retrieval_only: "仅检索证据",
  generated: "模型生成回答",
  no_results: "没有检索结果",
};
const panel = "bg-white border border-[#c1c8c3]/40 rounded-2xl p-5 shadow-academic";
const input = "w-full bg-[#f1f5f1] border border-[#c1c8c3] rounded-xl px-3 py-2 text-sm";

function sourceLocation(source: Source) {
  if (source.kind === "page" && Number.isInteger(source.page) && source.page! > 0) {
    return "第 " + source.page + " 页" + (source.pages > 0 ? " / 共 " + source.pages + " 页" : "");
  }
  return source.kind === "metadata" ? "无页码（仅元数据）" : "无页码（文本片段）";
}

export default function RagAssistant() {
  const [question, setQuestion] = useState("");
  const [scope, setScope] = useState("all");
  const [limit, setLimit] = useState(5);
  const [generate, setGenerate] = useState(false);
  const [categories, setCategories] = useState<string[]>([]);
  const [result, setResult] = useState<RagResult | null>(null);
  const [history, setHistory] = useState<{ question: string; result: RagResult }[]>([]);
  const [loading, setLoading] = useState(false);
  const [failure, setFailure] = useState("");
  const [copied, setCopied] = useState(false);

  useEffect(() => {
    const controller = new AbortController();
    requestJson<{ data: { categories?: Record<string, number> } }>("/api/stats", { signal: controller.signal })
      .then(({ data }) => setCategories(Object.keys(data?.categories ?? {})))
      .catch(() => { /* The whole library can still be searched. */ });
    return () => controller.abort();
  }, []);

  async function query(event: FormEvent) {
    event.preventDefault();
    const text = question.trim();
    if (!text || loading) return;
    setLoading(true);
    setFailure("");
    setCopied(false);
    setResult(null);
    try {
      const { data } = await postJson<{ data: RagResult }>("/api/rag/query", {
        question: text, scope, top_k: limit, include_sources: true, generate,
      });
      if (!data || !modes[data.mode] || !Array.isArray(data.sources)) {
        throw new Error("后端未返回带来源标记的检索结果");
      }
      setResult(data);
      setHistory((items) => [{ question: text, result: data }, ...items.slice(0, 4)]);
    } catch (error) {
      setFailure(errorText(error));
    } finally {
      setLoading(false);
    }
  }

  async function copyAnswer() {
    if (!result?.answer) return;
    try {
      await navigator.clipboard.writeText(result.answer);
      setCopied(true);
    } catch {
      setFailure("无法访问剪贴板，请手动复制。");
    }
  }

  return (
    <div className="flex flex-col gap-6 w-full max-w-5xl mx-auto py-2">
      <header>
        <h1 className="font-serif text-3xl font-bold text-[#163328]">智库问答</h1>
        <p className="text-sm text-[#424844] mt-1">默认只查书库证据；也可以主动请求由已配置的模型生成回答。</p>
      </header>
      <form onSubmit={(event) => void query(event)} className={panel + " space-y-3"}>
        <label className="flex gap-2 items-center text-sm" htmlFor="query-text">
          <BrainCircuit className="size-4" /> 检索问题
        </label>
        <input required id="query-text" className={input} value={question}
          onChange={(event) => setQuestion(event.target.value)} placeholder="输入关键词或文献问题" />
        <div className="flex flex-wrap gap-3 items-end">
          <label className="text-xs">
            检索范围
            <select value={scope} onChange={(event) => setScope(event.target.value)} className={input + " mt-1"}>
              <option value="all">整个书库</option>
              {categories.map((category) => <option key={category} value={category}>{category}</option>)}
            </select>
          </label>
          <label className="text-xs">
            返回条数
            <input type="number" min="1" max="20" value={limit}
              onChange={(event) => setLimit(Number(event.target.value))} className={input + " mt-1"} />
          </label>
          <button type="submit" disabled={loading} className="px-4 py-2 rounded-xl bg-[#163328] text-white text-sm disabled:opacity-50">
            {loading ? "正在检索…" : generate ? "检索并生成回答" : "检索文献证据"}
          </button>
        </div>
        <label className="flex items-center gap-2 text-xs">
          <input type="checkbox" checked={generate} onChange={(event) => setGenerate(event.target.checked)} disabled={loading} />
          由已配置模型生成回答
        </label>
        {generate && <p className="text-xs text-[#727974]">如果配置了外部模型，问题和检索摘录可能发送到该服务。</p>}
      </form>
      {failure && <p className={panel + " text-[#ba1a1a]"} role="alert">{failure}</p>}
      <div className="grid md:grid-cols-2 gap-4">
        <section className={panel} aria-label="检索结果">
          <h2 className="font-serif text-lg font-bold text-[#163328]">检索结果</h2>
          {loading && <p className="mt-2 text-sm">正在查找本地文献。</p>}
          {!loading && !result && !failure && <p className="mt-2 text-sm">尚未开始检索</p>}
          {result && <>
            <p className="mt-3 text-sm font-semibold">{modes[result.mode]}</p>
            <p className="text-xs text-[#727974]">
              {result.retrieval_mode === "semantic" ? "语义检索" : "词项检索"}
              {result.mode === "generated" && result.model && result.model !== "none" && " · 模型：" + result.model}
            </p>
            {result.answer && <>
              <p className="whitespace-pre-line text-sm mt-3">{result.answer}</p>
              <button type="button" onClick={() => void copyAnswer()} className="mt-3 flex items-center gap-1 text-xs text-[#163328]">
                <Copy className="size-4" /> {copied ? "已复制" : "复制结果"}
              </button>
            </>}
          </>}
        </section>
        <section className={panel} aria-label="文献证据">
          <h2 className="font-serif text-lg font-bold text-[#163328]">文献证据</h2>
          {result && result.sources.length > 0 ? (
            <ol className="mt-3 space-y-3">
              {result.sources.map((source, index) => (
                <li key={source.file_id + ":" + source.id + ":" + index} className="border border-[#c1c8c3]/40 rounded-lg p-3 text-sm">
                  <h3 className="font-semibold">{source.title || "未命名文献"}</h3>
                  <p className="text-xs text-[#727974]">{sourceLocation(source)}</p>
                  <blockquote className="whitespace-pre-line mt-2">{source.excerpt}</blockquote>
                </li>
              ))}
            </ol>
          ) : <p className="mt-3 text-sm text-[#727974]">暂无可展示的证据。</p>}
        </section>
      </div>
      {history.length > 0 && (
        <section className={panel} aria-label="本次会话的检索历史">
          <h2 className="flex gap-2 items-center font-semibold"><History className="size-4" /> 最近检索</h2>
          <ul className="space-y-1 mt-2 text-sm">
            {history.map((item, index) => <li key={index}>
              <button type="button" onClick={() => {
                setQuestion(item.question); setResult(item.result); setFailure(""); setCopied(false);
              }} className="text-left underline" disabled={loading}>{item.question}</button>
            </li>)}
          </ul>
        </section>
      )}
    </div>
  );
}
