"""雨课堂助手 iOS 版 —— Toga (Python) 界面（Toga 0.6 样式 API：无 padding，只有 margin/gap）。

Android 版用 Jetpack Compose 写了 2200 多行界面；iOS 版把同一套能力用 Toga 重新实现：
首页状态/启停、账号与通知/模型开关、JSON 配置编辑、日志、文件浏览与编辑、扫码二维码预览。
核心业务逻辑（yuketang.py 等）沿用上游源码。
"""

import asyncio
import json
import os
import time

import toga
from toga.style import Pack
from toga.style.pack import COLUMN, ROW

import runner

BG = "#F5F7FB"
INK = "#16202A"
MUTED = "#64748B"
PRIMARY = "#0F766E"
DANGER = "#DC2626"
CARD = "#FFFFFF"

STATE_LABELS = {"running": "运行中", "starting": "启动中", "stopping": "停止中", "error": "异常"}
STATE_COLORS = {"running": PRIMARY, "starting": "#4F46E5", "stopping": "#4F46E5", "error": DANGER}

TEXT_EXTENSIONS = {"json", "txt", "log", "md", "py", "csv"}
IMAGE_EXTENSIONS = {"jpg", "jpeg", "png"}
SERVICE_TYPE_LABELS = {"wechat": "企业微信", "dingtalk": "钉钉", "feishu": "飞书"}


def read_text(path, fallback=""):
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            return f.read()
    except Exception:
        return fallback


def read_json(path):
    try:
        return json.loads(read_text(path, "{}"))
    except Exception:
        return {}


def file_time(path):
    try:
        if not os.path.exists(path):
            return "-"
        return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(os.path.getmtime(path)))
    except Exception:
        return "-"


def readable_size(size):
    if size < 1024:
        return "%d B" % size
    if size < 1024 * 1024:
        return "%.1f KB" % (size / 1024.0)
    return "%.1f MB" % (size / (1024.0 * 1024.0))


class Yuketanghelper(toga.App):
    # ------------------------------------------------------------------ setup
    def startup(self):
        data_dir = os.fspath(self.paths.data)
        os.makedirs(data_dir, exist_ok=True)
        self.home_dir = runner.prepare_home(data_dir)
        self.data_dir = os.path.join(self.home_dir, "data")
        self.config_path = os.path.join(self.home_dir, "config.json")
        self.status_path = os.path.join(self.home_dir, "status.json")
        self.log_path = os.path.join(self.home_dir, "runner.log")
        self.file_dir = self.data_dir
        self.current_tab = "home"
        self.current_dir = self.file_dir
        self.config_sub = "users"
        self.json_editor = None
        self.file_editor = None
        self.file_editor_path = None
        self._log_sig = None
        self._qr_sig = None

        self.main_window = toga.MainWindow(title=self.formal_name)

        root = toga.Box(direction=COLUMN, flex=1, background_color=BG)

        header = toga.Box(direction=COLUMN, margin=(14, 16, 10, 16), background_color="#FFFFFF")
        header.add(toga.Label("雨课堂助手", font_size=24, font_weight="bold", color=INK))
        header.add(toga.Label("扫码登录 · 后台任务 · 配置管理", font_size=12, color=MUTED, margin_top=2))
        root.add(header)

        self.content = toga.Box(direction=COLUMN, flex=1, margin=(10, 12, 6, 12))
        root.add(self.content)

        self.nav = toga.Box(direction=ROW, margin=(6, 6, 8, 6), background_color="#FFFFFF", gap=6)
        self.nav_buttons = {}
        for key, label in (("home", "首页"), ("config", "配置"), ("logs", "日志"), ("files", "文件")):
            btn = toga.Button(label, on_press=self._make_nav_handler(key), flex=1)
            self.nav_buttons[key] = btn
            self.nav.add(btn)
        root.add(self.nav)

        self.pages = {
            "home": self._build_home(),
            "config": self._build_config(),
            "logs": self._build_logs(),
            "files": self._build_files(),
        }
        self.main_window.content = root
        self.main_window.show()
        self._show_tab("home")
        try:
            self.loop.create_task(self._tick())
        except Exception:
            pass

    def _make_nav_handler(self, key):
        def handler(widget):
            self._show_tab(key)
        return handler

    def _show_tab(self, key):
        self.current_tab = key
        self._clear(self.content)
        self.content.add(self.pages[key])
        for k, btn in self.nav_buttons.items():
            btn.style.font_weight = "bold" if k == key else "normal"
        if key == "home":
            self._refresh_home()
        elif key == "config":
            self._reload_config()
        elif key == "logs":
            self._refresh_logs(force=True)
        elif key == "files":
            self._refresh_files()

    # ------------------------------------------------------------------ helpers
    def _card(self, children=None, margin=(0, 0, 8, 0), gap=4, bg=CARD, inner_margin=12, **pack_kwargs):
        outer = toga.Box(direction=COLUMN, background_color=bg, margin=margin, **pack_kwargs)
        inner = toga.Box(direction=COLUMN, margin=inner_margin, gap=gap)
        for child in children or []:
            inner.add(child)
        outer.add(inner)
        return outer

    def _row(self, children=None, gap=6, **pack_kwargs):
        kwargs = dict(direction=ROW, align_items="center", gap=gap)
        kwargs.update(pack_kwargs)
        row = toga.Box(**kwargs)
        for child in children or []:
            row.add(child)
        return row

    def _label(self, text, size=13, color=INK, bold=False, **pack_kwargs):
        kwargs = dict(font_size=size, color=color)
        if bold:
            kwargs["font_weight"] = "bold"
        kwargs.update(pack_kwargs)
        return toga.Label(text, **kwargs)

    def _clear(self, box):
        for child in list(box.children):
            box.remove(child)

    @staticmethod
    def _toast(label, text):
        if label is not None:
            label.text = text

    def _metric(self, title, value, key, margin=(0, 4, 0, 4)):
        value_lbl = self._label(value, size=18, bold=True, margin_top=1)
        setattr(self, "lbl_metric_" + key, value_lbl)
        box = toga.Box(direction=COLUMN, flex=1, background_color=BG, margin=margin, gap=1)
        box.add(self._label(title, size=11, color=MUTED))
        box.add(value_lbl)
        return box

    # -------------------------------------------------------------------- home
    def _build_home(self):
        page = toga.Box(direction=COLUMN, flex=1)
        scroll = toga.ScrollContainer(horizontal=False, vertical=True, flex=1)
        inner = toga.Box(direction=COLUMN)

        self.lbl_state = self._label("已停止", size=26, color=MUTED, bold=True)
        self.lbl_home_msg = self._label("", size=12, color=PRIMARY)
        inner.add(self._card([
            self._label("服务状态", size=12, color=MUTED),
            self.lbl_state,
            self._row([
                self._metric("启用账号", "0", "enabled"),
                self._metric("配置更新时间", "-", "cfgtime"),
            ], gap=8, margin_top=6),
            self._row([
                self._metric("最近心跳", "-", "tick"),
                self._metric("待扫码", "0", "qrcount"),
            ], gap=8),
            self.lbl_home_msg,
        ]))

        self.lbl_pending = self._label("-", size=13, color="#334155")
        self.lbl_qr_time = self._label("更新时间：-", size=11, color=MUTED)
        self.img_qr = toga.ImageView(image=None, width=220, height=220, margin_top=6)
        self.qr_hint = self._label("暂未生成二维码", size=12, color=MUTED, margin_top=4)
        inner.add(self._card([
            self._label("待扫码提醒", size=14, bold=True),
            self.lbl_pending,
            self.lbl_qr_time,
            self.img_qr,
            self.qr_hint,
        ]))

        self.lbl_started = self._label("-", size=13)
        self.lbl_message = self._label("-", size=13)
        inner.add(self._card([
            self._label("运行信息", size=14, bold=True),
            self._row([self._label("启动时间", size=12, color=MUTED, flex=1), self.lbl_started]),
            self._row([self._label("最近消息", size=12, color=MUTED, flex=1), self.lbl_message]),
        ]))

        self.btn_start = toga.Button("启动服务", on_press=self._on_start, flex=1)
        self.btn_stop = toga.Button("停止服务", on_press=self._on_stop, flex=1)
        inner.add(self._row([self.btn_start, self.btn_stop], gap=8, margin=(0, 0, 8, 0)))
        inner.add(toga.Button("进入配置管理", on_press=lambda w: self._show_tab("config"), margin=(0, 0, 10, 0)))

        scroll.content = inner
        page.add(scroll)
        return page

    def _on_start(self, widget):
        try:
            cfg = read_json(self.config_path)
            users = cfg.get("yuketang", {}).get("users", [])
            enabled = [u for u in users if u.get("enabled", False)]
            if not enabled:
                self._toast(self.lbl_home_msg, "没有启用账号，请先在配置里启用至少一个账号")
                return
            runner.prepare_home(os.fspath(self.paths.data))
            runner.start()
            self._toast(self.lbl_home_msg, "已请求启动服务")
        except Exception as exc:  # pragma: no cover - defensive
            self._toast(self.lbl_home_msg, "启动失败：%s" % exc)
        self._refresh_home()

    def _on_stop(self, widget):
        try:
            runner.stop()
            self._toast(self.lbl_home_msg, "已请求停止服务")
        except Exception as exc:  # pragma: no cover
            self._toast(self.lbl_home_msg, "停止失败：%s" % exc)
        self._refresh_home()

    def _pending_qr_files(self):
        qr_dir = os.path.join(self.data_dir, "qr")
        try:
            paths = [os.path.join(qr_dir, n) for n in os.listdir(qr_dir) if n.startswith("qrcode_") and n.endswith(".jpg")]
        except Exception:
            paths = []
        paths.sort(key=lambda p: os.path.getmtime(p), reverse=True)
        return paths

    def _refresh_home(self):
        try:
            status = read_json(self.status_path)
            state = status.get("state", "stopped") or "stopped"
            self.lbl_state.text = STATE_LABELS.get(state, "已停止")
            self.lbl_state.style.color = STATE_COLORS.get(state, MUTED)

            cfg = read_json(self.config_path)
            users = cfg.get("yuketang", {}).get("users", [])
            configured = sum(1 for u in users if isinstance(u, dict) and u.get("enabled", False))
            enabled = status.get("enabled_users", configured) if state == "running" else configured
            self.lbl_metric_enabled.text = str(enabled)
            self.lbl_metric_cfgtime.text = file_time(self.config_path)[-8:]
            self.lbl_metric_tick.text = str(status.get("last_tick", "-"))[-8:]
            self.lbl_started.text = str(status.get("started_at", "-"))
            self.lbl_message.text = str(status.get("message", "-"))

            qr_files = self._pending_qr_files()
            self.lbl_metric_qrcount.text = str(len(qr_files))
            if qr_files:
                self.lbl_pending.text = "、".join(os.path.basename(p)[len("qrcode_"):-len(".jpg")] for p in qr_files)
                latest = qr_files[0]
                sig = (latest, os.path.getmtime(latest))
                self.lbl_qr_time.text = "更新时间：" + file_time(latest)
                if sig != self._qr_sig:
                    try:
                        self.img_qr.image = toga.Image(src=latest)
                    except Exception:
                        pass
                    self._qr_sig = sig
                self.qr_hint.text = "请用微信 / 雨课堂扫码登录"
            else:
                self.lbl_pending.text = "暂无待扫码账号"
                self.lbl_qr_time.text = "更新时间：-"
                self.qr_hint.text = "暂未生成二维码"
                self._qr_sig = None

            starting = state == "starting"
            running = state == "running"
            stopping = state == "stopping"
            self.btn_start.enabled = not running and not starting and not stopping
            self.btn_stop.enabled = running or starting
        except Exception:
            pass

    # ------------------------------------------------------------------ config
    def _build_config(self):
        page = toga.Box(direction=COLUMN, flex=1)
        self.config_subtabs = {}
        tab_row = toga.Box(direction=ROW, margin=(0, 0, 6, 0), gap=4)
        for key, label in (("users", "账号"), ("services", "通知"), ("models", "模型"), ("json", "JSON")):
            btn = toga.Button(label, on_press=self._make_subtab_handler(key), flex=1)
            self.config_subtabs[key] = btn
            tab_row.add(btn)
        page.add(tab_row)

        self.lbl_config_msg = self._label("", size=12, color=PRIMARY, margin_bottom=4)
        page.add(self.lbl_config_msg)

        self.config_body = toga.Box(direction=COLUMN, flex=1)
        page.add(self.config_body)
        return page

    def _make_subtab_handler(self, key):
        def handler(widget):
            self.config_sub = key
            self.lbl_config_msg.text = ""
            self._reload_config()
        return handler

    def _save_config(self, cfg):
        text = json.dumps(cfg, ensure_ascii=False, indent=2)
        with open(self.config_path, "w", encoding="utf-8") as f:
            f.write(text + "\n")
        self.lbl_config_msg.text = "已保存。若服务正在运行，请重启服务以应用更改。"

    def _reload_config(self):
        for k, btn in self.config_subtabs.items():
            btn.style.font_weight = "bold" if k == self.config_sub else "normal"
        self._clear(self.config_body)
        self.json_editor = None
        raw = read_text(self.config_path, "")
        try:
            cfg = json.loads(raw)
        except Exception:
            cfg = None

        if self.config_sub == "json":
            self.json_editor = toga.MultilineTextInput(value=raw, flex=1, font_size=12)
            self.config_body.add(self.json_editor)
            self.config_body.add(self._row([
                toga.Button("重载", on_press=lambda w: self._reload_config(), flex=1),
                toga.Button("保存 JSON", on_press=self._on_save_json, flex=1),
            ], gap=8, margin_top=6))
            return

        if cfg is None:
            self.config_body.add(self._label("配置文件读取或解析失败，请在 JSON 页修正或重载配置。", color=MUTED))
            return

        scroll = toga.ScrollContainer(horizontal=False, vertical=True, flex=1)
        inner = toga.Box(direction=COLUMN)
        if self.config_sub == "users":
            self._fill_users(inner, cfg)
        elif self.config_sub == "services":
            self._fill_services(inner, cfg)
        elif self.config_sub == "models":
            self._fill_models(inner, cfg)
        scroll.content = inner
        self.config_body.add(scroll)

    def _switch_row(self, title, subtitle, is_on, on_toggle, extra_button=None):
        left = toga.Box(direction=COLUMN, flex=1)
        left.add(self._label(title, size=15, bold=True))
        if subtitle:
            left.add(self._label(subtitle, size=11, color=MUTED, margin_top=2))
        row = self._row([left], gap=6)
        if extra_button is not None:
            row.add(extra_button)
        row.add(toga.Switch("", value=bool(is_on), on_change=on_toggle))
        return self._card([row], margin=(0, 0, 6, 0), inner_margin=10)

    def _fill_users(self, box, cfg):
        users = cfg.setdefault("yuketang", {}).setdefault("users", [])

        def toggle(index):
            def handler(widget):
                try:
                    cfg["yuketang"]["users"][index]["enabled"] = bool(widget.value)
                    self._save_config(cfg)
                except Exception as exc:
                    self.lbl_config_msg.text = "保存失败：%s" % exc
            return handler

        def delete(index):
            def handler(widget):
                try:
                    del cfg["yuketang"]["users"][index]
                    self._save_config(cfg)
                    self._reload_config()
                    self.lbl_config_msg.text = "已删除账号。若服务正在运行，请重启服务以应用更改。"
                except Exception as exc:
                    self.lbl_config_msg.text = "删除失败：%s" % exc
            return handler

        for i, user in enumerate(users):
            if not isinstance(user, dict):
                continue
            name = str(user.get("name", "未命名"))
            domain = str(user.get("domain", ""))
            lesson = user.get("lesson", {}) if isinstance(user.get("lesson"), dict) else {}
            flags = []
            for flag_key, label in (("autoLocationCheckin", "自动签到"), ("autoReadAnnouncements", "自动公告"),
                                    ("autoOnlineLearning", "自动在线"), ("autoSubmitAnswers", "自动答题")):
                if lesson.get(flag_key):
                    flags.append(label)
            sub = domain + ("  ·  " + " / ".join(flags) if flags else "")
            btn = toga.Button("删除", on_press=delete(i), margin_right=2)
            box.add(self._switch_row(name, sub, user.get("enabled", False), toggle(i), extra_button=btn))

        def add_user(widget):
            template = None
            try:
                default_cfg = json.loads(read_text(os.path.join(runner.BUNDLE_DIR, "config.json"), "{}"))
                template = default_cfg.get("yuketang", {}).get("users", [None])[0]
            except Exception:
                template = None
            if not isinstance(template, dict):
                template = {"name": "新账号", "enabled": False, "domain": "www.yuketang.cn", "lesson": {}, "exam": {}, "other": {}, "services": []}
            new_user = json.loads(json.dumps(template))
            existing = {str(u.get("name", "")) for u in users if isinstance(u, dict)}
            n = len(users) + 1
            while "新账号%d" % n in existing:
                n += 1
            new_user["name"] = "新账号%d" % n
            new_user["enabled"] = False
            users.append(new_user)
            try:
                self._save_config(cfg)
            except Exception as exc:
                self.lbl_config_msg.text = "保存失败：%s" % exc
            self._reload_config()

        box.add(toga.Button("新增账号", on_press=add_user, margin=(2, 0, 0, 0)))
        box.add(self._label("账号的详细参数（班级、考试、课程等）请到 JSON 页编辑。", size=11, color=MUTED, margin_top=6))

    def _fill_services(self, box, cfg):
        services = cfg.setdefault("send", {}).setdefault("services", [])
        if not services:
            box.add(self._label("暂无通知服务，可在 JSON 页添加。", color=MUTED))
        for i, svc in enumerate(services):
            if not isinstance(svc, dict):
                continue

            def toggle(index):
                def handler(widget):
                    try:
                        cfg["send"]["services"][index]["enabled"] = bool(widget.value)
                        self._save_config(cfg)
                    except Exception as exc:
                        self.lbl_config_msg.text = "保存失败：%s" % exc
                return handler

            name = str(svc.get("name", "未命名"))
            stype = SERVICE_TYPE_LABELS.get(str(svc.get("type", "")), str(svc.get("type", "")))
            sub = "%s  ·  %s" % (stype, svc.get("touser", "") or svc.get("webhook", "") or "")
            box.add(self._switch_row(name, sub, svc.get("enabled", False), toggle(i)))
        box.add(self._label("通知服务的新增和详细参数请到 JSON 页编辑。", size=11, color=MUTED, margin_top=6))

    def _fill_models(self, box, cfg):
        models = cfg.setdefault("llm", {}).setdefault("models", [])
        if not models:
            box.add(self._label("暂无模型，可在 JSON 页添加。", color=MUTED))
        for i, model in enumerate(models):
            if not isinstance(model, dict):
                continue

            def toggle(index):
                def handler(widget):
                    try:
                        cfg["llm"]["models"][index]["enabled"] = bool(widget.value)
                        self._save_config(cfg)
                    except Exception as exc:
                        self.lbl_config_msg.text = "保存失败：%s" % exc
                return handler

            name = str(model.get("name", "未命名"))
            sub = "%s  ·  %s" % (model.get("type", ""), model.get("model", ""))
            box.add(self._switch_row(name, sub, model.get("enabled", False), toggle(i)))
        box.add(self._label("模型的新增和详细参数请到 JSON 页编辑。", size=11, color=MUTED, margin_top=6))

    def _on_save_json(self, widget):
        if self.json_editor is None:
            return
        try:
            cfg = json.loads(self.json_editor.value)
        except Exception as exc:
            self.lbl_config_msg.text = "JSON 解析失败：%s" % exc
            return
        try:
            self._save_config(cfg)
        except Exception as exc:
            self.lbl_config_msg.text = "保存失败：%s" % exc
            return
        self._reload_config()

    # -------------------------------------------------------------------- logs
    def _build_logs(self):
        page = toga.Box(direction=COLUMN, flex=1)
        page.add(self._label("运行日志", size=18, bold=True))
        self.lbl_log_msg = self._label("自动刷新，可复制后排查问题", size=11, color=MUTED, margin_bottom=6)
        page.add(self.lbl_log_msg)
        self.log_view = toga.MultilineTextInput(readonly=True, flex=1, font_size=11)
        page.add(self.log_view)
        page.add(self._row([
            toga.Button("刷新", on_press=lambda w: self._refresh_logs(force=True), flex=1),
            toga.Button("清空", on_press=self._on_clear_log, flex=1),
        ], gap=8, margin_top=6))
        return page

    def _refresh_logs(self, force=False):
        try:
            sig = os.path.getmtime(self.log_path) if os.path.exists(self.log_path) else 0
        except Exception:
            sig = 0
        if not force and sig == self._log_sig:
            return
        self._log_sig = sig
        text = read_text(self.log_path, "暂无日志")
        if len(text) > 20000:
            text = text[-20000:]
        self.log_view.value = text

    def _on_clear_log(self, widget):
        try:
            with open(self.log_path, "w", encoding="utf-8") as f:
                f.write("")
            self._log_sig = None
            self._refresh_logs(force=True)
            self.lbl_log_msg.text = "日志已清空"
        except Exception as exc:
            self.lbl_log_msg.text = "清空失败：%s" % exc

    # ------------------------------------------------------------------- files
    def _build_files(self):
        page = toga.Box(direction=COLUMN, flex=1)
        page.add(self._label("文件", size=18, bold=True))
        self.lbl_file_path = self._label(".", size=12, color=MUTED, margin_top=2)
        page.add(self.lbl_file_path)
        page.add(self._row([
            toga.Button("上一级", on_press=self._on_file_up, flex=1),
            toga.Button("根目录", on_press=self._on_file_root, flex=1),
            toga.Button("刷新", on_press=lambda w: self._refresh_files(), flex=1),
        ], gap=6, margin_top=6, margin_bottom=6))
        self.lbl_file_msg = self._label("", size=12, color=PRIMARY)
        page.add(self.lbl_file_msg)
        self.file_body = toga.Box(direction=COLUMN, flex=1)
        page.add(self.file_body)
        return page

    def _on_file_up(self, widget):
        if os.path.abspath(self.current_dir) != os.path.abspath(self.file_dir):
            parent = os.path.dirname(self.current_dir.rstrip("/")) or self.file_dir
            self.current_dir = parent if os.path.isdir(parent) and parent.startswith(self.file_dir) else self.file_dir
            self._refresh_files()

    def _on_file_root(self, widget):
        self.current_dir = self.file_dir
        self._refresh_files()

    def _refresh_files(self):
        self._clear(self.file_body)
        rel = os.path.relpath(self.current_dir, self.file_dir)
        self.lbl_file_path.text = "." if rel == "." else rel
        try:
            entries = sorted(os.listdir(self.current_dir),
                             key=lambda n: (not os.path.isdir(os.path.join(self.current_dir, n)), n.lower()))
        except Exception as exc:
            self.lbl_file_msg.text = "读取目录失败：%s" % exc
            entries = []
        if not entries:
            self.file_body.add(self._label("暂无文件", color=MUTED))
            return
        scroll = toga.ScrollContainer(horizontal=False, vertical=True, flex=1)
        inner = toga.Box(direction=COLUMN, gap=4)
        for name in entries:
            full = os.path.join(self.current_dir, name)
            is_dir = os.path.isdir(full)
            try:
                size = os.path.getsize(full) if not is_dir else 0
            except Exception:
                size = 0
            label = ("📁 " if is_dir else "📄 ") + name + ("" if is_dir else "   " + readable_size(size))
            inner.add(toga.Button(label, on_press=self._make_file_handler(full, is_dir)))
        scroll.content = inner
        self.file_body.add(scroll)

    def _make_file_handler(self, full, is_dir):
        def handler(widget):
            if is_dir:
                self.current_dir = full
                self.lbl_file_msg.text = ""
                self._refresh_files()
            else:
                self._show_file(full)
        return handler

    def _show_file(self, full):
        self._clear(self.file_body)
        name = os.path.basename(full)
        ext = name.rsplit(".", 1)[-1].lower() if "." in name else ""
        self.file_body.add(self._row([
            toga.Button("返回", on_press=lambda w: self._refresh_files(), flex=1),
            toga.Button("删除", on_press=self._make_delete_handler(full), flex=1),
        ], gap=8, margin_bottom=6))
        self.file_body.add(self._label(name, size=15, bold=True))
        self.file_body.add(self._label("更新于 " + file_time(full), size=11, color=MUTED, margin_bottom=6))
        if ext in IMAGE_EXTENSIONS:
            container = toga.ScrollContainer(horizontal=False, vertical=True, flex=1)
            try:
                container.content = toga.ImageView(image=toga.Image(src=full), width=300, height=400)
            except Exception as exc:
                container.content = self._label("图片加载失败：%s" % exc, color=MUTED)
            self.file_body.add(container)
        elif ext in TEXT_EXTENSIONS:
            self.file_editor = toga.MultilineTextInput(value=read_text(full, ""), flex=1, font_size=12)
            self.file_editor_path = full
            self.file_body.add(self.file_editor)
            self.file_body.add(toga.Button("保存", on_press=self._on_save_file, margin_top=6))
        else:
            self.file_body.add(self._label("该文件类型暂不支持直接预览或编辑。", color=MUTED))

    def _make_delete_handler(self, full):
        def handler(widget):
            try:
                os.remove(full)
                self.lbl_file_msg.text = "已删除 " + os.path.basename(full)
            except Exception as exc:
                self.lbl_file_msg.text = "删除失败：%s" % exc
            self._refresh_files()
        return handler

    def _on_save_file(self, widget):
        try:
            with open(self.file_editor_path, "w", encoding="utf-8") as f:
                f.write(self.file_editor.value)
            self.lbl_file_msg.text = "已保存 " + os.path.basename(self.file_editor_path)
        except Exception as exc:
            self.lbl_file_msg.text = "保存失败：%s" % exc

    # ------------------------------------------------------------------- timer
    async def _tick(self):
        while True:
            await asyncio.sleep(2)
            try:
                if self.current_tab == "home":
                    self._refresh_home()
                elif self.current_tab == "logs":
                    self._refresh_logs()
            except Exception:
                pass


def main():
    return Yuketanghelper()
