/**
 * @license
 * SPDX-License-Identifier: Apache-2.0
 */

import { useState } from "react";
import { 
  Menu, 
  X,
  Cpu, 
  BookOpen, 
  Layers, 
  Settings, 
  Activity,
  Tags,
  Brain,
  RefreshCw
} from "lucide-react";

// Import modular pages
import Sidebar from "./components/Sidebar";
import LiteratureProcessing from "./components/LiteratureProcessing";
import LiteratureLibrary from "./components/LiteratureLibrary";
import Classification from "./components/Classification";
import RagAssistant from "./components/RagAssistant";
import SynthesisGenerator from "./components/SynthesisGenerator";
import SettingsPanel from "./components/SettingsPanel";
import SyncManager from "./components/SyncManager";
import SystemDiagnostics from "./components/SystemDiagnostics";
import StatusBar from "./components/StatusBar";
import { ToastProvider } from "./components/Toast";
import ErrorBoundary from "./components/ErrorBoundary";
import IndexRebuildPrompt from "./components/IndexRebuildPrompt";

export default function App() {
  const [activeTab, setActiveTab] = useState(0);
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);

  // Tabs routing matching indexes
  const renderTabContent = () => {
    switch (activeTab) {
      case 0:
        return <LiteratureProcessing />;
      case 1:
        return <LiteratureLibrary />;
      case 2:
        return <Classification />;
      case 3:
        return <RagAssistant />;
      case 4:
        return <SynthesisGenerator />;
      case 5:
        return <SettingsPanel />;
      case 6:
        return <SyncManager />;
      case 7:
        return <SystemDiagnostics />;
      default:
        return <LiteratureProcessing />;
    }
  };

  const navItems = [
    { id: 0, label: "文献处理", icon: Cpu },
    { id: 1, label: "我的书库", icon: BookOpen },
    { id: 2, label: "分类管理", icon: Tags },
    { id: 3, label: "智库问答", icon: Brain },
    { id: 4, label: "知识合成", icon: Layers },
    { id: 5, label: "系统设置", icon: Settings },
    { id: 6, label: "同步数据", icon: RefreshCw },
    { id: 7, label: "运行状态", icon: Activity },
  ];

  return (
    <ErrorBoundary>
      <ToastProvider>
        <div className="flex flex-col h-screen w-screen bg-[#f8faf8] text-[#181d1a] overflow-hidden">
          
          {/* Top Banner on Mobile, Hidden on Desktop */}
          <header className="md:hidden w-full h-14 bg-[#ebefeb] border-b border-[#c1c8c3] px-4 flex items-center justify-between z-30 shrink-0">
            <div className="flex items-center gap-2">
              <div className="w-8 h-8 bg-[#163328] rounded-full flex items-center justify-center text-white text-base">
                {"📖"}
              </div>
              <span className="font-serif text-md font-bold text-[#163328]">SmartLit v4</span>
            </div>
            <button
              onClick={() => setMobileMenuOpen(!mobileMenuOpen)}
              className="p-1 hover:bg-[#dfe3e0] text-[#163328] rounded-lg transition-colors cursor-pointer"
            >
              {mobileMenuOpen ? <X className="w-6 h-6" /> : <Menu className="w-6 h-6" />}
            </button>
          </header>

          {/* Main Container Layout */}
          <div className="flex-1 flex overflow-hidden w-full relative">
            
            {/* Desktop Sidebar navigation */}
            <Sidebar activeTab={activeTab} setActiveTab={setActiveTab} />

            {/* Mobile Dropdown Navigation overlay */}
            {mobileMenuOpen && (
              <div className="md:hidden absolute top-0 left-0 w-full bg-[#ebefeb] border-b border-[#c1c8c3] shadow-lg py-4 px-2 z-20 flex flex-col gap-1.5 animate-in slide-in-from-top duration-200">
                {navItems.map((item) => {
                  const IconComponent = item.icon;
                  const isActive = activeTab === item.id;
                  return (
                    <button
                      key={item.id}
                      onClick={() => {
                        setActiveTab(item.id);
                        setMobileMenuOpen(false);
                      }}
                      className={`w-full py-2.5 px-4 rounded-xl flex items-center gap-3 font-sans text-xs font-semibold cursor-pointer text-left transition-colors ${
                        isActive 
                          ? "bg-[#163328] text-white" 
                          : "text-[#424844] hover:bg-[#dfe3e0]"
                      }`}
                    >
                      <IconComponent className="w-4 h-4" />
                      <span>{item.label}</span>
                    </button>
                  );
                })}
              </div>
            )}

            {/* Right Workspace Main Viewport */}
            <main className="flex-1 h-full overflow-y-auto px-4 md:px-8 py-6 pb-20 bg-gradient-to-br from-[#f8faf8] via-[#f1f5f2]/40 to-[#e5eae6]/30 relative">
              
              {/* Subtle Background scholarly decorative watermark */}
              <div className="absolute right-10 bottom-24 font-serif text-8xl text-[#163328]/5 pointer-events-none uppercase font-bold select-none hidden lg:block">
                SmartLit
              </div>

              <div className="relative z-10 w-full animate-in fade-in duration-300">
                {renderTabContent()}
              </div>
            </main>

          </div>

          {/* Index rebuild notification bar */}
          <div className="px-4 md:px-8 pb-1">
            <IndexRebuildPrompt />
          </div>

          {/* Persistent global footer */}
          <StatusBar />

        </div>
      </ToastProvider>
    </ErrorBoundary>
  );
}
