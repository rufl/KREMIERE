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
#include "QtWidgets/QComboBox"
#include "QtWidgets/QTabBar"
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
            pal.setColor(group, QPalette::Link, QColor(64, 150, 63));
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
        if (qobject_cast<QAbstractButton *>(widget) != nullptr
            || qobject_cast<QLineEdit *>(widget) != nullptr
            || qobject_cast<QComboBox *>(widget) != nullptr
            || qobject_cast<QTabBar *>(widget) != nullptr) {
            widget->setFont(premiereFont(9));
        }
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
        QProxyStyle::drawPrimitive(element, option, painter, widget);
    }

    void drawControl(ControlElement element, const QStyleOption *option, QPainter *painter,
                     const QWidget *widget) const override
    {
        if (element == CE_ScrollBarSlider) {
            const bool hover = (option->state & QStyle::State_MouseOver) != 0;
            painter->save();
            painter->setPen(Qt::NoPen);
            painter->setBrush(QBrush(hover ? QColor(90, 90, 90) : QColor(58, 58, 58)));
            painter->drawRoundedRect(option->rect.adjusted(2, 2, -2, -2), 3, 3);
            painter->restore();
            return;
        }
        QProxyStyle::drawControl(element, option, painter, widget);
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
