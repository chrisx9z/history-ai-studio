import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { api, Territory, Route } from "../api/client";
import { useProjectStore } from "../store/projectStore";

export default function MapStudio() {
  const project = useProjectStore((s) => s.currentProject);
  const queryClient = useQueryClient();

  const [chapterId, setChapterId] = useState<number | null>(null);
  const [sceneId, setSceneId] = useState<number | null>(null);

  const [year, setYear] = useState("1812");
  const [centerLon, setCenterLon] = useState("10.0");
  const [centerLat, setCenterLat] = useState("50.0");
  const [zoom, setZoom] = useState("3.0");

  const [territories, setTerritories] = useState<Territory[]>([]);
  const [routes, setRoutes] = useState<Route[]>([]);

  const [tEntity, setTEntity] = useState("");
  const [tGeojsonPath, setTGeojsonPath] = useState("");
  const [tColor, setTColor] = useState("#1A2A44");

  const [rFromLon, setRFromLon] = useState("");
  const [rFromLat, setRFromLat] = useState("");
  const [rToLon, setRToLon] = useState("");
  const [rToLat, setRToLat] = useState("");
  const [rColor, setRColor] = useState("#B5292A");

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

  const createMapSceneMutation = useMutation({
    mutationFn: () =>
      api.createMapScene(sceneId!, {
        year: year ? Number(year) : undefined,
        camera_center_lon: Number(centerLon),
        camera_center_lat: Number(centerLat),
        camera_zoom: Number(zoom),
        territories,
        routes,
      }),
  });

  const renderStaticMutation = useMutation({
    mutationFn: () => api.renderMapSceneStatic(sceneId!),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["scenes", chapterId] }),
  });

  const renderAnimationMutation = useMutation({
    mutationFn: () => api.renderMapSceneAnimation(sceneId!),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["scenes", chapterId] }),
  });

  if (!project) {
    return <div className="p-6 text-gray-500">Chọn hoặc tạo project ở Dashboard trước.</div>;
  }

  return (
    <div className="p-6 space-y-4">
      <h1 className="text-xl font-semibold">Map Studio — mục 10 (Phase 3)</h1>
      <p className="text-xs text-gray-400">
        Dùng Pillow + phép chiếu equirectangular đơn giản thay cho MapLibre GL/Chromium
        (sandbox dev không có 2 công cụ này) — đủ cho territory + route animation cơ bản,
        không có basemap thật.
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
          onChange={(e) => setSceneId(Number(e.target.value) || null)}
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
        <div className="grid grid-cols-2 gap-6">
          <div className="space-y-3">
            <h2 className="font-medium">Camera + Year</h2>
            <div className="flex gap-2">
              <input className="border rounded px-2 py-1 w-24" placeholder="Năm" value={year} onChange={(e) => setYear(e.target.value)} />
              <input className="border rounded px-2 py-1 w-28" placeholder="Center lon" value={centerLon} onChange={(e) => setCenterLon(e.target.value)} />
              <input className="border rounded px-2 py-1 w-28" placeholder="Center lat" value={centerLat} onChange={(e) => setCenterLat(e.target.value)} />
              <input className="border rounded px-2 py-1 w-20" placeholder="Zoom" value={zoom} onChange={(e) => setZoom(e.target.value)} />
            </div>

            <h2 className="font-medium">Territory</h2>
            <div className="flex gap-2">
              <input className="border rounded px-2 py-1 flex-1" placeholder="Tên (vd French Empire)" value={tEntity} onChange={(e) => setTEntity(e.target.value)} />
              <input className="border rounded px-2 py-1 flex-1" placeholder="Đường dẫn .geojson" value={tGeojsonPath} onChange={(e) => setTGeojsonPath(e.target.value)} />
              <input className="border rounded px-2 py-1 w-24" type="color" value={tColor} onChange={(e) => setTColor(e.target.value)} />
              <button
                className="border rounded px-2 py-1"
                disabled={!tEntity || !tGeojsonPath}
                onClick={() => {
                  setTerritories((prev) => [...prev, { entity: tEntity, geojson_path: tGeojsonPath, color: tColor }]);
                  setTEntity("");
                  setTGeojsonPath("");
                }}
              >
                +
              </button>
            </div>
            <ul className="text-sm">
              {territories.map((t, i) => (
                <li key={i}>{t.entity} — {t.geojson_path}</li>
              ))}
            </ul>

            <h2 className="font-medium">Route (2 điểm: from → to)</h2>
            <div className="grid grid-cols-2 gap-2">
              <input className="border rounded px-2 py-1" placeholder="From lon" value={rFromLon} onChange={(e) => setRFromLon(e.target.value)} />
              <input className="border rounded px-2 py-1" placeholder="From lat" value={rFromLat} onChange={(e) => setRFromLat(e.target.value)} />
              <input className="border rounded px-2 py-1" placeholder="To lon" value={rToLon} onChange={(e) => setRToLon(e.target.value)} />
              <input className="border rounded px-2 py-1" placeholder="To lat" value={rToLat} onChange={(e) => setRToLat(e.target.value)} />
            </div>
            <div className="flex gap-2">
              <input className="border rounded px-2 py-1 w-24" type="color" value={rColor} onChange={(e) => setRColor(e.target.value)} />
              <button
                className="border rounded px-2 py-1"
                disabled={!rFromLon || !rFromLat || !rToLon || !rToLat}
                onClick={() => {
                  setRoutes((prev) => [
                    ...prev,
                    {
                      coordinates: [
                        [Number(rFromLon), Number(rFromLat)],
                        [Number(rToLon), Number(rToLat)],
                      ],
                      color: rColor,
                      width: 4,
                    },
                  ]);
                  setRFromLon("");
                  setRFromLat("");
                  setRToLon("");
                  setRToLat("");
                }}
              >
                + Thêm route
              </button>
            </div>
            <ul className="text-sm">
              {routes.map((r, i) => (
                <li key={i}>
                  {r.coordinates[0].join(",")} → {r.coordinates[r.coordinates.length - 1].join(",")}
                </li>
              ))}
            </ul>
          </div>

          <div className="space-y-3">
            <h2 className="font-medium">Tạo + Render</h2>
            <button
              className="bg-black text-white rounded px-3 py-1 w-full"
              onClick={() => createMapSceneMutation.mutate()}
              disabled={createMapSceneMutation.isPending}
            >
              Lưu Map Scene
            </button>
            {createMapSceneMutation.isError && (
              <p className="text-red-600 text-sm">{(createMapSceneMutation.error as Error).message}</p>
            )}
            {createMapSceneMutation.isSuccess && (
              <p className="text-green-600 text-sm">Đã lưu map scene #{createMapSceneMutation.data.id}</p>
            )}

            <button
              className="border rounded px-2 py-1 w-full"
              onClick={() => renderStaticMutation.mutate()}
              disabled={!createMapSceneMutation.isSuccess || renderStaticMutation.isPending}
            >
              Render tĩnh (route hiện đủ 100%)
            </button>
            <button
              className="border rounded px-2 py-1 w-full"
              onClick={() => renderAnimationMutation.mutate()}
              disabled={!createMapSceneMutation.isSuccess || routes.length === 0 || renderAnimationMutation.isPending}
            >
              Render animation (route tiến dần)
            </button>
            {(renderStaticMutation.isError || renderAnimationMutation.isError) && (
              <p className="text-red-600 text-sm">
                {((renderStaticMutation.error ?? renderAnimationMutation.error) as Error)?.message}
              </p>
            )}
            {renderStaticMutation.data && <p className="text-sm">Render: {renderStaticMutation.data.render_path}</p>}
            {renderAnimationMutation.data && (
              <p className="text-sm">
                Animation ({renderAnimationMutation.data.n_frames} frame): {renderAnimationMutation.data.render_path}
              </p>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
