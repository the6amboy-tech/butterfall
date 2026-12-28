//! Start menu preview. Only the UI thread owns controls. Every request uses
//! a fresh, dry-run-only client with the same owner proof and consent store
//! as the CLI. No shell interpolation, system-wide hotkeys or new runtime.
use std::sync::Arc;
use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::mpsc::{self, Receiver, Sender};
use std::time::Instant;

use butterfly_client_core::consent::{Gate, default_path};
use butterfly_client_core::protocol::BrainEvent;
use butterfly_client_core::runner::{self, FAKE_TARGET, RunHooks};
use windows::Win32::Foundation::{HWND, LPARAM, LRESULT, WPARAM};
use windows::Win32::Graphics::Gdi::*;
use windows::Win32::System::LibraryLoader::GetModuleHandleW;
use windows::Win32::UI::HiDpi::{DPI_AWARENESS_CONTEXT_SYSTEM_AWARE, GetDpiForSystem, SetProcessDpiAwarenessContext};
use windows::Win32::UI::Input::KeyboardAndMouse::{EnableWindow, GetFocus, SetFocus};
use windows::Win32::UI::WindowsAndMessaging::*;
use windows::core::{HSTRING, PCWSTR, Result, w};

use crate::{CLIENT_NAME, disclosure, win};

const PLAN: usize = 101;
const STOP: usize = 102;
const EXAMPLE: usize = 103;
const CLEAR: usize = 104;
const ACTION: u32 = WM_APP + 1;
const SAMPLE: &str = "Scroll down one page";

enum Update {
    Model(String),
    Status(String),
    Line(String),
    End(std::result::Result<(), String>),
}

fn task(
    parent: usize,
    request: String,
    app: String,
    tx: &Sender<Update>,
    cancel: Arc<AtomicBool>,
) -> std::result::Result<(), String> {
    let mut args = runner::parse_args(&["--mode".into(), "dry-run".into()])?;
    args.text = Some(request);
    if !app.is_empty() {
        args.private = Some(app);
    }
    win::init()?;
    let target = args.private.as_deref().map(win::find_target).transpose()?;
    let backends = win::backends(target, false)?;
    let monitor = win::monitor::Monitor::start()?;
    let stopped = cancel.clone();
    let ask = Box::new(move |question: &str| {
        if stopped.load(Ordering::Acquire) {
            return None;
        }
        let notice = question
            .strip_suffix("Press Enter to accept, or type n and Enter to stop: ")
            .unwrap_or(question);
        let note = HSTRING::from(format!(
            "{notice}\n\nAllow sharing with these recipients? Butterfly remembers your choice."
        ));
        // SAFETY: the main window remains alive while a worker is running.
        // Only an explicit Yes accepts. Closing the dialog declines.
        let answer = unsafe {
            MessageBoxW(
                Some(HWND(parent as _)),
                &note,
                w!("Butterfly · Screen sharing"),
                MB_YESNO | MB_DEFBUTTON2 | MB_ICONQUESTION,
            )
        };
        Some(if answer == IDYES { "yes" } else { "n" }.to_string())
    });
    let hooks = RunHooks {
        target: target.unwrap_or(FAKE_TARGET),
        user_events: Box::new(move || monitor.drain()),
        consent: Some(Gate::new(default_path(), false, ask).sharing(disclosure(&args))),
        owner_token: None,
    };
    runner::run_observed(
        CLIENT_NAME,
        &args,
        backends,
        hooks,
        |line| {
            if line.starts_with("stopped:") {
                cancel.store(true, Ordering::Release);
            } else if line.starts_with("log:") || line.starts_with("capture:") || line.starts_with(runner::NOT_VERIFIED)
            {
                let _ = tx.send(Update::Line(line));
            }
        },
        |event| {
            if cancel.load(Ordering::Acquire) {
                return false;
            }
            match event {
                Some(BrainEvent::SessionCreated(s)) => {
                    let _ = tx.send(Update::Model(
                        s.provider.clone().unwrap_or_else(|| "Not reported".into()),
                    ));
                }
                Some(BrainEvent::Label(l)) => {
                    let _ = tx.send(Update::Status(l.label.clone()));
                }
                Some(BrainEvent::Commands(batch)) => {
                    for command in &batch.cmds {
                        let _ = tx.send(Update::Line(command.line.clone()));
                    }
                }
                Some(BrainEvent::Say(s)) => {
                    let _ = tx.send(Update::Line(s.text.clone()));
                }
                _ => {}
            }
            true
        },
    )
}

extern "system" fn proc(hwnd: HWND, msg: u32, wp: WPARAM, lp: LPARAM) -> LRESULT {
    // SAFETY: relay button events to the message loop; no borrowed pointers
    // or application state are carried in posted messages.
    unsafe {
        match msg {
            WM_COMMAND if (wp.0 >> 16) as u32 == BN_CLICKED => {
                let _ = PostMessageW(Some(hwnd), ACTION, WPARAM(wp.0 & 0xffff), LPARAM(0));
            }
            WM_CLOSE => {
                let _ = PostMessageW(Some(hwnd), ACTION, WPARAM(0), LPARAM(0));
            }
            WM_DESTROY => PostQuitMessage(0),
            _ => return DefWindowProcW(hwnd, msg, wp, lp),
        }
    }
    LRESULT(0)
}

fn read(control: HWND) -> String {
    // SAFETY: the edit is owned by this thread. GetWindowTextW bounds its write.
    unsafe {
        let mut buf = vec![0; GetWindowTextLengthW(control).max(0) as usize + 1];
        let n = GetWindowTextW(control, &mut buf);
        String::from_utf16_lossy(&buf[..n.max(0) as usize])
    }
}

fn set(control: HWND, text: &str) {
    // SAFETY: copies the text synchronously into one of our controls.
    unsafe {
        let _ = SetWindowTextW(control, &HSTRING::from(text));
    }
}

struct Job {
    updates: Receiver<Update>,
    cancelled: Arc<AtomicBool>,
    start: Instant,
    phase: String,
}

struct Panel {
    window: HWND,
    request: HWND,
    target: HWND,
    plan: HWND,
    stop: HWND,
    example: HWND,
    clear: HWND,
    model: HWND,
    status: HWND,
    result: HWND,
    lines: Vec<String>,
    job: Option<Job>,
}

impl Panel {
    fn busy(&self, on: bool) {
        // SAFETY: all windows were created by this thread.
        unsafe {
            for control in [self.request, self.target, self.plan, self.example, self.clear] {
                let _ = EnableWindow(control, !on);
            }
            let _ = EnableWindow(self.stop, on);
            let _ = SetFocus(Some(if on { self.stop } else { self.request }));
        }
    }

    fn begin(&mut self) {
        if self.job.is_some() {
            return;
        }
        let request = read(self.request).trim().to_owned();
        if request.is_empty() {
            set(self.status, "Enter a request first");
            return;
        }
        // Poll only while a preview is running. Set up the timer before
        // starting the worker so a failure never leaves a task unobserved.
        // SAFETY: this is the UI thread and owns the panel window.
        if unsafe { SetTimer(Some(self.window), 1, 100, None) } == 0 {
            set(self.status, "Could not start preview timer");
            return;
        }
        let app = read(self.target).trim().to_owned();
        let parent = self.window.0 as usize;
        let (tx, updates) = mpsc::channel();
        let cancelled = Arc::new(AtomicBool::new(false));
        let stop = cancelled.clone();
        self.busy(true);
        set(self.status, "Connecting…");
        self.lines.clear();
        set(self.result, "");
        set(self.model, "Connecting to planner…");
        self.job = Some(Job {
            updates,
            cancelled,
            start: Instant::now(),
            phase: "Connecting".into(),
        });
        std::thread::spawn(move || {
            let outcome = task(parent, request, app, &tx, stop);
            let _ = tx.send(Update::End(outcome));
        });
    }

    fn tick(&mut self) {
        let Some(job) = self.job.as_mut() else {
            return;
        };
        let mut dirty = false;
        let mut end = None;
        for _ in 0..128 {
            match job.updates.try_recv() {
                Ok(Update::Model(m)) => {
                    set(self.model, &format!("Model    {m}"));
                    job.phase = "Preparing preview".into();
                }
                Ok(Update::Status(label)) => job.phase = label,
                Ok(Update::Line(line)) => {
                    self.lines.push(line.replace('\n', "\r\n"));
                    dirty = true;
                }
                Ok(Update::End(outcome)) => {
                    end = Some(outcome);
                    break;
                }
                Err(mpsc::TryRecvError::Empty) => break,
                Err(mpsc::TryRecvError::Disconnected) => {
                    end = Some(Err("Preview process ended unexpectedly.".into()));
                    break;
                }
            }
        }
        let stopped = job.cancelled.load(Ordering::Acquire);
        let mut phase = if stopped { "Stopping…" } else { &job.phase };
        if let Some(outcome) = &end {
            phase = if stopped {
                "Stopped"
            } else if let Err(why) = outcome {
                self.lines.push(why.clone());
                dirty = true;
                "Could not finish"
            } else {
                "Preview complete"
            };
        }
        if dirty {
            if self.lines.len() > 200 {
                self.lines.drain(..self.lines.len() - 200);
            }
            set(self.result, &self.lines.join("\r\n"));
            // Keep the latest proposal visible while the user is watching.
            // EM_SETSEL followed by EM_SCROLLCARET on our own read-only edit.
            unsafe {
                let end = GetWindowTextLengthW(self.result).max(0) as usize;
                SendMessageW(self.result, 0x00B1, Some(WPARAM(end)), Some(LPARAM(end as isize)));
                SendMessageW(self.result, 0x00B7, None, None);
            }
        }
        set(
            self.status,
            &format!("{phase}    ·    {:.1} s", job.start.elapsed().as_secs_f32()),
        );
        if end.is_some() {
            if read(self.model) == "Connecting to planner…" {
                set(self.model, "No model reported");
            }
            // SAFETY: the preview is complete and its window is still alive.
            unsafe {
                let _ = KillTimer(Some(self.window), 1);
            }
            self.job = None;
            self.busy(false);
        }
    }
}

pub fn run(check: bool) -> Result<()> {
    // SAFETY: a single-threaded Win32 message loop owns the class, fonts,
    // controls and timer. Worker threads only send values over the channel.
    unsafe {
        let _ = SetProcessDpiAwarenessContext(DPI_AWARENESS_CONTEXT_SYSTEM_AWARE);
        let dpi = GetDpiForSystem() as i32;
        let px = |v: i32| (v * dpi + 48) / 96;
        let instance = GetModuleHandleW(None)?;
        let class = w!("ButterflyPreview");
        let mut wc = WNDCLASSW {
            lpfnWndProc: Some(proc),
            hInstance: instance.into(),
            lpszClassName: class,
            hCursor: LoadCursorW(None, IDC_ARROW)?,
            hbrBackground: HBRUSH((COLOR_WINDOW.0 + 1) as isize as *mut _),
            ..Default::default()
        };
        if let Ok(exe) = std::env::current_exe()
            && let Some(root) = exe.parent().and_then(|d| d.parent())
            && let Ok(icon) = LoadImageW(
                None,
                &HSTRING::from(root.join("Butterfly.ico").as_os_str()),
                IMAGE_ICON,
                px(32),
                px(32),
                LR_LOADFROMFILE,
            )
        {
            wc.hIcon = HICON(icon.0);
        }
        if RegisterClassW(&wc) == 0 {
            return Err(windows::core::Error::from_thread());
        }
        let style = WS_CAPTION | WS_SYSMENU | WS_MINIMIZEBOX | WS_CLIPCHILDREN;
        let mut rect = windows::Win32::Foundation::RECT {
            right: px(548),
            bottom: px(504),
            ..Default::default()
        };
        AdjustWindowRect(&mut rect, style, false)?;
        let window = CreateWindowExW(
            WINDOW_EX_STYLE(0),
            class,
            w!("Butterfly  ·  Dry-run"),
            style,
            CW_USEDEFAULT,
            CW_USEDEFAULT,
            rect.right - rect.left,
            rect.bottom - rect.top,
            None,
            None,
            Some(instance.into()),
            None,
        )?;
        let font = |height: i32, weight: i32| {
            CreateFontW(
                -px(height),
                0,
                0,
                0,
                weight,
                0,
                0,
                0,
                DEFAULT_CHARSET,
                OUT_DEFAULT_PRECIS,
                CLIP_DEFAULT_PRECIS,
                CLEARTYPE_QUALITY,
                0,
                w!("Segoe UI"),
            )
        };
        let body = font(15, 400);
        let label = font(14, 600);
        let title = font(24, 650);
        let child = |class: PCWSTR,
                     caption: PCWSTR,
                     id: usize,
                     style: u32,
                     [x, y, w, h]: [i32; 4],
                     face: HFONT|
         -> Result<HWND> {
            let c = CreateWindowExW(
                WINDOW_EX_STYLE(0),
                class,
                caption,
                WS_CHILD | WS_VISIBLE | WINDOW_STYLE(style),
                px(x),
                px(y),
                px(w),
                px(h),
                Some(window),
                Some(HMENU(id as _)),
                None,
                None,
            )?;
            SendMessageW(c, WM_SETFONT, Some(WPARAM(face.0 as usize)), Some(LPARAM(1)));
            Ok(c)
        };
        let text = |s, r, f| child(w!("STATIC"), s, 0, 0, r, f);
        let button = |s, id, r| {
            child(
                w!("BUTTON"),
                s,
                id,
                WS_TABSTOP.0 | if id == PLAN { BS_DEFPUSHBUTTON as u32 } else { 0 },
                r,
                label,
            )
        };
        let field = |id, r| {
            child(
                w!("EDIT"),
                w!(""),
                id,
                WS_BORDER.0 | WS_TABSTOP.0 | ES_AUTOHSCROLL as u32,
                r,
                body,
            )
        };
        text(w!("Butterfly"), [24, 16, 150, 35], title)?;
        text(w!("DRY-RUN    /    No clicks or typing"), [268, 24, 258, 23], label)?;
        text(w!("Describe a task"), [24, 64, 300, 21], label)?;
        let request = field(110, [24, 88, 377, 32])?;
        let plan = button(w!("Plan task"), PLAN, [409, 87, 115, 34])?;
        let example = button(w!("Try an example"), EXAMPLE, [24, 130, 140, 28])?;
        let clear = button(w!("Clear"), CLEAR, [172, 130, 72, 28])?;
        text(w!("Share one app only (optional)"), [24, 180, 260, 22], label)?;
        let target = field(111, [284, 175, 240, 29])?;
        text(
            w!(
                "Enter an app name such as notepad. Leave blank to share display 1.\nThe planner receives the request, shared screen and app text."
            ),
            [24, 212, 500, 51],
            body,
        )?;
        text(w!("Proposed steps"), [24, 272, 155, 22], label)?;
        let status = text(w!("Ready"), [186, 272, 338, 22], label)?;
        let result = child(
            w!("EDIT"),
            w!(""),
            112,
            WS_TABSTOP.0 | WS_BORDER.0 | WS_VSCROLL.0 | (ES_MULTILINE | ES_READONLY | ES_AUTOVSCROLL) as u32,
            [24, 299, 500, 135],
            body,
        )?;
        let model = text(
            w!("Press Esc twice to stop a running preview."),
            [24, 454, 401, 40],
            body,
        )?;
        let stop = button(w!("Stop"), STOP, [432, 450, 92, 32])?;
        let mut panel = Panel {
            window,
            request,
            target,
            plan,
            stop,
            example,
            clear,
            model,
            status,
            result,
            lines: vec![],
            job: None,
        };
        panel.busy(false);
        if check {
            set(request, SAMPLE);
            if read(request) != SAMPLE {
                return Err(windows::core::Error::from_thread());
            }
            let (tx, updates) = mpsc::channel();
            panel.job = Some(Job {
                updates,
                cancelled: Arc::new(AtomicBool::new(false)),
                start: Instant::now(),
                phase: "Testing".into(),
            });
            let _ = tx.send(Update::Line("scroll".into()));
            let _ = tx.send(Update::End(Ok(())));
            panel.tick();
            assert_eq!(read(result), "scroll");
            assert!(read(status).starts_with("Preview complete"));
        } else {
            let _ = ShowWindow(window, SW_SHOW);
            let _ = SetFocus(Some(request));
            let mut msg = MSG::default();
            let mut closing = false;
            while GetMessageW(&mut msg, None, 0, 0).0 > 0 {
                if msg.message == WM_TIMER && msg.hwnd == window && msg.wParam.0 == 1 {
                    panel.tick();
                    if closing && panel.job.is_none() {
                        break;
                    }
                    continue;
                }
                let action = if msg.message == ACTION {
                    msg.wParam.0
                } else if msg.message == WM_KEYDOWN && msg.wParam.0 == 13 && [request, target].contains(&GetFocus()) {
                    PLAN
                } else {
                    if msg.message == WM_KEYDOWN && msg.wParam.0 == 27 {
                        continue;
                    }
                    if !IsDialogMessageW(window, &msg).as_bool() {
                        let _ = TranslateMessage(&msg);
                        DispatchMessageW(&msg);
                    }
                    continue;
                };
                if action == STOP || action == 0 {
                    closing |= action == 0;
                    if let Some(job) = &panel.job {
                        job.cancelled.store(true, Ordering::Release);
                    } else if closing {
                        break;
                    }
                } else if panel.job.is_none() {
                    match action {
                        PLAN => panel.begin(),
                        EXAMPLE => {
                            if read(request).trim().is_empty() {
                                set(request, SAMPLE);
                            } else {
                                set(status, "Clear the request to try an example");
                            }
                            let _ = SetFocus(Some(request));
                        }
                        CLEAR => {
                            set(request, "");
                            set(result, "");
                            set(status, "Ready");
                            set(model, "Press Esc twice to stop a running preview.");
                            let _ = SetFocus(Some(request));
                        }
                        _ => {}
                    }
                }
            }
        }
        DestroyWindow(window)?;
        for f in [body, label, title] {
            let _ = DeleteObject(f.into());
        }
        Ok(())
    }
}
