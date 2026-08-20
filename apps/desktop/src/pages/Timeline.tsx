import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useRef, useState } from "react";
import { api, Track } from "../api/client";
import { useProjectStore } from "../store/projectStore";

const PX_PER_SEC = 20; // ty le pixel/giay tren timeline - co dinh cho Phase 5 MVP, chua co zoom

export default function Timeline() {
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

  const jobsQuery = useQuery({
    queryKey: ["renderJobs", project?.id],
    queryFn: () => api.listRenderJobs(project!.id),
    enabled: !!project,
    refetchInterval: 4000,
  });

  const fullRenderMutation = useMutation({
    mutationFn: (sceneId: number) => api.renderSceneFull(sceneId),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["scenes", chapterId] });
      queryClient.invalidateQueries({ queryKey: ["renderJobs", project?.id] });
    },
  });

  if (!project) {
    return <div className="p-6 text-gray-500">Chọn hoặc tạo project ở Dashboard trước.</div>;
  }

  return (
    <div className="p-6 space-y-6">
      <h1 className="text-xl font-semibold">Timeline — {project.title}</h1>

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

      <div className="space-y-2">
        {scenesQuery.data?.map((scene) => (
          <div key={scene.id} className="border rounded p-2 flex justify-between items-center">
            <span className="text-sm truncate max-w-md">{scene.narration_text}</span>
            <div className="flex items-center gap-2">
              <span className="text-xs text-gray-500">{scene.duration_sec.toFixed(1)}s</span>
              <button
                className="text-sm border rounded px-2 py-1"
                onClick={() => fullRenderMutation.mutate(scene.id)}
                disabled={fullRenderMutation.isPending}
              >
                Render Full (TTS + Subtitle)
              </button>
            </div>
          </div>
        ))}
      </div>
      {fullRenderMutation.isError && (
        <p className="text-red-600 text-sm">{(fullRenderMutation.error as Error).message}</p>
      )}

      {chapterId && <MultitrackEditor chapterId={chapterId} />}

      <div>
        <h2 className="font-medium mb-2">Render Jobs</h2>
        <ul className="text-sm space-y-1">
          {jobsQuery.data?.map((job) => (
            <li key={job.id} className="flex justify-between border-b py-1">
              <span>
                {job.scope} #{job.target_id}
              </span>
              <span
                className={
                  job.status === "failed"
                    ? "text-red-600"
                    : job.status === "done"
                    ? "text-green-600"
                    : "text-gray-500"
                }
              >
                {job.status}
              </span>
            </li>
          ))}
        </ul>
      </div>
    </div>
  );
}

function MultitrackEditor({ chapterId }: { chapterId: number }) {
  const queryClient = useQueryClient();
  const [newTrackType, setNewTrackType] = useState("audio");
  const [newTrackName, setNewTrackName] = useState("");
  const [mixResult, setMixResult] = useState<string | null>(null);
  const [mixError, setMixError] = useState<string | null>(null);

  const tracksQuery = useQuery({
    queryKey: ["tracks", chapterId],
    queryFn: () => api.listTracks(chapterId),
  });

  const createTrackMutation = useMutation({
    mutationFn: () => api.createTrack(chapterId, { track_type: newTrackType, name: newTrackName }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["tracks", chapterId] });
      setNewTrackName("");
    },
  });

  const mixMutation = useMutation({
    mutationFn: () => api.mixChapterAudio(chapterId),
    onSuccess: (data) => {
      setMixResult(`Mixdown: ${data.mixdown_path} (${data.tracks_mixed} track)`);
      setMixError(null);
    },
    onError: (e) => {
      setMixError((e as Error).message);
      setMixResult(null);
    },
  });

  return (
    <div className="border rounded p-4 space-y-4">
      <div className="flex justify-between items-center">
        <div>
          <h2 className="font-medium">Multitrack Timeline — mục 14 (Phase 5)</h2>
          <p className="text-xs text-gray-400">Kéo thân clip để đổi vị trí, di chuột lên clip để trim/xoá/keyframe.</p>
        </div>
        <div className="flex gap-2 items-center">
          <select
            className="border rounded px-2 py-1 text-sm"
            value={newTrackType}
            onChange={(e) => setNewTrackType(e.target.value)}
          >
            <option value="video">video (V)</option>
            <option value="audio">audio (A)</option>
            <option value="subtitle">subtitle (S)</option>
          </select>
          <input
            className="border rounded px-2 py-1 text-sm"
            placeholder="Tên track (vd A1 Narration)"
            value={newTrackName}
            onChange={(e) => setNewTrackName(e.target.value)}
          />
          <button
            className="border rounded px-2 py-1 text-sm"
            disabled={!newTrackName || createTrackMutation.isPending}
            onClick={() => createTrackMutation.mutate()}
          >
            + Thêm track
          </button>
        </div>
      </div>

      <div className="space-y-2">
        {tracksQuery.data?.map((track) => (
          <TrackLane key={track.id} track={track} chapterId={chapterId} />
        ))}
        {tracksQuery.data?.length === 0 && (
          <p className="text-sm text-gray-400">Chưa có track nào — thêm track ở trên để bắt đầu.</p>
        )}
      </div>

      <div className="border-t pt-3 space-y-2">
        <h3 className="font-medium text-sm">Audio Mixer</h3>
        <p className="text-xs text-gray-400">
          Trộn tất cả track audio chưa muted (dùng volume_db của từng track + start_sec của
          clip đầu tiên trên track đó) thành 1 file mixdown thật qua ffmpeg.
        </p>
        <button
          className="bg-black text-white rounded px-3 py-1 text-sm"
          onClick={() => mixMutation.mutate()}
          disabled={mixMutation.isPending}
        >
          {mixMutation.isPending ? "Đang mix..." : "Mix Audio"}
        </button>
        {mixResult && <p className="text-sm text-green-600">{mixResult}</p>}
        {mixError && <p className="text-sm text-red-600">{mixError}</p>}
      </div>
    </div>
  );
}

function TrackLane({ track, chapterId }: { track: Track; chapterId: number }) {
  const queryClient = useQueryClient();
  const [newClipPath, setNewClipPath] = useState("");
  const [newClipStart, setNewClipStart] = useState("0");

  const clipsQuery = useQuery({
    queryKey: ["clips", track.id],
    queryFn: () => api.listClips(track.id),
  });

  const updateTrackMutation = useMutation({
    mutationFn: (data: Partial<Pick<Track, "muted" | "volume_db">>) => api.updateTrack(track.id, data),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["tracks", chapterId] }),
  });

  const addClipMutation = useMutation({
    mutationFn: () =>
      api.addClip(track.id, { source_path: newClipPath, start_sec: Number(newClipStart) }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["clips", track.id] });
      setNewClipPath("");
    },
  });

  const trackColor =
    track.track_type === "video" ? "bg-blue-50 border-blue-200" :
    track.track_type === "audio" ? "bg-green-50 border-green-200" :
    "bg-amber-50 border-amber-200";

  const timelineWidth = Math.max(
    600,
    ...(clipsQuery.data?.map((c) => (c.start_sec + c.duration_sec) * PX_PER_SEC) ?? [600])
  );

  return (
    <div className={`border rounded p-2 ${trackColor}`}>
      <div className="flex items-center gap-2 mb-2">
        <span className="text-sm font-medium w-32 truncate">{track.name}</span>
        <span className="text-xs text-gray-400 uppercase">{track.track_type}</span>
        {track.track_type === "audio" && (
          <>
            <label className="text-xs flex items-center gap-1">
              <input
                type="checkbox"
                checked={track.muted}
                onChange={(e) => updateTrackMutation.mutate({ muted: e.target.checked })}
              />
              Mute
            </label>
            <input
              type="range"
              min={-40}
              max={12}
              value={track.volume_db}
              onChange={(e) => updateTrackMutation.mutate({ volume_db: Number(e.target.value) })}
              className="w-24"
            />
            <span className="text-xs text-gray-500 w-14">{track.volume_db.toFixed(0)} dB</span>
          </>
        )}
        <div className="ml-auto flex gap-1">
          <input
            className="border rounded px-1 py-0.5 text-xs w-40"
            placeholder="source_path"
            value={newClipPath}
            onChange={(e) => setNewClipPath(e.target.value)}
          />
          <input
            className="border rounded px-1 py-0.5 text-xs w-16"
            placeholder="start (s)"
            value={newClipStart}
            onChange={(e) => setNewClipStart(e.target.value)}
          />
          <button
            className="border rounded px-2 py-0.5 text-xs bg-white"
            disabled={!newClipPath || addClipMutation.isPending}
            onClick={() => addClipMutation.mutate()}
          >
            + Clip
          </button>
        </div>
      </div>
      {addClipMutation.isError && (
        <p className="text-xs text-red-600 mb-1">{(addClipMutation.error as Error).message}</p>
      )}

      <div className="relative h-10 bg-white/60 rounded overflow-x-auto" style={{ width: "100%" }}>
        <div className="relative h-full" style={{ width: `${timelineWidth}px` }}>
          {clipsQuery.data?.map((clip) => (
            <ClipBlock key={clip.id} clip={clip} trackId={track.id} />
          ))}
        </div>
      </div>
    </div>
  );
}

function ClipBlock({ clip, trackId }: { clip: { id: number; start_sec: number; duration_sec: number; source_path: string; trim_in: number; trim_out?: number | null }; trackId: number }) {
  const queryClient = useQueryClient();
  const [trimIn, setTrimIn] = useState(String(clip.trim_in));
  const [trimOut, setTrimOut] = useState(clip.trim_out != null ? String(clip.trim_out) : "");
  const [showKf, setShowKf] = useState(false);

  // Kéo-thả bằng chuột thật (không dùng thư viện npm - registry bị chặn trong sandbox dev,
  // xem README mục "Việc cần làm tiếp"). dragOffsetPx là độ lệch TẠM THỜI chỉ để vẽ mượt lúc
  // đang kéo - vị trí thật (clip.start_sec) chỉ đổi sau khi thả chuột và PATCH thành công,
  // tránh gọi API dồn dập theo từng pixel di chuyển.
  const [isDragging, setIsDragging] = useState(false);
  const [dragOffsetPx, setDragOffsetPx] = useState(0);
  const dragStartXRef = useRef(0);

  const trimMutation = useMutation({
    mutationFn: () => api.updateClipTrim(clip.id, Number(trimIn), trimOut ? Number(trimOut) : undefined),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["clips", trackId] }),
  });

  const deleteMutation = useMutation({
    mutationFn: () => api.deleteClip(clip.id),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["clips", trackId] }),
  });

  const positionMutation = useMutation({
    mutationFn: (startSec: number) => api.updateClipPosition(clip.id, startSec),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["clips", trackId] }),
  });

  const handleDragStart = (e: React.MouseEvent) => {
    // Không bắt đầu kéo nếu bấm vào nút/input trong toolbar hover (trim/KF/xoá) - closest()
    // đi ngược lên DOM tìm ancestor gần nhất khớp selector, đúng cách chuẩn để phân biệt
    // "kéo thân clip" và "tương tác control bên trong clip".
    if ((e.target as HTMLElement).closest("button, input")) return;
    e.preventDefault();
    dragStartXRef.current = e.clientX;
    setIsDragging(true);
    setDragOffsetPx(0);

    const handleMove = (moveEvent: MouseEvent) => {
      setDragOffsetPx(moveEvent.clientX - dragStartXRef.current);
    };
    const handleUp = (upEvent: MouseEvent) => {
      const deltaPx = upEvent.clientX - dragStartXRef.current;
      window.removeEventListener("mousemove", handleMove);
      window.removeEventListener("mouseup", handleUp);
      setIsDragging(false);
      setDragOffsetPx(0);
      // Bỏ qua kéo quá ngắn (< 3px) - coi là click nhầm, không gọi API cho 1 cú nhích tay
      // không chủ ý.
      if (Math.abs(deltaPx) < 3) return;
      const newStart = Math.max(0, clip.start_sec + deltaPx / PX_PER_SEC);
      positionMutation.mutate(newStart);
    };
    window.addEventListener("mousemove", handleMove);
    window.addEventListener("mouseup", handleUp);
  };

  const liveStartSec = clip.start_sec + (isDragging ? dragOffsetPx / PX_PER_SEC : 0);

  return (
    <div
      className={`absolute top-1 bottom-1 bg-white border rounded shadow-sm px-2 flex flex-col justify-center text-xs group select-none ${
        isDragging ? "cursor-grabbing shadow-lg z-30 opacity-90" : "cursor-grab"
      }`}
      style={{
        left: `${clip.start_sec * PX_PER_SEC + (isDragging ? dragOffsetPx : 0)}px`,
        width: `${Math.max(clip.duration_sec * PX_PER_SEC, 60)}px`,
      }}
      title={clip.source_path}
      onMouseDown={handleDragStart}
    >
      <span className="truncate pointer-events-none">{clip.source_path.split("/").pop()}</span>
      {isDragging && (
        <span className="absolute -top-6 left-0 bg-black text-white text-xs px-1.5 py-0.5 rounded whitespace-nowrap">
          {liveStartSec.toFixed(1)}s
        </span>
      )}
      <div className="hidden group-hover:flex gap-1 items-center absolute -top-8 left-0 bg-white border rounded p-1 shadow z-10">
        <input className="border w-10 text-xs" value={trimIn} onChange={(e) => setTrimIn(e.target.value)} />
        <span>-</span>
        <input className="border w-10 text-xs" value={trimOut} onChange={(e) => setTrimOut(e.target.value)} placeholder="hết" />
        <button className="text-xs px-1 border rounded" onClick={() => trimMutation.mutate()}>
          Trim
        </button>
        <button className="text-xs px-1 border rounded" onClick={() => setShowKf((v) => !v)}>
          KF
        </button>
        <button className="text-xs px-1 border rounded text-red-600" onClick={() => deleteMutation.mutate()}>
          Xoá
        </button>
      </div>
      {positionMutation.isError && (
        <p className="absolute -bottom-5 left-0 text-red-600 text-xs whitespace-nowrap">
          {(positionMutation.error as Error).message}
        </p>
      )}
      {showKf && (
        <KeyframePanel clipId={clip.id} clipDuration={clip.duration_sec} onClose={() => setShowKf(false)} />
      )}
    </div>
  );
}

function KeyframePanel({
  clipId,
  clipDuration,
  onClose,
}: {
  clipId: number;
  clipDuration: number;
  onClose: () => void;
}) {
  const queryClient = useQueryClient();
  const [property, setProperty] = useState("opacity");
  const [timeSec, setTimeSec] = useState("0");
  const [value, setValue] = useState("1");
  const [previewResult, setPreviewResult] = useState<string | null>(null);
  const [previewError, setPreviewError] = useState<string | null>(null);

  const keyframesQuery = useQuery({
    queryKey: ["keyframes", clipId],
    queryFn: () => api.listKeyframes(clipId),
  });

  const addMutation = useMutation({
    mutationFn: () =>
      api.addKeyframe(clipId, { property, time_sec: Number(timeSec), value: Number(value) }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["keyframes", clipId] }),
  });

  const deleteMutation = useMutation({
    mutationFn: (keyframeId: number) => api.deleteKeyframe(keyframeId),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["keyframes", clipId] }),
  });

  const previewMutation = useMutation({
    mutationFn: () => api.renderKeyframePreview(clipId),
    onSuccess: (data) => {
      setPreviewResult(`${data.preview_path} (${data.n_frames} frame, thuộc tính: ${data.properties_animated.join(", ")})`);
      setPreviewError(null);
    },
    onError: (e) => {
      setPreviewError((e as Error).message);
      setPreviewResult(null);
    },
  });

  return (
    <div
      className="absolute top-full left-0 mt-1 bg-white border rounded shadow-lg p-2 z-20 w-64 text-xs space-y-1"
      onClick={(e) => e.stopPropagation()}
    >
      <div className="flex justify-between items-center">
        <span className="font-medium">Keyframes (ảnh tĩnh hoặc video)</span>
        <button className="text-gray-400" onClick={onClose}>
          ✕
        </button>
      </div>
      <ul className="space-y-0.5 max-h-24 overflow-auto">
        {keyframesQuery.data?.map((kf) => (
          <li key={kf.id} className="flex justify-between items-center">
            <span>
              {kf.property} @{kf.time_sec.toFixed(1)}s = {kf.value}
            </span>
            <button className="text-red-600" onClick={() => deleteMutation.mutate(kf.id)}>
              ✕
            </button>
          </li>
        ))}
        {keyframesQuery.data?.length === 0 && <li className="text-gray-400">Chưa có keyframe</li>}
      </ul>
      <div className="flex gap-1 items-center">
        <select className="border rounded text-xs" value={property} onChange={(e) => setProperty(e.target.value)}>
          <option value="opacity">opacity</option>
          <option value="scale">scale</option>
          <option value="x">x</option>
          <option value="y">y</option>
        </select>
        <input
          className="border rounded w-12 text-xs"
          placeholder={`0-${clipDuration.toFixed(1)}`}
          value={timeSec}
          onChange={(e) => setTimeSec(e.target.value)}
        />
        <input className="border rounded w-12 text-xs" value={value} onChange={(e) => setValue(e.target.value)} />
        <button className="border rounded px-1" onClick={() => addMutation.mutate()} disabled={addMutation.isPending}>
          +
        </button>
      </div>
      {addMutation.isError && <p className="text-red-600">{(addMutation.error as Error).message}</p>}

      <button
        className="border rounded px-2 py-0.5 w-full bg-black text-white"
        onClick={() => previewMutation.mutate()}
        disabled={previewMutation.isPending}
      >
        {previewMutation.isPending ? "Đang render..." : "Render Preview"}
      </button>
      {previewResult && <p className="text-green-600 break-all">{previewResult}</p>}
      {previewError && <p className="text-red-600 break-all">{previewError}</p>}
    </div>
  );
}
