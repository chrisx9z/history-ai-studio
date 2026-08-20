import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { api, type Project } from "../api/client";
import { useProjectStore } from "../store/projectStore";

export default function Dashboard() {
  const [topic, setTopic] = useState("");
  const queryClient = useQueryClient();
  const currentProject = useProjectStore((s) => s.currentProject);
  const setCurrentProject = useProjectStore((s) => s.setCurrentProject);

  const projectsQuery = useQuery({ queryKey: ["projects"], queryFn: api.listProjects });

  const createMutation = useMutation({
    mutationFn: () => api.createProject({ title: topic, topic, target_duration_sec: 600 }),
    onSuccess: (project) => {
      setCurrentProject(project);
      queryClient.invalidateQueries({ queryKey: ["projects"] });
      setTopic("");
    },
  });

  const deleteMutation = useMutation({
    mutationFn: (projectId: number) => api.deleteProject(projectId),
    onSuccess: (_data, projectId) => {
      // Nếu đang xoá đúng project đang mở, bỏ chọn nó để tránh các tab khác (Script/Timeline)
      // tiếp tục gọi API với 1 project_id đã không còn tồn tại.
      if (currentProject?.id === projectId) {
        setCurrentProject(null);
      }
      queryClient.invalidateQueries({ queryKey: ["projects"] });
    },
  });

  return (
    <div className="p-6 space-y-4">
      <h1 className="text-xl font-semibold">AI Historical Video Studio</h1>

      <div className="flex gap-2">
        <input
          className="border rounded px-2 py-1 flex-1"
          placeholder="Chủ đề video (ví dụ: Thành Cát Tư Hãn)"
          value={topic}
          onChange={(e) => setTopic(e.target.value)}
        />
        <button
          className="bg-black text-white rounded px-3 py-1 disabled:opacity-50"
          disabled={!topic || createMutation.isPending}
          onClick={() => createMutation.mutate()}
        >
          New Project
        </button>
      </div>

      <ul className="divide-y">
        {projectsQuery.data?.map((p) => (
          <li
            key={p.id}
            onClick={() => setCurrentProject(p)}
            className={`py-2 flex justify-between items-center cursor-pointer px-2 rounded group ${
              currentProject?.id === p.id ? "bg-gray-100" : "hover:bg-gray-50"
            }`}
          >
            <span>{p.title}</span>
            <span className="flex items-center gap-2">
              <span className="text-sm text-gray-500">{p.status}</span>
              <button
                className="text-xs text-red-600 border border-red-200 rounded px-1.5 py-0.5 opacity-0 group-hover:opacity-100 disabled:opacity-50"
                disabled={deleteMutation.isPending}
                onClick={(e) => {
                  // Chặn click nổi bọt lên <li> (sẽ setCurrentProject(p) - không muốn chọn
                  // project ngay lúc đang xoá nó).
                  e.stopPropagation();
                  if (window.confirm(`Xoá project "${p.title}"? Toàn bộ chapter/scene/timeline sẽ mất - không thể hoàn tác.`)) {
                    deleteMutation.mutate(p.id);
                  }
                }}
              >
                Xoá
              </button>
            </span>
          </li>
        ))}
      </ul>
      {projectsQuery.data && projectsQuery.data.length === 0 && (
        <p className="text-sm text-gray-400">Chưa có project nào. Tạo project mới ở trên.</p>
      )}
      {deleteMutation.isError && (
        <p className="text-sm text-red-600">{(deleteMutation.error as Error).message}</p>
      )}

      {currentProject && <NarratorVoicePicker project={currentProject} />}

      <ModelManager />
    </div>
  );
}

/** Model Manager - mục 17. Model nặng (script LLM/ảnh/video) không được resident đồng thời
 * trên máy 32-36GB RAM (xem model_lifecycle.py). Trước đây không có cách nào ở UI để biết
 * model nào đang giữ RAM hay chủ động giải phóng - đặc biệt quan trọng từ khi model viết
 * kịch bản mặc định đổi sang Qwen3-32B-4bit (~18.4GB, người dùng tự chọn dù đã được cảnh
 * báo chiếm hơn nửa RAM máy). Panel này hiện trạng thái thật từ GET /models/status + nút
 * giải phóng qua POST /models/unload-all - không tự động refetch liên tục (tránh gọi API
 * thừa khi không cần), người dùng tự bấm "Làm mới" khi muốn kiểm tra. */
function ModelManager() {
  const queryClient = useQueryClient();
  const statusQuery = useQuery({ queryKey: ["model-status"], queryFn: api.getModelStatus });

  const unloadMutation = useMutation({
    mutationFn: () => api.unloadAllModels(),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["model-status"] }),
  });

  const residentLabels: Record<string, string> = {
    script_llm: "LLM viết kịch bản (~18.4GB mặc định)",
    image_model: "Model sinh ảnh",
    video_model: "Model sinh video",
  };

  const resident = statusQuery.data?.resident ?? [];

  return (
    <div className="border rounded p-4 space-y-2">
      <div className="flex justify-between items-center">
        <h2 className="font-medium">Model Manager</h2>
        <div className="flex gap-2">
          <button
            className="text-sm border rounded px-2 py-1"
            onClick={() => statusQuery.refetch()}
            disabled={statusQuery.isFetching}
          >
            Làm mới
          </button>
          <button
            className="text-sm border rounded px-2 py-1 disabled:opacity-50"
            onClick={() => unloadMutation.mutate()}
            disabled={unloadMutation.isPending || resident.length === 0}
          >
            Giải phóng RAM
          </button>
        </div>
      </div>

      {statusQuery.isLoading && <p className="text-sm text-gray-400">Đang kiểm tra…</p>}

      {statusQuery.data && resident.length === 0 && (
        <p className="text-sm text-gray-500">Không có model nặng nào đang giữ RAM.</p>
      )}

      {resident.length > 0 && (
        <ul className="text-sm list-disc pl-5">
          {resident.map((slot) => (
            <li key={slot}>{residentLabels[slot] ?? slot}</li>
          ))}
        </ul>
      )}

      {unloadMutation.data && unloadMutation.data.released.length > 0 && (
        <p className="text-sm text-green-700">
          Đã giải phóng: {unloadMutation.data.released.join(", ")}
        </p>
      )}

      {unloadMutation.isError && (
        <p className="text-sm text-red-600">{(unloadMutation.error as Error).message}</p>
      )}
    </div>
  );
}

/** Chọn giọng người kể chuyện cho project đang mở. Trước đây `narrator_voice` mắc kẹt ở
 * "default" vĩnh viễn vì không có UI/endpoint nào sửa được - giờ đọc danh sách giọng thật
 * từ GET /voices (Piper + kho NGHI-TTS hơn 20 giọng Việt) và lưu qua PATCH /projects/{id}. */
function NarratorVoicePicker({ project }: { project: Project }) {
  const queryClient = useQueryClient();
  const setCurrentProject = useProjectStore((s) => s.setCurrentProject);
  const voicesQuery = useQuery({ queryKey: ["voices"], queryFn: api.listVoices });

  const updateMutation = useMutation({
    mutationFn: (narrator_voice: string) => api.updateProject(project.id, { narrator_voice }),
    onSuccess: (updated) => {
      // Cập nhật cả store (thanh tiêu đề + các tab khác đọc từ đây) lẫn cache list project,
      // nếu không UI sẽ vẫn hiện giọng cũ cho tới khi người dùng bấm lại vào project.
      setCurrentProject(updated);
      queryClient.invalidateQueries({ queryKey: ["projects"] });
    },
  });

  const piper = voicesQuery.data?.engines.find((e) => e.engine === "piper_nghitts");
  const sayEngine = voicesQuery.data?.engines.find((e) => e.engine === "say_preview");
  // Ưu tiên giọng Piper (chất lượng thật); chỉ rơi về `say` khi Piper chưa cài/cấu hình.
  const options = piper?.available ? piper.voices : sayEngine?.available ? sayEngine.voices : [];
  const activeEngine = piper?.available ? "piper_nghitts" : sayEngine?.available ? "say_preview" : null;

  return (
    <div className="border rounded p-4 space-y-2">
      <h2 className="font-medium">Giọng người kể chuyện — {project.title}</h2>

      {voicesQuery.isLoading && <p className="text-sm text-gray-400">Đang tải danh sách giọng…</p>}

      {options.length > 0 && (
        <div className="flex items-center gap-2">
          <select
            className="border rounded px-2 py-1"
            value={project.narrator_voice}
            disabled={updateMutation.isPending}
            onChange={(e) => updateMutation.mutate(e.target.value)}
          >
            {/* Giá trị hiện tại có thể không nằm trong danh sách (vd "default" lúc mới tạo
                project, hoặc giọng của kho model đã bị xoá) - vẫn phải hiện nó, nếu không
                <select> sẽ tự nhảy sang option đầu tiên và gây hiểu nhầm là đã đổi giọng. */}
            {!options.includes(project.narrator_voice) && (
              <option value={project.narrator_voice}>{project.narrator_voice} (chưa có sẵn)</option>
            )}
            {options.map((v) => (
              <option key={v} value={v}>
                {v}
              </option>
            ))}
          </select>
          <span className="text-xs text-gray-500">
            engine: {activeEngine}
            {activeEngine === "say_preview" && " — chỉ để preview, không nên dùng cho bản final"}
          </span>
        </div>
      )}

      {voicesQuery.data && options.length === 0 && (
        <div className="text-sm text-amber-700 bg-amber-50 border border-amber-200 rounded p-2 space-y-1">
          <p>Chưa có giọng nào dùng được. Lý do từng engine:</p>
          <ul className="list-disc pl-5">
            {voicesQuery.data.engines.map((e) => (
              <li key={e.engine}>
                <span className="font-mono">{e.engine}</span>: {e.reason ?? "OK"}
              </li>
            ))}
          </ul>
          <p>Xem hướng dẫn cài đặt: {voicesQuery.data.setup_doc}</p>
        </div>
      )}

      {updateMutation.isError && (
        <p className="text-sm text-red-600">{(updateMutation.error as Error).message}</p>
      )}
    </div>
  );
}
