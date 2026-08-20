import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { api } from "../api/client";
import { useProjectStore } from "../store/projectStore";

export default function CharacterStudio() {
  const project = useProjectStore((s) => s.currentProject);
  const queryClient = useQueryClient();
  const [name, setName] = useState("");
  const [era, setEra] = useState("");
  const [selectedCharacterId, setSelectedCharacterId] = useState<number | null>(null);

  const [assetType, setAssetType] = useState("pose");
  const [assetLabel, setAssetLabel] = useState("");
  const [assetPath, setAssetPath] = useState("");
  const [isMaster, setIsMaster] = useState(false);

  const charactersQuery = useQuery({
    queryKey: ["characters", project?.id],
    queryFn: () => api.listCharacters(project!.id),
    enabled: !!project,
  });

  const assetsQuery = useQuery({
    queryKey: ["characterAssets", selectedCharacterId],
    queryFn: () => api.listCharacterAssets(project!.id, selectedCharacterId!),
    enabled: !!project && !!selectedCharacterId,
  });

  const consistencyQuery = useQuery({
    queryKey: ["characterConsistency", selectedCharacterId],
    queryFn: () => api.getCharacterConsistency(project!.id, selectedCharacterId!),
    enabled: !!project && !!selectedCharacterId,
  });

  const addCharacterMutation = useMutation({
    mutationFn: () => api.addCharacter(project!.id, { name, era: era || undefined }),
    onSuccess: (character) => {
      queryClient.invalidateQueries({ queryKey: ["characters", project?.id] });
      setSelectedCharacterId(character.id);
      setName("");
      setEra("");
    },
  });

  const addAssetMutation = useMutation({
    mutationFn: () =>
      api.addCharacterAsset(project!.id, selectedCharacterId!, {
        asset_type: assetType,
        label: assetLabel,
        image_path: assetPath,
        is_master: isMaster,
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["characterAssets", selectedCharacterId] });
      queryClient.invalidateQueries({ queryKey: ["characterConsistency", selectedCharacterId] });
      setAssetLabel("");
      setAssetPath("");
      setIsMaster(false);
    },
  });

  if (!project) {
    return <div className="p-6 text-gray-500">Chọn hoặc tạo project ở Dashboard trước.</div>;
  }

  return (
    <div className="p-6 grid grid-cols-3 gap-6">
      <div className="space-y-3">
        <h2 className="font-semibold">Nhân vật (Character Bible — mục 7)</h2>
        <input
          className="border rounded px-2 py-1 w-full"
          placeholder="Tên nhân vật"
          value={name}
          onChange={(e) => setName(e.target.value)}
        />
        <input
          className="border rounded px-2 py-1 w-full"
          placeholder="Giai đoạn lịch sử (vd Napoleonic Wars)"
          value={era}
          onChange={(e) => setEra(e.target.value)}
        />
        <button
          className="border rounded px-2 py-1 w-full"
          disabled={!name || addCharacterMutation.isPending}
          onClick={() => addCharacterMutation.mutate()}
        >
          Thêm nhân vật
        </button>
        {addCharacterMutation.isError && (
          <p className="text-red-600 text-sm">{(addCharacterMutation.error as Error).message}</p>
        )}

        <ul className="divide-y mt-4">
          {charactersQuery.data?.map((c) => (
            <li
              key={c.id}
              onClick={() => setSelectedCharacterId(c.id)}
              className={`py-2 px-2 cursor-pointer rounded ${
                selectedCharacterId === c.id ? "bg-gray-100" : "hover:bg-gray-50"
              }`}
            >
              <div className="font-medium">{c.name}</div>
              {c.era && <div className="text-xs text-gray-500">{c.era}</div>}
            </li>
          ))}
        </ul>
      </div>

      <div className="space-y-3">
        <h2 className="font-semibold">Asset (master / pose / expression)</h2>
        {!selectedCharacterId ? (
          <p className="text-sm text-gray-400">Chọn 1 nhân vật ở cột bên trái.</p>
        ) : (
          <>
            <select
              className="border rounded px-2 py-1 w-full"
              value={assetType}
              onChange={(e) => setAssetType(e.target.value)}
            >
              <option value="master">master</option>
              <option value="pose">pose</option>
              <option value="expression">expression</option>
              <option value="wardrobe">wardrobe</option>
            </select>
            <input
              className="border rounded px-2 py-1 w-full"
              placeholder="Label (vd standing, neutral, angry...)"
              value={assetLabel}
              onChange={(e) => setAssetLabel(e.target.value)}
            />
            <input
              className="border rounded px-2 py-1 w-full"
              placeholder="Đường dẫn ảnh (image_path)"
              value={assetPath}
              onChange={(e) => setAssetPath(e.target.value)}
            />
            <label className="flex items-center gap-2 text-sm">
              <input type="checkbox" checked={isMaster} onChange={(e) => setIsMaster(e.target.checked)} />
              Đây là ảnh master (reference gốc)
            </label>
            <button
              className="border rounded px-2 py-1 w-full"
              disabled={!assetLabel || !assetPath || addAssetMutation.isPending}
              onClick={() => addAssetMutation.mutate()}
            >
              Thêm asset
            </button>
            {addAssetMutation.isError && (
              <p className="text-red-600 text-sm">{(addAssetMutation.error as Error).message}</p>
            )}

            <ul className="divide-y mt-4 text-sm">
              {assetsQuery.data?.map((a) => (
                <li key={a.id} className="py-2 flex justify-between">
                  <span>
                    {a.is_master ? "★ " : ""}
                    {a.asset_type}/{a.label}
                  </span>
                  <span className="text-gray-500">
                    {a.similarity_score != null ? `${(a.similarity_score * 100).toFixed(0)}%` : "-"}
                  </span>
                </li>
              ))}
            </ul>
          </>
        )}
      </div>

      <div className="space-y-3">
        <h2 className="font-semibold">Consistency Score (mục 8)</h2>
        {!selectedCharacterId ? (
          <p className="text-sm text-gray-400">Chọn 1 nhân vật để xem.</p>
        ) : consistencyQuery.data ? (
          <div className="text-sm space-y-1">
            <p>Tổng số asset: {consistencyQuery.data.total_assets}</p>
            <p>Đã tính điểm: {consistencyQuery.data.scored_assets}</p>
            <p>
              Điểm trung bình:{" "}
              {consistencyQuery.data.average_similarity != null
                ? `${(consistencyQuery.data.average_similarity * 100).toFixed(1)}%`
                : "chưa có"}
            </p>
            {consistencyQuery.data.needs_review_asset_ids.length > 0 && (
              <p className="text-orange-600">
                Cần review asset ID: {consistencyQuery.data.needs_review_asset_ids.join(", ")}
              </p>
            )}
            <p className="text-xs text-gray-400 mt-2">
              Lưu ý: điểm dựa trên so sánh pixel đơn giản (không phải AI face-recognition
              thật), chỉ đủ phát hiện lệch màu/bố cục rõ rệt.
            </p>
          </div>
        ) : null}
      </div>
    </div>
  );
}
