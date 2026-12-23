import IBus from 'gi://IBus';
import St from 'gi://St';
import {Extension} from 'resource:///org/gnome/shell/extensions/extension.js';
import {getIBusManager} from 'resource:///org/gnome/shell/misc/ibusManager.js';

const segmentActions = [
    [1, 'shrink', '축소'],
    [2, 'expand', '확장'],
    [4, 'merge_previous', '앞 합침'],
    [8, 'merge_next', '뒤 합침'],
];

function color(value, fallback) {
    return typeof value === 'string' && /^#[a-f\d]{6}$/i.test(value) ? value : fallback;
}

function length(value, fallback, limit) {
    return Number.isFinite(value) ? Math.max(0, Math.min(limit, value)) : fallback;
}

export default class MaimusiCandidates extends Extension {
    enable() {
        this._manager = getIBusManager();
        this._popup = this._manager._candidatePopup;
        this._area = this._popup?._candidateArea;
        if (!Array.isArray(this._area?._candidateBoxes) ||
            typeof this._area.setCandidates !== 'function' ||
            typeof this._area.setOrientation !== 'function')
            throw new Error('Unsupported GNOME IBus candidate panel');

        this._theme = {};
        this._actions = 0;
        this._styles = new Map();
        this._labels = new Map();
        this._connections = [
            this._manager.connect('property-updated', (_manager, engine, prop) =>
                this._readProperty(engine, prop)),
            this._manager.connect('properties-registered', (_manager, engine, props) => {
                for (let i = 0, prop; (prop = props.get(i)); i++)
                    this._readProperty(engine, prop);
            }),
            this._manager.connect('focus-out', () => this._restore()),
        ];

        this._setCandidates = this._area.setCandidates;
        this._setOrientation = this._area.setOrientation;
        this._area.setCandidates = (...args) => {
            this._restore();
            this._setCandidates.apply(this._area, args);
            if (this._active())
                this._decorate(args[1].length, args[2], args[3]);
        };
        this._area.setOrientation = orientation => {
            const layout = this._theme.layout;
            if (this._active() && (layout === 'horizontal' || layout === 'vertical')) {
                orientation = layout === 'horizontal' ? IBus.Orientation.HORIZONTAL :
                    IBus.Orientation.VERTICAL;
            }
            this._setOrientation.call(this._area, orientation);
        };
    }

    _active() {
        return this._manager._currentEngineName === 'maimusi';
    }

    _readProperty(engine, property) {
        if (engine !== 'maimusi')
            return;
        const label = property.get_label()?.get_text();
        if (property.get_key() === 'maimusi.segment.actions' && /^(?:[0-9]|1[0-5])$/.test(label))
            this._actions = Number(label);
        if (property.get_key() !== 'maimusi.candidate.theme' || !label || label.length > 2048)
            return;
        try {
            const theme = JSON.parse(label);
            if (theme && typeof theme === 'object' && !Array.isArray(theme))
                this._theme = theme;
        } catch {
            // A malformed theme cannot affect candidate selection.
        }
    }

    _style(actor, style) {
        this._styles.set(actor, actor.style);
        actor.set_style(style);
    }

    _decorate(count, selected, cursorVisible) {
        const theme = this._theme;
        const text = color(theme.text, '#202020');
        const secondary = color(theme.secondary, '#666666');
        const background = color(theme.background, '#f5f5f5');
        const border = color(theme.border, '#bdbdbd');
        const selection = color(theme.selectionColor, '#356bc5');
        const selectedText = color(theme.selectionText, '#ffffff');
        const radius = length(theme.radius, 12, 48);
        const padding = length(theme.padding, 8, 36);
        const size = length(theme.fontSize, 15, 48);
        const family = typeof theme.fontFamily === 'string' && /^[\p{L}\p{N}_ -]{1,64}$/u.test(theme.fontFamily)
            ? 'font-family: "' + theme.fontFamily + '";' : '';
        this._style(this._popup, `-arrow-background-color: ${background}; -arrow-border-color: ${border};
            -arrow-border-radius: ${radius}px; -arrow-border-width: 1px;`);
        const content = this._popup.bin.get_child();
        this._style(content, 'background-color: transparent; border-width: 0; padding: 0; box-shadow: none;');
        this._style(this._area, `color: ${text}; font-size: ${size}px; padding: ${padding}px; ${family}`);

        for (let index = 0; index < count; index++) {
            const row = this._area._candidateBoxes[index];
            const number = row?._indexLabel;
            const candidate = row?._candidateLabel;
            if (!number || !candidate)
                continue;
            this._labels.set(row, [number.visible, candidate.text]);
            number.visible = theme.showNumbers !== false;
            const current = cursorVisible && index === selected;
            const foreground = current && theme.selection !== 'bar' ? selectedText : text;
            const [value, ...notes] = candidate.text.split('  ');
            if (theme.showNotes === false || theme.layout === 'horizontal')
                candidate.text = value;
            else if (notes.length) {
                candidate.text = value;
                const note = new St.Label({text: notes.join('  '),
                    style: `color: ${current ? foreground : secondary}; font-size: ${Math.round(size * 0.85)}px; padding-left: 8px;`});
                row.add_child(note);
                this._labels.get(row).push(note);
            }
            let accent = '';
            if (current) {
                if (theme.selection === 'underline')
                    accent = `border-bottom: 2px solid ${selection};`;
                else if (theme.selection === 'bar')
                    accent = `border-left: 3px solid ${selection};`;
                else
                    accent = `background-color: ${selection};`;
            }
            this._style(row, `padding: 3px 6px; border-radius: ${Math.round(radius / 2)}px;
                background-color: transparent; color: ${foreground}; ${accent}`);
            this._style(candidate, `color: ${foreground};`);
            this._style(number, `color: ${current ? foreground : secondary};`);
        }

        if (count && (theme.showHint || (theme.showTools !== false && this._actions))) {
            this._toolbar = new St.BoxLayout({style: 'spacing: 6px; padding: 4px 8px;'});
            content.add_child(this._toolbar);
            if (theme.showTools !== false) {
                for (const [mask, action, label] of segmentActions) {
                    if (!(this._actions & mask))
                        continue;
                    const button = new St.Button({label, style_class: 'button',
                        accessible_name: label, can_focus: false});
                    button.connect('clicked', () => {
                        if (this._active())
                            this._manager.activateProperty('maimusi.segment.' + action, 0);
                    });
                    this._toolbar.add_child(button);
                }
            }
            if (theme.showHint)
                this._toolbar.add_child(new St.Label({text: '↑↓ 후보 · Enter 확정',
                    style: `color: ${text};`}));
        }
    }

    _restore() {
        this._toolbar?.destroy();
        this._toolbar = null;
        for (const [row, [visible, text, note]] of this._labels) {
            row._indexLabel.visible = visible;
            row._candidateLabel.text = text;
            note?.destroy();
        }
        this._labels.clear();
        for (const [actor, style] of this._styles)
            actor.set_style(style);
        this._styles.clear();
    }

    disable() {
        if (!this._setCandidates)
            return;
        this._restore();
        this._area.setCandidates = this._setCandidates;
        this._area.setOrientation = this._setOrientation;
        this._setCandidates = null;
        for (const id of this._connections)
            this._manager.disconnect(id);
        this._connections = [];
    }
}
