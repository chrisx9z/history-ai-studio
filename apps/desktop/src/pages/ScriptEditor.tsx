import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { api } from "../api/client";
import { useProjectStore } from "../store/projectStore";

export default function ScriptEditor() {
  const project = useProjectStore((s) => s.currentProject);
  const queryClient = useQueryClient();
  const [narrationByChapter, setNarrationByChapter] = useState<Record<number, string>>({});
  // provider_used ("mlx_lm" = LLM thật, "stub" = fallback cơ học) - hiện cho người dùng biết
  // outline/narration vừa sinh có phải do LLM viết hay chỉ là khung/ghép claim thô.
  const [outlineProvider, setOutlineProvider] = useState<string | null>(null);
  const [narrationProviderByChapter, setNarrationProviderByChapter] = useState<Record<number, string>>({});

  const chaptersQuery = useQuery({
    queryKey: ["chapters", project?.id],
    queryFn: () => api.listChapters(project!.id),
    enabled: !!project,
  });

  const outlineMutation = useMutation({
    mutationFn: () => api.generateOutline(project!.id),
    onSuccess: (res) => {
      setOutlineProvider(res.provider_used);
      queryClient.invalidateQueries({ queryKey: ["chapters", project?.id] });
    },
  });

  const draftMutation = useMutation({
    mutationFn: (chapterId: number) => api.draftNarration(chapterId),
    onSuccess: (res) => {
      setNarrationByChapter((prev) => ({ ...prev, [res.chapter_id]: res.narration }));
      if (res.provider_used) {
        setNarrationProviderByChapter((prev) => ({ ...prev, [res.chapter_id]: res.provider_used! }));
      }
    },
  });

  const splitMutation = useMutation({
    mutationFn: ({ chapterId, narration }: { chapterId: number; narration: string }) =>
      api.splitChapter(chapterId, narration),
  });

  if (!project) {
    return <div className="p-6 text-gray-500">Chọn hoặc tạo project ở Dashboard trước.</div>;
  }

  return (
    <div className="p-6 space-y-4">
      <div className="flex justify-between items-center">
        <h1 className="text-xl font-semibold">Script Editor — {project.title}</h1>
        <div className="flex items-center gap-2">
          {outlineProvider && (
            <span className="text-xs text-gray-500">
              nguồn: {outlineProvider}
              {outlineProvider === "stub" && " (chưa có LLM, mới là khung cơ học)"}
            </span>
          )}
          <button
            className="bg-black text-white rounded px-3 py-1"
            onClick={() => outlineMutation.mutate()}
            disabled={outlineMutation.isPending}
          >
            Generate Outline
          </button>
        </div>
      </div>

      <div className="space-y-3">
        {chaptersQuery.data?.map((ch) => (
          <div key={ch.id} className="border rounded p-3 space-y-2">
            <div className="flex justify-between">
              <span className="font-medium">
                {ch.order + 1}. {ch.title}
              </span>
              <span className="text-sm text-gray-500">{ch.duration_sec.toFixed(0)}s</span>
            </div>

            <textarea
              className="w-full border rounded p-2 text-sm"
              rows={3}
              placeholder="Narration (dựa trên claims đã research)..."
              value={narrationByChapter[ch.id] ?? ""}
              onChange={(e) =>
                setNarrationByChapter((prev) => ({ ...prev, [ch.id]: e.target.value }))
              }
            />

            <div className="flex gap-2">
              <button
                className="text-sm border rounded px-2 py-1"
                onClick={() => draftMutation.mutate(ch.id)}
              >
                Draft narration từ claims
              </button>
              {narrationProviderByChapter[ch.id] && (
                <span className="text-xs text-gray-500 self-center">
                  nguồn: {narrationProviderByChapter[ch.id]}
                  {narrationProviderByChapter[ch.id] === "stub" && " (ghép claim thô, chưa có LLM)"}
                </span>
              )}
              <button
                className="text-sm border rounded px-2 py-1"
                onClick={() =>
                  splitMutation.mutate({ chapterId: ch.id, narration: narrationByChapter[ch.id] ?? "" })
                }
                disabled={!narrationByChapter[ch.id]}
              >
                Split thành scenes
              </button>
            </div>
          </div>
        ))}
      </div>
      {(outlineMutation.isError || splitMutation.isError) && (
        <p className="text-red-600 text-sm">
          {((outlineMutation.error ?? splitMutation.error) as Error)?.message}
        </p>
      )}
    </div>
  );
}
