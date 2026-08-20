import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { api } from "../api/client";

export default function PluginManager() {
  const queryClient = useQueryClient();
  const [runLog, setRunLog] = useState<Record<string, string[]>>({});
  const [runError, setRunError] = useState<Record<string, string>>({});

  const pluginsQuery = useQuery({
    queryKey: ["plugins"],
    queryFn: () => api.listPlugins(),
  });

  const toggleMutation = useMutation({
    mutationFn: ({ name, enabled }: { name: string; enabled: boolean }) => api.togglePlugin(name, enabled),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["plugins"] }),
  });

  const runMutation = useMutation({
    mutationFn: ({ name }: { name: string }) =>
      api.runPluginHook(name, "on_export", { project_id: 0, master_path: "/tmp/demo_master.mp4" }),
    onSuccess: (data, vars) => {
      setRunLog((prev) => ({ ...prev, [vars.name]: data.log }));
      setRunError((prev) => ({ ...prev, [vars.name]: "" }));
    },
    onError: (e, vars) => setRunError((prev) => ({ ...prev, [vars.name]: (e as Error).message })),
  });

  return (
    <div className="p-6 space-y-4 max-w-2xl">
      <h1 className="text-xl font-semibold">Plugin System — Phase 5</h1>
      <p className="text-xs text-gray-400">
        Plugin được khám phá tự động từ thư mục <code>apps/backend/app/plugins/</code> —
        thả 1 file .py kế thừa PluginBase vào đó là xong, không cần cài đặt gì thêm. GIỚI
        HẠN: hook hiện CHƯA tự động chạy trong pipeline export/render thật, chỉ chạy được
        thủ công qua nút "Test hook" bên dưới (demo/verify plugin hoạt động đúng) — xem
        README phần việc cần làm tiếp.
      </p>

      {pluginsQuery.isError && (
        <p className="text-red-600 text-sm">{(pluginsQuery.error as Error).message}</p>
      )}

      <div className="space-y-2">
        {pluginsQuery.data?.map((plugin) => (
          <div key={plugin.name} className="border rounded p-3 space-y-2">
            <div className="flex items-center justify-between">
              <div>
                <span className="font-medium text-sm">{plugin.name}</span>
                <span className="text-xs text-gray-400 ml-2">v{plugin.version}</span>
              </div>
              <div className="flex items-center gap-2">
                <label className="flex items-center gap-1 text-xs">
                  <input
                    type="checkbox"
                    checked={plugin.enabled}
                    onChange={(e) => toggleMutation.mutate({ name: plugin.name, enabled: e.target.checked })}
                  />
                  Bật
                </label>
                <button
                  className="text-xs border rounded px-2 py-1"
                  onClick={() => runMutation.mutate({ name: plugin.name })}
                  disabled={runMutation.isPending}
                >
                  Test hook on_export
                </button>
              </div>
            </div>
            {runLog[plugin.name] && (
              <ul className="text-xs text-gray-500 list-disc pl-4">
                {runLog[plugin.name].map((l, i) => (
                  <li key={i}>{l}</li>
                ))}
              </ul>
            )}
            {runError[plugin.name] && <p className="text-xs text-red-600">{runError[plugin.name]}</p>}
          </div>
        ))}
        {pluginsQuery.data?.length === 0 && (
          <p className="text-sm text-gray-400">
            Chưa có plugin nào trong <code>app/plugins/</code>.
          </p>
        )}
      </div>
    </div>
  );
}
