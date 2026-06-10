/**
 * @license
 * SPDX-License-Identifier: Apache-2.0
 */

import { useState, useEffect } from "react";
import { Tv, MessageSquare, HardDrive, Wifi, WifiOff } from "lucide-react";
import { useWebSocket } from "./useWebSocket";

export default function StatusBar() {
  const [tickerMsg, setTickerMsg] = useState("正在连通 SmartLit 后台高并发学术分析中心...");
  const [totalLiterature, setTotalLiterature] = useState(8);
  const { connected: wsConnected } = useWebSocket();

  useEffect(() => {
    // Poll logs occasionally to show as the sliding status updates ticker
    const timer = setInterval(() => {
      fetchLatestStatus();
    }, 2500);

    return () => clearInterval(timer);
  }, []);

  const fetchLatestStatus = async () => {
    try {
      // Get records quantity
      const resRec = await fetch("/api/records");
      const dataRec = await resRec.json();
      const records = dataRec.data?.records ?? dataRec.records;
        if (records) {
          setTotalLiterature(records.length);
      }

      // Get latest log
      const resLogs = await fetch("/api/logs");
      const dataLogs = await resLogs.json();
      if (dataLogs.logs && dataLogs.logs.length > 0) {
        // Pick a semi-random log to keep it interesting, or the absolute latest
        const latest = dataLogs.logs[dataLogs.logs.length - 1];
        setTickerMsg(latest);
      }
    } catch (e) {
      // silent fail
    }
  };

  return (
    <footer className="w-full h-11 bg-[#181d1a] border-t border-[#2d312f] px-6 flex items-center justify-between text-[11px] text-[#a4d0bc] font-mono select-none z-30 shrink-0">
      
      {/* Left side: System status badge */}
      <div className="flex items-center gap-2 shrink-0">
        <span className="w-2 h-2 rounded-full bg-[#c8f17a] animate-pulse"></span>
        <span className="font-bold tracking-widest text-white">SYSTEM: ALIVE</span>
        <span className="text-[#727974]">|</span>
        <span className="text-[#727974] hidden sm:inline">DATABASE: LOCAL FIRESTORE PROXY</span>
      </div>

      {/* Middle side: Dynamic scrolling marquee logs */}
      <div className="flex-1 max-w-xl mx-6 overflow-hidden relative hidden md:flex items-center gap-2 text-[#ebefeb] bg-white/5 px-3 py-1 rounded-md border border-white/5">
        <MessageSquare className="w-3.5 h-3.5 text-[#a4d0bc] shrink-0" />
        <span className="font-bold text-[10px] uppercase text-[#a4d0bc]">最新动态:</span>
        <div className="w-full overflow-hidden">
          <div className="whitespace-nowrap animate-marquee">
            {tickerMsg || "等待系统就绪信号..."}
          </div>
        </div>
      </div>

      {/* Right side: Quick indicators */}
      <div className="flex items-center gap-4 shrink-0 font-sans text-[10px] font-bold">
        <div className="flex items-center gap-1.5 text-white">
          <HardDrive className="w-3.5 h-3.5 text-[#a4d0bc]" />
          <span>书库存储: {totalLiterature} 份手稿</span>
        </div>
        <div className={`flex items-center gap-1.5 ${wsConnected ? "text-[#c8f17a]" : "text-yellow-400"}`}>
          {wsConnected ? <Wifi className="w-3.5 h-3.5" /> : <WifiOff className="w-3.5 h-3.5" />}
          <span>{wsConnected ? "WS: CONNECTED" : "WS: POLLING"}</span>
        </div>
      </div>

      {/* Embedded CSS for marquee animation matching Tailwind standard */}
      <style>{`
        @keyframes marquee {
          0% { transform: translateX(10%)}
          100% { transform: translateX(-5%)}
        }
        .animate-marquee {
          animation: marquee 18s linear infinite;
        }
      `}</style>

    </footer>
  );
}
