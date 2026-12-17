/**
 * @license
 * SPDX-License-Identifier: Apache-2.0
 */

import { useState, type FormEvent } from "react";
import { RefreshCw, Tag } from "lucide-react";
import { errorText, postJson, requestJson } from "../api";
import type { AcademicRecord } from "../types";

const button = "border border-[#c1c8c3] rounded-xl px-3 py-2 text-xs font-semibold hover:bg-[#ebefeb] disabled:opacity-50";

interface Props {
  record: AcademicRecord;
  busy: boolean;
  onCategorySaved: (fileId: string, category: string) => void;
}

export default function RecordActions({ record, busy, onCategorySaved }: Props) {
  const [category, setCategory] = useState(record.category ?? "");
  const [confirmRewrite, setConfirmRewrite] = useState(false);
  const [pending, setPending] = useState<"category" | "rewrite" | null>(null);
  const [notice, setNotice] = useState("");
  const [failure, setFailure] = useState("");
  const enabled = record.status === "completed" && !busy && pending === null;
  const canSave = enabled && category.trim() !== "" && category.trim() !== (record.category ?? "");
  const route = "/api/records/" + encodeURIComponent(record.file_id);

  async function save(event: FormEvent) {
    event.preventDefault();
    if (!canSave) return;
    setPending("category");
    setNotice("");
    setFailure("");
    try {
      const { data } = await postJson<{ data: { file_id: string; category: string; index_updated?: boolean | null } }>(
        route + "/classify", { category: category.trim() },
      );
      if (data?.file_id !== record.file_id || !data.category) throw new Error("后端未确认分类已保存");
      setCategory(data.category);
      setNotice(data.index_updated === false ? "分类已更新；检索索引暂未更新" : "分类已更新");
      onCategorySaved(data.file_id, data.category);
    } catch (error) {
      setFailure(errorText(error));
    } finally {
      setPending(null);
    }
  }

  async function rewrite() {
    if (!enabled || !confirmRewrite) return;
    setConfirmRewrite(false);
    setPending("rewrite");
    setNotice("");
    setFailure("");
    try {
      const { data } = await requestJson<{ data: { file_id: string; synced: boolean; changed: boolean } }>(
        route + "/sync", { method: "POST" },
      );
      if (data?.file_id !== record.file_id || data.synced !== true || typeof data.changed !== "boolean") {
        throw new Error("后端未确认笔记分类已同步");
      }
      setNotice(data.changed ? "本地 Obsidian 笔记中的分类已更新" : "本地笔记分类已是最新");
    } catch (error) {
      setFailure(errorText(error));
    } finally {
      setPending(null);
    }
  }

  return (
    <div className="border-t border-[#ebefeb] mt-4 pt-3 space-y-3">
      <form onSubmit={(event) => void save(event)} className="flex flex-wrap items-end gap-2">
        <label className="space-y-1 flex-1 text-xs">
          <span className="block">分类名称</span>
          <input value={category} onChange={(event) => setCategory(event.target.value)} maxLength={128}
            disabled={!enabled} className="w-full border border-[#c1c8c3] bg-[#f1f5f1] rounded-xl px-3 py-2" />
        </label>
        <button type="submit" className={button + " flex items-center gap-1"} disabled={!canSave}>
          <Tag className="size-3.5" /> 保存分类
        </button>
      </form>
      <button type="button" className={button + " flex items-center gap-1"} disabled={!enabled || confirmRewrite}
        onClick={() => { setConfirmRewrite(true); setFailure(""); setNotice(""); }}>
        <RefreshCw className="size-3.5" /> 同步分类到 Obsidian
      </button>
      {record.status !== "completed" && <p className="text-xs text-[#727974]">只能修改处理完成的文献。</p>}
      {confirmRewrite && (
        <div className="bg-[#f1f5f1] rounded-xl p-3 text-xs space-y-2">
          <p>只更新原本地笔记的分类，保留正文和其他字段，不会上传。</p>
          <div className="flex gap-2">
            <button type="button" className={button} disabled={!enabled} onClick={() => void rewrite()}>确认同步</button>
            <button type="button" className={button} onClick={() => setConfirmRewrite(false)}>取消同步</button>
          </div>
        </div>
      )}
      {failure && <p role="alert" className="text-xs text-[#ba1a1a]">{failure}</p>}
      {notice && <p role="status" className="text-xs text-[#163328]">{notice}</p>}
    </div>
  );
}
