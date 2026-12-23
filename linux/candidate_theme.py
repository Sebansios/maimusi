"""Candidate appearance shared by the X11 window, the GNOME extension and the settings preview. No GTK here:
on Wayland the engine only needs the values."""
import re

BASE = dict(background='#f5f5f5', border='#bdbdbd', text='#202020', secondary='#666666',
            selectionColor='#356bc5', selectionText='#ffffff', fontFamily='Noto Sans CJK KR', fontSize=15,
            padding=8, radius=12, layout='vertical', selection='fill', showNumbers=True,
            showNotes=True, showTools=True, showHint=False)
PRESETS = {
    'glass': dict(radius=18, fontSize=16, padding=10),
    'lacquer': dict(radius=12, fontSize=15, padding=8, background='#120c0af7', border='#2e201a', text='#e8dac2', secondary='#8e7a68', selectionColor='#b5462f', selectionText='#fff4e6'),
    'hanji': dict(radius=0, fontSize=16, padding=10, background='#f4efe3', border='#d6cdb8', text='#2b2a26', secondary='#8c8475', selectionColor='#2f4f4a', selectionText='#2f4f4a', fontFamily='Noto Serif CJK KR', selection='underline'),
    'ink': dict(radius=8, fontSize=15, padding=6, background='#ffffff', border='#00000024', text='#1a1a1a', secondary='#8a8a8a', selectionColor='#1a1a1a'),
    'celadon': dict(radius=16, fontSize=15, padding=9, background='#dce8e2f7', border='#b9cec4', text='#1f3532', secondary='#5e7a72', selectionColor='#2f4f4a', selectionText='#f4f1e8'),
    'strip': dict(radius=10, padding=6, layout='horizontal', showNotes=False, showTools=False),
    'quiet': dict(radius=10, padding=6, selection='bar', showNumbers=False, showTools=False),
    'classic': dict(radius=6, showHint=True, padding=4, fontFamily=None),
}

def theme_for(settings):
    preset = settings.get('candidatePreset', 'glass')
    theme = dict(BASE)
    theme.update(PRESETS.get(preset, {}))
    custom = settings.get('candidateTheme')
    if preset == 'custom' and isinstance(custom, dict):
        theme.update({k: v for k, v in custom.items() if k in BASE and (v is not None or k == 'fontFamily')})
        if custom.get('corner') == 'square':
            theme['radius'] = 0
    for key in ('background', 'border', 'text', 'secondary', 'selectionColor', 'selectionText'):
        value = theme.get(key)
        if not isinstance(value, str) or not re.fullmatch(r'#[0-9a-fA-F]{6}([0-9a-fA-F]{2})?', value):
            theme[key] = BASE[key]
        else:
            theme[key] = value[:7]
    font = theme.get('fontFamily')
    if font is not None and (not isinstance(font, str) or not re.fullmatch(r'[\w \-]{1,64}', font)):
        theme['fontFamily'] = BASE['fontFamily']
    for key, low, high in [('fontSize', 10, 36), ('padding', 0, 24), ('radius', 0, 30)]:
        value = theme.get(key)
        theme[key] = max(low, min(high, value)) if type(value) in (int, float) else BASE[key]
    scale = {'normal': 1, 'large': 1.25, 'xlarge': 1.5}.get(settings.get('candidateTextSize'), 1)
    theme['fontSize'] = round(theme['fontSize'] * scale)
    theme['padding'] = round(theme['padding'] * scale)
    theme['radius'] = round(theme['radius'] * scale)
    return theme
