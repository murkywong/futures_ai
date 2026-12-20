use eframe::egui;
use std::collections::HashMap;
use std::net::TcpStream;
use std::sync::mpsc;
use std::thread;
use std::time::{Duration, Instant};

// ============================================================================
// 中文字体加载（解决乱码）
// ============================================================================

fn setup_cjk_fonts(ctx: &egui::Context) {
    let mut fonts = egui::FontDefinitions::default();

    // 常见系统中文字体路径，按优先级尝试
    let candidates: &[&str] = &[
        // Windows
        "C:/Windows/Fonts/msyh.ttc",
        "C:/Windows/Fonts/msyh.ttf",
        "C:/Windows/Fonts/simhei.ttf",
        "C:/Windows/Fonts/simsun.ttc",
        // macOS
        "/System/Library/Fonts/PingFang.ttc",
        "/System/Library/Fonts/STHeiti Medium.ttc",
        "/System/Library/Fonts/Hiragino Sans GB.ttc",
        "/Library/Fonts/Arial Unicode.ttf",
        // Linux
        "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
        "/usr/share/fonts/opentype/noto/NotoSansCJK-Medium.ttc",
        "/usr/share/fonts/truetype/wqy/wqy-microhei.ttc",
        "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc",
        "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc",
        // 项目自带字体（可选）
        "./assets/NotoSansSC-Regular.otf",
        "./assets/SourceHanSansSC-Regular.otf",
    ];

    let mut loaded = false;
    for path in candidates {
        if let Ok(bytes) = std::fs::read(path) {
            println!("[font] loaded {}", path);
            fonts.font_data.insert(
                "cjk".to_owned(),
                egui::FontData::from_owned(bytes).into(),
            );
            // 插到最前，优先用于中文字符
            fonts
                .families
                .entry(egui::FontFamily::Proportional)
                .or_default()
                .insert(0, "cjk".to_owned());
            fonts
                .families
                .entry(egui::FontFamily::Monospace)
                .or_default()
                .push("cjk".to_owned());
            loaded = true;
            break;
        }
    }

    if !loaded {
        eprintln!(
            "[font] 未找到任何中文字体，界面将显示乱码。\n\
             请将任意中文 ttf/ttc/otf 文件放到 ./assets/ 下，\n\
             或安装 Noto Sans CJK / 微软雅黑 / 苹方。"
        );
    }

    ctx.set_fonts(fonts);
}

// ============================================================================
// 数据类型（与之前一致，略作精简）
// ============================================================================

#[derive(Clone, Debug, Default)]
pub struct CtpSettings {
    pub password: String,
    pub trade_server: String,
    pub quote_server: String,
    pub broker_id: String,
}

#[derive(Clone, Debug)]
pub struct CtpAgentInfo {
    pub name: String,
    pub trade_fronts: Vec<(String, u16)>,
    pub quote_port: u16,
    pub broker_id: String,
}

pub fn ctp_agents() -> Vec<CtpAgentInfo> {
    vec![
        CtpAgentInfo {
            name: "SimNow".into(),
            trade_fronts: vec![
                ("180.168.146.187".into(), 10130),
                ("180.168.146.187".into(), 10131),
                ("180.168.146.187".into(), 10121),
            ],
            quote_port: 10211,
            broker_id: "9999".into(),
        },
        CtpAgentInfo {
            name: "中信期货".into(),
            trade_fronts: vec![
                ("ctp1.citicsf.com".into(), 41205),
                ("ctp2.citicsf.com".into(), 41205),
            ],
            quote_port: 41213,
            broker_id: "6666".into(),
        },
        CtpAgentInfo {
            name: "国泰君安".into(),
            trade_fronts: vec![
                ("118.145.4.201".into(), 41205),
                ("118.145.4.202".into(), 41205),
            ],
            quote_port: 41213,
            broker_id: "2071".into(),
        },
    ]
}

// ============================================================================
// 测速
// ============================================================================

#[derive(Debug, Clone)]
enum SpeedTestMessage {
    Latency { host: String, latency_ms: f64 },
    Progress { current: usize, total: usize },
    Finished,
}

fn measure_latency(host: &str, port: u16, timeout: Duration) -> Option<f64> {
    let addr = format!("{}:{}", host, port).parse().ok()?;
    let start = Instant::now();
    TcpStream::connect_timeout(&addr, timeout)
        .ok()
        .map(|_| start.elapsed().as_secs_f64() * 1000.0)
}

fn spawn_speed_test(servers: Vec<(String, u16)>, tx: mpsc::Sender<SpeedTestMessage>) {
    thread::spawn(move || {
        let total = servers.len();
        for (i, (host, port)) in servers.iter().enumerate() {
            let _ = tx.send(SpeedTestMessage::Progress {
                current: i + 1,
                total,
            });
            if let Some(ms) = measure_latency(host, *port, Duration::from_secs(3)) {
                let _ = tx.send(SpeedTestMessage::Latency {
                    host: host.clone(),
                    latency_ms: ms,
                });
            }
        }
        let _ = tx.send(SpeedTestMessage::Finished);
    });
}

// ============================================================================
// 主应用
// ============================================================================

pub struct CtpApp {
    ctp_login_success: bool,

    dialog_open: bool,
    companies: Vec<CtpAgentInfo>,
    company_idx: usize,
    servers: Vec<(String, u16)>,
    server_idx: usize,
    server_latencies: HashMap<String, f64>,
    password: String,
    status_text: String,

    login_in_progress: bool,
    speed_test_in_progress: bool,
    login_start_time: Option<Instant>,
    login_timeout: Duration,

    speed_rx: Option<mpsc::Receiver<SpeedTestMessage>>,
    status_rx: mpsc::Receiver<String>,
    status_tx: mpsc::Sender<String>,

    settings: CtpSettings,
}

impl CtpApp {
    pub fn new(cc: &eframe::CreationContext<'_>) -> Self {
        // ① 先装字体，再画任何东西
        setup_cjk_fonts(&cc.egui_ctx);

        let companies = ctp_agents();
        let (status_tx, status_rx) = mpsc::channel();

        let mut app = Self {
            ctp_login_success: false,
            dialog_open: true,
            companies,
            company_idx: 1,
            servers: Vec::new(),
            server_idx: 0,
            server_latencies: HashMap::new(),
            password: String::new(),
            status_text: "请输入密码登录...".into(),
            login_in_progress: false,
            speed_test_in_progress: false,
            login_start_time: None,
            login_timeout: Duration::from_secs(10),
            speed_rx: None,
            status_rx,
            status_tx,
            settings: CtpSettings::default(),
        };

        app.update_server_list();

        cc.egui_ctx
            .memory_mut(|m| m.request_focus(egui::Id::new("password_edit")));

        app
    }

    fn update_server_list(&mut self) {
        let agent = self.companies[self.company_idx].clone();
        self.servers = agent.trade_fronts;
        self.server_idx = 0;
        self.settings.broker_id = agent.broker_id;
    }

    fn current_server(&self) -> Option<(String, u16)> {
        self.servers.get(self.server_idx).cloned()
    }

    fn current_server_display(&self) -> String {
        match self.servers.get(self.server_idx) {
            Some((host, _)) => match self.server_latencies.get(host) {
                Some(&ms) => format!("{} - {:.1}ms", host, ms),
                None => host.clone(),
            },
            None => "(无服务器)".into(),
        }
    }

    fn start_speed_test(&mut self) {
        if self.speed_test_in_progress {
            return;
        }
        self.speed_test_in_progress = true;
        self.status_text = "正在测试服务器延迟，请稍候...".into();
        self.server_latencies.clear();

        let (tx, rx) = mpsc::channel();
        self.speed_rx = Some(rx);
        spawn_speed_test(self.servers.clone(), tx);
    }

    fn process_speed_messages(&mut self) {
        let mut finished = false;
        let mut progress_update = None;

        if let Some(rx) = &self.speed_rx {
            while let Ok(msg) = rx.try_recv() {
                match msg {
                    SpeedTestMessage::Latency { host, latency_ms } => {
                        self.server_latencies.insert(host, latency_ms);
                    }
                    SpeedTestMessage::Progress { current, total } => {
                        progress_update = Some((current, total));
                    }
                    SpeedTestMessage::Finished => finished = true,
                }
            }
        }

        if let Some((c, t)) = progress_update {
            self.status_text = format!("正在测试服务器延迟... ({}/{})", c, t);
        }

        if finished {
            self.speed_test_in_progress = false;
            self.speed_rx = None;
            self.select_fastest_server();
        }
    }

    fn select_fastest_server(&mut self) {
        let mut min_latency = f64::INFINITY;
        let mut fastest = 0usize;
        for (i, (host, _)) in self.servers.iter().enumerate() {
            if let Some(&ms) = self.server_latencies.get(host) {
                if ms < min_latency {
                    min_latency = ms;
                    fastest = i;
                }
            }
        }
        self.server_idx = fastest;
        if let Some((host, _)) = self.current_server() {
            self.status_text = format!("已自动选择最快服务器: {} ({:.1}ms)", host, min_latency);
        }
    }

    fn try_login(&mut self) {
        if self.login_in_progress {
            return;
        }
        self.login_in_progress = true;
        self.status_text = "正在尝试登录，请稍候...".into();
        self.settings.password = self.password.clone();

        if let Some((host, port)) = self.current_server() {
            self.settings.trade_server = format!("tcp://{}:{}", host, port);
            let quote_port = self.companies[self.company_idx].quote_port;
            self.settings.quote_server = format!("tcp://{}:{}", host, quote_port);
        }

        self.login_start_time = Some(Instant::now());

        let tx = self.status_tx.clone();
        let password = self.password.clone();
        thread::spawn(move || {
            thread::sleep(Duration::from_millis(600));
            if password.is_empty() {
                let _ = tx.send("不合法的登录".into());
            } else {
                let _ = tx.send("登录成功".into());
                thread::sleep(Duration::from_millis(200));
                let _ = tx.send("合约信息查询成功".into());
            }
        });
    }

    fn process_status_messages(&mut self) {
        while let Ok(msg) = self.status_rx.try_recv() {
            if msg.contains("不合法的登录") {
                self.login_in_progress = false;
                self.login_start_time = None;
                self.ctp_login_success = false;
                self.status_text = "登录失败：不合法的登录".into();
                continue;
            }
            if msg.contains("登录成功") {
                self.ctp_login_success = true;
            }
            self.status_text = msg.clone();
            if self.ctp_login_success && msg.contains("合约信息查询成功") {
                self.dialog_open = false;
                self.login_in_progress = false;
                self.login_start_time = None;
            }
        }
    }

    fn check_timeout(&mut self) {
        if let Some(start) = self.login_start_time {
            if start.elapsed() >= self.login_timeout && !self.ctp_login_success {
                self.login_start_time = None;
                self.login_in_progress = false;
                self.status_text = "连接超时，请重试。".into();
            }
        }
    }

    // ------------------------------------------------------------------
    // 对应 Python closeEvent
    // ------------------------------------------------------------------
    fn on_dialog_close(&mut self) {
        if !self.ctp_login_success {
            // 相当于 self.parent().ctp_trader.close()
            self.settings.password.clear();
            self.login_in_progress = false;
            self.login_start_time = None;
            println!("[dialog] 已关闭，未登录成功 → trader closed");
        } else {
            println!("[dialog] 已关闭（登录成功状态保留）");
        }
        // 相当于 self.parent().ctp_login_dialog = None
        self.dialog_open = false;
    }

    // ------------------------------------------------------------------
    // 绘制对话框
    // ------------------------------------------------------------------
    fn draw_dialog(&mut self, ctx: &egui::Context) {
        if !self.dialog_open {
            return;
        }

        // 关键：用 .open(&mut open) 才会显示右上角 X 关闭按钮
        let mut open = self.dialog_open;

        egui::Window::new("登录CTP")
            .collapsible(false)
            .resizable(false)
            .open(&mut open) // ← 这一行给出右上角关闭按钮
            .anchor(egui::Align2::CENTER_CENTER, [0.0, 0.0])
            .show(ctx, |ui| {
                egui::Grid::new("ctp_login_grid")
                    .num_columns(3)
                    .spacing([10.0, 15.0])
                    .show(ui, |ui| {
                        // ---- 期货公司 ----
                        ui.label("期货公司:");
                        let old_company = self.company_idx;
                        egui::ComboBox::from_id_salt("company_combo")
                            .selected_text(&self.companies[self.company_idx].name)
                            .width(200.0)
                            .show_ui(ui, |ui| {
                                for (i, c) in self.companies.iter().enumerate() {
                                    ui.selectable_value(&mut self.company_idx, i, &c.name);
                                }
                            });
                        if self.company_idx != old_company {
                            self.update_server_list();
                        }
                        ui.end_row();

                        // ---- 服务器 ----
                        ui.label("服务器:");
                        let current_text = self.current_server_display();
                        egui::ComboBox::from_id_salt("server_combo")
                            .selected_text(&current_text)
                            .width(220.0)
                            .show_ui(ui, |ui| {
                                for (i, (host, _)) in self.servers.iter().enumerate() {
                                    let text = match self.server_latencies.get(host) {
                                        Some(&ms) => format!("{} - {:.1}ms", host, ms),
                                        None => host.clone(),
                                    };
                                    ui.selectable_value(&mut self.server_idx, i, text);
                                }
                            });

                        // ---- 测速按钮 ----
                        let speed_label = if self.speed_test_in_progress {
                            "测速中..."
                        } else {
                            "测速"
                        };
                        if ui
                            .add_enabled(
                                !self.speed_test_in_progress,
                                egui::Button::new(speed_label),
                            )
                            .clicked()
                        {
                            self.start_speed_test();
                        }
                        ui.end_row();

                        // ---- 密码 ----
                        ui.label("密  码:");
                        let pwd_id = egui::Id::new("password_edit");
                        let resp = ui.add(
                            egui::TextEdit::singleline(&mut self.password)
                                .id(pwd_id)
                                .password(true)
                                .hint_text("请输入密码")
                                .desired_width(200.0),
                        );
                        let enter_pressed =
                            resp.has_focus() && ui.input(|i| i.key_pressed(egui::Key::Enter));

                        // ---- 登录按钮 ----
                        let login_label = if self.login_in_progress {
                            "登录中..."
                        } else {
                            "登录"
                        };
                        let login_clicked = ui
                            .add_enabled(
                                !self.login_in_progress,
                                egui::Button::new(login_label),
                            )
                            .clicked();

                        if (login_clicked || enter_pressed) && !self.login_in_progress {
                            self.try_login();
                        }
                        ui.end_row();
                    });

                ui.separator();
                ui.label(&self.status_text);

                // 额外再放一个显式的"关闭"按钮（有些用户习惯底部关闭）
                ui.add_space(6.0);
                ui.horizontal(|ui| {
                    if ui.button("取消 / 关闭").clicked() {
                        // 通过 open 变量传递
                        // （回调里不能直接改 open，用标记后处理）
                        ui.ctx()
                            .memory_mut(|m| m.data.insert_temp(egui::Id::new("close_dialog"), true));
                    }
                });
            });

        // 处理点击 X 或点"关闭"按钮
        let close_btn_clicked = ctx
			.memory_mut(|m| m.data.remove_temp::<bool>(egui::Id::new("close_dialog")))
			.unwrap_or(false);

        if (!open || close_btn_clicked) && self.dialog_open {
            self.on_dialog_close();
        } else {
            self.dialog_open = open;
        }
    }
}

// ============================================================================
// eframe::App
// ============================================================================

impl eframe::App for CtpApp {
    fn update(&mut self, ctx: &egui::Context, _frame: &mut eframe::Frame) {
        // ① 后台消息
        self.process_speed_messages();
        self.process_status_messages();
        self.check_timeout();

        // ② 后台运行中，短周期重绘
        if self.speed_test_in_progress || self.login_in_progress {
            ctx.request_repaint_after(Duration::from_millis(100));
        }

        // ③ 对话框
        self.draw_dialog(ctx);

        // ④ 主窗口
        egui::CentralPanel::default().show(ctx, |ui| {
            if self.ctp_login_success {
                ui.heading("✅ 已登录 CTP");
                ui.separator();
                ui.label(format!("交易服务器: {}", self.settings.trade_server));
                ui.label(format!("行情服务器: {}", self.settings.quote_server));
                ui.label(format!("BrokerID  : {}", self.settings.broker_id));
            } else {
                ui.heading("⚠️ 尚未登录 CTP");
                ui.separator();
                ui.label("请在弹出的『登录CTP』对话框中输入密码登录。");
                ui.label(format!("当前状态: {}", self.status_text));
                if !self.dialog_open {
                    if ui.button("重新打开登录对话框").clicked() {
                        self.dialog_open = true;
                        self.status_text = "请输入密码登录...".into();
                    }
                }
            }
        });
    }
}

// ============================================================================
// main
// ============================================================================

fn main() -> eframe::Result<()> {
    let options = eframe::NativeOptions {
        viewport: egui::ViewportBuilder::default()
            .with_inner_size([640.0, 440.0])
            .with_min_inner_size([480.0, 340.0])
            .with_title("CTP Login (egui)"),
        ..Default::default()
    };

    eframe::run_native(
        "CTP Login Demo",
        options,
        Box::new(|cc| Ok(Box::new(CtpApp::new(cc)))),
    )
}