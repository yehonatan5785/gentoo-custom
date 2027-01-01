# BatchLark

BatchLark is a PyQt6 desktop application for batch document, audio, video and
image conversion, plus OCR processing for scanned PDFs. It detects the
external conversion tools available on the system.

## Features

- Document conversion through Pandoc, Poppler and LibreOffice.
- Audio conversion and audio extraction from video through FFmpeg. One batch
  can contain audio and video files together; supported audio inputs include
  WMA, MP3, WAV, FLAC, AAC, M4A, OGG and Opus.
- Output format and quality controls, metadata preservation where supported,
  progress updates, cancellation, and per-file failure handling.
- Image conversion and resizing through ImageMagick.
- Searchable PDF creation through OCRmyPDF, Tesseract and Ghostscript.
- An optional frameless titlebar with decoration-aware Frost/Aurorae, Breeze,
  Oxygen and neutral fallback caption controls; rounded corners; and
  theme-aware translucency and blur.

## Theme support and USE flags

The `frost` and `kvantum` flags are both default-off.

- `frost` installs the Frost theme dependency and activates it in BatchLark
  before Qt initializes its style. It is process-local and does not change KDE
  settings for other applications. `FROST_KVANTUM_THEME=system` opts out for a
  single launch; `FROST_KVANTUM_THEME=FrostLight` and `FrostDark` select an
  explicit variant.
- `kvantum` selects enhanced Kvantum with application-managed rounded blur
  support. It does not install or activate Frost. When another Qt style is
  active, BatchLark keeps that style's native opaque/translucent behavior.

With only `frost` enabled, Frost's `kvantum` dependency brings in enhanced
Kvantum. With only `kvantum` enabled, enhanced Kvantum is available without
Frost assets. With both enabled, BatchLark activates Frost locally and uses the
enhanced blur capability. With neither, BatchLark has no Frost or Kvantum
dependency and standard styles such as Breeze and Oxygen remain available.

The caption artwork follows the KWin decoration, independently of the Qt
application style. Select the matching Frost Light or Dark and left/right
decoration variant for the application surface. Restart BatchLark after
changing the colour scheme, Qt style or KWin decoration.

## Install

Review dependencies and USE settings first:

```sh
emerge -pv app-misc/batchlark::gentoo-custom
```

Enable the desired per-package flags in `/etc/portage/package.use`, for
example:

```text
app-misc/batchlark::gentoo-custom frost kvantum
```

Then install:

```sh
sudo emerge -av app-misc/batchlark::gentoo-custom
```

FFmpeg, Pandoc, Poppler, LibreOffice, ImageMagick and OCR tools are detected
independently; install the backends needed for the corresponding converter.

## Tests

The ebuild runs the bundled PyQt6 regression suite in its `test` phase. It
covers conversion command construction, mixed audio/video batches,
corrupt-file isolation, progress, metadata mapping, output safety, caption
states, decoration metric refresh, titlebar geometry, blur setup, and quit
handling with active jobs.
