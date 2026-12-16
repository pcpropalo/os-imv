#!/usr/bin/env python3
# os-imv — image viewer v26.12-alpha
# https://github.com/pcpropalo/os-imv
# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: 2026 pcpropalo
# Developed with AI tools
# deps: gtk3 pango python-cairo python-gobject python-pillow python-psutil gdk-pixbuf2
# optional: librsvg libwebp libavif libheif libjxl openjpeg2 openexr nconvert
# Usage: ./os-imv.py /path/image-dir or /path/image-dir/file


import gi
import os
import sys
import subprocess
import shutil
import psutil
from collections import OrderedDict
from functools import partial
gi.require_version('Gtk', '3.0')
gi.require_version('GdkPixbuf', '2.0')
gi.require_version('Gdk', '3.0')
gi.require_version('PangoCairo', '1.0')
from gi.repository import Gtk, Gdk, GdkPixbuf, Gio, GLib, PangoCairo
from PIL import Image, ExifTags, ImageOps
from datetime import datetime
import time

# ══════════════════════════════════════════════════════════════════
#  CONFIGURATION — tweak values here without touching the viewer body
# ══════════════════════════════════════════════════════════════════

APP_TITLE = 'os-imv'
ICON_NAME = 'gwenview'

SUPPORTED_EXTS = (
    '.jpg', '.jpeg', '.jpe', '.jfif', '.png', '.apng', '.bmp', '.dib',
    '.gif', '.ico', '.cur', '.tiff', '.tif', '.webp', '.avif', '.avifs',
    '.heic', '.heif', '.jxl', '.jp2', '.j2k', '.j2c', '.jpc', '.jpx', '.jpf',
    '.qoi', '.exr', '.psd', '.dds', '.icns', '.sgi', '.msp',
    '.tga', '.pcx', '.xpm', '.xbm', '.svg', '.svgz',
    '.ppm', '.pgm', '.pbm', '.pnm',
)

OPEN_DIALOG_EXTS = SUPPORTED_EXTS

# -- Thumbnails and gallery cache ----------------------------------------
THUMB_WIDTH = 160
THUMB_HEIGHT = 120
THUMB_PADDING = 20
THUMB_CELL_WIDTH = THUMB_WIDTH + THUMB_PADDING
THUMB_CELL_HEIGHT = THUMB_HEIGHT + THUMB_PADDING
CACHE_BUFFER_ITEMS = 100        # thumbnail buffer on each side of the current one
CACHE_MAX_ITEMS = 300           # cache capacity ceiling

# -- Gallery ---------------------------------------------------------
GALLERY_MIN_COLUMNS = 1
GALLERY_MAX_COLUMNS = 30
GALLERY_VISIBLE_ROWS_FACTOR = 30 # loaded screens of rows on each side of the current thumbnail
GALLERY_SCROLL_STEP_FACTOR = 30  # scroll pixels = adjustment step * factor

# -- Zoom and rendering -------------------------------------------------
ZOOM_FIT = 0
ZOOM_MIN = 0.05
ZOOM_MAX = 10.0
ZOOM_STEP = 1.15
ZOOM_STEP_MID = 1.1
ZOOM_STEP_HIGH = 1.05
ZOOM_TOUCHPAD_STEP = 1.4        # zoom step for touchpad
ZOOM_TOUCHPAD_UNIT = 1.0        # smooth-scroll deltas per step
PINCH_APPLY_MS = 50             # at most one image recompute per pinch
PINCH_ZOOM_DEADBAND = 0.02      # below 2% — do not recompute the frame
TOUCHPAD_NAME_HINTS = ('touchpad', 'trackpad', 'synaptics', 'elan', 'k400')
ZOOM_MID_AT = 2.0
ZOOM_HIGH_AT = 4.0
INTERP_NEAREST_AT = 2.0
MAX_SCALED_PIXELS = 16000000
MAX_ANIM_PIXELS = 4000000
MEMORY_BASE_PIXELS = 50000000
MEMORY_FACTOR_MIN = 0.5
MEMORY_FACTOR_MAX = 8.0
SCREEN_FACTOR_MIN = 1.0
SCREEN_FACTOR_MAX = 4.0
SCREEN_FACTOR_POW = 0.3
SVG_RENDER_SIZE = 1024

# -- Window and interface ------------------------------------------------
WINDOW_SIZE_FRACTION = 0.8
OVERLAY_MARGIN_START = 200
CROP_BUTTONS_MARGIN_BOTTOM = 40
SAVE_BUTTONS_MARGIN_BOTTOM = 60
CROP_HANDLE_SIZE = 12
CROP_MIN_SIZE = 20
CROP_INSET_DIVISOR = 10
PROPERTIES_MIN_WIDTH = 400
PROPERTIES_MIN_HEIGHT = 400
PROPERTIES_MAX_HEIGHT = 1200
SCROLL_EDGE_MARGIN = 0.1
TOUCH_SWIPE_THRESHOLD = 50
TOUCH_TAP_MAX_MOVE = 20         # tap: max finger displacement
TOUCH_TAP_MAX_MS = 400          # tap: max touch duration
TOUCH_DOUBLE_TAP_MS = 400       # double tap: pause between touches
TOUCH_DOUBLE_TAP_DIST = 40      # double tap: touch-point spread

# -- Timings --------------------------------------------------------
KEY_REPEAT_INTERVAL_MS = 300
DIR_MONITOR_DEBOUNCE_MS = 500
TOOLTIP_AUTOHIDE_MS = 2000
ANIMATION_FALLBACK_DELAY_MS = 100
RESIZE_DEBOUNCE_MS = 150

# -- Slideshow -------------------------------------------------------
SLIDESHOW_INTERVAL_MS = 3000

# -- Editing --------------------------------------------------
NCONVERT_BIN = 'nconvert'
NCONVERT_ARGS = ('-autocontrast', '-autolevels', '-overwrite')
CORRECTION_SUFFIX = '_corr'
CORRECTABLE_EXTS = ('.jpg', '.jpeg', '.png')
ROTATION_UNSUPPORTED_EXTS = ('.svg', '.svgz', '.tif', '.tiff', '.gif')
SAVE_QUALITY = 92
SAVE_WEBP_METHOD = 6
SAVE_FORMATS = {'JPEG': 'jpg', 'PNG': 'png', 'BMP': 'bmp', 'TIFF': 'tiff',
                'TIF': 'tif', 'WEBP': 'webp', 'GIF': 'gif', 'ICO': 'ico',
                'PPM': 'ppm', 'SVG': 'svg', 'AVIF': 'avif',
                'JPEG 2000': 'jp2', 'QOI': 'qoi', 'TGA': 'tga',
                'PCX': 'pcx', 'XBM': 'xbm', 'ICNS': 'icns',
                'DDS': 'dds', 'SGI': 'sgi', 'MSP': 'msp'}
SAVE_EXT_ALIASES = {'jpeg': 'jpg', 'jpe': 'jpg', 'jfif': 'jpg',
                    'apng': 'png', 'dib': 'bmp', 'cur': 'ico', 'avifs': 'avif',
                    'j2k': 'jp2', 'j2c': 'jp2', 'jpc': 'jp2',
                    'jpx': 'jp2', 'jpf': 'jp2'}
SAVE_MODE_COMPAT = {
    'png': ('1', 'L', 'LA', 'P', 'RGB', 'RGBA', 'I', 'I;16'),
    'bmp': ('1', 'L', 'P', 'RGB', 'RGBA'),
    'ico': ('1', 'L', 'P', 'RGB', 'RGBA'),
    'ppm': ('1', 'L', 'RGB'),
    'gif': ('1', 'L', 'P', 'RGB', 'RGBA'),
    'jp2': ('1', 'L', 'RGB', 'RGBA', 'CMYK'),
    'qoi': ('RGB', 'RGBA'),
    'dds': ('RGB', 'RGBA'),
    'sgi': ('RGB', 'RGBA'),
    'tga': ('1', 'L', 'P', 'RGB', 'RGBA'),
    'icns': ('1', 'L', 'P', 'RGB', 'RGBA'),
    'pcx': ('1', 'L', 'P', 'RGB'),
}

# File operations — overwrite dialog response codes
OP_REPLACE = 0
OP_REPLACE_ALL = 1
OP_SKIP = 2
OP_SKIP_ALL = 3
OP_CANCEL = -1

# ══════════════════════════════════════════════════════════════════
#  TOP-LEVEL UTILITIES — pure, no access to viewer state
# ══════════════════════════════════════════════════════════════════

def is_image_ext(path):
    return os.path.splitext(path)[1].lower() in SUPPORTED_EXTS


def format_filesize(num_bytes):
    if num_bytes < 1024:
        return f"{num_bytes} B"
    if num_bytes < 1024 * 1024:
        return f"{num_bytes // 1024} KB"
    return f"{num_bytes / (1024 * 1024):.1f} MB"


def fit_scale(img_w, img_h, panel_w, panel_h, allow_upscale=False):
    if img_w <= 0 or img_h <= 0 or panel_w <= 0 or panel_h <= 0:
        return 1.0
    scale = min(panel_w / img_w, panel_h / img_h)
    return scale if allow_upscale else min(scale, 1.0)


def gallery_cache_capacity(panel_w, panel_h, min_cols=1, max_cols=GALLERY_MAX_COLUMNS):
    cols = max(min_cols, min(max_cols, panel_w // THUMB_CELL_WIDTH)) if panel_w > 0 else min_cols
    rows = max(1, panel_h // THUMB_CELL_HEIGHT) if panel_h > 0 else 1
    base = cols * rows
    return int(min(CACHE_MAX_ITEMS, base + 2 * CACHE_BUFFER_ITEMS))


class ThumbCache:
    """In-memory thumbnail cache — a sliding window around the current thumbnail.
    Capacity = visible panel + a buffer on each side; when the center changes, far
    indexes are evicted and near ones loaded. Key is (path, mtime, size):
    sorting and renaming do not break hits, and a file change on disk
    self-invalidates the thumbnail. Nothing is written to disk."""

    def __init__(self, capacity, center=0):
        self._by_key = OrderedDict()
        self._by_index = {}
        self.capacity = max(1, capacity)
        self.center = center

    def set_capacity(self, capacity):
        self.capacity = max(1, capacity)
        self.evict_outside_window()

    def set_center(self, center):
        self.center = center
        self.evict_outside_window()

    def get(self, index, path):
        key = self._by_index.get(index)
        if key is None:
            return None
        if key[0] != path or key[1:] != self.stat_triple(path):
            self._by_key.pop(key, None)
            self._by_index.pop(index, None)
            return None
        return self._by_key.get(key)

    def put(self, index, path, pixbuf):
        key = (path, ) + self.stat_triple(path)
        old = self._by_index.get(index)
        if old is not None and old != key:
            self._by_key.pop(old, None)
        self._by_key[key] = pixbuf
        self._by_index[index] = key
        self.evict_outside_window()

    def invalidate_path(self, path):
        for key in [k for k in self._by_key if k[0] == path]:
            del self._by_key[key]
            self.forget_key(key)

    def reindex(self, paths_by_index):
        old = self._by_index
        self._by_index = {}
        used = set()
        for index, path in enumerate(paths_by_index):
            for prev_index, key in old.items():
                if key[0] == path and key not in used:
                    self._by_index[index] = key
                    used.add(key)
                    break
        self.evict_outside_window()

    def clear(self):
        self._by_key.clear()
        self._by_index.clear()

    def forget_key(self, key):
        for idx, k in list(self._by_index.items()):
            if k == key:
                del self._by_index[idx]

    def evict_outside_window(self):
        if not self._by_index:
            return
        half = self.capacity // 2
        front = max(0, self.center - half)
        back = self.center + half
        for index in [i for i in self._by_index if i < front or i > back]:
            key = self._by_index.pop(index, None)
            if key is not None:
                self._by_key.pop(key, None)
        while len(self._by_key) > self.capacity:
            idx, key = max(self._by_index.items(), key=lambda kv: abs(kv[0] - self.center))
            del self._by_index[idx]
            del self._by_key[key]

    @staticmethod
    def stat_triple(path):
        try:
            st = os.stat(path)
            return (st.st_mtime_ns, st.st_size)
        except OSError:
            return (None, None)


class OSImageViewer:
    def __init__(self):
        PangoCairo.font_map_get_default()
        self.window = Gtk.Window(title=APP_TITLE)
        self.window.set_icon_name(ICON_NAME)
        self.window.connect('destroy', self.on_window_destroy)
        self.window.connect('key-press-event', self.on_key_press)
        self.window.connect('key-release-event', self.on_key_release)
        self.window.connect('configure-event', self.on_window_configure)
        monitor = Gdk.Display.get_default().get_primary_monitor()
        screen_geometry = monitor.get_geometry()
        self.screen_width = screen_geometry.width
        self.screen_height = screen_geometry.height
        self.initial_width = int(self.screen_width * WINDOW_SIZE_FRACTION)
        self.initial_height = int(self.screen_height * WINDOW_SIZE_FRACTION)
        self.window.resize(self.initial_width, self.initial_height)
        self.window.set_position(Gtk.WindowPosition.CENTER)
        self.overlay = Gtk.Overlay()
        self.window.add(self.overlay)
        self.hpaned = Gtk.Paned.new(Gtk.Orientation.HORIZONTAL)
        self.hpaned.set_hexpand(True)
        self.hpaned.set_vexpand(True)
        self.image_panel = Gtk.EventBox()
        self.image_panel.set_hexpand(True)
        self.image_panel.set_vexpand(True)
        self.image_display_image = Gtk.DrawingArea()
        self.image_panel.add(self.image_display_image)
        self.image_display_image.set_halign(Gtk.Align.FILL)
        self.image_display_image.set_valign(Gtk.Align.FILL)
        self.image_display_image.set_hexpand(True)
        self.image_display_image.set_vexpand(True)
        self.image_display_image.connect('draw', self.on_image_draw)
        self.image_panel.connect('button-press-event', self.on_button_press)
        self.image_panel.connect('button-release-event', self.on_button_release)
        self.image_panel.connect('motion-notify-event', self.on_motion_notify)
        self.image_panel.connect('scroll-event', self.on_image_scroll)
        self.image_panel.connect('touch-event', self.on_touch_event)
        self.image_panel.set_events(
            Gdk.EventMask.BUTTON_PRESS_MASK | 
            Gdk.EventMask.BUTTON_RELEASE_MASK | 
            Gdk.EventMask.POINTER_MOTION_MASK | 
            Gdk.EventMask.SCROLL_MASK |
            Gdk.EventMask.TOUCH_MASK
        )
        self.image_panel.drag_dest_set(Gtk.DestDefaults.ALL, [], Gdk.DragAction.COPY)
        self.image_panel.drag_dest_add_uri_targets()
        self.image_panel.connect("drag-data-received", self.on_drag_data_received)
        self.image_panel.drag_source_set(
            Gdk.ModifierType.BUTTON1_MASK,
            [Gtk.TargetEntry.new("text/uri-list", 0, 0)],
            Gdk.DragAction.COPY
        )
        self.image_panel.connect("drag-data-get", self.on_drag_data_get)
        self.hpaned.pack1(self.image_panel, resize=True, shrink=True)
        self.crop_overlay = Gtk.DrawingArea()
        self.crop_overlay.set_hexpand(True)
        self.crop_overlay.set_vexpand(True)
        self.crop_overlay.connect('draw', self.on_crop_overlay_draw)
        self.crop_overlay.set_events(
            Gdk.EventMask.BUTTON_PRESS_MASK | 
            Gdk.EventMask.BUTTON_RELEASE_MASK | 
            Gdk.EventMask.POINTER_MOTION_MASK
        )
        self.crop_overlay.connect('button-press-event', self.on_crop_button_press)
        self.crop_overlay.connect('button-release-event', self.on_crop_button_release)
        self.crop_overlay.connect('motion-notify-event', self.on_crop_motion_notify)
        self.crop_overlay.set_no_show_all(True)
        self.right_panel = Gtk.Box.new(Gtk.Orientation.VERTICAL, 0)
        self.right_panel.set_vexpand(True)
       
        self.gallery_panel = Gtk.FlowBox()
        self.gallery_panel.set_vexpand(True)
        self.gallery_panel.set_valign(Gtk.Align.FILL)
        self.gallery_panel.set_halign(Gtk.Align.FILL)
        self.gallery_panel.set_homogeneous(False)
        self.gallery_panel.set_max_children_per_line(1)       
        self.gallery_panel.set_selection_mode(Gtk.SelectionMode.MULTIPLE)
        self.gallery_panel.set_sort_func(self.sort_gallery_children)
        self.gallery_panel.connect('button-press-event', self.on_gallery_button_press)
        self.gallery_panel.connect('key-press-event', self.on_gallery_key_press)
        self.gallery_panel.connect('size-allocate', self.on_gallery_panel_size_allocate)
        self.gallery_scrolled_window = Gtk.ScrolledWindow()
        self.gallery_scrolled_window.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self.gallery_scrolled_window.add(self.gallery_panel)
        self.gallery_scrolled_window.connect('scroll-event', self.on_scroll_gallery)
        self.gallery_scrolled_window.connect('size-allocate', self.on_gallery_size_changed)
        self.right_panel.pack_start(self.gallery_scrolled_window, True, True, 0)
        self.hpaned.pack2(self.right_panel, resize=False, shrink=True)
        self.crop_button_box = Gtk.Box.new(Gtk.Orientation.HORIZONTAL, 5)
        self.crop_button = Gtk.Button.new_with_label("Crop")
        self.crop_button.connect('clicked', self.apply_crop)
        self.crop_cancel_button = Gtk.Button.new_with_label("Cancel")
        self.crop_cancel_button.connect('clicked', self.cancel_crop)
        self.crop_button_box.pack_start(self.crop_button, False, False, 0)
        self.crop_button_box.pack_start(self.crop_cancel_button, False, False, 0)
        self.crop_button_box.set_halign(Gtk.Align.START)
        self.crop_button_box.set_valign(Gtk.Align.END)
        self.crop_button_box.set_margin_start(OVERLAY_MARGIN_START)
        self.crop_button_box.set_margin_bottom(CROP_BUTTONS_MARGIN_BOTTOM)
        self.save_changes_button_box = Gtk.Box.new(Gtk.Orientation.HORIZONTAL, 5)
        self.save_changes_cancel_button = Gtk.Button.new_with_label("Cancel")
        self.save_changes_cancel_button.connect('clicked', self.cancel_save_changes)
        self.save_changes_save_button = Gtk.Button.new_with_label("Save")
        self.save_changes_save_button.connect('clicked', self.apply_save_changes)
        self.save_changes_button_box.pack_start(self.save_changes_cancel_button, False, False, 0)
        self.save_changes_button_box.pack_start(self.save_changes_save_button, False, False, 0)
        self.save_changes_button_box.set_halign(Gtk.Align.START)
        self.save_changes_button_box.set_valign(Gtk.Align.END)
        self.save_changes_button_box.set_margin_start(OVERLAY_MARGIN_START)
        self.save_changes_button_box.set_margin_bottom(SAVE_BUTTONS_MARGIN_BOTTOM)
        self.overlay.add(self.hpaned)
        self.image_directory = ''
        self.image_file = ''
        if len(sys.argv) > 1:
            path = sys.argv[1]
            if os.path.isdir(path):
                self.image_directory = path
            elif os.path.isfile(path):
                self.image_directory = os.path.dirname(os.path.abspath(path))
                self.image_file = os.path.basename(path)
        else:
            self.image_directory = os.getcwd()
        self.image_paths = []
        self.all_image_paths = []
        self.current_image_index = 0
        self.selected_thumbnail_index = 0
        self._thumbnail_queue = []
        self._thumbnail_queued = set()
        self._thumbnail_loader_id = None
        self._gallery_start = 0
        self._gallery_end = -1
        self._follow_current = True
        self._extend_up_guard = None
        self._extend_down_guard = None
        self._scroll_anchor_index = None
        self._scroll_anchor_y = 0
        self._scroll_anchor_offset = 0
        self._gallery_alloc_size = None
        self._child_by_index = {}
        self.thumb_cache = ThumbCache(gallery_cache_capacity(0, 0))
        self.sort_order = 'name'
        self.reverse_sort = False
        self.current_rotation = 0
        self.zoom_level = 0
        self.offset_x = 0
        self.offset_y = 0
        self.drag_start_x = 0
        self.drag_start_y = 0
        self.dragging = False
        self._pan_mode = False
        self.scaled_pixbuf = None
        self.min_zoom = ZOOM_MIN
        self.max_zoom = ZOOM_MAX
        self._scale_scheduled = False
        self._zoom_limits_cache_key = None
        self._zoom_limits_cache_value = (ZOOM_MIN, ZOOM_MAX)
        self.current_animation = None
        self.animation_iter = None
        self.animation_timeout_id = None
        self.thumbnails_per_row = 1
        self.crop_mode = False
        self.crop_rect = None
        self.drag_start = None
        self.resize_handle = None
        self.handle_size = CROP_HANDLE_SIZE
        self.temp_corrected_file = None
        self.original_file_before_correction = None
        self.pending_save_action = None
        self.last_focused_thumbnail = None
        self.dir_monitor = None
        self._dir_reload_pending = False
        self._resize_timeout = None
        self.key_repeat_timeout_id = None
        self.current_repeat_key = None
        self.touch_start_x = 0
        self.touch_start_y = 0
        self.touch_start_time = 0
        self.touch_state = 0
        self.touch_points = {}
        self.last_tap_time = 0
        self.last_tap_x = 0
        self.last_tap_y = 0
        self.pinching = False
        self.pinch_start_zoom = 0
        self.pinch_start_distance = 0
        self.pinch_target_zoom = None
        self.pinch_target_x = 0
        self.pinch_target_y = 0
        self.pinch_applied_x = 0
        self.pinch_applied_y = 0
        self.pinch_apply_timeout = None
        self.slideshow_active = False
        self.slideshow_paused = False
        self.slideshow_timeout_id = None
        self.last_destination_folder = None
        self.last_open_folder = None
        self.ctrl_pressed = False
        self.shift_pressed = False
        self.load_images_from_directory(self.image_directory)
        if not self.image_paths:
            GLib.idle_add(self.show_open_dialog_on_startup)
        if self.image_file:
            self.current_image_index = self.image_paths.index(self.image_file)
            self.selected_thumbnail_index = self.current_image_index
        self.select_thumbnail(self.current_image_index)
        css_provider = Gtk.CssProvider()
        css_provider.load_from_data(b""" 
            .highlighted {
                border: 3px solid @theme_selected_bg_color;
            }
            .selected {
                border: 3px solid orange;
            }
            .flowbox > flowboxchild {
                padding: 5px;
            }
            .overlay-button {
                background-color: rgba(64, 64, 64, 0.9);
                color: white;
                border: 1px solid rgba(128, 128, 128, 0.7);
                border-radius: 4px;
                padding: 6px 12px;
            }
            .overlay-button:hover {
                background-color: rgba(80, 80, 80, 0.9);
            }
        """)
        Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(), css_provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        self.crop_button.get_style_context().add_class('overlay-button')
        self.crop_cancel_button.get_style_context().add_class('overlay-button')
        self.save_changes_cancel_button.get_style_context().add_class('overlay-button')
        self.save_changes_save_button.get_style_context().add_class('overlay-button')

    def is_image_file(self, path):
        return is_image_ext(path)

    def on_window_configure(self, widget, event):
        self._zoom_limits_cache_key = None
        if self._resize_timeout is not None:
            GLib.source_remove(self._resize_timeout)
        self._resize_timeout = GLib.timeout_add(RESIZE_DEBOUNCE_MS, self.apply_resize)
        return False

    def apply_resize(self):
        self._resize_timeout = None
        self.scale_and_set_image()
        if self.image_paths:
            self.load_visible_thumbnails()
        return False

    def show_open_dialog_on_startup(self):
        self.open_file_dialog(None)
        if not self.image_paths:
            Gtk.main_quit()
        return False        

    def open_file_dialog(self, widget):
        dialog = Gtk.FileChooserDialog(
            title="Select an image",
            parent=self.window,
            action=Gtk.FileChooserAction.OPEN
        )
        dialog.add_buttons(Gtk.STOCK_CANCEL, Gtk.ResponseType.CANCEL, Gtk.STOCK_OPEN, Gtk.ResponseType.OK)
        filter_image = Gtk.FileFilter()
        filter_image.set_name("Images")
        for ext in OPEN_DIALOG_EXTS:
            filter_image.add_pattern(f"*{ext.lower()}")
            filter_image.add_pattern(f"*{ext.upper()}")
        dialog.add_filter(filter_image)
        filter_any = Gtk.FileFilter()
        filter_any.set_name("All files")
        filter_any.add_pattern("*")
        dialog.add_filter(filter_any)
        if self.last_open_folder and os.path.isdir(self.last_open_folder):
            dialog.set_current_folder(self.last_open_folder)
        elif self.image_directory and os.path.isdir(self.image_directory):
            dialog.set_current_folder(self.image_directory)
        response = dialog.run()
        if response == Gtk.ResponseType.OK:
            filepath = dialog.get_filename()
            directory = os.path.dirname(filepath)
            filename = os.path.basename(filepath)
            self.last_open_folder = directory
            if directory != self.image_directory:
                self.image_directory = directory
                self.image_file = filename
                self.load_images_from_directory(directory)
            else:
                if filename in self.image_paths:
                    self.image_file = filename
                    self.current_image_index = self.image_paths.index(filename)
                    self.select_thumbnail(self.current_image_index)
        dialog.destroy()

    def list_images(self, directory):
        names = []
        stats = {}
        try:
            with os.scandir(directory) as entries:
                for entry in entries:
                    if not is_image_ext(entry.name):
                        continue
                    names.append(entry.name)
                    try:
                        st = entry.stat()
                        stats[entry.name] = (st.st_size, st.st_mtime)
                    except OSError:
                        stats[entry.name] = (0, 0)
        except OSError:
            pass
        self._stat_cache = stats
        return names

    def load_images_from_directory(self, directory):
        self.all_image_paths = self.list_images(directory)
        self.image_paths = self.all_image_paths[:]
        self.ctrl_pressed = False
        self.shift_pressed = False
        self.sort_images()
        print(f"{len(self.image_paths)} images found")
        if not self.image_paths:
            print("No images found")
            return
        for child in self.gallery_panel.get_children():
            self.gallery_panel.remove(child)
        self._child_by_index.clear()
        self.last_focused_thumbnail = None
        self.thumb_cache.clear()
        self.reset_thumbnail_queue()
        self.clear_scroll_anchor()
        self._gallery_start = 0
        self._gallery_end = -1
        self.update_gallery_layout()
        if self.image_paths:
            if self.image_file and self.image_file in self.image_paths:
                self.current_image_index = self.image_paths.index(self.image_file)
                self.selected_thumbnail_index = self.current_image_index
            else:
                self.current_image_index = 0
                self.selected_thumbnail_index = 0
        self.thumb_cache.set_center(self.current_image_index)
        self.load_visible_thumbnails(around_index=self.current_image_index)
        if self.image_paths:
            self.display_image(os.path.join(directory, self.image_paths[self.current_image_index]))
            self.ensure_thumbnail_visible(self.current_image_index)
        self.setup_directory_monitor(directory)

    def on_drag_data_received(self, widget, drag_context, x, y, data, info, time):
        if Gtk.drag_get_source_widget(drag_context) is self.image_panel:
            return
        uris = data.get_uris()
        if uris:
            first_image = None
            valid_images = []
            seen = set()
            for uri in uris:
                path = Gio.File.new_for_uri(uri).get_path()
                if path and os.path.isfile(path) and self.is_image_file(path):
                    norm = os.path.realpath(path)
                    if norm not in seen:
                        seen.add(norm)
                        valid_images.append(path)
                        if first_image is None:
                            first_image = path
            if valid_images:
                if first_image:
                    directory = os.path.dirname(first_image)
                    filename = os.path.basename(first_image)
                    if directory != self.image_directory:
                        self.image_directory = directory
                        self.image_file = filename
                        self.load_images_from_directory(directory)
                    else:
                        if filename in self.image_paths:
                            self.image_file = filename
                            self.current_image_index = self.image_paths.index(filename)
                            self.select_thumbnail(self.current_image_index)        

    def setup_directory_monitor(self, directory):
        if self.dir_monitor:
            self.dir_monitor.cancel()
        try:
            dir_file = Gio.File.new_for_path(directory)
            self.dir_monitor = dir_file.monitor_directory(Gio.FileMonitorFlags.NONE, None)
            self.dir_monitor.connect('changed', self.on_directory_changed)
        except:
            self.dir_monitor = None

    def on_directory_changed(self, monitor, file, other_file, event_type):
        if event_type in (Gio.FileMonitorEvent.CREATED, Gio.FileMonitorEvent.DELETED, Gio.FileMonitorEvent.CHANGED, Gio.FileMonitorEvent.MOVED):
            if getattr(self, '_dir_reload_pending', False):
                return
            self._dir_reload_pending = True
            GLib.timeout_add(DIR_MONITOR_DEBOUNCE_MS, self.do_dir_reload)

    def do_dir_reload(self):
        self._dir_reload_pending = False
        current_file = None
        if self.image_paths and 0 <= self.current_image_index < len(self.image_paths):
            current_file = self.image_paths[self.current_image_index]
        self.reload_images_preserving_current(current_file)
        return False

    def sort_images(self):
        stats = getattr(self, '_stat_cache', {})
        if self.sort_order == 'name':
            self.image_paths.sort(key=lambda x: x.lower(), reverse=self.reverse_sort)
        elif self.sort_order == 'size':
            self.image_paths.sort(key=lambda x: stats.get(x, (0, 0))[0], reverse=self.reverse_sort)
        elif self.sort_order == 'date':
            self.image_paths.sort(key=lambda x: stats.get(x, (0, 0))[1], reverse=self.reverse_sort)
        elif self.sort_order == 'type':
            self.image_paths.sort(
                key=lambda x: (os.path.splitext(x)[1].lower(), x.lower()),
                reverse=self.reverse_sort
            )

    def update_file_list_after_save(self, selected_file):
        old_paths = self.image_paths[:]
        self.all_image_paths = self.list_images(self.image_directory)
        self.image_paths = self.all_image_paths[:]
        self.sort_images()
        new_index = 0
        if selected_file in self.image_paths:
            new_index = self.image_paths.index(selected_file)
        else:
            new_index = 0
        self.current_image_index = new_index
        self.selected_thumbnail_index = new_index
        self.thumb_cache.set_center(new_index)
        if old_paths != self.image_paths:
            current_file = self.image_paths[self.current_image_index] if self.image_paths else None
            if current_file:
                image_path = os.path.join(self.image_directory, current_file)
                try:
                    file_size = os.path.getsize(image_path)
                except OSError:
                    file_size = 0
                self.window.set_title(f"{APP_TITLE} - {os.path.basename(image_path)} ({format_filesize(file_size)}) - {self.current_image_index + 1}/{len(self.image_paths)}")
            self.thumb_cache.clear()
            self.load_visible_thumbnails(around_index=self.current_image_index)
            self.highlight_current_thumbnail()
            self.highlight_selected_thumbnails()
            self.ensure_thumbnail_visible(self.current_image_index)

    def reload_images_preserving_current(self, selected_file):
        self.ctrl_pressed = False
        self.shift_pressed = False
        old_selected_index = self.selected_thumbnail_index
        old_current_index = self.current_image_index
        self.load_images_from_directory(self.image_directory)
        new_index = 0
        if self.image_paths:
            if selected_file and selected_file in self.image_paths:
                new_index = self.image_paths.index(selected_file)
            elif selected_file is None:
                 if old_current_index < len(self.image_paths):
                     new_index = old_current_index
                 else:
                     new_index = max(0, len(self.image_paths) - 1)
        self.current_image_index = new_index
        self.selected_thumbnail_index = new_index
        if self.image_paths:
            self.select_thumbnail(self.current_image_index)
        else:
            self.window.set_title(APP_TITLE)
            self.image_display_image.queue_draw()
            for child in self.gallery_panel.get_children():
                self.gallery_panel.remove(child)
            self._child_by_index.clear()
            self.thumb_cache.clear()
            self.highlight_current_thumbnail()
            self.highlight_selected_thumbnails()

    # ─────────────────────────────────────────────
    # SECTION: Gallery and thumbnail caching
    # ─────────────────────────────────────────────

    def calculate_adaptive_columns(self):
        try:
            panel_width = self.gallery_scrolled_window.get_allocated_width()
            if panel_width <= 1:
                return 1
            return max(GALLERY_MIN_COLUMNS,
                       min(GALLERY_MAX_COLUMNS,
                           panel_width // THUMB_CELL_WIDTH))
        except Exception:
            return 1

    def update_gallery_layout(self):
        new_columns = self.calculate_adaptive_columns()
        columns_changed = new_columns != self.thumbnails_per_row
        if columns_changed:
            self.thumbnails_per_row = new_columns
            self.gallery_panel.set_max_children_per_line(new_columns)
        capacity = gallery_cache_capacity(
            self.gallery_scrolled_window.get_allocated_width(),
            self.gallery_scrolled_window.get_allocated_height()
        )
        if capacity != self.thumb_cache.capacity:
            self.thumb_cache.set_capacity(capacity)
        return columns_changed

    def on_gallery_size_changed(self, widget, allocation):
        size = (allocation.width, allocation.height)
        if size == self._gallery_alloc_size:
            return
        self._gallery_alloc_size = size
        if self.update_gallery_layout():
            GLib.idle_add(self.load_visible_thumbnails, self.current_image_index)

    def gallery_visible_rows(self):
        allocated_height = self.gallery_scrolled_window.get_allocated_height()
        height = allocated_height if allocated_height > 1 else self.initial_height
        return max(1, height // THUMB_CELL_HEIGHT)

    def gallery_loaded_bounds(self):
        if not self._child_by_index:
            return None, None
        return min(self._child_by_index), max(self._child_by_index)

    def load_visible_thumbnails(self, around_index=None):
        if not self.image_paths:
            return
        if around_index is None:
            around_index = self.current_image_index
        self._follow_current = True
        self.clear_scroll_anchor()
        self._extend_up_guard = None
        self._extend_down_guard = None
        half_window = (self.thumbnails_per_row * self.gallery_visible_rows() *
                       GALLERY_VISIBLE_ROWS_FACTOR)
        start_index = max(0, around_index - half_window)
        end_index = min(len(self.image_paths) - 1, around_index + half_window)
        self._gallery_start = start_index
        self._gallery_end = end_index
        self.filter_thumbnail_queue(start_index, end_index)
        for child in list(self.gallery_panel.get_children()):
            child_index = getattr(child, 'thumbnail_index', -1)
            if child_index == -1 or child_index < start_index or child_index > end_index:
                self.gallery_panel.remove(child)
                if child_index != -1 and self._child_by_index.get(child_index) is child:
                    del self._child_by_index[child_index]
                if child is self.last_focused_thumbnail:
                    self.last_focused_thumbnail = None
        self.populate_gallery_range(start_index, end_index)
        self.recenter_thumbnail_queue()
        self.highlight_current_thumbnail()
        self.highlight_selected_thumbnails()
        GLib.idle_add(self.ensure_thumbnail_visible, around_index)

    def filter_thumbnail_queue(self, start_index, end_index):
        queue = [i for i in self._thumbnail_queue if start_index <= i <= end_index]
        if len(queue) != len(self._thumbnail_queue):
            self._thumbnail_queue = queue
            self._thumbnail_queued = set(queue)

    def populate_gallery_range(self, start_index, end_index):
        last_index = len(self.image_paths) - 1
        for i in range(max(0, start_index), min(last_index, end_index) + 1):
            if i not in self._child_by_index:
                self.queue_thumbnail_load(i)

    def queue_thumbnail_load(self, i):
        if not (0 <= i < len(self.image_paths)):
            return
        if not (self._gallery_start <= i <= self._gallery_end):
            return
        image_path = os.path.join(self.image_directory, self.image_paths[i])
        pixbuf = self.thumb_cache.get(i, image_path)
        if pixbuf is not None:
            self.add_thumbnail_to_gallery(i, pixbuf)
            return
        if i in self._thumbnail_queued:
            return
        key = (0 if i == self.current_image_index else 1, abs(i - self.current_image_index))
        pos = len(self._thumbnail_queue)
        for p, queued_index in enumerate(self._thumbnail_queue):
            queued_key = (0 if queued_index == self.current_image_index else 1,
                          abs(queued_index - self.current_image_index))
            if key < queued_key:
                pos = p
                break
        self._thumbnail_queue.insert(pos, i)
        self._thumbnail_queued.add(i)
        self.schedule_thumbnail_loader()

    def recenter_thumbnail_queue(self):
        if self._thumbnail_queue:
            self._thumbnail_queue.sort(key=lambda i: (0 if i == self.current_image_index else 1,
                                                       abs(i - self.current_image_index)))

    def schedule_thumbnail_loader(self):
        if self._thumbnail_loader_id is None and self._thumbnail_queue:
            self._thumbnail_loader_id = GLib.idle_add(self.load_next_thumbnail)

    def load_next_thumbnail(self):
        self._thumbnail_loader_id = None
        if not self._thumbnail_queue:
            return False
        i = self._thumbnail_queue.pop(0)
        self._thumbnail_queued.discard(i)
        if 0 <= i < len(self.image_paths) and self._gallery_start <= i <= self._gallery_end:
            image_path = os.path.join(self.image_directory, self.image_paths[i])
            pixbuf = self.thumb_cache.get(i, image_path)
            if pixbuf is None:
                try:
                    pixbuf = self.generate_thumbnail(image_path)
                    if pixbuf is not None:
                        self.thumb_cache.put(i, image_path, pixbuf)
                except Exception as e:
                    print(f"Error loading thumbnail for {image_path}: {e}")
                    pixbuf = None
            if pixbuf is not None:
                self.add_thumbnail_to_gallery(i, pixbuf)
        if self._thumbnail_queue:
            self._thumbnail_loader_id = GLib.idle_add(self.load_next_thumbnail)
        return False

    def reset_thumbnail_queue(self):
        self._thumbnail_queue.clear()
        self._thumbnail_queued.clear()
        if self._thumbnail_loader_id is not None:
            GLib.source_remove(self._thumbnail_loader_id)
            self._thumbnail_loader_id = None

    def clear_scroll_anchor(self):
        self._scroll_anchor_index = None
        self._scroll_anchor_offset = 0

    def set_scroll_anchor(self, index):
        child = self._child_by_index.get(index)
        if child is None:
            self.clear_scroll_anchor()
            return
        allocation = child.get_allocation()
        if allocation.height <= 1:
            self.clear_scroll_anchor()
            return
        self._scroll_anchor_index = index
        self._scroll_anchor_y = allocation.y
        self._scroll_anchor_offset = allocation.y - self.gallery_scrolled_window.get_vadjustment().get_value()

    def sync_scroll_anchor_offset(self):
        if self._scroll_anchor_index is None:
            return
        adj = self.gallery_scrolled_window.get_vadjustment()
        self._scroll_anchor_offset = self._scroll_anchor_y - adj.get_value()

    def prepare_scroll_anchor(self):
        if self._scroll_anchor_index in self._child_by_index:
            return
        if not self._child_by_index:
            return
        self.set_scroll_anchor(min(self._child_by_index))

    def on_gallery_panel_size_allocate(self, widget, allocation):
        if self._scroll_anchor_index is not None:
            self.apply_scroll_anchor_adjust()

    def apply_scroll_anchor_adjust(self):
        child = self._child_by_index.get(self._scroll_anchor_index) if self._scroll_anchor_index is not None else None
        if child is None:
            self.clear_scroll_anchor()
            return
        allocation = child.get_allocation()
        if allocation.height <= 1 or allocation.y == self._scroll_anchor_y:
            return
        self._scroll_anchor_y = allocation.y
        adj = self.gallery_scrolled_window.get_vadjustment()
        lower = adj.get_lower()
        max_value = max(lower, adj.get_upper() - adj.get_page_size())
        value = allocation.y - self._scroll_anchor_offset
        adj.set_value(max(lower, min(max_value, value)))

    def extension_pending_up(self):
        if self._extend_up_guard is None:
            return False
        if not any(i < self._extend_up_guard for i in self._thumbnail_queue):
            self._extend_up_guard = None
            return False
        return True

    def extension_pending_down(self):
        if self._extend_down_guard is None:
            return False
        if not any(i > self._extend_down_guard for i in self._thumbnail_queue):
            self._extend_down_guard = None
            return False
        return True

    def extend_gallery(self, direction):
        if not self.image_paths:
            return False
        chunk = max(1, self.thumbnails_per_row * self.gallery_visible_rows())
        if direction < 0:
            if self.extension_pending_up():
                return False
            old_start = self._gallery_start
            new_start = max(0, old_start - chunk)
            if new_start == old_start:
                return False
            self.prepare_scroll_anchor()
            self._gallery_start = new_start
            self._extend_up_guard = old_start
            self.populate_gallery_range(new_start, old_start - 1)
            self.trim_gallery_excess(False)
        else:
            if self.extension_pending_down():
                return False
            old_end = self._gallery_end
            new_end = min(len(self.image_paths) - 1, old_end + chunk)
            if new_end == old_end:
                return False
            self._gallery_end = new_end
            self._extend_down_guard = old_end
            self.populate_gallery_range(old_end + 1, new_end)
            self.trim_gallery_excess(True)
        return True

    def trim_gallery_excess(self, trim_start):
        half_window = (self.thumbnails_per_row * self.gallery_visible_rows() *
                       GALLERY_VISIBLE_ROWS_FACTOR)
        max_span = max(1, half_window * 2 + 1)
        excess = self._gallery_end - self._gallery_start + 1 - max_span
        if excess <= 0:
            return
        if trim_start:
            new_start = self._gallery_start + excess
            remaining = [i for i in self._child_by_index if i >= new_start]
            if remaining:
                self.set_scroll_anchor(min(remaining))
            else:
                self.clear_scroll_anchor()
            remove_indices = [i for i in self._child_by_index if i < new_start]
            self._gallery_start = new_start
        else:
            new_end = self._gallery_end - excess
            remove_indices = [i for i in self._child_by_index if i > new_end]
            if self._scroll_anchor_index is not None and self._scroll_anchor_index > new_end:
                self.clear_scroll_anchor()
            self._gallery_end = new_end
        for i in remove_indices:
            child = self._child_by_index.pop(i)
            self.gallery_panel.remove(child)
            if child is self.last_focused_thumbnail:
                self.last_focused_thumbnail = None
        self.filter_thumbnail_queue(self._gallery_start, self._gallery_end)

    def gallery_start_ready(self):
        if self._gallery_start > 0:
            return False
        loaded_start, _ = self.gallery_loaded_bounds()
        if loaded_start is None:
            return not self._thumbnail_queue
        return loaded_start <= 0 or not any(i < loaded_start for i in self._thumbnail_queue)

    def gallery_end_ready(self):
        if self._gallery_end < len(self.image_paths) - 1:
            return False
        _, loaded_end = self.gallery_loaded_bounds()
        if loaded_end is None:
            return not self._thumbnail_queue
        return loaded_end >= len(self.image_paths) - 1 or not any(i > loaded_end for i in self._thumbnail_queue)

    @staticmethod
    def pil_to_pixbuf(image):
        if 'A' in image.getbands():
            image = image.convert('RGBA')
        else:
            image = image.convert('RGB')
        width, height = image.size
        has_alpha = 'A' in image.getbands()
        return GdkPixbuf.Pixbuf.new_from_data(
            image.tobytes(),
            GdkPixbuf.Colorspace.RGB,
            has_alpha,
            8,
            width,
            height,
            width * (4 if has_alpha else 3)
        )

    @staticmethod
    def pixbuf_to_pil(pixbuf):
        mode = 'RGBA' if pixbuf.get_has_alpha() else 'RGB'
        return Image.frombytes(
            mode,
            (pixbuf.get_width(), pixbuf.get_height()),
            pixbuf.get_pixels(),
            'raw',
            mode,
            pixbuf.get_rowstride()
        )

    @staticmethod
    def generate_thumbnail(image_path):
        ext = os.path.splitext(image_path)[1].lower()
        if ext in ('.svg', '.svgz', '.png'):
            try:
                return GdkPixbuf.Pixbuf.new_from_file_at_scale(
                    image_path, THUMB_WIDTH, THUMB_HEIGHT, True
                )
            except Exception:
                pass
        try:
            image = Image.open(image_path)
            image.draft('RGB', (THUMB_WIDTH, THUMB_HEIGHT))
            image.thumbnail((THUMB_WIDTH, THUMB_HEIGHT))
            return OSImageViewer.pil_to_pixbuf(image)
        except Exception:
            try:
                return GdkPixbuf.Pixbuf.new_from_file_at_scale(
                    image_path, THUMB_WIDTH, THUMB_HEIGHT, True
                )
            except Exception:
                return None

    @staticmethod
    def sort_gallery_children(child1, child2, user_data=None):
        index1 = getattr(child1, 'thumbnail_index', -1)
        index2 = getattr(child2, 'thumbnail_index', -1)
        return (index1 > index2) - (index1 < index2)

    def add_thumbnail_to_gallery(self, i, pixbuf):
        if i in self._child_by_index:
            return
        if not (self._gallery_start <= i <= self._gallery_end):
            return
        image = Gtk.Image.new_from_pixbuf(pixbuf)
        flowboxchild = Gtk.FlowBoxChild()
        flowboxchild.add(image)
        flowboxchild.set_name(str(i))
        flowboxchild.thumbnail_index = i
        flowboxchild.connect("query-tooltip", self.show_tooltip)
        flowboxchild.set_has_tooltip(True)
        self.gallery_panel.add(flowboxchild)
        self._child_by_index[i] = flowboxchild
        flowboxchild.show_all()
        if self._follow_current and i <= self.current_image_index:
            GLib.idle_add(self.ensure_thumbnail_visible, self.current_image_index)

    def find_child_by_index(self, index):
        return self._child_by_index.get(index)

    def invalidate_thumbnail_for(self, path):
        self.thumb_cache.invalidate_path(path)
        name = os.path.basename(path)
        if name in self.image_paths:
            index = self.image_paths.index(name)
            child = self._child_by_index.pop(index, None)
            if child is not None:
                self.gallery_panel.remove(child)
            self.queue_thumbnail_load(index)

    def get_current_zoom_percentage(self):
        if not hasattr(self, 'original_pixbuf') or self.original_pixbuf is None:
            return 100
        original_width = self.original_pixbuf.get_width()
        original_height = self.original_pixbuf.get_height()
        if self.current_rotation in (90, 270):
            original_width, original_height = original_height, original_width
        if original_width <= 0 or original_height <= 0:
            return 100
        if self.zoom_level == ZOOM_FIT:
            scale = fit_scale(original_width, original_height,
                              self.image_panel.get_allocated_width(),
                              self.image_panel.get_allocated_height())
        else:
            scale = self.zoom_level
        return int(scale * 100)

    def get_selected_paths(self):
        selected_children = self.gallery_panel.get_selected_children()
        if not selected_children:
            if 0 <= self.current_image_index < len(self.image_paths):
                return [os.path.join(self.image_directory, self.image_paths[self.current_image_index])]
            return []
        result = []
        for child in selected_children:
            index = getattr(child, 'thumbnail_index', -1)
            if 0 <= index < len(self.image_paths):
                result.append(os.path.join(self.image_directory, self.image_paths[index]))
        return result

    def pick_destination_folder(self, title=None):
        if title is None:
            title = "Select a folder"
        dialog = Gtk.FileChooserDialog(
            title=title, parent=self.window,
            action=Gtk.FileChooserAction.SELECT_FOLDER
        )
        dialog.add_buttons(Gtk.STOCK_CANCEL, Gtk.ResponseType.CANCEL,
                           Gtk.STOCK_OPEN, Gtk.ResponseType.OK)
        if self.last_destination_folder and os.path.isdir(self.last_destination_folder):
            dialog.set_current_folder(self.last_destination_folder)
        else:
            dialog.set_current_folder(self.image_directory)
        response = dialog.run()
        destination_dir = None
        if response == Gtk.ResponseType.OK:
            destination_dir = dialog.get_filename()
            if destination_dir:
                self.last_destination_folder = destination_dir
        dialog.destroy()
        return destination_dir

    def confirm_overwrite(self, filename, dest_path):
        if not os.path.exists(dest_path):
            return OP_REPLACE
        msg = Gtk.MessageDialog(
            transient_for=self.window, flags=0,
            message_type=Gtk.MessageType.QUESTION,
            buttons=Gtk.ButtonsType.NONE,
            text=f"File '{filename}' already exists in the destination folder."
        )
        msg.format_secondary_text("Replace the file?")
        msg.add_button("Replace", 1)
        msg.add_button("Replace all", 2)
        msg.add_button("Skip", 3)
        msg.add_button("Skip all", 4)
        msg.add_button("Cancel", Gtk.ResponseType.CANCEL)
        response = msg.run()
        msg.destroy()
        if response == 1:
            return OP_REPLACE
        elif response == 2:
            return OP_REPLACE_ALL
        elif response == 3:
            return OP_SKIP
        elif response == 4:
            return OP_SKIP_ALL
        return OP_CANCEL

    def transfer_files(self, files, operation, success_label, moving_current=False):
        destination_dir = self.pick_destination_folder()
        if not destination_dir:
            return
        if os.path.realpath(destination_dir) == os.path.realpath(self.image_directory):
            return

        overwrite_all = False
        skip_all = False
        success_count = 0

        for file in files:
            try:
                dest_path = os.path.join(destination_dir, os.path.basename(file))
                dest_gfile = Gio.File.new_for_path(dest_path)
                source_gfile = Gio.File.new_for_path(file)
                dest_exists = dest_gfile.query_exists(None)

                if skip_all and dest_exists:
                    continue
                if overwrite_all:
                    op = OP_REPLACE
                else:
                    op = self.confirm_overwrite(os.path.basename(file), dest_path)
                if op == OP_CANCEL:
                    break
                if op == OP_SKIP:
                    continue
                if op == OP_SKIP_ALL:
                    skip_all = True
                    continue
                if op == OP_REPLACE_ALL:
                    overwrite_all = True
                    op = OP_REPLACE

                flags = Gio.FileCopyFlags.OVERWRITE if op == OP_REPLACE else Gio.FileCopyFlags.NONE
                if operation == 'copy':
                    source_gfile.copy(dest_gfile, flags, None, None, None)
                else:
                    source_gfile.move(dest_gfile, flags, None, None, None)
                success_count += 1
            except GLib.Error as e:
                print(f"Gio Error {operation}ing {file}: {e.message}")
                self.show_temp_tooltip(f"Error {operation}ing {os.path.basename(file)}: {e.message}")
            except Exception as e:
                print(f"Error {operation}ing {file}: {e}")
                self.show_temp_tooltip(f"Error {operation}ing {os.path.basename(file)}")

        if success_count > 0:
            self.show_temp_tooltip(f"{success_label}: {success_count} file{'s' if success_count != 1 else ''}")
            if operation == 'move':
                if moving_current:
                    self.load_images_from_directory(self.image_directory)
                    if self.image_paths:
                        self.current_image_index = min(self.current_image_index, len(self.image_paths) - 1)
                        self.selected_thumbnail_index = self.current_image_index
                        self.thumb_cache.set_center(self.current_image_index)
                        self.display_image(os.path.join(self.image_directory, self.image_paths[self.current_image_index]))
                        self.highlight_current_thumbnail()
                        self.highlight_selected_thumbnails()
                        self.ensure_thumbnail_visible(self.current_image_index)
                else:
                    next_file = None
                    if 0 <= self.current_image_index < len(self.image_paths):
                        next_file = self.image_paths[self.current_image_index]
                    self.reload_images_preserving_current(next_file)

    def refresh_after_trash(self, files_to_delete):
        current_index = self.current_image_index
        current_file_path = os.path.join(self.image_directory, self.image_paths[current_index])
        next_file = None if current_file_path in files_to_delete else self.image_paths[current_index]

        success_count = 0
        for file_path in files_to_delete:
            try:
                file_obj = Gio.File.new_for_path(file_path)
                file_obj.trash(None)
                success_count += 1
            except GLib.Error as e:
                print(f"Error moving {file_path} to trash: {e.message}")
            except Exception as e:
                print(f"Unexpected error during trash: {e}")

        if success_count > 0:
            self.reload_images_preserving_current(next_file)
            self.show_temp_tooltip(f"Moved {success_count} file{'s' if success_count != 1 else ''} to trash")

    def get_exif_data(self, image_path):
        try:
            image = Image.open(image_path)
            exif_dict = {}            
            if hasattr(image, '_getexif') and image._getexif() is not None:
                exif = image._getexif()
                for tag_id, value in exif.items():
                    tag = ExifTags.TAGS.get(tag_id, tag_id)
                    exif_dict[tag] = value            
            return exif_dict
        except:
            return {}

    def format_exif_data(self, exif_dict):
        if not exif_dict:
            return ""
        exif_info = ""        
        important_tags = {
            'DateTimeOriginal': 'Date/Time Original',            
            'Make': 'Make',
            'Model': 'Camera model',
            'Software': 'Software',
            'Artist': 'Author',
            'Copyright': 'Copyright',
            'ImageDescription': 'Description',
            'XResolution': 'X resolution',
            'YResolution': 'Y resolution',
            'Orientation': 'Orientation',
            'ExposureTime': 'Exposure time',
            'FNumber': 'Aperture',
            'ISO': 'ISO',
            'ISOSpeedRatings': 'ISO',
            'FocalLength': 'Focal length',
            'Flash': 'Flash',
            'WhiteBalance': 'White balance',
            'ExposureProgram': 'Exposure program',
            'MeteringMode': 'Metering mode',
            'LensModel': 'Lens model',
            'GPSInfo': 'GPS data'
        }
        for tag, description in important_tags.items():
            if tag in exif_dict:
                value = exif_dict[tag]                
                if tag == 'ExposureTime' and isinstance(value, tuple) and len(value) == 2:
                    if value[1] != 0:
                        exposure = value[0] / value[1]
                        if exposure >= 1:
                            value = f"{exposure:.1f}s"
                        else:
                            value = f"1/{int(1/exposure)}s"
                elif tag == 'FNumber' and isinstance(value, tuple) and len(value) == 2:
                    if value[1] != 0:
                        value = f"f/{value[0]/value[1]:.1f}"
                elif tag == 'FocalLength' and isinstance(value, tuple) and len(value) == 2:
                    if value[1] != 0:
                        value = f"{value[0]/value[1]:.0f}mm"
                elif tag in ('XResolution', 'YResolution') and isinstance(value, tuple) and len(value) == 2:
                    if value[1] != 0:
                        value = f"{value[0]/value[1]:.0f}"
                elif tag == 'Orientation':
                    orientation_map = {
                        1: 'Normal', 2: 'Mirrored horizontally', 
                        3: 'Rotated 180°', 4: 'Mirrored vertically',
                        5: 'Mirrored horizontally and rotated 270°',
                        6: 'Rotated 90°', 7: 'Mirrored horizontally and rotated 90°',
                        8: 'Rotated 270°'
                    }
                    value = orientation_map.get(value, str(value))
                elif tag == 'Flash':
                    flash_map = {0: 'No flash', 1: 'Fired', 5: 'Fired, no return light',
                                7: 'Fired, return light', 9: 'Fired, compulsory',
                                13: 'Fired, compulsory, no return light',
                                15: 'Fired, compulsory, return light',
                                16: 'Did not fire', 24: 'Did not fire, auto',
                                25: 'Fired, auto', 29: 'Fired, auto, no return light',
                                31: 'Fired, auto, return light'}
                    value = flash_map.get(value, str(value))
                elif tag == 'WhiteBalance':
                    wb_map = {0: 'Auto', 1: 'Manual'}
                    value = wb_map.get(value, str(value))
                elif tag == 'ExposureProgram':
                    program_map = {0: 'Undefined', 1: 'Manual', 2: 'Program AE',
                                  3: 'Aperture priority', 4: 'Shutter priority',
                                  5: 'Creative program', 6: 'Action program',
                                  7: 'Portrait mode', 8: 'Landscape mode'}
                    value = program_map.get(value, str(value))
                elif tag == 'MeteringMode':
                    metering_map = {0: 'Unknown', 1: 'Average', 2: 'Center-weighted average',
                                   3: 'Spot', 4: 'Multi-spot', 5: 'Pattern', 6: 'Partial'}
                    value = metering_map.get(value, str(value))
                elif tag == 'GPSInfo' and isinstance(value, dict):
                    gps_data = []
                    if 2 in value and 1 in value:
                        lat_ref = value.get(1, 'N')
                        lat = value.get(2, [])
                        if len(lat) >= 3:
                            lat_deg = lat[0] + lat[1]/60 + lat[2]/3600
                            gps_data.append(f"{lat_deg:.6f}° {lat_ref}")
                    if 4 in value and 3 in value:  
                        lon_ref = value.get(3, 'E')
                        lon = value.get(4, [])
                        if len(lon) >= 3:
                            lon_deg = lon[0] + lon[1]/60 + lon[2]/3600
                            gps_data.append(f"{lon_deg:.6f}° {lon_ref}")
                    if gps_data:
                        value = ", ".join(gps_data)
                    else:
                        continue
                if isinstance(value, (int, float, str)) and str(value).strip():
                    exif_info += f"{description}: {value}\n"        
        return exif_info

    def update_window_title(self):
        if not hasattr(self, 'current_image_path') or not self.current_image_path:
            return
        image_path = self.current_image_path
        try:
            file_size = os.path.getsize(image_path)
        except OSError:
            file_size = 0
        memory_mb = self.get_memory_usage()
        zoom_percentage = self.get_current_zoom_percentage()
        title = f"{APP_TITLE} - {os.path.basename(image_path)} - {format_filesize(file_size)} - {zoom_percentage}% - {self.current_image_index + 1}/{len(self.image_paths)}"
        if memory_mb > 0:
            title += f" - RAM: {memory_mb}MB"        
        self.window.set_title(title)

    def display_image(self, image_path):
        self.current_image_path = image_path
        self.cancel_crop()
        self.stop_animation()
        if image_path.lower().endswith('.gif'):
            animation = GdkPixbuf.PixbufAnimation.new_from_file(image_path)
            if animation.is_static_image():
                pixbuf = animation.get_static_image()
                self.original_pixbuf = pixbuf
                self.current_animation = None
                self.animation_iter = None
            else:
                self.current_animation = animation
                self.animation_iter = animation.get_iter(None)
                self.original_pixbuf = None
                self.start_animation()
        elif image_path.lower().endswith(('.svg', '.svgz', '.bmp', '.ico', '.tif', '.tiff')):
            self.original_pixbuf = self.load_pixbuf_with_fallback(image_path)
            self.current_animation = None
            self.animation_iter = None
            if self.original_pixbuf is None:
                return
        else:
            self.original_pixbuf = self.load_image_with_exif_rotation(image_path)
            self.current_animation = None
            self.animation_iter = None
            if self.original_pixbuf is None:
                return
        self.current_rotation = 0
        self.zoom_level = 0
        self.offset_x = 0
        self.offset_y = 0
        if self.pinch_apply_timeout is not None:
            GLib.source_remove(self.pinch_apply_timeout)
            self.pinch_apply_timeout = None
        self.touch_points.clear()
        self.last_tap_time = 0
        self.pinching = False
        self.pinch_start_zoom = 0
        self.pinch_start_distance = 0
        self.pinch_target_zoom = None
        if self.scaled_pixbuf is not None:
            self.scaled_pixbuf = None
        self.min_zoom, self.max_zoom = self.calculate_adaptive_zoom_limits()
        self.scale_and_set_image()
        try:
            file_size = os.path.getsize(image_path)
        except OSError:
            file_size = 0
        self.update_window_title()

    def start_animation(self):
        if self.animation_iter is None:
            return
        delay = self.animation_iter.get_delay_time()
        if delay > 0:
            self.animation_timeout_id = GLib.timeout_add(delay, self.update_animation)
        else:
            self.animation_timeout_id = GLib.timeout_add(ANIMATION_FALLBACK_DELAY_MS, self.update_animation)

    def stop_animation(self):
        if self.animation_timeout_id is not None:
            GLib.source_remove(self.animation_timeout_id)
            self.animation_timeout_id = None

    def update_animation(self):
        if self.animation_iter is None:
            return False
        self.animation_iter.advance(None)
        self.image_display_image.queue_draw()
        delay = self.animation_iter.get_delay_time()
        if delay > 0:
            self.animation_timeout_id = GLib.timeout_add(delay, self.update_animation)
        else:
            self.animation_timeout_id = GLib.timeout_add(ANIMATION_FALLBACK_DELAY_MS, self.update_animation)
        return False

    def load_pixbuf_with_fallback(self, image_path):
        try:
            if image_path.lower().endswith(('.svg', '.svgz')):
                return GdkPixbuf.Pixbuf.new_from_file_at_size(image_path, SVG_RENDER_SIZE, SVG_RENDER_SIZE)
            else:
                return GdkPixbuf.Pixbuf.new_from_file(image_path)
        except Exception:
            try:
                image = ImageOps.exif_transpose(Image.open(image_path))
                return self.pil_to_pixbuf(image)
            except Exception as e:
                print(f"Error loading image: {e}")
                return None

    def load_image_with_exif_rotation(self, image_path):
        try:
            image = ImageOps.exif_transpose(Image.open(image_path))
            return self.pil_to_pixbuf(image)
        except Exception:
            try:
                return GdkPixbuf.Pixbuf.new_from_file(image_path)
            except Exception as e:
                print(f"Error loading image {image_path}: {e}")
                return None

    def calculate_adaptive_zoom_limits(self):
        if not hasattr(self, 'original_pixbuf') or self.original_pixbuf is None:
            return ZOOM_MIN, ZOOM_MAX
        image_width = self.original_pixbuf.get_width()
        image_height = self.original_pixbuf.get_height()
        panel_width = self.image_panel.get_allocated_width()
        panel_height = self.image_panel.get_allocated_height()
        cache_key = (image_width, image_height, panel_width, panel_height)
        cached = getattr(self, '_zoom_limits_cache_key', None)
        if cached == cache_key:
            return self._zoom_limits_cache_value
        if panel_width <= 0 or panel_height <= 0 or image_width <= 0 or image_height <= 0:
            return ZOOM_MIN, ZOOM_MAX
        image_pixels = image_width * image_height
        base_fit_scale = min(panel_width / image_width, panel_height / image_height)
        min_zoom = max(ZOOM_MIN, base_fit_scale * 0.1)
        memory_factor = MEMORY_BASE_PIXELS / image_pixels if image_pixels > 0 else 1.0
        memory_factor = max(MEMORY_FACTOR_MIN, min(MEMORY_FACTOR_MAX, memory_factor))
        screen_factor = (self.screen_width * self.screen_height) / image_pixels if image_pixels > 0 else 1.0
        screen_factor = max(SCREEN_FACTOR_MIN, min(SCREEN_FACTOR_MAX, screen_factor ** SCREEN_FACTOR_POW))
        max_zoom = min(ZOOM_MAX, memory_factor * screen_factor)
        self._zoom_limits_cache_key = cache_key
        self._zoom_limits_cache_value = (min_zoom, max_zoom)
        return min_zoom, max_zoom

    def get_memory_usage(self):
        now = time.monotonic()
        cached = getattr(self, '_mem_cache', None)
        if cached is not None and now - cached[0] < 1.0:
            return cached[1]
        try:
            memory_mb = int(psutil.Process().memory_info().rss / 1024 / 1024)
        except Exception:
            memory_mb = 0
        self._mem_cache = (now, memory_mb)
        return memory_mb

    def scale_and_set_image(self):
        if self.current_animation is not None:
            if self.scaled_pixbuf is not None:
                self.scaled_pixbuf = None
            self.update_drag_source()
            self.image_display_image.queue_draw()
            return
        if not hasattr(self, 'original_pixbuf') or self.original_pixbuf is None:
            return
        rotated_pixbuf = self.original_pixbuf.rotate_simple(self.current_rotation)
        image_width = rotated_pixbuf.get_width()
        image_height = rotated_pixbuf.get_height()
        panel_width = self.image_panel.get_allocated_width()
        panel_height = self.image_panel.get_allocated_height()
        if panel_width <= 1 or panel_height <= 1 or image_width <= 0 or image_height <= 0:
            if not getattr(self, '_scale_scheduled', False):
                self._scale_scheduled = True
                GLib.idle_add(self.scale_when_allocated)
            return
        if self.zoom_level == ZOOM_FIT:
            scale = fit_scale(image_width, image_height, panel_width, panel_height)
        else:
            scale = self.zoom_level
        new_width = int(image_width * scale)
        new_height = int(image_height * scale)
        scaled_pixels = new_width * new_height
        if scaled_pixels > MAX_SCALED_PIXELS and scale > 1.0:
            reduction_factor = (MAX_SCALED_PIXELS / scaled_pixels) ** 0.5
            new_width = int(new_width * reduction_factor)
            new_height = int(new_height * reduction_factor)
            scale = scale * reduction_factor
        if new_width > 0 and new_height > 0:
            self.scaled_pixbuf = None
            interp_type = GdkPixbuf.InterpType.NEAREST if scale > INTERP_NEAREST_AT else GdkPixbuf.InterpType.BILINEAR
            self.scaled_pixbuf = rotated_pixbuf.scale_simple(new_width, new_height, interp_type)
            if scale <= fit_scale(image_width, image_height, panel_width, panel_height):
                self.offset_x = 0
                self.offset_y = 0
            self.image_display_image.queue_draw()
            self.zoom_level = scale
            self.update_drag_source()

    def scale_when_allocated(self):
        self._scale_scheduled = False
        if (self.image_panel.get_allocated_width() > 1
                and self.image_panel.get_allocated_height() > 1):
            self.scale_and_set_image()
        return False

    def draw_position(self, pixbuf_width, pixbuf_height):
        panel_width = self.image_display_image.get_allocated_width()
        panel_height = self.image_display_image.get_allocated_height()
        max_offset_x = panel_width - pixbuf_width
        max_offset_y = panel_height - pixbuf_height
        if max_offset_x < 0:
            x = max(max_offset_x, min(0, self.offset_x))
        else:
            x = max_offset_x // 2
        if max_offset_y < 0:
            y = max(max_offset_y, min(0, self.offset_y))
        else:
            y = max_offset_y // 2
        return x, y

    def display_geometry(self):
        panel_width = self.image_display_image.get_allocated_width()
        panel_height = self.image_display_image.get_allocated_height()
        if panel_width <= 0 or panel_height <= 0:
            return None
        if self.current_animation is not None:
            if self.animation_iter is not None:
                pixbuf = self.animation_iter.get_pixbuf()
            else:
                pixbuf = self.current_animation.get_static_image()
            pixbuf_width = pixbuf.get_width()
            pixbuf_height = pixbuf.get_height()
            scale = min(panel_width / pixbuf_width, panel_height / pixbuf_height, 1.0)
            if self.zoom_level > 0:
                scale = self.zoom_level
            new_width = int(pixbuf_width * scale)
            new_height = int(pixbuf_height * scale)
            if new_width * new_height > MAX_ANIM_PIXELS and scale > 1.0:
                reduction_factor = (MAX_ANIM_PIXELS / (new_width * new_height)) ** 0.5
                new_width = int(new_width * reduction_factor)
                new_height = int(new_height * reduction_factor)
            if new_width > 0 and new_height > 0 and (new_width != pixbuf_width or new_height != pixbuf_height):
                interp_type = GdkPixbuf.InterpType.NEAREST if scale > INTERP_NEAREST_AT else GdkPixbuf.InterpType.BILINEAR
                pixbuf = pixbuf.scale_simple(new_width, new_height, interp_type)
                pixbuf_width = new_width
                pixbuf_height = new_height
            x, y = self.draw_position(pixbuf_width, pixbuf_height)
            return pixbuf, x, y, pixbuf_width, pixbuf_height
        if self.scaled_pixbuf is not None:
            pixbuf_width = self.scaled_pixbuf.get_width()
            pixbuf_height = self.scaled_pixbuf.get_height()
            x, y = self.draw_position(pixbuf_width, pixbuf_height)
            return self.scaled_pixbuf, x, y, pixbuf_width, pixbuf_height
        return None

    def clamp_offsets(self, pixbuf_width, pixbuf_height):
        max_offset_x = self.image_display_image.get_allocated_width() - pixbuf_width
        max_offset_y = self.image_display_image.get_allocated_height() - pixbuf_height
        self.offset_x = max(max_offset_x, min(0, self.offset_x)) if max_offset_x < 0 else 0
        self.offset_y = max(max_offset_y, min(0, self.offset_y)) if max_offset_y < 0 else 0

    def can_pan(self):
        if self.current_animation is not None:
            return False
        geometry = self.display_geometry()
        if geometry is None:
            return False
        return (geometry[3] > self.image_display_image.get_allocated_width()
                or geometry[4] > self.image_display_image.get_allocated_height())

    def update_drag_source(self):
        pannable = self.can_pan()
        if pannable == self._pan_mode:
            return
        self._pan_mode = pannable
        if pannable:
            self.image_panel.drag_source_unset()
        else:
            self.image_panel.drag_source_set(
                Gdk.ModifierType.BUTTON1_MASK,
                [Gtk.TargetEntry.new("text/uri-list", 0, 0)],
                Gdk.DragAction.COPY
            )

    def zoom_at_cursor(self, new_zoom, mouse_x, mouse_y):
        geometry = self.display_geometry()
        if geometry is None:
            return
        _, x, y, width, height = geometry
        if width <= 0 or height <= 0:
            return
        anchor_x = max(0.0, min(1.0, (mouse_x - x) / width))
        anchor_y = max(0.0, min(1.0, (mouse_y - y) / height))
        self.zoom_level = new_zoom
        self.scale_and_set_image()
        geometry = self.display_geometry()
        if geometry is None:
            return
        _, _, _, width, height = geometry
        self.offset_x = mouse_x - anchor_x * width
        self.offset_y = mouse_y - anchor_y * height
        self.clamp_offsets(width, height)
        self.image_display_image.queue_draw()

    def on_image_draw(self, widget, cr):
        geometry = self.display_geometry()
        if geometry is None:
            return False
        pixbuf, x, y, width, height = geometry
        Gdk.cairo_set_source_pixbuf(cr, pixbuf, x, y)
        cr.paint()
        return True

    def center_image(self):
        if self.scaled_pixbuf is None and self.current_animation is None:
            return        
        panel_width = self.image_panel.get_allocated_width()
        panel_height = self.image_panel.get_allocated_height()
        if self.current_animation is not None:
            if self.animation_iter is not None:
                pixbuf = self.animation_iter.get_pixbuf()
            else:
                pixbuf = self.current_animation.get_static_image()
            pixbuf_width = pixbuf.get_width()
            pixbuf_height = pixbuf.get_height()
        else:
            pixbuf_width = self.scaled_pixbuf.get_width()
            pixbuf_height = self.scaled_pixbuf.get_height()
        if pixbuf_width <= panel_width and pixbuf_height <= panel_height:
            self.offset_x = 0
            self.offset_y = 0

    def select_thumbnail(self, index):
        if 0 <= index < len(self.image_paths):
            self.cancel_crop()
            self.cancel_save_changes()
            if not (self.ctrl_pressed or self.shift_pressed):
                self.gallery_panel.unselect_all()
            self.current_image_index = index
            self.selected_thumbnail_index = index
            self.thumb_cache.set_center(index)
            image_path = os.path.join(self.image_directory, self.image_paths[index])
            self.display_image(image_path)
            self.center_image()
            self.load_visible_thumbnails(around_index=index)
            self.highlight_current_thumbnail()
            self.highlight_selected_thumbnails()
            self.ensure_thumbnail_visible(index)

    def focus_gallery_selection(self, index):
        self._follow_current = True
        if self._gallery_start <= index <= self._gallery_end:
            self.recenter_thumbnail_queue()
        else:
            self.load_visible_thumbnails(around_index=index)

    def ensure_thumbnail_visible(self, index):
        if not self._follow_current or index != self.current_image_index or index < 0:
            return
        child = self.find_child_by_index(index)
        if not child:
            return
        try:
            alloc = child.get_allocation()
            adj = self.gallery_scrolled_window.get_vadjustment()
            page_size = adj.get_page_size()
            upper = adj.get_upper()
            current_value = adj.get_value()
            child_top = alloc.y
            child_bottom = alloc.y + alloc.height
            visible_top = current_value
            visible_bottom = current_value + page_size
            if child_top >= visible_top and child_bottom <= visible_bottom:
                return
            if child_top < visible_top:
                new_value = max(0, child_top - page_size * SCROLL_EDGE_MARGIN)
            elif child_bottom > visible_bottom:
                new_value = min(upper - page_size,
                                child_bottom - page_size * (1.0 - SCROLL_EDGE_MARGIN))
            else:
                child_center = alloc.y + alloc.height // 2
                new_value = child_center - page_size // 2
            new_value = max(0, min(new_value, upper - page_size))
            if abs(new_value - current_value) > 1:
                adj.set_value(new_value)
        except Exception as e:
            print(f"Error in ensure_thumbnail_visible: {e}")

    def highlight_current_thumbnail(self):
        for child in self.gallery_panel.get_children():
            context = child.get_style_context()
            context.remove_class('highlighted')
        if not (self.ctrl_pressed or self.shift_pressed) and 0 <= self.selected_thumbnail_index < len(self.image_paths):
            current_child = self.find_child_by_index(self.selected_thumbnail_index)
            if current_child:
                current_child.get_style_context().add_class('highlighted')
                if self.last_focused_thumbnail != current_child:
                    current_child.grab_focus()
                    self.last_focused_thumbnail = current_child

    def highlight_selected_thumbnails(self):
        for child in self.gallery_panel.get_children():
            context = child.get_style_context()
            context.remove_class('selected')
        selected_children = self.gallery_panel.get_selected_children()
        for child in selected_children:
            context = child.get_style_context()
            context.add_class('selected')

    def next_image(self):
        if self.image_paths:
            self.cancel_crop()
            self.cancel_save_changes()
            new_index = (self.current_image_index + 1) % len(self.image_paths)
            self.select_thumbnail(new_index)

    def previous_image(self):
        if self.image_paths:
            self.cancel_crop()
            self.cancel_save_changes()
            new_index = (self.current_image_index - 1) % len(self.image_paths)
            self.select_thumbnail(new_index)

    def toggle_fullscreen(self):
        window = self.window.get_window()
        if window.get_state() & Gdk.WindowState.FULLSCREEN:
            self.window.unfullscreen()
        else:
            self.window.fullscreen()
        self.scale_and_set_image()

    def on_window_destroy(self, widget):
        self.stop_animation()
        self.stop_key_repeat()
        self.stop_slideshow()
        if self.dir_monitor:
            self.dir_monitor.cancel()
        if self._resize_timeout:
            GLib.source_remove(self._resize_timeout)
        Gtk.main_quit()

    def on_key_press(self, widget, event):
        if self.slideshow_active:
            if event.keyval == Gdk.KEY_space:
                self.toggle_slideshow_pause()
                return True
            elif event.keyval == Gdk.KEY_Escape or event.keyval in (Gdk.KEY_Left, Gdk.KEY_Right, Gdk.KEY_Up, Gdk.KEY_Down):
                self.stop_slideshow()
                return True
        ctrl_pressed = event.state & Gdk.ModifierType.CONTROL_MASK
        shift_pressed = event.state & Gdk.ModifierType.SHIFT_MASK
        if event.keyval in (Gdk.KEY_Control_L, Gdk.KEY_Control_R):
            self.ctrl_pressed = True
            self.update_selection_modes()
        elif event.keyval in (Gdk.KEY_Shift_L, Gdk.KEY_Shift_R):
            self.shift_pressed = True
            self.update_selection_modes()
        if ctrl_pressed:
            if event.keyval in (Gdk.KEY_plus, Gdk.KEY_equal, Gdk.KEY_KP_Add):
                self.zoom_in()
                return True
            elif event.keyval in (Gdk.KEY_minus, Gdk.KEY_KP_Subtract):
                self.zoom_out()
                return True
            elif event.keyval == Gdk.KEY_0:
                self.set_original_zoom()
                return True
        if event.keyval in (Gdk.KEY_Delete, Gdk.KEY_KP_Delete):
            self.move_selected_to_trash()
            return True
        if event.keyval in (Gdk.KEY_Right, Gdk.KEY_Down, Gdk.KEY_Left, Gdk.KEY_Up):
            if self.current_repeat_key == event.keyval:
                return True
            self.stop_key_repeat()
            self.current_repeat_key = event.keyval
            if event.keyval in (Gdk.KEY_Right, Gdk.KEY_Down):
                self.next_image()
            elif event.keyval in (Gdk.KEY_Left, Gdk.KEY_Up):
                self.previous_image()
            self.start_key_repeat()
            return True
        elif event.keyval == Gdk.KEY_Return:
            self.toggle_fullscreen()
        elif event.keyval == Gdk.KEY_Escape:
            if self.crop_mode:
                self.cancel_crop(None)
            elif self.pending_save_action:
                self.cancel_save_changes(None)
            elif self.window.get_window().get_state() & Gdk.WindowState.FULLSCREEN:
                self.window.unfullscreen()
        elif event.state & Gdk.ModifierType.CONTROL_MASK and event.keyval == Gdk.KEY_q:
            Gtk.main_quit()
        elif event.state & Gdk.ModifierType.CONTROL_MASK and event.keyval == Gdk.KEY_o:
            self.open_file_dialog(widget)
        elif event.keyval == Gdk.KEY_e:
            self.export_to_desktop(None)
        elif event.keyval == Gdk.KEY_F2:
            self.rename_file(None)
            return True
        elif ctrl_pressed and event.keyval == Gdk.KEY_c:
            self.copy_selected_to(None)
            return True
        elif ctrl_pressed and event.keyval == Gdk.KEY_x:
            self.move_selected_to(None)
            return True
        elif ctrl_pressed and event.keyval == Gdk.KEY_s:
            self.save_as(None)
            return True
        elif event.keyval == Gdk.KEY_r:
            self.rotate_image('clockwise')
            return True
        elif event.keyval == Gdk.KEY_l:
            self.rotate_image('counterclockwise')
            return True
        elif ctrl_pressed and event.keyval == Gdk.KEY_k:
            self.start_crop_mode(None)
            return True
        elif ctrl_pressed and event.keyval == Gdk.KEY_n:
            self.correct_image(None)
            return True
        elif ctrl_pressed and event.keyval == Gdk.KEY_p:
            self.print_image(None)
            return True
        elif ctrl_pressed and event.keyval == Gdk.KEY_i:
            self.show_properties(None)
            return True
        elif event.keyval == Gdk.KEY_F5:
            self.toggle_slideshow()
            return True
        return True

    def set_original_zoom(self):
        self.zoom_level = 0
        self.offset_x = 0
        self.offset_y = 0
        self.scale_and_set_image()
        self.update_window_title()

    def get_current_scale(self):
        if self.zoom_level == ZOOM_FIT:
            if not hasattr(self, 'original_pixbuf') or self.original_pixbuf is None:
                return 0
            return fit_scale(
                self.original_pixbuf.get_width(), self.original_pixbuf.get_height(),
                self.image_panel.get_allocated_width(), self.image_panel.get_allocated_height()
            )
        return self.zoom_level

    def zoom_in(self):
        if not hasattr(self, 'original_pixbuf') or self.original_pixbuf is None:
            return
        self.min_zoom, self.max_zoom = self.calculate_adaptive_zoom_limits()
        current_scale = self.get_current_scale()
        if current_scale <= 0:
            return
        zoom_factor = ZOOM_STEP
        if current_scale > ZOOM_MID_AT:
            zoom_factor = ZOOM_STEP_MID
        elif current_scale > ZOOM_HIGH_AT:
            zoom_factor = ZOOM_STEP_HIGH
        new_zoom = min(self.max_zoom, current_scale * zoom_factor)
        self.zoom_at_cursor(new_zoom,
                            self.image_display_image.get_allocated_width() / 2,
                            self.image_display_image.get_allocated_height() / 2)
        self.update_window_title()

    def zoom_out(self):
        if not hasattr(self, 'original_pixbuf') or self.original_pixbuf is None:
            return
        self.min_zoom, self.max_zoom = self.calculate_adaptive_zoom_limits()
        current_scale = self.get_current_scale()
        if current_scale <= 0:
            return
        zoom_factor = ZOOM_STEP
        if current_scale > ZOOM_MID_AT:
            zoom_factor = ZOOM_STEP_MID
        elif current_scale > ZOOM_HIGH_AT:
            zoom_factor = ZOOM_STEP_HIGH
        new_zoom = max(self.min_zoom, current_scale / zoom_factor)
        self.zoom_at_cursor(new_zoom,
                            self.image_display_image.get_allocated_width() / 2,
                            self.image_display_image.get_allocated_height() / 2)
        self.update_window_title()

    def on_key_release(self, widget, event):
        if event.keyval in (Gdk.KEY_Control_L, Gdk.KEY_Control_R):
            self.ctrl_pressed = False
            self.update_selection_modes()
        elif event.keyval in (Gdk.KEY_Shift_L, Gdk.KEY_Shift_R):
            self.shift_pressed = False
            self.update_selection_modes()
        if event.keyval == self.current_repeat_key:
            self.stop_key_repeat()
        return False

    def update_selection_modes(self):
        if (self.ctrl_pressed or self.shift_pressed) and not self.gallery_panel.get_selected_children():
            if 0 <= self.selected_thumbnail_index < len(self.image_paths):
                child = self.find_child_by_index(self.selected_thumbnail_index)
                if child:
                    self.gallery_panel.select_child(child)
        self.highlight_current_thumbnail()
        self.highlight_selected_thumbnails()

    def start_key_repeat(self):
        self.key_repeat_timeout_id = GLib.timeout_add(KEY_REPEAT_INTERVAL_MS, self.repeat_key_action)

    def stop_key_repeat(self):
        if self.key_repeat_timeout_id:
            GLib.source_remove(self.key_repeat_timeout_id)
            self.key_repeat_timeout_id = None
        self.current_repeat_key = None

    def repeat_key_action(self):
        if self.current_repeat_key is None:
            return False
        if self.current_repeat_key in (Gdk.KEY_Right, Gdk.KEY_Down):
            self.next_image()
        elif self.current_repeat_key in (Gdk.KEY_Left, Gdk.KEY_Up):
            self.previous_image()
        return True

    def on_gallery_key_press(self, widget, event):
        if not self.image_paths:
            return False
        state = event.state
        ctrl_pressed = state & Gdk.ModifierType.CONTROL_MASK
        shift_pressed = state & Gdk.ModifierType.SHIFT_MASK
        total_images = len(self.image_paths)
        current_index = self.current_image_index
        if event.keyval == Gdk.KEY_Up:
            new_index = (current_index - self.thumbnails_per_row) % total_images
        elif event.keyval == Gdk.KEY_Down:
            new_index = (current_index + self.thumbnails_per_row) % total_images
        elif event.keyval == Gdk.KEY_Left:
            new_index = (current_index - 1) % total_images
        elif event.keyval == Gdk.KEY_Right:
            new_index = (current_index + 1) % total_images
        else:
            return False
        if ctrl_pressed and shift_pressed:
            self.current_image_index = new_index
            self.selected_thumbnail_index = new_index
            self.thumb_cache.set_center(new_index)
            self.focus_gallery_selection(new_index)
            self.display_image(os.path.join(self.image_directory, self.image_paths[new_index]))
            self.highlight_current_thumbnail()
            self.highlight_selected_thumbnails()
            self.ensure_thumbnail_visible(new_index)
        elif ctrl_pressed:
            self.current_image_index = new_index
            self.selected_thumbnail_index = new_index
            self.thumb_cache.set_center(new_index)
            self.focus_gallery_selection(new_index)
            self.display_image(os.path.join(self.image_directory, self.image_paths[new_index]))
            self.highlight_current_thumbnail()
            self.highlight_selected_thumbnails()
            self.ensure_thumbnail_visible(new_index)
        elif shift_pressed:
            selected_children = self.gallery_panel.get_selected_children()
            if not selected_children:
                current_child = self.find_child_by_index(current_index)
                if current_child:
                     self.gallery_panel.select_child(current_child)
                anchor_index = current_index
            else:
                selected_indices = [getattr(ch, 'thumbnail_index', -1) for ch in selected_children]
                selected_indices = [i for i in selected_indices if i != -1]
                if selected_indices:
                    anchor_index = min(selected_indices)
                else:
                    anchor_index = current_index
            start = min(anchor_index, new_index)
            end = max(anchor_index, new_index)
            self.gallery_panel.unselect_all() 
            for idx in range(start, end + 1):
                child_to_select = self.find_child_by_index(idx)
                if child_to_select:
                    self.gallery_panel.select_child(child_to_select)
            self.current_image_index = new_index
            self.selected_thumbnail_index = new_index
            self.thumb_cache.set_center(new_index)
            self.focus_gallery_selection(new_index)
            self.display_image(os.path.join(self.image_directory, self.image_paths[new_index]))
            self.highlight_current_thumbnail()
            self.highlight_selected_thumbnails()
            self.ensure_thumbnail_visible(new_index)
        else:
            self.select_thumbnail(new_index)
        return True

    def on_gallery_button_press(self, widget, event):
        if event.button == 1:
            child = self.gallery_panel.get_child_at_pos(int(event.x), int(event.y))
            if child is None:
                return False
            clicked_index = getattr(child, 'thumbnail_index', -1)
            if clicked_index == -1:
                return False
            state = event.state
            ctrl_pressed = state & Gdk.ModifierType.CONTROL_MASK
            shift_pressed = state & Gdk.ModifierType.SHIFT_MASK
            if ctrl_pressed and shift_pressed:
                if child.is_selected():
                    self.gallery_panel.unselect_child(child)
                else:
                    self.gallery_panel.select_child(child)
                self.current_image_index = clicked_index
                self.selected_thumbnail_index = clicked_index
                self.thumb_cache.set_center(clicked_index)
                self.focus_gallery_selection(clicked_index)
                self.display_image(os.path.join(self.image_directory, self.image_paths[clicked_index]))
                self.highlight_current_thumbnail()
                self.highlight_selected_thumbnails()
                self.ensure_thumbnail_visible(clicked_index)
            elif ctrl_pressed:
                if child.is_selected():
                    self.gallery_panel.unselect_child(child)
                else:
                    self.gallery_panel.select_child(child)
                self.current_image_index = clicked_index
                self.selected_thumbnail_index = clicked_index
                self.thumb_cache.set_center(clicked_index)
                self.focus_gallery_selection(clicked_index)
                self.display_image(os.path.join(self.image_directory, self.image_paths[clicked_index]))
                self.highlight_current_thumbnail()
                self.highlight_selected_thumbnails()
                self.ensure_thumbnail_visible(clicked_index)
            elif shift_pressed:
                selected_children = self.gallery_panel.get_selected_children()
                if not selected_children:
                    self.gallery_panel.select_child(child)
                    anchor_index = self.current_image_index
                else:
                    selected_indices = [getattr(ch, 'thumbnail_index', -1) for ch in selected_children]
                    selected_indices = [i for i in selected_indices if i != -1]
                    if selected_indices:
                        anchor_index = min(selected_indices)
                    else:
                        anchor_index = self.current_image_index
                    start = min(anchor_index, clicked_index)
                    end = max(anchor_index, clicked_index)
                    self.gallery_panel.unselect_all()
                    for idx in range(start, end + 1):
                        child_to_select = self.find_child_by_index(idx)
                        if child_to_select:
                            self.gallery_panel.select_child(child_to_select)
                self.current_image_index = clicked_index
                self.selected_thumbnail_index = clicked_index
                self.thumb_cache.set_center(clicked_index)
                self.focus_gallery_selection(clicked_index)
                self.display_image(os.path.join(self.image_directory, self.image_paths[clicked_index]))
                self.highlight_current_thumbnail()
                self.highlight_selected_thumbnails()
                self.ensure_thumbnail_visible(clicked_index)
            else:
                self.select_thumbnail(clicked_index)
            return True
        elif event.button == 3:
            self.show_gallery_panel_context_menu(event)
            return True
        return False

    def is_touchpad_device(self, device):
        if device is None:
            return False
        if device.get_source() == Gdk.InputSource.TOUCHPAD:
            return True
        name = (device.get_name() or '').lower()
        return any(hint in name for hint in TOUCHPAD_NAME_HINTS)

    def on_image_scroll(self, widget, event):
        if not hasattr(self, 'original_pixbuf') or self.original_pixbuf is None:
            return True
        self.min_zoom, self.max_zoom = self.calculate_adaptive_zoom_limits()
        current_scale = self.get_current_scale()
        if current_scale <= 0:
            return True
        touchpad = self.is_touchpad_device(event.get_source_device())
        if event.direction == Gdk.ScrollDirection.SMOOTH:
            ok, delta_x, delta_y = event.get_scroll_deltas()
            if not ok or delta_y == 0:
                return True
            if touchpad:
                zoom_factor = ZOOM_TOUCHPAD_STEP ** (-delta_y / ZOOM_TOUCHPAD_UNIT)
            else:
                zoom_factor = ZOOM_STEP ** (-delta_y)
        elif event.direction in (Gdk.ScrollDirection.UP, Gdk.ScrollDirection.DOWN):
            if touchpad:
                zoom_factor = ZOOM_TOUCHPAD_STEP
            else:
                zoom_factor = ZOOM_STEP
                if current_scale > ZOOM_MID_AT:
                    zoom_factor = ZOOM_STEP_MID
                elif current_scale > ZOOM_HIGH_AT:
                    zoom_factor = ZOOM_STEP_HIGH
            if event.direction == Gdk.ScrollDirection.DOWN:
                zoom_factor = 1 / zoom_factor
        else:
            return True
        new_zoom = max(self.min_zoom, min(current_scale * zoom_factor, self.max_zoom))
        self.zoom_at_cursor(new_zoom, event.x, event.y)
        self.update_window_title()
        return True

    def on_scroll_gallery(self, widget, event):
        adj = self.gallery_scrolled_window.get_vadjustment()
        step = adj.get_step_increment() * GALLERY_SCROLL_STEP_FACTOR
        if event.direction == Gdk.ScrollDirection.SMOOTH:
            ok, delta_x, delta_y = event.get_scroll_deltas()
            if not ok or delta_y == 0:
                return False
            delta = delta_y * step
        elif event.direction == Gdk.ScrollDirection.UP:
            delta = -step
        elif event.direction == Gdk.ScrollDirection.DOWN:
            delta = step
        else:
            return False
        if delta == 0:
            return True
        self.scroll_gallery_by(delta)
        return True

    def scroll_gallery_by(self, delta):
        if not self.image_paths:
            return
        self._follow_current = False
        adj = self.gallery_scrolled_window.get_vadjustment()
        value = adj.get_value()
        lower = adj.get_lower()
        page_size = adj.get_page_size()
        max_value = max(lower, adj.get_upper() - page_size)
        target = value + delta
        if delta < 0:
            if target < lower and self.gallery_start_ready():
                self.select_thumbnail(len(self.image_paths) - 1)
                return
            if value - lower <= page_size or target <= lower:
                self.extend_gallery(-1)
            adj.set_value(max(lower, min(max_value, target)))
        else:
            if target > max_value and self.gallery_end_ready():
                self.select_thumbnail(0)
                return
            if max_value - value <= page_size or target >= max_value:
                self.extend_gallery(1)
            adj.set_value(max(lower, min(max_value, target)))
        self.sync_scroll_anchor_offset()

    def on_button_press(self, widget, event):
        if event.get_pointer_emulated():
            return False
        if event.type == Gdk.EventType.DOUBLE_BUTTON_PRESS and event.button == 1:
            self.toggle_fullscreen()
        elif event.type == Gdk.EventType.BUTTON_PRESS:
            if event.button == 1:
                self.dragging = self.can_pan()
                self.drag_start_x = event.x
                self.drag_start_y = event.y
            elif event.button == 3:
                self.show_image_panel_context_menu(event)
        return False

    def on_button_release(self, widget, event):
        if event.button == 1:
            self.dragging = False
        return False

    def on_motion_notify(self, widget, event):
        if self.dragging and (self.scaled_pixbuf or self.current_animation):
            delta_x = event.x - self.drag_start_x
            delta_y = event.y - self.drag_start_y
            self.offset_x += delta_x
            self.offset_y += delta_y
            if self.current_animation is not None:
                geometry = self.display_geometry()
                if geometry is not None:
                    self.clamp_offsets(geometry[3], geometry[4])
            elif self.scaled_pixbuf is not None:
                self.clamp_offsets(self.scaled_pixbuf.get_width(), self.scaled_pixbuf.get_height())
            self.drag_start_x = event.x
            self.drag_start_y = event.y
            self.image_display_image.queue_draw()
        return False

    def show_tooltip(self, widget, x, y, keyboard_tip, tooltip):
        index = int(widget.get_name())
        file_path = os.path.join(self.image_directory, self.image_paths[index])
        size_kb = os.path.getsize(file_path) // 1024
        size_mb = size_kb / 1024
        if size_kb < 1024:
            size_text = f"{size_kb} KB"
        else:
            size_text = f"{size_mb:.2f} MB"
        tooltip.set_text(f"{os.path.basename(file_path)}\n{size_text}")
        return True

    def show_temp_tooltip(self, message):
        temp_widget = Gtk.EventBox()
        temp_widget.set_has_tooltip(True)
        temp_widget.connect("query-tooltip", self.generic_tooltip_callback, message)
        temp_widget.set_tooltip_text(message)
        self.overlay.add_overlay(temp_widget)
        GLib.timeout_add(TOOLTIP_AUTOHIDE_MS, self.remove_temp_widget, temp_widget)

    def generic_tooltip_callback(self, widget, x, y, keyboard_tip, tooltip, message):
        tooltip.set_text(message)
        return True

    def remove_temp_widget(self, widget):
        if widget:
            self.overlay.remove(widget)
        return False

    def show_gallery_panel_context_menu(self, event):
        menu = Gtk.Menu()
        items = {
            'copy_to': ('Copy to...', self.copy_selected_to),
            'move_to': ('Move to...', self.move_selected_to),
            'move_to_trash': ('Move to trash', self.move_selected_to_trash),
        }
        for item_name, (label, callback) in items.items():
            menu_item = Gtk.MenuItem(label=label)
            menu_item.connect('activate', callback)
            menu.append(menu_item)
        sort_menu = Gtk.Menu()
        sort_item = Gtk.MenuItem(label="Sort")
        sort_item.set_submenu(sort_menu)
        menu.append(sort_item)
        sort_options = [
            ("By name", "name"),
            ("By size", "size"),
            ("By date", "date"),
            ("By type", "type"),
        ]
        for label, sort_key in sort_options:
            item = Gtk.MenuItem(label=label)
            item.connect('activate', lambda w, key=sort_key: self.change_sort_order(key))
            if self.sort_order == sort_key:
                item.get_child().set_markup(f"<b>{label}</b>")
            sort_menu.append(item)
        reverse_item = Gtk.CheckMenuItem(label="Reverse order")
        reverse_item.set_active(self.reverse_sort)
        reverse_item.connect('toggled', self.toggle_reverse_sort)
        menu.append(reverse_item)
        menu.show_all()
        menu.popup(None, None, None, None, event.button, event.time)

    def show_image_panel_context_menu(self, event):
        menu = Gtk.Menu()
        menu_items = [
            ("Open...", "Ctrl+O", self.open_file_dialog),
            None,
            ("Export to Desktop", "E", self.export_to_desktop),
            ("Rename", "F2", self.rename_file),
            ("Copy to...", "Ctrl+C", self.copy_selected_to),
            ("Move to...", "Ctrl+X", self.move_selected_to),
            ("Move to trash", "Delete", self.move_selected_to_trash),
            ("Save as...", "Ctrl+S", self.save_as),
            ("Rotate clockwise ↻", "R", lambda w: self.rotate_image('clockwise')),
            ("Rotate counterclockwise ↺", "L", lambda w: self.rotate_image('counterclockwise')),
            ("Crop", "Ctrl+K", self.start_crop_mode),
            ("Auto-correct", "Ctrl+N", self.correct_image),
            ("Print", "Ctrl+P", self.print_image),
            ("Properties", "Ctrl+I", self.show_properties),
            ("Slideshow", "F5", self.toggle_slideshow),
            None,
            ("Zoom in", "Ctrl++", lambda w: self.zoom_in()),
            ("Zoom out", "Ctrl+-", lambda w: self.zoom_out()),
            ("Reset zoom", "Ctrl+0", lambda w: self.set_original_zoom()),
            None,
            ("Quit", "Ctrl+Q", lambda w: Gtk.main_quit()),
        ]
        
        for item in menu_items:
            if item is None:
                menu.append(Gtk.SeparatorMenuItem())
                continue
            label, accelerator, callback = item
            menu_item = Gtk.MenuItem()
            box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=50)
            label_widget = Gtk.Label(label=label, xalign=0)
            accelerator_widget = Gtk.Label(label=accelerator, xalign=1)
            
            box.pack_start(label_widget, True, True, 0)
            box.pack_start(accelerator_widget, False, False, 0)
            menu_item.add(box)
            menu_item.connect('activate', callback)
            menu.append(menu_item)
        
        menu.show_all()
        menu.popup(None, None, None, None, event.button, event.time)

    def toggle_slideshow(self, widget=None):
        if self.slideshow_active:
            self.stop_slideshow()
        else:
            self.start_slideshow()

    def start_slideshow(self):
        if not self.image_paths:
            return
        self.slideshow_active = True
        self.slideshow_paused = False
        self.slideshow_timeout_id = GLib.timeout_add(SLIDESHOW_INTERVAL_MS, self.slideshow_next)
        self.show_temp_tooltip("Slideshow started (Space — pause, Esc — exit)")

    def stop_slideshow(self):
        if self.slideshow_timeout_id:
            GLib.source_remove(self.slideshow_timeout_id)
            self.slideshow_timeout_id = None
        self.slideshow_active = False
        self.slideshow_paused = False
        self.show_temp_tooltip("Slideshow stopped")

    def toggle_slideshow_pause(self):
        if not self.slideshow_active:
            return
        self.slideshow_paused = not self.slideshow_paused
        if self.slideshow_paused:
            if self.slideshow_timeout_id:
                GLib.source_remove(self.slideshow_timeout_id)
                self.slideshow_timeout_id = None
            self.show_temp_tooltip("Slideshow paused (Space — resume)")
        else:
            self.slideshow_timeout_id = GLib.timeout_add(SLIDESHOW_INTERVAL_MS, self.slideshow_next)
            self.show_temp_tooltip("Slideshow resumed")

    def slideshow_next(self):
        if not self.slideshow_active or self.slideshow_paused:
            return False
        if self.image_paths:
            new_index = (self.current_image_index + 1) % len(self.image_paths)
            self.select_thumbnail(new_index)
            return True
        return False

    def on_drag_data_get(self, widget, drag_context, data, info, time):
        files = self.get_selected_paths()
        if files:
            uris = [Gio.File.new_for_path(f).get_uri() for f in files]
            data.set_uris(uris)

    def copy_selected_to(self, widget):
        files = self.get_selected_paths()
        if not files:
            return
        self.transfer_files(files, 'copy', 'Copied')

    def move_selected_to(self, widget):
        files = self.get_selected_paths()
        if not files:
            return
        moving_current = os.path.join(self.image_directory, self.image_paths[self.current_image_index]) in files
        self.transfer_files(files, 'move', 'Moved', moving_current=moving_current)

    def move_selected_to_trash(self, *args):
        files = self.get_selected_paths()
        if not files:
            return
        self.refresh_after_trash(files)

    def touch_distance(self, p1, p2):
        return ((p1[0] - p2[0]) ** 2 + (p1[1] - p2[1]) ** 2) ** 0.5

    def start_pinch(self):
        if not hasattr(self, 'original_pixbuf') or self.original_pixbuf is None:
            return
        if self.current_animation is not None:
            return
        points = list(self.touch_points.values())[:2]
        if len(points) < 2:
            return
        distance = self.touch_distance(points[0], points[1])
        if distance <= 0:
            return
        self.min_zoom, self.max_zoom = self.calculate_adaptive_zoom_limits()
        start_zoom = self.get_current_scale()
        if start_zoom <= 0:
            return
        self.pinching = True
        self.pinch_start_zoom = start_zoom
        self.pinch_start_distance = distance
        self.pinch_target_zoom = None
        self.pinch_target_x = (points[0][0] + points[1][0]) / 2
        self.pinch_target_y = (points[0][1] + points[1][1]) / 2
        self.pinch_applied_x = self.pinch_target_x
        self.pinch_applied_y = self.pinch_target_y
        self.last_tap_time = 0
        self.touch_state = 0

    def update_pinch(self):
        if not self.pinching or self.pinch_start_distance <= 0:
            return
        points = list(self.touch_points.values())[:2]
        if len(points) < 2:
            return
        scale = self.touch_distance(points[0], points[1]) / self.pinch_start_distance
        if scale <= 0:
            return
        self.pinch_target_zoom = max(self.min_zoom, min(self.pinch_start_zoom * scale, self.max_zoom))
        self.pinch_target_x = (points[0][0] + points[1][0]) / 2
        self.pinch_target_y = (points[0][1] + points[1][1]) / 2
        self.pan_pinch()
        if self.pinch_apply_timeout is None:
            self.pinch_apply_timeout = GLib.timeout_add(PINCH_APPLY_MS, self.apply_pinch_zoom)

    def pan_pinch(self):
        dx = self.pinch_target_x - self.pinch_applied_x
        dy = self.pinch_target_y - self.pinch_applied_y
        if dx == 0 and dy == 0:
            return
        self.offset_x += dx
        self.offset_y += dy
        self.pinch_applied_x = self.pinch_target_x
        self.pinch_applied_y = self.pinch_target_y
        geometry = self.display_geometry()
        if geometry is not None:
            self.clamp_offsets(geometry[3], geometry[4])
            self.image_display_image.queue_draw()

    def apply_pinch_zoom(self):
        self.pinch_apply_timeout = None
        if not self.pinching or self.pinch_target_zoom is None:
            return False
        current = self.get_current_scale()
        if current > 0 and abs(self.pinch_target_zoom / current - 1) < PINCH_ZOOM_DEADBAND:
            return False
        self.zoom_at_cursor(self.pinch_target_zoom, self.pinch_applied_x, self.pinch_applied_y)
        self.update_window_title()
        return False

    def end_pinch(self):
        if self.pinch_apply_timeout is not None:
            GLib.source_remove(self.pinch_apply_timeout)
            self.pinch_apply_timeout = None
        if self.pinching and self.pinch_target_zoom is not None:
            target = self.pinch_target_zoom
            self.pinch_target_zoom = None
            if abs(target - self.get_current_scale()) > 1e-9:
                self.zoom_at_cursor(target, self.pinch_applied_x, self.pinch_applied_y)
                self.update_window_title()
        self.pinching = False
        self.pinch_start_zoom = 0
        self.pinch_start_distance = 0
        self.pinch_target_zoom = None
        self.touch_state = 0

    def on_touch_event(self, widget, event):
        if event.type == Gdk.EventType.TOUCH_BEGIN:
            self.touch_points[event.touch.sequence] = (event.x, event.y)
            if len(self.touch_points) == 1:
                self.touch_state = 1
                self.touch_start_x = event.x
                self.touch_start_y = event.y
                self.touch_start_time = event.time
            else:
                self.touch_state = 0
                if len(self.touch_points) == 2:
                    self.start_pinch()
            return True
        elif event.type == Gdk.EventType.TOUCH_UPDATE:
            if event.touch.sequence in self.touch_points:
                self.touch_points[event.touch.sequence] = (event.x, event.y)
            if self.pinching:
                self.update_pinch()
                return True
            if self.touch_state == 1:
                dx = event.x - self.touch_start_x
                dy = event.y - self.touch_start_y
                if abs(dx) > TOUCH_SWIPE_THRESHOLD and abs(dx) > abs(dy):
                    if dx > 0:
                        self.previous_image()
                    else:
                        self.next_image()
                    self.last_tap_time = 0
                    self.touch_state = 0
                    return True
            return True
        elif event.type in (Gdk.EventType.TOUCH_END, Gdk.EventType.TOUCH_CANCEL):
            single_tap = (event.type == Gdk.EventType.TOUCH_END
                          and self.touch_state == 1
                          and len(self.touch_points) == 1)
            self.touch_points.pop(event.touch.sequence, None)
            if self.pinching:
                self.end_pinch()
            if single_tap:
                dx = event.x - self.touch_start_x
                dy = event.y - self.touch_start_y
                if (abs(dx) <= TOUCH_TAP_MAX_MOVE and abs(dy) <= TOUCH_TAP_MAX_MOVE
                        and event.time - self.touch_start_time <= TOUCH_TAP_MAX_MS):
                    self.handle_tap(event)
            if not self.touch_points:
                self.touch_state = 0
            return True
        return False

    def handle_tap(self, event):
        now = event.time or int(time.monotonic() * 1000)
        if (self.last_tap_time and now - self.last_tap_time <= TOUCH_DOUBLE_TAP_MS
                and abs(event.x - self.last_tap_x) <= TOUCH_DOUBLE_TAP_DIST
                and abs(event.y - self.last_tap_y) <= TOUCH_DOUBLE_TAP_DIST):
            self.last_tap_time = 0
            self.toggle_fullscreen()
        else:
            self.last_tap_time = now
            self.last_tap_x = event.x
            self.last_tap_y = event.y

    def rename_file(self, widget):
        if not (0 <= self.current_image_index < len(self.image_paths)):
            return
        current_file = os.path.join(self.image_directory, self.image_paths[self.current_image_index])
        dialog = Gtk.Dialog("Rename file", self.window, 0)
        dialog.add_button("Cancel", Gtk.ResponseType.CANCEL)
        dialog.add_button("OK", Gtk.ResponseType.OK)
        vbox = dialog.get_content_area()
        entry = Gtk.Entry()
        entry.set_text(os.path.basename(current_file))
        vbox.pack_start(entry, True, True, 0)
        dialog.show_all()
        response = dialog.run()
        new_name = None
        if response == Gtk.ResponseType.OK:
            new_name = entry.get_text()
        dialog.destroy()
        if new_name and new_name != os.path.basename(current_file):
            new_path = os.path.join(os.path.dirname(current_file), new_name)
            if os.path.exists(new_path):
                op = self.confirm_overwrite(new_name, new_path)
                if op != OP_REPLACE:
                    return
            try:
                self.thumb_cache.invalidate_path(current_file)
                os.rename(current_file, new_path)
                self.reload_images_preserving_current(new_name)
            except OSError as e:
                print(f"Error renaming file: {e}")

    def change_sort_order(self, order):
        self.sort_order = order
        self.sort_images()
        self.rebuild_gallery_after_reorder()
        self.current_image_index = 0
        self.selected_thumbnail_index = 0
        if self.image_paths:
             self.select_thumbnail(0)
        else:
             self.reload_images_preserving_current(None)

    def toggle_reverse_sort(self, widget):
        self.reverse_sort = widget.get_active()
        self.sort_images()
        self.rebuild_gallery_after_reorder()
        self.current_image_index = 0
        self.selected_thumbnail_index = 0
        if self.image_paths:
             self.select_thumbnail(0)
        else:
             self.reload_images_preserving_current(None)

    def rebuild_gallery_after_reorder(self):
        full_paths = [os.path.join(self.image_directory, f) for f in self.image_paths]
        self.thumb_cache.reindex(full_paths)
        self.reset_thumbnail_queue()
        self.clear_scroll_anchor()
        self._gallery_start = 0
        self._gallery_end = -1
        self._child_by_index.clear()
        for child in self.gallery_panel.get_children():
            self.gallery_panel.remove(child)

    def show_save_prompt(self, action_type="rotation"):
        self.pending_save_action = action_type
        if self.save_changes_button_box.get_parent() is None:
            self.overlay.add_overlay(self.save_changes_button_box)
        self.save_changes_button_box.show_all()

    def cancel_save_changes(self, widget=None):
        if self.save_changes_button_box.get_parent() is not None:
            self.overlay.remove(self.save_changes_button_box)
        
        if self.pending_save_action == "correction" and self.temp_corrected_file:
            if os.path.exists(self.temp_corrected_file):
                try:
                    os.remove(self.temp_corrected_file)
                except Exception as e:
                    print(f"Error removing temp file: {e}")
            self.temp_corrected_file = None
            self.reload_images_preserving_current(self.original_file_before_correction)
            self.original_file_before_correction = None
        
        self.pending_save_action = None

    def apply_save_changes(self, widget=None):
        if self.save_changes_button_box.get_parent() is not None:
            self.overlay.remove(self.save_changes_button_box)
        
        if self.pending_save_action == "rotation":
            self.save_as(None)
        elif self.pending_save_action == "correction":
            if self.temp_corrected_file and os.path.exists(self.temp_corrected_file):
                if self.original_file_before_correction:
                    original_path = os.path.join(self.image_directory, self.original_file_before_correction)
                else:
                    original_path = self.temp_corrected_file.replace(CORRECTION_SUFFIX, '', 1)
                self.save_corrected_file(self.temp_corrected_file, original_path)
        
        self.pending_save_action = None

    def save_corrected_file(self, corrected_file, default_name):
        dialog = Gtk.FileChooserDialog(
            title="Save corrected image",
            parent=self.window,
            action=Gtk.FileChooserAction.SAVE
        )
        dialog.add_buttons(Gtk.STOCK_CANCEL, Gtk.ResponseType.CANCEL, Gtk.STOCK_SAVE, Gtk.ResponseType.OK)
        dialog.set_do_overwrite_confirmation(True)
        dialog.set_current_name(os.path.basename(default_name))
        dialog.set_current_folder(os.path.dirname(default_name))
        response = dialog.run()
        if response == Gtk.ResponseType.OK:
            save_path = dialog.get_filename()
            if os.path.exists(save_path):
                op = self.confirm_overwrite(os.path.basename(save_path), save_path)
                if op != OP_REPLACE:
                    dialog.destroy()
                    return
            try:
                self.thumb_cache.invalidate_path(save_path)
                shutil.copy2(corrected_file, save_path)
                os.remove(corrected_file)
                self.temp_corrected_file = None
                self.reload_images_preserving_current(os.path.basename(save_path))
                self.show_temp_tooltip("Auto-correction saved")
            except Exception as e:
                self.show_temp_tooltip(f"Error saving: {e}")
        dialog.destroy()            

    def save_as(self, widget):
        if not (0 <= self.current_image_index < len(self.image_paths)):
            return
        current_file = os.path.join(self.image_directory, self.image_paths[self.current_image_index])
        filename = os.path.basename(current_file)
        filename_without_ext, current_ext = os.path.splitext(filename)
        current_ext = current_ext.lower().strip('.')
        is_svg = current_ext == 'svg'
        is_tiff = current_ext in ('tif', 'tiff')
        dialog = Gtk.FileChooserDialog(
            title="Save as",
            parent=self.window,
            action=Gtk.FileChooserAction.SAVE
        )
        dialog.add_buttons(Gtk.STOCK_CANCEL, Gtk.ResponseType.CANCEL, Gtk.STOCK_SAVE, Gtk.ResponseType.OK)
        dialog.set_do_overwrite_confirmation(True)
        dialog.set_current_name(filename)
        if self.last_destination_folder and os.path.isdir(self.last_destination_folder):
             dialog.set_current_folder(self.last_destination_folder)
        else:
             dialog.set_current_folder(self.image_directory)
        format_filters = dict(SAVE_FORMATS)
        if not is_svg:
            format_filters.pop('SVG', None)
        filter_objects = {}
        ext_filters = {}
        for name, ext in format_filters.items():
            file_filter = Gtk.FileFilter()
            file_filter.set_name(name)
            file_filter.add_pattern(f"*.{ext}")
            dialog.add_filter(file_filter)
            filter_objects[file_filter] = ext
            ext_filters[ext] = file_filter
        default_ext = SAVE_EXT_ALIASES.get(current_ext, current_ext)
        if default_ext not in ext_filters:
            default_ext = 'png'
        dialog.set_filter(ext_filters[default_ext])
        if default_ext != current_ext:
            dialog.set_current_name(f"{filename_without_ext}.{default_ext}")
        def on_filter_changed(dlg):
            selected = dlg.get_filter()
            ext = filter_objects.get(selected, default_ext)
            base = os.path.splitext(dlg.get_current_name())[0]
            dlg.set_current_name(f"{base}.{ext}")
        dialog.connect("notify::filter", lambda dlg, _: on_filter_changed(dlg))
        response = dialog.run()
        if response == Gtk.ResponseType.OK:
            new_path = dialog.get_filename()
            if new_path:
                 self.last_destination_folder = os.path.dirname(new_path)
            selected_filter = dialog.get_filter()
            ext = filter_objects.get(selected_filter, default_ext)
            new_path = os.path.splitext(new_path)[0] + f".{ext}"
            if os.path.exists(new_path):
                op = self.confirm_overwrite(os.path.basename(new_path), new_path)
                if op != OP_REPLACE:
                    dialog.destroy()
                    return
            try:
                if ((is_svg and ext == 'svg')
                        or (is_tiff and ext in ('tif', 'tiff')
                            and not hasattr(self, 'crop_data')
                            and self.current_rotation == 0)):
                    if new_path != current_file:
                        shutil.copy2(current_file, new_path)
                    self.update_file_list_after_save(os.path.basename(new_path))
                else:
                    try:
                        image = ImageOps.exif_transpose(Image.open(current_file))
                    except Exception:
                        if self.original_pixbuf is None:
                            raise
                        image = self.pixbuf_to_pil(self.original_pixbuf)
                    if self.current_rotation != 0:
                        image = image.rotate(self.current_rotation, expand=True)
                    if hasattr(self, 'crop_data'):
                        rel_x, rel_y, rel_w, rel_h = self.crop_data
                        w, h = image.size
                        crop_box = (
                            int(rel_x * w),
                            int(rel_y * h),
                            int((rel_x + rel_w) * w),
                            int((rel_y + rel_h) * h)
                        )
                        image = image.crop(crop_box)
                        delattr(self, 'crop_data')
                    exif_data = image.info.get('exif')
                    icc_profile = image.info.get('icc_profile')
                    allowed_modes = SAVE_MODE_COMPAT.get(ext)
                    if allowed_modes and image.mode not in allowed_modes:
                        target_mode = 'RGBA' if 'RGBA' in allowed_modes and 'A' in image.getbands() else 'RGB'
                        image = image.convert(target_mode)
                    if ext in ['jpg', 'jpeg']:
                        if image.mode in ['RGBA', 'LA', 'P']:
                            image = image.convert('RGB')
                        save_kwargs = {'format': 'JPEG', 'quality': SAVE_QUALITY, 'optimize': True}
                        if exif_data:
                            save_kwargs['exif'] = exif_data
                        if icc_profile:
                            save_kwargs['icc_profile'] = icc_profile
                    elif ext in ['tiff', 'tif']:
                        save_kwargs = {'format': 'TIFF', 'compression': 'lzw'}
                        if exif_data:
                            save_kwargs['exif'] = exif_data
                        if icc_profile:
                            save_kwargs['icc_profile'] = icc_profile
                    elif ext == 'png':
                        save_kwargs = {'format': 'PNG', 'optimize': True}
                        if exif_data:
                            save_kwargs['exif'] = exif_data
                        if icc_profile:
                            save_kwargs['icc_profile'] = icc_profile
                    elif ext == 'webp':
                        save_kwargs = {'format': 'WEBP', 'quality': SAVE_QUALITY, 'method': SAVE_WEBP_METHOD}
                        if exif_data:
                            save_kwargs['exif'] = exif_data
                        if icc_profile:
                            save_kwargs['icc_profile'] = icc_profile
                    elif ext == 'avif':
                        save_kwargs = {'format': 'AVIF', 'quality': SAVE_QUALITY}
                        if icc_profile:
                            save_kwargs['icc_profile'] = icc_profile
                    elif ext == 'jp2':
                        save_kwargs = {'format': 'JPEG2000'}
                        if icc_profile:
                            save_kwargs['icc_profile'] = icc_profile
                    elif ext == 'xbm':
                        image = image.convert('1')
                        save_kwargs = {'format': 'XBM'}
                    elif ext == 'msp':
                        image = image.convert('1')
                        save_kwargs = {'format': 'MSP'}
                    else:
                        save_kwargs = {'format': ext.upper()}
                        if icc_profile and ext not in ['bmp', 'ico', 'ppm']:
                            save_kwargs['icc_profile'] = icc_profile
                    image.save(new_path, **save_kwargs)
                    self.invalidate_thumbnail_for(new_path)
                    self.update_file_list_after_save(os.path.basename(new_path))
                    if new_path == current_file:
                        self.current_rotation = 0
                        self.display_image(current_file)
                self.show_temp_tooltip("Image saved")
            except Exception as e:
                print(f"Error saving: {e}")
                self.show_temp_tooltip("Error saving.")
        dialog.destroy()

    def rotate_image(self, direction):
        current_file = self.image_paths[self.current_image_index]
        ext = os.path.splitext(current_file)[1].lower()
        if ext in ROTATION_UNSUPPORTED_EXTS:
            self.show_temp_tooltip("Rotation is not supported for this format.")
            return

        if direction == 'clockwise':
            self.current_rotation = (self.current_rotation - 90) % 360
        else:
            self.current_rotation = (self.current_rotation + 90) % 360
        self.offset_x = 0
        self.offset_y = 0
        self.scale_and_set_image()
        self.update_window_title()
        self.show_save_prompt("rotation")

    def get_image_bounds(self):
        if self.current_animation is not None:
            return None
        geometry = self.display_geometry()
        if geometry is None:
            return None
        _, x_offset, y_offset, pixbuf_width, pixbuf_height = geometry
        return (x_offset, y_offset, pixbuf_width, pixbuf_height)

    def point_in_rect(self, x, y, rect):
        rx, ry, rw, rh = rect
        return rx <= x <= rx + rw and ry <= y <= ry + rh

    def start_crop_mode(self, widget):
        if not (0 <= self.current_image_index < len(self.image_paths)):
            return
        current_file = self.image_paths[self.current_image_index]
        ext = os.path.splitext(current_file)[1].lower()
        if ext in ('.svg', '.svgz'):
            self.show_temp_tooltip("Cropping is not supported for this format.")
            return
        bounds = self.get_image_bounds()
        if not bounds:
            return
        x, y, w, h = bounds
        margin = min(w, h) // CROP_INSET_DIVISOR
        self.crop_rect = (x + margin, y + margin, w - 2*margin, h - 2*margin)
        self.crop_mode = True
        if self.crop_overlay.get_parent() is None:
            self.overlay.add_overlay(self.crop_overlay)
        if self.crop_button_box.get_parent() is None:
            self.overlay.add_overlay(self.crop_button_box)
        self.crop_overlay.show()
        self.crop_button_box.show_all()    

    def on_crop_overlay_draw(self, widget, cr):
        if not self.crop_mode or not self.crop_rect:
            return False
        cx, cy, cw, ch = self.crop_rect
        cr.set_source_rgba(0.9, 0.6, 0.0, 0.9)
        cr.set_line_width(4)
        cr.rectangle(cx, cy, cw, ch)
        cr.stroke()
        handles = [
            (cx - self.handle_size//2, cy - self.handle_size//2),
            (cx + cw - self.handle_size//2, cy - self.handle_size//2),
            (cx - self.handle_size//2, cy + ch - self.handle_size//2),
            (cx + cw - self.handle_size//2, cy + ch - self.handle_size//2),
            (cx + cw//2 - self.handle_size//2, cy - self.handle_size//2),
            (cx + cw//2 - self.handle_size//2, cy + ch - self.handle_size//2),
            (cx - self.handle_size//2, cy + ch//2 - self.handle_size//2),
            (cx + cw - self.handle_size//2, cy + ch//2 - self.handle_size//2)
        ]
        for hx, hy in handles:
            cr.rectangle(hx, hy, self.handle_size, self.handle_size)
            cr.fill()
        return False

    def get_resize_handle(self, x, y):
        if not self.crop_rect:
            return None
        cx, cy, cw, ch = self.crop_rect
        handles = {
            'nw': (cx - self.handle_size//2, cy - self.handle_size//2, self.handle_size, self.handle_size),
            'ne': (cx + cw - self.handle_size//2, cy - self.handle_size//2, self.handle_size, self.handle_size),
            'sw': (cx - self.handle_size//2, cy + ch - self.handle_size//2, self.handle_size, self.handle_size),
            'se': (cx + cw - self.handle_size//2, cy + ch - self.handle_size//2, self.handle_size, self.handle_size),
            'n': (cx + cw//2 - self.handle_size//2, cy - self.handle_size//2, self.handle_size, self.handle_size),
            's': (cx + cw//2 - self.handle_size//2, cy + ch - self.handle_size//2, self.handle_size, self.handle_size),
            'w': (cx - self.handle_size//2, cy + ch//2 - self.handle_size//2, self.handle_size, self.handle_size),
            'e': (cx + cw - self.handle_size//2, cy + ch//2 - self.handle_size//2, self.handle_size, self.handle_size)
        }
        for handle, rect in handles.items():
            if self.point_in_rect(x, y, rect):
                return handle
        return None        

    def on_crop_button_press(self, widget, event):
        if not self.crop_mode or event.button != 1:
            return False
        self.resize_handle = self.get_resize_handle(event.x, event.y)
        if self.resize_handle:
            self.drag_start = (event.x, event.y)
            return True
        elif self.crop_rect and self.point_in_rect(event.x, event.y, self.crop_rect):
            self.resize_handle = 'move'
            self.drag_start = (event.x, event.y)
            return True
        return False

    def on_crop_button_release(self, widget, event):
        if self.crop_mode and event.button == 1:
            self.drag_start = None
            self.resize_handle = None
        return False

    def on_crop_motion_notify(self, widget, event):
        if not self.crop_mode or not self.drag_start or not self.resize_handle:
            return False
        bounds = self.get_image_bounds()
        if not bounds:
            return False
        img_x, img_y, img_w, img_h = bounds
        dx = event.x - self.drag_start[0]
        dy = event.y - self.drag_start[1]
        if self.crop_rect:
            cx, cy, cw, ch = self.crop_rect
            if self.resize_handle == 'move':
                new_x = max(img_x, min(img_x + img_w - cw, cx + dx))
                new_y = max(img_y, min(img_y + img_h - ch, cy + dy))
                self.crop_rect = (new_x, new_y, cw, ch)
            else:
                new_rect = [cx, cy, cw, ch]
                if 'n' in self.resize_handle:
                    new_rect[1] = max(img_y, cy + dy)
                    new_rect[3] = ch - (new_rect[1] - cy)
                if 's' in self.resize_handle:
                    new_rect[3] = min(img_y + img_h - cy, ch + dy)
                if 'w' in self.resize_handle:
                    new_rect[0] = max(img_x, cx + dx)
                    new_rect[2] = cw - (new_rect[0] - cx)
                if 'e' in self.resize_handle:
                    new_rect[2] = min(img_x + img_w - cx, cw + dx)
                if new_rect[2] > CROP_MIN_SIZE and new_rect[3] > CROP_MIN_SIZE:
                    self.crop_rect = tuple(new_rect)
            self.crop_overlay.queue_draw()
        self.drag_start = (event.x, event.y)
        return True

    def apply_crop(self, widget):
        if not self.crop_rect:
            return
        bounds = self.get_image_bounds()
        if not bounds:
            return
        img_x, img_y, img_w, img_h = bounds
        crop_x, crop_y, crop_w, crop_h = self.crop_rect
        rel_x = (crop_x - img_x) / img_w
        rel_y = (crop_y - img_y) / img_h
        rel_w = crop_w / img_w
        rel_h = crop_h / img_h
        rel_x = max(0, min(1, rel_x))
        rel_y = max(0, min(1, rel_y))
        rel_w = max(0, min(1 - rel_x, rel_w))
        rel_h = max(0, min(1 - rel_y, rel_h))
        self.crop_data = (rel_x, rel_y, rel_w, rel_h)
        self.crop_mode = False
        self.crop_rect = None
        if self.crop_overlay.get_parent() is not None:
            self.overlay.remove(self.crop_overlay)
        if self.crop_button_box.get_parent() is not None:
            self.overlay.remove(self.crop_button_box)
        self.save_as(None)

    def cancel_crop(self, widget=None):
        self.crop_mode = False
        self.crop_rect = None
        if self.crop_overlay.get_parent() is not None:
            self.overlay.remove(self.crop_overlay)
        if self.crop_button_box.get_parent() is not None:
            self.overlay.remove(self.crop_button_box)                

    def correct_image(self, widget):
        if not (0 <= self.current_image_index < len(self.image_paths)):
            return
        current_file = os.path.join(self.image_directory, self.image_paths[self.current_image_index])
        ext = os.path.splitext(current_file)[1].lower()
        if ext not in CORRECTABLE_EXTS:
            self.show_temp_tooltip("Auto-correction supports only JPG and PNG.")
            return
        if shutil.which(NCONVERT_BIN) is None:
            self.show_temp_tooltip(f"Error: {NCONVERT_BIN} not found.")
            return
        filename_without_ext, file_ext = os.path.splitext(current_file)
        temp_corrected = filename_without_ext + CORRECTION_SUFFIX + file_ext.lower()
        # a leftover _corr from an interrupted session — ask, don't silently overwrite
        if os.path.exists(temp_corrected):
            op = self.confirm_overwrite(os.path.basename(temp_corrected), temp_corrected)
            if op != OP_REPLACE:
                return
            try:
                os.remove(temp_corrected)
            except OSError as e:
                self.show_temp_tooltip(f"Could not remove the old temporary file: {e}")
                return
        try:
            self.original_file_before_correction = os.path.basename(current_file)
            original_exif = self.get_exif_data(current_file)
            shutil.copy2(current_file, temp_corrected)
            subprocess.run([NCONVERT_BIN] + list(NCONVERT_ARGS) + [temp_corrected], check=True)
            if original_exif and ext in ('.jpg', '.jpeg'):
                try:
                    corrected_image = Image.open(temp_corrected)
                    exif_data = Image.open(current_file).info.get('exif')
                    if exif_data:
                        corrected_image.save(temp_corrected, exif=exif_data, quality=SAVE_QUALITY, optimize=True)
                except Exception:
                    pass
            self.temp_corrected_file = temp_corrected
            self.reload_images_preserving_current(os.path.basename(temp_corrected))
            self.show_save_prompt("correction")
        except subprocess.CalledProcessError as e:
            self.cleanup_correction_temp(temp_corrected)
            self.show_temp_tooltip(f"{NCONVERT_BIN} error: {e}")
        except Exception as e:
            self.cleanup_correction_temp(temp_corrected)
            self.show_temp_tooltip(f"Error during auto-correction: {e}")

    def cleanup_correction_temp(self, temp_path):
        """Remove the correction temp file if it remains."""
        if temp_path and os.path.exists(temp_path):
            try:
                os.remove(temp_path)
            except OSError:
                pass
        if self.temp_corrected_file == temp_path:
            self.temp_corrected_file = None

    def export_to_desktop(self, widget):
        if not (0 <= self.current_image_index < len(self.image_paths)):
            return
        current_file = os.path.join(self.image_directory, self.image_paths[self.current_image_index])
        desktop_path = os.path.join(os.path.expanduser('~'), 'Desktop')
        if not os.path.isdir(desktop_path):
            self.show_temp_tooltip("Desktop directory not found")
            return
        try:
            shutil.copy2(current_file, desktop_path)
            self.show_temp_tooltip("Copied to Desktop")
        except Exception as e:
            print(f"Error exporting to desktop: {e}")
            self.show_temp_tooltip(f"Export error: {e}")

    def print_image(self, widget):
        if not (0 <= self.current_image_index < len(self.image_paths)):
            return
        current_file = os.path.join(self.image_directory, self.image_paths[self.current_image_index])
        print_op = Gtk.PrintOperation()
        print_op.set_job_name(f"Print {os.path.basename(current_file)}")
        print_op.connect('draw-page', partial(self.on_draw_page, filename=current_file))
        res = print_op.run(Gtk.PrintOperationAction.PRINT_DIALOG, self.window)
        if res == Gtk.PrintOperationResult.ERROR:
            print("Error during print operation.")
        elif res == Gtk.PrintOperationResult.APPLY:
            print("Print settings applied.")

    def on_draw_page(self, operation, context, page_nr, filename):
        try:
            pixbuf = GdkPixbuf.Pixbuf.new_from_file(filename)
            cairo_context = context.get_cairo_context()
            width = context.get_width()
            height = context.get_height()
            pixbuf_width = pixbuf.get_width()
            pixbuf_height = pixbuf.get_height()
            scale_w = width / pixbuf_width
            scale_h = height / pixbuf_height
            scale = min(scale_w, scale_h)
            new_width = pixbuf_width * scale
            new_height = pixbuf_height * scale
            x_offset = (width - new_width) / 2
            y_offset = (height - new_height) / 2
            Gdk.cairo_set_source_pixbuf(cairo_context, pixbuf, x_offset, y_offset)
            cairo_context.paint()
        except GLib.Error as e:
            print(f"Error drawing page for printing: {e.message}")
        except Exception as e:
            print(f"An unexpected error occurred in on_draw_page: {e}")

    def show_properties(self, widget):
        if not (0 <= self.current_image_index < len(self.image_paths)):
            return
        current_file = os.path.join(self.image_directory, self.image_paths[self.current_image_index])
        try:
            image = Image.open(current_file)
            try:
                file_size = os.path.getsize(current_file)
            except OSError:
                file_size = 0
            info = f"File name: {os.path.basename(current_file)}\n"
            info += f"Path: {current_file}\n"
            info += f"File size: {format_filesize(file_size)}\n"
            info += f"Resolution: {image.width}x{image.height} pixels\n"
            info += f"Format: {image.format}\n"
            if hasattr(image, 'mode'):
                info += f"Color model: {image.mode}\n"
            exif_dict = self.get_exif_data(current_file)
            exif_info = self.format_exif_data(exif_dict)
            if exif_info:
                info += f"\n--- EXIF data ---\n{exif_info}"
            
            menu = Gtk.Menu()
            menu_item = Gtk.MenuItem()
            scrolled = Gtk.ScrolledWindow()
            scrolled.set_min_content_width(PROPERTIES_MIN_WIDTH)
            scrolled.set_min_content_height(PROPERTIES_MIN_HEIGHT)
            scrolled.set_max_content_height(PROPERTIES_MAX_HEIGHT)
            scrolled.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
            label = Gtk.Label(label=info)
            label.set_line_wrap(True)
            label.set_selectable(True)
            label.set_margin_start(1)
            label.set_margin_end(1)
            label.set_margin_top(5)
            label.set_margin_bottom(5)
            scrolled.add(label)
            menu_item.add(scrolled)
            menu.append(menu_item)
            menu.show_all()
            menu.popup_at_pointer(None)
        except Exception as e:
            print(f"Could not get properties for {current_file}: {e}")
            self.show_temp_tooltip(f"Error: {str(e)}")

if __name__ == "__main__":
    if os.environ.get('WAYLAND_DISPLAY'):
        print('os-imv: Wayland session: the compositor sets the window position', file=sys.stderr)
    viewer = OSImageViewer()
    viewer.window.show_all()
    Gtk.main()
