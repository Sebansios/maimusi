// Installed only in the smoke test's isolated XDG directory.
import GLib from 'gi://GLib';
import Gio from 'gi://Gio';
import Shell from 'gi://Shell';
import CandidateExtension from './implementation.js';

export default class CandidateProbe extends CandidateExtension {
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
                this._capture().catch(logError);
                return GLib.SOURCE_REMOVE;
            });
        }
    }

    async _capture() {
        // 다 쓴 뒤에 이름을 바꿔, 시험이 쓰다 만 PNG를 읽지 않게 한다.
        const target = Gio.File.new_for_path(GLib.getenv('TEST_CANDIDATE_SCREENSHOT'));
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
