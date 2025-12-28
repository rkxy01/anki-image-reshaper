import os
import json
import re
from aqt import mw, gui_hooks
from aqt.editor import Editor, EditorWebView
from aqt.qt import *
from aqt.utils import showInfo, tooltip
from anki.hooks import addHook

try:
    from bs4 import BeautifulSoup
    BS4_AVAILABLE = True
except ImportError:
    BS4_AVAILABLE = False

config_path = os.path.join(os.path.dirname(__file__), "config.json")

def load_config():
    if os.path.exists(config_path):
        with open(config_path, "r", encoding="utf-8") as f:
            return json.load(f)
    return {}

config = load_config()

STRATEGIES = config.get("strategies", {
    "Standard": {"max_width": 500, "alignment": "center"}
})
DECK_DEFAULTS = config.get("deck_defaults", {})
DEFAULT_STRATEGY = config.get("default_strategy", "Standard")
RESIZE_ON_PASTE = config.get("resize_on_paste", True)

# Track current strategy for each editor instance
editor_strategies = {}

# ============================================================
# Image Resizing via HTML/CSS (using BeautifulSoup)
# For manual "Apply" button and automated paste handling
# ============================================================

def build_style_string(max_width, min_width, alignment):
    """
    Builds the CSS style string based on the given parameters.
    
    If both max_width and min_width are None (Full Width mode),
    returns an empty string to clear existing styles and restore original size.
    """
    # Full Width mode: no size constraints, clear existing styles
    if max_width is None and min_width is None:
        return ""
    
    styles = []
    styles.append("display: block")
    styles.append("height: auto")
    
    if max_width is not None:
        styles.append(f"max-width: {max_width}px")
    if min_width is not None:
        styles.append(f"min-width: {min_width}px")
        if max_width == min_width:
            styles.append(f"width: {min_width}px")
    
    if alignment == "center":
        styles.append("margin-left: auto")
        styles.append("margin-right: auto")
    elif alignment == "right":
        styles.append("margin-left: auto")
        styles.append("margin-right: 0")
    else:  # left
        styles.append("margin-left: 0")
        styles.append("margin-right: auto")
    
    return "; ".join(styles)

def update_img_style(img_tag, style_string, clear_size=False):
    """
    Updates the style attribute of an img tag.
    
    Args:
        img_tag: BeautifulSoup img tag element
        style_string: New CSS style string to apply
        clear_size: If True, removes size-related properties (for Full Width mode)
    """
    reshaper_props = ['display', 'height', 'max-width', 'min-width', 'width', 'margin-left', 'margin-right']
    
    existing_style = img_tag.get('style', '')
    
    if existing_style:
        parts = [p.strip() for p in existing_style.split(';') if p.strip()]
        filtered = []
        for part in parts:
            prop_name = part.split(':')[0].strip().lower()
            if prop_name not in reshaper_props:
                filtered.append(part)
        remaining = '; '.join(filtered)
        if style_string:
            if remaining and not remaining.endswith(';'):
                remaining += '; '
            new_style = remaining + style_string
        else:
            new_style = remaining
    else:
        new_style = style_string
    
    if new_style:
        img_tag['style'] = new_style
    elif 'style' in img_tag.attrs:
        del img_tag['style']

def scale_images_in_html(html: str, max_width, min_width, alignment) -> str:
    """
    Applies styles to all <img> tags in the given HTML string.
    """
    if not BS4_AVAILABLE:
        return html
    
    soup = BeautifulSoup(html, 'html.parser')
    imgs = soup.find_all('img')
    
    if not imgs:
        return html
    
    style_string = build_style_string(max_width, min_width, alignment)
    
    for img in imgs:
        if img.get('class') and 'icon' in img.get('class', []):
            continue
        update_img_style(img, style_string)
    
    return str(soup)

def apply_strategy_to_field(editor: Editor, strategy_name: str = None, show_tooltip: bool = True):
    """
    Applies the strategy to all images in the current field.
    """
    if not BS4_AVAILABLE:
        if show_tooltip:
            tooltip("BeautifulSoup is not installed. This feature is unavailable.")
        return False
    
    if strategy_name is None:
        strategy_name = editor_strategies.get(id(editor), DEFAULT_STRATEGY)
    
    strat = STRATEGIES.get(strategy_name)
    if not strat:
        if show_tooltip:
            tooltip(f"Strategy '{strategy_name}' not found.")
        return False
    
    current_field = editor.currentField
    current_note = editor.note
    
    if current_field is None:
        if show_tooltip:
            tooltip("Please select a field.")
        return False
    
    if current_note is None:
        if show_tooltip:
            tooltip("No note selected.")
        return False
    
    field_html = current_note.fields[current_field]
    
    if '<img' not in field_html.lower():
        if show_tooltip:
            tooltip("No images in this field.")
        return False
    
    max_w = strat.get("max_width")
    min_w = strat.get("min_width")
    align = strat.get("alignment", "center")
    
    new_html = scale_images_in_html(field_html, max_w, min_w, align)
    
    if new_html == field_html:
        if show_tooltip:
            tooltip("No changes made.")
        return False
    
    current_note.fields[current_field] = new_html
    
    if not editor.addMode:
        current_note.flush()
    
    editor.loadNoteKeepingFocus()
    
    if show_tooltip:
        tooltip(f"Applied '{strategy_name}' style to images.")
    return True

# ============================================================
# Automatic Resizing on Paste/Drop
# ============================================================

def get_current_strategy_for_editor(editor_web_view: EditorWebView):
    """Retrieves the current strategy for the editor."""
    editor = editor_web_view.editor
    strategy_name = editor_strategies.get(id(editor), DEFAULT_STRATEGY)
    return STRATEGIES.get(strategy_name)

def contains_image(mime: QMimeData) -> bool:
    """Checks if the MIME data contains an image."""
    if mime.hasImage() and mime.imageData() is not None:
        return True
    if mime.hasUrls():
        for url in mime.urls():
            url_str = url.toString().lower()
            if url_str.startswith("file://"):
                for ext in ['.jpg', '.jpeg', '.png', '.gif', '.webp', '.bmp', '.tiff']:
                    if url_str.endswith(ext):
                        return True
    return False

def on_editor_will_process_mime(
    mime: QMimeData, 
    editor_web_view: EditorWebView, 
    internal: bool, 
    extended: bool, 
    drop_event: bool
) -> QMimeData:
    """
    Hook called just before paste/drop is processed.
    Schedules a CSS update to resize images non-destructively.
    """
    if not RESIZE_ON_PASTE:
        return mime
    
    if not contains_image(mime):
        return mime
    
    strat = get_current_strategy_for_editor(editor_web_view)
    if not strat:
        return mime
    
    # Schedule CSS application after paste completes
    editor = editor_web_view.editor
    strategy_name = editor_strategies.get(id(editor), DEFAULT_STRATEGY)
    
    def apply_css_after_paste():
        """Applies CSS styles after the paste is completed and field is synced."""
        def do_apply():
            if editor.note is None:
                return
            # Apply to all fields containing images
            strat = STRATEGIES.get(strategy_name)
            if not strat:
                return
            max_w = strat.get("max_width")
            min_w = strat.get("min_width")
            align = strat.get("alignment", "center")
            
            changed = False
            for i, field_html in enumerate(editor.note.fields):
                # Simple check to avoid parsing fields without images
                if '<img' in field_html.lower():
                    new_html = scale_images_in_html(field_html, max_w, min_w, align)
                    if new_html != field_html:
                        editor.note.fields[i] = new_html
                        changed = True
            
            if changed:
                if not editor.addMode:
                    editor.note.flush()
                editor.loadNoteKeepingFocus()
        
        # Save first (to sync WebView to Note), then apply CSS
        editor.saveNow(do_apply)
    
    # Use a small delay to ensure paste operation finishes first
    QTimer.singleShot(200, apply_css_after_paste)
    
    # Note: We do NOT resize the actual image pixels here.
    # This ensures we can revert to "Full Width" later by just removing the CSS.
    
    return mime

# ============================================================
# Hook Handlers
# ============================================================

def on_editor_init(editor: Editor):
    """Initializes strategy tracking for the editor."""
    current_strat = DEFAULT_STRATEGY
    editor_strategies[id(editor)] = current_strat

def get_current_strategy_name(editor: Editor) -> str:
    """Returns the name of the current strategy for the editor."""
    return editor_strategies.get(id(editor), DEFAULT_STRATEGY)


def on_strategy_action(editor: Editor, strategy_name: str):
    """
    Called when a strategy is selected from the menu.
    Updates the tracked strategy but does NOT apply formatting immediately.
    """
    editor_strategies[id(editor)] = strategy_name
    tooltip(f"Strategy set to '{strategy_name}'.")
    # Update button label/tooltip if applicable
    if hasattr(editor, 'reshaper_btn_update'):
        editor.reshaper_btn_update()

def on_img_format_btn(editor: Editor):
    """Called when the format button is clicked. Applies the current strategy."""
    strategy_name = get_current_strategy_name(editor)
    apply_strategy_to_field(editor, strategy_name)

# ============================================================
# UI Components
# ============================================================

class StrategySelectionDialog(QDialog):
    """
    Dialog for selecting a resizing strategy.
    """
    def __init__(self, parent=None, strategies=None, current_strategy=None):
        super().__init__(parent)
        self.setWindowTitle("Select Image Format Strategy")
        self.strategies = strategies or {}
        self.selected_strategy = current_strategy
        self.initUI()

    def initUI(self):
        layout = QVBoxLayout()

        label = QLabel("Select a strategy:")
        layout.addWidget(label)

        self.list_widget = QListWidget()
        for strategy in self.strategies.keys():
            self.list_widget.addItem(strategy)
        
        # Select current strategy
        if self.selected_strategy:
            items = self.list_widget.findItems(self.selected_strategy, Qt.MatchFlag.MatchExactly)
            if items:
                self.list_widget.setCurrentItem(items[0])
        
        layout.addWidget(self.list_widget)

        button_box = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        button_box.accepted.connect(self.accept)
        button_box.rejected.connect(self.reject)
        layout.addWidget(button_box)

        self.setLayout(layout)

    def accept(self):
        selected_items = self.list_widget.selectedItems()
        if selected_items:
            self.selected_strategy = selected_items[0].text()
        super().accept()

def on_img_format_dropdown(editor: Editor):
    """
    Called when the dropdown (button) is clicked.
    Opens the strategy selection dialog and updates settings.
    """
    current_strategy = get_current_strategy_name(editor)
    
    dialog = StrategySelectionDialog(editor.widget, STRATEGIES, current_strategy)
    if dialog.exec():
        new_strategy = dialog.selected_strategy
        if new_strategy:
            on_strategy_action(editor, new_strategy)

# Track last loaded note ID to prevent unwanted strategy resets
editor_last_note_ids = {}

def setup_editor_buttons_revised(buttons, editor):
    """Adds image format related buttons to the editor toolbar."""
    
    # We use a static label for the dropdown button
    static_label = "Select Img Format"
    
    def update_dropdown_tooltip():
        """Updates only the button tooltip (label remains static)."""
        current_strat = get_current_strategy_name(editor)
        new_tip = f"Select image sizing strategy (Current: {current_strat})\nAutomatically applied on drag & drop"
        
        # Locate and update the button
        found = False
        
        # 1. Search existing layouts
        layouts = []
        if hasattr(editor, "iconsBox") and editor.iconsBox and editor.iconsBox.layout():
            layouts.append(editor.iconsBox.layout())
        if hasattr(editor, "buttonLayout") and editor.buttonLayout:
            layouts.append(editor.buttonLayout)
            
        for layout in layouts:
            for i in range(layout.count()):
                item = layout.itemAt(i)
                if not item: continue
                widget = item.widget()
                if widget and isinstance(widget, QAbstractButton):
                    if widget.text() == static_label:
                         widget.setToolTip(new_tip)
                         found = True
                         break
            if found: break
        
        # 2. Search children (fallback)
        if not found:
            all_buttons = editor.widget.findChildren(QAbstractButton)
            for btn in all_buttons:
                if btn.text() == static_label:
                    btn.setToolTip(new_tip)
                    found = True
                    break
    
    editor.reshaper_btn_update = update_dropdown_tooltip

    # Strategy Selection Button
    dropdown_btn = editor.addButton(
        icon=None,
        cmd="imgFormatDropdown",
        func=lambda e=editor: on_img_format_dropdown(e),
        tip="Select image sizing strategy\nAutomatically applied on drag & drop",
        label=static_label,
    )
    buttons.append(dropdown_btn)
    
    # Format Application Button
    fmt_btn = editor.addButton(
        icon=None,
        cmd="imgFormatApply",
        func=lambda e=editor: on_img_format_btn(e),
        tip="Apply current strategy to images in field",
        label="Apply",
    )
    buttons.append(fmt_btn)
    
    return buttons

def on_note_load(editor):
    """Called when an editor note is loaded."""
    try:
        note = editor.note
        if not note:
            return
            
        # Do not reset strategy if reloading the same note
        last_nid = editor_last_note_ids.get(id(editor))
        current_nid = note.id
        
        # Reset to default only if note ID changed (or if it's a new note 0 -> 0 case handled via check)
        should_reset = (last_nid != current_nid) or (current_nid == 0 and last_nid != 0)
        
        # Also reset on initial load for this editor instance
        if id(editor) not in editor_last_note_ids:
            should_reset = True
            
        if should_reset:
            did = note.model()['did']
            deck = mw.col.decks.get(did)
            if deck:
                deck_name = deck['name']
                default_strat = DECK_DEFAULTS.get(deck_name, DEFAULT_STRATEGY)
                if default_strat in STRATEGIES:
                    editor_strategies[id(editor)] = default_strat
        
        editor_last_note_ids[id(editor)] = current_nid

        # Ensure UI is updated
        if hasattr(editor, 'reshaper_btn_update'):
            editor.reshaper_btn_update()
            
    except Exception:
        pass

# Register hooks
addHook("editor_did_init", on_editor_init)
addHook("setupEditorButtons", setup_editor_buttons_revised)
addHook("loadNote", on_note_load)

# Register paste/drop processing hook
try:
    gui_hooks.editor_will_process_mime.append(on_editor_will_process_mime)
except AttributeError:
    pass

