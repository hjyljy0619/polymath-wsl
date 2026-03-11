#![cfg_attr(
  all(not(debug_assertions), target_os = "windows"),
  windows_subsystem = "windows"
)]

use std::process::{Child, Command, Stdio};
use std::fs::OpenOptions;
use std::io::{Write, BufRead, BufReader};
use std::thread;
use std::sync::Mutex;
use std::path::PathBuf;
use tauri::Manager;

struct BackendChild(Mutex<Option<Child>>);

#[cfg(target_os = "windows")]
fn kill_listeners_on_port(port: u16) {
  // netstat -ano 출력에서 LISTENING 인 PID를 찾아 강제 종료
  // (초보자 UX 우선: "이미 떠 있는 예전 백엔드"로 인한 포트 충돌을 확실히 제거)
  // 타임아웃 추가로 무한 대기 방지
  let output = Command::new("cmd")
    .args(["/C", &format!("netstat -ano | findstr :{} | findstr LISTENING", port)])
    .output();

  let Ok(output) = output else { return };
  let text = String::from_utf8_lossy(&output.stdout);
  
  let mut pids: Vec<u32> = Vec::new();
  for line in text.lines() {
    // 예: TCP    127.0.0.1:8000         0.0.0.0:0              LISTENING       23780
    let parts: Vec<&str> = line.split_whitespace().collect();
    if let Some(pid_str) = parts.last() {
      if let Ok(pid) = pid_str.parse::<u32>() {
        if !pids.contains(&pid) {
          pids.push(pid);
        }
      }
    }
  }

  for pid in pids {
    let _ = Command::new("cmd")
      .args(["/C", &format!("taskkill /F /PID {}", pid)])
      .output();
  }
}

#[cfg(not(target_os = "windows"))]
fn kill_listeners_on_port(_port: u16) {}

/// Get project root directory (works for both dev and release)
fn get_project_root() -> PathBuf {
  // Try to find project root by looking for known files
  if let Ok(exe_path) = std::env::current_exe() {
    // Release: exe is at desktop/src-tauri/target/release/
    // Go up 4 levels to get to project root
    if let Some(root) = exe_path.ancestors().nth(4) {
      let polymath_marker = root.join("backend").join("polymath");
      if polymath_marker.exists() {
        return root.to_path_buf();
      }
    }
    // Try 5 levels (for debug builds)
    if let Some(root) = exe_path.ancestors().nth(5) {
      let polymath_marker = root.join("backend").join("polymath");
      if polymath_marker.exists() {
        return root.to_path_buf();
      }
    }
  }
  // Fallback to hardcoded path
  PathBuf::from("C:\\Polymath")
}

fn log_debug(msg: &str) {
  let project_root = get_project_root();
  let log_path = project_root.join("tauri_debug.log");
  if let Ok(mut file) = OpenOptions::new()
    .create(true)
    .append(true)
    .open(&log_path)
  {
    let timestamp = chrono::Local::now().format("%Y-%m-%d %H:%M:%S");
    let _ = writeln!(file, "[{}] {}", timestamp, msg);
  }
}

fn write_if_missing(path: &std::path::Path, content: &str) -> std::io::Result<()> {
  if !path.exists() {
    if let Some(parent) = path.parent() {
      std::fs::create_dir_all(parent)?;
    }
    std::fs::write(path, content)?;
  }
  Ok(())
}

fn ensure_runtime_dirs(home: &std::path::Path) -> std::io::Result<()> {
  std::fs::create_dir_all(home.join("dna"))?;
  std::fs::create_dir_all(home.join("data").join("runs"))?;
  std::fs::create_dir_all(home.join("data").join("datasets"))?;

  write_if_missing(&home.join("dna").join("soul.md"), "너는 Polymath Pro, 초학문적 천재 AI야.\n")?;
  write_if_missing(&home.join("dna").join("prisms.json"), r#"{"lenses":[]}"#)?;
  write_if_missing(&home.join("dna").join("humility_rules.json"), r#"{"abstain_rules":[],"never_do":[]}"#)?;
  Ok(())
}

fn main() {
  let project_root = get_project_root();

  // Clear previous log
  let _ = std::fs::remove_file(project_root.join("tauri_debug.log"));
  let _ = std::fs::remove_file(project_root.join("backend_output.log"));
  log_debug("Polymath Pro starting...");
  log_debug(&format!("Project root: {:?}", project_root));

  tauri::Builder::default()
    .manage(BackendChild(Mutex::new(None)))
    .setup(|app| {
      log_debug("Tauri setup starting...");

      let app_data = tauri::api::path::app_data_dir(&app.config()).ok_or_else(|| {
        std::io::Error::new(std::io::ErrorKind::Other, "Failed to get app_data_dir")
      })?;
      let home = app_data.join("polymath_pro");
      log_debug(&format!("POLYMATH_HOME: {:?}", home));

      ensure_runtime_dirs(&home)?;
      log_debug("Runtime dirs ensured");

      // IMPORTANT (초보자용): 기존에 떠 있는 백엔드가 8000을 잡고 있으면
      // 새 백엔드가 바인드 실패 → 앱은 예전 백엔드에 붙어 "같은 에러"가 반복됨
      // 앱 실행 시점에 8000 포트 점유 프로세스를 정리한다.
      log_debug("Preflight: killing any LISTENING process on port 8000...");
      kill_listeners_on_port(8000);
      
      // 잠시 대기 (프로세스 종료 완료)
      thread::sleep(std::time::Duration::from_secs(2));

      // Spawn backend using the built executable (OneDir mode)
      let project_root = get_project_root();
      let backend_dir = project_root
        .join("backend")
        .join("pyinstaller")
        .join("dist")
        .join("polymath_backend");
      let exe_path = backend_dir.join("polymath_backend.exe");

      log_debug(&format!("Backend exe path: {:?}", exe_path));
      
      // Check if exe exists
      if !exe_path.exists() {
        log_debug(&format!("ERROR: Backend exe not found at {:?}", exe_path));
        return Ok(());
      }

      log_debug("Backend exe found, attempting to spawn with output capture...");

      // Log file path
      let backend_log = project_root.join("backend_output.log");

      #[cfg(target_os = "windows")]
      let mut cmd = Command::new(&exe_path);
      #[cfg(not(target_os = "windows"))]
      let mut cmd = Command::new(&exe_path);
      
      cmd.env("POLYMATH_HOME", home.to_string_lossy().to_string())
        .env("POLYMATH_PORT", "8000")
        .current_dir(&backend_dir)
        .stdout(Stdio::piped())
        .stderr(Stdio::piped());
      
      #[cfg(target_os = "windows")]
      {
        use std::os::windows::process::CommandExt;
        cmd.creation_flags(0x08000000); // CREATE_NO_WINDOW
      }
      
      match cmd.spawn() {
        Ok(mut child) => {
          let pid = child.id();
          log_debug(&format!("Backend spawned! PID: {}", pid));

          // Capture stdout in background thread
          let stdout_log = backend_log.clone();
          if let Some(stdout) = child.stdout.take() {
            thread::spawn(move || {
              let reader = BufReader::new(stdout);
              for line in reader.lines() {
                if let Ok(line) = line {
                  if let Ok(mut file) = OpenOptions::new()
                    .create(true)
                    .append(true)
                    .open(&stdout_log)
                  {
                    let _ = writeln!(file, "[STDOUT] {}", line);
                  }
                }
              }
            });
          }

          // Capture stderr in background thread
          let stderr_log = backend_log.clone();
          if let Some(stderr) = child.stderr.take() {
            thread::spawn(move || {
              let reader = BufReader::new(stderr);
              for line in reader.lines() {
                if let Ok(line) = line {
                  if let Ok(mut file) = OpenOptions::new()
                    .create(true)
                    .append(true)
                    .open(&stderr_log)
                  {
                    let _ = writeln!(file, "[STDERR] {}", line);
                  }
                }
              }
            });
          }

          log_debug("Output capture threads started");
          
          // 백엔드 준비 대기를 백그라운드 스레드로 이동 (앱 응답성 유지)
          let project_root_clone = project_root.clone();
          thread::spawn(move || {
            let log_path = project_root_clone.join("tauri_debug.log");
            let log_file = || {
              OpenOptions::new()
                .create(true)
                .append(true)
                .open(&log_path)
                .ok()
            };
            
            if let Some(mut file) = log_file() {
              let timestamp = chrono::Local::now().format("%Y-%m-%d %H:%M:%S");
              let _ = writeln!(file, "[{}] Waiting for backend to be ready (port 8000)...", timestamp);
            }
            
            // 백엔드가 시작되는 데 시간이 필요하므로 처음 5초는 대기
            thread::sleep(std::time::Duration::from_secs(5));
            
            let mut ready = false;
            for i in 0..60 {
              thread::sleep(std::time::Duration::from_secs(1));
              
              // 포트 8000이 LISTENING 상태인지 확인
              let check_output = Command::new("cmd")
                .args(["/C", "netstat -ano | findstr :8000 | findstr LISTENING"])
                .output();
              
              if let Ok(output) = check_output {
                let text = String::from_utf8_lossy(&output.stdout);
                if !text.trim().is_empty() {
                  if let Some(mut file) = log_file() {
                    let timestamp = chrono::Local::now().format("%Y-%m-%d %H:%M:%S");
                    let _ = writeln!(file, "[{}] Backend ready! Port 8000 is LISTENING (attempt {})", timestamp, i + 1);
                  }
                  ready = true;
                  break;
                }
              }
            }
            
            if !ready {
              if let Some(mut file) = log_file() {
                let timestamp = chrono::Local::now().format("%Y-%m-%d %H:%M:%S");
                let _ = writeln!(file, "[{}] WARNING: Backend may not be ready yet, but continuing anyway...", timestamp);
              }
            }
          });
          
          // 앱은 바로 계속 진행 (백엔드 준비는 백그라운드에서 확인)
          let state = app.state::<BackendChild>();
          *state.0.lock().unwrap() = Some(child);
        }
        Err(e) => {
          log_debug(&format!("ERROR spawning backend: {}", e));
        }
      }

      log_debug("Tauri setup complete");
      Ok(())
    })
    .on_window_event(|event| {
      if let tauri::WindowEvent::CloseRequested { .. } = event.event() {
        log_debug("Window close requested, terminating backend process tree...");
        let app = event.window().app_handle();
        if let Some(state) = app.try_state::<BackendChild>() {
          if let Some(mut child) = state.0.lock().unwrap().take() {
            let pid = child.id();
            
            // Windows: taskkill /F /T로 프로세스 트리 전체 종료
            // /F = 강제 종료, /T = 하위 프로세스 포함 (트리 킬)
            #[cfg(target_os = "windows")]
            {
              let kill_result = Command::new("cmd")
                .args(["/C", &format!("taskkill /F /T /PID {}", pid)])
                .output();
              
              match kill_result {
                Ok(output) => {
                  let stdout = String::from_utf8_lossy(&output.stdout);
                  let stderr = String::from_utf8_lossy(&output.stderr);
                  log_debug(&format!("taskkill result - stdout: {}, stderr: {}", stdout.trim(), stderr.trim()));
                }
                Err(e) => {
                  log_debug(&format!("taskkill failed: {}, falling back to child.kill()", e));
                  let _ = child.kill();
                }
              }
            }
            
            // Non-Windows: 기본 kill 사용
            #[cfg(not(target_os = "windows"))]
            {
              let _ = child.kill();
            }
            
            log_debug("Backend process tree terminated");
          }
        }
        
        // 추가 안전장치: 8000 포트에서 여전히 리스닝 중인 프로세스가 있으면 정리
        log_debug("Cleanup: Killing any remaining processes on port 8000...");
        kill_listeners_on_port(8000);
      }
    })
    .run(tauri::generate_context!())
    .expect("error while running Polymath Pro desktop");
}
