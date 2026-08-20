import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { api, SubtitleCueRow } from "../api/client";
import { useProjectStore } from "../store/projectStore";

export default function SubtitleEditor() {
  const project = useProjectStore((s) => s.currentProject);
  const queryClient = useQueryClient();

  const [chapterId, setChapterId] = useState<number | null>(null);
  const [sceneId, setSceneId] = useState<number | null>(null);
  const [selectedForMerge, setSelectedForMerge] = useState<number[]>([]);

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
  const cuesQuery = useQuery({
    queryKey: ["subtitleCues", sceneId],
    queryFn: () => api.listSubtitleCues(sceneId!),
    enabled: !!sceneId,
  });

  const seedMutation = useMutation({
    mutationFn: () => api.seedSubtitleCues(sceneId!),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["subtitleCues", sceneId] }),
  });

  const exportQuery = useQuery({
    queryKey: ["subtitleSrt", sceneId],
    queryFn: () => api.exportSubtitleSrt(sceneId!),
    enabled: false,
  });

  const mergeMutation = useMutation({
    mutationFn: () => api.mergeSubtitleCues(selectedForMerge[0], selectedForMerge[1]),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["subtitleCues", sceneId] });
      setSelectedForMerge([]);
    },
  });

  if (!project) {
    return <div className="p-6 text-gray-500">Chọn hoặc tạo project ở Dashboard trước.</div>;
  }

  return (
    <div className="p-6 space-y-4 max-w-4xl">
      <h1 className="text-xl font-semibold">Subtitle Editor — mục 13 (Phase 5)</h1>
      <p className="text-xs text-gray-400">
        Sửa tay cue phụ đề đã auto-sinh từ narration: đổi text, tách/gộp cue, dịch timing.
        "Sinh cue ban đầu" sẽ XOÁ mọi chỉnh sửa tay trước đó của scene — chỉ dùng để
        khởi tạo hoặc reset hoàn toàn.
      </p>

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
          onChange={(e) => {
            setSceneId(Number(e.target.value) || null);
            setSelectedForMerge([]);
          }}
          disabled={!chapterId}
        >
          <option value="">-- Chọn scene --</option>
          {scenesQuery.data?.map((sc) => (
            <option key={sc.id} value={sc.id}>
              #{sc.id} ({sc.duration_sec.toFixed(1)}s)
            </option>
          ))}
        </select>
      </div>

      {sceneId && (
        <div className="space-y-3">
          <div className="flex gap-2">
            <button
              className="border rounded px-3 py-1 text-sm"
              onClick={() => seedMutation.mutate()}
              disabled={seedMutation.isPending}
            >
              Sinh cue ban đầu (từ narration)
            </button>
            <button
              className="border rounded px-3 py-1 text-sm"
              onClick={() => exportQuery.refetch()}
            >
              Xem SRT
            </button>
            {selectedForMerge.length === 2 && (
              <button
                className="border rounded px-3 py-1 text-sm bg-black text-white"
                onClick={() => mergeMutation.mutate()}
                disabled={mergeMutation.isPending}
              >
                Gộp 2 cue đã chọn
              </button>
            )}
          </div>

          {seedMutation.isError && (
            <p className="text-red-600 text-sm">{(seedMutation.error as Error).message}</p>
          )}

          {exportQuery.data && (
            <pre className="bg-gray-50 border rounded p-2 text-xs whitespace-pre-wrap max-h-40 overflow-auto">
              {exportQuery.data.srt}
            </pre>
          )}

          <div className="space-y-2">
            {cuesQuery.data?.map((cue) => (
              <CueRow
                key={cue.id}
                cue={cue}
                sceneId={sceneId}
                selected={selectedForMerge.includes(cue.id)}
                onToggleSelect={() =>
                  setSelectedForMerge((prev) =>
                    prev.includes(cue.id)
                      ? prev.filter((id) => id !== cue.id)
                      : prev.length < 2
                      ? [...prev, cue.id]
                      : [prev[1], cue.id]
                  )
                }
              />
            ))}
            {cuesQuery.data?.length === 0 && (
              <p className="text-sm text-gray-400">Chưa có cue nào — bấm "Sinh cue ban đầu" trước.</p>
            )}
          </div>
        </div>
      )}
    </div>
  );
}

function CueRow({
  cue,
  sceneId,
  selected,
  onToggleSelect,
}: {
  cue: SubtitleCueRow;
  sceneId: number;
  selected: boolean;
  onToggleSelect: () => void;
}) {
  const queryClient = useQueryClient();
  const [text, setText] = useState(cue.text);
  const [start, setStart] = useState(String(cue.start_sec));
  const [end, setEnd] = useState(String(cue.end_sec));
  const [splitAt, setSplitAt] = useState("");
  const [error, setError] = useState<string | null>(null);

  const invalidate = () => queryClient.invalidateQueries({ queryKey: ["subtitleCues", sceneId] });

  const updateMutation = useMutation({
    mutationFn: () =>
      api.updateSubtitleCue(cue.id, { text, start_sec: Number(start), end_sec: Number(end) }),
    onSuccess: () => {
      invalidate();
      setError(null);
    },
    onError: (e) => setError((e as Error).message),
  });

  const shiftMutation = useMutation({
    mutationFn: (delta: number) => api.shiftSubtitleCue(cue.id, delta),
    onSuccess: invalidate,
    onError: (e) => setError((e as Error).message),
  });

  const splitMutation = useMutation({
    mutationFn: () => api.splitSubtitleCue(cue.id, Number(splitAt)),
    onSuccess: () => {
      invalidate();
      setSplitAt("");
    },
    onError: (e) => setError((e as Error).message),
  });

  const deleteMutation = useMutation({
    mutationFn: () => api.deleteSubtitleCue(cue.id),
    onSuccess: invalidate,
  });

  return (
    <div className={`border rounded p-2 space-y-1 ${selected ? "ring-2 ring-black" : ""}`}>
      <div className="flex items-center gap-2">
        <input type="checkbox" checked={selected} onChange={onToggleSelect} title="Chọn để gộp" />
        <span className="text-xs text-gray-400 w-8">#{cue.order}</span>
        <input
          className="border rounded px-1 py-0.5 text-xs w-16"
          value={start}
          onChange={(e) => setStart(e.target.value)}
        />
        <span className="text-xs">-</span>
        <input
          className="border rounded px-1 py-0.5 text-xs w-16"
          value={end}
          onChange={(e) => setEnd(e.target.value)}
        />
        <button className="text-xs border rounded px-1" onClick={() => shiftMutation.mutate(-0.5)}>
          ← 0.5s
        </button>
        <button className="text-xs border rounded px-1" onClick={() => shiftMutation.mutate(0.5)}>
          0.5s →
        </button>
        <div className="ml-auto flex gap-1">
          <input
            className="border rounded px-1 py-0.5 text-xs w-16"
            placeholder="tách tại ký tự"
            value={splitAt}
            onChange={(e) => setSplitAt(e.target.value)}
          />
          <button
            className="text-xs border rounded px-1"
            disabled={!splitAt || splitMutation.isPending}
            onClick={() => splitMutation.mutate()}
          >
            Tách
          </button>
          <button className="text-xs border rounded px-1 text-red-600" onClick={() => deleteMutation.mutate()}>
            Xoá
          </button>
        </div>
      </div>
      <div className="flex gap-2">
        <textarea
          className="border rounded px-2 py-1 text-sm flex-1"
          rows={2}
          value={text}
          onChange={(e) => setText(e.target.value)}
        />
        <button
          className="text-xs border rounded px-2 self-start"
          onClick={() => updateMutation.mutate()}
          disabled={updateMutation.isPending}
        >
          Lưu
        </button>
      </div>
      {error && <p className="text-xs text-red-600">{error}</p>}
    </div>
  );
}
