import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { api } from "../api/client";
import { useProjectStore } from "../store/projectStore";

export default function Storyboard() {
  const project = useProjectStore((s) => s.currentProject);
  const [chapterId, setChapterId] = useState<number | null>(null);
  const queryClient = useQueryClient();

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

  const previewMutation = useMutation({
    mutationFn: (sceneId: number) => api.renderScenePreview(sceneId),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["scenes", chapterId] }),
  });

  if (!project) {
    return <div className="p-6 text-gray-500">Chọn hoặc tạo project ở Dashboard trước.</div>;
  }

  return (
    <div className="p-6 space-y-4">
      <h1 className="text-xl font-semibold">Storyboard — {project.title}</h1>

      <select
        className="border rounded px-2 py-1"
        value={chapterId ?? ""}
        onChange={(e) => setChapterId(Number(e.target.value) || null)}
      >
        <option value="">-- Chọn chapter --</option>
        {chaptersQuery.data?.map((ch) => (
          <option key={ch.id} value={ch.id}>
            {ch.order + 1}. {ch.title}
          </option>
        ))}
      </select>

      <div className="grid grid-cols-2 md:grid-cols-3 gap-3">
        {scenesQuery.data?.map((scene) => (
          <div key={scene.id} className="border rounded p-3 space-y-2">
            <p className="text-sm">{scene.narration_text || "(chưa có narration)"}</p>
            <div className="flex justify-between text-xs text-gray-500">
              <span>{scene.visual_type}</span>
              <span>{scene.status}</span>
            </div>
            <button
              className="text-sm border rounded px-2 py-1 w-full"
              onClick={() => previewMutation.mutate(scene.id)}
              disabled={previewMutation.isPending}
            >
              Render Preview
            </button>
          </div>
        ))}
      </div>
      {previewMutation.isError && (
        <p className="text-red-600 text-sm">{(previewMutation.error as Error).message}</p>
      )}
    </div>
  );
}
