import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "../api/client";
import { useProjectStore } from "../store/projectStore";

export default function Export() {
  const project = useProjectStore((s) => s.currentProject);
  const queryClient = useQueryClient();

  const chaptersQuery = useQuery({
    queryKey: ["chapters", project?.id],
    queryFn: () => api.listChapters(project!.id),
    enabled: !!project,
  });

  const qcQuery = useQuery({
    queryKey: ["qc", project?.id],
    queryFn: () => api.runQC(project!.id),
    enabled: !!project,
  });

  const concatMutation = useMutation({
    mutationFn: (chapterId: number) => api.concatChapter(chapterId),
    onSuccess: () => {
      // Bug tim duoc luc review: truoc day khong invalidate gi ca -> dau "✓" canh ten
      // chapter (dua vao ch.render_path) khong bao gio cap nhat sau khi concat thanh cong,
      // va loi concat (vd chapter chua co scene) bi nuot im lang - da them hien thi loi ben dưới.
      queryClient.invalidateQueries({ queryKey: ["chapters", project?.id] });
      queryClient.invalidateQueries({ queryKey: ["qc", project?.id] });
    },
  });

  const exportMutation = useMutation({
    mutationFn: () => api.exportMaster(project!.id),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["qc", project?.id] }),
  });

  if (!project) {
    return <div className="p-6 text-gray-500">Chọn hoặc tạo project ở Dashboard trước.</div>;
  }

  return (
    <div className="p-6 space-y-6">
      <h1 className="text-xl font-semibold">Export — {project.title}</h1>

      <section className="space-y-2">
        <h2 className="font-medium">1. Concat từng chapter</h2>
        <p className="text-sm text-gray-500">
          Yêu cầu tất cả scene trong chapter đã "Render Full" ở màn hình Timeline.
        </p>
        <div className="flex flex-wrap gap-2">
          {chaptersQuery.data?.map((ch) => (
            <button
              key={ch.id}
              className="border rounded px-2 py-1 text-sm"
              onClick={() => concatMutation.mutate(ch.id)}
              disabled={concatMutation.isPending}
            >
              Concat: {ch.title} {ch.render_path ? "✓" : ""}
            </button>
          ))}
        </div>
        {concatMutation.isError && (
          <p className="text-red-600 text-sm">{(concatMutation.error as Error).message}</p>
        )}
      </section>

      <section className="space-y-2">
        <h2 className="font-medium">2. Quality Control (mục 15 Bước 12)</h2>
        {qcQuery.data && (
          <div className="text-sm space-y-1">
            <p className={qcQuery.data.passed ? "text-green-600" : "text-orange-600"}>
              {qcQuery.data.issue_count} vấn đề tự động phát hiện được.
            </p>
            <ul className="list-disc pl-5">
              {qcQuery.data.issues.map((issue, i) => (
                <li key={i}>{issue}</li>
              ))}
            </ul>
            <p className="text-gray-500 mt-2">Cần người review thủ công:</p>
            <ul className="list-disc pl-5 text-gray-500">
              {qcQuery.data.manual_review_required.map((m, i) => (
                <li key={i}>{m}</li>
              ))}
            </ul>
          </div>
        )}
      </section>

      <section className="space-y-2">
        <h2 className="font-medium">3. Export Master (mục 15 Bước 13)</h2>
        <button
          className="bg-black text-white rounded px-3 py-1"
          onClick={() => exportMutation.mutate()}
          disabled={exportMutation.isPending}
        >
          Export Master + SRT + Description + Sources
        </button>
        {exportMutation.data && (
          <div className="text-sm mt-2 space-y-1">
            <p>Master: {exportMutation.data.master_path}</p>
            <p>SRT: {exportMutation.data.srt_path}</p>
            <p>Description: {exportMutation.data.description_path}</p>
            <p>Sources: {exportMutation.data.sources_path}</p>
            <p>Tổng thời lượng: {exportMutation.data.total_duration_sec}s</p>
            {exportMutation.data.plugin_log && exportMutation.data.plugin_log.length > 0 && (
              <div className="mt-1">
                <p className="text-gray-500">Plugin (mục Plugin System, Phase 5):</p>
                <ul className="list-disc pl-5 text-gray-500">
                  {exportMutation.data.plugin_log.map((l, i) => (
                    <li key={i}>{l}</li>
                  ))}
                </ul>
              </div>
            )}
          </div>
        )}
        {exportMutation.isError && (
          <p className="text-red-600 text-sm">{(exportMutation.error as Error).message}</p>
        )}
      </section>
    </div>
  );
}
