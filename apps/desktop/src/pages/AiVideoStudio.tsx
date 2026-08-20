import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { api } from "../api/client";
import { useProjectStore } from "../store/projectStore";

export default function AiVideoStudio() {
  const project = useProjectStore((s) => s.currentProject);
  const queryClient = useQueryClient();

  const [chapterId, setChapterId] = useState<number | null>(null);
  const [sceneId, setSceneId] = useState<number | null>(null);
  const [capInput, setCapInput] = useState("");
  // Chỉ dùng để dev/test — buộc dùng MockVideoProvider (color bars giả) thay vì Local
  // MLX/Cloud thật. Local MLX/Cloud hiện chưa được cắm thật (cần Phase 0 feasibility
  // spike trên máy Mac) nên bật mặc định TẮT, có cảnh báo rõ khi bật lên.
  const [forceMock, setForceMock] = useState(false);

  const chaptersQuery = useQuery({
    queryKey: ["chapters", project?.id],
    queryFn: () => api.listChapters(project!.id),
    enabled: !!project,
  });
  const scenesQuery = useQuery({
    queryKey: ["scenes", chapterId],
    queryFn: () => api.listScenes(chapterId!),
    enabled: !!chapterId,
  });
  const budgetQuery = useQuery({
    queryKey: ["aivideo-budget", project?.id],
    queryFn: () => api.getAiVideoBudget(project!.id),
    enabled: !!project,
  });
  const eligibleQuery = useQuery({
    queryKey: ["aivideo-eligible", sceneId],
    queryFn: () => api.checkAiVideoEligible(sceneId!),
    enabled: !!sceneId,
  });

  const setBudgetMutation = useMutation({
    mutationFn: (capUsd: number) => api.setAiVideoBudget(project!.id, capUsd),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["aivideo-budget", project?.id] }),
  });

  const generateMutation = useMutation({
    mutationFn: () => api.generateAiVideo(sceneId!, forceMock),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["aivideo-budget", project?.id] });
      queryClient.invalidateQueries({ queryKey: ["scenes", chapterId] });
    },
  });

  const currentScene = scenesQuery.data?.find((s) => s.id === sceneId);

  if (!project) {
    return <div className="p-6 text-gray-500">Chọn hoặc tạo project ở Dashboard trước.</div>;
  }

  return (
    <div className="p-6 space-y-4 max-w-3xl">
      <h1 className="text-xl font-semibold">AI Video Hybrid — mục 11 (Phase 4)</h1>
      <p className="text-xs text-gray-400">
        Local MLX / Cloud provider CHƯA cắm thật (cần Phase 0 feasibility spike trên máy
        Mac có MLX + model tải sẵn, xem README). Ở chế độ mặc định (production), bấm
        Generate sẽ trả về "chưa triển khai" một cách rõ ràng thay vì giả vờ chạy được —
        đây là hành vi trung thực đã có chủ đích, không phải lỗi.
      </p>

      <div className="border rounded p-4 space-y-2">
        <h2 className="font-medium">Ngân sách AI Video (mục 21/26)</h2>
        {budgetQuery.data && (
          <div className="text-sm space-y-1">
            <p>
              Trần: ${budgetQuery.data.cap_usd.toFixed(2)} — Đã tốn: $
              {budgetQuery.data.spent_usd.toFixed(4)} — Còn lại: $
              {budgetQuery.data.remaining_usd.toFixed(4)}
              {budgetQuery.data.over_budget && (
                <span className="text-red-600 font-medium"> (VƯỢT NGÂN SÁCH)</span>
              )}
            </p>
            <div className="w-full bg-gray-100 rounded h-2 overflow-hidden">
              <div
                className={`h-2 ${budgetQuery.data.over_budget ? "bg-red-500" : "bg-black"}`}
                style={{
                  width: `${Math.min(
                    100,
                    (budgetQuery.data.spent_usd / Math.max(budgetQuery.data.cap_usd, 0.0001)) * 100
                  )}%`,
                }}
              />
            </div>
          </div>
        )}
        <div className="flex gap-2 items-center">
          <input
            className="border rounded px-2 py-1 w-32"
            placeholder="Trần mới (USD)"
            value={capInput}
            onChange={(e) => setCapInput(e.target.value)}
          />
          <button
            className="border rounded px-2 py-1"
            disabled={!capInput || setBudgetMutation.isPending}
            onClick={() => setBudgetMutation.mutate(Number(capInput))}
          >
            Cập nhật trần
          </button>
        </div>
      </div>

      <div className="flex gap-2">
        <select
          className="border rounded px-2 py-1"
          value={chapterId ?? ""}
          onChange={(e) => {
            setChapterId(Number(e.target.value) || null);
            setSceneId(null);
          }}
        >
          <option value="">-- Chọn chapter --</option>
          {chaptersQuery.data?.map((ch) => (
            <option key={ch.id} value={ch.id}>
              {ch.order + 1}. {ch.title}
            </option>
          ))}
        </select>
        <select
          className="border rounded px-2 py-1"
          value={sceneId ?? ""}
          onChange={(e) => setSceneId(Number(e.target.value) || null)}
          disabled={!chapterId}
        >
          <option value="">-- Chọn scene --</option>
          {scenesQuery.data?.map((sc) => (
            <option key={sc.id} value={sc.id}>
              #{sc.id} ({sc.visual_type}, {sc.duration_sec.toFixed(1)}s)
            </option>
          ))}
        </select>
      </div>

      {sceneId && currentScene && (
        <div className="border rounded p-4 space-y-3">
          <p className="text-sm text-gray-600">
            Narration: "{currentScene.narration_text || "(trống)"}"
          </p>
          {eligibleQuery.data && (
            <p className="text-sm">
              Gợi ý eligibility (heuristic từ khóa, mục 11):{" "}
              {eligibleQuery.data.eligible ? (
                <span className="text-green-600 font-medium">Phù hợp AI video</span>
              ) : (
                <span className="text-gray-500">Không có từ khóa gợi ý — cân nhắc dùng animation/ảnh rẻ hơn</span>
              )}
            </p>
          )}

          <label className="flex items-center gap-2 text-xs text-amber-700 bg-amber-50 border border-amber-200 rounded px-2 py-1">
            <input
              type="checkbox"
              checked={forceMock}
              onChange={(e) => setForceMock(e.target.checked)}
            />
            Dùng Mock provider (chỉ để dev/test — sinh video giả color bars, KHÔNG dùng khi
            làm video thật)
          </label>

          <button
            className="bg-black text-white rounded px-3 py-1 w-full"
            onClick={() => generateMutation.mutate()}
            disabled={generateMutation.isPending}
          >
            {generateMutation.isPending ? "Đang tạo..." : "Generate AI Video cho scene này"}
          </button>

          {generateMutation.isError && (
            <p className="text-red-600 text-sm">{(generateMutation.error as Error).message}</p>
          )}

          {generateMutation.data && (
            <div className="text-sm space-y-1">
              <p>
                Kết quả:{" "}
                {generateMutation.data.success ? (
                  <span className="text-green-600 font-medium">
                    Thành công ({generateMutation.data.provider_used})
                  </span>
                ) : (
                  <span className="text-amber-600 font-medium">Không tạo được</span>
                )}
              </p>
              {generateMutation.data.render_path && <p>File: {generateMutation.data.render_path}</p>}
              <ul className="text-xs text-gray-500 list-disc pl-4">
                {generateMutation.data.attempts.map((a, i) => (
                  <li key={i}>{a}</li>
                ))}
              </ul>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
