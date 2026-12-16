/**
 * @license
 * SPDX-License-Identifier: Apache-2.0
 */

import { useEffect, useState, type FormEvent } from "react";
import { BookOpen, Database, Download, Eye, RefreshCw, Tag } from "lucide-react";
import { errorText, requestJson } from "../api";
import type { AcademicRecord } from "../types";

interface Filters {
  search: string;
  category: string;
  year: string;
}

interface RecordsPage {
  records: AcademicRecord[];
  total: number;
  page: number;
  page_size: number;
}

const defaults: Filters = { search: "", category: "", year: "" };
const statuses: Record<string, string> = {
  pending: "待处理", scanning: "正在扫描", converting: "正在转换", parsing: "正在解析",
  extracting: "正在提取", processing: "处理中", classifying: "正在分类", saving: "正在保存",
  completed: "已完成", failed: "失败", skipped: "已跳过",
};
const frame = "bg-white border border-[#c1c8c3]/40 rounded-2xl shadow-academic";
const field = "w-full bg-[#f1f5f1] border border-[#c1c8c3] rounded-xl px-3 py-2 text-xs";
const button = "border border-[#c1c8c3] rounded-xl px-3 py-2 text-xs font-semibold hover:bg-[#ebefeb] disabled:opacity-50";
const exportFormats = [["BIB", "bibtex"], ["RIS", "ris"], ["CSV", "csv"]] as const;

export default function LiteratureLibrary() {
  const [draft, setDraft] = useState<Filters>(defaults);
  const [filters, setFilters] = useState<Filters>(defaults);
  const [page, setPage] = useState(1);
  const [data, setData] = useState<RecordsPage | null>(null);
  const [loading, setLoading] = useState(true);
  const [failure, setFailure] = useState("");
  const [selectedId, setSelectedId] = useState("");

  useEffect(() => {
    const controller = new AbortController();
    const params = new URLSearchParams({ page: String(page), page_size: "20" });
    for (const [name, value] of Object.entries(filters)) {
      if (value) params.set(name, value);
    }
    setLoading(true);
    setFailure("");
    requestJson<RecordsPage>("/api/records?" + params, { signal: controller.signal })
      .then((payload) => {
        if (!Array.isArray(payload.records) || !Number.isFinite(payload.total)) {
          throw new Error("后端未返回文献列表");
        }
        if (!controller.signal.aborted) setData(payload);
      })
      .catch((error) => {
        if (controller.signal.aborted) return;
        setData(null);
        setFailure(errorText(error));
      })
      .finally(() => { if (!controller.signal.aborted) setLoading(false); });
    return () => controller.abort();
  }, [filters, page]);

  function apply(event: FormEvent) {
    event.preventDefault();
    setPage(1);
    setFilters({ search: draft.search.trim(), category: draft.category.trim(), year: draft.year.trim() });
  }

  const records = loading ? [] : data?.records ?? [];
  const selected = records.find((record) => record.file_id === selectedId) ?? records[0];
  const total = data?.total ?? 0;
  const pages = Math.max(1, Math.ceil(total / (data?.page_size || 20)));

  return (
    <div className="flex flex-col gap-6 w-full max-w-5xl mx-auto py-2">
      <header className="flex flex-col md:flex-row md:items-end justify-between gap-4">
        <div>
          <h1 className="font-serif text-3xl font-bold text-[#163328] mb-1">我的学术书库</h1>
          <p className="text-sm text-[#424844]">按标题、作者、分类或年份查找文献，打开记录查看元数据和处理状态。</p>
        </div>
        <div className="flex items-center gap-2">
          <span className="text-xs text-[#727974]">导出整个书库：</span>
          {exportFormats.map(([label, format]) => (
            <button key={format} type="button" className={button + " flex items-center gap-1"}
              onClick={() => window.open("/api/export/" + format, "_blank", "noopener")}>
              <Download className="size-3.5" /> {label}
            </button>
          ))}
        </div>
      </header>
      <form onSubmit={apply} className={frame + " p-4 grid gap-3 md:grid-cols-12 items-end"}>
        <label className="md:col-span-5 text-xs">
          标题或作者
          <input value={draft.search} onChange={(event) => setDraft({ ...draft, search: event.target.value })}
            placeholder="输入要查找的标题或作者" className={field + " mt-1"} />
        </label>
        <label className="md:col-span-3 text-xs">
          分类
          <input value={draft.category} onChange={(event) => setDraft({ ...draft, category: event.target.value })}
            placeholder="全部分类" className={field + " mt-1"} />
        </label>
        <label className="md:col-span-2 text-xs">
          年份
          <input type="number" min="1" max="9999" value={draft.year}
            onChange={(event) => setDraft({ ...draft, year: event.target.value })}
            placeholder="全部年份" className={field + " mt-1"} />
        </label>
        <button type="submit" className={"md:col-span-2 bg-[#163328] text-white " + button + " hover:text-[#163328]"}>检索</button>
      </form>
      {failure && <p role="alert" className={frame + " p-4 text-[#ba1a1a] text-sm"}>{failure}</p>}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
        <section aria-label="书库列表" aria-busy={loading} className={frame + " lg:col-span-7 overflow-hidden"}>
          <div className="bg-[#f1f5f1] border-b border-[#dfe3e0] p-4">
            <h2 className="font-serif text-md font-bold text-[#163328] flex items-center gap-1.5">
              <Database className="size-4" /> 文献记录（{total}）
            </h2>
          </div>
          <div className="overflow-x-auto min-h-48">
            {loading ? <p className="p-6 text-sm text-[#727974]">正在加载书库…</p> : records.length ? (
              <table className="w-full text-left text-xs">
                <thead className="bg-[#f1f5f1]/50 text-[#727974]">
                  <tr>
                    <th scope="col" className="p-3">文献与作者</th>
                    <th scope="col" className="p-3">分类</th>
                    <th scope="col" className="p-3">年份</th>
                    <th scope="col" className="p-3">状态</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#ebefeb]">
                  {records.map((record) => (
                    <tr key={record.file_id} className={selected?.file_id === record.file_id ? "bg-[#c9ead9]/30" : ""}>
                      <td className="p-3">
                        <button type="button" aria-pressed={selected?.file_id === record.file_id} onClick={() => setSelectedId(record.file_id)}
                          className="text-left font-semibold text-[#163328] hover:underline">{record.title || "未命名文献"}</button>
                        <div className="mt-1 text-[#727974]">{record.authors.join("、") || "未记录作者"}</div>
                      </td>
                      <td className="p-3">{record.category || "未分类"}</td>
                      <td className="p-3">{record.year ?? "—"}</td>
                      <td className="p-3">{statuses[record.status] ?? record.status}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            ) : !failure && <div className="p-8 text-center text-[#727974]">
              <BookOpen className="size-8 mx-auto mb-2" />
              <p>没有符合条件的文献</p>
            </div>}
          </div>
          <div className="border-t border-[#ebefeb] p-3 flex gap-3 items-center justify-center text-xs">
            <button type="button" className={button} disabled={loading || page <= 1} onClick={() => setPage(page - 1)}>上一页</button>
            <span>第 {page} / {pages} 页</span>
            <button type="button" className={button} disabled={loading || page >= pages} onClick={() => setPage(page + 1)}>下一页</button>
          </div>
        </section>
        <section aria-label="文献详情" className={frame + " lg:col-span-5 p-5 text-sm"}>
          {selected ? <>
            <h2 className="font-serif text-lg font-bold text-[#163328] mb-4">{selected.title || "未命名文献"}</h2>
            <dl className="grid grid-cols-[auto_1fr] gap-3">
              <dt>作者</dt><dd>{selected.authors.join("、") || "未记录"}</dd>
              <dt>年份</dt><dd>{selected.year ?? "未记录"}</dd>
              <dt>分类</dt><dd>{selected.category || "未分类"}</dd>
              <dt>状态</dt><dd>{statuses[selected.status] ?? selected.status}</dd>
            </dl>
            {selected.error_message && <p className="text-[#ba1a1a] mt-4 break-words">处理信息：{selected.error_message}</p>}
            {selected.abstract && <p className="mt-4 whitespace-pre-line">{selected.abstract}</p>}
            <div className="border-t border-[#ebefeb] mt-4 pt-3 space-y-2">
              <div className="flex flex-wrap gap-2">
                <button type="button" className={button + " flex items-center gap-1"} disabled>
                  <Tag className="size-3.5" /> 重分类
                </button>
                <button type="button" className={button + " flex items-center gap-1"} disabled>
                  <RefreshCw className="size-3.5" /> 手动同步到 Obsidian
                </button>
              </div>
              <p className="text-xs text-[#727974]">后端尚不支持在这里重分类或手动重写笔记。处理完成时，笔记会按后端设置保存到本地 Obsidian 仓库。</p>
            </div>
          </> : <div className="p-8 text-center text-[#727974]">
            <Eye className="size-8 mx-auto mb-2" />
            <p>未选择文献</p>
          </div>}
        </section>
      </div>
    </div>
  );
}
