"""
Welcome overlay: what the user sees when ARIbrain starts.

A dimmed layer over the main window, which is still empty at that point,
with one centred card on top. The card has two pages:

- Start: New analysis, Open project and Try the demo data.
- New analysis: statistic map, map type (with degrees of freedom for
  t-maps), background, and a preview of the chosen map.

A .nii / .nii.gz or .ari file dropped anywhere on the window is accepted
on either page. Run analysis hands the choices to
BrainNav.start_new_analysis; Open project hands the file to
BrainNav.open_project_file.

File > New analysis and File > Open project come here too once a session
is loaded. The card then has a Close button back to that session, and
asks before anything replaces it.
"""

import os
import re

import nibabel as nib
import numpy as np
from PyQt5.QtCore import QEvent, Qt, QTimer
from PyQt5.QtGui import QColor, QImage, QPainter, QPixmap
from PyQt5.QtWidgets import (
    QApplication, QButtonGroup, QComboBox, QDoubleSpinBox, QFileDialog, QFrame,
    QHBoxLayout, QLabel, QLineEdit, QMessageBox, QPushButton, QRadioButton,
    QStackedWidget, QVBoxLayout, QWidget,
)

from ari_application import get_package_dir


# Same palette as the sidebar (left_side_bar.py)
_CARD_BG   = "#0b1f16"
_PANEL_BG  = "#122b1f"
_BORDER    = "#1f4a35"
_ACCENT    = "#7fd1a8"
_TEXT      = "#dfe6e2"
_TEXT_DIM  = "#8a9a92"
_ERROR     = "#ef8a80"
_DIM_ALPHA = 170  # how dark the layer over the main window is (0-255)

_PREVIEW_BOX = 150  # px, each preview slice fits in a square this size

# Pause between lifting the overlay and starting a load, so the window is
# redrawn without the card before the load blocks the event loop.
_REPAINT_PAUSE_MS = 50

START_PAGE, FORM_PAGE = 0, 1

MAP_TYPES = (('z', 'z-map'), ('t', 't-map'), ('p', 'p-map'))

# (label, BrainNav start_input['show_template'])
BACKGROUNDS = (
    ('Raw data (the statistic map itself)', 'raw_data'),
    ('MNI template T1', 'mni_icbm152_t1.nii'),
    ('MNI template GM', 'mni_icbm152_gm.nii'),
)

NIFTI_SUFFIXES = ('.nii', '.nii.gz')
PROJECT_SUFFIX = '.ari'


def demo_map_path():
    return os.path.join(get_package_dir(), 'public', 'demo_data', 'z.nii')


def build_start_input(data_path, file_type, tdf, show_template):
    """The start_input dict BrainNav.start_new_analysis expects."""
    package_dir = get_package_dir()
    return {
        'data_dir': data_path,
        'file_type': file_type,
        'map_type': f'{file_type}-map',
        'tdf': tdf if file_type == 't' else None,
        'template_dir': os.path.join(package_dir, 'public', 'templates'),
        'template_mask_fp': os.path.join(
            package_dir, 'public', 'template_masks', 'mni_template_icbm152_inmask.nii'),
        'show_template': show_template,
    }


# SPM writes no NIfTI intent but describes t-maps as "SPM{T_[27.0]} - ..."
_SPM_T = re.compile(r'SPM\{T_\[([0-9]+(?:\.[0-9]+)?)\]\}')


def detect_map_type(header):
    """
    Read the map type, and for t-maps the degrees of freedom, from a NIfTI
    header. Returns (file_type, df): file_type is 'z', 't', 'p' or None,
    df is a positive number or None.
    """
    try:
        intent, params, _ = header.get_intent()
    except Exception:
        intent, params = 'none', ()

    if intent == 't test':
        df = float(params[0]) if params and params[0] > 0 else None
        return 't', df
    if intent == 'z score':
        return 'z', None
    if intent == 'p value':
        return 'p', None

    try:
        descrip = header['descrip'].item().decode('utf-8', 'ignore')
    except Exception:
        descrip = ''
    match = _SPM_T.search(descrip)
    if match:
        df = float(match.group(1))
        return 't', (df if df > 0 else None)
    return None, None


def is_3d(shape):
    """A single volume: 3D, or 4D with one time point."""
    return len(shape) == 3 or (len(shape) == 4 and shape[3] == 1)


def preview_slices(img, box=_PREVIEW_BOX):
    """
    Grey-scale pixmaps of the sagittal, coronal and axial slices through the
    centre of a 3D image, shown in RAS orientation (superior up, left on the
    left) and scaled to fit a box x box square at the voxels' true aspect.
    """
    canon = nib.as_closest_canonical(img)
    data = np.squeeze(np.asanyarray(canon.dataobj)).astype(np.float32)
    zx, zy, zz = (float(z) for z in canon.header.get_zooms()[:3])
    nx, ny, nz = data.shape

    # Background (0 or NaN) stays black; everything else is spread over the
    # brighter part of the grey range, clipped at the 2nd and 98th percentile.
    inside = np.isfinite(data) & (data != 0)
    values = data[inside]
    lo, hi = np.percentile(values, [2, 98]) if values.size else (0.0, 1.0)
    if hi <= lo:
        hi = lo + 1.0

    def to_pixmap(plane, plane_inside, zoom_cols, zoom_rows):
        scaled = np.clip((plane - lo) / (hi - lo), 0, 1) * 215 + 40
        grey = np.where(plane_inside, scaled, 0).astype(np.uint8)
        grey = np.ascontiguousarray(grey)
        rows, cols = grey.shape
        image = QImage(grey.data, cols, rows, cols, QImage.Format_Grayscale8).copy()
        width, height = cols * zoom_cols, rows * zoom_rows
        factor = box / max(width, height)
        return QPixmap.fromImage(image).scaled(
            max(1, round(width * factor)), max(1, round(height * factor)),
            Qt.IgnoreAspectRatio, Qt.SmoothTransformation)

    # Rows run top to bottom, so each plane is transposed then flipped
    sag = (data[nx // 2, :, :].T[::-1], inside[nx // 2, :, :].T[::-1], zy, zz)
    cor = (data[:, ny // 2, :].T[::-1], inside[:, ny // 2, :].T[::-1], zx, zz)
    axi = (data[:, :, nz // 2].T[::-1], inside[:, :, nz // 2].T[::-1], zx, zy)
    return [to_pixmap(*plane) for plane in (sag, cor, axi)]


def describe_image(img):
    """One line on the grid and data type of a NIfTI image."""
    shape = img.shape[:3]
    zooms = img.header.get_zooms()[:3]
    axcodes = ''.join(nib.aff2axcodes(img.affine))
    return (f"{' × '.join(str(n) for n in shape)} voxels  ·  "
            f"{' × '.join(f'{float(z):g}' for z in zooms)} mm  ·  "
            f"{img.get_data_dtype()}  ·  {axcodes}")


_STYLE = f"""
QFrame#welcomeCard {{
    background: {_CARD_BG};
    border: 1px solid {_BORDER};
    border-radius: 14px;
}}
QFrame#welcomeCard[dragging="true"] {{
    border: 2px dashed {_ACCENT};
}}
QStackedWidget#welcomePages, QWidget#welcomePage {{
    background: transparent;
}}
QFrame#welcomeCard QLabel {{
    color: {_TEXT};
    background: transparent;
    border: none;
}}
QFrame#welcomeCard QLabel#title {{ font-size: 30px; font-weight: 600; }}
QFrame#welcomeCard QLabel#heading {{ font-size: 20px; font-weight: 600; }}
QFrame#welcomeCard QLabel#subtitle,
QFrame#welcomeCard QLabel#hint,
QFrame#welcomeCard QLabel#caption,
QFrame#welcomeCard QLabel#choiceDetail {{ color: {_TEXT_DIM}; }}
QFrame#welcomeCard QLabel#caption {{ font-size: 11px; }}
QFrame#welcomeCard QLabel#section {{
    color: {_TEXT_DIM};
    font-size: 11px;
    font-weight: 600;
    letter-spacing: 1px;
}}
QFrame#welcomeCard QLabel#error {{ color: {_ERROR}; }}
QFrame#welcomeCard QLabel#choiceTitle {{ font-size: 16px; font-weight: 600; }}
QFrame#welcomeCard QLabel#slice {{ background: #000000; border-radius: 6px; }}
QFrame#welcomeCard QFrame#preview {{
    background: {_PANEL_BG};
    border-radius: 10px;
}}
QFrame#welcomeCard QPushButton {{
    background: {_PANEL_BG};
    color: {_TEXT};
    border: 1px solid {_BORDER};
    border-radius: 8px;
    padding: 8px 16px;
}}
QFrame#welcomeCard QPushButton:hover {{ border-color: {_ACCENT}; }}
QFrame#welcomeCard QPushButton#primary,
QFrame#welcomeCard QPushButton#choicePrimary {{
    border: 1px solid {_ACCENT};
}}
QFrame#welcomeCard QPushButton#primary {{
    background: {_ACCENT};
    color: {_CARD_BG};
    font-weight: 600;
}}
QFrame#welcomeCard QPushButton#primary:hover {{ background: #9be0bd; }}
QFrame#welcomeCard QPushButton#primary:disabled {{
    background: #2c4639;
    border-color: #2c4639;
    color: #6f8279;
}}
QFrame#welcomeCard QPushButton#link {{
    background: transparent;
    border: none;
    color: {_ACCENT};
    padding: 4px 0px;
}}
QFrame#welcomeCard QPushButton#link:hover {{ text-decoration: underline; }}
QFrame#welcomeCard QRadioButton {{ color: {_TEXT}; spacing: 6px; }}
"""


class WelcomeOverlay(QWidget):
    """
    The dimmed layer and the welcome card. A child of BrainNav that covers
    the whole window; while it is open the window underneath is disabled.
    """

    def __init__(self, brain_nav):
        super().__init__(brain_nav)
        self.brain_nav = brain_nav
        self.map_path = None  # the statistic map chosen on the form, once valid

        self.setAcceptDrops(True)
        self.setFocusPolicy(Qt.StrongFocus)  # so Esc reaches keyPressEvent
        self.hide()
        # Nothing to show in the 3D view yet; see _show_3d_view
        brain_nav.threeDviewer.cluster_3d_view.hide()
        # Follow the window's size while open
        brain_nav.installEventFilter(self)

        self.card = QFrame()
        self.card.setObjectName('welcomeCard')
        self.card.setFixedWidth(640)
        self.card.setStyleSheet(_STYLE)

        self.pages = QStackedWidget()
        self.pages.setObjectName('welcomePages')
        self.pages.addWidget(self._build_start_page())
        self.pages.addWidget(self._build_form_page())

        # Back to the loaded session; only shown when there is one
        self.close_button = QPushButton('Close')
        self.close_button.setObjectName('link')
        self.close_button.setCursor(Qt.PointingHandCursor)
        self.close_button.setToolTip('Back to the current session (Esc)')
        self.close_button.clicked.connect(self.dismiss)
        self.close_button.hide()

        card_layout = QVBoxLayout(self.card)
        card_layout.setContentsMargins(32, 28, 32, 28)
        card_layout.addWidget(self.close_button, alignment=Qt.AlignRight)
        card_layout.addWidget(self.pages)

        layout = QVBoxLayout(self)
        layout.addStretch()
        layout.addWidget(self.card, alignment=Qt.AlignHCenter)
        layout.addStretch()

    # ------------------------------------------------------------------
    # Pages
    # ------------------------------------------------------------------

    def _build_start_page(self):
        page = QWidget()
        page.setObjectName('welcomePage')
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)

        title = QLabel('ARIbrain')
        title.setObjectName('title')
        subtitle = QLabel('All-Resolutions Inference for fMRI statistical maps')
        subtitle.setObjectName('subtitle')
        layout.addWidget(title)
        layout.addWidget(subtitle)
        layout.addSpacing(22)

        choices = QHBoxLayout()
        choices.setSpacing(14)
        new_button = self._choice_button(
            'New analysis', 'Start from a statistic map\n(.nii or .nii.gz)', primary=True)
        new_button.clicked.connect(self.show_form)
        open_button = self._choice_button(
            'Open project…', 'Continue from a saved\nARIbrain project (.ari)')
        open_button.clicked.connect(lambda: self.open_project())
        choices.addWidget(new_button)
        choices.addWidget(open_button)
        layout.addLayout(choices)
        layout.addSpacing(14)

        hint = QLabel('You can also drop a statistic map or a project file onto this window.')
        hint.setObjectName('hint')
        hint.setWordWrap(True)
        layout.addWidget(hint)

        demo_button = QPushButton('Try the demo data')
        demo_button.setObjectName('link')
        demo_button.setCursor(Qt.PointingHandCursor)
        demo_button.clicked.connect(self._try_demo)
        layout.addWidget(demo_button, alignment=Qt.AlignLeft)

        self.start_error = QLabel()
        self.start_error.setObjectName('error')
        self.start_error.setWordWrap(True)
        self.start_error.hide()
        layout.addWidget(self.start_error)
        return page

    def _build_form_page(self):
        page = QWidget()
        page.setObjectName('welcomePage')
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)

        heading = QLabel('New analysis')
        heading.setObjectName('heading')
        layout.addWidget(heading)
        layout.addSpacing(10)

        # Statistic map
        layout.addWidget(self._section_label('STATISTIC MAP'))
        path_row = QHBoxLayout()
        self.path_edit = QLineEdit()
        self.path_edit.setPlaceholderText('Choose or drop a .nii or .nii.gz file')
        # Drops go to the overlay, which handles files of every kind
        self.path_edit.setAcceptDrops(False)
        self.path_edit.editingFinished.connect(self._path_edited)
        browse_button = QPushButton('Browse…')
        browse_button.clicked.connect(self._browse_map)
        path_row.addWidget(self.path_edit, stretch=1)
        path_row.addWidget(browse_button)
        layout.addLayout(path_row)
        self.map_error = QLabel()
        self.map_error.setObjectName('error')
        self.map_error.setWordWrap(True)
        self.map_error.hide()
        layout.addWidget(self.map_error)
        layout.addSpacing(10)

        # Map type
        layout.addWidget(self._section_label('MAP TYPE'))
        type_row = QHBoxLayout()
        type_row.setSpacing(18)
        self.type_group = QButtonGroup(self)
        self.type_buttons = {}
        for file_type, label in MAP_TYPES:
            button = QRadioButton(label)
            self.type_group.addButton(button)
            self.type_buttons[file_type] = button
            type_row.addWidget(button)
            if file_type == 't':
                self.df_spin = QDoubleSpinBox()
                self.df_spin.setDecimals(2)
                self.df_spin.setRange(0, 1_000_000)
                self.df_spin.setSpecialValueText('df')  # shown while 0, i.e. not set
                self.df_spin.setToolTip('Degrees of freedom of the t-map')
                self.df_spin.setFixedWidth(90)
                self.df_spin.valueChanged.connect(self._update_run_button)
                type_row.addWidget(self.df_spin)
        type_row.addStretch()
        self.type_group.buttonToggled.connect(self._type_changed)
        layout.addLayout(type_row)
        self.type_note = QLabel()
        self.type_note.setObjectName('hint')
        self.type_note.setWordWrap(True)
        layout.addWidget(self.type_note)
        layout.addSpacing(10)

        # Background
        layout.addWidget(self._section_label('BACKGROUND'))
        self.background_combo = QComboBox()
        for label, value in BACKGROUNDS:
            self.background_combo.addItem(label, value)
        layout.addWidget(self.background_combo)
        layout.addSpacing(14)

        # Preview of the chosen map
        self.preview = QFrame()
        self.preview.setObjectName('preview')
        preview_layout = QVBoxLayout(self.preview)
        preview_layout.setContentsMargins(14, 12, 14, 12)
        slices_row = QHBoxLayout()
        slices_row.setSpacing(10)
        self.slice_labels = []
        for name in ('Sagittal', 'Coronal', 'Axial'):
            column = QVBoxLayout()
            column.setSpacing(4)
            image = QLabel()
            image.setObjectName('slice')
            image.setFixedSize(_PREVIEW_BOX, _PREVIEW_BOX)
            image.setAlignment(Qt.AlignCenter)
            caption = QLabel(name)
            caption.setObjectName('caption')
            caption.setAlignment(Qt.AlignCenter)
            column.addWidget(image)
            column.addWidget(caption)
            slices_row.addLayout(column)
            self.slice_labels.append(image)
        preview_layout.addLayout(slices_row)
        self.preview_info = QLabel()
        self.preview_info.setObjectName('hint')
        self.preview_info.setAlignment(Qt.AlignCenter)
        preview_layout.addWidget(self.preview_info)
        self.preview.hide()
        layout.addWidget(self.preview)

        self.form_error = QLabel()
        self.form_error.setObjectName('error')
        self.form_error.setWordWrap(True)
        self.form_error.hide()
        layout.addWidget(self.form_error)
        layout.addSpacing(10)

        # Buttons
        button_row = QHBoxLayout()
        self.run_hint = QLabel()
        self.run_hint.setObjectName('hint')
        back_button = QPushButton('Back')
        back_button.clicked.connect(self.show_start)
        self.run_button = QPushButton('Run analysis')
        self.run_button.setObjectName('primary')
        self.run_button.setCursor(Qt.PointingHandCursor)
        self.run_button.clicked.connect(self._run_analysis)
        button_row.addWidget(self.run_hint, stretch=1)
        button_row.addWidget(back_button)
        button_row.addWidget(self.run_button)
        layout.addLayout(button_row)

        self._clear_map()
        return page

    @staticmethod
    def _section_label(text):
        label = QLabel(text)
        label.setObjectName('section')
        return label

    @staticmethod
    def _choice_button(title, detail, primary=False):
        """A large button with a title and a line of explanation."""
        button = QPushButton()
        button.setObjectName('choicePrimary' if primary else 'choice')
        button.setCursor(Qt.PointingHandCursor)
        button.setMinimumHeight(96)
        layout = QVBoxLayout(button)
        layout.setContentsMargins(18, 14, 18, 14)
        layout.setSpacing(4)
        title_label = QLabel(title)
        title_label.setObjectName('choiceTitle')
        detail_label = QLabel(detail)
        detail_label.setObjectName('choiceDetail')
        for label in (title_label, detail_label):
            label.setAttribute(Qt.WA_TransparentForMouseEvents)
            layout.addWidget(label)
        layout.addStretch()
        return button

    # ------------------------------------------------------------------
    # Showing and hiding
    # ------------------------------------------------------------------

    def show_welcome(self, page=START_PAGE, error=None):
        """Dim the window and show the card on the given page."""
        self.setGeometry(self.brain_nav.rect())
        self.close_button.setVisible(self.brain_nav.has_session())
        self.pages.setCurrentIndex(page)
        target = self.start_error if page == START_PAGE else self.form_error
        for label in (self.start_error, self.form_error):
            label.setVisible(label is target and bool(error))
        target.setText(error or '')
        self._block_window(True)
        self.show()
        self.raise_()
        self.setFocus()

    def dismiss(self):
        self.hide()
        self._block_window(False)
        self._show_3d_view()

    def show_new_analysis(self):
        """File > New analysis: the form, emptied, over the current window."""
        self.path_edit.clear()
        self._clear_map()
        self.show_welcome(FORM_PAGE)

    def show_start(self):
        self.start_error.hide()
        self.pages.setCurrentIndex(START_PAGE)

    def show_form(self):
        self.form_error.hide()
        self.pages.setCurrentIndex(FORM_PAGE)

    def _block_window(self, blocked):
        """
        Disable the window under the overlay, or enable it again. The 3D
        view is hidden here and shown again by _show_3d_view.
        """
        bn = self.brain_nav
        bn.centralWidget().setEnabled(not blocked)
        bn.menuBar().setEnabled(not blocked)
        if blocked:
            # VTK renders into a native view, which macOS draws on top of
            # ordinary widgets: it would poke through the dimmed layer.
            bn.threeDviewer.cluster_3d_view.hide()

    def _show_3d_view(self):
        """
        Show the 3D view once a session gives it a scene. Shown any earlier,
        the native view flashes an empty frame until ARI has drawn the brain.
        """
        if self.brain_nav.has_session():
            view = self.brain_nav.threeDviewer.cluster_3d_view
            view.show()
            view.render()

    # ------------------------------------------------------------------
    # The statistic map
    # ------------------------------------------------------------------

    def _browse_map(self):
        path, _ = QFileDialog.getOpenFileName(
            self.brain_nav, 'Choose a statistic map', '',
            'NIfTI files (*.nii *.nii.gz);;All files (*)')
        if path:
            self.set_map(path)

    def _path_edited(self):
        path = self.path_edit.text().strip()
        if path != (self.map_path or ''):
            self.set_map(path)

    def set_map(self, path):
        """
        Check the file, show its preview and read its map type from the
        header. The form only accepts a single 3D NIfTI volume.
        """
        path = os.path.expanduser(path.strip())
        self._clear_map()
        self.path_edit.setText(path)
        if not path:
            return

        if not path.lower().endswith(NIFTI_SUFFIXES):
            return self._map_problem('Choose a NIfTI file (.nii or .nii.gz).')
        if not os.path.isfile(path):
            return self._map_problem('File not found.')
        try:
            img = nib.load(path)
            if not is_3d(img.shape):
                return self._map_problem(
                    f'This file holds {img.shape} voxels; ARIbrain needs a single 3D map.')
            pixmaps = preview_slices(img)
        except Exception as e:
            return self._map_problem(f'Could not read this file: {e}')

        self.map_path = path
        for label, pixmap in zip(self.slice_labels, pixmaps):
            label.setPixmap(pixmap)
        self.preview_info.setText(describe_image(img))
        self.preview.show()

        file_type, df = detect_map_type(img.header)
        if file_type is None:
            self.type_note.setText(
                "The file header doesn't say which kind of map this is: choose one.")
        else:
            self.type_buttons[file_type].setChecked(True)
            if file_type == 't' and df:
                self.df_spin.setValue(df)
                self.type_note.setText('Map type and degrees of freedom read from the file header.')
            else:
                self.type_note.setText('Map type read from the file header.')
        self._update_run_button()

    def _clear_map(self):
        self.map_path = None
        self.map_error.hide()
        self.form_error.hide()
        self.preview.hide()
        for label in self.slice_labels:
            label.clear()
        # Unset the map type: an exclusive group won't uncheck its last button
        self.type_group.setExclusive(False)
        for button in self.type_buttons.values():
            button.setChecked(False)
        self.type_group.setExclusive(True)
        self.df_spin.setValue(0)
        self.type_note.setText('')
        self._type_changed()

    def _map_problem(self, message):
        self.map_error.setText(message)
        self.map_error.show()
        self._update_run_button()

    def _checked_type(self):
        for file_type, button in self.type_buttons.items():
            if button.isChecked():
                return file_type
        return None

    def _type_changed(self, *_):
        self.df_spin.setEnabled(self._checked_type() == 't')
        self._update_run_button()

    def _update_run_button(self, *_):
        file_type = self._checked_type()
        if self.map_path is None:
            missing = 'Choose a statistic map.'
        elif file_type is None:
            missing = 'Choose the map type.'
        elif file_type == 't' and self.df_spin.value() <= 0:
            missing = 'Enter the degrees of freedom.'
        else:
            missing = ''
        self.run_hint.setText(missing)
        self.run_button.setEnabled(not missing)

    # ------------------------------------------------------------------
    # Actions
    # ------------------------------------------------------------------

    def _try_demo(self):
        self.show_form()
        self.set_map(demo_map_path())
        # The demo file's header doesn't record that it is a z-map
        self.type_buttons['z'].setChecked(True)
        self.type_note.setText('Demo data: a z-map.')
        self.background_combo.setCurrentIndex(
            self.background_combo.findData('mni_icbm152_t1.nii'))

    def _confirm_replace(self):
        """
        Ask before a new analysis or project replaces the loaded session.
        True when there is none, or the user saved it or chose to discard it.
        """
        bn = self.brain_nav
        if not bn.has_session():
            return True
        box = QMessageBox(bn)
        box.setIcon(QMessageBox.Warning)
        box.setWindowTitle('Replace the current session?')
        box.setText('Replace the current session?')
        box.setInformativeText(
            'This closes the current analysis: its maps, thresholds, clusters '
            'and ROI results. Save it as a project first if you want to come '
            'back to it.')
        save_button = box.addButton('Save project…', QMessageBox.AcceptRole)
        discard_button = box.addButton('Discard and continue', QMessageBox.DestructiveRole)
        cancel_button = box.addButton(QMessageBox.Cancel)
        box.setDefaultButton(save_button)
        box.setEscapeButton(cancel_button)
        box.exec_()
        clicked = box.clickedButton()
        if clicked is save_button:
            # Go on only once it is saved; a cancelled save dialog stays here
            return bn.save_export.save_project()
        return clicked is discard_button

    def _run_analysis(self):
        if not self._confirm_replace():
            return
        file_type = self._checked_type()
        tdf = None
        if file_type == 't':
            tdf = self.df_spin.value()
            tdf = int(tdf) if tdf.is_integer() else tdf
        start_input = build_start_input(
            self.map_path, file_type, tdf, self.background_combo.currentData())

        self._run_with_window_shown(
            lambda: self.brain_nav.start_new_analysis(start_input),
            FORM_PAGE, f'Could not load {os.path.basename(self.map_path)}.')

    def open_project(self, path=None):
        """
        Open a .ari project: from the card, a dropped file, or File > Open
        project (then without the card open).
        """
        if path is None:
            path, _ = QFileDialog.getOpenFileName(
                self.brain_nav, 'Open project', '',
                'ARIbrain project (*.ari);;All files (*)')
            if not path:
                return
        if not self._confirm_replace():
            return
        self._run_with_window_shown(
            lambda: self.brain_nav.open_project_file(path),
            START_PAGE, f'Could not open {os.path.basename(path)}.')

    def _run_with_window_shown(self, load, page_on_failure, failure_message):
        """
        Lift the overlay, run load() with a busy cursor, and come back with
        the error when it returns False.

        The load starts after a short pause, from the event loop, so the
        window is fully redrawn without the card before the load blocks it.
        """
        # Like dismiss(), but the 3D view stays hidden until the load is done
        self.hide()
        self._block_window(False)
        QApplication.setOverrideCursor(Qt.WaitCursor)
        self.brain_nav.repaint()
        QTimer.singleShot(
            _REPAINT_PAUSE_MS,
            lambda: self._load(load, page_on_failure, failure_message))

    def _load(self, load, page_on_failure, failure_message):
        self.brain_nav.message_box.last_error = None
        try:
            ok = load()
        finally:
            QApplication.restoreOverrideCursor()
        if ok:
            self._show_3d_view()
        else:
            reason = self.brain_nav.message_box.last_error
            self.show_welcome(page_on_failure,
                              failure_message + (f'\n{reason}' if reason else ''))

    # ------------------------------------------------------------------
    # Qt events
    # ------------------------------------------------------------------

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor(0, 0, 0, _DIM_ALPHA))

    def mousePressEvent(self, event):
        event.accept()  # clicks on the dimmed area go nowhere

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Escape and self.pages.currentIndex() == FORM_PAGE:
            self.show_start()
        elif event.key() == Qt.Key_Escape and self.brain_nav.has_session():
            self.dismiss()
        else:
            super().keyPressEvent(event)

    def eventFilter(self, obj, event):
        if obj is self.brain_nav and event.type() == QEvent.Resize:
            self.setGeometry(self.brain_nav.rect())
        return False

    @staticmethod
    def _dropped_path(mime):
        """The first local .nii, .nii.gz or .ari file in a drag, if any."""
        if not mime.hasUrls():
            return None
        for url in mime.urls():
            path = url.toLocalFile()
            if path and path.lower().endswith(NIFTI_SUFFIXES + (PROJECT_SUFFIX,)):
                return path
        return None

    def _set_drag_highlight(self, on):
        self.card.setProperty('dragging', on)
        self.card.style().unpolish(self.card)
        self.card.style().polish(self.card)

    def dragEnterEvent(self, event):
        if self._dropped_path(event.mimeData()):
            event.acceptProposedAction()
            self._set_drag_highlight(True)
        else:
            event.ignore()

    def dragLeaveEvent(self, event):
        self._set_drag_highlight(False)

    def dropEvent(self, event):
        self._set_drag_highlight(False)
        path = self._dropped_path(event.mimeData())
        if not path:
            return
        event.acceptProposedAction()
        if path.lower().endswith(PROJECT_SUFFIX):
            self.open_project(path)
        else:
            self.show_form()
            self.set_map(path)
