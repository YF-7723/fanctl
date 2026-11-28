# QML 桌面界面开发笔记

做 FanCtl 时踩过的坑和可复用的做法。代码片段都来自 `qml/` 和 `src/app/` 里的真实实现，
不是伪代码。

目录

1. [无边框窗口与自定义拖拽](#1-无边框窗口与自定义拖拽)
2. [日夜主题](#2-日夜主题)
3. [中英文切换](#3-中英文切换)
4. [后台运行与菜单栏](#4-后台运行与菜单栏)
5. [C++ 与 QML 的边界](#5-c-与-qml-的边界)
6. [交互控件的坑](#6-交互控件的坑)
7. [Canvas 折线图](#7-canvas-折线图)
8. [排错方法](#8-排错方法)
9. [检查清单](#9-检查清单)

---

## 1. 无边框窗口与自定义拖拽

### 不要用 `Qt.FramelessWindowHint`

在 macOS 上它会连红绿灯一起干掉，窗口就没法关了。正确做法是**保留原生窗口，只把标题栏
内容藏掉**：

```objc
ns.titlebarAppearsTransparent = YES;
ns.titleVisibility = NSWindowTitleHidden;
ns.styleMask |= NSWindowStyleMaskFullSizeContentView;
```

三个一起用，标题栏区域变成透明、内容延伸到顶部，但红绿灯还在、系统记忆窗口位置、
阴影也正常。

QML 侧把顶部留白让出来：

```qml
anchors.topMargin: 44        // 给红绿灯留位置
```

### 固定窗口尺寸

QML 的 `minimumWidth/maximumWidth` 只是建议，绿色按钮仍可能进全屏。原生这边要一起改：

```objc
ns.styleMask &= ~NSWindowStyleMaskResizable;
ns.collectionBehavior &= ~NSWindowCollectionBehaviorFullScreenPrimary;
ns.collectionBehavior &= ~NSWindowCollectionBehaviorFullScreenAuxiliary;
```

### 拖拽失效的两个原因

自己接管拖动时用 `performWindowDragWithEvent:`，但它有两个前提：

```objc
NSEvent *event = [NSApp currentEvent];
const bool isMouseDown = event && event.type == NSEventTypeLeftMouseDown;

// 条件一：事件必须是当前这次按下，不能用缓存/合成的
// 条件二：窗口必须是 key window，App 必须是激活的
if (!ns.isKeyWindow || ![NSApp isActive]) {
    [NSApp activateIgnoringOtherApps:YES];
    [ns makeKeyAndOrderFront:nil];
}
if (isMouseDown) {
    [ns performWindowDragWithEvent:event];
    return true;
}
```

当时的症状是「偶尔拖不动」：窗口在后台被点了一下，第一次拖动只激活不移动；第二次才正常。
加上面那段激活逻辑后就稳定了。

另外要关掉系统自带的背景拖动，否则双击标题栏缩放之类的行为会打架：

```objc
ns.movableByWindowBackground = NO;
```

### 拖拽区域放在内容下层

```qml
MouseArea {
    anchors.top: parent.top; anchors.left: parent.left; anchors.right: parent.right
    height: 128
    preventStealing: true
    onPressed: { focusSink.forceActiveFocus(); Native.startDrag(); }
}
```

它声明在所有内容之前，所以按钮、滑杆在上层，各自处理自己的点击；空白处才落到这里。
`height: 128` 是「加宽拖拽区」的结果——只留标题栏那一条会很难点中。

### 拿 NSWindow

`QWindow::winId()` 在 macOS 上返回的是 `NSView*`，不是窗口：

```objc
NSView *view = (__bridge NSView *)(void *)window->winId();
NSWindow *ns = view ? [view window] : nil;
```

---

## 2. 日夜主题

### 颜色集中在一个 QtObject

```qml
QtObject {
    property bool dark: false
    readonly property color bg:    dark ? "#100E0A" : "#F7F1E8"
    readonly property color card:  dark ? "#231E17" : "#FFFBF4"
    readonly property color accent: dark ? "#FFA366" : "#DE6F2B"
    function alpha(c, a) { return Qt.rgba(c.r, c.g, c.b, a) }
}
```

所有组件通过 `property Theme theme: Theme {}` 接收。

### 坑 1：`theme: theme` 是绑定循环

组件里声明了 `property Theme theme`，使用处又写：

```qml
Card { theme: theme }        // ❌ 右侧的 theme 解析成 Card 自己的属性
```

QML 里同名属性优先解析到当前作用域，于是变成自己绑自己。必须用外层 id：

```qml
Theme { id: rootTheme }
Card { theme: rootTheme }    // ✅
```

### 坑 2：属性遮蔽

`TempSidebar.qml` 里重复声明了 `property Theme theme`，正好遮住 `Card` 里的同名属性，
导致卡片背景一直是默认色。组件里不要和外层传进来的属性重名。

### 坑 3：`"transparent"` 会让颜色经过黑色

```qml
color: hovered ? theme.cardAlt : "transparent"   // ❌ 悬停时先黑一下再变色
```

`"transparent"` 是 `rgba(0,0,0,0)`，插值时 RGBA 四个通道各自插，黑色部分会露出来。
正确写法是取目标色、只把 alpha 归零：

```qml
color: hovered ? theme.cardAlt : theme.alpha(theme.cardAlt, 0)
```

### 坑 4：`theme` 可能是 null

`property Theme theme` 的默认值是 null。子组件在父级赋值之前完成构造时，读
`theme.card` 会报 `Cannot read property 'card' of null`。给默认值即可：

```qml
property Theme theme: Theme {}
```

### 坑 5：Canvas 不会跟着重绘

Canvas 不是声明式绑定的，主题变了要手动重画：

```qml
Connections {
    target: chart.theme
    function onDarkChanged() { canvas.requestPaint(); }
}
```

### 深色还要管原生部分

- `QQuickStyle::setStyle("Basic")`：内置样式（ComboBox 弹层、输入框）可控；
- `QPalette`：给 Qt 内部控件兜底；
- 窗口外观要显式设，否则原生控件、菜单还是亮色：

```objc
ns.appearance = [NSAppearance appearanceNamed: dark ? NSAppearanceNameDarkAqua
                                                   : NSAppearanceNameAqua];
```

### 持久化

`Settings` 的 `property alias` 直接把属性接到存储上，不需要手写读写：

```qml
Theme { id: rootTheme }
Settings {
    category: "appearance"
    property alias darkMode: rootTheme.dark
}
```

---

## 3. 中英文切换

### 为什么没用 `qsTr()` + `.qm`

`qsTr` 需要 `.ts → .qm`、`qt_add_translations`，切语言还要 `retranslate` 或重启。
项目字符串量不大，用属性 + 三元更直接，切换即时生效。

### 做法：一个布尔属性驱动所有绑定

C++ 侧：

```cpp
Q_PROPERTY(bool english READ english WRITE setEnglish NOTIFY languageChanged)
Q_INVOKABLE void setEnglish(bool en);
```

QML 侧：

```qml
text: controller.english ? "Auto" : "自动"
```

关键在于**绑定读到了 `controller.english` 这个属性**，属性变更时所有绑定自动重算。

### 坑 1：普通成员函数 QML 调不到

```cpp
void setEnglish(bool en);            // ❌ QML 里 controller.setEnglish(...) 静默失败
Q_INVOKABLE void setEnglish(bool en); // ✅
```

症状是「点了按钮没反应」，因为 QML 抛 `TypeError: Property 'setEnglish' is not a function`，
而界面不显示错误。属性写（`controller.english = true`）能工作，方法调用不行，这一点很迷惑。

### 坑 2：C++ 函数返回的文案不会自动刷新

```qml
text: controller.label()      // ❌ 函数调用不建立依赖，切语言后不更新
```

绑定只跟踪**属性读取**。要让 C++ 返回文本，就必须在同一个绑定里读一个会变化的属性：

```qml
text: controller.english ? controller.enLabel() : controller.zhLabel()
```

对少量文案直接用字面量三元更省事。

### C++ 侧的文案

用一个 `L(zh, en)` 小工具，在同一处决定语言，配合 `languageChanged` + `refresh()`：

```cpp
QString L(const char *zh, const char *en) const {
    return english_ ? QString::fromUtf8(en) : QString::fromUtf8(zh);
}
```

诊断面板是十几行拼出来的，就把每一行都写成本地化版本；英文用等宽空格对齐，否则标签对不齐。

### 传感器名也在 C++ 生成

`CPU 性能核` / `CPU Performance Core` 这种名字来自 C++ 的元数据表，切语言时要在生成时
就选对：

```cpp
const QString base = english_ ? r.categoryEn : r.category;
```

### 英文更长，宽度要留余量

曲线页的温度来源下拉，中文 `196px` 够，英文 `CPU Performance Core 1 · Tp01` 会截断，
改成 `230px`。做双语时任何固定宽度都要按最长语言算。

---

## 4. 后台运行与菜单栏

### 关窗口不退出

```cpp
QGuiApplication::setQuitOnLastWindowClosed(false);
```

```qml
onClosing: (close) => {
    close.accepted = false;
    root.hide();
}
```

两处都要，缺一个都会被销毁。

### 菜单栏图标用原生 NSStatusItem

`QSystemTrayIcon` 属于 QtWidgets，为了一个图标引入整个模块不划算。原生实现：

```objc
g_statusItem = [[NSStatusBar systemStatusBar] statusItemWithLength:NSVariableStatusItemLength];
g_statusItem.button.title = @"自动";
g_statusItem.menu = menu;
```

菜单项用 tag 区分，点击回调转成 Qt 信号：

```objc
- (void)onItem:(NSMenuItem *)item {
    if (g_trayCallback) g_trayCallback((int)item.tag);
}
```

C 函数指针 → `NativeWindow::handleTray(int)` → `emit trayCommand(id)` → `main.cpp` 分发。
不用把 ObjC 对象暴露给 Qt。

### 坑：`QCoreApplication::quit()` 没有真的退出

打日志才发现事件循环没返回：

```
TEST calling quit
TEST quit returned          ← 函数返回了，但 exec() 没退出
（没有 "exec returned"）
```

改成 `QCoreApplication::exit(0)` 立即生效。退出前记得先把状态还原：

```cpp
case 4:
    controller.quitCleanly();   // 风扇交还系统
    QCoreApplication::exit(0);
    break;
```

### 单实例

两个进程 = 两个菜单栏图标，还会各写各的状态。启动时先探测：

```cpp
QLocalSocket probe;
probe.connectToServer("com.fanctl.app");
if (probe.waitForConnected(200)) {
    probe.write("show\n");
    probe.flush();
    return 0;                      // 已有实例，把它的窗口叫出来就行
}
```

没有实例时监听同名 socket，收到消息就 `show + raise + requestActivate`。
每次 `listen` 前先 `QLocalServer::removeServer()`，清理上次崩溃留下的 socket 文件。

### 没有 Dock 图标

`Info.plist` 里 `LSUIElement = true`。代价是没有 ⌘Q、没有应用菜单，所以「退出」必须放进
菜单栏菜单里。

### 菜单栏文字要跟着状态走

```cpp
QObject::connect(&controller, &FanController::changed, &app, updateTray);
```

自动模式显示「自动」，手动/曲线显示实时转速（`2.7k`），离线显示「离线」。

---

## 5. C++ 与 QML 的边界

### 坑：`QVariantList << QVariantList` 会把嵌套列表拍平

```cpp
QVariantList pts;
for (const auto &p : pairs)
    pts << QVariantList{p.first, p.second};   // ❌ 变成 [x1,y1,x2,y2,...]
```

`QList::operator<<` 有一个「追加另一个 list 的全部元素」的重载，外层容器直接把内层拆开了。
QML 侧拿到的就是扁平数组，图表算出来全是 `NaN`。必须包一层 QVariant：

```cpp
QVariantList pair;
pair << p.first << p.second;
pts.append(QVariant(pair));                   // ✅ [[x1,y1],[x2,y2],...]
```

### QML 里改数组要整体赋值

`pts.push(x)` 不会触发 `onPtsChanged`，依赖它的绑定也不更新。统一用：

```qml
const copy = pts.slice();
copy[i] = [t, r];
pts = copy;
```

### 属性变更必须发信号

```cpp
if (pts != curvePoints_) {
    curvePoints_ = pts;
    emit curvePointsChanged();
}
```

值没变就不发，避免绑定抖动；变了不发，界面永远不更新。

### 数字兜底

后端偶尔给出 `undefined` / `NaN`（比如风扇刚上线），直接算会污染整条链路：

```qml
function safeTarget() {
    const t = Number(fan.target);
    if (isFinite(t) && t > 0) return t;
    const a = Number(fan.actual);
    return isFinite(a) ? a : NaN;
}
```

字符串属性同理，`current[role]` 可能是 `undefined`，赋值给 `string` 属性会警告
`Unable to assign [undefined] to QString`，要显式 `String(...)` 或空串兜底。

---

## 6. 交互控件的坑

### 滑杆不要和后台双向绑定

```qml
Slider { value: fan.target }     // ❌ 松手后后台刷新会把手柄拽回去
```

现象是拖动松手瞬间手柄闪回再跳到目标。做法是让滑杆**归用户所有**，只在初始化或面板
重新出现时从后台取一次：

```qml
property bool initialized: false
property bool adjusting: false

function resetToDaemon() {
    if (!fan || slider.pressed) return;
    const t = safeTarget();
    if (!isFinite(t)) return;
    slider.value = clampValue(t);
    initialized = true;
}
```

`adjusting` 期间忽略后台刷新，等后台的值追上目标（差值 ≤ 2）或超时 900ms 再放开。

### 输入框光标不消失

点空白处后 `TextField` 仍然是焦点，光标一直闪。加一个铺满窗口的透明 Item 持有焦点：

```qml
Item { id: focusSink; anchors.fill: parent; focus: true }

MouseArea {
    anchors.fill: parent
    onPressed: focusSink.forceActiveFocus()
}
```

它必须在内容**下层**，否则会把按钮的点击吃掉。输入框回车或失焦都要提交：

```qml
onAccepted: { submit(text); focus = false; }
onActiveFocusChanged: if (!activeFocus) submit(text)
```

### RowLayout 溢出会被卡片裁掉

工具栏一行放不下时，QML 不会自动换行，最后一个按钮直接被卡片圆角切掉一半。排查方法：
把 `Layout.preferredWidth` 加起来 + `spacing × (n-1)` 和可用宽度对比。当时是
`温度来源` 标签 + 三个控件超了约 80px，去掉文字标签、收窄下拉就放下了。

### 自定义 ComboBox 要处理 undefined

`currentItem` 在为空时是 `null`，`model[currentIndex]` 可能越界。加 `textRole` 和
`placeholder` 两个属性，取值时兜底：

```qml
readonly property string currentText: {
    if (!current || currentIndex < 0) return ctl.placeholder;
    const v = current[ctl.textRole];
    return v !== undefined ? String(v) : "";
}
```

### 阴影用两层 Rectangle

Qt6 的 `MultiEffect` 也行，但两层最简单：近处一层实、远处一层散，放在卡片下层：

```qml
Rectangle { anchors.fill: card; y: 3; color: theme.shadowNear; radius: ... }
Rectangle { anchors.fill: card; y: 8; color: theme.shadowFar;  radius: ... }
```

---

## 7. Canvas 折线图

### 一个 MouseArea 管全部

节点是 `Repeater` 画出来的矩形，但**不给它们挂 MouseArea**——十几个 MouseArea 会互相
抢事件，拖动时还会丢。统一在一个 MouseArea 里做命中测试：

```qml
onPressed: (mouse) => {
    active = chart.hitTest(mouse.x, mouse.y);
    if (active >= 0) { chart.dragging = true; chart.movePoint(active, mouse.x, mouse.y); }
}
onReleased: {
    if (active >= 0) { active = -1; chart.dragging = false; chart.edited(chart.pts); }
}
onDoubleClicked: (mouse) => {
    const idx = chart.hitTest(mouse.x, mouse.y);
    if (idx >= 0) chart.removePoint(idx); else chart.addPoint(mouse.x, mouse.y);
}
```

命中半径 14px（`dx² + dy² <= 196`），比视觉半径大，手指更容错。

### 拖动时不要被外部数据覆盖

```qml
onPointsChanged: if (!dragging) resetFromModel()
```

否则后台每 1.2 秒推一次状态，拖到一半就被重置。

### 限制相邻点

拖动时把横坐标夹在前后节点之间，保证曲线单调、不会画成回折：

```js
const lo = (i > 0) ? pts[i - 1][0] + 1 : tMin + 1;
const hi = (i < pts.length - 1) ? pts[i + 1][0] - 1 : tMax - 1;
```

### 重绘时机要列全

数据、尺寸、值域、主题变化都要 `requestPaint()`。漏一个就是「切主题后图还是旧颜色」。

### 浮层不占布局

需要显示实时转速又不想挤占图表，用绝对定位贴在绘图区角落，不参与 Layout：

```qml
Rectangle {
    x: chart.padLeft + 10
    y: chart.padTop + 10
    ...
}
```

---

## 8. 排错方法

### QML 报错只在终端

从 Finder 启动看不到 `TypeError` / `ReferenceError`，界面表现就是「点了没反应」。
调试时直接从终端跑二进制：

```bash
./build/FanCtl.app/Contents/MacOS/FanCtl
```

### 用 `--screenshot` 自检

给 `main` 加一个参数，渲染一帧保存后退出，配合模拟守护进程可以不碰真实硬件验证界面：

```bash
./build/fanctld --simulate --socket /tmp/s.sock --state /tmp/s.state &
FANCTL_SOCKET=/tmp/s.sock ./build/FanCtl.app/Contents/MacOS/FanCtl --screenshot /tmp/ui.png
```

```cpp
QTimer::singleShot(1800, &app, [&engine, path] {
    if (auto *w = qobject_cast<QQuickWindow *>(engine.rootObjects().value(0)))
        w->grabWindow().save(path);
    QCoreApplication::exit(0);
});
```

### 常见报错对照

| 报错 | 通常原因 |
|---|---|
| `Unable to assign [undefined] to QString` | 取值越界或字段不存在，用 `String()`/`""` 兜底 |
| `Cannot assign to non-existent property "xxx"` | 组件没这个属性，或拼写/大小写不符 |
| `Type Xxx unavailable` | QML 文件没加进 qrc，或依赖它的组件解析失败 |
| `Binding loop detected` | `theme: theme` 这类自引用 |
| `Cannot read property 'x' of null` | 属性默认值是 null，给 `Theme {}` 之类的默认对象 |
| 点击无反应、无报错 | 多半是 QML 调了非 `Q_INVOKABLE` 的 C++ 方法 |

---

## 9. 检查清单

做类似界面时可以按这个过一遍：

- [ ] 窗口固定尺寸：QML min/max + 原生 `~NSWindowStyleMaskResizable`
- [ ] 隐藏标题栏后仍能拖动，后台窗口第一次点击也能拖
- [ ] 所有 Theme 传引用，不是 `theme: theme`
- [ ] hover 用 `alpha(color, 0)`，不用 `"transparent"`
- [ ] Canvas 在主题/尺寸/数据变化时都重绘
- [ ] 切语言后所有文案都变（包括 C++ 生成的传感器名、诊断、toast）
- [ ] 每个 C++ 方法在 QML 里都有 `Q_INVOKABLE` 或 slot
- [ ] 列表型数据整体赋值，嵌套列表用 `append(QVariant(...))`
- [ ] 滑杆/输入框归用户所有，后台刷新不回写
- [ ] 关窗口后进程还在，菜单栏还能唤出
- [ ] 退出路径真的会让进程结束（打印日志确认 `exec()` 返回了）
- [ ] 重复启动不会出现第二个实例/第二个托盘图标
