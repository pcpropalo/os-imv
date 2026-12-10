## os-imv

os-imv is a GTK 3 image viewer in a single Python file — no install, run
it as is. The current image sits beside a scrolling thumbnail gallery,
with light editing and file operations in the same window.

> Status **Alpha** (v26.12). Interfaces and CLI flags may change.

#### Features

- Inline editing: rotate, crop, one-click auto-correction through
  `nconvert`, and save as another format — EXIF and ICC data carry over
  where possible.
- File operations from the gallery: select a range, then copy, move or
  trash it; rename the current file — all without leaving the viewer.
- Live folder: files added, removed or renamed elsewhere appear in the
  gallery without a restart.
- Slideshow with pause, a properties panel with EXIF details, and
  full-screen viewing.
- Touchscreen gestures: swipe through the folder, pinch to zoom,
  double-tap for fullscreen.

#### Demo
![screenshot](demo/os-imv.png)

#### Run
```shell
cd /tmp
curl -O https://raw.githubusercontent.com/pcpropalo/os-imv/main/os-imv.py
chmod +x os-imv.py
./os-imv.py
```
> Other local-run examples:
> - Open a folder:           `./os-imv.py ~/Pictures/2026`
> - Open at a specific file: `./os-imv.py ~/Pictures/2026/DSC_0001.jpg`
> - Open the current folder: `./os-imv.py`  (no argument)

#### Dependencies

Not all of them are in your distribution's base set; install the missing
ones separately:

Required:

- `python`, `python-cairo`, `pango`
- `python-gobject`, `gtk3`
- `python-pillow`, `python-psutil`
- `gdk-pixbuf2` with loaders for the formats you open

Optional:

- `librsvg`, `libwebp`, `libavif`, `libheif`, `libjxl`, `openjpeg2`,
  `openexr` — loaders for SVG, WebP, AVIF, HEIC/HEIF, JPEG XL, JPEG 2000
  and OpenEXR; install the ones for the formats you actually open.
- `nconvert` (AUR) — only for the auto-correction action.

#### Usage / Options

The only argument is positional and optional:

```
./os-imv.py [PATH]
  PATH  a directory, or an image file inside a directory.
        If omitted, the current working directory is used.
        If the directory has no images, an Open dialog is shown on startup.
```

There are no other command-line options.

#### Desktop integration

To launch from the menu, save the text below as
`~/.local/share/applications/os-imv.desktop` and replace
**`/absolute/path/to/...`** with the real full path — `~` and relative
paths are not expanded in `Exec`. If the entry does not appear, log out
and back in.

```ini
[Desktop Entry]
Type=Application
Name=os-imv
Comment=Browse and lightly edit images
Exec=/absolute/path/to/os-imv.py %f
Icon=image-x-generic
Terminal=false
Categories=Graphics;Viewer;
MimeType=image/*;
```

#### Configuration

No config file — window and thumbnail sizes, zoom steps, slideshow
interval and the `nconvert` auto-correction command are in the
`CONFIGURATION` block at the top of the script; edit values in place.

#### License
MIT — see [LICENSE](LICENSE).
