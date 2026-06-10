import { Component, ErrorInfo, ReactNode } from "react";
import { AlertTriangle, RefreshCw } from "lucide-react";

interface Props {
  children: ReactNode;
}

interface State {
  hasError: boolean;
  error: Error | null;
}

export default class ErrorBoundary extends Component<Props, State> {
  constructor(props: Props) {
    super(props);
    this.state = { hasError: false, error: null };
  }

  static getDerivedStateFromError(error: Error): State {
    return { hasError: true, error };
  }

  componentDidCatch(error: Error, errorInfo: ErrorInfo) {
    console.error("ErrorBoundary caught:", error, errorInfo);
  }

  render() {
    if (this.state.hasError) {
      return (
        <div className="flex flex-col items-center justify-center h-screen bg-[#f8faf8] text-[#181d1a] p-8">
          <AlertTriangle className="w-16 h-16 text-[#ba1a1a] mb-4" />
          <h1 className="font-serif text-2xl font-bold text-[#163328] mb-2">页面渲染错误</h1>
          <p className="text-sm text-[#727974] mb-4 text-center max-w-md">
            {this.state.error?.message || "发生了未知错误，请刷新页面重试。"}
          </p>
          <button
            onClick={() => window.location.reload()}
            className="bg-[#163328] hover:bg-[#2d4a3e] text-white rounded-xl px-6 py-2.5 font-sans text-xs font-semibold cursor-pointer flex items-center gap-1.5"
          >
            <RefreshCw className="w-4 h-4" />
            刷新页面
          </button>
        </div>
      );
    }
    return this.props.children;
  }
}
