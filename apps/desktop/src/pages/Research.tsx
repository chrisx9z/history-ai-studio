import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { api } from "../api/client";
import { useProjectStore } from "../store/projectStore";

export default function Research() {
  const project = useProjectStore((s) => s.currentProject);
  const queryClient = useQueryClient();
  const [sourceTitle, setSourceTitle] = useState("");
  const [sourceUrl, setSourceUrl] = useState("");
  const [claimText, setClaimText] = useState("");
  const [controversial, setControversial] = useState(false);

  const sourcesQuery = useQuery({
    queryKey: ["sources", project?.id],
    queryFn: () => api.listSources(project!.id),
    enabled: !!project,
  });
  const claimsQuery = useQuery({
    queryKey: ["claims", project?.id],
    queryFn: () => api.listClaims(project!.id),
    enabled: !!project,
  });

  const addSourceMutation = useMutation({
    mutationFn: () => api.addSource(project!.id, { title: sourceTitle, url: sourceUrl || null }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["sources", project?.id] });
      setSourceTitle("");
      setSourceUrl("");
    },
  });

  const addClaimMutation = useMutation({
    mutationFn: () => api.addClaim(project!.id, { text: claimText, controversial }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["claims", project?.id] });
      setClaimText("");
      setControversial(false);
    },
  });

  if (!project) {
    return <div className="p-6 text-gray-500">Chọn hoặc tạo project ở Dashboard trước.</div>;
  }

  return (
    <div className="p-6 grid grid-cols-2 gap-6">
      <div className="space-y-3">
        <h2 className="font-semibold">Sources</h2>
        <div className="flex gap-2">
          <input
            className="border rounded px-2 py-1 flex-1"
            placeholder="Tên nguồn"
            value={sourceTitle}
            onChange={(e) => setSourceTitle(e.target.value)}
          />
          <input
            className="border rounded px-2 py-1 flex-1"
            placeholder="URL (tùy chọn)"
            value={sourceUrl}
            onChange={(e) => setSourceUrl(e.target.value)}
          />
          <button
            className="border rounded px-2 py-1"
            disabled={!sourceTitle}
            onClick={() => addSourceMutation.mutate()}
          >
            Add
          </button>
        </div>
        <ul className="text-sm space-y-1">
          {sourcesQuery.data?.map((s) => (
            <li key={s.id} className="border-b py-1">
              {s.title} {s.url && <span className="text-gray-400">({s.url})</span>}
            </li>
          ))}
        </ul>
      </div>

      <div className="space-y-3">
        <h2 className="font-semibold">Claims (dùng cho citation gate — mục 5 [SỬA])</h2>
        <textarea
          className="w-full border rounded p-2 text-sm"
          rows={3}
          placeholder="Nội dung claim đã kiểm chứng..."
          value={claimText}
          onChange={(e) => setClaimText(e.target.value)}
        />
        <label className="flex items-center gap-2 text-sm">
          <input
            type="checkbox"
            checked={controversial}
            onChange={(e) => setControversial(e.target.checked)}
          />
          Gây tranh cãi học thuật
        </label>
        <button
          className="border rounded px-2 py-1"
          disabled={!claimText}
          onClick={() => addClaimMutation.mutate()}
        >
          Add Claim
        </button>
        <ul className="text-sm space-y-1">
          {claimsQuery.data?.map((c) => (
            <li key={c.id} className="border-b py-1">
              {c.text} {c.controversial && <span className="text-orange-600">(tranh cãi)</span>}
            </li>
          ))}
        </ul>
      </div>
    </div>
  );
}
