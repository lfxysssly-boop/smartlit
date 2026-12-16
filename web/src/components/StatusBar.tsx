/**
 * @license
 * SPDX-License-Identifier: Apache-2.0
 */

import { useEffect, useState } from "react";
import { HardDrive, MessageSquare, Wifi, WifiOff } from "lucide-react";
import { requestJson } from "../api";

export default function StatusBar() {
  const [total, setTotal] = useState<number | null>(null);
  const [latest, setLatest] = useState("");

  useEffect(() => {
    const controller = new AbortController();
    let timer: ReturnType<typeof setTimeout>;
    async function refresh() {
      try {
        const options = { signal: controller.signal };
        const [totals, logs] = await Promise.allSettled([
          requestJson<{ data: { total_records: number } }>("/api/stats", options),
          requestJson<{ data: { logs: (string | { message?: string })[] } }>("/api/logs?n=1", options),
        ]);
        if (controller.signal.aborted) return;
        setTotal(totals.status === "fulfilled" ? totals.value.data?.total_records ?? null : null);
        const last = logs.status === "fulfilled" ? logs.value.data?.logs?.[0] : undefined;
        setLatest(typeof last === "string" ? last : last?.message ?? "");
      } catch {
        if (!controller.signal.aborted) setTotal(null);
      } finally {
        if (!controller.signal.aborted) timer = setTimeout(refresh, 2500);
      }
    }
    void refresh();
    return () => { controller.abort(); clearTimeout(timer); };
  }, []);

  return (
    <footer className="w-full h-11 bg-[#181d1a] px-6 flex items-center gap-4 text-[11px] text-[#a4d0bc] shrink-0">
      <span className="flex gap-1.5 items-center">
        <HardDrive className="size-3.5" /> {total === null ? "书库数量暂不可用" : "书库：" + total + " 份文献"}
      </span>
      <div className="ml-auto max-w-xl flex-1 min-w-0 hidden md:flex items-center gap-2 text-[#ebefeb] bg-white/5 px-3 py-1 rounded-md border border-white/5">
        <MessageSquare className="size-3.5 shrink-0" />
        <span className="truncate">{latest || "暂无后端日志"}</span>
      </div>
      <span className="flex gap-1.5 items-center ml-auto">
        {total === null ? <WifiOff className="size-3.5" /> : <Wifi className="size-3.5" />}
        {total === null ? "未收到后端数据" : "后端已连接"}
      </span>
    </footer>
  );
}
