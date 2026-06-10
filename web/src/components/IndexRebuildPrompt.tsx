import { useState, useEffect } from "react";
import { Database, RefreshCw, AlertCircle, CheckCircle } from "lucide-react";

interface IndexStatus {
  indexed_count: number;
  [key: string]: any;
}

export default function IndexRebuildPrompt() {
  const [indexedCount, setIndexedCount] = useState<number | null>(null);
  const [totalCount, setTotalCount] = useState<number | null>(null);
  const [rebuilding, setRebuilding] = useState(false);
  const [rebuildStatus, setRebuildStatus] = useState<string>("");
  const [dismissed, setDismissed] = useState(false);

  useEffect(() => {
    checkIndexStatus();
  }, []);

  const checkIndexStatus = async () => {
    try {
      const [indexRes, statsRes] = await Promise.all([
        fetch("/api/index/status"),
        fetch("/api/stats"),
      ]);

      if (indexRes.ok) {
        const indexData: IndexStatus = await indexRes.json();
        setIndexedCount(indexData.indexed_count ?? 0);
      }

      if (statsRes.ok) {
        const statsData = await statsRes.json();
        setTotalCount(statsData.total_literature ?? statsData.total ?? 0);
      }
    } catch {
      // Silent fail — don't block the UI
    }
  };

  const handleRebuild = async () => {
    setRebuilding(true);
    setRebuildStatus("正在提交重建请求...");
    try {
      const res = await fetch("/api/index/rebuild", { method: "POST" });
      if (res.ok) {
        setRebuildStatus("向量索引重建已启动，请稍候...");
        // Poll for completion
        const poll = setInterval(async () => {
          try {
            const statusRes = await fetch("/api/index/status");
            if (statusRes.ok) {
              const data = await statusRes.json();
              const newCount = data.indexed_count ?? 0;
              setIndexedCount(newCount);
              if (data.status === "idle" || data.status === "completed" || newCount >= (totalCount ?? Infinity)) {
                clearInterval(poll);
                setRebuilding(false);
                setRebuildStatus("索引重建完成！");
                setTimeout(() => setDismissed(true), 3000);
              }
            }
          } catch {
            // continue polling
          }
        }, 3000);
      } else {
        const err = await res.json().catch(() => ({}));
        setRebuildStatus(err.detail || err.message || "重建请求失败");
        setRebuilding(false);
      }
    } catch (e: any) {
      setRebuildStatus("网络错误: " + (e.message || "无法连接服务器"));
      setRebuilding(false);
    }
  };

  // Don't show if dismissed, still loading, or no mismatch
  if (dismissed || indexedCount === null || totalCount === null) return null;
  if (indexedCount >= totalCount) return null;

  const missingCount = totalCount - indexedCount;

  return (
    <div className="flex items-center gap-3 px-4 py-2.5 bg-[#fff8e1] border border-[#ffe082] rounded-lg text-[#5d4037] text-xs font-sans">
      <AlertCircle className="w-4 h-4 text-[#f9a825] shrink-0" />
      <div className="flex-1 min-w-0">
        <span className="font-semibold">发现 {missingCount} 篇未索引文献</span>
        <span className="text-[#8d6e63] ml-2">
          （已索引 {indexedCount}/{totalCount}），是否立即重建向量索引？
        </span>
        {rebuildStatus && (
          <span className="ml-2 text-[#6d4c41]">{rebuildStatus}</span>
        )}
      </div>
      <div className="flex items-center gap-2 shrink-0">
        {rebuilding ? (
          <RefreshCw className="w-4 h-4 text-[#f9a825] animate-spin" />
        ) : rebuildStatus === "索引重建完成！" ? (
          <CheckCircle className="w-4 h-4 text-[#4caf50]" />
        ) : (
          <>
            <button
              onClick={handleRebuild}
              disabled={rebuilding}
              className="bg-[#163328] hover:bg-[#2d4a3e] text-white rounded-lg px-3 py-1.5 text-[11px] font-semibold cursor-pointer flex items-center gap-1 disabled:opacity-50 disabled:cursor-not-allowed"
            >
              <Database className="w-3.5 h-3.5" />
              立即重建
            </button>
            <button
              onClick={() => setDismissed(true)}
              className="text-[#8d6e63] hover:text-[#5d4037] text-[11px] cursor-pointer"
            >
              忽略
            </button>
          </>
        )}
      </div>
    </div>
  );
}
