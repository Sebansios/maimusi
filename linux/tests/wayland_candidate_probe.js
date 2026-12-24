// Installed only in the smoke test's isolated XDG directory.
import GLib from 'gi://GLib';
import Gio from 'gi://Gio';
import Shell from 'gi://Shell';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import {getInputSourceManager} from 'resource:///org/gnome/shell/ui/status/keyboard.js';
import CandidateExtension from './implementation.js';

export default class CandidateProbe extends CandidateExtension {
    enable() {
        super.enable();
        // What the user sees in the top bar and in the notification, for wayland_input.py.
        this._state = GLib.timeout_add(GLib.PRIORITY_DEFAULT, 150, () => {
            const notices = Main.messageTray.getSources().flatMap(source => source.notifications);
            const index = getInputSourceManager().currentSource?.index;
            const label = Main.panel.statusArea.keyboard._indicatorLabels[index];
            GLib.file_set_contents(GLib.getenv('TEST_SHELL_STATE'), JSON.stringify({
                indicator: label?.text ?? null,
                notices: notices.map(notice => ({title: notice.title, body: notice.body,
                    actions: notice.actions.map(action => action.label)})),
            }));
            const press = Gio.File.new_for_path(GLib.getenv('TEST_SHELL_STATE') + '.press');
            if (press.query_exists(null)) {
                const wanted = new TextDecoder().decode(press.load_contents(null)[1]);
                press.delete(null);
                notices.flatMap(notice => notice.actions).find(action => action.label === wanted)?.activate();
            }
            const shot = Gio.File.new_for_path(GLib.getenv('TEST_SHELL_STATE') + '.shot');
            if (shot.query_exists(null)) {
                const target = new TextDecoder().decode(shot.load_contents(null)[1]);
                shot.delete(null);
                this._capture(target).catch(logError);
            }
            return GLib.SOURCE_CONTINUE;
        });
    }

    disable() {
        GLib.source_remove(this._state);
        super.disable();
    }

    _decorate(count, selected, cursorVisible) {
        super._decorate(count, selected, cursorVisible);
        if (!cursorVisible || selected < 0 || selected >= count)
            return;
        const row = this._area._candidateBoxes[selected];
        GLib.file_set_contents(GLib.getenv('TEST_CANDIDATE_RESULT'), JSON.stringify({
            label: row._candidateLabel.text,
            style: this._popup.get_style(),
            selectedStyle: row.get_style(),
            actions: this._toolbar?.get_children().map(button => button.label).filter(Boolean) ?? [],
        }));
        if (row._candidateLabel.text === '學校' && !this._captured) {
            this._captured = true;
            GLib.timeout_add(GLib.PRIORITY_DEFAULT, 250, () => {
                this._capture(GLib.getenv('TEST_CANDIDATE_SCREENSHOT')).catch(logError);
                return GLib.SOURCE_REMOVE;
            });
        }
    }

    async _capture(path) {
        // 다 쓴 뒤에 이름을 바꿔, 시험이 쓰다 만 PNG를 읽지 않게 한다.
        const target = Gio.File.new_for_path(path);
        const file = Gio.File.new_for_path(`${target.get_path()}.part`);
        const stream = file.replace(null, false, Gio.FileCreateFlags.PRIVATE, null);
        try {
            const screenshot = new Shell.Screenshot();
            await screenshot.screenshot(false, stream);
        } finally {
            stream.close(null);
        }
        file.move(target, Gio.FileCopyFlags.OVERWRITE, null, null);
    }
}
