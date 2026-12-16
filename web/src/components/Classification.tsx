/**
 * @license
 * SPDX-License-Identifier: Apache-2.0
 */

import { useEffect, useState, type FormEvent } from "react";
import { BarChart3, Layers } from "lucide-react";
import { errorText, postJson, requestJson } from "../api";
import type { AcademicRecord } from "../types";

interface Preview {
  source: string;
  target: string;
  records: AcademicRecord[];
}

interface Result {
  updated: number;
  skipped: number;
  failures: string[];
}

const pageSize = 20;
const panel = "bg-white border border-[#c1c8c3]/40 rounded-2xl shadow-academic p-5";
const field = "block w-full mt-1 bg-[#f1f5f1] border border-[#c1c8c3] rounded-xl px-3 py-2";
const button = "border border-[#c1c8c3] px-3 py-2 rounded-xl text-xs font-semibold disabled:opacity-50";

async function listCategory(source: string) {
  const records = new Map<string, AcademicRecord>();
  let total = 0;
  for (let page = 1; ; page++) {
    const query = new URLSearchParams({ status: "completed", category: source, page: String(page), page_size: String(pageSize) });
    const payload = await requestJson<{ records: AcademicRecord[]; total: number }>("/api/records?" + query);
    if (!Array.isArray(payload.records) || !Number.isSafeInteger(payload.total) || payload.total < 0) {
      throw new Error("后端未返回有效分类列表");
    }
    if (page === 1) total = payload.total;
    if (total !== payload.total || (!payload.records.length && total > (page - 1) * pageSize)) {
      throw new Error("文献列表已变化，请重新预览");
    }
    for (const record of payload.records) {
      if (record.status === "completed" && record.category === source) records.set(record.file_id, record);
    }
    if (page * pageSize >= total) break;
  }
  return [...records.values()];
}

export default function Classification() {
  const [stats, setStats] = useState<Record<string, number>>({});
  const [source, setSource] = useState("");
  const [target, setTarget] = useState("");
  const [preview, setPreview] = useState<Preview | null>(null);
  const [busy, setBusy] = useState<"preview" | "save" | null>(null);
  const [failure, setFailure] = useState("");
  const [result, setResult] = useState<Result | null>(null);

  async function refresh() {
    try {
      const { data } = await requestJson<{ data: { categories: Record<string, number> } }>("/api/stats");
      setStats(data.categories ?? {});
    } catch (error) {
      setFailure(errorText(error));
    }
  }

  useEffect(() => { void refresh(); }, []);
  const canPreview = !!source && !!target.trim() && source !== target.trim() && !busy;

  async function loadPreview(event: FormEvent) {
    event.preventDefault();
    if (!canPreview) return;
    setBusy("preview");
    setFailure("");
    setResult(null);
    setPreview(null);
    try {
      setPreview({ source, target: target.trim(), records: await listCategory(source) });
    } catch (error) {
      setFailure(errorText(error));
    } finally {
      setBusy(null);
    }
  }

  async function apply() {
    if (!preview?.records.length || busy) return;
    setBusy("save");
    setFailure("");
    setPreview(null);
    try {
      const stillEligible = new Set((await listCategory(preview.source)).map((r) => r.file_id));
      const summary: Result = { updated: 0, skipped: 0, failures: [] };
      for (const record of preview.records) {
        if (!stillEligible.has(record.file_id)) {
          summary.skipped++;
          continue;
        }
        try {
          const { data } = await postJson<{ data: { file_id: string; category: string } }>(
            "/api/records/" + encodeURIComponent(record.file_id) + "/classify", { category: preview.target },
          );
          if (data?.file_id !== record.file_id || data.category !== preview.target) {
            throw new Error("后端未确认新分类");
          }
          summary.updated++;
        } catch (error) {
          summary.failures.push((record.title || record.file_id) + "：" + errorText(error));
        }
      }
      setResult(summary);
      void refresh();
    } catch (error) {
      setFailure(errorText(error));
    } finally {
      setBusy(null);
    }
  }

  const distribution = Object.entries(stats).sort((a, b) => b[1] - a[1]);
  const total = distribution.reduce((sum, item) => sum + item[1], 0);
  return (
    <div className="flex flex-col gap-6 w-full max-w-5xl mx-auto py-2">
      <header>
        <h1 className="font-serif text-3xl font-bold text-[#163328] mb-1">智能分类管理</h1>
        <p className="text-sm text-[#424844]">查看分类分布，选择一个明确的来源分类，将已处理文献移到另一个分类。不会调用 AI。</p>
      </header>
      {failure && <p role="alert" className={panel + " text-[#ba1a1a] text-sm"}>{failure}</p>}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6 items-start">
        <section aria-label="分类分布" className={panel + " space-y-4"}>
          <h2 className="font-serif font-bold text-[#163328] flex items-center gap-2"><BarChart3 className="size-4" /> 文献分类分布</h2>
          {distribution.length > 0 ? <ul className="space-y-3">
            {distribution.map(([label, count]) => <li key={label} className="text-sm space-y-1">
              <div className="flex justify-between"><span>{label}</span><span>{count} 篇</span></div>
              <div className="w-full bg-[#f1f5f1] rounded-full h-2 overflow-hidden">
                <div className="bg-[#3d6656] h-full" style={{ width: (total ? 100 * count / total : 0) + "%" }} />
              </div>
            </li>)}
          </ul> : <p className="text-sm text-[#727974]">暂无分类统计。</p>}
        </section>
        <section aria-label="批量改类" className={panel + " space-y-4"}>
          <h2 className="font-serif text-lg font-bold text-[#163328] flex items-center gap-2"><Layers className="size-4" /> 批量重新分类</h2>
          <form className="space-y-3 text-xs" onSubmit={(event) => void loadPreview(event)}>
            <label className="block">来源分类
              <select className={field} value={source} onChange={(event) => { setSource(event.target.value); setPreview(null); }} disabled={busy !== null}>
                <option value="">请选择一个来源分类</option>
                {distribution.map(([label]) => <option key={label} value={label}>{label}</option>)}
              </select>
            </label>
            <label className="block">目标分类
              <input className={field} value={target} onChange={(event) => { setTarget(event.target.value); setPreview(null); }}
                maxLength={128} disabled={busy !== null} placeholder="输入目标分类" />
            </label>
            <button type="submit" className={button} disabled={!canPreview}>预览改类</button>
          </form>
          {preview && <div className="bg-[#f1f5f1] rounded-xl p-3 space-y-2 text-sm">
            <p>预计改类 {preview.records.length} 篇：{preview.source} → {preview.target}</p>
            <p className="text-xs">确认后只修改这批文献的书库分类，不自动改写 Obsidian 笔记。</p>
            <div className="flex gap-2">
              <button type="button" className={button} disabled={!preview.records.length || busy !== null} onClick={() => void apply()}>
                确认批量改类
              </button>
              <button type="button" className={button} onClick={() => setPreview(null)}>取消批量改类</button>
            </div>
          </div>}
          {busy === "save" && <p role="status" className="text-sm">正在逐项确认分类已保存。</p>}
          {result && <>
            <p role="status" className="text-sm">成功 {result.updated} 篇，失败 {result.failures.length} 篇，跳过 {result.skipped} 篇</p>
            {result.failures.length > 0 && <ul className="text-xs text-[#ba1a1a]">
              {result.failures.map((message, index) => <li key={index}>{message}</li>)}
            </ul>}
          </>}
        </section>
      </div>
    </div>
  );
}
