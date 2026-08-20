// AI Historical Video Studio - Tauri entry point.
// Backend Python/FastAPI chạy như một sidecar process riêng (xem README);
// frontend chỉ gọi qua HTTP tới 127.0.0.1:8731.
fn main() {
    tauri::Builder::default()
        .run(tauri::generate_context!())
        .expect("error while running tauri application");
}
