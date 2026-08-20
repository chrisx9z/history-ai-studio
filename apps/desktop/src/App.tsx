import { useState } from "react";
import Dashboard from "./pages/Dashboard";
import Research from "./pages/Research";
import ScriptEditor from "./pages/ScriptEditor";
import CharacterStudio from "./pages/CharacterStudio";
import MapStudio from "./pages/MapStudio";
import Storyboard from "./pages/Storyboard";
import Timeline from "./pages/Timeline";
import SubtitleEditor from "./pages/SubtitleEditor";
import PluginManager from "./pages/PluginManager";
import Export from "./pages/Export";
import { useProjectStore } from "./store/projectStore";

// Tab "AI Video" (page AiVideoStudio.tsx) đã bỏ khỏi quy trình chính theo quyết định thật
// của người dùng sau khi test trên máy Mac M4 Max thật: sinh video AI local (đã thử LTX-2
// 19B và Wan2.2 T2V-14B, kể cả bản pre-converted né được lỗi OOM) vẫn quá chậm để dùng thực
// tế cho video chất lượng cao (xem docs/OPEN_SOURCE_MODELS_SETUP.md). Code backend
// (routers/aivideo.py, services/ai_video_service.py, ai_video_orchestrator.py) và page
// AiVideoStudio.tsx VẪN GIỮ NGUYÊN, đã test đầy đủ - chỉ ẩn khỏi nav chính, không xoá, để
// có thể bật lại dễ dàng nếu sau này có model/phần cứng nhanh hơn.
const TABS = [
  { key: "dashboard", label: "Dashboard", Component: Dashboard },
  { key: "research", label: "Research", Component: Research },
  { key: "script", label: "Script Editor", Component: ScriptEditor },
  { key: "characters", label: "Character Studio", Component: CharacterStudio },
  { key: "map", label: "Map Studio", Component: MapStudio },
  { key: "storyboard", label: "Storyboard", Component: Storyboard },
  { key: "timeline", label: "Timeline", Component: Timeline },
  { key: "subtitles", label: "Subtitle Editor", Component: SubtitleEditor },
  { key: "plugins", label: "Plugins", Component: PluginManager },
  { key: "export", label: "Export", Component: Export },
] as const;

export default function App() {
  const [active, setActive] = useState<(typeof TABS)[number]["key"]>("dashboard");
  const project = useProjectStore((s) => s.currentProject);
  const ActiveComponent = TABS.find((t) => t.key === active)!.Component;

  return (
    <div className="h-screen flex flex-col">
      <nav className="border-b flex items-center gap-1 px-4 py-2">
        {TABS.map((t) => (
          <button
            key={t.key}
            onClick={() => setActive(t.key)}
            className={`text-sm px-3 py-1 rounded ${
              active === t.key ? "bg-black text-white" : "text-gray-600 hover:bg-gray-100"
            }`}
          >
            {t.label}
          </button>
        ))}
        <span className="ml-auto text-xs text-gray-400">
          {project ? `Project: ${project.title}` : "Chưa chọn project"}
        </span>
      </nav>
      <main className="flex-1 overflow-auto">
        <ActiveComponent />
      </main>
    </div>
  );
}
