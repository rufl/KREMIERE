// Kremiere widget style: a QProxyStyle over the platform Windows style that
// applies Premiere Pro 26 "Darkest" tokens (measured palette, Spectrum-style
// metrics, Source Sans 3 UI font) to a stock Qt 6.12 Kdenlive build.
// Selected at runtime through kdeglobals [KDE] widgetStyle=kremiere, which
// KStyleManager::initStyle() resolves through QStyleFactory. No Kdenlive
// binary patching: this plugin is a normal Qt style plugin (plugin metadata
// Keys: ["kremiere"]) loaded from styles/kremiere.dll.
#include "QtWidgets/QProxyStyle"
#include "QtWidgets/QStyleFactory"
#include "QtWidgets/QStylePlugin"
#include "QtWidgets/QApplication"
#include "QtWidgets/QLineEdit"
#include "QtWidgets/QAbstractButton"
#include "QtWidgets/QDialogButtonBox"
#include "QtWidgets/QInputDialog"
#include "QtWidgets/QLabel"
#include "QtCore/QVariant"
#include "QtWidgets/QComboBox"
#include "QtWidgets/QTabBar"
#include "QtWidgets/QTabWidget"
#include "QtWidgets/QPushButton"
#include "QtWidgets/QToolButton"
#include "QtWidgets/QStyleOption"
#include "QtGui/QPalette"
#include "QtGui/QPainter"
#include "QtGui/QPainterPath"
#include "QtGui/QPen"
#include "QtGui/QColor"
#include "QtGui/QFont"
#include "QtGui/QFontDatabase"
#include "QtCore/QString"
#include "QtCore/QList"
#include "QtWidgets/QMenu"
#include "QtWidgets/QSlider"
#include "QtCore/QSize"
#include "QtWidgets/QToolBar"
#include "QtWidgets/QMainWindow"
#include "QtWidgets/QBoxLayout"
#include "QtWidgets/QHBoxLayout"
#include "QtWidgets/QVBoxLayout"
#include "QtWidgets/QSizePolicy"
#include "QtGui/QIcon"
#include "QtGui/QPixmap"
#include "QtCore/QPointer"
#include "QtGui/QActionGroup"
#include "QtCore/QTimer"
#include "QtCore/QSettings"
#include "QtCore/QStandardPaths"

namespace {

const QColor kWindow(29, 29, 29);       // #1d1d1d panel
const QColor kBase(14, 14, 14);         // #0e0e0e recessed field
const QColor kButton(42, 42, 42);       // #2a2a2a button surface
const QColor kHoverButton(60, 60, 60);  // #3c3c3c raised surface
const QColor kText(209, 209, 209);      // #d1d1d1 primary text
const QColor kTextFaint(110, 110, 110); // #6e6e6e disabled / placeholder
const QColor kBorder(48, 48, 48);       // #303030 control border
const QColor kAccent(47, 111, 189);     // #2f6fbd premiere accent
const QColor kAltBase(32, 32, 32);      // #202020 alternating rows

QFont premiereFont(int pointSize)
{
    const QStringList families = QFontDatabase::families();
    for (const QString &family : families) {
        if (family.compare(QStringLiteral("Source Sans 3"), Qt::CaseInsensitive) == 0)
            return QFont(family, pointSize);
    }
    QFont fallback(QStringLiteral("Segoe UI"), pointSize);
    return fallback;
}

// Premiere has no file-toolbar row (its top area holds the Home/Import/
// Edit/Export mode buttons) and no
// timeline editing-mode combo (modes live in Sequence > Editing Mode).
// Both are created by the XMLGUI builder after polish(), and the builder
// calls show() on toolbars, so hiding must be deferred to a sweep after
// the main window construction stack unwinds.
QAction *nativeAction(QWidget *root, const QString &name)
{
    if (!root)
        return nullptr;
    for (QAction *action : root->findChildren<QAction *>()) {
        if (action->objectName() == name)
            return action;
    }
    return nullptr;
}

bool premiereModeBarEnabled()
{
    const QString configPath = QStandardPaths::writableLocation(QStandardPaths::GenericConfigLocation)
                               + QStringLiteral("/kdenliverc");
    if (configPath.isEmpty())
        return false;
    QSettings settings(configPath, QSettings::IniFormat);
    return settings.value(QStringLiteral("unmanaged/premiereModeBar"), false).toBool();
}

// Premiere's Tool Bar sits vertically at the left of the timeline:
// Selection / Track Select / Ripple Edit / Blade / Slip / Hand / Zoom
// (Premiere 26 helpbook order). Kdenlive exposes most of these as
// native actions (ids vary by version, hence the candidate lists) but
// only in its timeline toolbar / menus; mirror them, icon-only, into
// a left strip under the mode rail. spacer_tool is Kdenlive's native
// ripple-move tool, kept after Slip. Proxies forward to the native
// actions, so check state, shortcuts and tool ownership stay native;
// a tool whose action does not exist (Hand/Zoom on 26.08.3) is simply
// not shown.
// Premiere's Tool Bar column sits left of the timeline tracks, below
// the Project panel (Premiere 26 helpbook, interface areas 3/4/7).
// Anchor on the native timelineToolBar: its largest non-toolbar
// layout sibling is the track surface. Wrap that surface in a
// horizontal holder with our vertical strip at its left edge.
// Guards are strict (vertical box layout, a surface sibling, no
// double wrap); when the shape is unrecognised the strip stays
// hidden and retries on the next sweep. It never docks at the
// window's absolute left: Premiere's Tool Bar belongs to the
// timeline panel, left of its tracks.
bool placePremiereToolStrip(QMainWindow *window, QWidget *bar)
{
    QWidget *holder = window->findChild<QWidget *>(QStringLiteral("premiereToolsHolder"));
    auto *anchor = window->findChild<QToolBar *>(QStringLiteral("timelineToolBar"));
    if (!anchor || anchor == bar)
        return false;
    QWidget *host = anchor->parentWidget();
    auto *box = qobject_cast<QBoxLayout *>(host ? host->layout() : nullptr);
    if (!box || box->direction() != QBoxLayout::TopToBottom)
        return false;
    if (holder && holder->parentWidget() == host) {
        if (box->indexOf(holder) >= 0)
            return true;
        // Repair a previous failed wrap: the track surface is
        // already inside the holder, so put the holder back.
        const int anchorIndex = box->indexOf(anchor);
        box->insertWidget(anchorIndex >= 0 ? anchorIndex : box->count(), holder);
        return box->indexOf(holder) >= 0;
    }
    QWidget *surface = nullptr;
    int surfaceArea = 0;
    for (int i = 0; box->count() > i; ++i) {
        auto *w = box->itemAt(i)->widget();
        if (!w || w == anchor || w == bar || qobject_cast<QToolBar *>(w))
            continue;
        const int area = w->width() * w->height();
        if (area > surfaceArea) {
            surfaceArea = area;
            surface = w;
        }
    }
    if (!surface)
        return false;
    const int surfaceIndex = box->indexOf(surface);
    if (0 > surfaceIndex)
        return false;
    holder = new QWidget(host);
    holder->setObjectName(QStringLiteral("premiereToolsHolder"));
    auto *row = new QHBoxLayout(holder);
    row->setContentsMargins(0, 0, 0, 0);
    row->setSpacing(0);
    row->addWidget(bar);
    row->addWidget(surface, 1);
    box->insertWidget(surfaceIndex, holder);
    return box->indexOf(holder) >= 0;
}

QIcon lightIcon(const QIcon &source)
{
    if (source.isNull())
        return source;
    const QPixmap glyph = source.pixmap(32, 32);
    QPixmap out(glyph.size());
    out.fill(Qt::transparent);
    QPainter painter(&out);
    painter.drawPixmap(0, 0, glyph);
    painter.setCompositionMode(QPainter::CompositionMode_SourceIn);
    painter.fillRect(out.rect(), QColor(217, 217, 217));
    painter.end();
    return QIcon(out);
}

void ensurePremiereToolStrip(QMainWindow *window)
{
    // Vertical Tool Bar only: hide only the duplicated tool buttons;
    // timecode/mode area stays visible (user requested keep them).
    // its timecode/mode controls go with it).
    // Processed from the main window (not the polished widget,
    // which may not be an ancestor of the toolbar) and re-run
    // and re-hidden when a native tool action changes.
    if (auto *timelineBar = window->findChild<QToolBar *>(QStringLiteral("timelineToolBar"))) {
        const QStringList toolIds = {QStringLiteral("select_tool"), QStringLiteral("tool_selection"),
            QStringLiteral("select_track"), QStringLiteral("ripple_tool"),
            QStringLiteral("razor_tool"), QStringLiteral("tool_razor"),
            QStringLiteral("slip_tool"), QStringLiteral("spacer_tool"),
            QStringLiteral("tool_hand"), QStringLiteral("hand_tool"),
            QStringLiteral("tool_zoom"), QStringLiteral("zoom_tool")};
        QPointer<QToolBar> barPtr = timelineBar;
        auto hideTools = [barPtr] {
            if (!barPtr) return;
            for (QToolButton *b : barPtr->findChildren<QToolButton *>()) {
                bool shouldHide = false;
                if (auto *action = b->defaultAction()) {
                    const QString actionObjName = action->objectName();
                    // Check action object name first
                    shouldHide = actionObjName == QStringLiteral("select_tool")
                                || actionObjName == QStringLiteral("tool_selection")
                                || actionObjName == QStringLiteral("select_track")
                                || actionObjName == QStringLiteral("ripple_tool")
                                || actionObjName == QStringLiteral("tool_razor")
                                || actionObjName == QStringLiteral("slip_tool")
                                || actionObjName == QStringLiteral("spacer_tool")
                                || actionObjName == QStringLiteral("tool_hand")
                                || actionObjName == QStringLiteral("hand_tool")
                                || actionObjName == QStringLiteral("tool_zoom");
                    // Fall back to QToolButton's own objectName if action check didn't match
                    if (!shouldHide && b->objectName() != QString()) {
                        shouldHide = b->objectName() == QStringLiteral("select_tool")
                                    || b->objectName() == QStringLiteral("tool_selection")
                                    || b->objectName() == QStringLiteral("select_track")
                                    || b->objectName() == QStringLiteral("ripple_tool")
                                    || b->objectName() == QStringLiteral("tool_razor")
                                    || b->objectName() == QStringLiteral("slip_tool")
                                    || b->objectName() == QStringLiteral("spacer_tool")
                                    || b->objectName() == QStringLiteral("tool_hand")
                                    || b->objectName() == QStringLiteral("hand_tool")
                                    || b->objectName() == QStringLiteral("tool_zoom");
                    }
                    // Also fall back to QToolButton text as last resort (excludes Normal Mode/timecode)
                    if (!shouldHide && !b->text().isEmpty() && b->text() != QStringLiteral("Normal Mode")) {
                        shouldHide = b->text() == QStringLiteral("select_tool")
                                    || b->text() == QStringLiteral("tool_selection")
                                    || b->text() == QStringLiteral("select_track");
                    }
                }
                if (shouldHide) {
                    b->hide();
                }
            }
        };
        hideTools();
        for (const QString &id : toolIds) {
            auto *action = nativeAction(window, id);
            if (action && !action->property("premiereToolButtonHidden").toBool()) {
                action->setProperty("premiereToolButtonHidden", true);
                QObject::connect(action, &QAction::changed, timelineBar,
                                 [hideTools] { QTimer::singleShot(0, hideTools); });
            }
        }
    }
    auto *bar = window->findChild<QWidget *>(QStringLiteral("premiereTools"));
    if (!bar) {
        // Plain fixed-width column, not a QToolBar: a toolbar laid
        // out as a normal widget expands its buttons to fill the
        // holder height, scattering the tool icons. Premiere's
        // Tool Bar is a narrow top-aligned icon column.
        bar = new QWidget(window);
        bar->setObjectName(QStringLiteral("premiereTools"));
        bar->setFixedWidth(40);
        bar->setSizePolicy(QSizePolicy::Fixed, QSizePolicy::Expanding);
        auto *col = new QVBoxLayout(bar);
        col->setContentsMargins(2, 2, 2, 2);
        col->setSpacing(2);
        col->addStretch(1);
        bar->setStyleSheet(QStringLiteral(
            "QWidget { background: #232323; }"
            "QToolButton { background: transparent; border: 0; padding: 4px; color: #d1d1d1; }"
            "QToolButton:hover { background: #3c3c3c; }"
            "QToolButton:checked { background: #2f6fbd; }"));
        if (!placePremiereToolStrip(window, bar))
            bar->hide();
    } else if (bar->parentWidget() == window) {
        // Not anchored yet: stay hidden and retry on the next
        // sweep. The strip must never dock at the window's
        // absolute left; Premiere's Tool Bar belongs to the
        // timeline panel, left of its tracks.
        bar->setVisible(placePremiereToolStrip(window, bar));
    } else {
        bar->show();
    }
    const QStringList alternatives[8] = {
        {QStringLiteral("select_tool"), QStringLiteral("tool_selection")},
        {QStringLiteral("select_track")},
        {QStringLiteral("ripple_tool")},
        {QStringLiteral("razor_tool"), QStringLiteral("tool_razor")},
        {QStringLiteral("slip_tool")},
        {QStringLiteral("spacer_tool")},
        {QStringLiteral("tool_hand"), QStringLiteral("hand_tool")},
        {QStringLiteral("tool_zoom"), QStringLiteral("zoom_tool")}};
    for (int index = 0; 8 > index; ++index) {
        const QString objectName = QStringLiteral("premiereTool_%1").arg(index);
        if (bar->findChild<QAction *>(objectName))
            continue;
        QAction *target = nullptr;
        for (const QString &id : alternatives[index]) {
            target = nativeAction(window, id);
            if (target)
                break;
        }
        if (!target)
            continue;
        auto *proxy = new QAction(target->text().remove(QLatin1Char('&')), bar);
        proxy->setObjectName(objectName);
        QIcon icon = target->icon();
        if (icon.isNull() && index == 1)
            icon = QIcon::fromTheme(QStringLiteral("go-next"));
        else if (icon.isNull() && index == 5)
            icon = QIcon::fromTheme(QStringLiteral("transform-move-horizontal"));
        proxy->setIcon(lightIcon(icon));
        proxy->setToolTip(target->toolTip().isEmpty() ? target->text() : target->toolTip());
        proxy->setCheckable(target->isCheckable());
        proxy->setChecked(target->isChecked());
        proxy->setEnabled(target->isEnabled());
        QObject::connect(proxy, &QAction::triggered, bar, [target] {
            if (target->isEnabled())
                target->trigger();
        });
        QObject::connect(target, &QAction::changed, bar, [target, proxy] {
            proxy->setChecked(target->isChecked());
            proxy->setEnabled(target->isEnabled());
            if (!target->icon().isNull())
                proxy->setIcon(lightIcon(target->icon()));
        });
        auto *button = new QToolButton(bar);
        button->setObjectName(QStringLiteral("premiereToolButton_%1").arg(index));
        button->setDefaultAction(proxy);
        button->setToolButtonStyle(Qt::ToolButtonIconOnly);
        button->setFixedSize(32, 32);
        button->setSizePolicy(QSizePolicy::Fixed, QSizePolicy::Fixed);
        if (auto *col = qobject_cast<QVBoxLayout *>(bar->layout())) {
            const int stretchAt = col->count() - 1;
            col->insertWidget(index < stretchAt ? index : stretchAt, button);
        }
    }
}


void ensurePremiereModeBar(QMainWindow *window)
{
    if (!window)
        return;
    auto *bar = window->findChild<QToolBar *>(QStringLiteral("premiereModeBar"));
    if (!premiereModeBarEnabled()) {
        if (bar)
            bar->hide();
        // The Tool Bar strip is core Premiere chrome, not part of the
        // optional rail: sweepPremiereChrome ensures it separately.
        return;
    }
    if (!bar) {
        bar = new QToolBar(QStringLiteral("Premiere Mode Rail"), window);
        bar->setObjectName(QStringLiteral("premiereModeBar"));
        bar->setMovable(false);
        bar->setFloatable(false);
        bar->setAllowedAreas(Qt::TopToolBarArea);
        bar->setToolButtonStyle(Qt::ToolButtonTextBesideIcon);
        bar->setStyleSheet(QStringLiteral(
            "QToolButton { color: #d1d1d1; background: transparent; border: 0; "
            "border-bottom: 2px solid transparent; padding: 6px 10px; margin: 0; }"
            "QToolButton:hover { background: #3c3c3c; color: #ffffff; }"
            "QToolButton:checked { color: #ffffff; background: #2a2a2a; "
            "border-bottom: 2px solid #2f6fbd; font-weight: 600; }"));
        window->addToolBar(Qt::TopToolBarArea, bar);
    } else {
        // Saved window state may have parked the rail on the left;
        // Premiere's layout buttons live on the top row.
        if (window->toolBarArea(bar) != Qt::TopToolBarArea)
            window->addToolBar(Qt::TopToolBarArea, bar);
        bar->show();
    }
    auto *group = bar->findChild<QActionGroup *>(QStringLiteral("premiereWorkspaceGroup"));
    if (!group) {
        group = new QActionGroup(bar);
        group->setObjectName(QStringLiteral("premiereWorkspaceGroup"));
        group->setExclusive(true);
    }
    // Proxy actions: clicks forward to native actions; Home/Edit are
    // exclusive workspace pages, Import/Export stay plain commands (they
    // open dialogs, they are not open pages).
    const auto addProxy = [bar, window, group](const QString &label, const QString &id,
                                        const QString &tip, bool workspace = false) {
        if (bar->findChild<QAction *>(QStringLiteral("premiereMode_%1").arg(id)))
            return;
        QAction *target = nativeAction(window, id);
        if (!target)
            return;
        auto *proxy = new QAction(label, bar);
        proxy->setObjectName(QStringLiteral("premiereMode_%1").arg(id));
        proxy->setToolTip(tip);
        proxy->setCheckable(workspace);
        proxy->setChecked(workspace && target->isChecked());
        proxy->setEnabled(target->isEnabled());
        if (workspace)
            group->addAction(proxy);
        QObject::connect(proxy, &QAction::triggered, bar, [target, proxy] {
            if (target->isEnabled()) {
                target->trigger();
                if (proxy->isCheckable())
                    proxy->setChecked(true);
            }
        });
        QObject::connect(target, &QAction::changed, bar, [target, proxy] {
            proxy->setEnabled(target->isEnabled());
            if (target->isCheckable() && target->isChecked())
                proxy->setChecked(true);
        });
        if (workspace)
            QObject::connect(target, &QAction::triggered, bar, [proxy] {
                proxy->setChecked(true);
            });
        if (id == QStringLiteral("load_layout1") && !bar->actions().isEmpty())
            bar->insertAction(bar->actions().constFirst(), proxy);
        else
            bar->addAction(proxy);
    };
    // Kdenlive has no Home page. Its Assembly workspace is the only safe
    // navigation equivalent, so Home loads that native workspace.
    addProxy(QStringLiteral("Home"), QStringLiteral("load_layout1"),
             QStringLiteral("Open the Assembly workspace"), true);
    // Home carries the house icon in place of its label, like
    // Premiere's icon-led layout buttons. Fallback chain ends at
    // the text label when the theme has no home glyph.
    if (auto *home = bar->findChild<QAction *>(QStringLiteral("premiereMode_load_layout1"))) {
        QIcon homeIcon = QIcon::fromTheme(QStringLiteral("go-home"));
        if (homeIcon.isNull())
            homeIcon = QIcon::fromTheme(QStringLiteral("home"));
        if (homeIcon.isNull())
            homeIcon = QIcon::fromTheme(QStringLiteral("user-home"));
        if (!homeIcon.isNull()) {
            home->setIcon(homeIcon);
            home->setText(QString());
        }
    }
    addProxy(QStringLiteral("Import"), QStringLiteral("add_clip"),
             QStringLiteral("Import media (opens the import dialog)"));
    addProxy(QStringLiteral("Edit"), QStringLiteral("load_layout2"),
             QStringLiteral("Open the Editing workspace"), true);
    addProxy(QStringLiteral("Export"), QStringLiteral("project_render"),
             QStringLiteral("Export Media (opens the export dialog)"));
    // Until a native workspace action reports checked, default the rail
    // to Edit (the workspace this bar is normally enabled in).
    if (auto *home = bar->findChild<QAction *>(QStringLiteral("premiereMode_load_layout1"))) {
        if (auto *edit = bar->findChild<QAction *>(QStringLiteral("premiereMode_load_layout2"))) {
            if (!home->isChecked() && !edit->isChecked())
                edit->setChecked(true);
        }
    }
    ensurePremiereToolStrip(window);
}

void sweepPremiereChrome(QWidget *root)
{
    if (!root)
        return;
    for (QToolBar *tb : root->findChildren<QToolBar *>()) {
        if (tb->objectName() == QStringLiteral("mainToolBar")
            || tb->objectName() == QStringLiteral("extraToolBar")) {
            tb->hide();
        }
    }
    auto *mainWindow = qobject_cast<QMainWindow *>(root);
    for (QWidget *ancestor = root; !mainWindow && ancestor; ancestor = ancestor->parentWidget())
        mainWindow = qobject_cast<QMainWindow *>(ancestor);
    ensurePremiereModeBar(mainWindow);
    if (mainWindow)
        ensurePremiereToolStrip(mainWindow);
    const auto isModeButton = [](QToolButton *b) {
        if (auto *action = b->defaultAction();
            action && action->objectName() == QStringLiteral("timeline_mode")) {
            return true;
        }
        // KSelectAction's toolbar button fronts the current sub-action
        // (Normal Mode), not the "timeline_mode" action itself.
        if (b->text() == QStringLiteral("Normal Mode"))
            return true;
        if (auto *menu = b->menu()) {
            bool normal = false;
            bool overwrite = false;
            bool insert = false;
            for (QAction *a : menu->actions()) {
                normal |= a->text() == QStringLiteral("Normal Mode");
                overwrite |= a->text() == QStringLiteral("Overwrite Mode");
                insert |= a->text() == QStringLiteral("Insert Mode");
            }
            return normal && overwrite && insert;
        }
        return false;
    };
    for (QToolButton *b : root->findChildren<QToolButton *>()) {
        if (isModeButton(b))
            b->hide();
    }
    for (QComboBox *c : root->findChildren<QComboBox *>()) {
        bool normal = false;
        bool overwrite = false;
        bool insert = false;
        for (int i = 0; i < c->count(); ++i) {
            normal |= c->itemText(i) == QStringLiteral("Normal Mode");
            overwrite |= c->itemText(i) == QStringLiteral("Overwrite Mode");
            insert |= c->itemText(i) == QStringLiteral("Insert Mode");
        }
        if (normal && c->count() == 3) {
            c->hide();
            c->setVisible(false);
        }
    }
    // KToolBar re-shows action widgets when it is shown, undoing hide();
    // removing the action from toolbars is permanent (menu bar keeps its
    // own instance via Sequence > Editing Mode).
    for (QToolBar *tb : root->findChildren<QToolBar *>()) {
        for (QAction *a : tb->actions()) {
            if (a->objectName() == QStringLiteral("timeline_mode")
                || a->text() == QStringLiteral("Timeline Edit Mode")) {
                tb->removeAction(a);
            }
        }
    }
}

} // namespace

class KremiereStyle : public QProxyStyle
{
public:
    explicit KremiereStyle(QObject *parent = nullptr)
        : QProxyStyle(createBaseStyle())
    {
        setParent(parent);
    }

    static QStyle *createBaseStyle()
    {
        const QStringList keys = {QStringLiteral("windows11"), QStringLiteral("windowsvista"),
                                  QStringLiteral("fusion"), QStringLiteral("windows")};
        for (const QString &key : keys) {
            if (QStyle *base = QStyleFactory::create(key))
                return base;
        }
        return QStyleFactory::create(QStringLiteral("fusion"));
    }

    void polish(QApplication *app) override
    {
        QProxyStyle::polish(app);
        QPalette pal;
        const QPalette::ColorGroup groups[3] = {QPalette::Active, QPalette::Inactive, QPalette::Disabled};
        for (int i = 0; i != 3; ++i) {
            const QPalette::ColorGroup group = groups[i];
            const bool disabled = group == QPalette::Disabled;
            const QColor text = disabled ? kTextFaint : kText;
            pal.setColor(group, QPalette::Window, kWindow);
            pal.setColor(group, QPalette::WindowText, text);
            pal.setColor(group, QPalette::Base, kBase);
            pal.setColor(group, QPalette::AlternateBase, kAltBase);
            pal.setColor(group, QPalette::ToolTipBase, kHoverButton);
            pal.setColor(group, QPalette::ToolTipText, kText);
            pal.setColor(group, QPalette::Text, text);
            pal.setColor(group, QPalette::Button, disabled ? kWindow : kButton);
            pal.setColor(group, QPalette::ButtonText, text);
            pal.setColor(group, QPalette::BrightText, QColor(255, 255, 255));
            pal.setColor(group, QPalette::Link, QColor(64, 150, 243));
            pal.setColor(group, QPalette::Highlight, kAccent);
            pal.setColor(group, QPalette::HighlightedText, QColor(255, 255, 255));
            pal.setColor(group, QPalette::PlaceholderText, kTextFaint);
        }
        app->setPalette(pal);
        app->setFont(premiereFont(9));
    }

    void polish(QWidget *widget) override
    {
        QProxyStyle::polish(widget);
        if (widget->inherits("RenderWidget") && widget->windowTitle() == QStringLiteral("Rendering")) {
            widget->setWindowTitle(QStringLiteral("Export Media"));
            auto *tabs = widget->findChild<QTabWidget *>(QStringLiteral("tabWidget"));
            if (tabs && tabs->tabText(0) == QStringLiteral("Render Project"))
                tabs->setTabText(0, QStringLiteral("Export Settings"));
            auto *exportButton = widget->findChild<QPushButton *>(QStringLiteral("buttonRender"));
            if (exportButton && exportButton->text() == QStringLiteral("Render to File")) {
                exportButton->setText(QStringLiteral("Export"));
                exportButton->setProperty("kremiereExport", true);
            }
        }
        if (widget->inherits("LayoutManagerDialog") && widget->windowTitle() == QStringLiteral("Manage Layouts")) {
            widget->setWindowTitle(QStringLiteral("Edit Workspaces"));
            for (QLabel *label : widget->findChildren<QLabel *>()) {
                if (label->text() == QStringLiteral("Current Layouts"))
                    label->setText(QStringLiteral("Workspaces"));
            }
        }
        if (auto *input = qobject_cast<QInputDialog *>(widget)) {
            if (input->windowTitle() == QStringLiteral("Save Layout") && input->labelText() == QStringLiteral("Layout name:")) {
                input->setWindowTitle(QStringLiteral("Save as New Workspace"));
                input->setLabelText(QStringLiteral("Workspace name:"));
            }
        }
        // Premiere dialog titles (gated on exact stock titles).
        if (widget->inherits("KConfigDialog")
            && widget->windowTitle() == QStringLiteral("Configure")) {
            widget->setWindowTitle(QStringLiteral("Preferences"));
        }
        if (widget->inherits("KShortcutsDialog")
            && widget->windowTitle() == QStringLiteral("Configure Shortcuts")) {
            widget->setWindowTitle(QStringLiteral("Keyboard Shortcuts"));
        }
        if (widget->windowTitle() == QStringLiteral("Create New Sequence")) {
            widget->setWindowTitle(QStringLiteral("New Sequence"));
        }
        // Premiere timeline has no editing-mode combo; modes remain
        // in Sequence > Editing Mode and via their shortcuts.
        if (auto *button = qobject_cast<QToolButton *>(widget)) {
            if (auto *action = button->defaultAction();
                action && action->objectName() == QStringLiteral("timeline_mode")) {
                button->hide();
            }
        }
        // Deferred sweep: builder creates toolbars after polish() and
        // show()s them; re-hide after main-window construction unwinds.
        if (auto *tb = qobject_cast<QToolBar *>(widget);
            tb && tb->objectName() == QStringLiteral("mainToolBar")) {
            tb->hide();
            if (QWidget *win = tb->window(); win && win != tb)
                QTimer::singleShot(0, win, [win] { sweepPremiereChrome(win); });
        }
        if (qobject_cast<QMainWindow *>(widget)
            && !widget->property("kremiereChromeSweep").toBool()) {
            widget->setProperty("kremiereChromeSweep", true);
            QTimer::singleShot(0, widget, [widget] { sweepPremiereChrome(widget); });
            QTimer::singleShot(500, widget, [widget] { sweepPremiereChrome(widget); });
            QTimer::singleShot(2000, widget, [widget] { sweepPremiereChrome(widget); });
        }
        if (qobject_cast<QAbstractButton *>(widget) != nullptr
            || qobject_cast<QLineEdit *>(widget) != nullptr
            || qobject_cast<QComboBox *>(widget) != nullptr
            || qobject_cast<QTabBar *>(widget) != nullptr) {
            widget->setFont(premiereFont(9));
        }
        if (widget->property("layoutid").isValid()) {
            // Workspace switcher buttons (LayoutSwitcher in the menu bar):
            // compact text so all six Premiere workspaces fit at 1080p.
            widget->setFont(premiereFont(8));
        }
        if (widget->inherits("QMenu") || widget->inherits("QMenuBar")) {
            // Premiere menu selection: raised dark grey, not accent blue.
            QPalette pal = widget->palette();
            pal.setColor(QPalette::Active, QPalette::Highlight, QColor(61, 61, 61));
            pal.setColor(QPalette::Inactive, QPalette::Highlight, QColor(61, 61, 61));
            pal.setColor(QPalette::Active, QPalette::HighlightedText, QColor(255, 255, 255));
            pal.setColor(QPalette::Inactive, QPalette::HighlightedText, QColor(255, 255, 255));
            widget->setPalette(pal);
        }
    }

    QSize sizeFromContents(ContentsType element, const QStyleOption *option, const QSize &size, const QWidget *widget) const override
    {
        QSize hint = QProxyStyle::sizeFromContents(element, option, size, widget);
        if (element == CT_PushButton && widget && widget->property("layoutid").isValid())
            return QSize(qMax(0, hint.width() - 14), qMax(0, hint.height() - 2));
        return hint;
    }

    int pixelMetric(PixelMetric metric, const QStyleOption *option, const QWidget *widget) const override
    {
        switch (metric) {
        case PM_ScrollBarExtent:
            return 12;
        case PM_ScrollBarSliderMin:
            return 24;
        case PM_TabBarTabHSpace:
            return 12;
        case PM_TabBarTabVSpace:
            return 6;
        case PM_ButtonIconSize:
            return 20;
        case PM_SmallIconSize:
            return 16;
        case PM_LargeIconSize:
            return 24;
        case PM_ToolBarIconSize:
            return 20;
        case PM_HeaderMargin:
            return 4;
        case PM_FocusFrameVMargin:
            return 1;
        case PM_FocusFrameHMargin:
            return 1;
        default:
            break;
        }
        return QProxyStyle::pixelMetric(metric, option, widget);
    }

    void drawPrimitive(PrimitiveElement element, const QStyleOption *option, QPainter *painter,
                       const QWidget *widget) const override
    {
        if (element == PE_IndicatorCheckBox) {
            const bool checked = (option->state & QStyle::State_On) != 0;
            const bool enabled = (option->state & QStyle::State_Enabled) != 0;
            const QRect rect = option->rect.adjusted(1, 1, -1, -1);
            painter->save();
            painter->setRenderHint(QPainter::Antialiasing, true);
            painter->setPen(QPen(enabled ? kBorder : kBorder.darker(120), 1));
            painter->setBrush(checked ? QBrush(kAccent) : QBrush(kBase));
            painter->drawRoundedRect(rect, 3, 3);
            if (checked) {
                QPen pen(QColor(255, 255, 255), 2);
                pen.setCapStyle(Qt::RoundCap);
                pen.setJoinStyle(Qt::RoundJoin);
                painter->setPen(pen);
                QPainterPath tick;
                tick.moveTo(rect.x() + rect.width() / 4, rect.center().y());
                tick.lineTo(rect.x() + rect.width() / 2 - 1, rect.center().y() + rect.height() / 4);
                tick.lineTo(rect.x() + rect.width() - rect.width() / 4, rect.center().y() - rect.height() / 4);
                painter->drawPath(tick);
            }
            painter->restore();
            return;
        }
        if (element == PE_IndicatorRadioButton) {
            const bool checked = (option->state & QStyle::State_On) != 0;
            const QRect rect = option->rect.adjusted(1, 1, -1, -1);
            painter->save();
            painter->setRenderHint(QPainter::Antialiasing, true);
            painter->setPen(QPen(kBorder, 1));
            painter->setBrush(QBrush(kBase));
            painter->drawEllipse(rect);
            if (checked) {
                painter->setPen(Qt::NoPen);
                painter->setBrush(QBrush(kAccent));
                painter->drawEllipse(rect.adjusted(rect.width() / 4, rect.height() / 4,
                                                     -rect.width() / 4, -rect.height() / 4));
            }
            painter->restore();
            return;
        }
        if (element == PE_FrameLineEdit || element == PE_FrameDefaultButton) {
            const bool hasFocus = (option->state & QStyle::State_HasFocus) != 0;
            painter->save();
            painter->setPen(QPen(hasFocus ? kAccent : kBorder, 1));
            painter->setBrush(QBrush(kBase));
            painter->drawRect(option->rect.adjusted(0, 0, -1, -1));
            painter->restore();
            return;
        }
        if (element == PE_FrameFocusRect) {
            painter->save();
            painter->setPen(QPen(kAccent, 1));
            painter->setBrush(Qt::NoBrush);
            painter->drawRect(option->rect.adjusted(0, 0, -1, -1));
            painter->restore();
            return;
        }
        if (element == PE_FrameMenu) {
            painter->save();
            painter->setPen(QPen(kBorder, 1));
            painter->setBrush(QBrush(kWindow));
            painter->drawRect(option->rect.adjusted(0, 0, -1, -1));
            painter->restore();
            return;
        }
        if (element == PE_IndicatorArrowDown || element == PE_IndicatorArrowUp
            || element == PE_IndicatorArrowLeft || element == PE_IndicatorArrowRight) {
            const bool enabled = (option->state & QStyle::State_Enabled) != 0;
            const QRect r = option->rect;
            const int cx = r.center().x();
            const int cy = r.center().y();
            const int s = qMax(3, qMin(r.width(), r.height()) / 3);
            QPainterPath tri;
            if (element == PE_IndicatorArrowDown) {
                tri.moveTo(cx - s, cy - s / 2); tri.lineTo(cx + s, cy - s / 2); tri.lineTo(cx, cy + s / 2);
            } else if (element == PE_IndicatorArrowUp) {
                tri.moveTo(cx - s, cy + s / 2); tri.lineTo(cx + s, cy + s / 2); tri.lineTo(cx, cy - s / 2);
            } else if (element == PE_IndicatorArrowRight) {
                tri.moveTo(cx - s / 2, cy - s); tri.lineTo(cx - s / 2, cy + s); tri.lineTo(cx + s / 2, cy);
            } else {
                tri.moveTo(cx + s / 2, cy - s); tri.lineTo(cx + s / 2, cy + s); tri.lineTo(cx - s / 2, cy);
            }
            tri.closeSubpath();
            painter->save();
            painter->setPen(Qt::NoPen);
            painter->setBrush(QBrush(enabled ? kText : kTextFaint));
            painter->drawPath(tri);
            painter->restore();
            return;
        }
        QProxyStyle::drawPrimitive(element, option, painter, widget);
    }

    void drawControl(ControlElement element, const QStyleOption *option, QPainter *painter,
                     const QWidget *widget) const override
    {
        if (element == CE_MenuItem && widget && widget->objectName() == QStringLiteral("premiere_workspaces")) {
            const auto *item = qstyleoption_cast<const QStyleOptionMenuItem *>(option);
            if (item && item->text.startsWith(QStringLiteral("Layout "))) {
                const auto separator = item->text.indexOf(QStringLiteral(": "));
                bool numbered = false;
                if (separator > 7)
                    item->text.mid(7, separator - 7).toInt(&numbered);
                if (numbered) {
                    QStyleOptionMenuItem label(*item);
                    label.text = item->text.mid(separator + 2);
                    QProxyStyle::drawControl(element, &label, painter, widget);
                    return;
                }
            }
        }
        if (element == CE_PushButton && widget) {
            const auto *button = qstyleoption_cast<const QStyleOptionButton *>(option);
            const bool workspace = widget->property("layoutid").isValid();
            const bool dialogAction = qobject_cast<const QDialogButtonBox *>(widget->parentWidget())
                                      && widget->window()->windowType() == Qt::Dialog;
            const bool exportAction = widget->property("kremiereExport").toBool();
            if (button && (workspace || dialogAction || exportAction) && !button->features.testFlag(QStyleOptionButton::HasMenu)) {
                const bool enabled = button->state.testFlag(State_Enabled);
                const bool hover = enabled && button->state.testFlag(State_MouseOver);
                const bool selected = button->state.testFlag(State_On);
                const bool primary = enabled && (exportAction || (dialogAction && button->features.testFlag(QStyleOptionButton::DefaultButton)));
                const QRect rect = button->rect.adjusted(1, 1, -1, -1);
                painter->save();
                if (workspace) {
                    painter->fillRect(button->rect, hover ? kButton : kWindow);
                    if (selected)
                        painter->fillRect(QRect(rect.left() + 4, rect.bottom() - 1, rect.width() - 8, 2), kAccent);
                } else {
                    painter->setRenderHint(QPainter::Antialiasing);
                    painter->setPen(QPen(button->state.testFlag(State_HasFocus) ? kText : kBorder, 1));
                    QColor fill = primary ? kAccent : kButton;
                    if (button->state.testFlag(State_Sunken))
                        fill = fill.darker(125);
                    else if (hover)
                        fill = fill.lighter(125);
                    painter->setBrush(fill);
                    painter->drawRoundedRect(rect, rect.height() / 2.0, rect.height() / 2.0);
                }
                painter->restore();
                QStyleOptionButton label(*button);
                label.palette.setColor(QPalette::ButtonText, !enabled ? kTextFaint :
                                       (primary || selected ? QColor(Qt::white) : kText));
                QProxyStyle::drawControl(CE_PushButtonLabel, &label, painter, widget);
                return;
            }
        }
        if (element == CE_ScrollBarSlider) {
            const bool hover = (option->state & QStyle::State_MouseOver) != 0;
            painter->save();
            painter->setPen(Qt::NoPen);
            painter->setBrush(QBrush(hover ? QColor(90, 90, 90) : QColor(58, 58, 58)));
            painter->drawRoundedRect(option->rect.adjusted(2, 2, -2, -2), 3, 3);
            painter->restore();
            return;
        }
        if (element == CE_ProgressBar) {
            // Render/export dialogs: recessed track, accent fill.
            const QStyleOptionProgressBar *bar = (const QStyleOptionProgressBar *)option;
            painter->save();
            const QRect rect = option->rect.adjusted(0, 0, -1, -1);
            painter->setPen(QPen(kBorder, 1));
            painter->setBrush(QBrush(kBase));
            painter->drawRect(rect);
            if (bar != nullptr && bar->maximum > bar->minimum) {
                const int done = qBound(bar->minimum, bar->progress, bar->maximum) - bar->minimum;
                const int range = bar->maximum - bar->minimum;
                const int w = rect.width() * done / range;
                if (w > 4) {
                    painter->setPen(Qt::NoPen);
                    painter->fillRect(QRect(rect.x() + 1, rect.y() + 1, w - 2, rect.height() - 2), QBrush(kAccent));
                }
            }
            painter->restore();
            return;
        }
        if (element == CE_TabBarTab) {
            QProxyStyle::drawControl(element, option, painter, widget);
            if (widget != nullptr && widget->inherits("QTabBar")
                && (option->state & QStyle::State_Selected) != 0) {
                const QTabBar *bar = (const QTabBar *)widget;
                const QRect r = option->rect;
                painter->save();
                painter->setPen(Qt::NoPen);
                if (bar->shape() == QTabBar::RoundedNorth || bar->shape() == QTabBar::TriangularNorth) {
                    painter->fillRect(QRect(r.x() + 6, r.bottom() - 1, r.width() - 12, 2), QBrush(kAccent));
                } else if (bar->shape() == QTabBar::RoundedSouth) {
                    painter->fillRect(QRect(r.x() + 6, r.y(), r.width() - 12, 2), QBrush(kAccent));
                }
                painter->restore();
            }
            return;
        }
        if (element == CE_HeaderSection) {
            QProxyStyle::drawControl(element, option, painter, widget);
            painter->save();
            painter->setPen(QPen(kBorder, 1));
            painter->drawLine(option->rect.bottomLeft(), option->rect.bottomRight());
            painter->restore();
            return;
        }
        QProxyStyle::drawControl(element, option, painter, widget);
    }
    void drawComplexControl(ComplexControl control, const QStyleOptionComplex *option, QPainter *painter,
                            const QWidget *widget) const override
    {
        if (control != CC_Slider) {
            QProxyStyle::drawComplexControl(control, option, painter, widget);
            return;
        }
        const QStyleOptionSlider *sl = (const QStyleOptionSlider *)option;
        if (sl == nullptr || sl->tickPosition != QSlider::NoTicks) {
            QProxyStyle::drawComplexControl(control, option, painter, widget);
            return;
        }
        const bool horiz = sl->orientation == Qt::Horizontal;
        const qreal frac = sl->maximum > sl->minimum
            ? qreal(sl->sliderPosition - sl->minimum) / qreal(sl->maximum - sl->minimum) : 0;
        const QStyleOptionComplex *complexOpt = (const QStyleOptionComplex *)option;
        const QRect grooveRect = subControlRect(CC_Slider, complexOpt, SC_SliderGroove, widget);
        const QRect handleRect = subControlRect(CC_Slider, complexOpt, SC_SliderHandle, widget);
        painter->save();
        painter->setRenderHint(QPainter::Antialiasing, true);
        const QRect groove = horiz
            ? QRect(grooveRect.x(), grooveRect.center().y() - 2, grooveRect.width(), 4)
            : QRect(grooveRect.center().x() - 2, grooveRect.y(), 4, grooveRect.height());
        painter->setPen(Qt::NoPen);
        painter->setBrush(QBrush(kBorder));
        painter->drawRoundedRect(groove, 2, 2);
        QRect filled = groove;
        if (horiz) {
            filled.setWidth(int(qRound(groove.width() * frac)));
        } else {
            const int h = int(qRound(groove.height() * frac));
            filled.setY(groove.y() + groove.height() - h);
            filled.setHeight(h);
        }
        if (filled.width() > 4 || filled.height() > 4) {
            painter->setBrush(QBrush(kAccent));
            painter->drawRoundedRect(filled, 2, 2);
        }
        painter->setPen(QPen(kBorder, 1));
        painter->setBrush(QBrush(kText));
        painter->drawRoundedRect(handleRect.adjusted(1, 1, -1, -1), 3, 3);
        painter->restore();
    }
};

class KremiereStylePlugin : public QStylePlugin
{
    Q_OBJECT
    Q_PLUGIN_METADATA(IID "org.qt-project.Qt.QStyleFactoryInterface" FILE "kremiere.json")

public:
    explicit KremiereStylePlugin(QObject *parent = nullptr)
        : QStylePlugin(parent)
    {
    }

    QStyle *create(const QString &key) override
    {
        if (key.compare(QStringLiteral("kremiere"), Qt::CaseInsensitive) == 0)
            return new KremiereStyle;
        return nullptr;
    }
};

// Moc output is included (not linked separately): Q_OBJECT lives in this file.
#include "moc_kremiere_style.cpp"
